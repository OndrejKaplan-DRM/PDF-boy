"""Okno „Převod – pracovní kopie“ (D-042): model → upravitelný dokument → zpět beze ztrát, nejistá místa a jejich potvrzení,
úpravy tabulek, uložení .docx a .xlsx, rámečky originálu, příkaz `prevod --model` a okno bez OCR knihoven.
Jen vymyšlené dokumenty."""
import json
import os
import subprocess
import sys

import pymupdf
import pytest

from pdfboy.core import conv_model, convert
from pdfboy.core.conv_model import Cell, Doc, Page, Para, Picture, Run, Table

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.set_rect(pix.irect, (40, 90, 200))
    return pix.tobytes("png")


def _model() -> Doc:
    p1 = Page([Para([Run("Faktura č. 2026/118", bold=True)], "h1", "center", (60, 50, 400, 80)),
               Para([Run("Dodavatel: Modrá louka s.r.o., Lipová 12, Brno. Splatnost 14 dní, "), Run("15. 1. 2026", unsure=True),
                     Run(".")], "p", "left", (60, 90, 520, 130)),
               Table([[Cell("Položka", bold=True), Cell("Ks", bold=True), Cell("Cena", bold=True)],
                      [Cell("Papír A4"), Cell("10"), Cell("1 275,50", unsure=True)],
                      [Cell("Toner"), Cell("2"), Cell("2 400")]], False, ["řádek 2: kontrola"], "form0", (60, 140, 520, 220)),
               Picture(_png(), 80, 40, "razítko (přečteno: Modrá louka)", (380, 600, 460, 640))],
              "ocr", [], (595.0, 842.0))
    p2 = Page([Para([Run("Druhá strana – poznámka.")], "p", "left", (60, 60, 300, 80))], "text", [], (595.0, 842.0))
    return Doc([p1, p2], "faktura")


def _pdf(tmp_path) -> str:
    path = str(tmp_path / "faktura.pdf")
    d = pymupdf.open()
    for t in ("Faktura č. 2026/118", "Druhá strana"):
        pg = d.new_page()
        pg.insert_text((60, 70), t, fontsize=14)
    d.save(path)
    return path


def _win(app, tmp_path, model=None):
    from pdfboy.ui import convert_win
    w = convert_win.ConvertWindow(None, model or _model(), _pdf(tmp_path), [0, 1], str(tmp_path / "faktura"))
    w.force_close = True
    w.show()
    app.processEvents()
    return w


def _same(a: Doc, b: Doc):
    assert len(a.pages) == len(b.pages)
    for pa, pb in zip(a.pages, b.pages):
        ka = [type(x).__name__ for x in pa.blocks]
        kb = [type(x).__name__ for x in pb.blocks]
        assert ka == kb, (ka, kb)
        for x, y in zip(pa.blocks, pb.blocks):
            if isinstance(x, Para):
                assert x.text == y.text and x.kind == y.kind and x.align == y.align
                assert [r.text for r in x.runs if r.unsure] == [r.text for r in y.runs if r.unsure]
            elif isinstance(x, Table):
                assert [[c.text for c in r] for r in x.rows] == [[c.text for c in r] for r in y.rows]
                assert [[c.unsure for c in r] for r in x.rows] == [[c.unsure for c in r] for r in y.rows]
                assert x.notes == y.notes and x.group == y.group
            else:
                assert x.png == y.png


def test_model_json_round_trip_keeps_everything():
    m = _model()
    back = conv_model.from_dict(json.loads(json.dumps(conv_model.to_dict(m))))
    _same(m, back)
    assert back.pages[0].blocks[2].box == (60, 140, 520, 220) and back.pages[0].size == (595.0, 842.0)


def test_window_shows_model_and_exports_it_back_unchanged(app, tmp_path):
    from pdfboy.ui import convert_win
    w = _win(app, tmp_path)
    try:
        _same(w.model, convert_win.export_model(w.doc, w.images, "faktura"))
        assert "PRACOVNÍ KOPIE" in w.banner.text() and "ke kontrole 2" in w.counts.text()
        assert w.orig.pix is not None and len(w.orig.boxes) == 4                    # originál s rámečky bloků vlevo
    finally:
        w.close()


def test_next_unsure_and_confirm_clear_yellow(app, tmp_path):
    w = _win(app, tmp_path)
    try:
        w.next_unsure()
        assert w.edit.textCursor().selectedText() in ("15. 1. 2026", "1 275,50")
        w.confirm()                                                                 # potvrdí a skočí na další
        w.confirm()
        assert w._unsure_count() == 0
        from pdfboy.ui import convert_win
        out = convert_win.export_model(w.doc, w.images)
        assert not any(c.unsure for t in out.tables() for r in t.rows for c in r)
    finally:
        w.close()


