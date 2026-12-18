"""Převod do Wordu a Excelu z hlavního okna, tak jak ho člověk používá: opakovaně. Po zkoušce 0.8.0 (2026-12-12) šel
převod jen poprvé – po zavření okna pracovní kopie se další už neotevřelo (výjimka ve slotu, v okenní aplikaci neviditelná).
Testy pouštějí skutečný pracovní proces `PDFboy-cli prevod` nad zkušebními PDF s textem (bez OCR, ať jsou rychlé)."""
import os
import shutil
import tempfile
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from pdfboy.config import Config
from pdfboy.ui import convert_ui, dialogs, style
from pdfboy.ui.mainwin import MainWindow


@pytest.fixture()
def cwin(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    work = tmp_path / "docasne"                                    # dočasná složka jen pro tento test: je vidět, co zbylo
    work.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(work))
    cfg = Config()
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.resize(1100, 760)
    w.show()
    dialogs.confirm_hook = lambda title, text: True
    w.password_hook = lambda path, wrong: "tajne"
    shown = []
    monkeypatch.setattr(dialogs, "error", lambda parent, title, text: shown.append(("chyba", title, text)))
    monkeypatch.setattr(dialogs, "info", lambda parent, title, text, **kw: shown.append(("zpráva", title, text)))
    yield app, w, work, shown
    dialogs.confirm_hook = lambda title, text: True
    dialogs.save_hook = None
    for c in convert_ui.windows(w):
        c.force_close = True
        c.close()
    w.close()
    pump(app)
    dialogs.confirm_hook = None
    dialogs.ask_hook = None
    dialogs.path_hook = None


def pump(app, n=20):
    for _ in range(n):
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)    # zavřená okna se opravdu smažou
        time.sleep(0.005)


def wait(app, cond, seconds=90):
    end = time.time() + seconds
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.02)
    return cond()


def convert(app, win, options=None):
    """Spustí převod aktuální záložky a počká na konec. Vrací okna pracovních kopií, která jsou potom otevřená."""
    convert_ui.start(win, options or {"scope": "all", "window": True})
    assert wait(app, lambda: getattr(win, "ocr_job", None) is None), "převod nedoběhl"
    pump(app)
    return convert_ui.windows(win)


def copy(pdfs, tmp_path, key, name=None):
    dst = str(tmp_path / (name or os.path.basename(pdfs[key])))
    shutil.copy(pdfs[key], dst)
    return dst


def test_conversion_works_again_after_the_first_window_was_closed(cwin, pdfs, tmp_path):
    app, win, work, shown = cwin
    for k, key in enumerate(("text", "ruzne", "text")):            # třikrát po sobě, mezi tím okno zavřít (jako Ondřej)
        win.open_path(copy(pdfs, tmp_path, key, f"dokument{k}.pdf"))
        pump(app)
        wins = convert(app, win)
        assert len(wins) == 1 and wins[0].isVisible(), f"{k + 1}. převod neotevřel pracovní kopii: {shown}"
        assert f"dokument{k}" in wins[0].windowTitle()
        assert "pracovní kopie" in win.statusBar().currentMessage()            # hlavní okno řekne, co se stalo
        wins[0].force_close = True
        wins[0].close()
        pump(app)
        assert convert_ui.windows(win) == []
    assert not shown
    assert wait(app, lambda: os.listdir(work) == [], 15), f"po zavřených pracovních kopiích zbylo: {os.listdir(work)}"


def test_several_working_copies_stay_open_side_by_side(cwin, pdfs, tmp_path):
    app, win, work, shown = cwin
    for k, key in enumerate(("text", "ruzne", "formular")):
        win.open_path(copy(pdfs, tmp_path, key))
        pump(app)
        assert len(convert(app, win)) == k + 1
    wins = convert_ui.windows(win)
    assert len({w.windowTitle() for w in wins}) == 3
    assert len({(w.x(), w.y()) for w in wins}) == 3                # každé o kus vedle, ne přesně přes sebe
    assert all(w.parent() is None for w in wins)                   # samostatná okna: hlavní okno jde dát před ně
    wins[1].force_close = True                                     # zavřít prostřední: ostatní žijí dál a další převod jde
    wins[1].close()
    pump(app)
    win.tabs.setCurrentIndex(0)
    pump(app)
    assert len(convert(app, win, {"scope": "all", "window": True, "again": "new"})) == 3


