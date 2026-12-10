"""Převod skenu, fotky nebo PDF do Wordu a Excelu (D-041): stránka → odstavce, tabulky, obrázky razítek → .docx a .xlsx.

Stránka s vlastním textem se bere z PDF (bez chyb čtení, tučné písmo a velikost z písem, linkované tabulky z PyMuPDF);
sken, fotka a stránka s nespolehlivou vrstvou ze skenovací aplikace jdou přes OCR (fotky se narovnají, D-040).
Běží v procesu příkazové řádky jako OCR (okno nenačítá Pillow, numpy ani OpenCV)."""
from __future__ import annotations

import io
import os
from statistics import median

import pymupdf

from . import conv_layout, docinfo, safeio
from .conv_model import Doc, Page, Para, Picture, Run, clean

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp", ".gif")


class TWord:
    """Slovo z textu PDF (stejné rozhraní jako ocr.Word pro conv_layout)."""
    __slots__ = ("text", "x0", "y0", "x1", "y1", "bold", "size", "uncertain", "kind")

    def __init__(self, text, x0, y0, x1, y1, bold=False, size=0.0):
        self.text, self.x0, self.y0, self.x1, self.y1 = text, x0, y0, x1, y1
        self.bold, self.size, self.uncertain, self.kind = bold, size, False, "text"


def open_input(path: str) -> pymupdf.Document:
    """PDF nebo obrázek (fotka z mobilu, sken) → dokument. Obrázek se otočí podle EXIF a vloží jako stránka."""
    if not path.lower().endswith(IMAGE_EXT):
        return pymupdf.open(path)
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    dpi = img.info.get("dpi", (0, 0))[0] or 150
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    doc = pymupdf.open()
    page = doc.new_page(width=img.width * 72 / dpi, height=img.height * 72 / dpi)
    page.insert_image(page.rect, stream=buf.getvalue())
    return doc


def text_words(page: pymupdf.Page) -> list[TWord]:
    """Slova stránky s vlastním textem, s tučností a velikostí písma (z rozpětí „dict“)."""
    out: list[TWord] = []
    flags = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP
    for b in page.get_text("rawdict", flags=flags)["blocks"]:
        for ln in b.get("lines", []):
            if abs(ln["dir"][1]) > 0.2:                            # svislý text (okraje) vynechat
                continue
            for sp in ln["spans"]:
                bold = bool(sp["flags"] & 16) or "bold" in sp["font"].lower()
                word, box = "", None
                for ch in sp["chars"] + [{"c": " ", "bbox": None}]:
                    if ch["c"].isspace():
                        if word.strip():
                            out.append(TWord(word, *box, bold=bold, size=sp["size"]))
                        word, box = "", None
                        continue
                    word += ch["c"]
                    x0, y0, x1, y1 = ch["bbox"]
                    box = [x0, y0, x1, y1] if box is None else [min(box[0], x0), min(box[1], y0), max(box[2], x1), max(box[3], y1)]
    return out


def text_grids(page: pymupdf.Page) -> list[dict]:
    """Linkované tabulky stránky s textem (PyMuPDF find_tables) jako mřížky {"ys", "xs"}."""
    grids = []
    try:
        found = page.find_tables()
    except Exception:
        return grids
    for t in found.tables:
        if t.row_count < 2 or t.col_count < 2:
            continue
        ys = sorted({round(r.bbox[1], 1) for r in t.rows} | {round(t.bbox[3], 1)})
        xs = sorted({round(c[0], 1) for r in t.rows for c in r.cells if c} | {round(t.bbox[2], 1)})
        grids.append({"ys": ys, "xs": _merge_close(xs)})
    return grids


def _merge_close(xs: list[float], tol: float = 3.0) -> list[float]:
    out: list[float] = []
    for x in xs:
        if not out or x - out[-1] > tol:
            out.append(x)
    return out


