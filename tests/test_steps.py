"""Rozpočet „běžný úkol ≤ 3 kroky“ (rozhodnutí 4a): sloučit, vyměnit, vložit, otočit, smazat, vytáhnout, přeskládat,
uložit. Kroky počítá tests/steps.py na skutečném okně; test zároveň ověří, že úkol opravdu proběhl.
Očekávané počty jsou zapsané přesně: zhoršení i zlepšení má být vidět (a zapsat do docs/FUNKCE.md)."""
import os

import pymupdf
import pytest
import steps

from pdfboy.config import Config
from pdfboy.ui import dialogs, style
from pdfboy.ui.mainwin import MainWindow

BUDGET = 3


def pdf(path, labels):
    doc = pymupdf.open()
    for text in labels:
        doc.new_page().insert_text((72, 100), text, fontsize=24)
    doc.save(str(path))
    doc.close()
    return str(path)


def texts(vdoc):
    return [vdoc.load(i).get_text().strip() for i in range(vdoc.page_count)]


@pytest.fixture(params=["modern", "classic"])
def win(request, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    cfg.set("ui.style", request.param, save=False)                 # rozpočet platí v obou vzhledech
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.resize(1200, 800)
    w.show()
    app.processEvents()
    dialogs.confirm_hook = lambda title, text: True
    yield w
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None
    dialogs.ask_hook = dialogs.choice_hook = None
    style.apply(app, Config(str(tmp_path / "po")))


def test_merge_files(win, tmp_path, monkeypatch):
    files = [pdf(tmp_path / "a.pdf", ["A1", "A2"]), pdf(tmp_path / "b.pdf", ["B1"])]
    with steps.Steps(win, monkeypatch, files=files) as s:
        s.command("file.merge")
    assert texts(win.tab().vdoc) == ["A1", "A2", "B1"] and s.n == 2 <= BUDGET, str(s)
    win.close_tab()
    with steps.Steps(win, monkeypatch) as s:                       # z Průzkumníka: vybrat soubory → Odeslat do → PDF-boy – sloučit
        s.gesture("Odeslat do", lambda: win.handle_message(files, merge=True))
    assert texts(win.tab().vdoc) == ["A1", "A2", "B1"] and s.n == 1, str(s)


def test_merge_by_dropping_files(win, tmp_path, monkeypatch):
    files = [pdf(tmp_path / "b.pdf", ["B1"]), pdf(tmp_path / "a.pdf", ["A1", "A2"])]
    with steps.Steps(win, monkeypatch) as s:                       # přetáhnout soubory do okna, odpovědět „Sloučit do jednoho“
        keep = s.drop_files(files)
    assert texts(win.tab().vdoc) == ["A1", "A2", "B1"] and s.n == 2 <= BUDGET, str(s)
    win.close_tab()
    win.cfg.set("files.drop_many", "sloucit", save=False)          # s volbou „Příště se neptat“ už jen přetažení
    with steps.Steps(win, monkeypatch) as s:
        keep = s.drop_files(files)
    assert texts(win.tab().vdoc) == ["A1", "A2", "B1"] and s.n == 1 and keep is not None, str(s)


def test_copy_pages_to_another_document(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    a = win.open_path(pdf(tmp_path / "a.pdf", ["A1", "A2", "A3"]))
    b = win.open_path(pdf(tmp_path / "b.pdf", ["B1", "B2"]))
    win.tabs.setCurrentWidget(a)
    with steps.Steps(win, monkeypatch) as s:                       # tažením: organizér, označit strany, přetáhnout přes záložku
        s.command("view.organizer")
        QApplication.instance().processEvents()
        s.gesture("výběr dvou stran", lambda: a.grid.select_rows([0, 2]))
        keep = s.drag_pages_to(a, [0, 2], b)
    assert texts(b.vdoc) == ["B1", "A1", "A3", "B2"] and texts(a.vdoc) == ["A1", "A2", "A3"] and s.n == 3 <= BUDGET, str(s)
    win.tabs.setCurrentWidget(a)
    with steps.Steps(win, monkeypatch) as s:                       # schránkou je to o krok delší (organizér už je otevřený)
        s.gesture("výběr strany", lambda: a.grid.select_rows([1]))
        s.command("edit.copy")
        s.gesture("klik na záložku druhého dokumentu", lambda: win.tabs.setCurrentWidget(b))
        s.command("edit.paste")
    assert texts(b.vdoc) == ["B1", "A1", "A2", "A3", "B2"] and s.n == 4 and keep is not None, str(s)   # za stranu, na které b stojí


def test_scan_to_word(win, boy, tmp_path, monkeypatch):
    import time
    import boy_cases
    from PySide6.QtWidgets import QApplication
    from pdfboy.ui import convert_ui
    app = QApplication.instance()
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    win.open_path(src)
    out = str(tmp_path / "sken.docx")
    with steps.Steps(win, monkeypatch, save=out) as s:
        s.command("tool.read")                                     # „Přečíst sken“: čte hned, předem se na nic neptá
        end = time.time() + 90
        while win.ocr_job is not None and time.time() < end:
            app.processEvents()
            time.sleep(0.02)
        cw, = convert_ui.windows(win)
        s.gesture("tlačítko Uložit Word v pracovní kopii", cw.acts["docx"].trigger)   # + okno „kam uložit“
    assert os.path.isfile(out) and s.n == 3 <= BUDGET, str(s)
    cw.force_close = True
    cw.close()
    app.processEvents()


def test_replace_page(win, tmp_path, monkeypatch):
    win.open_path(pdf(tmp_path / "doc.pdf", ["jedna", "dva", "tri"]))
    other = pdf(tmp_path / "oprava.pdf", ["nova A", "nova B"])
    win.tab().view.goto(1)
    with steps.Steps(win, monkeypatch, files=[other], number=2) as s:
        s.command("page.replace")                                  # soubor s více stranami: ještě která strana
    assert texts(win.tab().vdoc) == ["jedna", "nova B", "tri"] and s.n == 3 <= BUDGET, str(s)
    single = pdf(tmp_path / "list.pdf", ["jedina"])
    with steps.Steps(win, monkeypatch, files=[single]) as s:
        s.command("page.replace")
    assert texts(win.tab().vdoc) == ["jedna", "jedina", "tri"] and s.n == 2, str(s)


def test_insert_file(win, tmp_path, monkeypatch):
    win.open_path(pdf(tmp_path / "doc.pdf", ["jedna", "dva"]))
    with steps.Steps(win, monkeypatch, files=[pdf(tmp_path / "priloha.pdf", ["priloha"])]) as s:
        s.command("page.insert")
    assert texts(win.tab().vdoc) == ["jedna", "priloha", "dva"] and s.n == 2 <= BUDGET, str(s)
    img = str(tmp_path / "foto.png")
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 300))
    pix.clear_with(200)
    pix.save(img)
    with steps.Steps(win, monkeypatch, files=[img], form={"a4": True}) as s:
        s.command("page.insert")                                   # obrázek: ještě velikost stránky
    assert win.tab().vdoc.page_count == 4 and s.n == 3 <= BUDGET, str(s)


