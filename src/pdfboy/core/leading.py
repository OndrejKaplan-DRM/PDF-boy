"""Příprava obsahu strany na apply_redactions: řádkování napsané výslovně a čáry s tupými rohy.

apply_redactions obsah strany přepisuje a posun „Td“ mění na „TD“, které zároveň nastaví řádkování. Operátory ' " a T*,
které se na řádkování spoléhají (běžné ve výstupu Ghostscriptu), pak skočí o jinou výšku a řádky, kterých se začernění
nebo oprava netýká, se na straně pohnou. Proto se předem přepíšou na posun s číslem; strana vypadá stejně.
K čarám přičítá místo na špičky rohů, až desetinásobek jejich tloušťky, a podpis z čar celý pod pruhem pak nesmaže, protože ho
za zakrytý nepovažuje. Po dobu mazání proto mají čáry rohy tupé (D-091)."""
from __future__ import annotations

import re
from contextlib import contextmanager

import pymupdf

_NEEDS = re.compile(rb"[)>]\s*['\"]|T\*")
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


def _operators(data: bytes):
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


def explicit(data: bytes) -> bytes:
    """Obsah strany se stejným vzhledem, ale bez operátorů ' \" a T*."""
    if not _NEEDS.search(data):
        return data
    out, done = [], 0                                              # hotové kusy, kam až je původní obsah opsaný
    leading, stack = b"0", []
    for token, start, at, args in _operators(data):
        if token == b"q":
            stack.append(leading)
        elif token == b"Q":
            leading = stack.pop() if stack else leading
        elif token == b"TL" and args:
            leading = data[slice(*args[-1])]
        elif token == b"TD" and args:
            leading = _minus(data[slice(*args[-1])])
        elif token == b"T*":
            out += [data[done:start], b"0 ", _minus(leading), b" Td"]
            done = at
        elif token == b"'" and args:
            out += [data[done:args[-1][0]], b" 0 ", _minus(leading), b" Td ", data[slice(*args[-1])], b" Tj"]
            done = at
        elif token == b'"' and len(args) > 2:
            word, char, text = (data[slice(*a)] for a in args[-3:])
            out += [data[done:args[-3][0]], b" ", word, b" Tw ", char, b" Tc 0 ", _minus(leading), b" Td ", text, b" Tj"]
            done = at
    return b"".join([*out, data[done:]])


def mend(page: pymupdf.Page) -> bool:
    """Připraví stranu na apply_redactions. Obsah dostane nový objekt, protože starý může mít společný víc stran. Kdyby
    strana potom vypadala jinak (rozbitý obsah, nezvyklý obrázek v něm), vrátí se, jak byla."""
    doc = page.parent
    forms = {x[0] for x in doc.get_page_xobjects(page.number) if doc.xref_get_key(x[0], "Subtype")[1] == "/Form"}
    todo = []                                                      # (objekt, starý obsah, nový obsah); 0 = obsah strany
    for x in sorted(forms):                                        # vzhled se nemění, tak nevadí, že je mají i jiné strany
        old = doc.xref_stream(x) or b""
        new = explicit(old)
        if new is not old:
            todo.append((x, old, new))
    old = page.read_contents()
    new = explicit(old)
    if new is not old:
        todo.append((0, old, new))
    if not todo:
        return False
    was, look = doc.xref_get_key(page.xref, "Contents")[1], page.get_pixmap(dpi=50).samples
    for x, _old, new in todo:
        if not x:
            x = doc.get_new_xref()
            doc.update_object(x, "<<>>")
            doc.xref_set_key(page.xref, "Contents", f"{x} 0 R")
            doc.update_stream(x, new, new=True)
        else:
            doc.update_stream(x, new)
    if page.get_pixmap(dpi=50).samples == look:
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
    for token, _start, _at, args in _operators(data):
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
    for token, _start, at, args in _operators(data):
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