def test_same_document_again_shows_the_open_copy_or_converts_anew(cwin, pdfs, tmp_path):
    app, win, work, shown = cwin
    win.open_path(copy(pdfs, tmp_path, "text"))
    pump(app)
    first = convert(app, win)[0]
    asked = []
    dialogs.ask_hook = lambda title, fields: asked.append(fields) or {"again": "show"}
    convert_ui.start(win)                                          # dialog: ukázat otevřenou kopii
    pump(app)
    assert getattr(win, "ocr_job", None) is None and convert_ui.windows(win) == [first]
    assert len(asked) == 1 and asked[0][0]["key"] == "again"       # ptal se jen na tohle, převod nespustil
    dialogs.ask_hook = lambda title, fields: None                  # storno: nic se nestane
    convert_ui.start(win)
    assert getattr(win, "ocr_job", None) is None and convert_ui.windows(win) == [first]
    dialogs.ask_hook = None
    wins = convert(app, win, {"scope": "all", "window": True, "again": "new"})
    assert len(wins) == 2 and wins[1].windowTitle().endswith("(2)[*]")


def test_closing_main_window_asks_about_unsaved_working_copy_and_cleans_up(cwin, pdfs, tmp_path):
    app, win, work, shown = cwin
    win.open_path(copy(pdfs, tmp_path, "text"))
    pump(app)
    cw = convert(app, win)[0]
    assert [d for d in os.listdir(work) if d.startswith("pdfboy-prevod-")], "model pracovní kopie má ležet v dočasné složce"
    cw.edit.textCursor().insertText("úprava ")
    assert cw.doc.isModified()
    asked = []
    dialogs.save_hook = lambda title, text: asked.append(text) or "cancel"
    assert not win.close()                                         # „Zrušit“ u pracovní kopie: hlavní okno zůstane
    pump(app)
    assert win.isVisible() and convert_ui.windows(win) == [cw] and len(asked) == 1 and "převod" in asked[0]
    dialogs.save_hook = lambda title, text: "discard"
    assert win.close()
    pump(app)
    assert convert_ui.windows(win) == []
    assert wait(app, lambda: os.listdir(work) == [], 15), f"po zavření zbylo v dočasné složce: {os.listdir(work)}"


def test_password_protected_document_converts_from_the_window(cwin, pdfs, tmp_path):
    app, win, work, shown = cwin
    assert win.open_path(copy(pdfs, tmp_path, "heslo")) is not None
    pump(app)
    wins = convert(app, win)
    assert len(wins) == 1 and not shown, shown                     # 0.8.0: heslo se pracovnímu procesu nepředalo
    assert wins[0].edit.toPlainText().strip() and wins[0].orig.pix is not None      # i obraz originálu vlevo


def test_failed_window_is_reported_instead_of_silently_swallowed(cwin, pdfs, tmp_path, monkeypatch):
    app, win, work, shown = cwin
    win.open_path(copy(pdfs, tmp_path, "text"))
    pump(app)

    def broken(*a, **k):
        raise RuntimeError("zkouška: okno nejde postavit")
    monkeypatch.setattr(convert_ui, "open_window", broken)
    assert convert(app, win) == []
    assert shown and shown[0][0] == "chyba" and "nepodařilo otevřít" in shown[0][2]
    assert wait(app, lambda: os.listdir(work) == [], 15)           # a model po sobě uklidil


# ---------- převod skenu přes OCR-boy (rozhodnutí 1a z 2026-12-12) ----------
def test_scan_is_converted_through_ocrboy_with_review_data(boy, cwin, tmp_path):
    import boy_cases
    app, win, work, shown = cwin
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "sklon3", pages=2)
    boy.truth(truth, unsure=("12",))
    win.open_path(src)
    pump(app)
    asked = {}

    def ask(title, fields):
        asked.update(keys=[f["key"] for f in fields])
        return {"scope": "all", "window": True, "profile": "plny"}
    dialogs.ask_hook = ask
    convert_ui.start(win)
    assert wait(app, lambda: getattr(win, "ocr_job", None) is None)
    pump(app)
    dialogs.ask_hook = None
    assert asked["keys"] == ["scope", "window", "docx", "xlsx", "profile"]         # u skenu a OCR-boy i volba profilu
    wins = convert_ui.windows(win)
    assert len(wins) == 1 and not shown, shown
    call = boy.calls()[-1]
    assert "--proces" in call and call[call.index("--profil") + 1] == "plny"
    rep = win.convert_last
    assert rep["ocrboy"]["profil"] == "plny" and "nouzove" not in rep and set(rep["zdroj"]) == {"ocrboy"}
    cw = wins[0]
    text = cw.edit.toPlainText()
    assert "četl OCR-boy" in text and len(cw.model.pages) == 2
    want = [w for p in truth["strany"] for row in p["radky"] for w in row]         # co „přečetla“ napodobenina
    assert sum(1 for w in want if w["text"] in text) >= 0.95 * len(want)
    from pdfboy.ui.convert_doc import UNSURE
    assert cw.tally()[UNSURE] >= 1 and cw.edit.textCursor().selectedText()         # nejisté slovo je vybrané k řešení
    assert cw.orig.focus is not None and cw.review.crop.pixmap() is not None
    cw.force_close = True
    cw.close()
    pump(app)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)         # po převodu i po OCR-boy uklizeno


