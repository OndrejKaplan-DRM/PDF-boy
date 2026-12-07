"""Technický rentgen dokumentu: vše, co jde o PDF zjistit, jako seznam oddílů."""
from __future__ import annotations

import os
import re
import time

import pymupdf

from .safeio import human_size

PT_MM = 25.4 / 72
FORMATS = {"A0": (841, 1189), "A1": (594, 841), "A2": (420, 594), "A3": (297, 420), "A4": (210, 297),
           "A5": (148, 210), "A6": (105, 148), "B5": (176, 250), "Letter": (216, 279), "Legal": (216, 356)}
PERMS = [(pymupdf.PDF_PERM_PRINT, "tisk"), (pymupdf.PDF_PERM_MODIFY, "úpravy"),
         (pymupdf.PDF_PERM_COPY, "kopírování"), (pymupdf.PDF_PERM_ANNOTATE, "poznámky"),
         (pymupdf.PDF_PERM_FORM, "formuláře"), (pymupdf.PDF_PERM_ASSEMBLE, "skládání stran")]


def format_name(w_pt: float, h_pt: float) -> str:
    """„210 × 297 mm (A4 na výšku)“."""
    w, h = w_pt * PT_MM, h_pt * PT_MM
    lo, hi = sorted((w, h))
    name = ""
    for fmt, (a, b) in FORMATS.items():
        if abs(lo - a) <= 2 and abs(hi - b) <= 2:
            name = f" ({fmt} na {'šířku' if w > h else 'výšku'})"
            break
    return f"{w:.0f} × {h:.0f} mm{name}"


def pdf_date(s: str | None) -> str:
    """D:20261207004500+01'00' → 2026-12-07 00:45:00 +01:00."""
    if not s:
        return ""
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Zz+\-])?(\d{2})?'?(\d{2})?", s)
    if not m:
        return s
    y, mo, d, h, mi, sec, sign, th, tm = m.groups()
    out = f"{y}-{mo or '01'}-{d or '01'}"
    if h:
        out += f" {h}:{mi or '00'}:{sec or '00'}"
    if sign in ("+", "-") and th:
        out += f" {sign}{th}:{tm or '00'}"
    elif sign in ("Z", "z"):
        out += " UTC"
    return out


def page_kind(page: pymupdf.Page) -> str:
    """Co je na stránce k rozpoznání (OCR): „text“ (má textovou vrstvu), „sken“ (obrázek bez textu),
    „smíšená“ (text i obrázek, ve kterém může být další text), „prázdná“."""
    chars = len(page.get_text("text").strip())
    area = abs(page.rect) or 1.0
    cover = 0.0
    for img in page.get_images(full=True):
        try:
            for r in page.get_image_rects(img[0]):
                cover = max(cover, abs(r & page.rect) / area)
        except Exception:
            pass
    if chars < 20:
        return "sken" if cover > 0.3 else "prázdná"
    return "smíšená" if cover > 0.04 else "text"


def text_layer(doc: pymupdf.Document, sample: int = 12) -> str:
    """Odhad z prvních stran: „text“, „sken bez textu“, „sken s textovou vrstvou“, „smíšené“."""
    n = min(doc.page_count, sample)
    with_text = scans = 0
    for i in range(n):
        page = doc[i]
        has_text = len(page.get_text("text").strip()) > 20
        area = abs(page.rect)
        big = False
        for img in page.get_images(full=True):
            try:
                for r in page.get_image_rects(img[0]):
                    if area and abs(r & page.rect) / area > 0.7:
                        big = True
            except Exception:
                pass
        with_text += has_text
        scans += big
    if n == 0:
        return "prázdný dokument"
    if scans >= max(1, n * 0.6):
        return "sken s textovou vrstvou (prohledávatelný)" if with_text >= n * 0.6 else "sken bez textu (neprohledávatelný)"
    if with_text >= n * 0.6:
        return "text (prohledávatelný)"
    return "smíšené / málo textu"


def has_javascript(doc: pymupdf.Document) -> bool:
    try:
        cat = doc.xref_object(doc.pdf_catalog(), compressed=True)
        if "/JavaScript" in cat or "/JS" in cat or "/AA" in cat:
            return True
        names = doc.xref_get_key(doc.pdf_catalog(), "Names")
        return "JavaScript" in (names[1] or "")
    except Exception:
        return False


def pdfa_flag(doc: pymupdf.Document) -> str:
    try:
        xml = doc.get_xml_metadata() or ""
    except Exception:
        return ""
    m = re.search(r"pdfaid:part\s*=\s*[\"'](\d)[\"']|<pdfaid:part>(\d)</pdfaid:part>", xml)
    if not m:
        return ""
    part = m.group(1) or m.group(2)
    c = re.search(r"pdfaid:conformance\s*=\s*[\"'](\w)[\"']|<pdfaid:conformance>(\w)</pdfaid:conformance>", xml)
    conf = (c.group(1) or c.group(2)).lower() if c else ""
    return f"PDF/A-{part}{conf} (podle metadat, shoda se neověřuje)"


