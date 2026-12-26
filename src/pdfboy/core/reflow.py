"""Oprava celého odstavce: když se změní délka textu, řádky se zalomí znovu (D-121).

PDF odstavce nezná, má jen písmena na místech. Odstavec se proto pozná podle okrajů, řádkování a hlavně podle toho, že by se první slovo
dalšího řádku na ten předchozí už nevešlo. Kde to jisté není (tabulka, adresa, nadpis), zůstává oprava po řádcích. Hýbe se jen tím, čím
musí: řádky, které oprava nezasáhla, zůstanou beze změny a další se posunou celé tak, jak byly zalomené."""
from __future__ import annotations

import difflib
import re
from statistics import median

import pymupdf

from .atop import Spot, Track
from .faces import model
from .flow import HYPHENS, ITEM

DEEP = re.compile(r"\d{1,3}(\.\d{1,3})+\.?$")                       # číslo podrobnějšího bodu (2.1, 2.1.3.)
LONE = re.compile(r"[kKsSvVzZoOuUaAiI§]|(č|čl|odst|písm|str|p|tel|tj|tzv|cca)\.", re.I)      # tímhle řádek nekončí: patří to k dalšímu slovu
UNIT = re.compile(r"(%|‰|°C|Kč|CZK|EUR|€|tis\.|mil\.|mld\.|ks|kg|g|km|m|cm|mm|ml|l|let|dnů|dní|hod\.|h|min\.)[.,;:)]*")      # tímhle nezačíná, stojí-li před tím číslo
MONTH = re.compile(r"(ledna|února|března|dubna|května|června|července|srpna|září|října|listopadu|prosince)[.,;:)]*")      # ani tímhle, je-li před tím den
SQUEEZE = ((1.0, 1.0), (0.8, 1.0), (0.8, 0.97), (0.8, 0.94), (0.8, 0.91))      # (nejmenší mezera, velikost písma), když pod odstavcem není místo


class Row:
    """Řádek strany ve směru čtení: slova, účaří y, okraje a převažující velikost písma."""

    def __init__(self, words: list[dict], d: tuple, level: pymupdf.Matrix):
        self.words, self.dir, self.level = words, d, level
        self.y = median((w["origin"] * level).y for w in words)
        self.x0, self.x1 = words[0]["x0"], max(w["x1"] for w in words)
        self.y0, self.y1 = min(w["y0"] for w in words), max(w["y1"] for w in words)
        self.size = max(words, key=lambda w: len(w["text"]))["style"]["size"]
        self.gaps = [b["x0"] - a["x1"] for a, b in zip(words, words[1:]) if not a["tight"]]

    def wide(self) -> float:
        return self.x1 - self.x0

    def foot(self) -> float:
        """Kam sahají nejnižší písmena řádku (g, p, y)."""
        return self.y + 0.25 * self.size


def rows_of(lines: list[dict], level) -> list[Row]:
    """Řádky strany (`retype.lines`) jednoho směru shora dolů. Řádek do bloku s velkými mezerami bývá rozseknutý na kusy: patří k sobě."""
    out: list[Row] = []
    for ln in lines:
        row, last = Row(ln["words"], ln["dir"], level), out[-1] if out else None
        if last is not None and ln["block"] == last.block and abs(row.y - last.y) < 0.1 * row.size and 0 < row.x0 - last.x1 < 3 * row.size:
            row = Row(last.words + row.words, row.dir, level)
            out.pop()
        row.block = ln["block"]
        out.append(row)
    return sorted(out, key=lambda r: (r.y, r.x0))


# ---------- co je odstavec ----------
def _below(rows: list[Row], a: Row) -> Row | None:
    """Řádek hned pod a, když je v tomtéž sloupci jediný."""
    near = [b for b in rows if 0.7 * a.size < b.y - a.y < 2.4 * a.size and min(a.x1, b.x1) - max(a.x0, b.x0) > 0.5 * min(a.wide(), b.wide())]
    top = min((b.y for b in near), default=0)
    first = [b for b in near if b.y - top < 0.5 * a.size]
    return first[0] if len(first) == 1 else None


