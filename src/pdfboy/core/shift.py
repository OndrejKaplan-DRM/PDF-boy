"""Místo pro řádky navíc: co leží pod odstavcem, se na straně posune níž, dokud nenarazí na volné místo (D-143).

Text se nepřepisuje. V obsahu strany se jen změní, kam se kreslí: písmena dostanou jinou výšku nad účařím, čáry jiné souřadnice, obrázky
posun. Písmo, mezery, podtržení i znění pro čtečky proto zůstanou, jak byly. Posouvá se celý kus strany stejně, a když to nejde
(rámeček, pole, vedlejší buňky, patička, plná strana), nestane se nic. Po posunu se porovná každé písmeno i obraz strany."""
from __future__ import annotations

import re
from typing import NamedTuple

import pymupdf

from . import annots, atop, paper, reflow
from .leading import number, operators, said

EVERYWHERE = (-1e6, -1e6, 1e6, 1e6)
POINTS = {b"re": 1, b"m": 1, b"l": 1, b"c": 3, b"v": 2, b"y": 2}     # kolik bodů má operátor cesty (obdélník jen roh)
STROKED = {b"S", b"s", b"B", b"B*", b"b", b"b*"}
PAINTED = STROKED | {b"f", b"F", b"f*"}
MARGIN = 24                                                          # kolik bodů má dole na straně zůstat volných
FOOTER = re.compile(r"\W*(\d+|[ivxlc]+|(strana|stránka|str\.|page|list)\b.*)\W*", re.I)
FOLLOWS = {pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_POPUP, pymupdf.PDF_ANNOT_HIGHLIGHT, pymupdf.PDF_ANNOT_UNDERLINE,
           pymupdf.PDF_ANNOT_SQUIGGLY, pymupdf.PDF_ANNOT_STRIKE_OUT}


class Stuck(ValueError):
    """Tenhle kus strany posunout nejde."""


class Zone(NamedTuple):
    """Kus strany, který se posune (ve směru řádku): zleva, doprava, účaří posledního řádku odstavce a jeho velikost písma, spodek kusu
    a kam až je pod ním volno."""
    x0: float
    x1: float
    y: float
    size: float
    bottom: float
    free: float

    def writes(self, x: float, y: float) -> bool:
        return self.x0 - 1 <= x <= self.x1 + 1 and self.y + 0.3 * self.size < y <= self.bottom

    def holds(self, r: tuple) -> bool:
        """Leží v něm obrys celý? Podtržení posledního řádku odstavce do něj nepatří."""
        return (self.x0 - 1 <= r[0] and r[2] <= self.x1 + 1 and self.y + 0.15 * self.size - 0.5 <= r[1] and r[3] <= self.bottom + 0.5
                and r[3] > self.y + 0.35 * self.size)

    def frames(self, r: tuple) -> bool:
        """Je to výřez, ve kterém je jen posouvaný text? Bývá o kousek větší než on."""
        return self.x0 - 12 <= r[0] and r[2] <= self.x1 + 12 and self.y - 1 <= r[1] and r[3] <= self.free and r[3] > self.y + 0.35 * self.size


def _hull(pts: list, spare: float = 0) -> tuple:
    xs, ys = [p.x for p in pts], [p.y for p in pts]
    return min(xs) - spare, min(ys) - spare, max(xs) + spare, max(ys) + spare


def _meet(a: tuple, b: tuple) -> tuple:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def _back(m: pymupdf.Matrix, down: float) -> tuple[float, float]:
    """Posun o `down` dolů (ve směru řádku) v souřadnicích, které na stranu převádí matice m."""
    det = m.a * m.d - m.b * m.c
    if abs(det) < 1e-9:
        raise Stuck("matice")
    return -m.c * down / det, m.a * down / det


