"""Obrysy písmen na straně: kam který znak opravdu sahá (D-141).

Rámeček písmene, který hlásí text strany, má výšku řádku písma, ne písmene. V těsné sazbě zasahuje do vedlejších řádků, a kdo by podle
něj začerňoval, smazal by nebo zakryl i písmena, kterých se to netýká."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager

import pymupdf

PLAIN = pymupdf.TEXT_PRESERVE_WHITESPACE
ON_SCAN = ("fill-image", "fill-imgmask", "ignore-text")            # obrázky a neviditelný text, který bývá nad nimi
SHELF = 24                                                         # výška pásu, po kterých se hledají písmena blízko pruhu
EDGE = 0.75                                                        # mezera k cizímu písmenu: pruh přesahuje značku o půl bodu (paper.blacken)


@contextmanager
def _as_drawn():
    """PyMuPDF rámečky písem s nízkým řádkem přepočítává na běžnou výšku; po dobu bloku ne."""
    pymupdf.TOOLS.unset_quad_corrections(True)
    try:
        yield
    finally:
        pymupdf.TOOLS.unset_quad_corrections(False)


def lines(page, outlines: bool = False) -> list[dict]:
    """Řádky strany po písmenech; s `outlines` mají písmena místo rámečků obrysy."""
    if not outlines:
        return [ln for b in page.get_text("rawdict", flags=PLAIN)["blocks"] for ln in b.get("lines", ())]
    with _as_drawn():
        return [ln for b in page.get_text("rawdict", flags=PLAIN | pymupdf.TEXT_ACCURATE_BBOXES)["blocks"] for ln in b.get("lines", ())]


def _key(ch: dict) -> tuple:
    return ch["c"], round(ch["origin"][0], 1), round(ch["origin"][1], 1)


class Ink:
    """Obrysy písmen strany; zjistí se, až když je někdo potřebuje."""

    def __init__(self, page):
        self.page = page
        self.boxes: dict[tuple, pymupdf.Rect] | None = None

    def of(self, ch: dict) -> pymupdf.Rect | None:
        """Obrys písmene. Prázdný = písmo tu nic nekreslí, None = neví se."""
        if self.boxes is None:
            self.boxes = {_key(c): pymupdf.Rect(c["bbox"]) for ln in lines(self.page, True) for s in ln["spans"] for c in s["chars"]}
        return self.boxes.get(_key(ch))


def slim(page, rects: list) -> list[pymupdf.Rect]:
    """Pruhy přes text zúžené tak, aby nezakrývaly písmena vedlejších řádků; kde řádky do sebe nezasahují, zůstanou, jak jsou. Na skenu
    taky: neviditelný text nemusí na obrázku přesně sedět a z užšího pruhu by koukal kus slova."""
    rects = [pymupdf.Rect(r) for r in rects]
    pictures = [pymupdf.Rect(box) for kind, box, *_ in page.get_bboxlog() if kind in ON_SCAN]
    shelves, homes = defaultdict(list), defaultdict(list)          # písmena po vodorovných pásech, ať se s každým pruhem nezkouší všechna
    drawn: dict[tuple, tuple] = {}                                 # písmeno → kde je nakreslené
    for ln in lines(page, True):
        for s in ln["spans"]:
            for c in s["chars"]:
                if not c["c"].isspace():
                    box = drawn[_key(c)] = c["bbox"]
                    for shelf in range(int(box[1] // SHELF), int(box[3] // SHELF) + 1):
                        shelves[shelf].append((ln["dir"], c["origin"], s["size"], box))

    for c in (c for ln in lines(page) for s in ln["spans"] for c in s["chars"] if not c["c"].isspace()):
        x, y = (c["bbox"][0] + c["bbox"][2]) / 2, (c["bbox"][1] + c["bbox"][3]) / 2
        homes[int(y // SHELF)].append((x, y, _key(c)))

    def elsewhere(r) -> bool:
        """Kreslí písmo některé z označených písmen mimo jeho rámeček? Zúžený pruh by minul to, co má zmizet, a zakryl by vedlejší řádek."""
        for shelf in range(int(r.y0 // SHELF), int(r.y1 // SHELF) + 1):
            for x, y, key in homes[shelf]:
                if r.x0 < x < r.x1 and r.y0 < y < r.y1 and key in drawn:
                    seen = pymupdf.Rect(drawn[key])
                    if abs(seen) and abs(seen & r) < 0.5 * abs(seen):
                        return True
        return False

    def near(r) -> list[tuple]:
        got = {n[1] + n[3]: n for shelf in range(int(r.y0 // SHELF), int(r.y1 // SHELF) + 1) for n in shelves[shelf]
               if n[3][0] < r.x1 and n[3][2] > r.x0 and n[3][1] < r.y1 and n[3][3] > r.y0}
        return [(d, at, size, pymupdf.Rect(box)) for d, at, size, box in got.values()]
    return [r if any(r.intersects(p) for p in pictures) or elsewhere(r) else _slim(r, near(r + (-EDGE, -EDGE, EDGE, EDGE))) for r in rects]


def _slim(r: pymupdf.Rect, near: list[tuple]) -> pymupdf.Rect:
    own = [n for n in near if abs(n[3]) and abs(n[3] & r) >= 0.5 * abs(n[3])]      # druhé písmeno slitku nemá šířku; i z řádku níž
    if not own:
        return r
    across = 1 if abs(own[0][0][0]) > 0.99 else 0 if abs(own[0][0][1]) > 0.99 else None      # osa napříč řádkem: 1 = svislá
    if across is None or any(abs(n[0][0] - own[0][0][0]) > 0.02 for n in own):
        return r
    here = {round(at[across], 1) for _d, at, _size, _box in own}                             # účaří vlastních písmen
    lo, hi = r[across], r[across + 2]
    mid, first, last = (lo + hi) / 2, min(n[3][across] for n in own), max(n[3][across + 2] for n in own)
    for d, at, size, box in near:
        if abs(d[0] - own[0][0][0]) > 0.02 or any(abs(at[across] - y) < 0.4 * size for y in here):
            continue                                                                          # jiný směr nebo týž řádek
        if (box[across] + box[across + 2]) / 2 < mid:
            lo = max(lo, box[across + 2] + EDGE)
        else:
            hi = min(hi, box[across] - EDGE)
    lo, hi = min(lo, first + 0.3, mid), max(hi, last - 0.3, mid)                              # i s přesahem zakryje vlastní písmena celá
    return pymupdf.Rect(r.x0, lo, r.x1, hi) if across else pymupdf.Rect(lo, r.y0, hi, r.y1)
