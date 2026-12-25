"""Strany mezi dokumenty (schránka, tažení přes záložku) a více souborů přetažených do okna (volba 3b, D-062 a D-063).
Každý příkaz se tu pouští opakovaně a s různými dokumenty (pravidlo po 0.8.0)."""
import os
import time

import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QGuiApplication
from PySide6.QtWidgets import QApplication

from pdfboy.ui import dialogs, ops, ops_tabs

from uihelp import copy_of, marks, pump

LEFT, NOMOD = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
MOVE, COPY = Qt.DropAction.MoveAction, Qt.DropAction.CopyAction


def vmarks(tab):
    """Značky UNIKAT stran dokumentu v záložce, jak je teď složený (bez ukládání: uložení by záložku načetlo znovu)."""
    doc = tab.vdoc.build()
    out = []
    for page in doc:
        t = page.get_text()
        out.append(int(t.split("UNIKAT")[1][:4]) if "UNIKAT" in t else None)
    doc.close()
    return out


# ---------- schránka ----------
def test_copy_pages_to_another_tab_twice_and_undo(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    b = win.open_path(copy_of(pdfs, "druhy", tmp_path, "b.pdf"))
    assert a.vdoc.page_count == 12 and b.vdoc.page_count == 5
    src, own = vmarks(a), vmarks(b)
    win.tabs.setCurrentWidget(a)
    a.set_organizer(True)
    a.grid.select_rows([1, 2])
    win.cmd.run("edit.copy")                                       # Ctrl+C v organizéru kopíruje strany, ne text
    assert win.page_clip["count"] == 2 and "Zkopírováno: 2 strany" in win.statusBar().currentMessage()
    win.tabs.setCurrentWidget(b)
    b.set_organizer(True)
    b.grid.select_rows([0])
    win.cmd.run("edit.paste")
    assert b.vdoc.page_count == 7 and b.vdoc.dirty and not a.vdoc.dirty
    assert vmarks(b) == own[:1] + src[1:3] + own[1:], "strany se vložily za označenou stranu a v původním pořadí"
    b.grid.select_rows([6])
    win.cmd.run("edit.paste")                                      # podruhé z téže schránky
    assert vmarks(b) == own[:1] + src[1:3] + own[1:] + src[1:3]
    win.cmd.run("edit.undo")
    assert b.vdoc.page_count == 7
    win.tabs.setCurrentWidget(a)
    win.cmd.run("file.close")                                      # zdroj jde zavřít, strany ve schránce zůstanou
    assert win.tabs.count() == 1 and win.tab() is b
    b.grid.select_rows([6])
    win.cmd.run("edit.paste")
    assert b.vdoc.page_count == 9
    third = win.open_path(copy_of(pdfs, "text", tmp_path, "c.pdf"))  # a do jiného dokumentu
    third.set_organizer(True)
    third.grid.select_rows([11])
    win.cmd.run("edit.paste")
    assert vmarks(third) == src + src[1:3]
    out = str(tmp_path / "c.out.pdf")                              # vložené strany přežijí uložení
    assert ops.save_copy(win, out) and marks(out) == src + src[1:3]


def test_cut_moves_pages_and_needs_marked_pages(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    b = win.open_path(copy_of(pdfs, "druhy", tmp_path, "b.pdf"))
    src, own = vmarks(a), vmarks(b)
    win.tabs.setCurrentWidget(a)
    a.set_organizer(False)
    a.view.setFocus()
    win.cmd.run("edit.cut")                                        # při čtení se nic nevyjme
    assert a.vdoc.page_count == 12 and "organizéru" in win.statusBar().currentMessage()
    a.set_organizer(True)
    a.grid.select_rows([0, 11])
    win.cmd.run("edit.cut")
    assert vmarks(a) == src[1:11] and a.vdoc.dirty
    a.grid.selectAll()
    win.cmd.run("edit.cut")                                        # všechny strany vyjmout nejde
    assert a.vdoc.page_count == 10 and "prázdný" in win.statusBar().currentMessage()
    win.tabs.setCurrentWidget(b)
    b.set_organizer(True)
    b.grid.select_rows([4])
    win.cmd.run("edit.paste")
    assert vmarks(b) == own + [src[0], src[11]]
    win.tabs.setCurrentWidget(a)
    a.grid.clearSelection()
    win.cmd.run("edit.undo")                                       # Zpět vrátí vyjmuté strany do zdroje
    assert vmarks(a) == src


def test_paste_without_pages_says_so_and_other_copy_cancels_them(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    QGuiApplication.clipboard().setText("něco jiného")
    win.cmd.run("edit.paste")
    assert a.vdoc.page_count == 12 and "nejsou žádné strany" in win.statusBar().currentMessage()
    a.set_organizer(True)
    a.grid.select_rows([3])
    win.cmd.run("edit.copy")
    pump(app)
    assert ops_tabs.clip(win) is not None and not win.page_clip["solo"]
    QGuiApplication.clipboard().setText("text zkopírovaný mezitím")   # jiné kopírování strany ze schránky vyřadí
    t = time.monotonic()
    while win.page_clip is not None and time.monotonic() - t < 3:  # Windows hlásí změnu schránky zprávou, ne hned
        app.processEvents()
        time.sleep(0.02)
    assert win.page_clip is None, "po jiném kopírování okno strany pustí z paměti samo"
    win.cmd.run("edit.paste")
    assert a.vdoc.page_count == 12 and "nejsou žádné strany" in win.statusBar().currentMessage()
    a.grid.select_rows([3, 4])                                     # a znovu od začátku
    win.cmd.run("edit.copy")
    pump(app)
    win.cmd.run("edit.paste")
    assert a.vdoc.page_count == 14


def test_pages_stay_in_the_window_when_the_system_clipboard_refuses_them(win, app, pdfs, tmp_path, monkeypatch):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    a.set_organizer(True)
    a.grid.select_rows([2])
    monkeypatch.setattr(ops_tabs, "_marked", lambda clip: False)   # schránka systému značku nevzala (drží ji jiný program)
    win.cmd.run("edit.copy")
    pump(app)
    assert win.page_clip["solo"] and "Zkopírováno: 1 strana" in win.statusBar().currentMessage()
    win.cmd.run("edit.paste")
    win.cmd.run("edit.paste")
    assert a.vdoc.page_count == 14


def test_paste_with_no_document_makes_a_new_one(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    src = vmarks(a)
    a.set_organizer(True)
    a.grid.select_rows([4, 5, 6])
    win.cmd.run("edit.copy")
    win.cmd.run("file.close")
    assert win.tabs.count() == 0
    win.cmd.run("edit.paste")
    tab = win.tab()
    assert tab is not None and tab.organizer() and vmarks(tab) == src[4:7]


def focus_side(win, app, rows):
    """Otevře boční panel Strany, označí v něm náhledy a dá mu klávesnici (jako klik do náhledů)."""
    if not win.dock.isVisible():
        win.cmd.run("view.sidebar")
    win.side.setCurrentWidget(win.side_grid)
    win.activateWindow()
    win.side_grid.setFocus()
    win.side_grid.select_rows(rows)
    pump(app)
    return win.side_grid.hasFocus()


def test_side_thumbnails_copy_and_cut_pages_while_reading(win, app, pdfs, tmp_path, monkeypatch):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    b = win.open_path(copy_of(pdfs, "druhy", tmp_path, "b.pdf"))
    src, own = vmarks(a), vmarks(b)
    win.tabs.setCurrentWidget(a)
    assert not a.organizer()
    if not focus_side(win, app, [5, 6]):                           # zkušební platforma oknu klávesnici nedá
        monkeypatch.setattr(type(win.side_grid), "hasFocus", lambda self: self is win.side_grid and focused[0])
    focused = [True]
    win.cmd.run("edit.copy")                                       # klávesnice je v náhledech → strany, ne text
    assert win.page_clip["count"] == 2
    win.cmd.run("edit.cut")
    assert vmarks(a) == src[:5] + src[7:], "vyjmout jde i z náhledů při čtení"
    win.tabs.setCurrentWidget(b)
    focused[0] = False
    b.view.setFocus()
    b.view.goto(1)
    pump(app)
    win.cmd.run("edit.paste")                                      # při čtení za aktuální stranu
    assert vmarks(b) == own[:2] + src[5:7] + own[2:]
    win.cmd.run("edit.cut")                                        # klávesnice je ve stránce → nic se nevyjme
    assert b.vdoc.page_count == 7 and "organizéru" in win.statusBar().currentMessage()


# ---------- tažení stran mezi dokumenty ----------
def page_drag(tab, rows, side=False):
    model = tab.side_model if side else tab.grid_model
    return model.mimeData([model.index(r) for r in rows])


def drop_on(grid, mime, pos=None):
    if pos is None:                                                # pod poslední stranu = na konec
        pos = QPoint(grid.viewport().width() - 3, grid.viewport().height() - 3)
    ev = QDropEvent(QPointF(pos), MOVE, mime, LEFT, NOMOD)
    grid.dropEvent(ev)
    return ev


def test_pages_dragged_from_another_document_are_copied_in(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    b = win.open_path(copy_of(pdfs, "druhy", tmp_path, "b.pdf"))
    src, own = vmarks(a), vmarks(b)
    a.set_organizer(True)
    b.set_organizer(True)
    win.tabs.setCurrentWidget(b)
    pump(app)
    ev = drop_on(b.grid, page_drag(a, [0, 3]))
    assert ev.isAccepted() and ev.dropAction() == Qt.DropAction.IgnoreAction, "zdroj tažení nesmí strany odebrat"
    assert vmarks(b) == own + [src[0], src[3]] and vmarks(a) == src and not a.vdoc.dirty
    first = b.grid.visualRect(b.grid_model.index(0))
    drop_on(b.grid, page_drag(a, [7]), QPoint(first.left() + 2, first.center().y()))   # podruhé, před první stranu
    assert vmarks(b) == [src[7]] + own + [src[0], src[3]]
    win.cmd.run("edit.undo")
    assert vmarks(b) == own + [src[0], src[3]]
    b.set_organizer(False)                                         # při čtení: puštěno na stránku → za aktuální stranu
    b.view.goto(0)
    mime = page_drag(a, [11])
    enter = QDragEnterEvent(QPointF(300, 300), MOVE, mime, LEFT, NOMOD)
    win.dragEnterEvent(enter)
    assert enter.isAccepted()
    win.dropEvent(QDropEvent(QPointF(300, 300), MOVE, mime, LEFT, NOMOD))
    pump(app)
    assert vmarks(b)[:2] == [own[0], src[11]] and "Zkopírováno sem: 1 strana" in win.statusBar().currentMessage()


def test_pages_dragged_from_side_thumbnails_into_the_organizer_move(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    src = vmarks(a)
    a.set_organizer(True)
    pump(app)
    drop_on(a.grid, page_drag(a, [0, 1], side=True))               # týž dokument, jiná mřížka → přesun na konec
    assert vmarks(a) == src[2:] + src[:2]
    mime = page_drag(a, [0])                                       # (data tažení musí žít déle než událost)
    win.dropEvent(QDropEvent(QPointF(9, 9), MOVE, mime, LEFT, NOMOD))   # mimo mřížku téhož dokumentu → nic
    pump(app)
    assert vmarks(a) == src[2:] + src[:2]


def test_tab_under_dragged_pages_becomes_current_and_files_still_open_from_the_tab_bar(win, app, pdfs, tmp_path):
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    win.open_path(copy_of(pdfs, "druhy", tmp_path, "b.pdf"))
    bar = win.tabs.tabBar()
    assert bar.acceptDrops() and bar.changeCurrentOnDrag()
    a.set_organizer(True)
    win.tabs.setCurrentWidget(a)
    pump(app)
    mime, spot = page_drag(a, [1]), QPointF(bar.tabRect(1).center())
    enter = QDragEnterEvent(spot, MOVE, mime, LEFT, NOMOD)
    QApplication.sendEvent(bar, enter)
    assert enter.isAccepted()
    QApplication.sendEvent(bar, QDragMoveEvent(spot, MOVE, mime, LEFT, NOMOD))
    t = time.monotonic()
    while win.tabs.currentIndex() != 1 and time.monotonic() - t < 3:
        app.processEvents()
        time.sleep(0.02)
    assert win.tabs.currentIndex() == 1, "záložka pod taženými stranami se po chvilce sama přepne"
    files = QMimeData()                                            # soubor z Průzkumníka puštěný na pruh záložek se otevře
    files.setUrls([QUrl.fromLocalFile(copy_of(pdfs, "text", tmp_path, "c.pdf"))])
    move = QDragMoveEvent(spot, COPY, files, LEFT, NOMOD)
    QApplication.sendEvent(bar, move)
    assert move.isAccepted()
    QApplication.sendEvent(bar, QDropEvent(spot, COPY, files, LEFT, NOMOD))
    pump(app)
    assert win.tabs.count() == 3 and win.tab().vdoc.page_count == 12


# ---------- více souborů přetažených do okna ----------
def drop(win, app, paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    win.dropEvent(QDropEvent(QPointF(50, 50), COPY, mime, LEFT, NOMOD))
    pump(app)


def test_dropping_several_files_offers_merge_repeatedly(win, app, pdfs, tmp_path):
    asked, answer = [], [(0, False)]
    dialogs.choice_hook = lambda title, text, options: asked.append((title, options)) or answer[0]
    f10 = copy_of(pdfs, "text", tmp_path, "10 text.pdf")
    f2 = copy_of(pdfs, "druhy", tmp_path, "2 druhy.pdf")
    drop(win, app, [f10, f2])                                      # Průzkumník dává soubory v nahodilém pořadí
    assert asked == [("Přetaženo souborů: 2", ["Sloučit do jednoho", "Otevřít každý zvlášť"])] and win.tabs.count() == 1
    tab = win.tab()
    assert tab.organizer() and vmarks(tab) == marks(f2) + marks(f10), "sloučeno v pořadí podle jména (2 před 10)"
    drop(win, app, [f2, pdfs["jpg"], f10])                         # podruhé, i s obrázkem
    assert len(asked) == 2 and win.tabs.count() == 2 and win.tab().vdoc.page_count == 18
    answer[0] = (1, False)
    drop(win, app, [f10, f2])                                      # „Otevřít každý zvlášť“
    assert len(asked) == 3 and win.tabs.count() == 4
    answer[0] = (None, False)
    drop(win, app, [f10, f2, pdfs["jpg"]])                         # Storno (i Esc): neotevře se nic
    assert len(asked) == 4 and win.tabs.count() == 4 and "zrušeno" in win.statusBar().currentMessage()
    drop(win, app, [copy_of(pdfs, "text", tmp_path, "sam.pdf")])   # jeden soubor se neptá
    assert len(asked) == 4 and win.tabs.count() == 5
    assert win.cfg.get("files.drop_many") == ops_tabs.DROP_ASK


def test_dont_ask_again_is_remembered_and_shown_in_settings(win, app, pdfs, tmp_path):
    asked = []
    dialogs.choice_hook = lambda title, text, options: asked.append(title) or (0, True)     # Sloučit + „Příště se neptat“
    files = [copy_of(pdfs, "text", tmp_path, "a.pdf"), copy_of(pdfs, "druhy", tmp_path, "b.pdf")]
    drop(win, app, files)
    assert len(asked) == 1 and win.cfg.get("files.drop_many") == ops_tabs.DROP_MERGE
    drop(win, app, files)                                          # podruhé už bez otázky
    assert len(asked) == 1 and win.tabs.count() == 2 and win.tab().vdoc.page_count == 17
    seen = {}
    dialogs.ask_hook = lambda title, fields: seen.update({f["key"]: f for f in fields}) or None
    win.cmd.run("edit.settings")                                   # volba je v Nastavení česky a jde vrátit
    field = seen["files.drop_many"]
    assert field["default"] == ops_tabs.DROP_MERGE
    assert [label for _, label in field["choices"]] == ["zeptat se", "sloučit do jednoho dokumentu", "otevřít každý zvlášť"]


@pytest.mark.parametrize("how, tabs, pages", [(ops_tabs.DROP_MERGE, 1, 17), (ops_tabs.DROP_OPEN, 2, None)])
def test_drop_setting_skips_the_question(win, app, pdfs, tmp_path, how, tabs, pages):
    asked = []
    dialogs.choice_hook = lambda title, text, options: asked.append(title) or (0, False)
    win.cfg.set("files.drop_many", how)
    drop(win, app, [copy_of(pdfs, "text", tmp_path, "a.pdf"), copy_of(pdfs, "druhy", tmp_path, "b.pdf")])
    assert not asked and win.tabs.count() == tabs
    if pages:
        assert win.tab().vdoc.page_count == pages


def test_bad_file_among_dropped_does_not_stop_the_others_and_a_folder_opens_explorer(win, app, pdfs, tmp_path):
    asked = []
    dialogs.choice_hook = lambda title, text, options: asked.append(title) or (0, False)
    note = tmp_path / "poznamka.xyz"
    note.write_text("není PDF", encoding="utf-8")
    with pytest.raises(RuntimeError, match="poznamka.xyz"):        # chybový dialog v testu vyhazuje výjimku
        ops_tabs.dropped(win, [str(note), copy_of(pdfs, "text", tmp_path, "a.pdf")])
    assert not asked and win.tabs.count() == 1, "jen jeden soubor jde sloučit → neptá se; vadný nezastavil dobrý"
    drop(win, app, [str(tmp_path)])                                # složka se od 0.12 otevře v Průzkumníku (D-067), dokument zůstává
    from pdfboy.ui import explorer
    ex = explorer.find(win)
    assert ex is not None and os.path.normpath(ex.folder) == os.path.normpath(str(tmp_path))
    assert win.tabs.count() == 2 and len(win.all_tabs()) == 1


# ---------- klávesy: textová pole si Ctrl+C, Ctrl+X a Ctrl+V nechávají ----------
def test_text_fields_keep_their_own_copy_cut_and_paste(win, app, pdfs, tmp_path):
    from PySide6.QtTest import QTest
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    a.set_organizer(True)
    win.activateWindow()
    win.find_open()
    edit = win.findbar.edit
    edit.setFocus()
    pump(app)
    if not edit.hasFocus():
        pytest.skip("zkušební platforma oknu klávesnici nedá")
    QGuiApplication.clipboard().setText("hledaný text")
    win.statusBar().clearMessage()
    QTest.keyClick(edit, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)    # do pole se vloží text, ne strany
    assert edit.text() == "hledaný text" and a.vdoc.page_count == 12
    assert "strany" not in win.statusBar().currentMessage()
    edit.selectAll()
    QTest.keyClick(edit, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)    # vyjme text z pole, strany nechá být
    assert edit.text() == "" and a.vdoc.page_count == 12 and QGuiApplication.clipboard().text() == "hledaný text"
    win.findbar.close_bar()
    a.set_organizer(True)                                          # hledání přepíná do čtení
    a.grid.setFocus()
    a.grid.select_rows([0, 1])
    pump(app)
    assert a.organizer() and a.grid.hasFocus()
    QTest.keyClick(a.grid, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)  # v organizéru tytéž klávesy pracují se stranami
    pump(app)
    assert win.page_clip and win.page_clip["count"] == 2
    QTest.keyClick(a.grid, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert a.vdoc.page_count == 14
    a.grid.select_rows([13])
    QTest.keyClick(a.grid, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
    assert a.vdoc.page_count == 13 and win.page_clip["count"] == 1


def test_closed_window_leaves_no_pages_on_the_clipboard(win, app, pdfs, tmp_path):
    """Při zavření okna program strany ze schránky vezme zpět. Kdyby tam zůstaly, sáhne po nich Qt až po konci programu
    a proces spadne (0.12.0 a starší, návratový kód 139)."""
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    a.set_organizer(True)
    a.grid.select_rows([1])
    win.cmd.run("edit.copy")
    assert QGuiApplication.clipboard().mimeData().formats()
    ops_tabs.forget_clip(win)
    left = QGuiApplication.clipboard().mimeData()
    assert win.page_clip is None and (left is None or not left.formats())
