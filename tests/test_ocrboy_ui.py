"""OCR přes OCR-boy v okně (rozhodnutí 1a): dialog nabízí profil, čtecí rámeček ukazuje řádky, výsledek říká, kdo
četl; „Zrušit“ i zavření okna ukončí i OCR-boy a po běhu nezůstane v dočasné složce nic. Čte napodobenina
(tests/fake_ocrboy.py) – skutečný OCR-boy zkouší tests/test_ocrboy_real.py."""
import json
import os
import subprocess
import tempfile
import time

import boy_cases
import pymupdf
import pytest

from pdfboy.config import Config
from pdfboy.ui import dialogs, ocr_live, ocr_ui, style
from pdfboy.ui.mainwin import MainWindow


@pytest.fixture()
def owin(tmp_path, monkeypatch):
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
    yield app, w, work
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None
    dialogs.ask_hook = None


def wait(app, cond, seconds=60):
    end = time.time() + seconds
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.02)
    return cond()


def alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        with open(f"/proc/{pid}/stat") as f:                       # „zombie“ už neběží, jen čeká na vyzvednutí
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def test_window_reads_through_ocrboy(boy, owin, tmp_path):
    app, win, work = owin
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "sklon3", pages=2)
    boy.truth(truth, unsure=("12",))
    win.open_path(src)
    who, tool = ocr_ui.reader(win)
    assert who == "ocrboy" and tool.cli == boy.cli
    asked = {}

    def ask(title, fields):
        asked.update(title=title, keys=[f["key"] for f in fields], way=next(f for f in fields if f["key"] == "profile"))
        return {"scope": "all", "pdf": True, "txt": True, "csv": False, "profile": "rychly"}

    dialogs.ask_hook = ask
    lines, orig = [], ocr_live.LiveRead.add_line
    ocr_live.LiveRead.add_line = lambda self, boxes: (lines.append((self.page, len(boxes))), orig(self, boxes))[1]
    try:
        win.cmd.run("tool.ocr")
        assert win.ocr_job is not None and win.ocr_bar.action.text() == "Zrušit"
        assert wait(app, lambda: win.ocr_job is None)
    finally:
        ocr_live.LiveRead.add_line = orig
    assert asked["keys"] == ["scope", "pdf", "txt", "csv", "profile"]                    # místo „kontrolního čtení“ volba profilu
    assert [c[0] for c in asked["way"]["choices"]] == ["rychly", "plny"] and asked["way"]["default"] == "rychly"
    rep = win.ocr_last
    assert rep["motory"] == ["ocr-boy"] and rep["ocrboy"]["profil"] == "rychly" and "nouzove" not in rep
    assert lines and lines[0][0] == 0 and lines[0][1] >= 4                                # čtecí rámeček dostal první přečtený řádek
    assert rep["vystupy"]["pdf"].endswith("sken (ocr).pdf") and os.path.isfile(rep["vystupy"]["txt"])
    assert all(e["chybi"] == 0 and e["max"] < 2.0 for e in boy_cases.layer_errors(rep["vystupy"]["pdf"], truth))
    call = boy.calls()[-1]
    assert call[1] == src and call[call.index("--profil") + 1] == "rychly"
    dlg = win.ocr_result
    assert dlg.isVisible() and not dlg.isModal() and dlg.tree.topLevelItemCount() == 2
    from PySide6.QtWidgets import QLabel
    head = " ".join(lb.text() for lb in dlg.findChildren(QLabel))
    assert "četl: OCR-boy 9.9.9" in head and "rychlý profil" in head
    dlg.close()
    assert wait(app, lambda: os.listdir(work) == [], 10), os.listdir(work)               # pracovní složka běhu uklizená
    # důkladný profil a jen aktuální strana
    dialogs.ask_hook = lambda title, fields: {"scope": "page", "pdf": False, "txt": True, "csv": False, "profile": "plny"}
    cur = win.tab().view.current + 1                               # čtecí rámeček nechal zobrazení na poslední čtené straně
    win.cmd.run("tool.ocr")
    assert wait(app, lambda: win.ocr_job is None)
    call = boy.calls()[-1]
    assert call[call.index("--profil") + 1] == "plny" and call[call.index("--strany") + 1] == str(cur)
    assert [p["strana"] for p in win.ocr_last["strany"]] == [cur] and win.ocr_last["ocrboy"]["profil"] == "plny"
    win.ocr_result.close()


def test_protected_scan_keeps_password_and_leaves_no_open_copy(boy, owin, tmp_path):
    """Sken chráněný heslem: OCR-boy dostane dočasnou kopii bez hesla, ta po běhu zmizí a výsledná kopie heslo má."""
    app, win, work = owin
    src = str(tmp_path / "tajny.pdf")
    truth = boy_cases.scan(src, "cisty", encrypt="heslo")
    boy.truth(truth)
    win.password_hook = lambda path, wrong: "heslo"
    win.open_path(src)
    win.password_hook = None
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "pdf": True, "txt": False, "csv": False, "profile": "rychly"}
    win.cmd.run("tool.ocr")
    assert wait(app, lambda: win.ocr_job is None)
    handed = boy.calls()[-1][1]
    assert handed != src and handed.startswith(str(work))                                 # kopie bez hesla ležela v pracovní složce běhu
    assert wait(app, lambda: os.listdir(work) == [], 10), os.listdir(work)
    copy = pymupdf.open(win.ocr_last["vystupy"]["pdf"])
    assert copy.needs_pass and copy.authenticate("heslo") and "Zkušební" in copy[0].get_text()
    win.ocr_result.close()


