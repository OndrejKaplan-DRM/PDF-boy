"""„Přečíst sken“ (volba 6a, D-065): jedno tlačítko přečte sken, otevře pracovní kopii s kontrolou nejistých míst
a neuloží nic, dokud to uživatel neřekne. Čte napodobenina OCR-boy (tests/fake_ocrboy.py); nouzovou cestu bez sady
čte vestavěné OCR. Každá cesta se pouští opakovaně a s různými soubory (pravidlo po 0.8.0)."""
import hashlib
import os
import shutil
import time

import boy_cases
import pymupdf
import pytest

from pdfboy.core import ocr
from pdfboy.ui import convert_ui, dialogs, job as jobs, ocr_ui

from test_ocrboy_ui import owin, wait  # noqa: F401  (owin je fixture)


def no_dialog(title, fields):
    raise AssertionError(f"„Přečíst sken“ se předem na nic neptá, a přece se ptá: {title}")


def pump(app, n=30):
    for _ in range(n):
        app.processEvents()


def read(app, win, cid="tool.read", seconds=90):
    """Pustí příkaz, počká na konec čtení a vrátí nově otevřené pracovní kopie."""
    before = convert_ui.windows(win)
    win.cmd.run(cid)
    assert win.ocr_job is not None and win.ocr_bar.isVisible() and win.ocr_bar.action.text() == "Zrušit"
    assert wait(app, lambda: win.ocr_job is None, seconds)
    pump(app)
    return [w for w in convert_ui.windows(win) if w not in before]