def _in_table(rows: list[Row], a: Row) -> bool:
    """Je řádek z tabulky? Tedy: stojí vedle něj krátký text (částka, další buňka; vedlejší sloupec novin je široký), nebo je v něm
    jedna mezera o hodně větší než ostatní a není to ta za číslem bodu."""
    if any(b is not a and abs(b.y - a.y) < 0.35 * a.size and b.wide() < 12 * a.size for b in rows):
        return True
    gaps = a.gaps[_labelled(a):]
    return len(gaps) > 0 and max(gaps) > max(a.size, 2.2 * median(gaps) if len(gaps) > 1 else 0)


def _head(row: Row) -> float:
    """Šířka prvního slova i s tím, co je k němu přilepené nebo k němu patří (předložka na konci řádku nezůstane)."""
    k = 0
    while k + 1 < len(row.words) and (row.words[k]["tight"] or _glued(row.words[k]["text"], row.words[k + 1]["text"])):
        k += 1
    return row.words[k]["x1"] - row.x0


def _glued(a: str, b: str) -> bool:
    """Patří slova a b na jeden řádek? (předložka a slovo, číslo a jednotka, tisíce v čísle, den a měsíc)"""
    number = re.fullmatch(r"\(?\d{1,3}", a) and re.fullmatch(r"\d{3}([.,;:)]|,\d+)*", b)
    return bool(LONE.fullmatch(a) or number or (a[-1:].isdigit() or a in ("tis.", "mil.", "mld.")) and UNIT.fullmatch(b)
                or re.fullmatch(r"\(?\d{1,2}\.", a) and MONTH.fullmatch(b))


def _full(a: Row, b: Row, right: float) -> bool:
    """Musel se řádek zalomit? Tedy: první slovo dalšího řádku by se na něj už nevešlo."""
    return a.words[-1]["text"][-1:] in HYPHENS or a.x1 + 0.25 * a.size + _head(b) > right - 0.1 * a.size


def _labelled(row: Row) -> bool:
    first = row.words[0]["text"]
    return bool(ITEM.match(first) or DEEP.match(first))


def _ruled(a: Row, b: Row, rules: list) -> bool:
    """Vede mezi řádky čára tabulky? Bývá po buňkách; podtržení leží blíž k účaří."""
    thin = min(a, b, key=Row.wide)
    return sum(max(0, min(r.x1, thin.x1) - max(r.x0, thin.x0)) for r in rules if a.y + 0.28 * a.size < r.y1 and r.y0 < b.y - 0.6 * b.size) > 0.6 * thin.wide()


def _chain(rows: list[Row], pick: Row, rules: list) -> list[Row]:
    """Řádky pod sebou ve stejném sloupci, písmu a řádkování, ke kterým patří pick. Řádkování je nejmenší rozestup v okolí: větší
    je mezera mezi odstavci. Dělí je i čára mezi řádky."""
    def down(a: Row) -> Row | None:
        b = _below(rows, a)
        same = b is not None and abs(a.size - b.size) <= 0.06 * a.size and not _in_table(rows, a) and not _in_table(rows, b)
        return b if same and not _ruled(a, b, rules) else None

    def up(b: Row) -> Row | None:
        return next((a for a in reversed(rows) if 0 < b.y - a.y < 2.6 * b.size and down(a) is b), None)

    steps = []
    for go in (down, up):
        r = pick
        for _ in range(2):
            if (other := go(r)) is None:
                break
            steps.append(abs(other.y - r.y))
            r = other
    out, step = [pick], min(steps, default=0.0)
    while len(out) < 300 and (b := down(out[-1])) and abs(b.y - out[-1].y - step) <= 0.06 * step + 0.3:
        out.append(b)
    while len(out) < 300 and (a := up(out[0])) and abs(out[0].y - a.y - step) <= 0.06 * step + 0.3:
        out.insert(0, a)
    return out