def needs_ocr(page: pymupdf.Page) -> bool:
    from . import ocr
    kind = ocr.page_kind(page)
    if kind in ("sken", "smíšená"):
        return True
    if kind != "text":
        return False
    if docinfo.own_layer(page):                            # naše vrstva nenese nejistotu slov: číst znovu
        return docinfo.scan_cover(page) >= 0.7
    q = docinfo.layer_quality(page)
    return bool(docinfo.scanner_layer(page)) or (q is not None and q >= docinfo.REPLACE_FROM)


def _stamp_pictures(page: pymupdf.Page, res, words: list) -> list[tuple[float, Picture]]:
    """Razítka a podpisy barevným inkoustem jako obrázky (výřez stránky) s přečteným textem v popisku."""
    from . import ocr_out
    stamps = [w for w in words if w.kind == "razítko"]
    groups: list[list] = []
    for w in sorted(stamps, key=lambda w: (w.y0, w.x0)):
        for g in groups:
            gx0, gy0, gx1, gy1 = min(v.x0 for v in g), min(v.y0 for v in g), max(v.x1 for v in g), max(v.y1 for v in g)
            pad = 3 * (w.y1 - w.y0)
            if w.x0 < gx1 + pad and w.x1 > gx0 - pad and w.y0 < gy1 + pad and w.y1 > gy0 - pad:
                g.append(w)
                break
        else:
            groups.append([w])
    out = []
    for g in groups:
        rects = [pymupdf.Rect(ocr_out.word_rect(res, w)) for w in g]
        box = rects[0]
        for r in rects[1:]:
            box |= r
        box = (box + (-12, -12, 12, 12)) & page.rect
        if box.is_empty:
            continue
        pix = page.get_pixmap(dpi=200, clip=box, alpha=False)
        text = clean(" ".join(w.text for w in sorted(g, key=lambda w: (round(w.y0 / 4), w.x0))))
        if sum(ch.isalnum() for ch in text) < 3:                   # zbytek okraje fotky nebo šmouha, ne razítko
            continue
        out.append((min(w.y0 for w in g), Picture(pix.tobytes("png"), box.width, box.height, f"razítko (přečteno: {text})",
                                                  (box.x0, box.y0, box.x1, box.y1))))
    return out


