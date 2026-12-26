"""Co mají obrázky strany zapsané navíc: vrstvu, vyhlazování a převod barev (D-142).

Když MuPDF obrázek přepíše (začernění, zmenšení souboru), založí nový objekt a tyhle údaje zapomene. Obrázek z vypnuté vrstvy se tím
na straně objevil. Který nový nahradil který starý, se pozná podle místa, kam ho obsah strany kreslí."""
from __future__ import annotations

import pymupdf

from .leading import number, operators

EXTRA = ("OC", "Interpolate", "Intent")
DEEP = 12                                                          # vnořené obsahy, které se kreslí navzájem, by nikdy neskončily


def _extra(doc, x: int) -> dict[str, str]:
    return {key: value for key in EXTRA for kind, value in [doc.xref_get_key(x, key)] if kind != "null"}


def _matrix(tokens: list[bytes]) -> pymupdf.Matrix:
    """Matice z šesti čísel; poškozený zápis nechá obrázek, kde je, a začernění nezastaví."""
    return pymupdf.Matrix(*map(number, tokens)) if len(tokens) == 6 else pymupdf.Matrix(1, 1)


def placed(page) -> list[tuple[int, pymupdf.Matrix]]:
    """Obrázky v pořadí, jak je obsah strany kreslí, i z vypnutých vrstev: (číslo objektu, umístění)."""
    doc, out = page.parent, []
    pictures = {(im[9], im[7].encode()): im[0] for im in page.get_images(full=True)}
    forms = {(owner, name.encode()): x for x, name, owner, *_ in doc.get_page_xobjects(page.number)}

    def walk(data: bytes, owner: int, at: pymupdf.Matrix, deep: int) -> None:
        saved = []
        for op, _start, _end, args in operators(data):
            if op == b"q":
                saved.append(at)
            elif op == b"Q":
                at = saved.pop() if saved else at
            elif op == b"cm":
                at = _matrix([data[a:b] for a, b in args]) * at
            elif op == b"Do" and args:
                name = (owner, data[args[-1][0] + 1:args[-1][1]])
                if name in pictures:
                    out.append((pictures[name], at))
                elif name in forms and deep < DEEP:
                    kind, own = doc.xref_get_key(forms[name], "Matrix")
                    turn = _matrix(own.strip("[]").encode().split() if kind == "array" else [])
                    walk(doc.xref_stream(forms[name]) or b"", forms[name], turn * at, deep + 1)
    walk(page.read_contents(), 0, pymupdf.Matrix(1, 1), 0)
    return out


class Extras:
    """Údaje navíc u obrázků strany; po přepsání se vrátí těm, které je nahradily."""

    def __init__(self, page):
        self.had = {im[0]: _extra(page.parent, im[0]) for im in page.get_images(full=True)}
        kinds = list(self.had.values())
        self.common = kinds[0] if kinds and all(k == kinds[0] for k in kinds) else None      # všechny stejné: na místě nezáleží
        self.places = placed(page) if kinds and self.common is None else []

    def put_back(self, page) -> None:
        new = {im[0] for im in page.get_images(full=True)} - self.had.keys()
        if not new or not any(self.had.values()):
            return
        for x, extra in ([(x, self.common) for x in new] if self.common is not None else self._heirs(page)):
            for key, value in extra.items():
                page.parent.xref_set_key(x, key, value)

    def _heirs(self, page) -> list[tuple[int, dict]]:
        """(nový obrázek, údaje toho, který byl na jeho místě). Víc obrázků na jednom místě se páruje v pořadí kreslení."""
        out, left = [], list(self.places)
        for x, at in placed(page):
            here = [k for k, (_x, was) in enumerate(left) if max(abs(a - b) for a, b in zip(at, was)) < 0.05]
            k = next((k for k in here if left[k][0] == x), here[0] if here and x not in self.had else None)
            if k is not None:
                old, _was = left.pop(k)
                if old != x:
                    out.append((x, self.had[old]))
        return out
