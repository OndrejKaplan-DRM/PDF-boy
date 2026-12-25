"""Operace nad celými dokumenty: zmenšení, rozdělení, převody, metadata, hesla."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess

import pymupdf

from . import look, outline, ranges, safeio, textfix
from .vdoc import VDoc, is_encrypted

# ---------- zmenšení ----------
SHRINK_PRESETS = {
    "bezztratove": {"label": "Bezztrátově (úklid a komprese, obrázky beze změny)", "dpi": None, "quality": None},
    "tisk": {"label": "Tisk (obrázky 200 DPI)", "dpi": 200, "quality": 80},
    "email": {"label": "E-mail (obrázky 130 DPI)", "dpi": 130, "quality": 65},
    "obrazovka": {"label": "Obrazovka (obrázky 96 DPI)", "dpi": 96, "quality": 50},
}
BITONAL_DPI = 300                  # černobílý sken (1 bit na bod): při 150 DPI už písmena ztrácejí tahy
SHRINK_LADDER = [(None, None), (200, 80), (150, 72), (130, 65), (110, 58), (96, 50), (80, 42), (64, 35), (50, 28)]


def text_fingerprint(doc: pymupdf.Document) -> str:
    """Otisk textu celého dokumentu (bez mezer) – pro kontrolu, že operace text nepoškodila."""
    h = hashlib.sha256()
    for i in range(doc.page_count):
        h.update("".join(doc[i].get_text("text").split()).encode("utf-8", "ignore"))
    return h.hexdigest()


def _pack_bitonal(doc: pymupdf.Document) -> int:
    """Černobílé skeny uložené obecnou kompresí přebalí do faxové (CCITT G4), když vyjdou menší. Body zůstanou stejné."""
    mu, packed = pymupdf.mupdf, 0
    for x in range(1, doc.xref_length()):
        if not doc.xref_is_image(x):
            continue
        have = {key: doc.xref_get_key(x, key) for key in ("BitsPerComponent", "ImageMask", "Filter", "DecodeParms", "Width", "Height")}
        if have["BitsPerComponent"][1] != "1" and have["ImageMask"][1] != "true":
            continue
        if have["Filter"][1] not in ("/FlateDecode", "[/FlateDecode]") or have["Width"][0] != "int" or have["Height"][0] != "int":
            continue
        w, h = int(have["Width"][1]), int(have["Height"][1])
        row, raw = (w + 7) // 8, doc.xref_stream_raw(x)
        bits = doc.xref_stream(x) or b""
        if w < 64 or h < 1 or len(bits) != row * h:                                 # víc barev na bod nebo poškozená data
            continue
        fax = mu.fz_compress_ccitt_fax_g4(mu.python_buffer_data(bits), w, h, row).fz_buffer_extract_copy()
        if len(fax) >= len(raw):
            continue
        doc.update_stream(x, fax, compress=False)
        doc.xref_set_key(x, "Filter", "/CCITTFaxDecode")
        doc.xref_set_key(x, "DecodeParms", f"<</K -1/Columns {w}/Rows {h}>>")
        if _same_bits(doc.xref_stream(x), bits, w):
            packed += 1
            continue
        doc.update_stream(x, raw, compress=False)                                    # raději větší soubor než jiný obrázek
        doc.xref_set_key(x, "Filter", "/FlateDecode")
        if have["DecodeParms"][0] != "null":                                        # zapsané „null“ jiné programy neunesou
            doc.xref_set_key(x, "DecodeParms", have["DecodeParms"][1])
    return packed


def _same_bits(a: bytes | None, b: bytes, w: int) -> bool:
    """Stejné body? Výplň za koncem řádku se nepočítá."""
    if a == b or not a or len(a) != len(b) or w % 8 == 0:
        return a == b
    row, mask = (w + 7) // 8, 0xFF << (8 - w % 8) & 0xFF
    return all(a[k:k + row - 1] == b[k:k + row - 1] and (a[k + row - 1] ^ b[k + row - 1]) & mask == 0 for k in range(0, len(b), row))


def shrink_bytes(doc: pymupdf.Document, dpi: int | None, quality: int | None) -> bytes:
    """Zmenší dokument (doc se při tom mění – předávej soukromou kopii) a vrátí bajty PDF."""
    if dpi:
        doc.rewrite_images(dpi_threshold=int(dpi * 1.25) + 1, dpi_target=int(dpi), quality=int(quality or 60), bitonal=False)
        fine = BITONAL_DPI if dpi >= 96 else BITONAL_DPI // 2                        # pod 96 DPI jen při hledání cílové velikosti
        doc.rewrite_images(dpi_threshold=int(fine * 1.5) + 1, dpi_target=fine - 1, color=False, gray=False)      # o bod míň: 600 → přesně 300
    _pack_bitonal(doc)
    try:
        doc.subset_fonts()
    except Exception:
        pass
    enc = pymupdf.PDF_ENCRYPT_KEEP if is_encrypted(doc) else pymupdf.PDF_ENCRYPT_NONE
    return doc.tobytes(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1, encryption=enc)


def shrink_to_target(make_doc, target_bytes: int, progress=None) -> tuple[bytes, tuple, bool]:
    """Zkouší stupně komprese od nejšetrnějšího, dokud se výsledek nevejde do target_bytes.
    make_doc() vrací čerstvou kopii dokumentu. Vrací (bajty, (dpi, kvalita), vešlo_se)."""
    best: tuple[bytes, tuple] | None = None
    for n, (dpi, q) in enumerate(SHRINK_LADDER):
        if progress and progress(n, len(SHRINK_LADDER), dpi) is False:
            break
        doc = make_doc()
        try:
            data = shrink_bytes(doc, dpi, q)
        finally:
            doc.close()
        if best is None or len(data) < len(best[0]):
            best = (data, (dpi, q))
        if len(data) <= target_bytes:
            return data, (dpi, q), True
    return best[0], best[1], False


# ---------- rozdělení ----------
def split_groups(vdoc: VDoc, mode: str, value: str = "") -> list[tuple[str, list[int]]]:
    """Skupiny stran pro rozdělení: [(přípona jména, [indexy])].
    mode: „each“ (po N stranách), „ranges“ (skupiny oddělené středníkem), „bookmarks“ (záložky 1. úrovně)."""
    n = vdoc.page_count
    groups: list[tuple[str, list[int]]] = []
    if mode == "each":
        step = max(1, int(value or 1))
        for a in range(0, n, step):
            b = min(a + step, n)
            groups.append((f"{a + 1:03d}" if step == 1 else f"{a + 1:03d}-{b:03d}", list(range(a, b))))
    elif mode == "ranges":
        for part in (value or "").replace("\n", ";").split(";"):
            if part.strip():
                idx = ranges.parse(part, n)
                groups.append((ranges.fmt(idx).replace(", ", "_"), idx))
    elif mode == "bookmarks":
        starts = []
        for m, pos in outline.shown(vdoc):
            if m.level == 1 and pos >= 0 and (not starts or pos > starts[-1][1]):
                starts.append((m.title, pos))
        if not starts:
            raise ValueError("Dokument nemá záložky první úrovně.")
        if starts[0][1] > 0:
            starts.insert(0, ("začátek", 0))
        for k, (title, a) in enumerate(starts):
            b = starts[k + 1][1] if k + 1 < len(starts) else n
            safe = "".join(c if c.isalnum() or c in " ._-" else "_" for c in title).strip()[:60] or f"{k + 1:02d}"
            groups.append((f"{k + 1:02d} {safe}", list(range(a, b))))
    else:
        raise ValueError(f"neznámý způsob rozdělení: {mode}")
    if not groups:
        raise ValueError("Rozdělení nedalo žádnou část.")
    return groups


def split_to_folder(vdoc: VDoc, groups, folder: str, base: str, progress=None) -> list[str]:
    os.makedirs(folder, exist_ok=True)
    out = []
    for k, (suffix, idx) in enumerate(groups):
        if progress and progress(k, len(groups)) is False:
            break
        path = safeio.unique_path(os.path.join(folder, f"{base}_{suffix}.pdf"))
        vdoc.save_as(path, idx)
        out.append(path)
    return out


# ---------- převody ----------
def export_images(vdoc: VDoc, rows, folder: str, base: str, fmt: str = "png", dpi: int = 150,
                  jpg_quality: int = 90, gray: bool = False, progress=None) -> list[str]:
    os.makedirs(folder, exist_ok=True)
    fmt = fmt.lower().replace("jpeg", "jpg")
    out = []
    rows = list(rows)
    width = max(3, len(str(vdoc.page_count)))
    with vdoc.outgoing() as shown:
        for k, r in enumerate(rows):
            if progress and progress(k, len(rows)) is False:
                break
            m = pymupdf.Matrix(dpi / 72, dpi / 72).prerotate(shown.pages[r].rot)
            with look.plain(shown.load(r)) as page:
                pix = page.get_pixmap(matrix=m, alpha=False, colorspace=pymupdf.csGRAY if gray else pymupdf.csRGB)
            pix.set_dpi(dpi, dpi)
            path = safeio.unique_path(os.path.join(folder, f"{base}_{r + 1:0{width}d}.{fmt}"))
            if fmt == "jpg":
                pix.save(path, jpg_quality=jpg_quality)
            else:
                pix.save(path)
            out.append(path)
    return out


def export_text(vdoc: VDoc, rows, path: str, page_marks: bool = True) -> int:
    with vdoc.outgoing() as shown:
        parts = [(f"===== strana {r + 1} =====\n" if page_marks else "") + textfix.text(shown.load(r)) for r in rows]
    data = "\n".join(parts)
    safeio.atomic_write_bytes(path, data.encode("utf-8"))
    return len(data)


def merge_files(paths: list[str], out_path: str, passwords: dict | None = None, fit_a4: bool = False) -> int:
    """Sloučí soubory (PDF i obrázky) v daném pořadí. Vrací počet stran."""
    v = VDoc()
    try:
        for p in paths:
            v.insert_file(v.page_count, p, (passwords or {}).get(p), fit_a4)
        v.save_as(out_path)
        return v.page_count
    finally:
        v.close()


def images_to_pdf(paths: list[str], out_path: str, fit_a4: bool = False) -> int:
    return merge_files(paths, out_path, fit_a4=fit_a4)


def find_office() -> str | None:
    """Cesta k LibreOffice (soffice), pokud je v počítači."""
    for name in ("soffice", "soffice.exe", "libreoffice"):
        p = shutil.which(name)
        if p:
            return p
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        p = os.path.join(root, "LibreOffice", "program", "soffice.exe") if root else ""
        if p and os.path.isfile(p):
            return p
    return None


def office_to_pdf(path: str, out_dir: str, timeout: int = 180) -> str:
    exe = find_office()
    if not exe:
        raise RuntimeError("LibreOffice v počítači není – převod z Wordu/Excelu není k dispozici.")
    subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", out_dir, path],
                   check=True, timeout=timeout, capture_output=True)
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0] + ".pdf")
    if not os.path.isfile(out):
        raise RuntimeError("LibreOffice převod nedokončil.")
    return out


# ---------- metadata a hesla ----------
META_KEYS = [("title", "Název"), ("author", "Autor"), ("subject", "Předmět"), ("keywords", "Klíčová slova"),
             ("creator", "Vytvořeno v programu"), ("producer", "PDF vyrobil"),
             ("creationDate", "Vytvořeno"), ("modDate", "Změněno")]


def current_meta(vdoc: VDoc) -> dict:
    if vdoc.meta_override is not None:
        return dict(vdoc.meta_override)
    md = (vdoc.main.doc.metadata if vdoc.main else None) or {}
    return {k: md.get(k) or "" for k, _ in META_KEYS}


def set_meta(vdoc: VDoc, values: dict) -> None:
    vdoc.meta_override = {k: (values.get(k) or "") for k, _ in META_KEYS}


def clean_meta(vdoc: VDoc) -> None:
    """Vymaže všechna metadata včetně XMP (projeví se při uložení)."""
    vdoc.meta_override = {}
    vdoc.strip_xmp = True


def perm_mask(print_: bool = True, copy: bool = True, modify: bool = True, annotate: bool = True) -> int:
    p = pymupdf.PDF_PERM_ACCESSIBILITY
    if print_:
        p |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
    if copy:
        p |= pymupdf.PDF_PERM_COPY
    if modify:
        p |= pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE
    if annotate:
        p |= pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
    return p


def set_password(vdoc: VDoc, user: str, owner: str = "", perm: int | None = None) -> None:
    vdoc.encrypt = {"mode": "aes", "user": user, "owner": owner or user,
                    "perm": perm_mask() if perm is None else perm}


def remove_password(vdoc: VDoc) -> None:
    vdoc.encrypt = {"mode": "none"}
