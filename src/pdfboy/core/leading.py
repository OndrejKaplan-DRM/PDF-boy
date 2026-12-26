"""Příprava obsahu strany na apply_redactions: posuny napsané výslovně a čáry s tupými rohy.

apply_redactions obsah strany přepisuje a některé posuny přitom pokazí, takže se pohne i text, kterého se začernění nebo oprava
netýká. Obsah se proto předem přepíše tak, aby nebylo co pokazit; strana vypadá stejně.
1. Posun „Td“ mění na „TD“, které zároveň nastaví řádkování. Operátory ' " a T*, které se na řádkování spoléhají (běžné ve výstupu
   Ghostscriptu), pak skočí o jinou výšku. Píšou se jako posun s číslem.
2. Návrat pera na začátek řádku, který vyjde jako posun o nulu (text psaný dvakrát přes sebe, výstup CorelDRAW), vynechá. Posune se
   proto o tisícinu bodu.
3. Mezeru po smazaném slově počítá ve velikosti a zúžení písma, které platí až pro další text, takže se zbytek řádku za slovem posune,
   když se tam písmo mění. V tom místě proto stojí posun na přesné místo (D-140).
K čarám přičítá místo na špičky rohů, až desetinásobek jejich tloušťky, a podpis z čar celý pod pruhem pak nesmaže, protože ho
za zakrytý nepovažuje. Po dobu mazání proto mají čáry rohy tupé (D-091)."""
from __future__ import annotations

import re
from contextlib import contextmanager

import pymupdf

from .faces import loaded

_SHOWS = re.compile(rb"T[jJ]|[)>]\s*['\"]")
_TOKEN = re.compile(rb"%[^\r\n]*|\(|<<|>>|<[^<>]*>|/[^\s()<>\[\]{}/%]*|[\[\]{}]|[^\s()<>\[\]{}/%]+")
_PAREN = re.compile(rb"\\.|[()]", re.S)
_IMAGE_END = re.compile(rb"\sEI(?=[\s/]|$)")


def _string_end(data: bytes, at: int) -> int:
    """Konec textu v závorkách, který začíná na pozici at."""
    depth = 0
    for m in _PAREN.finditer(data, at):
        if m[0] == b"(":
            depth += 1
        elif m[0] == b")":
            depth -= 1
            if not depth:
                return m.end()
    return len(data)


def _minus(number: bytes) -> bytes:
    return number[1:] if number.startswith(b"-") else b"-" + number.lstrip(b"+")


def operators(data: bytes):
    """Obsah strany po operátorech: (operátor, začátek, konec, operandy jako [(začátek, konec)])."""
    args: list[tuple[int, int]] = []
    at = 0
    while m := _TOKEN.search(data, at):
        token, start, at = m[0], m.start(), m.end()
        first = token[:1]
        if first == b"%":
            continue
        if first == b"(":
            at = _string_end(data, start)
            args.append((start, at))
            continue
        if first in b"</>[]{}" or first in b"+-.0123456789":
            args.append((start, at))
            continue
        if token == b"ID":                                         # obrázek přímo v obsahu: data přeskočit
            end = _IMAGE_END.search(data, at)
            at = end.end() if end else len(data)
        yield token, start, at, args
        args = []


_ESCAPE = re.compile(rb"\\([0-7]{1,3}|\r\n|.)|\r\n?", re.S)
_SAID = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"\n": b"", b"\r": b"", b"\r\n": b""}


def _string(token: bytes) -> bytes:
    """Bajty textu zapsaného v závorkách nebo šestnáctkově."""
    if token[:1] == b"<":
        digits = re.sub(rb"[^0-9A-Fa-f]", b"", token).decode()
        return bytes.fromhex(digits + "0" * (len(digits) % 2))
    return _ESCAPE.sub(lambda m: b"\n" if m[1] is None else bytes([int(m[1], 8) & 255]) if m[1][0] in b"01234567" else _SAID.get(m[1], m[1]),
                       token[1:-1])


def number(token: bytes) -> float:
    try:
        return float(token)
    except ValueError:
        return 0.0


def _said(v: float) -> bytes:
    return f"{v:.7f}".rstrip("0").rstrip(".").encode()


