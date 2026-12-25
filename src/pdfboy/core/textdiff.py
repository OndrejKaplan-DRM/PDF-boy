"""Rozdíly textu dvou dokumentů po slovech, ať je text zalomený do řádků a stran jakkoli.

Porovnávat stranu se stranou nestačí: vložený odstavec posune všechno za sebou a každá další strana by vyšla změněná. Tady se
porovnává proud slov celých dokumentů. Záhlaví a zápatí (řádky u kraje, které se na sousedních stranách opakují) se berou zvlášť
a jen jednou; číslo strany se za rozdíl nepočítá. Žádné jiné číslo se vynechat nesmí: řádky tabulky přes víc stran jsou si
podobné až na čísla, a právě o ta jde. Modul nezná okno ani PyMuPDF, dostává slova stran a výšky stran."""
from __future__ import annotations

import bisect
import re
from collections import defaultdict
from difflib import SequenceMatcher
from typing import NamedTuple

from .flow import touching
from .search import HYPHENS, fold

EDGE = 0.12              # jak velký kus výšky strany nahoře a dole může být záhlaví a zápatí
LEVEL = 4.0              # o kolik bodů smí být záhlaví na sousední straně výš nebo níž
SMALL = 90_000           # do tolika dvojic slov se úsek porovná úplně (difflib), větší se napřed rozdělí podle vzácných slov
MOVED = 10               # kolik znaků musí mít text, který jinde zmizel a jinde přibyl, aby to byl přesun
DIGITS = re.compile(r"\d+")


class Token(NamedTuple):
    key: str             # podoba pro porovnání
    text: str
    spots: tuple         # ((strana, (x0, y0, x1, y1)), …); slovo rozdělené na konci řádku nebo strany má dvě místa


class Change(NamedTuple):
    kind: str            # „změněno“ | „přidáno“ | „vypuštěno“ | „přesunuto“
    old: list            # [(strana, (x0, y0, x1, y1))] po řádcích
    new: list
    old_text: str
    new_text: str
    at: tuple            # ((strana, y) ve starém, (strana, y) v novém): kde to je, i když tam nic není
    running: bool        # záhlaví nebo zápatí (platí pro všechny strany, na kterých je)


def _lines(words: list) -> list[list]:
    out: list[list] = []
    for w in words:
        if out and (w[5], w[6]) == (out[-1][-1][5], out[-1][-1][6]):
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _tokens(lines: list[list], page: int, out: list[Token] | None = None) -> list[Token]:
    """Slova strany pro porovnání: rozseknutá a na konci řádku (i strany, když se přidávají za předchozí) rozdělená jsou zase celá."""
    out = [] if out is None else out
    last = None
    for line in lines:
        for k, w in enumerate(line):
            box, text = tuple(w[:4]), w[4]
            if out:
                t = out[-1]
                broken = not k and len(t.text) > 1 and t.text[-1] in HYPHENS and t.text[-2].isalpha() and text[:1].islower()
                if broken or (k and touching(last, w)):
                    text = (t.text[:-1] if broken else t.text) + text
                    spots = (*t.spots, (page, box)) if broken else (*t.spots[:-1], (page, _join(t.spots[-1][1], box)))
                    out[-1] = Token(fold(text, False, True), text, spots)
                    last = w
                    continue
            out.append(Token(fold(text, False, True), text, ((page, box),)))
            last = w
    return out


def _join(a: tuple, b: tuple) -> tuple:
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


class _Row(NamedTuple):
    """Řádek při horním nebo dolním kraji strany: může to být záhlaví nebo zápatí."""
    page: int
    no: int              # kolikátý řádek strany to je
    edge: int            # 0 = nahoře, 1 = dole
    dist: float          # jak daleko od toho kraje je jeho střed
    tokens: list
    shape: str           # text s „#“ místo čísel
    nums: tuple          # ta čísla


def _numbers(r: _Row, s: _Row) -> tuple | None:
    """Čísla řádku r, když je na straně řádku s tentýž řádek (None = nejsou to dva stejné řádky). Číslo strany, tedy číslo,
    které se mezi stranami změnilo právě o jejich vzdálenost, je v nich jako None."""
    out: list = []
    for n, m in zip(r.nums, s.nums):
        if n != m and not (len(n) < 10 and len(m) < 10 and int(n) - int(m) == r.page - s.page):
            return None
        out.append(n if n == m else None)
    return tuple(out)


