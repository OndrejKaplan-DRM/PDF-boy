"""Pole vyplněné jiným programem bez uloženého vzhledu: po uložení má vlastní vzhled a nezáleží na tom, jestli si ho prohlížeč dokreslí."""
import pymupdf
import pytest

from pdfboy.core import annots
from pdfboy.core.vdoc import VDoc

R = pymupdf.Rect
TEXT, COMBO, CHECK = pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX, pymupdf.PDF_WIDGET_TYPE_CHECKBOX


@pytest.fixture()
def form(tmp_path):
    """Formulář, ze kterého web nebo jiný program uložil jen hodnoty."""
    doc = pymupdf.open()
    page = doc.new_page()
    for k, (kind, name, value) in enumerate(((TEXT, "jméno", "Řehoř Příkladný"), (COMBO, "stav", "ženatý"), (TEXT, "prázdné", ""), (CHECK, "souhlas", True))):
        w = pymupdf.Widget()
        w.field_type, w.field_name, w.rect, w.text_fontsize = kind, name, R(100, 100 + 40 * k, 300, 125 + 40 * k), 12
        if kind == COMBO:
            w.choice_values = ["svobodný", "ženatý"]
        w.field_value = value
        page.add_widget(w)
    for w in list(page.widgets()):
        if w.field_type != CHECK:
            doc.xref_set_key(w.xref, "AP", "null")
    path = str(tmp_path / "formulář.pdf")
    doc.save(path)
    return path


def looks(path):
    doc = pymupdf.open(path)
    return {w.field_name: doc.xref_stream(int(doc.xref_get_key(w.xref, "AP/N")[1].split()[0])) if doc.xref_get_key(w.xref, "AP/N")[0] == "xref" else None
            for w in doc[0].widgets() if w.field_type != CHECK}


def test_filled_fields_get_their_look_when_saved(form, tmp_path):
    assert set(looks(form).values()) == {None}
    v = VDoc.open(form)
    annots.note(v, 0, pymupdf.Point(500, 700), "Zkontrolováno")
    out = str(tmp_path / "po.pdf")
    v.save_as(out)
    have = looks(out)
    assert have["prázdné"] is None
    assert b"BT" in have["jméno"] and b"BT" in have["stav"]
    assert {w.field_name: w.field_value for w in pymupdf.open(out)[0].widgets()}["jméno"] == "Řehoř Příkladný"


def test_value_kept_only_in_the_group(form, tmp_path):
    """Hodnota bývá zapsaná jen u nadřazeného pole a políčko na straně ji dědí."""
    doc = pymupdf.open(form)
    x = next(w.xref for w in doc[0].widgets() if w.field_name == "jméno")
    up = doc.get_new_xref()
    doc.update_object(up, f"<</FT/Tx/T{doc.xref_get_key(x, 'T')[1] if doc.xref_get_key(x, 'T')[0] != 'string' else '(jmeno)'}/V(Brno)/Kids[{x} 0 R]/DA(/Helv 12 Tf 0 g)>>")
    for key in ("V", "T", "FT", "DA"):
        doc.xref_set_key(x, key, "null")
    doc.xref_set_key(x, "Parent", f"{up} 0 R")
    doc.saveIncr()
    assert annots.draw_blank(doc) == 2                             # políčko ze skupiny a rozevírací seznam


def test_other_fields_stay_untouched(form):
    doc = pymupdf.open(form)
    assert annots.draw_blank(doc) == 2
    before = {x: doc.xref_object(x) for x in range(1, doc.xref_length())}
    assert annots.draw_blank(doc) == 0
    assert before == {x: doc.xref_object(x) for x in range(1, doc.xref_length())}


def test_document_without_a_form(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    assert annots.draw_blank(doc) == 0
