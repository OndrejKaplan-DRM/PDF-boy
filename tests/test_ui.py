"""Testy okna bez obrazovky (QT_QPA_PLATFORM=offscreen): skutečné příkazy nad skutečným oknem."""
import os
import shutil
import time

import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from pdfboy.config import Config
from pdfboy.ui import dialogs, ops, ops_pages, ops_tabs, ops_view, printing, style, tools_ui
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
    dialogs.ask_hook = dialogs.choice_hook = None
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
    ops_view.copy(win)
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
    assert open(src[:-4] + " (1).pdf", "rb").read() == before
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
    ops_pages.extract(win)
    assert marks(str(tmp_path / "ex.pdf")) == [2, 3, 1]
    dialogs.ask_hook = lambda title, fields: {"mode": "each", "value": "5", "folder": str(tmp_path / "casti")}
    files = ops_pages.split(win)
    assert [pymupdf.open(f).page_count for f in files] == [5, 5, 2]
    dialogs.ask_hook = lambda title, fields: {"rows": "1-2", "fmt": "jpg", "dpi": 72, "gray": True, "folder": str(tmp_path / "obr")}
    imgs = ops_pages.export_images(win)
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


def test_ctrl_click_marks_tabs_and_merges_open_documents(win, app, pdfs, tmp_path):
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent, QPointF
    win.open_path(pdfs["text"])
    second = win.open_path(pdfs["druhy"])
    second.view.goto(0)
    win.cmd.run("page.delete")                                     # neuložená změna se do sloučení vezme
    bar = win.tabs.tabBar()
    win.tabs.setCurrentIndex(0)

    def click(i, mods):
        pos = QPointF(bar.tabRect(i).center())
        ev = QMouseEvent(QEvent.Type.MouseButtonPress, pos, pos, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, mods)
        app.sendEvent(bar, ev)
    click(1, Qt.KeyboardModifier.ControlModifier)
    assert win.tabs.currentIndex() == 0 and len(win.marked_tabs) == 2   # Ctrl+klik označí i aktuální, nepřepne
    assert win.tabs.tabText(1).startswith("✓ ")
    tab = ops_tabs.merge_open(win)
    assert tab is not None and tab.vdoc.page_count == 12 + 4 and tab.organizer()
    assert not win.marked_tabs and not win.tabs.tabText(0).startswith("✓ ")
    out = str(tmp_path / "otevrene.pdf")
    assert ops.save_copy(win, out) and pymupdf.open(out).page_count == 16


