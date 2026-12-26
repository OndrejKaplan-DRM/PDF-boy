"""Slova, která na straně nekreslí písmo: jsou vidět jen v obrázku, nebo je něco zakrývá (D-137).

Přečtený sken má text dvakrát. Písmena, která člověk vidí, jsou součást obrázku; hledá a kopíruje se vrstva, která vidět není. Oprava
textu by vyměnila jen tu vrstvu a nové slovo vytiskla přes původní.

Poznat se to musí podle toho, co je vidět, ne podle toho, jak je text zapsaný: skutečné soubory ho schovávají neviditelným písmem,
průhledným písmem, pod obrázkem, nebo ho mají jen jako náhradní text obrázku (ActualText) a písmena v něm nejsou žádná. Jasné případy
rozhodne výpis písma. O ostatních rozhodne zkouška: kde se strana nezmění, když se z ní text odstraní, tam písmo nic nekreslí."""
from __future__ import annotations

from bisect import bisect_left, bisect_right

import pymupdf

NEAR = 0.3                                                         # o kolik bodů se smí lišit místo téhož písmene ve dvou výpisech
STEP = 24                                                          # rozdíl barvy (z 255), který oko ještě pozná
PART = 0.25                                                        # tolik ze šířky slova musí být vidět, aby se bralo jako napsané
SHARP, MOST = 14, 4_000_000                                        # nejmenší výška slova ve zkoušce a nejvíc bodů obrazu


class InPicture(ValueError):
    """Opravované slovo je jen v obrázku; nové by se vytisklo přes něj."""

    def __init__(self):
        super().__init__("Tenhle text je součást obrázku (naskenované strany), nebo ho něco zakrývá. Nové znění by se vytisklo přes "
                         "původní, proto ho opravit nejde. Pomůže Začernit oblast a správné znění připsat psacím strojem (T).")


def unprinted(page, words: list[tuple]) -> list[tuple]:
    """Která ze slov [(směr, slovo z `retype.lines`)] na straně nekreslí písmo. Stranu nemění."""
    if not words:
        return []
    drawn, boxes = _drawn(page), [_box(d, w) for d, w in words]
    over = _painted_over(page, boxes)
    gone, doubt = set(), []
    for k, (_d, w) in enumerate(words):
        found = [hit for _c, at in w["raw"] if (hit := _letter(drawn, at))]
        if 2 * sum(not seen for _n, seen in found) > len(found):
            gone.add(k)
        elif 2 * len(found) < len(w["raw"]) or over[k] > min(found)[0]:
            doubt.append(k)                                        # písmena ve výpisu nejsou, nebo se přes ně kreslilo něco dalšího
    if doubt:
        parts = _shown(page, [boxes[k] for k in doubt])
        gone |= {k for k, part in zip(doubt, parts) if part < PART}
    return [pair for k, pair in enumerate(words) if k in gone]


def _box(d, w: dict) -> pymupdf.Rect:
    """Kde slovo leží na straně (souřadnice slova jsou ve směru řádku)."""
    return (pymupdf.Rect(w["x0"], w["y0"], w["x1"], w["y1"]) * ~pymupdf.Matrix(d[0], -d[1], d[1], d[0], 0, 0)).normalize()


def _around(boxes: list) -> pymupdf.Rect:
    area = pymupdf.Rect(pymupdf.EMPTY_RECT())
    for box in boxes:
        area |= box
    return area + (-1, -1, 1, 1)


def _painted_over(page, boxes: list) -> list[int]:
    """Kolikátý v pořadí je poslední obrázek nebo kresba přes střed každého slova (-1 = žádný)."""
    out, spots = [-1] * len(boxes), sorted(((b.y0 + b.y1) / 2, (b.x0 + b.x1) / 2, k) for k, b in enumerate(boxes))
    for n, (kind, (x0, y0, x1, y1)) in enumerate(page.get_bboxlog()):
        if not kind.endswith("text"):
            for _y, x, k in spots[bisect_left(spots, (y0,)):bisect_right(spots, (y1, 1e9))]:
                if x0 <= x <= x1:
                    out[k] = n
    return out


def _drawn(page) -> dict[tuple, list]:
    """Písmena podle místa: (x, y) na celé body → [(x, y, kolikáté v pořadí kreslení, je vidět)]."""
    out: dict[tuple, list] = {}
    for span in page.get_texttrace():
        seen = span["type"] != 3 and span["opacity"] > 0           # 3 = neviditelné písmo
        for _code, _shape, (x, y), _b in span["chars"]:
            out.setdefault((round(x), round(y)), []).append((x, y, span["seqno"], seen))
    return out


