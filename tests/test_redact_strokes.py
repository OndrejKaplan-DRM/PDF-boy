"""Kresba z čar celá pod pruhem a druhá kopie hodnot formuláře nesmějí po začernění zůstat v souboru; okolí se nezmění (D-091)."""
import pymupdf
import pytest

from pdfboy.core import leading, redact

INK = (0, 0, 0.6)


def _page(width, frame=True):
    """Podpis z křivek a lomené čáry; kolem rámeček přes celou stranu, barevný podklad a vedle pruhu drobná plná kresba."""
    d = pymupdf.open()
    p = d.new_page(width=500, height=400)
    if frame:
        p.draw_rect(pymupdf.Rect(20, 20, 480, 380), color=(0.7, 0, 0), fill=(1, 1, 0.8), width=1.5)
    s = p.new_shape()
    for k in range(6):
        s.draw_bezier((100 + 15 * k, 200), (105 + 15 * k, 180), (110 + 15 * k, 212), (115 + 15 * k, 196))
    s.draw_polyline([(100 + 5 * k, 215 - (k * 7) % 11) for k in range(19)])
    s.finish(color=INK, width=width, closePath=False)
    s.commit()
    box = pymupdf.Rect(next(g["rect"] for g in p.get_drawings() if g["color"] and g["color"][2] > 0.5))
    p.draw_rect(pymupdf.Rect(box.x1 + 7, 200, box.x1 + 9, 204), color=None, fill=(0, 0.6, 0))
    return d, box


@pytest.mark.parametrize("turn", [0, 90])
@pytest.mark.parametrize("width, spare", [(0.5, 1), (1, 1), (1, 6), (2, 3), (2, 12)])
def test_drawn_signature_does_not_stay_under_the_bar(width, spare, turn):
    d, box = _page(width)
    p = d[0]
    spare = min(spare, 6)                                          # drobná kresba vedle leží 7 bodů od podpisu
    p.set_rotation(turn)
    p.add_redact_annot((box + (-spare, -spare, spare, spare)).quad, fill=(0, 0, 0), cross_out=False)
    redact.finalize_redactions(d)
    left = d[0].get_drawings()
    assert not [g for g in left if g["color"] and g["color"][2] > 0.5]
    assert [g for g in left if g["color"] and g["color"][0] > 0.6 and g["fill"]]                 # rámeček s podkladem
    assert [g for g in left if g["fill"] and abs(g["fill"][1] - 0.6) < 0.02 and g["fill"][0] < 0.1]   # drobná kresba vedle


def test_line_corners_come_back_as_they_were():
    raw = b"q 2 w 10 M 0 0 5 5 re S 3.864 M (cena 10 M Kc) Tj Q q 4 M 1 1 m 2 2 l S Q"
    table = []
    blunt = leading._blunt(raw, table)
    assert b" 10 M 0" not in blunt and b"(cena 10 M Kc)" in blunt
    assert leading._sharp(blunt, table).strip() == raw


def test_second_copy_of_form_values_goes_away():
    d = pymupdf.open()
    p = d.new_page()
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.field_value = "jmeno", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(40, 130, 250, 150), "TAJNE"
    p.add_widget(w)
    x = d.get_new_xref()
    d.update_object(x, "<<>>")
    d.update_stream(x, b"<datasets><jmeno>TAJNE</jmeno></datasets>", new=True)
    d.xref_set_key(d.pdf_catalog(), "AcroForm/XFA", f"{x} 0 R")
    p.add_redact_annot(pymupdf.Rect(30, 120, 300, 160).quad, fill=(0, 0, 0), cross_out=False)
    redact.finalize_redactions(d)
    out = pymupdf.open("pdf", d.tobytes(garbage=3))
    assert not any(b"TAJNE" in (out.xref_stream(k) or b"") for k in range(1, out.xref_length()) if out.xref_is_stream(k))
