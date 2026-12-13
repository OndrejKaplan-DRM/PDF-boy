"""Převod do Wordu a Excelu nad čtením OCR-boy (rozhodnutí 1a z 2026-12-12: skeny a fotky čte OCR-boy bez okna,
když leží vedle PDF-boy; vestavěné OCR jen nouzově).

OCR-boy dává slova v bodech stránky (`ocrboy_page.Page`): u fotky nakřivo jsou řádky šikmo a u otočené stránky svisle.
Skládání odstavců a tabulek (`conv_layout`) čeká rovné řádky, proto se slova nejdřív převedou do rámce ve směru čtení
(otočení o úhel řádků) a každý řádek OCR-boy se srovná na jednu výšku – drobné sbíhání řádků fotky tak řádky nerozdělí.
Rámečky bloků a nejistých slov se vracejí zpět do bodů stránky (okno pracovní kopie je kreslí přes originál).
Bez Pillow, numpy a OpenCV."""
from __future__ import annotations

import math
import os
import shutil
import tempfile
from statistics import median

import pymupdf

from . import conv_layout, ocrboy, ocrboy_out
from . import ocrboy_page as bpage
from .conv_model import Page, Picture
from .ocr_common import strip_text

MAX_SKEW = math.radians(3.0)     # mřížku tabulky z OCR-boy brát jen u stránky, která není nakřivo (obaly buněk by se překrývaly)
MARK_NAMES = {"stamp": "razítko", "signature": "podpis"}
CROP_DPI = 200


class BWord:
    """Slovo OCR-boy v rámci čtení (stejné rozhraní jako ocr.Word a convert.TWord pro conv_layout)."""
    __slots__ = ("text", "x0", "y0", "x1", "y1", "bold", "size", "uncertain", "kind", "alt", "why", "pbox")

    def __init__(self, text, x0, y0, x1, y1, bold, size, uncertain, alt, why, pbox):
        self.text, self.x0, self.y0, self.x1, self.y1 = text, x0, y0, x1, y1
        self.bold, self.size, self.uncertain, self.kind = bold, size, uncertain, "text"
        self.alt, self.why, self.pbox = alt, why, pbox


class Frame:
    """Rámec ve směru čtení: bod stránky ↔ bod rámce (otočení o úhel řádků, počátek v levém horním rohu otočené stránky)."""

    def __init__(self, angle: float, rect):
        self.angle = angle
        self.c, self.s = math.cos(angle), math.sin(angle)
        pts = [self._rot(x, y) for x, y in ((rect.x0, rect.y0), (rect.x1, rect.y0), (rect.x1, rect.y1), (rect.x0, rect.y1))]
        self.u0, self.v0 = min(p[0] for p in pts), min(p[1] for p in pts)
        self.width = max(p[0] for p in pts) - self.u0
        self.height = max(p[1] for p in pts) - self.v0

    def _rot(self, x: float, y: float) -> tuple[float, float]:
        return x * self.c + y * self.s, -x * self.s + y * self.c

    def to_frame(self, x: float, y: float) -> tuple[float, float]:
        u, v = self._rot(x, y)
        return u - self.u0, v - self.v0

    def to_page(self, u: float, v: float) -> tuple[float, float]:
        u, v = u + self.u0, v + self.v0
        return u * self.c - v * self.s, u * self.s + v * self.c

    def box_to_frame(self, pts: list) -> tuple[float, float, float, float]:
        q = [self.to_frame(x, y) for x, y in pts]
        return min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)

    def box_to_page(self, box) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = box
        q = [self.to_page(u, v) for u, v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        return min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)


def reading_angle(bp: bpage.Page) -> float:
    """Úhel řádků na stránce (radiány, 0 = vodorovně zleva doprava): součet směrů účaří vážený délkou řádku."""
    sx = sy = 0.0
    for ln in bp.lines:
        x0, y0, x1, y1 = ln.base
        sx, sy = sx + (x1 - x0), sy + (y1 - y0)
    if not sx and not sy:
        return math.radians(-bp.turn)
    return math.atan2(sy, sx)


