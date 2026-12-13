"""Kontrola nejistých míst v pracovní kopii převodu (po Ondřejově zkoušce 0.8.0): místo jde potvrdit, nahradit jiným čtením
nebo přepsat; stavy mají vlastní barvy, přenesou se do Wordu (zvýraznění a komentář s původním čtením) a do Excelu (výplň),
a model je nese i přes JSON mezi pracovním procesem a oknem. Jen vymyšlené dokumenty."""
import io
import re
import zipfile

import pymupdf
import pytest
from PySide6.QtGui import QTextCursor

from pdfboy.core import conv_docx, conv_layout, conv_model, conv_xlsx
from pdfboy.core.conv_model import CONFIRMED, FIXED, Cell, Doc, Page, Para, Run, Table


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _model() -> Doc:
    p = Page([Para([Run("Částka "), Run("1.275,50", True, alt="1 275,50", why="„.“: motory . / mezera", box=(120, 100, 170, 112)),
                    Run(" Kč je splatná "), Run("15. 1. 2026", True, why="dvě čtení se lišila", box=(260, 100, 320, 112)),
                    Run(" a "), Run("žlufoučký", True, alt="žluťoučký", box=(340, 100, 400, 112)), Run(" kůň.")],
                   "p", "left", (60, 96, 520, 116)),
              Table([[Cell("Položka", bold=True), Cell("Cena", bold=True)],
                     [Cell("Papír"), Cell("12,50", True, alt="12,80", why="přepočet tabulky nesedí", box=(300, 150, 340, 162))],
                     [Cell("Toner"), Cell("3,00")]], False, [], "", (60, 140, 520, 200))],
             "ocrboy", [], (595.0, 842.0))
    return Doc([p], "doklad")


def _pdf(tmp_path) -> str:
    path = str(tmp_path / "doklad.pdf")
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((120, 110), "1.275,50 Kc 15. 1. 2026 zlutoucky", fontsize=11)
    d.save(path)
    return path


def _win(app, tmp_path):
    from pdfboy.ui import convert_win
    w = convert_win.ConvertWindow(None, _model(), _pdf(tmp_path), [0], str(tmp_path / "doklad"))
    w.force_close = True
    w.show()
    app.processEvents()
    return w


def _pump(app, n=5):
    for _ in range(n):
        app.processEvents()


def _export(w) -> Doc:
    from pdfboy.ui import convert_win
    return convert_win.export_model(w.doc, w.images, "doklad")


def test_window_opens_on_the_first_unsure_place_and_shows_what_was_read(app, tmp_path):
    from pdfboy.ui.convert_doc import UNSURE
    w = _win(app, tmp_path)
    try:
        assert w.tally() == {UNSURE: 4, CONFIRMED: 0, FIXED: 0}
        assert w.edit.textCursor().selectedText() == "1.275,50"   # první místo je rovnou vybrané
        strip = w.review
        assert "1.275,50" in strip.read.text() and "1 275,50" in strip.read.text()      # přečteno i jiné čtení
        assert "motory" in strip.why.text()
        assert strip.ok_btn.isEnabled() and strip.alt_btn.isEnabled()
        assert strip.crop.pixmap() is not None and not strip.crop.pixmap().isNull()     # výřez originálu
        assert w.orig.focus == (120, 100, 170, 112)                                     # a rámeček slova na originálu
        assert "zbývá 4" in strip.count.text() and "Ke kontrole (žlutě): 4" in w.banner.text()
        assert "četl OCR-boy" in w.edit.toPlainText()
    finally:
        w.close()


def test_confirm_use_other_reading_and_typing_give_three_states(app, tmp_path):
    from pdfboy.ui.convert_doc import UNSURE
    w = _win(app, tmp_path)
    try:
        w.use_alt()                                                # 1.275,50 → jiné čtení
        assert w.tally() == {UNSURE: 3, CONFIRMED: 0, FIXED: 1}
        assert w.edit.textCursor().selectedText() == "15. 1. 2026"                      # a rovnou další místo
        assert not w.review.alt_btn.isEnabled()                    # tohle místo jiné čtení nemá
        w.confirm()                                                # potvrdit → zeleně
        assert w.tally() == {UNSURE: 2, CONFIRMED: 1, FIXED: 1}
        assert w.edit.textCursor().selectedText() == "žlufoučký"
        cur = w.edit.textCursor()                                  # přepsat ručně: kurzor dovnitř slova a opravit písmeno
        pos = cur.selectionStart() + 3
        cur.setPosition(pos)
        cur.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        w.edit.setTextCursor(cur)
        w.edit.insertPlainText("ť")
        _pump(app)
        assert w.tally() == {UNSURE: 1, CONFIRMED: 1, FIXED: 2}, w.tally()
        out = _export(w)
        runs = {r.text.strip(): r for r in out.pages[0].blocks[0].runs if r.marked}
        assert runs["1 275,50"].state == FIXED and runs["1 275,50"].orig == "1.275,50" and not runs["1 275,50"].unsure
        assert runs["15. 1. 2026"].state == CONFIRMED and runs["15. 1. 2026"].why == "dvě čtení se lišila"
        assert runs["žluťoučký"].state == FIXED and runs["žluťoučký"].orig == "žlufoučký"
        cell = out.tables()[0].rows[1][1]
        assert cell.unsure and cell.alt == "12,80" and cell.why == "přepočet tabulky nesedí"
        assert "potvrzeno 1 · opraveno 2" in w.banner.text() and "zkontrolováno 3 z 4" in w.review.count.text()
    finally:
        w.close()