def test_rotate_and_delete(win, tmp_path, monkeypatch):
    win.open_path(pdf(tmp_path / "doc.pdf", ["jedna", "dva", "tri"]))
    with steps.Steps(win, monkeypatch) as s:
        s.command("page.rot_r")
    assert win.tab().vdoc.pages[0].rot == 90 and s.n == 1, str(s)
    win.tab().view.goto(2)
    with steps.Steps(win, monkeypatch) as s:
        s.command("page.delete")
    assert texts(win.tab().vdoc) == ["jedna", "dva"] and s.n == 1, str(s)      # bez dotazu: vrací se Ctrl+Z


def test_extract_pages(win, tmp_path, monkeypatch):
    win.open_path(pdf(tmp_path / "doc.pdf", ["jedna", "dva", "tri"]))
    win.tab().view.goto(1)
    out = str(tmp_path / "vytazeno.pdf")
    with steps.Steps(win, monkeypatch, form={"path": out}) as s:
        s.command("page.extract")
    assert [p.get_text().strip() for p in pymupdf.open(out)] == ["dva"] and s.n == 2 <= BUDGET, str(s)


def test_reorder_pages(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    win.open_path(pdf(tmp_path / "doc.pdf", ["jedna", "dva", "tri"]))
    with steps.Steps(win, monkeypatch) as s:
        s.command("view.organizer")
        QApplication.instance().processEvents()
        s.drag_page(2, 0)
    assert texts(win.tab().vdoc) == ["tri", "jedna", "dva"] and s.n == 2 <= BUDGET, str(s)


def test_save(win, tmp_path, monkeypatch):
    src = pdf(tmp_path / "doc.pdf", ["jedna", "dva"])
    win.open_path(src)
    win.cmd.run("page.rot_r")
    with steps.Steps(win, monkeypatch) as s:
        s.command("file.save_over")                                # poprvé se ptá (originál se přepisuje, záloha vedle)
    assert pymupdf.open(src)[0].rotation == 90 and s.n == 2 <= BUDGET, str(s)
    assert os.path.isfile(str(tmp_path / "doc (1).pdf"))           # předchozí verze schovaná vedle
    win.cmd.run("page.rot_r")
    with steps.Steps(win, monkeypatch) as s:
        s.command("file.save_over")                                # podruhé už bez dotazu
    assert pymupdf.open(src)[0].rotation == 180 and s.n == 1, str(s)
    copy = str(tmp_path / "kopie.pdf")
    with steps.Steps(win, monkeypatch, save=copy) as s:
        s.command("file.save_copy")
    assert pymupdf.open(copy).page_count == 2 and s.n == 2 <= BUDGET, str(s)


def test_everyday_commands_are_one_action_away(win):
    """Příkazy osmi běžných úkolů jsou na ráně: klávesa nebo tlačítko, ne hledání v nabídkách."""
    for cid in ("file.merge", "page.replace", "page.insert", "page.rot_r", "page.delete", "page.extract", "view.organizer",
                "file.save_over", "file.save_copy", "file.open", "edit.undo", "tool.read"):
        assert steps.reach(win, cid)[0] == 1, (cid, steps.reach(win, cid))
    assert steps.reach(win, "tool.compare") == (2, "nabídka") and steps.reach(win, "view.colors_sepia") == (3, "podnabídka")
    seen = {}
    for cid, keys in win.cmd.defaults.items():                     # dvě akce na jedné klávese by jedna druhou tiše přebila
        for k in keys:
            assert seen.setdefault(k.lower(), cid) == cid, (k, seen[k.lower()], cid)