def test_click_on_frame_moves_cursor_and_cursor_highlights_frame(app, tmp_path):
    w = _win(app, tmp_path)
    try:
        w.goto_block(2)                                                             # tabulka
        app.processEvents()
        assert w.edit.textCursor().currentTable() is not None and w.orig.current == 2
        w.goto_block(0)
        app.processEvents()
        assert w.orig.current == 0
    finally:
        w.close()


def test_table_rows_add_delete_and_copy_as_tsv(app, tmp_path):
    from PySide6.QtWidgets import QApplication
    w = _win(app, tmp_path)
    try:
        w.goto_block(2)
        t = w.edit.textCursor().currentTable()
        w.row_add()                                                                 # prázdný řádek pod záhlaví, kurzor v něm
        assert t.rows() == 4 and t.cellAt(w.edit.textCursor()).row() == 1
        w.row_del()                                                                 # zase pryč, kurzor zůstane v tabulce
        assert t.rows() == 3 and w.edit.textCursor().currentTable() is not None
        w.edit.setTextCursor(t.cellAt(2, 0).firstCursorPosition())
        w.row_del()                                                                 # „Toner“
        w.copy_table()
        tsv = QApplication.clipboard().text().splitlines()
        assert tsv == ["Položka\tKs\tCena", "Papír A4\t10\t1 275,50"]
    finally:
        w.close()


def test_saves_valid_docx_and_xlsx_with_edits(app, tmp_path):
    import docx
    import openpyxl
    from pdfboy.ui import dialogs
    w = _win(app, tmp_path)
    try:
        w.goto_block(1)
        cur = w.edit.textCursor()
        cur.movePosition(cur.MoveOperation.EndOfBlock)
        cur.insertText(" Doplněno ručně.")
        dialogs.path_hook = lambda title, default: default
        pd, px = w.save_docx(), w.save_xlsx()
    finally:
        dialogs.path_hook = None
        w.close()
    assert os.path.basename(pd) == "faktura (převod).docx" and os.path.basename(px) == "faktura (převod).xlsx"
    text = "\n".join(p.text for p in docx.Document(pd).paragraphs)
    assert "Doplněno ručně." in text and "Druhá strana – poznámka." in text and "— strana" not in text
    ws = openpyxl.load_workbook(px).worksheets[0]
    assert ws["C2"].value == 1275.5 and ws["A1"].value == "Položka"


def test_window_module_does_not_load_ocr_or_image_libraries():
    code = ("import sys; sys.path.insert(0, 'src'); import pdfboy.ui.convert_win; "
            "bad = [m for m in ('PIL', 'numpy', 'cv2', 'pdfboy.core.ocr', 'pdfboy.core.convert') if m in sys.modules]; "
            "print(bad); sys.exit(1 if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stdout + r.stderr


def test_prevod_writes_model_for_window(app, tmp_path):
    src = str(tmp_path / "text.pdf")
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((60, 80), "Nadpis dokumentu", fontsize=20)
    y = 130
    for row in (("Položka", "Množství", "Cena"), ("Papír", "10", "275,50"), ("Toner", "2", "2 400"), ("Sešit", "5", "60")):
        for x, t in zip((60, 260, 420), row):
            pg.insert_text((x, y), t, fontsize=11)
        y += 18
    d.save(src)
    out = str(tmp_path / "model.json")
    code = "import sys; from pdfboy.cli import main; sys.exit(main(sys.argv[1:]))"
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    r = subprocess.run([sys.executable, "-c", code, "prevod", src, "--model", out, "--bez-docx", "--bez-xlsx", "--json"],
                       capture_output=True, encoding="utf-8", errors="replace", env=env)
    assert r.returncode == 0, r.stderr
    data = json.load(open(out, encoding="utf-8"))
    assert data["zdroj"].endswith("text.pdf") and data["strany_zdroje"] == [0]
    model = conv_model.from_dict(data)
    assert model.tables() and model.pages[0].blocks[0].box is not None
    from pdfboy.ui import convert_win
    w = convert_win.ConvertWindow(None, model, data["zdroj"], data["strany_zdroje"], str(tmp_path / "text"))
    w.force_close = True
    try:
        w.show()
        app.processEvents()
        assert w.edit.document().toPlainText().count("Papír") == 1
    finally:
        w.close()