def close(app, *windows):
    for w in windows:
        w.force_close = True
        w.close()
    pump(app)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def test_one_button_reads_three_scans_in_a_row_and_saves_nothing(boy, owin, tmp_path):
    app, win, work = owin
    dialogs.ask_hook = no_dialog
    opened = []
    for k, kind in enumerate(("cisty", "sklon3", "cisty")):
        folder = tmp_path / f"slozka{k}"
        folder.mkdir()
        src = str(folder / f"sken {k}.pdf")
        boy.truth(boy_cases.scan(src, kind), unsure=("12",))
        before = digest(src)
        win.open_path(src)
        new = read(app, win)
        assert len(new) == 1, f"čtení č. {k + 1} neotevřelo pracovní kopii"
        cw = new[0]
        opened.append(cw)
        assert os.listdir(folder) == [f"sken {k}.pdf"] and digest(src) == before, "vedle originálu nesmí nic vzniknout samo"
        assert cw.pdf_copy.startswith(str(work)) and os.path.isfile(cw.pdf_copy) and "pdf" in cw.acts
        banner = cw.banner.text()
        assert "čtení skenu" in banner and "četl OCR-boy" in banner and "Uložit PDF s textem" in banner, banner
        assert "strany:" in banner and "Ke kontrole" in banner
        assert cw.tally()["nejiste"] >= 1 and "Zkušební" in cw.edit.toPlainText()
        status = win.statusBar().currentMessage()
        assert "Přečteno stran: 1" in status and "zatím se nic neuložilo" in status, status
        assert getattr(win, "ocr_result", None) is None, "okno výsledku OCR se u jednoho tlačítka neotvírá"
        if k == 1:                                                 # první výsledek zavřít mezi čteními
            close(app, opened.pop(0))
    assert len(convert_ui.windows(win)) == 2
    close(app, *opened)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_pdf_with_text_is_saved_only_when_asked_and_says_what_it_lacks(boy, owin, tmp_path, monkeypatch):
    app, win, work = owin
    dialogs.ask_hook = no_dialog
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "cisty")
    boy.truth(truth, unsure=("12",))
    before = digest(src)
    win.open_path(src)
    cw, = read(app, win)
    asked, targets = [], [str(tmp_path / "ven" / "prvni.pdf"), str(tmp_path / "ven" / "druhy.pdf")]
    os.makedirs(tmp_path / "ven")
    monkeypatch.setattr(dialogs, "path_hook", lambda title, default: asked.append((title, default)) or targets[len(asked) - 1])
    infos = []
    monkeypatch.setattr(dialogs, "info", lambda parent, title, text, **kw: infos.append((title, text)))
    tabs = win.tabs.count()
    out = cw.save_pdf()
    assert out == targets[0] and asked == [("Uložit PDF s textem", str(tmp_path / "sken (ocr).pdf"))]
    layer = boy_cases.layer_errors(out, truth)[0]                   # kopie má text pod slovy skenu
    assert layer["chybi"] == 0 and layer["slov"] > 30 and layer["max"] < 2.5, layer
    assert win.tabs.count() == tabs + 1 and win.tab().path == out, "uložená kopie se ukáže v hlavním okně"
    assert "Uloženo a otevřeno v hlavním okně" in cw.statusBar().currentMessage() and not infos
    cw.edit.insertPlainText("oprava ")                             # po úpravě v kontrole řekne, že v PDF opravy nejsou
    assert cw.save_pdf() == targets[1] and len(infos) == 1
    assert "před vašimi úpravami" in infos[0][1] and targets[1] in infos[0][1]
    assert digest(src) == before and sorted(os.listdir(tmp_path / "ven")) == ["druhy.pdf", "prvni.pdf"]
    win.cfg.set("convert.open", False)                             # bez otevírání výsledků jen uloží
    asked.clear()
    targets[0] = str(tmp_path / "ven" / "treti.pdf")
    tabs = win.tabs.count()
    assert cw.save_pdf() == targets[0] and win.tabs.count() == tabs
    assert cw.statusBar().currentMessage().startswith("Uloženo: ")
    close(app, cw)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_document_with_text_is_offered_conversion_instead(owin, pdfs, tmp_path):
    app, win, work = owin
    src = shutil.copy(pdfs["text"], str(tmp_path / "text.pdf"))
    win.open_path(src)
    asked = []
    dialogs.choice_hook = lambda title, text, options: asked.append((title, options)) or (None, False)
    win.cmd.run("tool.read")                                       # Storno: nic se nespustí
    assert asked == [("Přečíst sken", ["Převést do Wordu a Excelu"])] and getattr(win, "ocr_job", None) is None
    dialogs.choice_hook = lambda title, text, options: asked.append((title, options)) or (0, False)
    dialogs.ask_hook = no_dialog
    for k in range(2):                                             # dvakrát: podruhé se zeptá na už otevřenou kopii
        if k == 1:
            dialogs.ask_hook = lambda title, fields: {"again": "new"}
        cw, = read(app, win)
        assert not cw.pdf_copy and "pdf" not in cw.acts and "převod z" in cw.banner.text()
        assert "Uložit PDF s textem" not in cw.banner.text() and "Zkušební odstavec" in cw.edit.toPlainText()
    assert len(asked) == 3
    close(app, *convert_ui.windows(win))
    dialogs.choice_hook = None
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_open_working_copy_is_shown_instead_of_reading_twice(boy, owin, tmp_path):
    app, win, work = owin
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    win.open_path(src)
    dialogs.ask_hook = no_dialog
    first, = read(app, win)
    asked = []
    dialogs.ask_hook = lambda title, fields: asked.append((title, [c[0] for c in fields[0]["choices"]])) or {"again": "show"}
    calls = len(boy.calls())
    win.cmd.run("tool.read")
    assert win.ocr_job is None and asked == [("Přečíst sken", ["show", "new"])] and len(boy.calls()) == calls
    assert convert_ui.windows(win) == [first]
    dialogs.ask_hook = lambda title, fields: {"again": "new"}
    second, = read(app, win)
    assert second is not first and second.windowTitle().endswith("sken (2)[*]")
    close(app, first, second)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_page_only_and_thorough_reading_reach_ocrboy(boy, owin, tmp_path):
    app, win, work = owin
    dialogs.ask_hook = no_dialog
    src = str(tmp_path / "dve.pdf")
    boy.truth(boy_cases.scan(src, "cisty", pages=2))
    tab = win.open_path(src)
    tab.view.goto(1)
    page, = read(app, win, "tool.read_page")
    assert len(page.model.pages) == 1 and "Přečteno stran: 1" in win.statusBar().currentMessage()
    close(app, page)
    tab.view.goto(0)
    full, = read(app, win, "tool.read_full")
    assert len(full.model.pages) == 2 and "plný profil" in full.banner.text()
    profiles = [argv[argv.index("--profil") + 1] for argv in boy.calls() if "--profil" in argv]
    assert profiles == ["rychly", "plny"], boy.calls()
    close(app, full)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_cancel_saves_and_leaves_nothing(boy, owin, tmp_path):
    app, win, work = owin
    dialogs.ask_hook = no_dialog
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    boy.mode("zasek")                                              # OCR-boy se rozběhne a mlčí
    win.open_path(src)
    for _ in range(2):                                             # zrušit jde opakovaně
        win.cmd.run("tool.read")
        assert win.ocr_job is not None and win.ocr_job["read"]
        assert wait(app, lambda: any("ocrboy" in d for d in os.listdir(work)) or len(os.listdir(work)) >= 2, 30)
        win.ocr_bar.action.click()                                 # „Zrušit“ ve žlutém pruhu
        assert wait(app, lambda: win.ocr_job is None, 20)
        assert "zrušeno" in win.statusBar().currentMessage() and not convert_ui.windows(win)
        assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)
    assert [f for f in os.listdir(tmp_path) if os.path.isfile(tmp_path / f) and f.endswith((".pdf", ".docx", ".xlsx"))] == ["sken.pdf"]