class Side:
    """Jeden dokument připravený k porovnání. Strany se přidávají po jedné (`add`), aby okno mezi nimi zůstalo živé."""

    def __init__(self):
        self.pages: list[list[list]] = []                          # strana → řádky slov
        self.heights: list[float] = []
        self.rows: list[_Row] = []
        self.running: dict[tuple, tuple] = {}                      # (strana, řádek) → podoba záhlaví: (tvar, čísla bez čísel stran)

    def add(self, words: list, height: float) -> None:
        self.pages.append(_lines(words))
        self.heights.append(max(1.0, height))

    def finish(self) -> "Side":
        """Najde záhlaví a zápatí: krajní řádky strany, které jsou ve stejné výšce i na některé ze dvou sousedních stran před ní
        nebo za ní. Hledá se od kraje dovnitř a končí se u prvního řádku, který se neopakuje, tam už začíná text."""
        for i, (lines, h) in enumerate(zip(self.pages, self.heights)):
            for no, ln in enumerate(lines):
                mid = (min(w[1] for w in ln) + max(w[3] for w in ln)) / 2
                if not EDGE * h <= mid <= (1 - EDGE) * h:
                    tokens = _tokens([ln], i)
                    text = " ".join(t.key for t in tokens)
                    self.rows.append(_Row(i, no, int(mid > h / 2), min(mid, h - mid), tokens, DIGITS.sub("#", text),
                                          tuple(DIGITS.findall(text))))
        like, sides = defaultdict(list), defaultdict(list)
        for r in self.rows:
            like[r.page, r.edge, r.shape].append(r)
            sides[r.page, r.edge].append(r)
        total = str(len(self.pages))

        def repeats(r):
            for d in (-1, 1, -2, 2):
                for s in like.get((r.page + d, r.edge, r.shape), ()):
                    nums = _numbers(r, s) if abs(s.dist - r.dist) <= LEVEL else None
                    if nums is not None:                           # „strana 3 z 12“, „3/12“: ani počet stran není text dokumentu
                        gap = r.shape.split("#")
                        return tuple(None if n == total and k and nums[k - 1] is None and len(gap[k].strip()) <= 3 else n
                                     for k, n in enumerate(nums))
            return None
        for rows in sides.values():
            level, hit = None, True
            for r in sorted(rows, key=lambda r: r.dist):
                if level is None or r.dist > level + LEVEL:
                    if not hit:
                        break
                    level, hit = r.dist, False
                nums = repeats(r)
                if nums is not None:
                    self.running[r.page, r.no] = r.shape, nums
                    hit = True
        return self

    def empty(self) -> bool:
        return not any(self.pages)

    def split(self, other: "Side") -> tuple[list[Token], dict[tuple, dict[int, _Row]]]:
        """(slova textu, záhlaví a zápatí: podoba → strana → řádek). Co se opakuje jen v druhém dokumentu (tady je třeba jediná
        strana), je záhlaví i tady."""
        known = defaultdict(set)
        for shape, nums in other.running.values():
            known[shape].add(nums)
        run = dict(self.running)
        found: dict[tuple, dict[int, _Row]] = {}
        for r in sorted(self.rows, key=lambda r: (r.edge, r.page, r.dist)):
            key = run.get((r.page, r.no)) or next(((r.shape, nums) for nums in known.get(r.shape, ())
                                                   if all(m is None or m == n for m, n in zip(nums, r.nums))), None)
            if key:
                run[r.page, r.no] = key
                found.setdefault(key, {}).setdefault(r.page, r)
        body: list[Token] = []
        for i, lines in enumerate(self.pages):
            _tokens([ln for no, ln in enumerate(lines) if (i, no) not in run], i, body)
        return body, found


def _columns(found: dict[tuple, dict[int, _Row]]) -> list[list[Token]]:
    """Slova záhlaví a zápatí bez čísel stran: každé jako seznam jeho výskytů na všech stranách."""
    out = []
    for (_shape, nums), rows in found.items():
        copies, at = list(rows.values()), 0
        for k, t in enumerate(copies[0].tokens):
            n = len(DIGITS.findall(t.key))
            if None not in nums[at:at + n]:
                out.append([c.tokens[k] for c in copies if k < len(c.tokens)])
            at += n
    return out