class Widths:
    """Šířky textu psaného písmy jednoho obsahu (strana nebo její vnořená část)."""

    def __init__(self, doc, fonts: dict[bytes, int], page=None):
        self.doc, self.fonts, self.page = doc, fonts, page         # jméno písma v obsahu → číslo objektu
        self.bytes: dict[int, int] = {}                            # kolik bajtů má znak; 0 = neumím, písmo má vlastní tabulku kódů
        self.known: dict[tuple[int, int], float] = {}

    def _size(self, x: int) -> int:
        if x not in self.bytes:
            composed = self.doc.xref_get_key(x, "Subtype")[1] == "/Type0"
            self.bytes[x] = (2 if self.doc.xref_get_key(x, "Encoding")[1] == "/Identity-H" else 0) if composed else 1
        return self.bytes[x]

    def __call__(self, font: bytes, text: bytes) -> tuple[float, int, int] | None:
        """(součet šířek při velikosti 1, počet znaků, počet mezer); None = neví se."""
        x = self.fonts.get(font, 0)
        if not x or not (n := self._size(x)):
            return None
        codes = [int.from_bytes(text[k:k + n], "big") for k in range(0, len(text), n)]
        if new := [c for c in dict.fromkeys(codes) if (x, c) not in self.known]:
            with loaded(self.doc, x, self.page) as f:
                if f is None:
                    return None
                self.known.update({(x, c): pymupdf.mupdf.ll_pdf_lookup_hmtx(f, c).w / 1000 for c in new})
        return sum(self.known[x, c] for c in codes), len(codes), codes.count(32) if n == 1 else 0