def page_sizes(doc: pymupdf.Document, limit: int = 20000) -> list[tuple[str, int]]:
    """Seskupené rozměry stran: [(popis, počet)], nejčastější první."""
    groups: dict[tuple[int, int], int] = {}
    for i in range(min(doc.page_count, limit)):
        r = doc[i].rect
        key = (round(r.width), round(r.height))
        groups[key] = groups.get(key, 0) + 1
    return [(format_name(w, h), n) for (w, h), n in sorted(groups.items(), key=lambda kv: -kv[1])]


def fonts(doc: pymupdf.Document, limit: int = 400) -> list[tuple[str, str, bool]]:
    """[(jméno, typ, vložený)] z prvních stran."""
    seen: dict[str, tuple[str, str, bool]] = {}
    for i in range(min(doc.page_count, limit)):
        for xref, ext, ftype, base, _name, _enc in doc.get_page_fonts(i):
            seen.setdefault(base, (base, ftype, ext != "n/a"))
    return sorted(seen.values())


def images(doc: pymupdf.Document, limit: int = 400) -> dict:
    """Souhrn obrázků: počet, komprese, odhad DPI z prvních umístění."""
    seen: dict[int, tuple] = {}
    dpis: list[float] = []
    for i in range(min(doc.page_count, limit)):
        page = None
        for img in doc.get_page_images(i, full=True):
            xref, _smask, w, h, bpc, cs, _alt, _name, flt = img[:9]
            if xref in seen:
                continue
            seen[xref] = (w, h, bpc, cs, flt)
            if len(dpis) < 60:
                try:
                    page = page or doc[i]
                    for r in page.get_image_rects(xref)[:1]:
                        if r.width > 1:
                            dpis.append(w / (r.width / 72))
                except Exception:
                    pass
    kinds: dict[str, int] = {}
    for _w, _h, _bpc, _cs, flt in seen.values():
        label = {"DCTDecode": "JPEG", "FlateDecode": "bezztrátově (Flate)", "JPXDecode": "JPEG 2000",
                 "CCITTFaxDecode": "černobílý fax (CCITT)", "JBIG2Decode": "černobílý JBIG2"}.get(flt, flt or "bez komprese")
        kinds[label] = kinds.get(label, 0) + 1
    return {"count": len(seen), "kinds": kinds,
            "dpi": (min(dpis), sorted(dpis)[len(dpis) // 2], max(dpis)) if dpis else None}


def signatures(doc: pymupdf.Document, limit: int = 2000) -> list[dict]:
    """Podpisová pole: jméno, strana, podepsáno ano/ne."""
    out = []
    try:
        if doc.get_sigflags() <= 0 and not doc.is_form_pdf:
            return out
    except Exception:
        return out
    for i in range(min(doc.page_count, limit)):
        try:
            for w in doc[i].widgets(types=[pymupdf.PDF_WIDGET_TYPE_SIGNATURE]):
                out.append({"name": w.field_name, "page": i, "signed": bool(w.is_signed), "xref": w.xref})
        except Exception:
            continue
    return out


def space_breakdown(doc: pymupdf.Document, max_xrefs: int = 400000) -> list[tuple[str, int]]:
    """Co v souboru zabírá místo (součet délek datových proudů podle druhu)."""
    cats = {"obrázky": 0, "písma": 0, "obsah stran a vektory": 0, "metadata": 0, "struktura": 0, "ostatní": 0}
    n = min(doc.xref_length(), max_xrefs)
    for x in range(1, n):
        try:
            if not doc.xref_is_stream(x):
                continue
            length = int(doc.xref_get_key(x, "Length")[1] or 0) if doc.xref_get_key(x, "Length")[0] == "int" \
                else len(doc.xref_stream_raw(x) or b"")
            sub = doc.xref_get_key(x, "Subtype")[1]
            typ = doc.xref_get_key(x, "Type")[1]
            if sub == "/Image":
                cats["obrázky"] += length
            elif doc.xref_get_key(x, "Length1")[0] != "null" or sub in ("/Type1C", "/CIDFontType0C", "/OpenType"):
                cats["písma"] += length
            elif typ == "/Metadata":
                cats["metadata"] += length
            elif typ in ("/ObjStm", "/XRef"):
                cats["struktura"] += length
            elif sub == "/Form" or typ == "/null" or typ == "null":
                cats["obsah stran a vektory"] += length
            else:
                cats["ostatní"] += length
        except Exception:
            continue
    return sorted(((k, v) for k, v in cats.items() if v), key=lambda kv: -kv[1])


def collect(doc: pymupdf.Document, path: str | None = None, *, deep: bool = False) -> list[tuple[str, list[tuple[str, str]]]]:
    """Vrátí [(oddíl, [(vlastnost, hodnota)])]. deep=True spočítá i pomalejší části (rozpad místa)."""
    sec: list[tuple[str, list[tuple[str, str]]]] = []
    f: list[tuple[str, str]] = []
    if path and os.path.exists(path):
        st = os.stat(path)
        f += [("Cesta", os.path.abspath(path)), ("Velikost", f"{human_size(st.st_size)} ({st.st_size:,} B)".replace(",", " ")),
              ("Změněn na disku", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))),
              ("Vytvořen na disku", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_ctime))),
              ("Atributy", ("jen pro čtení" if not os.access(path, os.W_OK) else "zápis povolen")
               + (", skrytý" if os.path.basename(path).startswith(".") else ""))]
    sec.append(("Soubor", f))

    md = doc.metadata or {}
    d = [("Formát", md.get("format") or ("PDF" if doc.is_pdf else "jiný")), ("Počet stran", str(doc.page_count))]
    sizes = page_sizes(doc)
    if len(sizes) == 1:
        d.append(("Rozměr stran", sizes[0][0]))
    else:
        d.append(("Rozměry stran", "smíšené: " + "; ".join(f"{n}× {s}" for s, n in sizes[:6])))
    d += [("Textová vrstva", text_layer(doc)), ("Opraven při načtení", "ano (soubor byl poškozený)" if doc.is_repaired else "ne")]
    flag = pdfa_flag(doc)
    if flag:
        d.append(("Archivní formát", flag))
    try:
        toc = doc.get_toc()
        d.append(("Záložky (osnova)", str(len(toc)) if toc else "žádné"))
    except Exception:
        pass
    sec.append(("Dokument", d))

    m = [(lab, md.get(key) or "") for lab, key in (("Název", "title"), ("Autor", "author"), ("Předmět", "subject"),
                                                  ("Klíčová slova", "keywords"), ("Vytvořeno v programu", "creator"),
                                                  ("PDF vyrobil", "producer"))]
    m += [("Vytvořeno", pdf_date(md.get("creationDate"))), ("Změněno", pdf_date(md.get("modDate")))]
    try:
        m.append(("XMP metadata", "ano" if doc.get_xml_metadata() else "ne"))
    except Exception:
        pass
    sec.append(("Metadata", m))

    s = [("Šifrování", md.get("encryption") or "žádné")]
    if doc.is_encrypted or md.get("encryption"):
        perm = doc.permissions
        s.append(("Povoleno", ", ".join(n for bit, n in PERMS if perm & bit) or "nic"))
        s.append(("Zakázáno", ", ".join(n for bit, n in PERMS if not perm & bit) or "nic"))
    sigs = signatures(doc)
    if sigs:
        done = [x for x in sigs if x["signed"]]
        s.append(("Podpisy", f"{len(done)} podepsaných z {len(sigs)} polí: " +
                  "; ".join(f"{x['name']} (str. {x['page'] + 1})" for x in sigs[:8])))
    else:
        s.append(("Podpisy", "žádné"))
    s.append(("JavaScript uvnitř", "ANO – pozor" if has_javascript(doc) else "ne"))
    try:
        s.append(("Přílohy", str(doc.embfile_count()) if doc.is_pdf else "0"))
        ff = doc.is_form_pdf
        s.append(("Formulářová pole", str(ff) if ff else "žádná"))
    except Exception:
        pass
    sec.append(("Zabezpečení a obsah", s))

    fl = fonts(doc)
    sec.append((f"Písma ({len(fl)})", [(name, f"{ftype}, {'vložené' if emb else 'NEVLOŽENÉ'}") for name, ftype, emb in fl]
                or [("—", "žádná písma (nejspíš sken)")]))
    im = images(doc)
    il = [("Počet", str(im["count"]))] + [(k, f"{v}×") for k, v in im["kinds"].items()]
    if im["dpi"]:
        lo, mid, hi = im["dpi"]
        il.append(("Rozlišení (odhad)", f"{lo:.0f}–{hi:.0f} DPI, typicky {mid:.0f} DPI"))
    sec.append(("Obrázky", il))
    if deep:
        sb = space_breakdown(doc)
        total = sum(v for _, v in sb) or 1
        sec.append(("Co zabírá místo", [(k, f"{human_size(v)} ({v * 100 / total:.0f} %)") for k, v in sb]))
    return sec


def as_text(sections) -> str:
    lines = []
    for title, rows in sections:
        lines.append(f"== {title} ==")
        lines += [f"{k}: {v}" for k, v in rows]
        lines.append("")
    return "\n".join(lines)
