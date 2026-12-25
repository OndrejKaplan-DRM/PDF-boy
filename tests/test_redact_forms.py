"""Začerněné pole formuláře nezůstane v souboru ani tam, kam na něj vede odkaz odjinud než ze strany: strom značek přístupného PDF,
pořadí výpočtů, společné pole pro víc políček. A co pruh jen protíná, neodnese s sebou pozadí strany ani cizí text (D-092)."""
import pymupdf
import pytest
from test_redact_leftovers import _content, _inside, _redacted, _stream

from pdfboy.core import catalog

BAR = pymupdf.Rect(60, 100, 280, 160)
HIDDEN = "TAJNEJMENO"


def _box(doc, page, y, more="", parent=0):
    """Vyplněné políčko: `more` = klíče samotného pole, parent = pole nad ním."""
    look = _stream(doc, "<</Type/XObject/Subtype/Form/BBox[0 0 200 20]/Resources<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>",
                   f"/Tx BMC BT /Helv 12 Tf 2 5 Td ({HIDDEN}) Tj ET EMC".encode())
    x = doc.get_new_xref()
    up = f"/Parent {parent} 0 R" if parent else ""
    doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[70 {y} 270 {y + 20}]/F 4{more}{up}/AP<</N {look} 0 R>>/P {page.xref} 0 R>>")
    doc.xref_set_key(page.xref, "Annots", catalog.array([*catalog.refs(doc, page.xref, "Annots"), x]))
    return x


def _form(doc, fields, order=()):
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields{catalog.array(fields)}/CO{catalog.array(list(order))}/DA(/Helv 12 Tf 0 g)>>")


def _tag(doc, page, xref):
    """Zapíše poznámku nebo políčko do stromu značek, jak to dělá Acrobat i Word."""
    root, element = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(element, f"<</Type/StructElem/S/Form/P {root} 0 R/Pg {page.xref} 0 R/K[<</Type/OBJR/Obj {xref} 0 R/Pg {page.xref} 0 R>>]>>")
    doc.update_object(root, f"<</Type/StructTreeRoot/K[{element} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")


FIELD = f"/FT/Tx/T(jmeno)/V({HIDDEN})/DV({HIDDEN})/DA(/Helv 12 Tf 0 g)"


@pytest.mark.parametrize("case", ["prosté", "ve stromu značek", "v pořadí výpočtů", "jedno políčko pod polem", "dvě políčka pod polem"])
def test_value_of_a_redacted_field_is_nowhere_in_the_file(tmp_path, case):
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    page.insert_text((60, 60), "VEREJNE")
    if "pod polem" in case:
        parent = doc.get_new_xref()
        kids = [_box(doc, page, y, parent=parent) for y in ((150, 172) if case.startswith("dvě") else (150,))]
        doc.update_object(parent, f"<<{FIELD}/Kids{catalog.array(kids)}>>")
        _form(doc, [parent], [parent])
    else:
        x = _box(doc, page, 150, FIELD)
        _form(doc, [x], [x] if "výpočtů" in case else [])
        if "značek" in case:
            _tag(doc, page, x)
    _pictures, out = _redacted(doc, tmp_path, [BAR])
    assert not _inside(out, HIDDEN)
    assert "VEREJNE" in out[0].get_text() and not list(out[0].widgets())


def test_typed_note_known_to_the_tag_tree_goes_too(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    note = page.add_freetext_annot(pymupdf.Rect(70, 120, 250, 150), HIDDEN)
    _tag(doc, page, note.xref)
    _pictures, out = _redacted(doc, tmp_path, [BAR])
    assert not _inside(out, HIDDEN)


def test_same_field_on_the_next_page_keeps_its_value(tmp_path):
    doc = pymupdf.open()
    pages = [doc.new_page(width=400, height=300) for _ in range(2)]
    pages = [doc[p] for p in range(2)]
    parent = doc.get_new_xref()
    kids = [_box(doc, page, 150, parent=parent) for page in pages]
    doc.update_object(parent, f"<<{FIELD}/Kids{catalog.array(kids)}>>")
    _form(doc, [parent], [parent])
    _pictures, out = _redacted(doc, tmp_path, [BAR])
    assert not list(out[0].widgets())
    assert [w.field_value for w in out[1].widgets()] == [HIDDEN]
    form = out.xref_get_key(out.pdf_catalog(), "AcroForm")[1]
    form = int(form.split()[0]) if form.endswith("R") else 0
    assert len(catalog.refs(out, form or out.pdf_catalog(), "CO" if form else "AcroForm/CO")) == 1      # Acrobat ho dál počítá


# ---------- co pruh jen protíná ----------
ROUNDED = (b"q 1 .86 .85 rg 0 0 400 300 re f Q "                                                            # růžové pozadí strany
           b"q 1 g 0 G 1 w 40 100 m 40 104 44 108 48 108 c 192 108 l 196 108 200 104 200 100 c 200 88 l 200 84 196 80 192 80 c "
           b"48 80 l 44 80 40 84 40 88 c h B Q ")


def _pixel(page, x, y):
    pix = page.get_pixmap(clip=pymupdf.Rect(x, y, x + 1, y + 1))
    return pix.pixel(0, 0)


def test_background_stays_when_the_bar_covers_a_corner_of_a_rounded_box(tmp_path):
    """Tiskopis přiznání k dani: políčka mají zaoblené rohy a pruh přes jeden z nich smazal růžové pozadí celé strany."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    _content(page, ROUNDED)
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(150, 185, 260, 230)])
    assert _pixel(out[0], 380, 20)[1] < 235                                                                 # pozadí
    assert _pixel(out[0], 60, 191)[0] < 200                                                                 # horní hrana políčka


def test_circled_answer_goes_whole(tmp_path):
    """Kroužek kolem odpovědi něco říká, i když pod pruh sahá jen kousek."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    page.draw_circle(pymupdf.Point(150, 120), 20)
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(150, 95, 260, 145)])
    assert _pixel(out[0], 130, 120)[0] > 200 and not _curves(out[0])


def _curves(page):
    return [it for path in page.get_drawings() for it in path["items"] if it[0] == "c"]


def test_strict_removal_only_where_something_is_hidden(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    page.draw_circle(pymupdf.Point(330, 60), 20)
    page.draw_rect(pymupdf.Rect(40, 200, 360, 230))
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(330, 30, 380, 90), pymupdf.Rect(100, 195, 200, 235)])
    assert not _curves(out[0])
    assert any(path["rect"].width > 300 for path in out[0].get_drawings())                                  # rámeček pod druhým pruhem


@pytest.mark.parametrize("turn", [0, 90])
def test_watermark_letter_does_not_take_text_beside_the_bar(tmp_path, turn):
    """Střed velkého šikmého písmene leží na slově vedle pruhu; zmizet má písmeno vodoznaku, ne to slovo."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    at = pymupdf.Point(150, 200)
    page.insert_text(at, "W", fontsize=110, morph=(at, pymupdf.Matrix(1, 1).prerotate(40)), color=(0, 0.7, 0.6))
    (x0, y0, x1, y1), = (c["bbox"] for b in page.get_text("rawdict")["blocks"] for ln in b["lines"] for s in ln["spans"] for c in s["chars"])
    middle = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
    page.insert_text(middle + (-12, 4), "SOUSED")
    page.set_rotation(turn)
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(x0, middle.y + 12, x1, middle.y + 36)])
    assert out[0].get_text().split() == ["SOUSED"]