def test_about_is_formatted_and_silent(win, app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from pdfboy.ui import ops_misc
    seen = {}
    dialogs.confirm_hook = None
    monkeypatch.setattr(QMessageBox, "exec", lambda self: seen.update(icon=self.icon(), fmt=self.textFormat(), text=self.text()) or 0)
    try:
        ops_misc.about(win)
    finally:
        dialogs.confirm_hook = lambda title, text: True
    assert seen["icon"] == QMessageBox.Icon.NoIcon                 # typ „informace“ by ve Windows zahrál gong
    assert seen["fmt"] == Qt.TextFormat.RichText and "<b>" in seen["text"] and "font-weight:bold" in seen["text"]


def test_shrink_meta_password_tools(win, app, pdfs, tmp_path):
    win.open_path(copy_of(pdfs, "sken", tmp_path))
    out = str(tmp_path / "maly.pdf")
    res = tools_ui.shrink(win, "obrazovka", 0, out)
    assert res and res["after"] < res["before"] * 0.5 and res["same_text"]
    win.open_path(copy_of(pdfs, "text", tmp_path))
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
    from pdfboy.ui import ops_misc
    assert "F4" in ops_misc.keys_text(win) and "Organizér" in ops_misc.keys_text(win)


def test_session_state_and_palette(win, app, pdfs, tmp_path):
    p = copy_of(pdfs, "text", tmp_path)
    tab = win.open_path(p)
    tab.view.set_zoom(1.5)                       # nejdřív zvětšení: přiblížení drží střed výřezu a strana nahoře
    tab.view.goto(7)                             # by pak závisela na výšce okna (0.4 má navíc řádek nabídek a F2–F10)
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
    total = ops_view.find_in_folder(win, "UNIKAT0003", str(tmp_path))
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


def test_annotation_tools(win, app, pdfs, tmp_path):
    from pdfboy.ui import annot_ui
    from pdfboy.core import annots
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    words = tab.view.words(0)
    k = next(i for i, w in enumerate(words) if w[4].startswith("žluťoučký"))
    tab.view.sel = ((0, k), (0, k + 4))
    assert annot_ui.markup_selection(win, "highlight") == 1 and tab.view.sel is None
    win.cmd.run("annot.typewriter")
    assert tab.view.tool == "point" and tab.tool_name == "typewriter"
    annot_ui.text_hook = lambda title: "Vyplněno strojem"
    tab.view.toolEvent.emit("point", 0, pymupdf.Point(100, 600))
    tab.view.toolEvent.emit("cancel", -1, None)
    assert tab.view.tool is None
    annot_ui.pick_image(win, pdfs["siroky"])
    assert tab.view.tool == "rect"
    tab.view.toolEvent.emit("rect", 1, pymupdf.Rect(100, 100, 300, 200))
    assert tab.view.tool is None                            # po vložení obrázku se nástroj sám vypne
    kinds = sorted(a["type"] for a in annots.list_annots(tab.vdoc))
    assert kinds == ["FreeText", "Ink", "Stamp"] and tab.vdoc.dirty
    annot_ui.show_panel(win)
    assert win.annot_panel.list.count() == 3
    win.cmd.run("edit.undo")
    assert len(annots.list_annots(tab.vdoc)) == 2
    settle(win, app)
    out = str(tmp_path / "pozn.pdf")
    assert ops.save_copy(win, out)
    d = pymupdf.open(out)
    assert sorted(a.type[1] for a in d[0].annots()) == ["FreeText", "Ink"]
    annot_ui.text_hook = None


def test_redaction_flow(win, app, pdfs, tmp_path):
    from pdfboy.ui import annot_ui
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    words = tab.view.words(0)
    k = next(i for i, w in enumerate(words) if w[4] == "UNIKAT0001")
    tab.view.sel = ((0, k), (0, k))
    annot_ui.markup_selection(win, "redact")
    assert tab.vdoc.redact_pending == 1 and "k začernění: 1" in win.lbl["flags"].text()
    win.cmd.run("redact.area")
    tab.view.toolEvent.emit("rect", 1, pymupdf.Rect(40, 40, 560, 105))
    tab.view.toolEvent.emit("cancel", -1, None)
    out = str(tmp_path / "cerne.pdf")
    assert ops.save_copy(win, out)
    d = pymupdf.open(out)
    assert "UNIKAT0001" not in d[0].get_text() and "Strana 2" not in d[1].get_text() and "UNIKAT0002" in d[1].get_text()
    assert b"UNIKAT0001" not in open(out, "rb").read()
    assert win.tab().vdoc.redact_pending == 0 and not win.tab().vdoc.dirty


def test_form_and_signatures(win, app, pdfs, tmp_path):
    from pdfboy.core import annots
    from pdfboy.ui import annot_ui
    tab = win.open_path(copy_of(pdfs, "formular", tmp_path))
    f = {x["name"]: x for x in annots.form_fields(tab.vdoc)}
    assert annot_ui.fill_form(win, {(0, f["jmeno"]["xref"]): "Josef Švejk"}) == 1
    out = str(tmp_path / "vyplneno.pdf")
    assert ops.save_copy(win, out)
    assert {w.field_name: w.field_value for w in pymupdf.open(out)[0].widgets()}["jmeno"] == "Josef Švejk"
    if "podepsany" not in pdfs:
        pytest.skip("chybí pyhanko")
    tab = win.open_path(copy_of(pdfs, "podepsany", tmp_path))
    assert "podepsáno" in win.lbl["flags"].text()
    res = annot_ui.verify_signatures(win)
    assert res and res[0]["verdict"] == "ok"
    asked = []
    dialogs.confirm_hook = lambda title, text: (asked.append(title), False)[1]      # uživatel řekne „storno“
    win.cmd.run("page.rot_r")
    assert not ops.save_copy(win, str(tmp_path / "x.pdf")) and "Podepsaný dokument" in asked
    assert not os.path.exists(tmp_path / "x.pdf")
    dialogs.confirm_hook = lambda title, text: True


def test_mouse_select_pan_snapshot_link(win, app, pdfs, tmp_path):
    from PySide6.QtTest import QTest
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    view, vp = tab.view, tab.view.viewport()
    d = view.devicePixelRatioF()
    words = view.words(0)
    k = next(i for i, w in enumerate(words) if w[4].startswith("žluťoučký"))

    def at(word):
        r = view.page_rect_on_screen(0, pymupdf.Rect(word[:4]))
        return QPoint(round(r.center().x() / d), round(r.center().y() / d))
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(words[k]))
    QTest.mouseMove(vp, at(words[k + 1]))
    QTest.mouseMove(vp, at(words[k + 2]))
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(words[k + 2]))
    assert view.selected_text() == "žluťoučký kůň úpěl"
    y0 = view.verticalScrollBar().value()                         # tažení mimo text posouvá stránku
    empty = QPoint(vp.width() // 2, vp.height() - 20)
    assert view._word_at(view.page_at(empty), view.to_page(view.page_at(empty), empty)) < 0
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, empty)
    QTest.mouseMove(vp, empty - QPoint(0, 60))
    QTest.mouseMove(vp, empty - QPoint(0, 120))
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, empty - QPoint(0, 120))
    assert view.verticalScrollBar().value() > y0 and view.sel is None
    view.goto(0)
    QApplication.clipboard().clear()
    a, b = at(words[k]) - QPoint(30, 20), at(words[k]) + QPoint(120, 40)     # Ctrl+tažení = výřez do schránky
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, a)
    QTest.mouseMove(vp, b)
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, b)
    img = QApplication.clipboard().image()
    assert not img.isNull() and img.width() > 150
    link = view.page_rect_on_screen(0, pymupdf.Rect(50, 700, 250, 730))     # klik na odkaz skočí na stranu 3
    view.verticalScrollBar().setValue(view.verticalScrollBar().value() + link.top() - 200 * int(d))
    link = view.page_rect_on_screen(0, pymupdf.Rect(50, 700, 250, 730))
    QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(round(link.center().x() / d), round(link.center().y() / d)))
    assert view.current == 2
    win.cmd.run("go.back")
    assert view.current == 0
    QTest.keyClick(view, Qt.Key.Key_End)
    assert view.current == 11
    QTest.keyClick(view, Qt.Key.Key_PageUp)
    assert view.verticalScrollBar().value() < view.verticalScrollBar().maximum()