def test_typing_back_the_original_and_undo_return_the_place_to_unsure(app, tmp_path):
    from pdfboy.ui.convert_doc import UNSURE
    w = _win(app, tmp_path)
    try:
        cur = w.edit.textCursor()
        a = cur.selectionStart()
        cur.setPosition(a + 1)
        cur.setPosition(a + 2, QTextCursor.MoveMode.KeepAnchor)   # „.“ v 1.275,50
        w.edit.setTextCursor(cur)
        w.edit.insertPlainText(" ")
        _pump(app)
        assert w.tally()[FIXED] == 1
        w.edit.undo()                                              # jedno Zpět vrátí text i barvu
        _pump(app)
        assert w.tally() == {UNSURE: 4, CONFIRMED: 0, FIXED: 0}, w.tally()
        assert "1.275,50" in w.edit.toPlainText()
        w.toggle_bold()                                            # změna písma není oprava čtení
        _pump(app)
        assert w.tally()[FIXED] == 0
    finally:
        w.close()


def test_confirm_without_a_place_in_view_first_shows_it(app, tmp_path):
    from pdfboy.ui.convert_doc import UNSURE
    w = _win(app, tmp_path)
    try:
        cur = w.edit.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.Start)
        w.edit.setTextCursor(cur)                                  # kurzor mimo označené místo
        _pump(app)
        assert not w.review.ok_btn.isEnabled() and "zbývá" in w.review.read.text()
        w.confirm()                                                # nic nepotvrdí naslepo: jen skočí na místo
        assert w.tally()[CONFIRMED] == 0 and w.edit.textCursor().selectedText() == "1.275,50"
        for _ in range(4):
            w.confirm()
        assert w.tally() == {UNSURE: 0, CONFIRMED: 4, FIXED: 0}
        assert "zkontrolovaná" in w.review.why.text()              # hotovo: pruh řekne, co dál
        w.next_unsure(True)
    finally:
        w.close()


def test_states_reach_word_with_highlights_and_comments_and_excel_with_fills(app, tmp_path):
    w = _win(app, tmp_path)
    try:
        w.use_alt()
        w.confirm()
        model = _export(w)
    finally:
        w.close()
    z = zipfile.ZipFile(io.BytesIO(conv_docx.to_bytes(model, when="2026-12-13T00:00:00Z")))
    document, comments = z.read("word/document.xml").decode(), z.read("word/comments.xml").decode()
    assert re.findall(r'w:highlight w:val="(\w+)"', document) == ["cyan", "green", "yellow"]
    assert 'w:fill="FFF59D"' in document                           # nejistá buňka tabulky
    notes = re.findall(r'<w:t xml:space="preserve">(.*?)</w:t>', comments)
    assert len(notes) == 4 and document.count("commentReference") == 4
    assert "Při kontrole opraveno. Program přečetl „1.275,50“" in notes[0] and "Značky převodu" in notes[0]
    assert notes[1].startswith("Při kontrole potvrzeno") and "dvě čtení se lišila" in notes[1]
    assert "Jiné čtení: „žluťoučký“" in notes[2] and "Jiné čtení: „12,80“" in notes[3]
    assert "comments.xml" in z.read("[Content_Types].xml").decode() and "comments.xml" in z.read("word/_rels/document.xml.rels").decode()
    import docx
    d = docx.Document(io.BytesIO(conv_docx.to_bytes(model)))
    assert len(list(d.comments)) == 4 and d.comments.get(0).author == "PDF-boy"
    model.tables()[0].rows[2][1].state = CONFIRMED
    model.tables()[0].rows[2][0].state, model.tables()[0].rows[2][0].orig = FIXED, "Tonr"
    import openpyxl
    ws = openpyxl.load_workbook(io.BytesIO(conv_xlsx.to_bytes(model))).active
    fills = {c.value: c.fill.fgColor.rgb for row in ws.iter_rows() for c in row if c.value is not None}
    assert fills[12.5] == "FFFFF59D" and fills[3] == "FFC8E6C9" and fills["Toner"] == "FFBBDEFB" and fills["Papír"] == "00000000"


def test_document_without_marks_has_no_comments_part():
    doc = Doc([Page([Para([Run("Čistý text bez nejistot.")])])], "čistý")
    z = zipfile.ZipFile(io.BytesIO(conv_docx.to_bytes(doc)))
    assert "word/comments.xml" not in z.namelist() and "highlight" not in z.read("word/document.xml").decode()