class _Walk:
    """Projde obsah strany a sleduje, kam se právě kreslí. Bez `zone` jen sbírá obrysy všeho, co není text (`boxes`); se `zone` skládá
    nový obsah, ve kterém je všechno z ní o `down` níž."""
    START = {"wide": 1.0, "rise": 0.0, "put": 0.0, "size": 0.0, "scale": 1.0, "lead": 0.0, "clip": EVERYWHERE}
    UNIT = [pymupdf.Point(p) for p in ((0, 0), (1, 0), (0, 1), (1, 1))]

    def __init__(self, page, level: pymupdf.Matrix, zone: Zone | None = None, down: float = 0.0):
        self.zone, self.down, self.data = zone, down, page.read_contents()
        self.boxes: list[tuple] = []
        self.edits: list[tuple[int, int, bytes]] = []                # (od, do, co tam má být)
        self.shapes = self._shapes(page)
        self.now, self.stack = {**self.START, "ctm": ~paper.to_pdf(page) * level}, []
        self.path: list[tuple[list, list]] = []                      # části cesty: (body na straně, [(kde v obsahu je x, kde y)])
        self.clipping, self.mine = False, False
        self._line(pymupdf.Matrix(1, 1))
        inline = 0
        for op, start, end, args in operators(self.data):
            if op == b"BI":
                inline = start
            elif op == b"ID":                                        # obrázek zapsaný přímo v obsahu; `end` je až za jeho daty
                self._thing(self.UNIT, inline, end)
            else:
                self._step(op, start, end, args)

    def _shapes(self, page) -> dict[bytes, list]:
        """Jméno obrázku nebo vnořeného obsahu → jeho rohy v jednotkách, ve kterých se kreslí."""
        doc, out = page.parent, {im[7].encode(): self.UNIT for im in page.get_images(full=True) if not im[9]}
        for x, name, owner, box in doc.get_page_xobjects(page.number):
            if not owner and name.encode() not in out:
                kind, own = doc.xref_get_key(x, "Matrix")
                nums = [number(t) for t in own.strip("[]").encode().split()] if kind == "array" else []
                box, turn = pymupdf.Rect(box), pymupdf.Matrix(*nums) if len(nums) == 6 else pymupdf.Matrix(1, 1)
                out[name.encode()] = [p * turn for p in (box.tl, box.tr, box.bl, box.br)]
        return out

    def content(self) -> bytes:
        out, done = [], 0
        for a, b, new in sorted(self.edits, key=lambda e: e[:2]):
            out += [self.data[done:a], new]
            done = b
        return b"".join([*out, self.data[done:]])

    def _line(self, m: pymupdf.Matrix) -> None:
        """Pero stojí na začátku řádku."""
        self.line, self.fresh, self.kern = m, True, 0.0

    def _step(self, op: bytes, start: int, end: int, args: list) -> None:
        now, val = self.now, [self.data[a:b] for a, b in args[-6:]]
        if op == b"q":
            self.stack.append(dict(now))
        elif op == b"Q":
            self.now = self.stack.pop() if self.stack else now
        elif op == b"cm" and len(val) == 6:
            now["ctm"] = pymupdf.Matrix(*map(number, val)) * now["ctm"]
        elif op == b"w" and val:
            now["wide"] = number(val[-1])
        elif op in POINTS and len(args) >= (4 if op == b"re" else 2 * POINTS[op]):
            self._draw(op, args)
        elif op in (b"W", b"W*"):
            self.clipping = True
        elif op in PAINTED or op == b"n":
            self._paint(op)
        elif op == b"Do" and val and val[-1][1:] in self.shapes:
            self._thing(self.shapes[val[-1][1:]], args[-1][0], end)
        elif op == b"sh":
            self._thing(None, args[-1][0] if args else start, end)
        else:
            self._text(op, args, val)

    # ---------- čáry, plochy, výřezy a obrázky ----------
    def _draw(self, op: bytes, args: list) -> None:
        spots = args[-4:] if op == b"re" else args[-2 * POINTS[op]:]
        nums = [number(self.data[a:b]) for a, b in spots]
        if op == b"re":
            x, y, w, h = nums
            pts, spots = [(x, y), (x + w, y), (x, y + h), (x + w, y + h)], spots[:2]
        else:
            pts = list(zip(nums[::2], nums[1::2]))
        if op in (b"re", b"m") or not self.path:
            self.path.append(([], []))
        self.path[-1][0].extend(pymupdf.Point(p) * self.now["ctm"] for p in pts)
        self.path[-1][1].extend(zip(spots[::2], spots[1::2]))

    def _paint(self, op: bytes) -> None:
        now, m, painted = self.now, self.now["ctm"], op != b"n"
        wide = 0.5 * now["wide"] * abs(m.a * m.d - m.b * m.c) ** 0.5 if op in STROKED else 0
        for pts, spots in self.path:
            r = _hull(pts, max(wide, 0.05))
            if self.zone is None:
                self._seen(r if painted else None)
            elif painted and self.zone.holds(r) or self.clipping and self.zone.frames(r):
                self._carry(spots, *_back(m, self.down))
                if painted:
                    self._still_seen(r[3])
        if self.clipping and self.path:
            r = _hull([p for pts, _spots in self.path for p in pts])
            down = self.down if self.zone is not None and self.zone.frames(r) else 0
            now["clip"] = _meet(now["clip"], (r[0], r[1] + down, r[2], r[3] + down))
        self.path, self.clipping = [], False

    def _carry(self, spots: list, dx: float, dy: float) -> None:
        for spot in spots:
            for (a, b), d in zip(spot, (dx, dy)):
                if abs(d) > 1e-6:
                    self.edits.append((a, b, said(number(self.data[a:b]) + d)))

    def _seen(self, r: tuple | None) -> None:
        """Zapíše si, co je z obrysu vidět."""
        if r is not None:
            r = _meet(r, self.now["clip"])
            if r[0] < r[2] and r[1] < r[3]:
                self.boxes.append(r)

    def _still_seen(self, y: float) -> None:
        """Výřez, který se neposouvá, nesmí posunutou věc uříznout."""
        if y <= self.now["clip"][3] + 0.5 < y + self.down:
            raise Stuck("výřez")

    def _thing(self, corners: list | None, start: int, end: int) -> None:
        """Obrázek, vnořený obsah nebo přechod barev (bez rohů: vyplní celý výřez)."""
        m = self.now["ctm"]
        r = _meet(self.now["clip"], EVERYWHERE if corners is None else _hull([p * m for p in corners]))
        if self.zone is None:
            self._seen(r)
        elif self.zone.holds(r):
            dx, dy = _back(m, self.down)
            self.edits += [(start, start, b" q 1 0 0 1 " + said(dx) + b" " + said(dy) + b" cm "), (end, end, b" Q ")]
            self._still_seen(r[3])

    # ---------- text ----------
    def _text(self, op: bytes, args: list, val: list) -> None:
        now = self.now
        if op == b"BT":
            self._line(pymupdf.Matrix(1, 1))
        elif op == b"T*":
            self._line(pymupdf.Matrix(1, 0, 0, 1, 0, -now["lead"]) * self.line)
        elif not val:
            return
        elif op == b"Tm" and len(val) == 6:
            self._line(pymupdf.Matrix(*map(number, val)))
        elif op in (b"Td", b"TD") and len(val) > 1:
            x, y = map(number, val[-2:])
            if op == b"TD":
                now["lead"] = -y
            self._line(pymupdf.Matrix(1, 0, 0, 1, x, y) * self.line)
        elif op == b"TL":
            now["lead"] = number(val[-1])
        elif op == b"Tf":
            now["size"] = number(val[-1])
        elif op == b"Tz":
            now["scale"] = number(val[-1]) / 100
        elif op == b"Ts":
            now["rise"] = now["put"] = number(val[-1])
        elif op == b"Tj":
            self._show(args[-1][0])
        elif op == b"TJ":
            self._show(next((a for a, b in reversed(args) if self.data[a:b] == b"["), args[0][0]))
        elif op in (b"'", b'"') and self.zone is not None:           # leading.mend je převádí na Td a Tj
            raise Stuck("zápis textu")

    def _show(self, at: int) -> None:
        """Text se posune výškou nad účařím (Ts): pero ani nic za textem se nehne. Nakloněné písmo potřebuje i posun do strany."""
        now, zone = self.now, self.zone
        if zone is None:
            return
        m = self.line * now["ctm"]
        if self.fresh:                                               # dál na řádku už se neví, kde přesně pero stojí; patří k jeho začátku
            spot = pymupdf.Point(0, now["rise"]) * m
            self.mine, self.fresh = zone.writes(spot.x, spot.y), False
            if self.mine:
                self._still_seen(spot.y)
        along, up = _back(m, self.down) if self.mine else (0.0, 0.0)
        new = b""
        if abs(now["rise"] + up - now["put"]) > 1e-6:
            now["put"] = now["rise"] + up
            new += said(now["put"]) + b" Ts "
        if abs(along - self.kern) > 1e-4:
            if not now["size"] or not now["scale"]:
                raise Stuck("nakloněné písmo")
            new += b"[" + said((self.kern - along) * 1000 / now["size"] / now["scale"]) + b"] TJ "
            self.kern = along
        if new:
            self.edits.append((at, at, b" " + new))


