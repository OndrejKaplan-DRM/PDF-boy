"""Převod do Wordu a Excelu (D-041): znaky, čísla, kontroly tabulek, odstavce, platné .docx/.xlsx, příkaz `prevod`.
Jen vymyšlené dokumenty (tests/ocr_cases.py)."""
import io
import os
import subprocess
import sys
import zipfile

import pymupdf
import pytest

from pdfboy.core import conv_docx, conv_layout, conv_xlsx, convert, ocr
from pdfboy.core.conv_model import Cell, Doc, Page, Para, Run, Table, clean, number

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
needs_data = pytest.mark.skipif(not ocr.languages(), reason="chybí ocr/tessdata (python packaging/get_tessdata.py)")


def _tw(text, x0, y0, x1, y1, **kw):
    return convert.TWord(text, x0, y0, x1, y1, **kw)


def test_characters_word_and_excel_choke_on_are_cleaned():
    assert clean("ofﬁce­​ x\x07y  z w") == "office xy z w"
    assert clean("č") == "č"                                                    # rozložené háčky → jeden znak


@pytest.mark.parametrize("text, value, kind", [
    ("1 275,50", 1275.5, "číslo"), ("26 985 Kč", 26985.0, "číslo"), ("13.956", 13956.0, "číslo"), ("3,5 %", 0.035, "číslo"),
    ("14.04.2026", 46126, "datum"), ("012345", "012345", "text"), ("1234567890/0000", "1234567890/0000", "text"),
    ("Z0001", "Z0001", "text"), ("110 00", "110 00", "text"), ("1/2", "1/2", "text"), ("70,00 h", "70,00 h", "text"),
])
def test_excel_gets_numbers_as_numbers_and_keeps_ids_as_text(text, value, kind):
    v, k, _fmt = conv_xlsx.cell_value(text)
    assert k == kind and (abs(v - value) < 1e-9 if kind != "text" else v == value), (text, v, k)


def _table(rows):
    return Table([[Cell(c) for c in r] for r in rows])


def test_row_arithmetic_flags_the_one_wrong_row():
    t = _table([["Položka", "Množství", "Cena", "Celkem"], ["Úklid", "4", "1 250,00", "5 000,00"],
                ["Odvoz", "2", "890,50", "1 781,00"], ["Revize", "6", "145,00", "870,00"], ["Žárovky", "12", "38,90", "486,80"]])
    notes = conv_layout.check_numbers(t)
    assert len(notes) == 1 and "12 × 38,90 = 466,80" in notes[0] and t.rows[4][3].unsure and not t.rows[1][3].unsure


def test_total_row_is_checked_against_the_column_sum():
    t = _table([["Srážka", "Částka"], ["Stravování", "512"], ["Parkování", "140"], ["MultiSport", "1 260"], ["Celkem", "1 922"]])
    notes = conv_layout.check_numbers(t)
    assert notes and "1 912" in notes[0] and t.rows[4][1].unsure
    ok = _table([["Srážka", "Částka"], ["Stravování", "512"], ["Parkování", "140"], ["MultiSport", "1 260"], ["Celkem", "1 912"]])
    assert conv_layout.check_numbers(ok) == []


def test_nonsense_tables_become_text():
    assert conv_layout.sane(_table([["jen", "jeden řádek"]]))
    assert conv_layout.sane(_table([["a", "", ""], ["", "", ""], ["", "", "b"]]))
    long = "toto je dlouhá věta souvislého textu která nepatří do tabulky ani omylem"
    assert conv_layout.sane(_table([[long, long], [long, long], [long, long]]))
    assert not conv_layout.sane(_table([["Sodík", "141"], ["Draslík", "4,3"]]))


def test_lines_are_joined_into_paragraphs_and_split_words_rejoined():
    lines = [[_tw("Smlouva", 50, 100, 100, 110), _tw("se", 104, 100, 115, 110), _tw("uzavírá", 119, 100, 160, 110),
              _tw("na", 164, 100, 176, 110), _tw("do-", 480, 100, 500, 110)],
             [_tw("bu", 50, 113, 62, 123), _tw("neurčitou.", 66, 113, 120, 123)],
             [_tw("Druhý", 50, 140, 85, 150), _tw("odstavec", 89, 140, 140, 150), _tw("začíná", 144, 140, 180, 150), _tw("tady.", 184, 140, 210, 150)]]
    paras = [p for _y, p in conv_layout.paragraphs(lines, 50, 500, 10)]
    assert [p.text for p in paras] == ["Smlouva se uzavírá na dobu neurčitou.", "Druhý odstavec začíná tady."]


def _doc_with(text):
    return Doc([Page([Para([Run(text, unsure=True)], "h1"), _table([["A", "B"], ["1 275,50", "x\x07"]]), Para([Run("konec")])])], "zkouška")


def test_docx_and_xlsx_are_valid_and_open():
    import docx as pydocx
    import openpyxl
    d = _doc_with("Nadpis s ﬁ a \x0b řídicím znakem")
    data = conv_docx.to_bytes(d)
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8")
    assert "\x0b" not in xml and "fi a" in xml and 'w:highlight w:val="yellow"' in xml
    doc = pydocx.Document(io.BytesIO(data))
    assert doc.paragraphs[0].style.name == "Heading 1" and doc.tables[0].cell(1, 0).text == "1 275,50"
    wb = openpyxl.load_workbook(io.BytesIO(conv_xlsx.to_bytes(d)))
    ws = wb.worksheets[0]
    assert ws["A2"].value == 1275.5 and ws["B2"].value == "x"


def _case(kind, damage):
    import ocr_cases
    for _n, k, f, d, truth, doc in ocr_cases.cases():
        if k.startswith(kind) and f == "patkové" and d.startswith(damage):
            return truth, doc
    raise KeyError(kind)