def plain_why(reason: str) -> str:
    """Stopa OCR-boy „„/“: motory / / ∅“ → věta pro člověka u kontroly („motory se neshodly: jeden četl „/“, druhý nic“)."""
    m = bpage.AB.match(reason)
    if not m:
        return reason
    a, b = (("nic" if x.strip() in ("∅", "") else f"„{x.strip()}“") for x in (m.group(2), m.group(3)))
    return f"motory se neshodly: jeden četl {a}, druhý {b}" + (" (rozhodl další důkaz)" if "rozhodl důkaz" in reason else "")


def _corners(box) -> list:
    x0, y0, x1, y1 = box
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def words_of(bp: bpage.Page, fr: Frame) -> list[BWord]:
    out: list[BWord] = []
    for ln in bp.lines:
        boxes = []
        for w in ln.words:
            q = w.quad
            boxes.append(fr.box_to_frame([(q[k], q[k + 1]) for k in range(0, 8, 2)]))
        if not boxes:
            continue
        y0, y1 = median(b[1] for b in boxes), median(b[3] for b in boxes)       # řádek na jednu výšku
        if y1 - y0 < 1.0:
            y1 = y0 + max(1.0, ln.size * 0.7)
        for w, b in zip(ln.words, boxes):
            why = [plain_why(x) for x in w.why]
            for f in ln.flags:                                     # řádek, kde nesedí počet znaků s obrazem
                if f in bpage.LINE_FLAGS and bpage.LINE_FLAGS[f] not in why:
                    why.append(bpage.LINE_FLAGS[f])
            pb = w.rect
            out.append(BWord(w.text, b[0], y0, max(b[2], b[0] + 0.5), y1, w.bold, float(ln.size or 0) or (y1 - y0),
                             bool(w.uncertain), w.alt, "; ".join(why) if w.uncertain else "",
                             (pb[0], pb[1], pb[2], pb[3])))
    return out


def grids_of(bp: bpage.Page, fr: Frame, skew: float) -> list[dict]:
    """Tabulky OCR-boy jako mřížky pro conv_layout ({"ys": […], "xs": […]} v rámci čtení). Hranice sloupců a řádků jsou
    mediány okrajů buněk; tabulka, která nedá rostoucí hranice, se vynechá (slova pak zpracuje hledání tabulek bez linek)."""
    if abs(skew) > MAX_SKEW:
        return []
    out = []
    for t in bp.cells:
        rows, cols = t["radku"], t["sloupcu"]
        if rows < 2 or cols < 2:
            continue
        cells = [(r, c, rs, cs, fr.box_to_frame(_corners(box))) for r, c, rs, cs, box in t["bunky"]]
        xs, ys = [], []
        for j in range(cols):
            starts = [b[0] for r, c, rs, cs, b in cells if c == j]
            if not starts:
                break
            xs.append(median(starts))
        for i in range(rows):
            starts = [b[1] for r, c, rs, cs, b in cells if r == i]
            if not starts:
                break
            ys.append(median(starts))
        if len(xs) != cols or len(ys) != rows:
            continue
        xs.append(max(b[2] for r, c, rs, cs, b in cells))
        ys.append(max(b[3] for r, c, rs, cs, b in cells))
        if all(b - a > 2.0 for a, b in zip(xs, xs[1:])) and all(b - a > 2.0 for a, b in zip(ys, ys[1:])):
            out.append({"ys": ys, "xs": xs})
    return out