def convert_page(page: pymupdf.Page, *, lang=None, careful=True, engs=None) -> Page:
    if needs_ocr(page):
        from . import ocr, ocr_out
        work = page
        if page.get_text("words"):                                  # vrstva ze skenovací aplikace: číst znovu bez ní
            tmp = pymupdf.open()
            tmp.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
            ocr_out.strip_text(tmp[0])
            work = tmp[0]
        res = ocr.recognize_page(work, lang=lang, careful=careful, engs=engs)
        words = [w for w in res.words if w.kind == "text"]
        ocr.phase("skládám odstavce a tabulky")
        items, warnings = conv_layout.page_blocks(words, res.tables, res.size[0])
        for _y, b in items:                                         # rámečky bloků z rámce OCR (narovnaná fotka) na stránku
            if getattr(b, "box", None):
                x0, y0, x1, y1 = b.box
                pts = [res.to_page(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                b.box = (min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts))
        items += _stamp_pictures(work, res, res.words)
        color, why, _st = ocr_out.grade(res)
        if color != "zelená":
            warnings.insert(0, f"OCR: {color} – {why}")
        items.sort(key=lambda it: it[0])
        out = Page([b for _y, b in items], "ocr", warnings, (page.rect.width, page.rect.height))
        out.unsure = sum(1 for w in words if w.uncertain)
        return out
    words = text_words(page)
    items, warnings = conv_layout.page_blocks(words, text_grids(page), page.rect.width)
    out = Page([b for _y, b in items], "text", warnings, (page.rect.width, page.rect.height))
    out.unsure = 0
    return out


def convert(path: str, *, pages: list[int] | None = None, lang=None, careful=True, engs=None, progress=None,
            password: str = "") -> Doc:
    src = open_input(path)
    if src.is_encrypted and not src.authenticate(password or ""):
        raise RuntimeError("Soubor je chráněný heslem.")
    scope = list(pages if pages is not None else range(src.page_count))
    doc = Doc(title=os.path.splitext(os.path.basename(path))[0])
    from . import ocr
    for k, i in enumerate(scope):
        ocr.phase("strana", strana=i + 1, poradi=k + 1, z=len(scope))
        doc.pages.append(convert_page(src[i], lang=lang, careful=careful, engs=engs))
        if progress:
            progress(k + 1, len(scope), doc.pages[-1])
    _join_split_tables(doc)
    return doc


def _join_split_tables(doc: Doc) -> None:
    """Tabulka přes konec stránky: poslední blok stránky a první blok další jsou tabulky se stejným počtem sloupců → jedna."""
    from .conv_model import Table
    for a, b in zip(doc.pages, doc.pages[1:]):
        if a.blocks and b.blocks and isinstance(a.blocks[-1], Table) and isinstance(b.blocks[0], Table) \
                and a.blocks[-1].ncols == b.blocks[0].ncols:
            first, second = a.blocks[-1], b.blocks.pop(0)
            same_head = [c.text for c in first.rows[0]] == [c.text for c in second.rows[0]]
            first.rows.extend(second.rows[1:] if same_head else second.rows)
            first.notes.extend(second.notes)


def report(doc: Doc, outputs: dict) -> dict:
    from .conv_model import Table
    tables = doc.tables()
    return {"stran": len(doc.pages), "zdroj": [p.source for p in doc.pages], "tabulek": len(tables),
            "odstavcu": sum(1 for p in doc.pages for b in p.blocks if isinstance(b, Para)),
            "obrazku": sum(1 for p in doc.pages for b in p.blocks if isinstance(b, Picture)),
            "nejistych_slov": sum(getattr(p, "unsure", 0) for p in doc.pages),
            "nejistych_bunek": sum(1 for t in tables for r in t.rows for c in r if c.unsure),
            "kontroly": [n for t in tables for n in t.notes], "varovani": doc.warnings(), "vystupy": outputs}


def run(path: str, *, out_docx: str = "", out_xlsx: str = "", out_model: str = "", pages=None, lang=None, careful=True,
        engs=None, progress=None, password: str = "") -> dict:
    """Převede a zapíše výstupy (nikdy nepřepíše existující soubor, originál se nemění). Vrací zprávu pro okno a CLI.
    out_model: model dokumentu jako JSON pro okno „Převod – pracovní kopie“ (i se stranami zdroje, které převod četl)."""
    import json
    from . import conv_docx, conv_model, conv_xlsx
    doc = convert(path, pages=pages, lang=lang, careful=careful, engs=engs, progress=progress, password=password)
    outputs = {}
    if out_model:
        data = conv_model.to_dict(doc)
        data["zdroj"] = os.path.abspath(path)
        data["strany_zdroje"] = list(pages) if pages is not None else list(range(len(doc.pages)))
        safeio.atomic_write_bytes(out_model, json.dumps(data, ensure_ascii=False).encode("utf-8"))
        outputs["model"] = out_model
    from . import ocr
    if out_docx:
        ocr.phase("zapisuji Word")
        out_docx = safeio.unique_path(out_docx)
        safeio.atomic_write_bytes(out_docx, conv_docx.to_bytes(doc))
        outputs["docx"] = out_docx
    if out_xlsx and doc.tables():
        ocr.phase("zapisuji Excel")
        out_xlsx = safeio.unique_path(out_xlsx)
        safeio.atomic_write_bytes(out_xlsx, conv_xlsx.to_bytes(doc))
        outputs["xlsx"] = out_xlsx
    return report(doc, outputs)


def default_outputs(path: str) -> tuple[str, str]:
    base = os.path.splitext(path)[0]
    return base + " (převod).docx", base + " (převod).xlsx"


def body_size(words: list) -> float:
    return median([w.y1 - w.y0 for w in words]) if words else 10.0