def _letter(drawn: dict, at) -> tuple[int, bool] | None:
    """(pořadí kreslení, je vidět) písmene na místě at. Je-li tam nakreslené víckrát (tučné z obyčejného), platí to viditelné."""
    x, y = at
    same = [(n, seen) for a in {round(x - NEAR), round(x + NEAR)} for b in {round(y - NEAR), round(y + NEAR)}
            for px, py, n, seen in drawn.get((a, b), ()) if abs(px - x) < NEAR and abs(py - y) < NEAR]
    return max(same, key=lambda hit: hit[::-1], default=None)


def _shown(page, boxes: list) -> list[float]:
    """Jak velká část každého slova zmizí z obrazu, když se ze strany odstraní text. Zkouší se na kopii."""
    from .ocr_common import strip_text
    from .redact import _bare
    with _bare(page) as copy:
        view = View(copy, boxes, SHARP / min(max(1.0, min(box.width, box.height)) for box in boxes))
        strip_text(copy)
        return view.changed(copy)


class View:
    """Obraz strany (bez poznámek) kolem `boxes`, se kterým se strana porovná po změně."""

    def __init__(self, page, boxes: list, zoom: float = 2.0):
        self.boxes = [(box * page.rotation_matrix).normalize() for box in boxes]
        self.area = _around(self.boxes)
        self.zoom = min(max(2.0, zoom), (MOST / max(1.0, self.area.get_area())) ** 0.5)
        self.old = self._look(page)

    def _look(self, page) -> pymupdf.Pixmap:
        return page.get_pixmap(matrix=pymupdf.Matrix(self.zoom, self.zoom), clip=self.area, alpha=False, annots=False)

    def changed(self, page) -> list[float]:
        """Jak velká část každého místa teď vypadá jinak."""
        old, new = self.old.samples, self._look(page).samples
        return [_changed(old, new, self.old, (box * self.zoom).irect) for box in self.boxes]


class Backdrop:
    """Hlídá, že je nově napsaný text celý vidět. `put` = [(směr, bod na účaří, šířka, velikost, barva)]. Založí se před zápisem."""

    def __init__(self, page, put: list[tuple]):
        self.view, self.words = None, []
        slices = []
        for d, at, wide, size, _color in put:                      # po čtvrtinách výšky písma, ať se pozná i jediné neviditelné písmeno
            n = max(1, round(4 * wide / size))
            self.words.append(n)
            for k in range(n):
                ends = [(at[0] + d[0] * x - d[1] * y, at[1] + d[1] * x + d[0] * y)
                        for x in (k * wide / n, (k + 1) * wide / n) for y in (-0.8 * size, 0.25 * size)]
                xs, ys = zip(*ends)
                slices.append(pymupdf.Rect(min(xs), min(ys), max(xs), max(ys)))
        light = any(0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] > 0.55 for *_place, c in put)
        if slices and (light or max(_painted_over(page, slices)) >= 0):
            self.view = View(page, slices)                         # tmavé písmo na holém papíru vidět je, obyčejná strana se kreslit nemusí

    def shows(self, page) -> bool:
        """Je po zápisu vidět všechno? Dva neviditelné kousky vedle sebe jsou písmeno; jeden bývá mezera u úzkého znaku."""
        if self.view is None:
            return True
        seen, k = [part > 0 for part in self.view.changed(page)], 0
        for n in self.words:
            mine, k = seen[k:k + n], k + n
            if not any(mine) or any(not a and not b for a, b in zip(mine, mine[1:])):
                return False
        return True


def _changed(old: bytes, new: bytes, pix, spot) -> float:
    """V jaké části výřezu se obrazy liší: podíl sloupců nebo řádků, podle toho, čeho je víc (svislá čárka má sloupců málo)."""
    x0, x1 = max(0, spot.x0 - pix.x), min(pix.width, spot.x1 - pix.x)
    y0, y1 = max(0, spot.y0 - pix.y), min(pix.height, spot.y1 - pix.y)
    across, down = set(), 0
    for y in range(y0, y1):
        a, b = y * pix.stride + x0 * pix.n, y * pix.stride + x1 * pix.n
        if old[a:b] != new[a:b]:
            hit = {i // pix.n for i, (u, v) in enumerate(zip(old[a:b], new[a:b])) if abs(u - v) > STEP}
            across |= hit
            down += bool(hit)
    return max(len(across) / max(1, x1 - x0), down / max(1, y1 - y0))