def _chain(pairs: list[tuple]) -> list[tuple]:
    """Nejdelší řada dvojic seřazených podle prvního čísla, ve které roste i druhé."""
    tops: list = []
    rows: list[int] = []
    back: list[int] = []
    for k, (_i, j) in enumerate(pairs):
        at = bisect.bisect_left(tops, j)
        back.append(rows[at - 1] if at else -1)
        if at == len(tops):
            tops.append(j)
            rows.append(k)
        else:
            tops[at], rows[at] = j, k
    out, k = [], rows[-1] if rows else -1
    while k >= 0:
        out.append(pairs[k])
        k = back[k]
    return out[::-1]


def _anchors(a: list, b: list, a0: int, a1: int, b0: int, b1: int) -> tuple[list[tuple[int, int]], int]:
    """Dvojice míst, která si jistě odpovídají: slovo (nebo dvojice či trojice slov), které je v obou úsecích právě jednou."""
    for size in (1, 2, 3):
        def once(seq, lo, hi, size=size):
            at: dict = {}
            for i in range(lo, hi - size + 1):
                g = tuple(seq[i:i + size])
                at[g] = -1 if g in at else i
            return at
        in_b = once(b, b0, b1)
        pairs = [(i, in_b[g]) for g, i in once(a, a0, a1).items() if i >= 0 and in_b.get(g, -1) >= 0]
        if pairs:
            return _chain(sorted(pairs)), size
    return [], 0


def matching(a: list, b: list) -> list[tuple[int, int, int]]:
    """Shodné úseky [(začátek v a, začátek v b, délka)] i pro statisíce slov. Dlouhé úseky se dělí podle slov, která jsou v obou
    jen jednou; difflib sám by na nich počítal minuty."""
    found: list[tuple[int, int, int]] = []
    todo = [(0, len(a), 0, len(b))]
    while todo:
        a0, a1, b0, b1 = todo.pop()
        n = 0
        while a0 + n < a1 and b0 + n < b1 and a[a0 + n] == b[b0 + n]:
            n += 1
        if n:
            found.append((a0, b0, n))
            a0, b0 = a0 + n, b0 + n
        n = 0
        while a1 - n > a0 and b1 - n > b0 and a[a1 - n - 1] == b[b1 - n - 1]:
            n += 1
        if n:
            found.append((a1 - n, b1 - n, n))
            a1, b1 = a1 - n, b1 - n
        if a0 == a1 or b0 == b1:
            continue
        if (a1 - a0) * (b1 - b0) <= SMALL:
            found += [(a0 + m.a, b0 + m.b, m.size)
                      for m in SequenceMatcher(None, a[a0:a1], b[b0:b1], autojunk=False).get_matching_blocks() if m.size]
            continue
        pairs, size = _anchors(a, b, a0, a1, b0, b1)
        i, j = a0, b0
        for p, q in pairs:
            if p < i or q < j:                                     # překrytá dvojice nebo trojice slov
                continue
            todo.append((i, p, j, q))
            found.append((p, q, size))
            i, j = p + size, q + size
        if pairs:
            todo.append((i, a1, j, b1))
    out: list[list[int]] = []
    for p, q, n in sorted(found):
        if out and out[-1][0] + out[-1][2] == p and out[-1][1] + out[-1][2] == q:
            out[-1][2] += n
        else:
            out.append([p, q, n])
    return [tuple(m) for m in out]