# ---------- co se posune ----------
def _plan(page, par: reflow.Paragraph, need: float, rows: list[reflow.Row], other: list[tuple]) -> Zone | None:
    """Najde pod odstavcem nejbližší volné místo vysoké aspoň `need`; posune se všechno, co leží nad ním. `rows` = řádky téhož směru,
    `other` = obrysy ostatního: text jiným směrem, čáry, plochy, obrázky."""
    last, level = par.rows[-1], par.rows[0].level
    size, above, top = last.size, last.y + 0.3 * last.size, last.foot()
    sheet = ((page.rect * page.derotation_matrix).normalize() * level).normalize()
    things = [(r.y - 0.95 * max(w["style"]["size"] for w in r.words), r.foot(), r.x0, r.x1, r) for r in rows if r.y > above]
    frames = []                                                      # spodky toho, co začíná už nad koncem odstavce (rámeček, podklad)
    for what, boxes in (("", other), ("pevné", _firm(page, level))):
        for x0, y0, x1, y1 in boxes:
            if y1 > top + 0.1 * size:
                (things if y0 >= last.y + 0.15 * size else frames).append((y0, y1, x0, x1, what))
    things.sort(key=lambda t: t[:2])
    x0, x1, limit, again = par.left, max(par.right, par.rows[0].x1), sheet.y1 - MARGIN, True
    while again:
        again, bottom, free = False, top, limit
        for y0, y1, a, b, what in things:
            if b < x0 - 1 or a > x1 + 1:
                continue
            if y0 - bottom >= need + 0.4 * size:
                free = min(free, y0)
                break
            if what == "pevné" or isinstance(what, reflow.Row) and _footer(what, sheet, bottom):
                return None
            bottom = max(bottom, y1)
            if a < x0 - 1 or b > x1 + 1:
                x0, x1, again = min(a, x0), max(b, x1), True
                break
    for _y0, y1, a, b, _what in frames:
        if b >= x0 - 1 and a <= x1 + 1:
            if top + 0.5 * size < y1 < bottom - 1:                   # končí uprostřed posouvaného kusu
                return None
            if y1 >= bottom - 1:
                free = min(free, y1)
    if bottom <= top or free - bottom < need + (0.4 * size if free < limit else 0):
        return None
    for r in rows:
        beside = r.x1 < x0 - 1 or r.x0 > x1 + 1
        if beside and top < r.y <= bottom and r.wide() < 12 * r.size:
            return None                                              # vedlejší buňka by zůstala výš než ta, ke které patří
        if not beside and (r.x1 < par.left - 1 or r.x0 > par.right + 1) and par.rows[0].y - par.step < r.y <= above:
            return None                                              # vedlejší sloupec by se přetrhl
    return Zone(x0, x1, last.y, size, bottom, free)


