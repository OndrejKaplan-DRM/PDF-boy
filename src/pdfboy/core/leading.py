"""Řádkování v obsahu strany napsané výslovně, než do něj sáhne MuPDF.

apply_redactions obsah strany přepisuje a posun „Td“ mění na „TD“, které zároveň nastaví řádkování. Operátory ' " a T*,
které se na řádkování spoléhají (běžné ve výstupu Ghostscriptu), pak skočí o jinou výšku a řádky, kterých se začernění
nebo oprava netýká, se na straně pohnou. Proto se předem přepíšou na posun s číslem; strana vypadá stejně."""
from __future__ import annotations

import re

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


def explicit(data: bytes) -> bytes:
    """Obsah strany se stejným vzhledem, ale bez operátorů ' \" a T*."""
    if not _NEEDS.search(data):
        return data
    out, done = [], 0                                              # hotové kusy, kam až je původní obsah opsaný
    leading, stack = b"0", []
    args: list[tuple[int, int]] = []                               # operandy před operátorem: (začátek, konec)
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
        elif token == b"q":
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
        args.clear()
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
