"""Co leží na textu, jde s ním: když oprava posune nebo zalomí slova jinam, posunou se s nimi odkazy, zvýraznění, podtržení
a přeškrtnutí (D-131). Text a poznámky PDF nijak nespojuje, spojuje je jen místo na straně; slova, nad kterými poznámka leží,
se proto zjistí podle původního rozložení a poznámka se posadí tam, kde ta slova stojí po opravě."""
from __future__ import annotations

from typing import NamedTuple

import pymupdf

from . import annots, comments, paper

mu = pymupdf.mupdf
MARKUP = ("Highlight", "Underline", "StrikeOut", "Squiggly")
FIRM = ("Widget", "Stamp", "FreeText", "Square", "Circle", "Line", "Ink", "Polygon", "PolyLine")
PEN = 0.86                                                         # tloušťka tahu fixy proti výšce řádku (annots.strokes)
STAYED = "Na opravených řádcích leží pole, razítko nebo kresba. Zůstaly, kde byly; podívej se, jestli sedí."


class Spot(NamedTuple):
    """Slovo po opravě: místo kterých původních slov je (prázdné = přidané navíc), kde na řádku stojí, účaří a zmenšení."""
    of: list
    x0: float
    x1: float
    y: float
    k: float = 1.0


class Piece(NamedTuple):
    """Kus poznámky na jednom řádku: obdélník na neotočené straně, směr řádku, a dokud se nehnul, i jeho původní body."""
    rect: pymupdf.Rect
    level: pymupdf.Matrix
    raw: list | None


class Track:
    """Řádky, kterých se oprava dotkla: slova před opravou [(slovo, účaří řádku)] a po ní, obojí v pořadí čtení."""

    def __init__(self, level: pymupdf.Matrix):
        self.level = level
        self.old: list[tuple[dict, float]] = []
        self.new: list[Spot] = []

    def stays(self) -> bool:
        return len(self.old) == len(self.new) and all(self._still(s, w, y) for s, (w, y) in zip(self.new, self.old))

    def under(self, r: pymupdf.Rect) -> list[int]:
        """Pořadí původních slov, na kterých obdélník (ve směru řádku) leží: aspoň půlkou slova, nebo celý uvnitř něj."""
        return [n for n, (w, y) in enumerate(self.old)
                if min(r.x1, w["x1"]) - max(r.x0, w["x0"]) > 0.5 * min(r.width, w["x1"] - w["x0"])
                and r.y0 < y - 0.2 * w["style"]["size"] < r.y1]

    def follow(self, r: pymupdf.Rect, words: list[int], end: pymupdf.Rect | None = None) -> list[pymupdf.Rect] | None:
        """Kde má poznámka ležet po opravě, po řádcích. `r` je její první kus, `end` poslední (když vede přes konec řádku).
        None = nehnula se; prázdné = slova pod ní zmizela."""
        ids = {id(self.old[n][0]) for n in words}
        mine = [n for n, s in enumerate(self.new) if any(id(w) in ids for w in s.of)]
        if not mine:
            return []
        spots = self.new[mine[0]:mine[-1] + 1]                     # i slova vložená mezi ně
        if len(spots) == len(words) and all(self._still(s, *self.old[n]) for s, n in zip(spots, words)):
            return None
        (a, y), (b, _y) = self.old[words[0]], self.old[words[-1]]
        left, right = r.x0 - a["x0"], (end or r).x1 - b["x1"]      # o kolik poznámka slova přesahuje (kladné vlevo = začíná uvnitř slova)
        out: list[pymupdf.Rect] = []
        for k, s in enumerate(spots):
            x0 = s.x0 + (left if self._whole(s, a) else min(left, 0)) * s.k * (k == 0)
            x1 = s.x1 + (right if self._whole(s, b) else max(right, 0)) * s.k * (k == len(spots) - 1)
            top, bottom = s.y + (r.y0 - y) * s.k, s.y + (r.y1 - y) * s.k
            if out and abs(out[-1].y1 - bottom) < 0.5:
                out[-1].x1 = x1
            else:
                out.append(pymupdf.Rect(x0, top, x1, bottom))
        return out

    @staticmethod
    def _whole(s: Spot, w: dict) -> bool:
        return len(s.of) == 1 and s.of[0] is w and abs((s.x1 - s.x0) - (w["x1"] - w["x0"]) * s.k) < 0.05

    def _still(self, s: Spot, w: dict, y: float) -> bool:
        return self._whole(s, w) and abs(s.x0 - w["x0"]) < 0.05 and abs(s.y - y) < 0.05 and s.k == 1


def follow(page, tracks: list[Track], notes: list[str]) -> None:
    """Posadí odkazy a poznámky strany tam, kam oprava přesunula slova pod nimi. Pole, razítko a kresba zůstanou, kde byly,
    a uživatel se to dozví."""
    tracks = [t for t in tracks if not t.stays()]
    items, changed = page._pdf_page().obj().pdf_dict_gets("Annots"), []
    if not tracks or not items.m_internal:
        return
    to = paper.to_pdf(page)
    for n in range(items.pdf_array_len() - 1, -1, -1):
        o = items.pdf_array_get(n)
        kind = o.pdf_dict_gets("Subtype").pdf_to_name()
        pen = kind == "Ink" and o.pdf_dict_gets("Subj").pdf_to_text_string() == annots.KINDS["highlight"]
        if kind == "Link" or kind in MARKUP or pen:
            pieces = _moved(tracks, [((r * ~to).normalize(), raw) for r, raw in _spots(o, pen)])
            if pieces is not None and kind == "Link":
                _link(items, n, o, pieces, to)
            elif pieces:                                           # zvýraznění, jehož text zmizel, zůstane, kde bylo (může mít komentář)
                (_ink if pen else _quads)(o, pieces, to)
                changed.append(o.pdf_to_num())
        elif kind in FIRM and not o.pdf_dict_gets("IRT").m_internal:
            if any(_left_behind(t, (_rect(o) * ~to * t.level).normalize()) for t in tracks):
                notes.append(STAYED)
    for a in comments.shown(page) if changed else ():
        if a.xref in changed:
            a.update()