class _Pen:
    """Projde obsah operátor po operátoru a sleduje, kde v textu stojí pero. Vrací, co do obsahu napsat jinak."""
    START = {"font": b"", "size": 0.0, "scale": 1.0, "char": 0.0, "word": 0.0, "leading": b"0"}
    SETS = {b"Tz": ("scale", 0.01), b"Tc": ("char", 1), b"Tw": ("word", 1)}

    def __init__(self, widths: Widths | None):
        self.widths, self.now, self.stack = widths, dict(self.START), []
        self.begin()

    def begin(self) -> None:
        self.line = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)                 # odkud se píše v novém obsahu
        self.shift = 0.0                                           # o kolik je to dál než v původním
        self.pen: float | None = 0.0                               # kam se odtud došlo; None = neví se
        self.last: tuple | None = None                             # odkud a jakým písmem se psalo naposledy
        self.moved = True                                          # stál od té doby v obsahu posun?

    def _jump(self, x: float, y: float) -> None:
        a, b, c, d, e, f = self.line
        self.line = (a, b, c, d, x * a + y * c + e, x * b + y * d + f)

    def _go(self, x: bytes, y: bytes) -> bytes:
        """Posun z původního začátku řádku."""
        if self.shift:
            x = _said(number(x) - self.shift)
        self._jump(number(x), number(y))
        self.shift, self.pen, self.moved = 0.0, 0.0, True
        return x + b" " + y + b" Td "

    def _aim(self) -> bytes:
        """Posun navíc, který musí stát před textem, aby MuPDF nic nepokazil."""
        if not self.last:
            return b""
        line, *look = self.last
        step = 0.0
        if self.moved:
            if all(abs(p - q) <= 1e-6 * max(1, abs(p)) for p, q in zip(self.line, line)):
                step = max(0.001, 2e-6 * max(map(abs, self.line[4:]))) / (abs(complex(*self.line[:2])) or 1)
        elif look != [self.now["size"], self.now["scale"]] and self.pen is not None and abs(self.pen) > 1e-5:
            step = self.pen
        if not step:
            return b""
        self._jump(step, 0)
        self.shift, self.pen = self.shift + step, 0.0
        return _said(step) + b" 0 Td "

    def _write(self, parts: list[bytes]) -> bytes:
        """Text (kousky textu a čísla mezi nimi) posune pero. Vrací, co napsat před něj."""
        before, now = self._aim(), self.now
        for p in parts:
            if p[:1] not in b"(<":
                wide = -number(p) / 1000 * now["size"]
            else:
                got = self.widths(now["font"], _string(p)) if self.widths else None
                wide = None if got is None else got[0] * now["size"] + got[1] * now["char"] + got[2] * now["word"]
            self.pen = None if wide is None or self.pen is None else self.pen + wide * now["scale"]
        self.last, self.moved = (self.line, now["size"], now["scale"]), False
        return before

    def step(self, token: bytes, args: list[bytes]) -> tuple[int, bytes, bytes] | None:
        """(kolika operandů se změna týká, co napsat před ně, co místo nich a operátoru; prázdné = nechat je), None = beze změny."""
        now = self.now
        if token == b"q":
            self.stack.append(dict(now))
        elif token == b"Q":
            self.now = self.stack.pop() if self.stack else now
        elif token == b"BT":
            self.begin()
        elif token == b"T*":
            return 0, self._go(b"0", _minus(now["leading"])), b""
        elif not args:
            return None
        elif token in self.SETS:
            key, unit = self.SETS[token]
            now[key] = number(args[-1]) * unit
        elif token == b"TL":
            now["leading"] = args[-1]
        elif token == b"Tf" and len(args) > 1:
            now["font"], now["size"] = args[-2][1:], number(args[-1])
        elif token == b"Tm" and len(args) > 5:
            self.line = tuple(number(a) for a in args[-6:])
            self.shift, self.pen, self.moved = 0.0, 0.0, True
        elif token in (b"Td", b"TD") and len(args) > 1:
            leads = now["leading"] = _minus(args[-1]) if token == b"TD" else now["leading"]
            shifted, new = bool(self.shift), self._go(*args[-2:])
            return (2, b"", (leads + b" TL " if token == b"TD" else b"") + new) if shifted else None
        elif token == b"Tj":
            return (1, before, b"") if (before := self._write(args[-1:])) else None
        elif token == b"TJ" and b"[" in args:
            first = len(args) - 1 - args[::-1].index(b"[")
            return (len(args) - first, before, b"") if (before := self._write(args[first + 1:-1])) else None
        elif token == b"'":
            return 1, b"", self._go(b"0", _minus(now["leading"])) + self._write(args[-1:]) + args[-1] + b" Tj"
        elif token == b'"' and len(args) > 2:
            word, char, text = args[-3:]
            now["word"], now["char"] = number(word), number(char)
            return 3, b"", word + b" Tw " + char + b" Tc " + self._go(b"0", _minus(now["leading"])) + self._write([text]) + text + b" Tj"
        return None


def explicit(data: bytes, widths: Widths | None = None) -> bytes:
    """Obsah se stejným vzhledem, ale s posuny, které MuPDF nepokazí. Bez šířek písem jen to, co jde i bez nich."""
    if not _SHOWS.search(data):
        return data
    pen, out, done = _Pen(widths), [], 0                           # hotové kusy, kam až je původní obsah opsaný
    for token, start, at, args in operators(data):
        new = pen.step(token, [data[a:b] for a, b in args])
        if new is None:
            continue
        used, before, instead = new
        first = args[-used][0] if used else start
        out += [data[done:first], b" " + before + instead]
        done = first if used and not instead else at
    return b"".join([*out, data[done:]]) if out else data


def _letters(page) -> list[tuple]:
    return [(gid, x, y) for sp in page.get_texttrace() for _u, gid, (x, y), _box in sp["chars"]]


def _alike(page, letters: list, look) -> bool:
    """Vypadá strana pořád stejně? Písmeno posunuté o tisícinu bodu smí mít okraj o odstín jiný."""
    now, pix = _letters(page), page.get_pixmap(dpi=50)
    if len(now) != len(letters) or any(a[0] != b[0] or abs(a[1] - b[1]) > 0.02 or abs(a[2] - b[2]) > 0.02 for a, b in zip(now, letters)):
        return False
    return pix.samples == look or all(abs(a - b) < 80 for a, b in zip(pix.samples, look))