def _gaps(a: list, b: list, same: list[tuple[int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Úseky mezi shodnými: (a0, a1, b0, b1). Jedno dvě společná slova uprostřed přepsané věty změnu nerozdělí."""
    out: list[list[int]] = []
    i = j = 0
    for p, q, n in [*same, (len(a), len(b), 0)]:
        if p > i or q > j:
            if out and i - out[-1][1] <= 2 and min(max(out[-1][1] - out[-1][0], out[-1][3] - out[-1][2]), max(p - i, q - j)) >= 3:
                out[-1][1], out[-1][3] = p, q
            else:
                out.append([i, p, j, q])
        i, j = p + n, q + n
    return [tuple(g) for g in out]


def _starts(tokens: list, k: int) -> int:
    """Jak moc vypadá slovo k jako začátek něčeho nového: strany nebo odstavce (6), věty (4), řádku (2)."""
    if not 0 < k < len(tokens):
        return 13
    (page, a), (page2, b) = tokens[k - 1].spots[-1], tokens[k].spots[0]
    down, high = b[1] - a[1], a[3] - a[1]
    apart = page != page2 or not -high / 2 <= down < 1.7 * high
    return 6 * apart + 4 * (tokens[k - 1].text[-1:] in ".!?:;") + 2 * (apart or down > high / 2) + (tokens[k].text[:1].isupper()
                                                                                                    or tokens[k].text[:1].isdigit())


def _slid(gaps: list[tuple], a: list, b: list) -> list[tuple]:
    """Vložený nebo vypuštěný kus jde často ohraničit víc způsoby: mezi odstavci, které začínají stejně, vyjde začátek změny až za
    společnými slovy a konec uprostřed dalšího odstavce. Vybere se ten, který začíná na začátku strany, odstavce nebo věty."""
    out = []
    for n, (i0, i1, j0, j1) in enumerate(gaps):
        if (i0 == i1) == (j0 == j1):
            out.append((i0, i1, j0, j1))
            continue
        seq, lo, size = (a, i0, i1 - i0) if i1 > i0 else (b, j0, j1 - j0)
        before = min(i0 - out[-1][1], j0 - out[-1][3]) if out else min(i0, j0)
        after = (gaps[n + 1][0] - i1) if n + 1 < len(gaps) else len(a) - i1
        best, shift = _starts(seq, lo), 0
        for way, room in ((-1, before), (1, after)):
            k = lo
            for step in range(1, room + 1):
                first = k - 1 if way < 0 else k
                if seq[first].key != seq[first + size].key:
                    break
                k += way
                if _starts(seq, k) > best:
                    best, shift = _starts(seq, k), way * step
        out.append((i0 + shift, i1 + shift, j0 + shift, j1 + shift))
    return out


def _spelled(tokens: list) -> str:
    """Úsek bez mezer: „10 mg“ a „10mg“ je tentýž text, jen jinak rozdělený na slova."""
    return "".join(t.key for t in tokens)


def _spots(tokens: list) -> list:
    """Obdélníky slov slité po řádcích."""
    out: list = []
    for t in tokens:
        for page, b in t.spots:
            if out and out[-1][0] == page:
                c = out[-1][1]
                if min(b[3], c[3]) - max(b[1], c[1]) > 0.5 * (b[3] - b[1]) and -1 <= b[0] - c[2] < 2 * (b[3] - b[1]):
                    out[-1] = (page, _join(c, b))
                    continue
            out.append((page, b))
    return out


def _place(tokens: list, k: int) -> tuple[int, float]:
    """Kde v dokumentu je místo před slovem k."""
    if not tokens:
        return 0, 0.0
    page, box = tokens[k].spots[0] if k < len(tokens) else tokens[-1].spots[-1]
    return page, box[1]


class Result(NamedTuple):
    changes: list[Change]
    pairs: list[tuple]   # [(strana, y ve starém, strana, y v novém)] shodných slov, po řádcích: podle nich se posouvá naráz
    common: float        # jak velký díl slov delšího dokumentu je v obou (0–1); pár setin = nejsou to dvě verze téhož


class Aligned:
    """Které místo jednoho dokumentu odpovídá místu druhého: podle shodných řádků, mezi nimi úměrně. Místo je jedno číslo, strana
    a díl její výšky (4,25 = čtvrtina páté strany). Bez shodných řádků je to v obou totéž číslo."""

    def __init__(self, pairs=(), old_heights=(), new_heights=()):
        def at(page, y, heights):
            return page + min(1.0, max(0.0, y / heights[page]))
        spots = {(at(p, y, old_heights), at(q, z, new_heights)) for p, y, q, z in pairs}
        keep = _chain(sorted(spots, key=lambda s: (s[0], -s[1])))  # sloupce vedle sebe se čtou shora dvakrát, tady musí obojí růst
        self.old, self.new = [s[0] for s in keep], [s[1] for s in keep]

    def there(self, at: float, back: bool = False) -> float:
        """Místo starého dokumentu → místo nového (back=True obráceně)."""
        a, b = (self.new, self.old) if back else (self.old, self.new)
        if not a:
            return at
        k = bisect.bisect_right(a, at)
        if k == 0:
            return b[0] + at - a[0]
        if k == len(a):
            return b[-1] + at - a[-1]
        return b[k - 1] + (at - a[k - 1]) * (b[k] - b[k - 1]) / (a[k] - a[k - 1])


def _change(a: list, b: list, i0: int, i1: int, j0: int, j1: int) -> Change:
    old, new = a[i0:i1], b[j0:j1]
    kind = "změněno" if old and new else "vypuštěno" if old else "přidáno"
    return Change(kind, _spots(old), _spots(new), " ".join(t.text for t in old), " ".join(t.text for t in new),
                  (_place(a, i0), _place(b, j0)), False)


def _missing(old: dict, new: dict) -> list[Change]:
    """Záhlaví, které na některé straně chybí nebo přebývá. Jde to poznat jen u dokumentů se stejným počtem stran."""
    out = []
    for key in old.keys() & new.keys():
        for page in old[key].keys() ^ new[key].keys():
            r = (old[key].get(page) or new[key].get(page))
            spots, text, gone = _spots(r.tokens), " ".join(t.text for t in r.tokens), page in old[key]
            here = (page, r.tokens[0].spots[0][1][1])
            out.append(Change("vypuštěno", spots, [], text, "", (here, here), False) if gone else
                       Change("přidáno", [], spots, "", text, (here, here), False))
    return out


def _moved(changes: list[Change]) -> list[Change]:
    """Text, který jinde zmizel a jinde beze změny přibyl, je jeden přesun, ne dva rozdíly."""
    gone, out = defaultdict(list), list(changes)
    for k, c in enumerate(changes):
        if c.kind == "vypuštěno":
            gone["".join(c.old_text.split())].append(k)
    for k, c in enumerate(changes):
        same = "".join(c.new_text.split())
        if c.kind == "přidáno" and len(same) >= MOVED and gone.get(same):
            first = gone[same].pop(0)
            was = changes[first]
            out[first] = Change("přesunuto", was.old, c.new, was.old_text, c.new_text, (was.at[0], c.at[1]), False)
            out[k] = None
    return [c for c in out if c]


def compare(old: Side, new: Side) -> Result:
    """Rozdíly v pořadí čtení; záhlaví a zápatí první."""
    (a, old_run), (b, new_run) = old.split(new), new.split(old)
    changes: list[Change] = []
    old_words, new_words = _columns(old_run), _columns(new_run)
    ra, rb = [c[0] for c in old_words], [c[0] for c in new_words]
    for i0, i1, j0, j1 in _gaps(ra, rb, matching([t.key for t in ra], [t.key for t in rb])):
        if _spelled(ra[i0:i1]) != _spelled(rb[j0:j1]):
            one = _change(ra, rb, i0, i1, j0, j1)
            every = [[spot for column in words[lo:hi] for t in column for spot in t.spots]
                     for words, lo, hi in ((old_words, i0, i1), (new_words, j0, j1))]
            changes.append(one._replace(old=every[0], new=every[1], running=True))
    same = matching([t.key for t in a], [t.key for t in b])
    gaps = _slid(_gaps(a, b, same), a, b)
    text = [_change(a, b, *g) for g in gaps if _spelled(a[g[0]:g[1]]) != _spelled(b[g[2]:g[3]])]
    if len(old.pages) == len(new.pages):
        text = sorted(_missing(old_run, new_run) + text, key=lambda c: c.at[0][0])
    changes += _moved(text)
    pairs, last, i, j = [], None, 0, 0
    for i0, i1, j0, j1 in [*gaps, (len(a), len(a), len(b), len(b))]:
        for s, t in zip(a[i:i0], b[j:j0]):
            (page, box), (page2, box2) = s.spots[0], t.spots[0]
            line = (page, box[1], page2, box2[1])
            if line != last:
                pairs.append(line)
                last = line
        i, j = i1, j1
    return Result(changes, pairs, sum(n for _p, _q, n in same) / max(1, len(a), len(b)))
