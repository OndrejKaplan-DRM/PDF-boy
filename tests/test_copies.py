"""Tatáž strana v dokumentu dvakrát: zdvojená, vložená znovu nebo jako náhrada za jinou. Každá je samostatná (D-087)."""
import os
import random

import pymupdf
import pytest
from test_edits import _radio_doc
from uihelp import settle

from pdfboy.core import annots, edits
from pdfboy.core.vdoc import VDoc


def _doc(path):
    d = pymupdf.open()
    for k in range(3):
        d.new_page(width=300, height=200).insert_text((40, 60), f"TAJNE{k} a dalsi text")
    d.set_toc([[1, "První", 1], [1, "Druhá", 2], [1, "Třetí", 3]])
    d.set_page_labels([{"startpage": 0, "prefix": "", "style": "r", "firstpagenum": 1}])
    d.save(path)
    return path


WAYS = {"zdvojit": lambda v, path: v.duplicate([0]) and 1,
        "vložit tentýž soubor": lambda v, path: v.insert_file(3, path) and 3,
        "vyměnit za stranu téhož souboru": lambda v, path: v.replace(2, path, 0) or 2}


@pytest.mark.parametrize("way", list(WAYS))
def test_edit_of_one_copy_does_not_touch_the_other(work, way):
    """Začerněná kopie vedle nezačerněné: dřív začernění, poznámka i vyplněné pole platily pro obě strany."""
    path, out = _doc(str(work / "vstup.pdf")), str(work / "vystup.pdf")
    v = VDoc.open(path)
    row = WAYS[way](v, path)
    assert len(set(v.pages)) == v.page_count
    annots.redact_mark(v, row, [pymupdf.Rect(38, 48, 78, 64)])
    annots.note(v, 0, (200, 150), "jen k první")
    v.save_as(out)
    with pymupdf.open(out) as d:
        assert "TAJNE0" in d[0].get_text() and "TAJNE0" not in d[row].get_text() and "dalsi text" in d[row].get_text()
        assert [len(list(p.annots())) for p in d] == [1] + [0] * (d.page_count - 1)
    while v.undo():
        pass
    assert v.is_identity() and not v.dirty


def test_doubled_page_keeps_its_label_and_adds_no_bookmark(work):
    v = VDoc.open(_doc(str(work / "vstup.pdf")))
    assert v.duplicate([1, 2]) == [3, 4]
    v.save_as(str(work / "vystup.pdf"))
    with pymupdf.open(str(work / "vystup.pdf")) as d:
        assert [p.get_label() for p in d] == ["i", "ii", "iii", "ii", "iii"]
        assert [t for _l, t, _p in d.get_toc()] == ["První", "Druhá", "Třetí"]


def test_the_same_form_twice_is_filled_separately(work):
    path = str(work / "formular.pdf")
    _radio_doc(path)
    v = VDoc.open(path)
    v.insert_file(1, path)
    first, second = annots.radio_groups(v, annots.form_fields(v))
    assert annots.set_fields(v, {(1, second["choices"][1][0]): True}) == 1
    v.save_as(str(work / "obe.pdf"))
    again = VDoc.open(str(work / "obe.pdf"))
    on = [[w.field_value not in ("Off", False, "", None) for w in again.load(i).widgets()] for i in range(2)]
    assert on == [[True, False], [False, True]] and first["value"] == first["choices"][0][0]


def test_window_does_not_call_a_doubled_page_another_file(win, app, work):
    win.open_path(_doc(str(work / "vstup.pdf")))
    settle(win, app)
    win.cmd.run("page.duplicate")
    settle(win, app)
    assert win.tab().vdoc.page_count == 4 and "sloučeno" not in win.lbl["flags"].text()
    from pdfboy.ui.panels import OutlinePanel
    panel = OutlinePanel()
    panel.fill(win.tab().vdoc)
    assert [panel.topLevelItem(k).text(0) for k in range(panel.topLevelItemCount())] == ["První", "Druhá", "Třetí"]


def test_page_written_twice_in_the_file_is_split_when_opened(work):
    """PDF-boy do 0.14.3 uložil zdvojenou stranu jako odkaz na tutéž: začernění jedné by platilo pro všechny."""
    path, out = str(work / "stary.pdf"), str(work / "vystup.pdf")
    with pymupdf.open(_doc(path)) as d:
        d.select([0, 0, 1, 0, 2])
        assert d.page_xref(0) == d.page_xref(1) == d.page_xref(3)
        d.saveIncr()
    v = VDoc.open(path)
    assert v.page_count == 5 and not v.dirty and not v.can_undo()
    annots.redact_mark(v, 1, [pymupdf.Rect(38, 48, 78, 64)])
    annots.note(v, 3, (200, 150), "jen ke čtvrté")
    v.save_as(out)
    with pymupdf.open(out) as d:
        assert ["TAJNE0" in p.get_text() for p in d] == [True, False, False, True, False]
        assert [len(list(p.annots())) for p in d] == [0, 0, 0, 1, 0]
        assert len({d.page_xref(i) for i in range(5)}) == 5


def test_watermark_stays_on_its_page_when_pages_share_the_list_of_content(work):
    path = _doc(str(work / "vstup.pdf"))
    with pymupdf.open(path) as d:
        shared = d.get_new_xref()
        d.update_object(shared, f"[{d[0].get_contents()[0]} 0 R]")
        for p in d:
            d.xref_set_key(p.xref, "Contents", f"{shared} 0 R")
            d.xref_set_key(p.xref, "Resources", d.xref_get_key(d[0].xref, "Resources")[1])
        d.saveIncr()
    v = VDoc.open(path)
    edits.watermark(v, [1], "KOPIE")
    assert ["KOPIE" in v.load(i).get_text() for i in range(3)] == [False, True, False]
    assert v.undo() and not v.dirty and not any("KOPIE" in v.load(i).get_text() for i in range(3))


def test_doubled_scan_is_stored_once(work):
    path, out = str(work / "sken.pdf"), str(work / "vystup.pdf")
    pix = pymupdf.Pixmap(pymupdf.csGRAY, 600, 800, random.Random(1).randbytes(480000), 0)
    with pymupdf.open() as d:
        d.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), stream=pix.tobytes("jpg"))
        d.save(path)
    v = VDoc.open(path)
    v.duplicate([0])
    v.save_as(out)
    assert os.path.getsize(out) < 1.1 * os.path.getsize(path)