def mend(page: pymupdf.Page) -> bool:
    """Připraví stranu na apply_redactions. Obsah dostane nový objekt, protože starý může mít společný víc stran. Kdyby
    strana potom vypadala jinak (rozbitý obsah, nezvyklý obrázek v něm), vrátí se, jak byla."""
    doc = page.parent
    fonts: dict[int, dict[bytes, int]] = {}                        # obsah (0 = strana) → {jméno písma v něm: číslo objektu}
    for f in doc.get_page_fonts(page.number, full=True):
        fonts.setdefault(f[6], {})[f[4].encode()] = f[0]
    todo = []                                                      # (objekt, starý obsah, nový obsah); 0 = obsah strany
    for x in sorted(_forms(page)):                                 # vzhled se nemění, tak nevadí, že je mají i jiné strany
        old = doc.xref_stream(x) or b""
        new = explicit(old, Widths(doc, fonts.get(x) or fonts.get(0, {}), page))
        if new is not old:
            todo.append((x, old, new))
    old = page.read_contents()
    new = explicit(old, Widths(doc, fonts.get(0, {}), page))
    if new is not old:
        todo.append((0, old, new))
    if not todo:
        return False
    was, letters, look = doc.xref_get_key(page.xref, "Contents")[1], _letters(page), page.get_pixmap(dpi=50).samples
    for x, _old, new in todo:
        if not x:
            x = doc.get_new_xref()
            doc.update_object(x, "<<>>")
            doc.xref_set_key(page.xref, "Contents", f"{x} 0 R")
            doc.update_stream(x, new, new=True)
        else:
            doc.update_stream(x, new)
    if _alike(page, letters, look):
        return True
    for x, old, _new in todo:
        if x:
            doc.update_stream(x, old)
        else:
            doc.xref_set_key(page.xref, "Contents", was)
    return False


# ---------- tupé rohy čar ----------
INHERIT = b"1.0099"                                                # začátek obsahu: platí, co platilo venku
_CODE = re.compile(rb"1\.(0\d{1,3})")


def _blunt(data: bytes, table: list) -> bytes:
    """Mez špičky rohu (operátor M) všude těsně nad jedničkou; za desetinnou čárkou je číslo původní hodnoty v tabulce."""
    out, done = [INHERIT + b" M\n"], 0
    for token, _start, _at, args in operators(data):
        if token == b"M" and args:
            a, b = args[-1]
            if data[a:b] not in table and len(table) < 98:
                table.append(data[a:b])
            if data[a:b] in table:
                out += [data[done:a], b"1.%04d" % (table.index(data[a:b]) + 1)]
                done = b
    return b"".join([*out, data[done:]])


def _sharp(data: bytes, table: list) -> bytes:
    """Zpět na původní hodnoty."""
    out, done = [], 0
    for token, _start, at, args in operators(data):
        if token == b"M" and args and (code := _CODE.fullmatch(data, *args[-1])):
            a, b = args[-1]
            k = int(code[1].ljust(4, b"0"))                        # MuPDF píše 1.001 místo 1.0010
            if k == 99:
                out.append(data[done:a])
                done = at
            elif 0 < k <= len(table):
                out += [data[done:a], table[k - 1]]
                done = b
    return b"".join([*out, data[done:]])


def _forms(page) -> set[int]:
    doc = page.parent
    return {x[0] for x in doc.get_page_xobjects(page.number) if doc.xref_get_key(x[0], "Subtype")[1] == "/Form"}


@contextmanager
def blunt_corners(page: pymupdf.Page):
    """Po dobu bloku mají čáry strany i vnořených obsahů tupé rohy, takže MuPDF pozná, že leží celé pod pruhem."""
    doc, table, touched = page.parent, [], _forms(page)
    for x in touched:
        doc.update_stream(x, _blunt(doc.xref_stream(x) or b"", table))
    own = doc.get_new_xref()                                       # obsah může mít strana společný s jinou
    doc.update_object(own, "<<>>")
    doc.update_stream(own, _blunt(page.read_contents(), table), new=True)
    doc.xref_set_key(page.xref, "Contents", f"{own} 0 R")
    try:
        yield
    finally:
        for x in {*touched, *_forms(page), *page.get_contents()}:
            old = doc.xref_stream(x) or b""
            new = _sharp(old, table)
            if new != old:
                doc.update_stream(x, new)