def test_pdf_with_text_converts_without_ocr(tmp_path):
    import ocr_cases
    kind = next(k for k in ocr_cases.KINDS if k.startswith("vyúčtování"))
    src = ocr_cases.KINDS[kind](ocr_cases.FONTS["patkové"])
    path = str(tmp_path / "faktura.pdf")
    src.doc.save(path)
    doc = convert.convert(path)
    assert doc.pages[0].source == "text"
    t = doc.tables()[0]
    assert (len(t.rows), t.ncols) == (7, 4) and t.rows[1][2].text == "1 250,00" and not t.notes
    assert any(p.text.startswith("Vážení, zasíláme vyúčtování") and p.text.endswith("odsouhlasené.")
               for p in doc.pages[0].blocks if isinstance(p, Para))              # celý odstavec, ne řádky


@needs_data
def test_scan_converts_through_ocr_and_command_writes_both_files(tmp_path):
    _truth, doc = _case("vyúčtování", "čistý sken")
    path = str(tmp_path / "sken.pdf")
    doc.save(path)
    before = open(path, "rb").read()
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "src"))
    run = subprocess.run([sys.executable, "-m", "pdfboy.cli", "prevod", path], env=env, capture_output=True, encoding="utf-8", errors="replace")
    assert run.returncode == 0, run.stderr[-2000:]
    docx_path, xlsx_path = convert.default_outputs(path)
    assert os.path.exists(docx_path) and os.path.exists(xlsx_path) and open(path, "rb").read() == before
    import openpyxl
    ws = openpyxl.load_workbook(xlsx_path).worksheets[0]
    assert ws["B2"].value == 4 and ws["C2"].value == 1250 and ws["D2"].value == 5000
    run2 = subprocess.run([sys.executable, "-m", "pdfboy.cli", "prevod", path, "--bez-xlsx"], env=env, capture_output=True, encoding="utf-8", errors="replace")
    assert run2.returncode == 0 and os.path.exists(docx_path[:-5] + " (2).docx")        # existující soubor se nepřepíše


@pytest.fixture()
def cwin(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from pdfboy.config import Config
    from pdfboy.ui import dialogs, style
    from pdfboy.ui.mainwin import MainWindow
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.resize(1100, 760)
    w.show()
    dialogs.confirm_hook = lambda title, text: True
    yield app, w
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None
    dialogs.ask_hook = None


def test_window_converts_in_background_next_to_the_original(cwin, tmp_path):
    import time

    import ocr_cases
    from pdfboy.ui import dialogs
    app, win = cwin
    kind = next(k for k in ocr_cases.KINDS if k.startswith("vyúčtování"))
    path = str(tmp_path / "faktura.pdf")
    ocr_cases.KINDS[kind](ocr_cases.FONTS["patkové"]).doc.save(path)
    win.open_path(path)
    assert "tool.convert" in win.cmd.actions if hasattr(win.cmd, "actions") else True
    from pdfboy.ui import convert_ui
    opened, seen = [], []
    convert_ui.open_hook = lambda p: (opened.append(p), True)[1]
    shown = win.ocr_bar.progress
    win.ocr_bar.progress = lambda text: (seen.append(text), shown(text))
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "window": False, "docx": True, "xlsx": True}
    try:
        win.cmd.run("tool.convert")
        assert win.ocr_job is not None and win.ocr_job["kind"] == "prevod"
        end = time.time() + 120
        while time.time() < end and win.ocr_job is not None:
            app.processEvents()
            time.sleep(0.02)
    finally:
        convert_ui.open_hook = None
        win.ocr_bar.progress = shown
    rep = win.convert_last
    assert rep["tabulek"] == 1 and rep["vystupy"]["docx"].endswith("faktura (převod).docx") and os.path.isfile(rep["vystupy"]["xlsx"])
    assert sorted(os.path.splitext(p)[1] for p in opened) == [".docx", ".xlsx"]        # výsledek se hned otevře
    assert "Převod do Wordu a Excelu: strana 1 z 1 – začínám…" in seen and any("zapisuji Word" in s for s in seen)   # po krocích


def test_window_opens_working_copy_and_saves_from_it(cwin, tmp_path):
    """Volba 4a (D-042): po převodu se otevře pracovní kopie; nic se neuloží, dokud to uživatel neuloží."""
    import time

    import ocr_cases
    from pdfboy.ui import dialogs
    app, win = cwin
    kind = next(k for k in ocr_cases.KINDS if k.startswith("vyúčtování"))
    path = str(tmp_path / "vyuctovani.pdf")
    ocr_cases.KINDS[kind](ocr_cases.FONTS["patkové"]).doc.save(path)
    win.open_path(path)
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "window": True}
    win.cmd.run("tool.convert")
    end = time.time() + 120
    while time.time() < end and win.ocr_job is not None:
        app.processEvents()
        time.sleep(0.02)
    cw = win.convert_windows[-1]
    try:
        app.processEvents()
        assert cw.isVisible() and cw.model.tables() and not os.path.exists(str(tmp_path / "vyuctovani (převod).docx"))
        assert cw.orig.pix is not None and any(k == "table" and box for _b, k, box in cw.orig.boxes)
        dialogs.path_hook = lambda title, default: default
        from pdfboy.ui import convert_ui
        opened = []
        convert_ui.open_hook = lambda p: (opened.append(p), True)[1]
        out = cw.save_docx()
        assert out.endswith("vyuctovani (převod).docx") and os.path.isfile(out) and opened == [out]   # uložené se otevře
        assert cw.statusBar().currentMessage().startswith("Uloženo a otevřeno ve Wordu")
    finally:
        convert_ui.open_hook = None
        dialogs.path_hook = None
        cw.force_close = True
        cw.close()