def test_cancel_stops_ocrboy_and_cleans_up(boy, owin, tmp_path, monkeypatch):
    app, win, work = owin
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty", encrypt="heslo"))
    boy.mode("zasek")                                                                     # OCR-boy se rozběhne a mlčí
    pidfile = str(tmp_path / "pid.json")
    monkeypatch.setenv("FAKE_OCRBOY_PID", pidfile)
    win.password_hook = lambda path, wrong: "heslo"
    win.open_path(src)
    win.password_hook = None
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "pdf": True, "txt": True, "csv": True, "profile": "rychly"}
    win.cmd.run("tool.ocr")
    assert wait(app, lambda: os.path.isfile(pidfile) and os.path.getsize(pidfile) > 0, 60)
    info = json.load(open(pidfile, encoding="utf-8"))
    assert alive(info["pid"]) and info["slozka"].startswith(str(work)) and info["tmp"].startswith(str(work))
    assert any(f == "strany.pdf" for _r, _d, fs in os.walk(work) for f in fs)             # rozšifrovaná kopie stran je na disku
    ocr_ui.cancel(win)
    assert wait(app, lambda: win.ocr_job is None, 20)
    assert wait(app, lambda: not alive(info["pid"]), 10)                                  # „Zrušit“ ukončilo i OCR-boy
    assert wait(app, lambda: os.listdir(work) == [], 10), os.listdir(work)                # a po kopii bez hesla nic nezbylo
    assert sorted(os.listdir(tmp_path / "Boy")) == ["OCRboy"]
    assert not [f for f in os.listdir(tmp_path) if "(ocr)" in f]                          # zrušení nic neuložilo


def test_closing_window_stops_running_ocr(boy, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    work = tmp_path / "docasne"
    work.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(work))
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    boy.mode("zasek")
    pidfile = str(tmp_path / "pid.json")
    monkeypatch.setenv("FAKE_OCRBOY_PID", pidfile)
    cfg = Config()
    style.apply(app, cfg)
    win = MainWindow(cfg)
    win.show()
    dialogs.confirm_hook = lambda title, text: True
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "pdf": True, "txt": False, "csv": False, "profile": "rychly"}
    try:
        win.open_path(src)
        win.cmd.run("tool.ocr")
        assert wait(app, lambda: os.path.isfile(pidfile) and os.path.getsize(pidfile) > 0, 60)
        pid = json.load(open(pidfile, encoding="utf-8"))["pid"]
        assert alive(pid)
        win.close()
        assert wait(app, lambda: not alive(pid), 10)
        assert os.listdir(work) == []
    finally:
        dialogs.confirm_hook = None
        dialogs.ask_hook = None


def test_without_any_reader_the_window_says_where_to_put_ocrboy(owin, tmp_path, monkeypatch):
    app, win, _work = owin
    src = str(tmp_path / "sken.pdf")
    boy_cases.scan(src, "cisty")
    win.open_path(src)
    win.cfg.set("ocr.engine", "ocrboy")                                                   # jen OCR-boy, a ten v sadě není
    assert ocr_ui.reader(win) == ("", None)
    with pytest.raises(RuntimeError) as e:                                                # dialogs.error v testu vyhazuje text hlášení
        ocr_ui.start(win)
    assert "jen přes OCR-boy" in str(e.value) and "OCRboy-win64.zip" in str(e.value) and "Cesta k OCR-boy" in str(e.value)
    win.cfg.set("ocr.engine", "auto")
    if ocr_ui.data_dir():
        assert ocr_ui.reader(win) == ("vlastni", None)                                    # bez OCR-boy čte nouzově vestavěné OCR
        keys = []
        dialogs.ask_hook = lambda title, fields: keys.extend(f["key"] for f in fields)   # vrací None = storno
        win.cmd.run("tool.ocr")
        assert "careful" in keys and "profile" not in keys


def test_ocrboy_path_from_settings(owin, tmp_path):
    """OCR-boy mimo společnou složku: cesta v nastavení (soubor i složka)."""
    app, win, _work = owin
    other = boy_cases.fake_ocrboy(str(tmp_path / "Jinde" / "OCRboy"))
    assert ocr_ui.reader(win)[0] != "ocrboy"
    win.cfg.set("ocr.ocrboy_path", os.path.dirname(other))
    who, tool = ocr_ui.reader(win)
    assert who == "ocrboy" and tool.cli == other
    win.cfg.set("ocr.engine", "vlastni")
    assert ocr_ui.reader(win)[0] != "ocrboy"                                              # vestavěné OCR jde vynutit
