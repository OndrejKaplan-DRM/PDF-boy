"""Testy okna bez obrazovky (QT_QPA_PLATFORM=offscreen): skutečné příkazy nad skutečným oknem."""
import os
import shutil
import time

import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from pdfboy.config import Config
from pdfboy.ui import dialogs, ops, printing, style, tools_ui
from pdfboy.ui.mainwin import MainWindow


@pytest.fixture(scope="session")
def app():
    a = QApplication.instance() or QApplication([])
    return a


@pytest.fixture()
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.resize(1200, 800)
    w.show()
    dialogs.confirm_hook = lambda title, text: True
    dialogs.ask_hook = None
    yield w
    dialogs.confirm_hook = lambda title, text: True      # zavření okna se nesmí ptát (jinak test visí)
    w.close()
    dialogs.confirm_hook = None
    dialogs.ask_hook = None
    w.password_hook = None


def settle(win, app, limit=600):
    for _ in range(limit):
        app.processEvents()
        if not win.renderer.busy() and not win._find_timer.isActive():
            break
    app.processEvents()


def copy_of(pdfs, key, tmp_path, name=None):
    dst = str(tmp_path / (name or os.path.basename(pdfs[key])))
    shutil.copy(pdfs[key], dst)
    return dst


def marks(path):
    out = []
    for p in pymupdf.open(path):
        t = p.get_text()
        out.append(int(t.split("UNIKAT")[1][:4]) if "UNIKAT" in t else None)
    return out


def test_open_render_navigate(win, app, pdfs, tmp_path):
    t0 = time.perf_counter()
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    first = time.perf_counter() - t0
    assert tab and tab.vdoc.page_count == 12 and win.renderer.rendered >= 1
    assert first < 1.5, f"první stránka trvala {first:.2f} s"
    assert "Strana 1 / 12" == win.lbl["page"].text() and "A4" in win.lbl["size"].text()
    img = win.grab().toImage()
    assert img.width() > 800
    tab.view.goto(5)
    settle(win, app)
    assert tab.view.current == 5 and win.page_edit.text() == "6"
    win.cmd.run("go.back")
    assert tab.view.current == 0
    win.cmd.run("go.fwd")
    assert tab.view.current == 5
    z = tab.view.zoom
    win.cmd.run("view.zoom_in")
    assert tab.view.zoom > z and tab.view.fit is None and tab.view.current == 5
    win.cmd.run("view.fit_page")
    assert tab.view.fit == "page"
    win.cmd.run("view.facing")
    assert tab.view.mode == "facing"
    win.cmd.run("view.facing")
    win.cmd.run("go.last")
    assert tab.view.current == 11
    win.page_edit.setText("3")
    win._page_entered()
    assert tab.view.current == 2


def test_text_selection_and_copy(win, app, pdfs, tmp_path):
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    words = tab.view.words(0)
    k = next(i for i, w in enumerate(words) if w[4].startswith("žluťoučký"))
    tab.view.sel = ((0, k), (0, k + 2))
    assert tab.view.selected_text().startswith("žluťoučký kůň úpěl")
    assert len(tab.view.sel_rects(0)) >= 1
    ops.copy(win)
    assert QApplication.clipboard().text().startswith("žluťoučký")
    r = tab.view.page_rect_on_screen(0, pymupdf.Rect(words[k][:4]))
    d = tab.view.devicePixelRatioF()
    pos = QPoint(round(r.center().x() / d), round(r.center().y() / d))
    assert tab.view.page_at(pos) == 0
    pt = tab.view.to_page(0, pos)
    assert tab.view._word_at(0, pt) == k
    tab.view.select_all()
    assert "UNIKAT0012" in tab.view.selected_text()


def test_search(win, app, pdfs, tmp_path):
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    win.find_open()
    win.findbar.edit.setText("UNIKAT0007")
    win.find_start()
    settle(win, app)
    assert tab.search.current == (6, 0) and tab.view.current == 6
    assert "1 nálezů" in win.findbar.info.text() and win.results.list.count() == 1
    win.findbar.edit.setText("kůň")
    win.find_start()
    settle(win, app)
    first = tab.search.current
    win.find_next(1)
    assert tab.search.current != first
    win.find_next(-1)
    assert tab.search.current == first
    win.findbar.c_acc.setChecked(True)
    win.findbar.edit.setText("zlutoucky")
    win.find_start()
    settle(win, app)
    assert tab.search.current is not None
    win.findbar.edit.setText("tohlevdokumentuneni")
    win.find_start()
    settle(win, app)
    assert win.findbar.info.text() == "Nenalezeno"
    win.findbar.close_bar()
    assert tab.search.needle == ""