def _pictures(page: pymupdf.Page, bp: bpage.Page, fr: Frame) -> list[tuple[float, Picture]]:
    """Razítka a podpisy jako obrázky (výřez stránky); OCR-boy text uvnitř nečte."""
    out = []
    for kind, box in bp.marks:
        r = (pymupdf.Rect(box) + (-6, -6, 6, 6)) & page.rect
        if r.is_empty or r.width < 8 or r.height < 8:
            continue
        pix = page.get_pixmap(dpi=CROP_DPI, clip=r, alpha=False)
        y = fr.box_to_frame(_corners(box))[1]
        out.append((y, Picture(pix.tobytes("png"), r.width, r.height, MARK_NAMES.get(kind, "razítko"), (r.x0, r.y0, r.x1, r.y1))))
    return out


def page_from_boy(page: pymupdf.Page, bp: bpage.Page) -> Page:
    """Stránka přečtená OCR-boy → bloky převodu (odstavce, tabulky, razítka) s rámečky v bodech stránky."""
    angle = reading_angle(bp)
    fr = Frame(angle, page.rect)
    quarter = round(angle / (math.pi / 2)) * (math.pi / 2)
    words = words_of(bp, fr)
    items, warnings = conv_layout.page_blocks(words, grids_of(bp, fr, angle - quarter), fr.width)
    r = page.rect
    for _y, b in items:
        if getattr(b, "box", None):                                # obal otočeného bloku nesmí přečnívat přes stránku
            x0, y0, x1, y1 = fr.box_to_page(b.box)
            b.box = (max(r.x0, x0), max(r.y0, y0), min(r.x1, x1), min(r.y1, y1))
    items += _pictures(page, bp, fr)
    color, why, _st = ocrboy_out.grade(bp)
    if color != "zelená":
        warnings.insert(0, f"OCR-boy: {color} – {why}")
    for note in ocrboy_out.notes_of(bp):
        if note not in warnings:
            warnings.append(note)
    items.sort(key=lambda it: it[0])
    out = Page([b for _y, b in items], "ocrboy", warnings, (page.rect.width, page.rect.height))
    out.unsure = sum(1 for w in words if w.uncertain)
    return out


def read(path: str, doc: pymupdf.Document, todo: list[int], tool, profile: str = "rychly", *, locked: bool = False,
         in_memory: bool = False, say=None) -> tuple[dict, dict]:
    """Nechá OCR-boy přečíst strany `todo` dokumentu → ({index strany: ocrboy_page.Page}, údaje o běhu).
    OCR-boy dostane původní soubor, jen když to jde (bez hesla, PDF na disku, strany bez staré textové vrstvy); jinak
    dočasnou kopii čtených stran bez hesla a bez textu. Chyba OCR-boy → ocrboy.OcrBoyError (volající čte nouzově sám)."""
    say = say or (lambda *_a, **_k: None)
    strip = {i for i in todo if doc[i].get_text("words")}           # stará vrstva (skenovací aplikace): číst z obrazu
    tmp = None
    if locked or in_memory or strip:
        tmp = tempfile.mkdtemp(prefix="pdfboy-ocrvstup-")
        part = pymupdf.open()
        for i in todo:
            part.insert_pdf(doc, from_page=i, to_page=i)
        for k, i in enumerate(todo):
            if i in strip:
                strip_text(part[k])
        src = os.path.join(tmp, "strany.pdf")
        part.save(src)
        part.close()
        numbers = list(range(len(todo)))
    else:
        src, numbers = path, list(todo)
    results: dict[int, bpage.Page] = {}
    rep = {"strany": [], "ocrboy": {"profil": profile, "cesta": tool.cli, "verze": tool.version}}
    seen = pymupdf.open(src) if tmp else doc
    try:
        ocrboy_out._read(tool, src, numbers, todo, seen, doc, set(), profile, results, rep, say, None)
    finally:
        if tmp:
            seen.close()
            shutil.rmtree(tmp, ignore_errors=True)
    return results, rep["ocrboy"]


__all__ = ["page_from_boy", "read", "reading_angle", "Frame", "BWord", "ocrboy"]