def paragraph(rows: list[Row], pick: Row, rules: list = ()) -> Paragraph | None:
    """Odstavec, do kterého řádek patří, nebo None, když je sám nebo to jisté není. `rules` = vodorovné čáry strany ve směru řádku."""
    chain = _chain(rows, pick, rules)
    if len(chain) < 2:
        return None

    def right_of(some: list[Row]) -> float:                        # pravý okraj podle řádků, které začínají stejně jako tyhle
        return max(r.x1 for r in chain if any(abs(r.x0 - s.x0) <= 0.35 * r.size for s in some))
    parts = [[chain[0]]]
    for row in chain[1:]:
        now = parts[-1]
        shift = row.x0 - now[-1].x0
        new = (not _full(now[-1], row, right_of([now[-1], row])) or _labelled(now[0]) and _labelled(row)
               or (abs(shift) > 0.35 * row.size if len(now) > 1 else shift > 0.35 * row.size and not _labelled(now[0]) or abs(shift) > 8 * row.size))
        parts.append([row]) if new else now.append(row)
    mine = next(p for p in parts if pick in p)
    left, right = mine[-1].x0, right_of(mine)
    words = [w["text"] for r in mine[:-1] for w in r.words]
    if len(mine) < 2 or right - left < 12 * pick.size or len(words) < 3 * (len(mine) - 1) or not any(re.search(r"[^\W\d_]{3}", w) for w in words):
        return None
    full = [r for p in parts for r in p[:-1]]
    even = sum(right - r.x1 < 0.12 * r.size for r in full)
    if len(full) == 1:                                             # jediný plný řádek: do bloku je, když má mezery jiné než ten poslední
        a, b = full[0].gaps, mine[-1].gaps
        flush = bool(a and b) and even == 1 and abs(median(a) - median(b)) > 0.08 * median(b)
    else:
        flush = even >= 2 and even >= 0.7 * len(full)
    return Paragraph(mine, left, right, flush)


def blocks(page, lines: list[dict], picked: list[dict], level_of) -> list:
    """Vybrané řádky po odstavcích: `Paragraph`, nebo sám řádek, když odstavcem není. `level_of` vrací otočení pro směr řádku."""
    out, rows, rules = [], {}, {}
    for ln in picked:
        d = ln["dir"]
        if d not in rows:
            level = level_of(d)
            rows[d] = rows_of([x for x in lines if x["dir"] == d], level)
            boxes = [box for box in drawn(page, level) if box.height < 4 and box.width > 20]
            rules[d] = boxes
        if any(isinstance(b, Paragraph) and any(w is ln["words"][0] for r in b.rows for w in r.words) for b in out):
            continue
        row = next(r for r in rows[d] if any(w is ln["words"][0] for w in r.words))
        out.append(paragraph(rows[d], row, rules[d]) or ln)
    return out


def drawn(page, level) -> list[pymupdf.Rect]:
    """Obrysy čar, ploch a obrázků na straně ve směru řádku."""
    return [(pymupdf.Rect(box) * level).normalize() for kind, box in page.get_bboxlog() if "text" not in kind and "clip" not in kind]


def share(texts: list[str], fresh: list[str]) -> list[list[str]]:
    """Které řádky z políčka patří ke kterému bloku. Řádky navíc (Enter uprostřed) patří k bloku, ve kterém vznikly."""
    out: list[list[str]] = [[] for _ in texts]
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, texts, fresh, autojunk=False).get_opcodes():
        for n in range(b0, b1):
            out[min(a0 + n - b0, max(a0, a1 - 1), len(texts) - 1)].append(fresh[n])
    return out


def floor(page, par: Paragraph, rows: list[dict]) -> float:
    """Jak hluboko pod odstavcem je první jiná věc: řádek textu, čára, obrázek nebo spodek rámečku, ve kterém odstavec stojí. Text se
    měří od účaří: rámečky řádků se u písem s velkými přesahy překrývají i tam, kde na papíře nic nesplývá."""
    level, last = par.rows[0].level, par.rows[-1]
    out, top = ((page.rect * page.derotation_matrix).normalize() * level).normalize().y1 - 8, last.foot() - 0.02 * last.size
    for ln in rows:
        row = Row(ln["words"], ln["dir"], level)
        if ln["dir"] == last.dir and row.y > last.y + 0.3 * last.size and row.x0 < par.right - 1 and row.x1 > par.left + 1:
            out = min(out, row.y - 0.95 * max(w["style"]["size"] for w in row.words))
    for box in drawn(page, level):
        if box.x0 < par.right - 1 and box.x1 > par.left + 1:
            if box.y0 >= top:
                out = min(out, box.y0)
            elif box.y1 >= top:
                out = min(out, box.y1)
    return out


