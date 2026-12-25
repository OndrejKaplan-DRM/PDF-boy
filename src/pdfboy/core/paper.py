"""Souřadnice strany ↔ zápis do PDF, správně i na straně, která nezačíná v rohu listu (ořez, posunutý list) – D-089.

PyMuPDF má dvě díry, které se projeví až na takové straně:
1. transformation_matrix na otočené straně na výřez zapomene a s ní i kreslení přes Shape (tedy i výplň začernění),
2. TextWriter posune text o rozdíl mezi horním a dolním okrajem výřezu.
Proto se do obsahu strany píše jen přes tento modul."""
from __future__ import annotations

import pymupdf


def to_pdf(page) -> pymupdf.Matrix:
    """Bod neotočené strany (počátek nahoře vlevo) → zápis do PDF (počátek dole vlevo)."""
    mu = pymupdf.mupdf
    seen, box = mu.FzMatrix(), mu.FzRect(mu.FzRect.Fixed_UNIT)
    mu.pdf_page_transform(page._pdf_page(), box, seen)             # zápis do PDF → strana, jak je vidět
    return page.rotation_matrix * ~pymupdf.Matrix(pymupdf.JM_py_from_matrix(seen))


def slip(page) -> pymupdf.Point:
    """O kolik jinam podat text TextWriteru, aby seděl i na straně, která je nahoře a dole oříznutá různě (jinak nula)."""
    real, crop = to_pdf(page), page.cropbox_position
    height = (page.rect * page.derotation_matrix).normalize().height
    return pymupdf.Point(real.e - crop.x, crop.y + page.mediabox.y0 + height - real.f)


def add_content(page, ops: str) -> None:
    """Přidá na konec obsahu strany operátory v souřadnicích PDF. Dosavadní obsah se nejdřív uzavře, aby po sobě nenechal posun."""
    page.wrap_contents()
    pymupdf.TOOLS._insert_contents(page, (ops + "\n").encode("latin-1"), 1)


def add_below(page, ops: str) -> None:
    """Totéž pod dosavadní obsah."""
    pymupdf.TOOLS._insert_contents(page, ("q\n" + ops + "\nQ\n").encode("latin-1"), 0)


def blacken(page, rects) -> None:
    """Černé plochy přes vše, co na straně je."""
    back = to_pdf(page)
    boxes = [(pymupdf.Rect(r) * back).normalize() for r in rects]
    add_content(page, "q 0 g 0 G 1 w " + " ".join(f"{b.x0:.3f} {b.y0:.3f} {b.width:.3f} {b.height:.3f} re" for b in boxes) + " B Q")