def test_hint_bar_has_one_button_that_reads(boy, owin, tmp_path):
    app, win, work = owin
    dialogs.ask_hook = no_dialog
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    win.open_path(src)
    assert ocr_ui.hint(win, "find")
    bar = win.ocr_bar
    buttons = [b.text() for b in bar.findChildren(type(bar.action)) if b.isVisible()]
    assert buttons == ["Přečíst sken", "×"], buttons
    assert "Word" in bar.action.toolTip() and "PDF s textem" in bar.action.toolTip()
    bar.action.click()
    assert win.ocr_job is not None and win.ocr_job["read"] and "Čtu sken" in bar.label.text()
    assert wait(app, lambda: win.ocr_job is None, 90)
    pump(app)
    cw, = convert_ui.windows(win)
    close(app, cw)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


@pytest.mark.skipif(not ocr.languages(), reason="chybí ocr/tessdata (python packaging/get_tessdata.py)")
def test_without_ocrboy_the_builtin_ocr_reads_into_the_working_copy(owin, tmp_path):
    app, win, work = owin
    assert ocr_ui.reader(win)[0] == "vlastni"
    dialogs.ask_hook = no_dialog
    src = str(tmp_path / "sken.pdf")
    boy_cases.scan(src, "cisty")
    win.open_path(src)
    cw, = read(app, win, seconds=240)
    assert "Zkušební" in cw.edit.toPlainText() and not cw.pdf_copy and "pdf" not in cw.acts
    assert [f for f in os.listdir(tmp_path) if os.path.isfile(tmp_path / f)] == ["sken.pdf"]   # nic se samo neuložilo
    close(app, cw)
    assert wait(app, lambda: os.listdir(work) == [], 15), os.listdir(work)


def test_remaining_time_is_estimated_from_pages_done():
    job = {"t0": time.monotonic() - 40}
    assert jobs.eta_text(job, 2, 10) == " · zbývá asi 3 min"     # 20 s na stranu, zbývá 8 stran
    assert jobs.eta_text(job, 2, 4) == " · zbývá asi necelá minuta"
    assert jobs.eta_text(job, 0, 10) == "" and jobs.eta_text(job, 10, 10) == "" and jobs.eta_text({}, 1, 2) == ""
    assert jobs.phase_text("Čtu sken", {"eta": " · zbývá asi 2 min"}, {"text": "strana", "poradi": 2, "z": 5, "strana": 2}) \
        == "Čtu sken: strana 2 z 5 – začínám… · zbývá asi 2 min"