def test_model_json_keeps_review_data_and_reads_the_old_shape():
    doc = _model()
    doc.pages[0].blocks[0].runs[3].state, doc.pages[0].blocks[0].runs[3].unsure = CONFIRMED, False
    data = conv_model.to_dict(doc)
    assert data["pages"][0]["blocks"][0]["runs"][0] == ["Částka ", False, False]        # neoznačený běh zůstal krátký
    back = conv_model.from_dict(data)
    r1, r3 = back.pages[0].blocks[0].runs[1], back.pages[0].blocks[0].runs[3]
    assert (r1.alt, r1.why, r1.box, r1.unsure) == ("1 275,50", "„.“: motory . / mezera", (120, 100, 170, 112), True)
    assert r3.state == CONFIRMED and not r3.unsure and r3.marked
    assert back.tables()[0].rows[1][1].alt == "12,80"
    old = {"pages": [{"blocks": [{"t": "p", "runs": [["starý tvar", True, False]]},
                                 {"t": "table", "rows": [[["a", False, True], ["1", True, False]]]}]}]}
    legacy = conv_model.from_dict(old)                             # model z 0.8.0 (tři prvky) se čte dál
    assert legacy.pages[0].blocks[0].runs[0].unsure and legacy.tables()[0].rows[0][1].unsure


def test_layout_keeps_every_unsure_word_as_its_own_run_with_its_place():
    class W:
        def __init__(self, text, x0, unsure=False, alt="", why=None):
            self.text, self.x0, self.y0, self.x1, self.y1 = text, x0, 100.0, x0 + 40, 110.0
            self.uncertain, self.bold, self.size, self.alt, self.why = unsure, False, 10.0, alt, why or []
            self.pbox = (x0, 100.0, x0 + 40, 110.0)
    words = [W("Celkem", 50), W("1275", 100, True, "1 275", ["čísla se liší"]), W("Kč", 150, True), W("bez", 200), W("DPH", 250)]
    runs = conv_layout._runs(words)
    assert [r.text for r in runs] == ["Celkem ", "1275", " ", "Kč", " bez DPH"]
    assert [r.unsure for r in runs] == [False, True, False, True, False]
    assert runs[1].alt == "1 275" and runs[1].why == "čísla se liší" and runs[1].box == (100, 100.0, 140, 110.0)
    assert "".join(r.text for r in runs) == "Celkem 1275 Kč bez DPH"
    cell = conv_layout._cell(words[:3])
    assert cell.unsure and cell.alt == "Celkem 1 275 Kč" and cell.box == (100, 100.0, 190, 110.0)


def test_badly_read_document_gets_comments_only_at_numbers_and_reviewed_places():
    """Špatný sken má stovky nejistých slov: komentář u každého by Word zahltil. Žlutá zůstává všem, komentář jen číslům
    a místům, která člověk zkontroloval (ta musí zůstat dohledatelná vždy)."""
    words = [Run("slovo" + "abcdefghij"[k % 10] * (k // 10 + 1), True, alt="jinak") for k in range(conv_docx.MAX_OPEN_NOTES + 30)]
    numbers = [Run("1 275", True, alt="1 215"), Run("12,5", True, alt="12,8")]
    done = [Run("potvrzené", state=CONFIRMED, alt="potvrzene"), Run("opravené", state=FIXED, orig="opravne")]
    runs = []
    for r in words + numbers + done:
        runs += [r, Run(" ")]
    z = zipfile.ZipFile(io.BytesIO(conv_docx.to_bytes(Doc([Page([Para(runs)])], "špatný sken"))))
    document, comments = z.read("word/document.xml").decode(), z.read("word/comments.xml").decode()
    assert document.count('w:highlight w:val="yellow"') == len(words) + len(numbers)
    assert comments.count("<w:comment ") == len(numbers) + len(done)
    few = Doc([Page([Para([Run("málo", True, alt="malo"), Run(" "), Run("12", True, alt="72")])])], "dobrý sken")
    assert zipfile.ZipFile(io.BytesIO(conv_docx.to_bytes(few))).read("word/comments.xml").decode().count("<w:comment ") == 2


def test_stale_temp_folders_are_swept_and_fresh_ones_stay(tmp_path):
    import os
    import time
    from pdfboy.core import safeio
    old, fresh, other = tmp_path / "pdfboy-prevod-starý", tmp_path / "pdfboy-ocr-čerstvý", tmp_path / "cizi-slozka"
    for d in (old, fresh, other):
        d.mkdir()
        (d / "soubor.txt").write_text("x")
    (tmp_path / "pdfboy-soubor.txt").write_text("není složka")
    past = time.time() - 3 * 24 * 3600
    os.utime(old, (past, past))
    os.utime(other, (past, past))
    assert safeio.sweep_temp(str(tmp_path)) == 1
    assert not old.exists() and fresh.exists() and other.exists() and (tmp_path / "pdfboy-soubor.txt").exists()
    assert safeio.sweep_temp(str(tmp_path / "neexistuje")) == 0
