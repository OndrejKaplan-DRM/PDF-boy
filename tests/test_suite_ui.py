"""Sada Boy v okně (rozhodnutí 2a): nabídka „Otevřít v…“ se skládá ze sourozenců ve společné složce, sourozenec
dostane uložený soubor (nebo stranu jako obrázek), `--sloucit` složí soubory do nového dokumentu i přes běžící okno.
Sourozence hrají napodobeniny (tests/fake_tool.py), které zapíšou, s čím byly spuštěny."""
import json
import os
import subprocess
import sys
import time

import boy_cases
import pymupdf
import pytest
from PySide6.QtGui import QAction

from pdfboy import app as app_module
from pdfboy.config import Config
from pdfboy.core import suite
from pdfboy.ui import dialogs, menus, style, suite_ui
from pdfboy.ui.mainwin import MainWindow

HERE = os.path.dirname(os.path.abspath(__file__))
SPUSTIT = os.path.join(os.path.dirname(HERE), "spustit.py")


def fake_tool(folder, tool_id, name, exe, verbs):
    """Sourozenec s nastroj.json ve tvaru OCR-boy 0.7.0; okno je napodobenina, která zapíše své argumenty."""
    path = boy_cases.make_exe(str(folder), exe, os.path.join(HERE, "fake_tool.py"))
    with open(os.path.join(str(folder), "nastroj.json"), "w", encoding="utf-8") as f:
        json.dump({"id": tool_id, "nazev": name, "verze": "1.2.3", "okno": os.path.basename(path), "slovesa": verbs}, f)
    return path


@pytest.fixture()
def sada(tmp_path, monkeypatch):
    root = tmp_path / "Boy"
    root.mkdir()
    monkeypatch.setenv("PDFBOY_SADA", str(root))
    monkeypatch.setenv("FAKE_TOOL_LOG", str(tmp_path / "spusteno.jsonl"))
    boy_cases.fake_ocrboy(str(root / "OCRboy"))
    fake_tool(root / "PicsViewer", "picsviewer", "PicsViewer", "PicsViewer",
              [{"id": "otevrit", "popis": "Prohlížet", "pripony": [".pdf", ".png", ".jpg"], "okno": True, "argumenty": ["{soubor}"]}])
    fake_tool(root / "PaintBoy", "paint-boy", "Paint-Boy", "PaintBoy",
              [{"id": "upravit", "popis": "Upravit obrázek", "pripony": [".png", ".jpg", ".bmp"], "okno": True, "argumenty": ["{soubor}"]}])
    suite.tools(refresh=True)
    yield root
    monkeypatch.undo()
    suite.tools(refresh=True)