def count(n: int) -> str:
    return f"{n} {'řádek' if n == 1 else 'řádky' if n < 5 else 'řádků'}"


def heirs(a0: int, a1: int, count: int, k: int) -> tuple[int, int]:
    """Kterých původních slov (od, do) je k-té z `count` nových, když nahrazují slova a0 až a1. Slovo přidané navíc nemá žádné."""
    have = a1 - a0
    lo = a0 + k * have // count
    return lo, max(lo + (have > 0), a0 + (k + 1) * have // count)


class Chip:
    """Kus textu, který se nedělí: slova ze strany (i víc písem bez mezery mezi sebou), nebo nový text `text` písmem slova near."""

    def __init__(self, words: list[dict], text: str = "", near: dict | None = None):
        self.words, self.text, self.near = words, text or "".join(w["text"] for w in words), near or (words[0] if words else None)
        self.run, self.label = None, ""
        self.of: list[dict] = []                                   # nový text: místo kterých slov dokumentu je

    def wide(self, faces) -> float:
        if self.words:
            return self.words[-1]["x1"] - self.words[0]["x0"]
        if self.run is None:
            self.run, self.label = faces.pick(self.near, self.text)
        return self.run.length(self.near["style"]["size"])


class Paragraph:
    """Řádky jednoho odstavce a jeho text bez zalomení. Slovo rozdělené na konci řádku je v něm celé."""

    def __init__(self, rows: list[Row], left: float, right: float, flush: bool):
        self.rows, self.left, self.right, self.flush = rows, left, right, flush
        self.step = (rows[-1].y - rows[0].y) / (len(rows) - 1)
        size = rows[0].size
        loose = [g for r in (rows[-1:] if flush else rows) for g in r.gaps]
        gap = median(loose) if len(loose) > 1 else min((median(r.gaps) for r in rows if r.gaps), default=0.25 * size)
        self.gap = gap if 0.15 * size < gap < 0.5 * size else 0.25 * size
        self.chips = [self._chips(r) for r in rows]
        self.units: list[list[Chip]] = []                          # slovo = [kus], nebo [začátek s rozdělovníkem, konec na dalším řádku]
        for line in self.chips:
            if self.units and self._cut(self.units[-1][-1], line[0]):
                self.units[-1].append(line[0])
                line = line[1:]
            self.units += [[c] for c in line]
        self.text = " ".join(self.word(u) for u in self.units)

    @staticmethod
    def _chips(row: Row) -> list[Chip]:
        out, open_ = [], []
        for w in row.words:
            open_.append(w)
            if not w["tight"]:
                out.append(Chip(open_))
                open_ = []
        return out + ([Chip(open_)] if open_ else [])

    def _cut(self, a: Chip, b: Chip) -> bool:
        return (len(a.text) > 2 and a.text[-1] in HYPHENS and a.text[-2].isalpha() and b.text[0].islower()
                and any(a is line[-1] for line in self.chips[:-1]))

    @staticmethod
    def word(unit: list[Chip]) -> str:
        return "".join(c.text[:-1] for c in unit[:-1]) + unit[-1].text

    # ---------- nové zalomení ----------
    def _changed(self, segments: list[str]) -> tuple[list[Item], int, int]:
        """(nový text po slovech, kolik slov na začátku a kolik na konci se nezměnilo)."""
        items = self._items(segments)
        same = next((k for k, (i, u) in enumerate(zip(items, self.units)) if i.unit is not u or i.end and i is not items[-1]), min(len(items), len(self.units)))
        tail = 0
        while tail < min(len(items), len(self.units)) and items[-1 - tail].unit is self.units[-1 - tail] and (not tail or not items[-1 - tail].end):
            tail += 1
        return items, same, tail

    def grows(self, segments: list[str], faces) -> int:
        """O kolik řádků bude odstavec delší, když se nestáhnou mezery ani nezmenší písmo."""
        items, same, tail = self._changed(segments)
        if same == len(items) == len(self.units):
            return 0
        first = self._first_row(same)
        return first + len(self._wrap(items, first, len(items) - tail, 1.0, 1.0, faces)) - len(self.rows)

    def repair(self, segments: list[str], faces, sheet: pymupdf.Rect, floor: float, notes: list) -> tuple[list[dict], list[tuple], Track | None]:
        """Rozvrhne odstavec s novým textem (`segments`: víc než jeden = uživatel přidal konec řádku). `floor` je nejbližší věc pod
        odstavcem. Vrací (slova ke smazání, [(slovo k zápisu, bod, velikost, barva)], kde slova stála a kde budou)."""
        items, same, tail = self._changed(segments)
        if same == len(items) == len(self.units):
            return [], [], None
        free = max(0, int((floor - self.rows[-1].foot()) / self.step + 0.15))
        plans = []
        for tight, k in SQUEEZE:
            first = 0 if k != 1 else self._first_row(same)
            lines = self._wrap(items, first, len(items) - tail, tight, k, faces)
            plans.append((first, lines, k))
            if first + len(lines) <= len(self.rows) + free:
                break
        else:
            first, lines, k = plans[0]
            over = first + len(lines) - len(self.rows) - free
            notes.append(f"Odstavec je o {count(over)} delší, než kolik je pod ním místa, a zasahuje do toho, co je pod ním.")      # čára nebo obrázek; přes text nesmí (retype._fits)
        if k != 1:
            notes.append(f"Pod odstavcem není volné místo, písmo odstavce je proto o {round(100 - 100 * k)} % menší.")
        if self.rows[-1].foot() + (first + len(lines) - len(self.rows)) * self.step > sheet.y1:
            raise ValueError("Takhle dlouhý text se na stranu nevejde, přesahoval by její spodní okraj. Nic se nezměnilo.")
        return self._place(first, lines, k, faces, notes)

    def _items(self, segments: list[str]) -> list[Item]:
        """Nový text po slovech; slova, která se nezměnila, si drží svoje místo v dokumentu."""
        words = [w for s in segments for w in s.split()]
        old, out, ends = self.units, [], [0]
        for u in self.units:
            ends.append(ends[-1] + sum(len(c.words) for c in u))   # kolik slov strany je před každým slovem textu
        flat = [w for u in self.units for c in u for w in c.words]
        for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, [self.word(u) for u in old], words, autojunk=False).get_opcodes():
            for n in range(b1 - b0):
                if op == "equal":
                    out.append(Item(old[a0 + n]))
                else:
                    near = old[min(a0 + n, a1 - 1)][0].words[0] if a1 > a0 else model(flat, ends[a0])
                    out.append(Item(None, Chip([], words[b0 + n], near)))
                    lo, hi = heirs(a0, a1, b1 - b0, n)
                    out[-1].chip.of = [w for u in old[lo:hi] for c in u for w in c.words]
        k = 0
        for s in segments:
            k += len(s.split())
            if k:
                out[k - 1].end = True
        return out

    def _row_of(self, chip: Chip) -> int:
        return next(k for k, line in enumerate(self.chips) if any(c is chip for c in line))

    def _first_row(self, same: int) -> int:
        """První řádek, kterého se změna může dotknout; slovo na jeho začátku se možná nově vejde na ten předchozí."""
        chip = self.units[min(same, len(self.units) - 1)][0]
        row = self._row_of(chip)
        return row - 1 if row and self.chips[row][0] is chip else row

    def _start(self, row: int) -> tuple[int, int]:
        """Kterým slovem (a kterou jeho částí) řádek dokumentu začíná."""
        chip = self.chips[row][0]
        return next((u, p) for u, unit in enumerate(self.units) for p, c in enumerate(unit) if c is chip)

    def _wrap(self, items: list[Item], first: int, settled: int, tight: float, k: float, faces) -> list[Line]:
        """Naskládá slova od řádku first. Od slova `settled` dál se nic nezměnilo: jakmile tam nový řádek začne stejně jako některý
        původní, zbytek zůstane zalomený, jak byl."""
        starts = {self._start(r): r for r in range(len(self.rows))}
        (i, part), lines, fresh = self._start(first), [], first == 0
        shift = len(self.units) - len(items)
        while i < len(items):
            old = starts.get((i + shift, part)) if k == 1 and i >= settled and not fresh else None
            if old is not None:
                return lines + [Line(self.chips[r], old=r, last=r == len(self.rows) - 1) for r in range(old, len(self.rows))]
            x = self.rows[0].x0 if fresh else self.left
            line, last = Line([], indent=fresh), False
            while i < len(items) and not last:
                item = items[i]
                chip = item.unit[part] if part else item.whole()
                gap = (self._tab(line.chips[-1], chip) or self.gap * tight) * k if line.chips else 0
                if x + gap + chip.wide(faces) * k > self.right + 0.1 * self.rows[0].size and line.chips:
                    if not part and item.unit and len(item.unit) > 1 and x + gap + item.unit[0].wide(faces) * k <= self.right + 0.1 * self.rows[0].size:
                        line.chips.append(item.unit[0])
                        part = 1
                    break
                line.chips.append(chip)
                x += gap + chip.wide(faces) * k
                last, i, part = item.end, i + 1, 0
            back = 0
            while not last and not part and i - back < len(items) and back < 3 and len(line.chips) > back + 2 and _glued(items[i - back - 1].text(), items[i - back].text()):
                back += 1
            if back:
                del line.chips[-back:]
                i -= back
            line.last = last or i >= len(items)
            fresh = last
            lines.append(line)
        return lines

    def _place(self, first: int, lines: list[Line], k: float, faces, notes: list) -> tuple[list[dict], list[tuple], Track]:
        put, kept, back = [], set(), ~self.rows[0].level
        track = Track(self.rows[0].level)
        track.old = [(w, r.y) for r in self.rows for w in r.words]
        track.new = [Spot([w], w["x0"], w["x1"], r.y) for r in self.rows[:first] for w in r.words]
        for n, line in enumerate(lines, first):
            now = self.rows[n] if n < len(self.rows) else None
            y = now.y if now else self.rows[-1].y + (n - len(self.rows) + 1) * self.step
            for chip, x in zip(line.chips, self._across(n, line, k, faces)):
                if chip.words:
                    track.new += [Spot([w], x + (w["x0"] - chip.words[0]["x0"]) * k, x + (w["x1"] - chip.words[0]["x0"]) * k, y, k) for w in chip.words]
                else:
                    track.new.append(Spot(chip.of, x, x + chip.wide(faces) * k, y, k))
                if k == 1 and now and any(c is chip for c in self.chips[n]) and abs(x - chip.words[0]["x0"]) < 0.05:
                    kept |= {id(w) for w in chip.words}
                    continue
                size = chip.near["style"]["size"] * k
                base = self.rows[self._row_of(chip)].y if chip.words else self._base(chip.near)
                for w in chip.words or [None]:
                    run, label = faces.again(w) if w else (chip.run, chip.label)
                    run.spaced = w is None or w is chip.words[-1]
                    faces.tell(notes, (w or chip.near)["style"], "" if w else chip.text, label)
                    of = w or chip.near
                    at = pymupdf.Point(x + (w["x0"] - chip.words[0]["x0"]) * k if w else x, y + ((of["origin"] * self.rows[0].level).y - base) * k)
                    put.append((run, at * back, of["style"]["size"] * k if w else size, pymupdf.sRGB_to_pdf(of["style"]["color"])))
        return [w for r in self.rows[first:] for w in r.words if id(w) not in kept], put, track

    def _base(self, word: dict) -> float:
        return next(r.y for r in self.rows if any(w is word for w in r.words))

    def _across(self, n: int, line: Line, k: float, faces) -> list[float]:
        """Kde na řádku n začínají jednotlivé kusy."""
        if line.old is not None:                                   # celý řádek beze změny, jen o kus níž nebo výš
            return [c.words[0]["x0"] for c in line.chips]
        x0 = self.rows[0].x0 if line.indent else self.left
        wide, xs, fixed = [c.wide(faces) * k for c in line.chips], [x0], []
        mine = self.chips[n] if n < len(self.chips) and k == 1 else []
        for a, b, w in zip(line.chips, line.chips[1:], wide):
            tab, room = self._tab(a, b), 0.0
            fixed.append(tab)
            if any(b is c for c in mine):                          # b na tomhle řádku stálo: nehne se, když se před něj všechno vejde
                room = b.words[0]["x0"] - xs[-1] - w
                still = a.words and abs(xs[-1] - a.words[0]["x0"]) < 0.05 and self._beside(a, b)
                if still or 0.5 * self.gap <= room and (tab or room <= 1.7 * self.gap):
                    xs.append(b.words[0]["x0"])
                    continue
            xs.append(xs[-1] + w + (tab or self._gap(a, b)) * k)
        end, stay = xs[-1] + wide[-1], 0
        if not (self.flush and not line.last and abs(end - self.right) > 0.5):
            if end <= self.right + 0.1 * self.rows[0].size:
                return xs
            while stay + 1 < len(xs) and any(c is line.chips[stay + 1] for c in mine) and abs(xs[stay + 1] - line.chips[stay + 1].words[0]["x0"]) < 0.05:
                stay += 1                                          # začátek řádku před opravou se nestahuje, zůstane, kde stojí
        for at in dict.fromkeys((stay, 0)):
            loose = sum(f is None for f in fixed[at:])
            gap = (self.right - xs[at] - sum(wide[at:]) - sum(f * k for f in fixed[at:] if f is not None)) / loose if loose else 0
            if 0.5 * self.gap * k < gap < 3.5 * self.gap * k:
                out = xs[:at + 1]
                for w, f in zip(wide[at:], fixed[at:]):
                    out.append(out[-1] + w + (gap if f is None else f * k))
                return out
        return xs

    def _beside(self, a: Chip, b: Chip) -> tuple[Row, float] | None:
        """(řádek, mezera), když kusy stály v dokumentu hned vedle sebe."""
        for row, line in zip(self.rows, self.chips):
            for p, q in zip(line, line[1:]):
                if p is a and q is b:
                    return row, b.words[0]["x0"] - a.words[-1]["x1"]
        return None

    def _tab(self, a: Chip, b: Chip) -> float | None:
        """Pevná mezera (tabulátor za číslem bodu): nenatahuje se ani nezužuje."""
        side = self._beside(a, b)
        label = side and side[0] is self.rows[0] and a is self.chips[0][0] and _labelled(self.rows[0])
        return side[1] if side and (label or side[1] > 2.2 * max(self.gap, median(side[0].gaps))) else None

    def _gap(self, a: Chip, b: Chip) -> float:
        side = None if self.flush else self._beside(a, b)
        return side[1] if side else self.gap


class Item:
    """Slovo nového textu: `unit` = kusy slova z dokumentu, jinak nový kus. `end` = za slovem je konec řádku, který chtěl uživatel."""

    def __init__(self, unit: list[Chip] | None, chip: Chip | None = None):
        self.unit, self.chip, self.end = unit, chip, False

    def text(self) -> str:
        return Paragraph.word(self.unit) if self.unit else self.chip.text

    def whole(self) -> Chip:
        if self.chip is None:
            self.chip = self.unit[0] if len(self.unit) == 1 else Chip([], Paragraph.word(self.unit), self.unit[0].words[0])
            self.chip.of = [w for c in self.unit for w in c.words]
        return self.chip


class Line:
    def __init__(self, chips: list[Chip], old: int | None = None, last: bool = False, indent: bool = False):
        self.chips, self.old, self.last, self.indent = chips, old, last, indent