def test_conversion_falls_back_to_builtin_ocr_when_ocrboy_fails(boy, cwin, pdfs, tmp_path):
    app, win, work, shown = cwin
    boy.mode("chyba")
    win.open_path(copy(pdfs, tmp_path, "sken"))
    pump(app)
    wins = convert(app, win, {"scope": "page", "window": True})
    assert len(wins) == 1 and not shown, shown
    rep = win.convert_last
    assert "ocrboy" not in rep and rep["nouzove"] and rep["zdroj"] == ["ocr"]       # četlo vestavěné OCR a zpráva to říká
    assert "rozpoznáno vestavěným OCR" in wins[0].edit.toPlainText()


# ---------- obrázek s textem (Ondřej 2026-12-12: JPG se nerozpoznal, tentýž obrázek v PDF ano) ----------
def test_image_with_text_is_offered_and_read_like_a_scan(cwin, pdfs, tmp_path):
    import pymupdf
    from pdfboy.ui import ocr_ui
    app, win, work, shown = cwin
    src = copy(pdfs, tmp_path, "jpg")
    win.open_path(src)
    pump(app)
    assert ocr_ui.hint(win, "open")                                # nabídka hned po otevření (v aplikaci ji pouští časovač)
    bar = win.ocr_bar
    assert bar.isVisible() and "obrázek (JPG), ne PDF" in bar.label.text()
    assert bar.action.text() == "Přečíst sken" and not hasattr(bar, "convert")     # jedno tlačítko (volba 6a)
    dialogs.ask_hook = None                                        # „Přečíst sken“ se předem na nic neptá
    bar.action.click()
    assert win.ocr_job is not None and bar.action.text() == "Zrušit"               # během práce je v pruhu průběh a Zrušit
    assert wait(app, lambda: win.ocr_job is None, 240)
    pump(app)
    wins = convert_ui.windows(win)
    assert len(wins) == 1 and not shown, shown
    assert wins[0].orig.pix is not None and "Zkušební" in wins[0].edit.toPlainText()
    assert sorted(f for f in os.listdir(tmp_path) if os.path.isfile(tmp_path / f)) == ["fotka.jpg"]   # samo se nic neuložilo
    wins[0].force_close = True
    wins[0].close()
    pump(app)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)
    # OCR s volbami (Nástroje → Čtení skenu: další možnosti) dál umí uložit kopii PDF s textem rovnou vedle obrázku
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "pdf": True, "txt": False, "csv": False, "careful": False}
    win.cmd.run("tool.ocr")
    assert win.ocr_job is not None
    assert wait(app, lambda: win.ocr_job is None, 240)
    dialogs.ask_hook = None
    out = win.ocr_last["vystupy"]["pdf"]
    assert out == str(tmp_path / "fotka (ocr).pdf") and not shown, shown           # kopie je PDF vedle obrázku
    copy_doc = pymupdf.open(out)
    assert copy_doc.page_count == 1 and len(copy_doc[0].get_text("words")) > 50
    assert os.path.getsize(src) == os.path.getsize(pdfs["jpg"])    # obrázek sám beze změny
    win.ocr_result.close()
    pump(app)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_image_given_straight_to_the_command_line_is_read(pdfs, tmp_path):
    import subprocess
    import sys
    import pymupdf
    src = copy(pdfs, tmp_path, "png")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, os.path.join(root, "spustit.py"), "--cli", "ocr", src, "--motor", "vlastni", "--rychle"],
                       capture_output=True, encoding="utf-8", errors="replace", timeout=240)
    assert r.returncode == 0, r.stderr
    assert "Žádná strana k rozpoznání" not in r.stdout             # 0.8.0: obrázek otevřený jako dokument nebyl „sken“
    out = str(tmp_path / "obrazek (ocr).pdf")
    assert os.path.isfile(out) and pymupdf.open(out).page_count == 1