def _left_behind(t: Track, r: pymupdf.Rect) -> bool:
    words = t.under(r)
    return bool(words) and t.follow(r, words) is not None


def _rect(o) -> pymupdf.Rect:
    r = o.pdf_dict_gets("Rect").pdf_to_rect()
    return pymupdf.Rect(r.x0, r.y0, r.x1, r.y1).normalize()


def _hull(pts: list[float]) -> pymupdf.Rect:
    return pymupdf.Rect(min(pts[::2]), min(pts[1::2]), max(pts[::2]), max(pts[1::2]))


def _reals(arr) -> list[float]:
    return [arr.pdf_array_get_real(k) for k in range(arr.pdf_array_len())]


def _spots(o, pen: bool) -> list[tuple[pymupdf.Rect, list]]:
    """Kusy poznámky v zápisu PDF: [(obdélník řádku textu, původní body)]."""
    if not pen:
        pts = _reals(o.pdf_dict_gets("QuadPoints"))
        return [(_hull(q), q) for q in (pts[k:k + 8] for k in range(0, len(pts) - 7, 8))] or [(_rect(o), [])]
    ink, wide, out = o.pdf_dict_gets("InkList"), o.pdf_dict_gets("BS").pdf_dict_gets("W").pdf_to_real() / PEN, []
    for k in range(ink.pdf_array_len()):
        pts = _reals(ink.pdf_array_get(k))
        r = _hull(pts)
        along, across = wide / 4, wide / 2                         # tah vede středem řádku a na koncích je zaoblený
        out.append((r + ((-along, -across, along, across) if r.width >= r.height else (-across, -along, across, along)), pts))
    return out


def _moved(tracks: list[Track], spots: list) -> list[Piece] | None:
    """Kusy poznámky po opravě; None = zůstává, jak je."""
    runs: list[list] = []                                          # [řádky opravy, slova, kusy]; kusy na sousedních řádcích jsou jeden rozsah
    for r, raw in spots:
        t, words = next(((t, w) for t in tracks if (w := t.under((r * t.level).normalize()))), (None, []))
        if t and runs and runs[-1][0] is t and words[0] == runs[-1][1][-1] + 1:
            runs[-1][1] += words
            runs[-1][2].append((r, raw))
        else:
            runs.append([t, words, [(r, raw)]])
    out: list[Piece] = []
    hit = False
    for t, words, pieces in runs:
        flat = [(r * t.level).normalize() for r, _raw in pieces] if t else []
        new = t.follow(flat[0], words, flat[-1]) if t else None
        hit = hit or new is not None
        if new is None:
            out += [Piece(r, t.level if t else pymupdf.Matrix(1, 1), raw) for r, raw in pieces]
        else:
            out += [Piece((q * ~t.level).normalize(), t.level, None) for q in new]
    return out if hit else None


def _put_rect(o, r) -> None:
    o.pdf_dict_put_rect(mu.pdf_new_name("Rect"), mu.FzRect(r.x0, r.y0, r.x1, r.y1))


def _link(items, n: int, o, pieces: list[Piece], to) -> None:
    """Odkaz přes konec řádku je víc odkazů: místo má v PDF každý jen jedno. Odkaz, jehož text zmizel, zmizí s ním."""
    if not pieces:
        items.pdf_array_delete(n)
        return
    o.pdf_dict_dels("QuadPoints")
    for p in pieces[1:]:
        twin = o.pdf_copy_dict()
        for key in ("StructParent", "NM"):
            twin.pdf_dict_dels(key)
        _put_rect(twin, (p.rect * to).normalize())
        items.pdf_array_push(items.pdf_get_bound_document().pdf_add_object(twin))
    _put_rect(o, (pieces[0].rect * to).normalize())


def _fill(arr, numbers) -> None:
    while arr.pdf_array_len():
        arr.pdf_array_delete(arr.pdf_array_len() - 1)
    for x in numbers:
        arr.pdf_array_push_real(x)


def _quads(o, pieces: list[Piece], to) -> None:
    pts, whole = [], pymupdf.Rect(pymupdf.EMPTY_RECT())
    for p in pieces:
        q = (p.rect * p.level).normalize().quad * ~p.level * to
        pts += p.raw or [x for c in (q.ul, q.ur, q.ll, q.lr) for x in c]
        whole |= (p.rect * to).normalize()
    _fill(o.pdf_dict_gets("QuadPoints"), pts)
    _put_rect(o, whole)


def _ink(o, pieces: list[Piece], to) -> None:
    ink = o.pdf_dict_gets("InkList")
    _fill(ink, ())
    for p in pieces:
        line = p.raw or [x for c in annots.strokes([p.rect], [p.level])[0][0] for x in pymupdf.Point(c) * to]
        _fill(ink.pdf_array_push_array(len(line)), line)