def test_organizer_ops_save_copy(win, app, pdfs, tmp_path):
    src = copy_of(pdfs, "text", tmp_path)
    before = open(src, "rb").read()
    tab = win.open_path(src)
    win.cmd.run("view.organizer")
    assert tab.organizer()
    tab.grid.select_rows([0, 1])
    tab.grid.move_rows([0, 1], 12)
    assert tab.grid.selected_rows() == [10, 11]
    tab.grid.select_rows([0])
    win.cmd.run("page.rot_r")
    tab.grid.select_rows([1, 2])
    win.cmd.run("page.delete")
    assert tab.vdoc.page_count == 10 and tab.title().startswith("* ")
    win.cmd.run("edit.undo")
    assert tab.vdoc.page_count == 12
    win.cmd.run("edit.redo")
    out = str(tmp_path / "kopie.pdf")
    assert ops.save_copy(win, out)
    assert open(src, "rb").read() == before                    # originál netknutý
    assert marks(out) == [3, 6, 7, 8, 9, 10, 11, 12, 1, 2]
    assert pymupdf.open(out)[0].rotation == 90
    tab = win.tab()
    assert tab.path == out and not tab.vdoc.dirty and tab.organizer()
    settle(win, app)


def test_overwrite_makes_backup(win, app, pdfs, tmp_path):
    src = copy_of(pdfs, "text", tmp_path)
    before = open(src, "rb").read()
    tab = win.open_path(src)
    tab.view.goto(3)
    win.cmd.run("page.delete")
    assert ops.save_over(win)
    assert open(src + ".bak", "rb").read() == before
    assert marks(src) == [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12]
    assert not win.tab().vdoc.dirty


def test_insert_replace_extract_split(win, app, pdfs, tmp_path):
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    tab.view.goto(1)
    new = ops.insert_files(win, [pdfs["druhy"], pdfs["png"]], fit_a4=True)
    assert len(new) == 6 and new[0] == 2 and tab.vdoc.page_count == 18
    win.cmd.run("edit.undo")
    win.cmd.run("edit.undo")
    assert tab.vdoc.page_count == 12
    dialogs.ask_hook = lambda title, fields: {"rows": "2-3, 1", "path": str(tmp_path / "ex.pdf"), "remove": False, "open": False}
    ops.extract(win)
    assert marks(str(tmp_path / "ex.pdf")) == [2, 3, 1]
    dialogs.ask_hook = lambda title, fields: {"mode": "each", "value": "5", "folder": str(tmp_path / "casti")}
    files = ops.split(win)
    assert [pymupdf.open(f).page_count for f in files] == [5, 5, 2]
    dialogs.ask_hook = lambda title, fields: {"rows": "1-2", "fmt": "jpg", "dpi": 72, "gray": True, "folder": str(tmp_path / "obr")}
    imgs = ops.export_images(win)
    assert len(imgs) == 2 and all(f.endswith(".jpg") for f in imgs)


def test_merge_new_and_password(win, app, pdfs, tmp_path):
    win.password_hook = lambda path, wrong: "tajne"
    tab = ops.merge_new(win, [pdfs["text"], pdfs["heslo"], pdfs["jpg"]])
    assert tab.vdoc.page_count == 12 + 3 + 1 and tab.organizer() and tab.vdoc.dirty
    out = str(tmp_path / "slouceno.pdf")
    assert ops.save_copy(win, out)
    d = pymupdf.open(out)
    assert d.page_count == 16 and not d.needs_pass
    assert "ZAHESLOVANO" in d[12].get_text()
    t2 = win.open_path(pdfs["heslo"])
    assert t2 is not None and t2.vdoc.page_count == 3 and "šifrováno" in win.lbl["flags"].text()
    win.password_hook = None


