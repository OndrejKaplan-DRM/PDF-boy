"""Rozbitá textová vrstva skenu (D-039): sken, který už text má od skeneru nebo cizího programu, ale ten text je
nesmysl („po le č ník“, „s I užeb“, „druh~“). PDF-boy to pozná a nabídne „Rozpoznat znovu“; OCR pak v kopii starou
vrstvu nahradí. Vzorek je umělý (tests/layer_sample.py); skutečné dokumenty do repa nepatří."""
import os
import sys

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(__file__))
import layer_sample  # noqa: E402

from pdfboy.config import Config  # noqa: E402
from pdfboy.core import docinfo, ocr, ocr_out  # noqa: E402
from pdfboy.ui import dialogs, ocr_ui, style  # noqa: E402

needs_data = pytest.mark.skipif(not ocr.languages(), reason="chybí ocr/tessdata (python packaging/get_tessdata.py)")


def test_clean_and_broken_layers_are_told_apart(tmp_path):
    for seed in (1, 7, 42):
        layer_sample.make(str(tmp_path / "cisty.pdf"), broken=False, seed=seed)
        layer_sample.make(str(tmp_path / "rozbity.pdf"), broken=True, seed=seed)
        clean = docinfo.layer_quality(pymupdf.open(str(tmp_path / "cisty.pdf"))[0])
        bad = docinfo.layer_quality(pymupdf.open(str(tmp_path / "rozbity.pdf"))[0])
        assert clean is not None and clean < docinfo.REPLACE_FROM and bad >= 0.5, (seed, clean, bad)
    doc = pymupdf.open()                                    # obyčejná stránka s textem (ne sken) se neposuzuje
    doc.new_page().insert_text((50, 80), "Firma společnosti je zapsána v obchodním rejstříku.")
    assert docinfo.layer_quality(doc[0]) is None


@pytest.mark.parametrize("line, broken", [
    ("Firma společnosti je: Lipová alej s.r.o., IČO 12345678, sídlo Horní Bříza", False),
    ("Článek II: Předmět podnikání společnosti podle § 5 odst. 2 zákona č. 89/2012 Sb.", False),
    ("PhDr. Jana Nováková, Ph.D., a Ing. Petr Svoboda podepsali smlouvu 1. 3. 2026", False),
    ("Zu druh~: Jako jediný společník společnosti", True),
    ("U byt ovací s I užb y a stravování", True),
    ("Po sk yto vání software a poradenství v oblasti", False),       # jeden kousek na šest slov: ještě ne
])
def test_line_rule(line, broken):
    assert docinfo.line_broken(line.split()) is broken


@pytest.fixture()
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    style.apply(app, cfg)
    from pdfboy.ui.mainwin import MainWindow
    w = MainWindow(cfg)
    w.show()
    yield w
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None


@pytest.mark.skipif(not ocr_ui.data_dir(), reason="chybí ocr/tessdata")
def test_window_offers_recognize_again_only_for_broken_layer(win, tmp_path):
    from PySide6.QtTest import QTest
    layer_sample.make(str(tmp_path / "cisty.pdf"), broken=False)
    layer_sample.make(str(tmp_path / "rozbity.pdf"), broken=True)
    win.open_path(str(tmp_path / "cisty.pdf"))
    QTest.qWait(700)
    assert not win.ocr_bar.isVisible()
    win.open_path(str(tmp_path / "rozbity.pdf"))
    QTest.qWait(700)
    assert win.ocr_bar.isVisible() and "rozbitý" in win.ocr_bar.label.text()
    assert win.ocr_bar.action.text().startswith("Rozpoznat znovu") and win.ocr_bar.replace


@needs_data
def test_recognize_again_replaces_the_broken_layer_in_the_copy(tmp_path):
    src = str(tmp_path / "rozbity.pdf")
    layer_sample.make(src, broken=True)
    before = open(src, "rb").read()
    keep = ocr_out.run(src, out_pdf=str(tmp_path / "beze.pdf"), careful=False)          # bez nahrazení: vrstva zůstane
    kept = pymupdf.open(keep["vystupy"]["pdf"])[0]
    assert docinfo.own_layer(kept) and docinfo.layer_quality(kept) is None                # naše stránka: nehlásit
    assert docinfo.layer_quality(kept, mine=True) >= 0.5
    rep = ocr_out.run(src, out_pdf=str(tmp_path / "znovu.pdf"), careful=False, replace=True)
    out = pymupdf.open(rep["vystupy"]["pdf"])[0]
    text = out.get_text()
    assert rep["nahrazeno"] == [1] and docinfo.layer_quality(out, mine=True) < docinfo.BAD_LAYER, text[:300]
    assert "společnosti" in text and "Předmětem podnikání" in text
    assert open(src, "rb").read() == before                                              # originál beze změny


def test_layer_from_a_scanner_app_is_always_suspect(tmp_path):
    """Vrstva z mobilní skenovací aplikace vypadá jako text, ale bývá nespolehlivá v číslech (Adobe Scan, 2026-12-08:
    37 % slov, 13 chybných čísel z 39) – odhad podle rozbitých slov ji nepozná, pozná ji jméno aplikace."""
    src = str(tmp_path / "aplikace.pdf")
    layer_sample.make(src, broken=False)
    doc = pymupdf.open(src)
    assert docinfo.scanner_layer(doc[0]) is None                                   # skener bez známé aplikace
    doc.set_metadata({"producer": "Adobe Acrobat DC Paper Capture Plug-in", "creator": "Adobe Scan for Android 25.07"})
    doc.save(str(tmp_path / "aplikace2.pdf"))
    assert docinfo.scanner_layer(pymupdf.open(str(tmp_path / "aplikace2.pdf"))[0]) == "Paper Capture"


def test_form_rows_are_grouped_by_position_when_lines_are_cell_fragments():
    words = [(10, 100, 40, 110, "Hrubá", 0, 0, 0), (45, 100, 70, 110, "mzda", 0, 1, 0), (200, 101, 230, 111, "11000", 1, 0, 0),
             (10, 120, 50, 130, "Čistá", 2, 0, 0), (55, 120, 75, 130, "mzda", 2, 1, 0), (200, 119, 230, 129, "9724", 3, 0, 0)]
    assert docinfo.rows_by_position(words) == [["Hrubá", "mzda", "11000"], ["Čistá", "mzda", "9724"]]