def _firm(page, level) -> list[tuple]:
    """Poznámky a pole, které se s textem neposouvají: razítko, podpis, kresba, značka začernění, pole formuláře."""
    turn, pen = page.derotation_matrix * level, annots.KINDS["highlight"]
    notes = [a.rect for a in page.annots() or () if a.type[0] not in FOLLOWS and not (a.type[0] == pymupdf.PDF_ANNOT_INK and a.info.get("subject") == pen)]
    return [tuple((pymupdf.Rect(r) * turn).normalize()) for r in [*notes, *(w.rect for w in page.widgets() or ())]]


def _footer(row: reflow.Row, sheet, bottom: float) -> bool:
    """Patička nebo číslo strany: má být na všech stranách stejně vysoko."""
    if row.y < sheet.y0 + 0.86 * sheet.height:
        return False
    return bool(FOOTER.fullmatch(" ".join(w["text"] for w in row.words))) or row.y - 0.95 * row.size - bottom > 0.5 * row.size


def make_room(page, par: reflow.Paragraph, need: float, every: list[dict]) -> atop.Track | None:
    """Posune obsah strany pod odstavcem o `need` bodů níž. Vrací, kde stála a kde teď stojí posunutá slova (kvůli odkazům a zvýraznění).
    None = nejde to a strana je beze změny. `every` = řádky strany (`retype.lines`)."""
    doc, level, way, need = page.parent, par.rows[0].level, par.rows[0].dir, round(need, 2)
    rows = reflow.rows_of([ln for ln in every if ln["dir"] == way and not ln["skew"]], level)
    other = [tuple((pymupdf.Rect(w["style"]["bbox"]) * level).normalize()) for ln in every if ln["dir"] != way or ln["skew"] for w in ln["words"]]
    try:
        zone = _plan(page, par, need, rows, other + _Walk(page, level).boxes)
        new = zone and _Walk(page, level, zone, need).content()
    except Stuck:
        return None
    if not new:
        return None
    was = doc.xref_get_key(page.xref, "Contents")[1]
    letters, look = _letters(page), _look(page, level, need)
    own = doc.get_new_xref()                                         # starý obsah může mít společný víc stran
    doc.update_object(own, "<<>>")
    doc.xref_set_key(page.xref, "Contents", f"{own} 0 R")
    doc.update_stream(own, new, new=True)
    if not _only_lower(letters, _letters(page), level, zone, need) or not _same(look, _look(page, level, need), zone, need):
        doc.xref_set_key(page.xref, "Contents", was)
        return None
    track, moved = atop.Track(level), [r for r in rows if zone.writes(r.x0, r.y)]
    track.old = [(w, r.y) for r in moved for w in r.words]
    track.new = [atop.Spot([w], w["x0"], w["x1"], r.y + need) for r in moved for w in r.words]
    return track