def test_shrink_meta_password_tools(win, app, pdfs, tmp_path):
    win.open_path(copy_of(pdfs, "sken", tmp_path))
    out = str(tmp_path / "maly.pdf")
    res = tools_ui.shrink(win, "obrazovka", 0, out)
    assert res and res["after"] < res["before"] * 0.5 and res["same_text"]
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    tools_ui.clean_meta(win)
    dialogs.ask_hook = lambda title, fields: {"user": "abc", "user2": "abc", "owner": "", "print": True, "copy": False, "modify": False, "annot": False}
    tools_ui.set_password(win)
    saved = str(tmp_path / "zamceno.pdf")
    win.password_hook = lambda path, wrong: "abc"
    assert ops.save_copy(win, saved)
    d = pymupdf.open(saved)
    assert d.needs_pass and d.authenticate("abc") and not d.metadata.get("author")
    assert win.tab().path == saved and win.tab().vdoc.page_count == 12
    res = tools_ui.compare(win, pdfs["druhy"])
    assert res and "stran" in res["summary"]
    win.password_hook = None


def test_print_to_pdf_and_info(win, app, pdfs, tmp_path):
    tab = win.open_path(pdfs["ruzne"])
    out = str(tmp_path / "tisk.pdf")
    assert printing.print_to_pdf(tab.vdoc, out, [0, 1, 4], dpi=72) == 3
    d = pymupdf.open(out)
    assert d.page_count == 3 and len(d[0].get_images()) == 1
    from pdfboy.core import docinfo
    sec = docinfo.collect(tab.vdoc.main.doc, tab.path)
    dlg = dialogs.InfoDialog(win, "Info", sec)
    assert dlg.tree.topLevelItemCount() >= 5
    assert "F4" in ops.keys_text(win) and "Organizér" in ops.keys_text(win)


def test_session_state_and_palette(win, app, pdfs, tmp_path):
    p = copy_of(pdfs, "text", tmp_path)
    tab = win.open_path(p)
    tab.view.goto(7)
    tab.view.set_zoom(1.5)
    win.save_session()
    cfg2 = Config()
    assert cfg2.state["session"] == [p] and cfg2.file_state(p)["page"] == 7
    w2 = MainWindow(cfg2)
    w2.show()
    w2.restore_session()
    t2 = w2.tab()
    assert t2.view.current == 7 and abs(t2.view.zoom - 1.5) < 1e-6 and t2.view.fit is None
    from pdfboy.ui.commands import Palette
    pal = Palette(w2.cmd, w2)
    pal.edit.setText("rozdel")
    assert pal.list.count() >= 1 and "Rozdělit" in pal.list.item(0).text()
    pal.edit.setText("otoc doleva")
    assert pal.list.count() == 1
    w2.close()


def test_neighbour_files_and_folder_search(win, app, pdfs, tmp_path):
    a = copy_of(pdfs, "text", tmp_path, "a.pdf")
    b = copy_of(pdfs, "druhy", tmp_path, "b.pdf")
    win.open_path(a)
    win.open_neighbour(1)
    assert win.tab().path == b and win.tabs.count() == 1
    win.open_neighbour(1)
    assert win.tab().path == a
    assert win.folder.list.count() == 2
    total = ops.find_in_folder(win, "UNIKAT0003", str(tmp_path))
    assert total == 2 and win.results.list.count() == 2
    win._result_jump(win.results.list.item(1).data(Qt.ItemDataRole.UserRole))
    assert win.tab().path == b and win.tab().view.current == 2


def test_autoreload(win, app, pdfs, tmp_path):
    p = copy_of(pdfs, "text", tmp_path)
    tab = win.open_path(p)
    tab.view.goto(2)
    time.sleep(0.05)
    v = pymupdf.open(pdfs["druhy"])
    v.save(p)                                   # jiný program soubor přepsal (soubor nezamykáme)
    os.utime(p, (time.time() + 5, time.time() + 5))
    win._reload_changed()
    assert win.tab().vdoc.page_count == 5 and win.tab().view.current == 2


def test_big_document_is_responsive(win, app, pdfs):
    t0 = time.perf_counter()
    tab = win.open_path(pdfs["velky"])
    settle(win, app)
    opened = time.perf_counter() - t0
    assert tab.vdoc.page_count == 1200 and opened < 2.5
    t0 = time.perf_counter()
    for page in (300, 900, 1199, 10):
        tab.view.goto(page)
        settle(win, app)
    assert time.perf_counter() - t0 < 2.0
    win.cmd.run("view.organizer")
    settle(win, app, 200)
    tab.grid.select_rows([1199])
    win.cmd.run("page.delete")
    assert tab.vdoc.page_count == 1199