def test_drag_and_drop_in_organizer(win, app, pdfs, tmp_path):
    import json
    from PySide6.QtCore import QMimeData, QPointF, QUrl
    from PySide6.QtGui import QDropEvent
    from pdfboy.ui.pagegrid import MIME
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    win.cmd.run("view.organizer")
    settle(win, app, 300)
    grid, model = tab.grid, tab.grid_model

    def drop(md, pos):
        ev = QDropEvent(QPointF(pos), Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, md,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        grid.dropEvent(ev)
    r5 = grid.visualRect(model.index(5))
    assert grid._insert_row(r5.center() - QPoint(r5.width() // 3, 0)) == 5
    assert grid._insert_row(r5.center() + QPoint(r5.width() // 3, 0)) == 6
    md = QMimeData()
    md.setData(MIME, json.dumps({"rows": [0, 1], "model": id(model)}).encode())
    drop(md, r5.center() + QPoint(r5.width() // 3, 0))                # strany 1–2 za šestou
    assert [p.index for p in tab.vdoc.pages[:6]] == [2, 3, 4, 5, 0, 1] and grid.selected_rows() == [4, 5]
    files = QMimeData()
    files.setUrls([QUrl.fromLocalFile(pdfs["druhy"])])
    r0 = grid.visualRect(model.index(0))
    drop(files, r0.center() - QPoint(r0.width() // 3, 0))             # soubor puštěný před první stranu
    assert tab.vdoc.page_count == 17 and tab.vdoc.pages[0].src == 1 and tab.vdoc.pages[5].src == 0
    last = grid.visualRect(model.index(16))
    assert grid._insert_row(last.bottomRight() + QPoint(40, 60)) == 17


def test_closed_findbar_does_not_search_again(win, app, pdfs, tmp_path):
    """Po zavření lišty hledání nesmí odložený časovač po posledním úhozu hledání znovu zapnout."""
    tab = win.open_path(copy_of(pdfs, "text", tmp_path))
    win.find_open()
    win.findbar.edit.setText("UNIKAT0003")            # spustí odložené hledání (180 ms)
    win.findbar.close_bar()
    t = time.perf_counter()
    while time.perf_counter() - t < 0.4:
        app.processEvents()
    assert tab.search.needle == "" and tab.search.current is None and not win._find_timer.isActive()


def test_feedback_round_recent_list_tabs_context_menu_undo_buttons(win, app, pdfs, tmp_path):
    """Podněty po první zkoušce: mazání z historie, výrazná záložka, pravé tlačítko, kroky zpět na liště, fixa."""
    from pdfboy.core import annots
    from pdfboy.ui import annot_ui, history_ui, menus
    tab = win.open_path(pdfs["text"])
    win.open_path(pdfs["druhy"])
    settle(win, app)
    assert win.tabs.tabBar().objectName() == "docs" and "QTabBar#docs::tab:selected" in app.styleSheet()
    # historie naposledy otevřených: jeden soubor i celý seznam
    assert pdfs["text"] in win.cfg.state["recent"]
    menus.clear_recent(win, pdfs["text"])
    assert pdfs["text"] not in win.cfg.state["recent"] and pdfs["druhy"] in win.cfg.state["recent"] and os.path.isfile(pdfs["text"])
    menus.clear_recent(win)
    assert win.cfg.state["recent"] == []
    # pravé tlačítko: bez výběru komentář a psací stroj, s výběrem kopírovat, zvýraznit, komentář k textu
    win.tabs.setCurrentIndex(0)
    titles = [a.text().replace('&', '') for a in menus.view_menu(win).actions() if a.text()]
    assert any("Komentář" in t for t in titles) and not any("Zvýraznit vybraný" in t for t in titles)
    words = tab.view.words(0)
    tab.view.sel = ((0, 2), (0, 9))
    titles = [a.text().replace('&', '') for a in menus.view_menu(win).actions() if a.text()]
    assert titles[0].startswith("Kopírovat") and any("Zvýraznit vybraný" in t for t in titles) and any("Komentář k označenému" in t for t in titles)
    # zvýraznění fixou s komentářem; krok zpět a znovu z tlačítek na liště
    annot_ui.text_hook = lambda title: "důležité"
    assert annot_ui.comment_selection(win) == 1
    annot_ui.text_hook = None
    notes = annots.list_annots(tab.vdoc)
    assert len(notes) == 1 and notes[0]["type"] == "Ink" and notes[0]["text"] == "důležité"
    win.cmd.run("page.rot_r")
    win.update_ui()
    assert win.undo_btn.isEnabled() and not win.redo_btn.isEnabled()
    history_ui._fill(win, win.undo_btn.menu(), True)
    assert [a.text() for a in win.undo_btn.menu().actions()][0].startswith("1.")
    history_ui._jump(win, tab, -2)
    assert annots.list_annots(tab.vdoc) == [] and win.redo_btn.isEnabled() and not win.undo_btn.isEnabled()
    win.cmd.run("page.rot_l")                                       # nová úprava po kroku zpět: nic se neztratí
    win.update_ui()
    assert len(tab.vdoc.branch()) == 2 and win.redo_btn.isEnabled()
    history_ui._switch(win, tab)
    history_ui._jump(win, tab, 2)
    assert len(annots.list_annots(tab.vdoc)) == 1
    tab.vdoc.undo(); tab.vdoc.undo()
