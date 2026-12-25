"""Souřadnice strany ↔ zápis do PDF, správně i na straně, která nezačíná v rohu listu (ořez, posunutý list) – D-089.

PyMuPDF má dvě díry, které se projeví až na takové straně:
1. transformation_matrix na otočené straně na výřez zapomene a s ní i kreslení přes Shape (tedy i výplň začernění),
2. TextWriter posune text o rozdíl mezi horním a dolním okrajem výřezu.
Proto se do obsahu strany píše jen přes tento modul.

Třetí díra se týká stran s vlastní jednotkou (UserUnit: velké výkresy, některé tiskárny): text, obraz i rozměr strany PyMuPDF
přepočítá, otočení, kreslení a TextWriter ne. Značka začernění pak na otočené straně padla vedle a slovo v souboru zůstalo (D-130).
Opravuje se to rovnou v PyMuPDF, při načtení tohoto modulu, protože tytéž matice používá i uvnitř. Stran bez vlastní jednotky se
oprava netýká."""
from __future__ import annotations

import pymupdf

mu = pymupdf.mupdf


def unit(page) -> float:
    """Kolik bodů má jednotka, ve které je strana zapsaná. Skoro vždy 1."""
    return _unit(page._pdf_page().obj())


def _unit(obj) -> float:
    return obj.pdf_dict_get_real_default(mu.PDF_ENUM_NAME_UserUnit, 1.0) or 1.0


def _mend() -> None:
    page, writer = pymupdf.Page, pymupdf.TextWriter
    size, derotation, drawing, write = pymupdf.JM_cropbox_size, page.derotation_matrix.fget, page.transformation_matrix.fget, writer.write_text

    def cropbox_size(obj):
        at, k = size(obj), _unit(obj)
        return at if k == 1 else mu.fz_make_point(at.x * k, at.y * k)

    def derotation_matrix(self):
        m = derotation(self)
        return m if m == pymupdf.Identity or unit(self) == 1 else ~self.rotation_matrix

    def transformation_matrix(self):
        return drawing(self) if not self.rotation or unit(self) == 1 else ~to_pdf(self)

    def write_text(self, page, color=None, opacity=-1, overlay=1, morph=None, matrix=None, render_mode=0, oc=0):
        if unit(page) != 1:
            if morph:
                at = pymupdf.Matrix(1, 0, 0, 1, *(morph[0] * self.ictm))
                matrix, morph = ~at * morph[1] * at, None
            matrix = (matrix or pymupdf.Matrix(1, 1)) * self.ctm * to_pdf(page) * ~_shift(page)
        return write(self, page, color, opacity, overlay, morph, matrix, render_mode, oc)

    pymupdf.JM_cropbox_size = cropbox_size
    page.derotation_matrix, page.transformation_matrix = property(derotation_matrix), property(transformation_matrix)
    writer.write_text = write_text


def _shift(page) -> pymupdf.Matrix:
    """Posun, který před text zapíše sám TextWriter."""
    crop, turned = page.cropbox_position, page.rect.height - page.rect.width if page.rotation in (90, 270) else 0
    return pymupdf.Matrix(1, 0, 0, 1, crop.x, crop.y + page.mediabox.y0 - turned)


def to_pdf(page) -> pymupdf.Matrix:
    """Bod neotočené strany (počátek nahoře vlevo) → zápis do PDF (počátek dole vlevo)."""
    mu = pymupdf.mupdf
    seen, box = mu.FzMatrix(), mu.FzRect(mu.FzRect.Fixed_UNIT)
    mu.pdf_page_transform(page._pdf_page(), box, seen)             # zápis do PDF → strana, jak je vidět
    return page.rotation_matrix * ~pymupdf.Matrix(pymupdf.JM_py_from_matrix(seen))


def text_at(page, at, d, sx: float = 1) -> str:
    """Operátor Tm: text od bodu `at` neotočené strany směrem `d` (y dolů), `sx` = zúžení. Velikost písma se pak píše v bodech strany, i když
    má strana vlastní jednotku."""
    m = pymupdf.Matrix(d[0] * sx, d[1] * sx, d[1], -d[0], at[0], at[1]) * to_pdf(page)
    return " ".join(f"{v:.5f}" for v in (m.a, m.b, m.c, m.d)) + f" {m.e:.3f} {m.f:.3f} Tm"


def slip(page) -> pymupdf.Point:
    """O kolik jinam podat text TextWriteru, aby seděl i na straně, která je nahoře a dole oříznutá různě (jinak nula)."""
    if unit(page) != 1:                                            # tam sedí sám (viz _mend)
        return pymupdf.Point()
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


_mend()