@pytest.fixture()
def win(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.resize(1100, 760)
    w.show()
    dialogs.confirm_hook = lambda title, text: True
    yield w
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None


def launched(tmp_path, n=1, seconds=20):
    log = tmp_path / "spusteno.jsonl"
    end = time.time() + seconds
    while time.time() < end:
        if log.exists():
            rows = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if len(rows) >= n:
                return rows
        time.sleep(0.05)
    return [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


def pdf(path, pages=3):
    doc = pymupdf.open()
    for k in range(pages):
        doc.new_page().insert_text((72, 100), f"Strana {k + 1}", fontsize=20)
    doc.save(str(path))
    doc.close()
    return str(path)


def test_menu_is_built_from_siblings_and_does_not_grow(sada, win, tmp_path):
    assert [o["text"] for o in suite_ui.offers(win)] == []                               # bez dokumentu není co předat
    win.open_path(pdf(tmp_path / "smlouva.pdf"))
    texts = [o["text"] for o in suite_ui.offers(win)]
    assert texts == ["OCR-boy – přečíst text do Wordu a Excelu", "PicsViewer – prohlížet", "Paint-Boy – tuto stranu jako obrázek"]
    menu = win.open_in_menu
    assert menu.title() == "Otevřít v…" and "Otevřít v…" in [a.text() for a in win.menuBar().actions()[0].menu().actions()]
    counts = []
    for _ in range(30):                                                                   # nabídka se staví při každém rozbalení
        menu.aboutToShow.emit()
        counts.append((len(menu.actions()), len(menu.findChildren(QAction))))
    assert counts[0][0] == 5 and len(set(counts)) == 1, counts[:3] + counts[-1:]         # 3 nástroje, oddělovač, „Kde se hledají“
    assert [a.text() for a in menu.actions()][:3] == texts and menu.actions()[-1].text() == "Kde se nástroje hledají…"
    assert "file.open_in" in win.cmd.actions and win.cmd["file.open_in"].isEnabled()
    assert any("file.open_in" in (grp[1] if isinstance(grp, tuple) else [grp]) for grp in menus.TASKS if grp)


def test_sibling_gets_the_saved_file(sada, win, tmp_path):
    src = pdf(tmp_path / "smlouva.pdf")
    win.open_path(src)
    viewer = next(o for o in suite_ui.offers(win) if o["text"].startswith("PicsViewer"))
    viewer["run"]()
    rows = launched(tmp_path)
    assert rows and rows[0]["argv"] == [src] and os.path.samefile(rows[0]["cwd"], sada / "PicsViewer")
    assert "smlouva.pdf → PicsViewer" in win.statusBar().currentMessage()
    before = open(src, "rb").read()
    # rozdělaný dokument: sourozenec by dostal starou podobu z disku – PDF-boy se zeptá a „Zpět“ nic nespustí
    win.cmd.run("page.rot_r")
    asked = []
    dialogs.confirm_hook = lambda title, text: asked.append(text) or False
    viewer = next(o for o in suite_ui.offers(win) if o["text"].startswith("PicsViewer"))
    assert viewer["run"]() is False and "neuložené změny" in asked[0] and "PicsViewer" in asked[0]
    dialogs.confirm_hook = lambda title, text: True
    assert viewer["run"]() is True
    assert [r["argv"] for r in launched(tmp_path, 2)] == [[src], [src]] and open(src, "rb").read() == before


def test_page_goes_to_image_tool_as_png(sada, win, tmp_path):
    src = pdf(tmp_path / "navod.pdf")
    win.open_path(src)
    win.tab().view.goto(1)
    paint = next(o for o in suite_ui.offers(win) if o["text"].startswith("Paint-Boy"))
    out = paint["run"]()
    assert out == str(tmp_path / "navod_strana_002.png") and launched(tmp_path)[0]["argv"] == [out]
    pix = pymupdf.Pixmap(out)
    assert pix.width == round(595 * suite_ui.PAGE_DPI / 72) and pix.height == round(842 * suite_ui.PAGE_DPI / 72)
    assert "Strana 2 uložena jako" in win.statusBar().currentMessage()
    assert paint["run"]() == str(tmp_path / "navod_strana_002 (2).png")                   # nic se nepřepisuje


def test_untitled_document_must_be_saved_first(sada, win, tmp_path):
    from pdfboy.ui import ops
    ops.merge_new(win, [pdf(tmp_path / "a.pdf", 1), pdf(tmp_path / "b.pdf", 2)])
    assert win.tab().path is None
    told = []
    dialogs.confirm_hook = None
    orig = dialogs.info
    dialogs.info = lambda parent, title, text, **kw: told.append(text)
    try:
        ocr = next(o for o in suite_ui.offers(win) if o["text"].startswith("OCR-boy"))
        assert ocr["run"]() is False and "není uložený" in told[0]
    finally:
        dialogs.info = orig
        dialogs.confirm_hook = lambda title, text: True
    assert launched(tmp_path, seconds=0.5) == []
    paint = next(o for o in suite_ui.offers(win) if o["text"].startswith("Paint-Boy"))   # strana jako obrázek jde i tak
    out = paint["run"]()
    assert out and os.path.basename(out) == "dokument_strana_001.png" and launched(tmp_path)[0]["argv"] == [out]


def test_without_siblings_the_menu_says_so(win, tmp_path, monkeypatch):
    monkeypatch.setenv("PDFBOY_SADA", str(tmp_path / "prazdna"))
    (tmp_path / "prazdna").mkdir()
    suite.tools(refresh=True)
    win.open_path(pdf(tmp_path / "x.pdf"))
    win.open_in_menu.aboutToShow.emit()
    acts = win.open_in_menu.actions()
    assert [a.text() for a in acts if not a.isSeparator()] == [suite_ui.EMPTY, "Kde se nástroje hledají…"] and not acts[0].isEnabled()
    text = suite.report()
    assert str(tmp_path / "prazdna") in text and "Nalezeno: nic." in text


def test_merge_message_builds_new_document(win, tmp_path):
    files = [pdf(tmp_path / "sken 10.pdf", 1), pdf(tmp_path / "sken 2.pdf", 2), pdf(tmp_path / "Sken 1.pdf", 1)]
    win.handle_message(files, merge=True)
    tab = win.tab()
    assert tab.path is None and tab.vdoc.page_count == 4 and tab.organizer()
    assert "Sloučeno 3 souborů, 4 stran" in win.statusBar().currentMessage()
    win.handle_message([files[0]])                                                        # bez sloučení se soubor jen otevře
    assert win.tab().path == files[0]


def test_second_process_hands_files_to_running_window(win, tmp_path, monkeypatch):
    """Druhé spuštění (z „Odeslat do“ nebo od sourozence) předá soubory běžícímu oknu a skončí."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    monkeypatch.setenv("PDFBOY_INSTANCE", f"test-{os.getpid()}-{time.time()}")
    app_module._listen(win)
    files = [pdf(tmp_path / "sken 10.pdf", 1), pdf(tmp_path / "sken 2.pdf", 2), pdf(tmp_path / "sken 1.pdf", 1)]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")

    def second(*args):
        proc = subprocess.Popen([sys.executable, SPUSTIT, *args], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        end = time.time() + 60
        while proc.poll() is None and time.time() < end:                                  # okno musí mezitím obsluhovat rouru
            app.processEvents()
            time.sleep(0.01)
        assert proc.poll() == 0, proc.stderr.read().decode("utf-8", "replace")[-600:]
        for _ in range(50):
            app.processEvents()

    second("--sloucit", "--seradit", *files)
    tab = win.tab()
    assert tab.path is None and tab.vdoc.page_count == 4
    first = tab.vdoc.load(0).get_text()
    assert win.tabs.count() == 1 and "Strana 1" in first
    assert [tab.vdoc.pages[i].src for i in range(4)] == sorted(tab.vdoc.pages[i].src for i in range(4))   # 1, 2, 2, 10 podle jména
    second(files[1])
    assert win.tabs.count() == 2 and win.tab().path == files[1]


def test_cli_describes_suite_and_own_manifest(sada, tmp_path):
    env = dict(os.environ)
    r = subprocess.run([sys.executable, SPUSTIT, "--cli", "sada", "--json"], capture_output=True, env=env, timeout=120)
    info = json.loads(r.stdout.decode("utf-8"))
    assert [t["id"] for t in info["nastroje"]] == ["ocr-boy", "picsviewer", "paint-boy"] and info["hleda_se_v"] == [str(sada)]
    assert info["nastroje"][0]["smlouva"] == 1 and all(t["nastroj_json"] and not t["potiz"] for t in info["nastroje"])
    r = subprocess.run([sys.executable, SPUSTIT, "--cli", "sada"], capture_output=True, env=env, timeout=120)
    text = r.stdout.decode("utf-8")
    assert "OCR-boy 9.9.9 (nastroj.json): v pořádku" in text and f"Společná složka: {sada}" in text
    r = subprocess.run([sys.executable, SPUSTIT, "--cli", "nastroj"], capture_output=True, env=env, timeout=120)
    own = json.loads(r.stdout.decode("utf-8"))
    assert own == suite.own_manifest() and own["id"] == "pdf-boy"