# ---------- zkouška ----------
def _letters(page) -> list[tuple]:
    return [(gid, x, y) for sp in page.get_texttrace() for _u, gid, (x, y), _box in sp["chars"]]


def _only_lower(before: list, after: list, level, zone: Zone, need: float) -> bool:
    """Každé písmeno zóny je přesně o `need` níž a všechna ostatní stojí, kde stála."""
    if len(before) != len(after):
        return False
    for (g, x, y), (h, a, b) in zip(before, after):
        p, q = pymupdf.Point(x, y) * level, pymupdf.Point(a, b) * level
        if g != h or abs(q.x - p.x) > 0.02 or abs(q.y - p.y - need * zone.writes(p.x, p.y)) > 0.02:
            return False
    return True


def _zoom(need: float) -> float:
    """Měřítko obrazu, ve kterém posun vyjde na celé body."""
    return max(1, round(2 * need)) / need


def _look(page, level, need: float) -> pymupdf.Pixmap:
    return page.get_pixmap(matrix=page.derotation_matrix * level * pymupdf.Matrix(_zoom(need), _zoom(need)), annots=False)


def _same(before, after, zone: Zone, need: float) -> bool:
    """Je na obrazu strany níž opravdu jen zóna a jinak se nic nezměnilo? Kolem její horní hranice se neměří: háčky prvního posunutého
    řádku tam sahají mezi spodky písmen odstavce."""
    if (before.width, before.height, before.n) != (after.width, after.height, after.n):
        return False
    zoom, n, wide, a, b = _zoom(need), before.n, before.stride, before.samples, after.samples
    move, skip = round(need * zoom), round(0.35 * zone.size * zoom)
    left, right = (max(0, min(before.width, round(x * zoom) - before.x)) * n for x in (zone.x0 - 2, zone.x1 + 2))
    top, bottom, free = (max(0, min(before.height, round(y * zoom) - before.y)) for y in (zone.y + 0.25 * zone.size, zone.bottom + 1, zone.free))

    def differ(y: int, was: int, x0: int, x1: int) -> bool:
        p, q = a[was * wide + x0:was * wide + x1], b[y * wide + x0:y * wide + x1]
        return p != q and max(abs(i - j) for i, j in zip(p, q)) > 60
    for y in range(before.height):
        if differ(y, y, 0, left) or differ(y, y, right, before.width * n):
            return False
        if abs(y - top) <= skip or abs(y - top - move) <= skip:
            continue
        if y < top or y >= bottom + move:
            was = y
        else:                                                        # uvolněné místo vypadá jako to volné, které posun spotřeboval
            was = y - move if y >= top + move else min(bottom + y - top, max(bottom, free - 1), before.height - 1)
        if differ(y, was, left, right):
            return False
    return True
