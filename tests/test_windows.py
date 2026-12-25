"""Víc oken jednoho programu: dokument jde vytáhnout do vlastního okna a vrátit, nic se přitom neztratí ani neotevře dvakrát (D-113)."""
import os
import shutil

import pymupdf
import pytest
import shiboken6
import uihelp
from PySide6.QtCore import QEvent, QPoint, QPointF, QProcess, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog
from uihelp import copy_of, pump, settle, wait

from pdfboy.core import annots, recovery
from pdfboy.ui import dialogs, job, menus, mybar, ops, ops_tabs, read_ui, windows
from pdfboy.ui.commands import Palette


@pytest.fixture()
def pair(win, pdfs, tmp_path, app):
    """Okno se dvěma dokumenty, vpředu je „b“."""
    a = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    b = win.open_path(copy_of(pdfs, "text", tmp_path, "b.pdf"))
    settle(win, app)
    return a, b


def names(win) -> list[str]:
    return [t.vdoc.name for t in win.all_tabs()]


def press(bar, kind, at: QPoint, button=Qt.MouseButton.LeftButton, mods=Qt.KeyboardModifier.NoModifier):
    """Myš nad pruhem záložek; `at` je místo na obrazovce (při tažení jdou události pruhu, i když je myš jinde)."""
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    QApplication.sendEvent(bar, QMouseEvent(kind, QPointF(bar.mapFromGlobal(at)), QPointF(at), button, held, mods))


def drag(win, tab, to: QPoint, app, back: bool = False):
    """Vezme záložku a pustí ji na místě `to` obrazovky; `back` = před puštěním se vrátí na pruh. Vrací text popisku u myši."""
    bar = win.tabs.tabBar()
    start = bar.mapToGlobal(bar.tabRect(win.tabs.indexOf(tab)).center())
    press(bar, QEvent.Type.MouseButtonPress, start)
    for k in range(1, 6):
        press(bar, QEvent.Type.MouseMove, start + (to - start) * k / 5)
    said = win.tear_off.sign.text() if win.tear_off.sign is not None and win.tear_off.sign.isVisible() else ""
    end = start if back else to
    if back:
        press(bar, QEvent.Type.MouseMove, end)
    press(bar, QEvent.Type.MouseButtonRelease, end)
    assert win.tear_off.sign is None or not win.tear_off.sign.isVisible()
    pump(app)
    return said


# ---------- přesun ----------
def test_document_moves_with_unsaved_work_and_comes_back(win, pair, app, tmp_path):
    a, b = pair
    annots.note(b.vdoc, 2, pymupdf.Point(100, 100), "moje poznámka")
    b.vdoc.delete([0])
    b.refresh()
    b.view.set_zoom(1.3)
    b.view.goto(3, 0.4)
    b.view.goto(5, 0.2)
    pages, vdoc, spot = b.vdoc.page_count, b.vdoc, b.view.location()
    win.cmd.run("view.move_out")
    pump(app)
    other = windows.others(win)[0]
    new = other.tab()
    assert names(win) == ["a.pdf"] and names(other) == ["b.pdf"] and win.tab() is a
    assert new.vdoc is vdoc and vdoc.dirty and vdoc.page_count == pages
    assert new.view.location() == pytest.approx(spot, abs=0.02) and new.view.zoom == pytest.approx(1.3)
    new.view.back()
    assert new.view.current == 3, "historie skoků přešla s dokumentem"
    assert annots.list_annots(vdoc)[0]["text"] == "moje poznámka"
    other.cmd.run("edit.undo")                                     # vrátí smazání strany i v novém okně
    assert vdoc.page_count == pages + 1
    other.cmd.run("edit.redo")
    dialogs.save_hook = lambda title, text: "save"
    assert ops.save_over(other, asked=True) and not vdoc.dirty
    with pymupdf.open(new.path) as d:
        assert d.page_count == pages
    vdoc.rotate([0], 90)
    new.refresh()
    other.cmd.run("view.move_other")                               # a zpátky, zase s neuloženou úpravou
    assert wait(app, lambda: len(win.shared.windows) == 1, 10), "prázdné okno se zavře samo"
    assert names(win) == ["a.pdf", "b.pdf"] and win.tab().vdoc is vdoc and vdoc.dirty and not other.isVisible()
    win.cmd.run("edit.undo")
    assert not vdoc.dirty


def test_again_and_again_from_the_main_window(win, pair, app):
    """Totéž třikrát za sebou, s jinou záložkou a s jiným oknem."""
    for k in range(3):
        tab = win.all_tabs()[k % 2]
        win.tabs.setCurrentWidget(tab)
        win.cmd.run("view.move_out")
        pump(app)
        assert len(win.shared.windows) == 2 and len(win.all_tabs()) == 1
        other = windows.others(win)[0]
        settle(other, app)
        assert other.tab().view.vdoc is other.tab().vdoc and not other.renderer.busy()
        other.cmd.run("view.move_other")
        assert wait(app, lambda: len(win.shared.windows) == 1, 10)
    assert sorted(names(win)) == ["a.pdf", "b.pdf"]
    settle(win, app)


def test_commands_know_when_there_is_nowhere_to_go(win, pdfs, app, tmp_path):
    assert not win.cmd["view.move_out"].isEnabled() and not win.cmd["view.move_other"].isEnabled()
    tab = win.open_path(copy_of(pdfs, "text", tmp_path, "a.pdf"))
    assert not win.cmd["view.move_out"].isEnabled(), "jediný dokument už okno sám pro sebe má"
    assert windows.move_out(win) is None and "už má okno" in win.statusBar().currentMessage()
    win.cmd.run("view.new_window")
    pump(app)
    new = windows.others(win)[0]
    assert not new.tabs.count() and win.cmd["view.move_other"].isEnabled() and not new.cmd["view.move_other"].isEnabled()
    menu = menus.tab_menu(win, 0)
    entry = next(a for a in menu.actions() if a.text() == "Přesunout do okna „prázdné okno“")
    entry.trigger()                                                # z hlavního okna odešel poslední dokument, zavře se ono
    assert wait(app, lambda: win.shared.windows == [new], 10)
    assert new.tab().vdoc is tab.vdoc and new.isVisible() and not win.isVisible()


def test_document_being_read_stays(win, pair, app, monkeypatch):
    a, b = pair
    monkeypatch.setattr(job, "running", lambda w: {"tab": b} if w is win else None)
    assert windows.move_out(win, b) is None and "se právě čte" in win.statusBar().currentMessage()
    assert len(win.shared.windows) == 1 and names(win) == ["a.pdf", "b.pdf"]
    other = windows.move_out(win, a).win                           # ostatní dokumenty se hýbat můžou
    said = []
    monkeypatch.setattr(dialogs, "info", lambda parent, title, text: said.append(text))
    read_ui.start(other)                                           # druhé čtení počká, i když je z jiného okna
    assert len(said) == 1 and "ve vedlejším okně („b.pdf“)" in said[0]
    monkeypatch.undo()


def test_document_with_open_dialog_stays(win, pair, app):
    a, b = pair
    dlg = QDialog(win)
    dlg.open()
    assert windows.move_out(win, b) is None and "otevřený dialog" in win.statusBar().currentMessage()
    dlg.close()
    assert windows.move_out(win, b) is not None


# ---------- tažení myší ----------
def test_tab_dragged_out_gets_its_own_window(win, pair, app):
    a, b = pair
    at = win.tabs.tabBar().mapToGlobal(QPoint(300, 260))
    said = drag(win, b, at, app)
    assert said == "Pustit: „b.pdf“ dostane vlastní okno"
    other = windows.others(win)[0]
    assert names(win) == ["a.pdf"] and names(other) == ["b.pdf"]
    area = other.screen().availableGeometry()
    assert area.contains(other.geometry().center()), "nové okno je celé na obrazovce"


def test_small_or_returned_drag_changes_nothing(win, pair, app):
    a, b = pair
    bar = win.tabs.tabBar()
    near = bar.mapToGlobal(bar.tabRect(1).center()) + QPoint(5, windows.AWAY - 5)
    assert drag(win, b, near, app) == "" and names(win) == ["a.pdf", "b.pdf"]
    assert drag(win, b, bar.mapToGlobal(QPoint(300, 260)), app, back=True) and names(win) == ["a.pdf", "b.pdf"]
    assert len(win.shared.windows) == 1
    press(bar, QEvent.Type.MouseButtonPress, bar.mapToGlobal(bar.tabRect(0).center()), mods=Qt.KeyboardModifier.ControlModifier)
    assert win.tear_off.tab is None, "Ctrl+klik záložku označuje, netáhne"


def test_tab_dropped_on_another_window_moves_there(win, pair, app, pdfs, tmp_path):
    a, b = pair
    c = win.open_path(copy_of(pdfs, "text", tmp_path, "c.pdf"))
    win.setGeometry(0, 0, 780, 500)
    other = windows.move_out(win, c).win
    other.setGeometry(0, 260, 780, 500)                            # přes spodní půlku hlavního okna, obrazovka zkoušky má 800 × 800
    pump(app)
    bar = other.tabs.tabBar()
    said = drag(win, b, bar.mapToGlobal(bar.tabRect(0).center()), app)
    assert said == "Pustit: „b.pdf“ přejde do okna „c.pdf“"
    assert names(other) == ["b.pdf", "c.pdf"] and other.tab().vdoc is b.vdoc, "na místo, kam ji pustím"
    drag(win, a, other.mapToGlobal(QPoint(300, 400)), app)         # kamkoli jinam do okna = na konec
    assert names(other) == ["b.pdf", "c.pdf", "a.pdf"]
    assert wait(app, lambda: win.shared.windows == [other], 10)


# ---------- jeden soubor, jedna práce ----------
def test_same_file_is_never_open_twice(win, pair, app, tmp_path):
    a, b = pair
    path = b.path
    other = windows.move_out(win, b).win
    tab = win.open_path(path, 4)
    assert tab.win is other and names(win) == ["a.pdf"] and tab.view.current == 4
    win.handle_message([path])
    assert names(win) == ["a.pdf"] and names(other) == ["b.pdf"]
    dialogs.confirm_hook = lambda title, text: True
    dialogs.path_hook = lambda title, default: path
    before = open(path, "rb").read()
    with pytest.raises(RuntimeError, match="Tenhle soubor je otevřený"):           # hláška; v testu místo dialogu výjimka
        ops.save_copy(win)
    assert open(path, "rb").read() == before, "soubor otevřený v druhém okně se nepřepíše ani po potvrzení"
    dialogs.path_hook = None


def test_same_file_in_other_letter_case_is_the_same_file(win, pair, app, monkeypatch):
    """Windows na velikosti písmen v cestě nehledí: příkazový řádek pošle „c:\\smlouvy\\a.pdf“, Průzkumník „C:\\Smlouvy\\A.pdf“."""
    a, b = pair
    monkeypatch.setattr(os.path, "normcase", str.lower)
    assert win.open_path(a.path.upper(), 3) is a and win.tab() is a and a.view.current == 3
    assert names(win) == ["a.pdf", "b.pdf"]


def test_pages_travel_between_windows(win, pair, app):
    a, b = pair
    n, m = a.vdoc.page_count, b.vdoc.page_count
    other = windows.move_out(win, b).win
    a.set_organizer(True)
    a.grid.select_rows([1, 2])
    assert ops_tabs.copy_pages(win) == 2
    assert len(ops_tabs.paste_pages(other)) == 2 and other.tab().vdoc.page_count == m + 2 and a.vdoc.page_count == n
    info = {"rows": [0], "model": id(a.grid_model)}                # totéž tažením myší z okna do okna
    ops_tabs.drop_pages(other, info, 0)
    assert other.tab().vdoc.page_count == m + 3 and a.vdoc.page_count == n
    win.close()
    assert ops_tabs.paste_pages(other), "zkopírované strany přežijí zavření okna, ze kterého jsou"


def test_copied_pages_are_released_after_their_window_is_gone(win, pair, app, monkeypatch):
    """Schránku sleduje program, ne okno, ze kterého se kopírovalo: po jeho zavření jiné kopírování strany z paměti pořád uvolní."""
    monkeypatch.setattr(windows, "REST_MS", 0)
    two = windows.move_out(win).win
    assert ops_tabs.copy_pages(two) == 1 and not win.page_clip["solo"]
    two.close()
    pump(app, 20, delete=True)
    assert not shiboken6.isValid(two) and win.page_clip["count"] == 1        # zkopírované strany zavřením okna nezmizí
    QApplication.clipboard().setText("něco jiného")
    assert wait(app, lambda: win.page_clip is None, 5)


def test_merge_offers_documents_of_all_windows(win, pair, app):
    windows.move_out(win)
    seen = []
    dialogs.ask_hook = lambda title, fields: seen.extend(f["text"] for f in fields) or {f["key"]: True for f in fields}
    tab = ops_tabs.merge_open(win)
    dialogs.ask_hook = None
    assert seen == ["a.pdf", "b.pdf"] and tab.win is win and tab.vdoc.page_count == 24


# ---------- záchrana práce, zavírání a příští spuštění ----------
def test_unsaved_work_is_kept_safe_in_every_window(win, pair, app):
    a, b = pair
    win._start_recovery()
    keeper = win.keeper
    a.vdoc.rotate([0], 90)
    b.vdoc.rotate([1], 90)
    assert keeper.tick(force=True) == 2
    folders = {recovery_folder(keeper, t) for t in (a, b)}
    other = windows.move_out(win, b).win
    other._start_recovery()
    assert other.keeper is keeper and keeper.tick(force=True) == 0, "přesun otisk nezruší ani nezapisuje znovu"
    assert {recovery_folder(keeper, t) for t in windows.tabs(win)} == folders and all(os.path.isdir(f) for f in folders)
    dialogs.save_hook = lambda title, text: "discard"
    win.close()                                                    # první okno pryč, hlídat se musí dál
    pump(app)
    assert keeper.timer.isActive() and not os.path.isdir(recovery_folder(keeper, a))
    other.tab().vdoc.rotate([2], 90)
    assert keeper.tick(force=True) == 1
    other.close()
    assert not keeper.timer.isActive() and recovery.found(win.cfg.folder) == []


def recovery_folder(keeper, tab) -> str:
    return os.path.join(keeper.session.folder, keeper.key(tab))


def test_closing_one_window_asks_only_about_its_documents(win, pair, app):
    a, b = pair
    asked = []
    dialogs.save_hook = lambda title, text: asked.append(text) or answer[0]
    answer = ["cancel"]
    a.vdoc.rotate([0], 90)
    b.vdoc.rotate([0], 90)
    other = windows.move_out(win, b).win
    other.close()
    assert other.isVisible() and len(asked) == 1 and "b.pdf" in asked[0] and "a.pdf" not in asked[0]
    answer[0] = "discard"
    other.close()
    assert not other.isVisible() and win.isVisible() and win.shared.windows == [win] and a.vdoc.dirty
    assert win.cfg.state["session"] == [a.path] and win.cfg.state["windows"] == []
    assert not win.cmd["view.move_other"].isEnabled()


def test_quit_asks_once_for_all_windows_and_cancel_keeps_them(win, pair, app):
    a, b = pair
    asked, answer = [], ["cancel"]
    dialogs.save_hook = lambda title, text: asked.append(text) or answer[0]
    a.vdoc.rotate([0], 90)
    b.vdoc.rotate([0], 90)
    other = windows.move_out(win, b).win
    other.cmd.run("file.quit")
    assert len(asked) == 1 and "a.pdf" in asked[0] and "b.pdf" in asked[0]
    assert win.isVisible() and other.isVisible() and a.vdoc.dirty and b.vdoc.dirty
    answer[0] = "save"
    other.cmd.run("file.quit")
    assert len(asked) == 2 and not win.isVisible() and not other.isVisible() and win.shared.windows == []
    for path in (a.path, b.path):
        with pymupdf.open(path) as d:
            assert d[0].rotation == 90
    assert win.cfg.state["session"] == [a.path] and [x["docs"] for x in win.cfg.state["windows"]] == [[b.path]]


def test_windows_come_back_after_restart(win, pair, app, monkeypatch, tmp_path):
    a, b = pair
    out = windows.move_out(win, b).win
    out.setGeometry(5, 130, 790, 520)
    size = out.size()
    win.cmd.run("file.quit")
    again = uihelp.open_window(monkeypatch, tmp_path / "cfg")
    again.restore_session()
    assert names(again) == ["a.pdf"], "vytažená okna až potom, co je vidět hlavní"
    assert wait(app, lambda: len(again.shared.windows) == 2, 10)
    other = windows.others(again)[0]
    assert names(other) == ["b.pdf"] and other.size() == size and other.geometry().y() == 130
    os.remove(b.path)
    again.cmd.run("file.quit")
    third = uihelp.open_window(monkeypatch, tmp_path / "cfg")
    third.restore_session()
    pump(app, 30, delete=True)
    assert len(third.shared.windows) == 1 and names(third) == ["a.pdf"], "okno se smazaným souborem se neotevírá prázdné"
    uihelp.close(third)


def test_damaged_state_does_not_stop_the_start(win, pair, app):
    for junk in ("text", 5, None, [1, "a"], [{"docs": "x"}], [{"docs": [5, "neni.pdf"], "geometry": 7}]):
        win.cfg.state["windows"] = junk
        windows.restore(win)
        assert len(win.shared.windows) == 1, junk
    win.cfg.state["windows"] = [{"docs": [win.tab().path], "geometry": "@@"}]      # týž soubor je otevřený tady
    windows.restore(win)
    assert wait(app, lambda: len(win.shared.windows) == 1, 10) and names(win) == ["a.pdf", "b.pdf"]


def test_second_start_goes_to_the_window_used_last(win, pair, app, tmp_path, pdfs):
    other = windows.move_out(win).win
    win.used, other.used = 1.0, 2.0
    assert windows.front(win.shared) is other
    win.used = 3.0
    assert windows.front(win.shared) is win
    c = copy_of(pdfs, "text", tmp_path, "c.pdf")
    windows.front(win.shared).handle_message([c])
    assert names(win) == ["a.pdf", "c.pdf"]


# ---------- co mají okna společné ----------
def test_minimized_window_does_not_switch_the_side_panel_off(win, pair, app):
    """S minimalizovaným oknem zmizí i panel, ale vypnutý není: příští start ani nové okno o něj nesmí přijít."""
    win.dock.show()
    win.showMinimized()
    pump(app)
    assert win.cfg.get("ui.sidebar") is True
    win.showNormal()
    pump(app)
    win.cmd.run("view.sidebar")                                    # vypnout ho může jen člověk
    assert win.dock.isHidden() and win.cfg.get("ui.sidebar") is False
    win.cmd.run("view.sidebar")
    assert win.cfg.get("ui.sidebar") is True


def test_buttons_and_keys_change_everywhere(win, pair, app):
    other = windows.move_out(win).win
    mybar.pin(win, "page.split")
    mybar.show(other, "file.print", False)
    for w in (win, other):
        assert mybar.chosen(w) == ["page.split"] and len(w.bar_mine) == 2 and mybar.hidden(w) == ["file.print"]
    mybar.unpin(other, "page.split")
    assert not win.bar_mine
    mybar.show(win, "file.print", True)
    assert mybar.hidden(other) == []


def test_right_half_and_other_window(win, pair, app):
    """Dokument z pravé poloviny jde vytáhnout, a soubor otevřený v jiném okně přijde na požádání doprava."""
    a, b = pair
    win.tabs.setCurrentWidget(a)
    win.cmd.run("view.beside")
    assert win.beside.tab is b
    other = windows.move_out(win, b).win
    assert win.beside.tab is None and win.beside.isHidden() and win.tab() is a
    from pdfboy.ui import beside
    beside.show(win, path=other.tab().path)
    assert wait(app, lambda: len(win.shared.windows) == 1, 10)
    assert win.beside.tab.vdoc is b.vdoc and names(win) == ["a.pdf", "b.pdf"] and win.tab() is a


@pytest.mark.parametrize("words", ["druhý monitor", "vytáhnout záložku", "nové okno", "samostatné okno"])
def test_found_by_words_people_use(win, pair, words):
    pal = Palette(win.cmd, win)
    pal.refill(words)
    first = [pal.list.item(i).text() for i in range(min(3, pal.list.count()))]
    assert any("okna" in t or "okno" in t for t in first), first


def test_failed_cleanup_does_not_keep_the_window(win, pair, app, monkeypatch, capsys):
    """Kdyby se zavírané okno nepodařilo uklidit, chyba nesmí ven z události Qt (PySide 6.12.1 po ní později spadne) a ostatní
    okna pracují dál."""
    other = windows.move_out(win).win
    with monkeypatch.context() as m:
        m.setattr(job, "close", lambda w: {}["zkouška"])
        other.close()
    assert isinstance(other.trouble, KeyError) and "zkouška" in capsys.readouterr().err
    assert win.shared.windows == [win] and not other.isVisible()
    settle(win, app)


def test_work_folder_held_for_a_moment_is_still_removed(win, tmp_path, monkeypatch):
    """Ve Windows drží ukončený proces soubory ještě chvíli: zavření okna to zkouší znovu a kopie dokumentu v dočasné složce nezůstane."""
    work = tmp_path / "pdfboy-ocr-x"
    work.mkdir()
    (work / "dokument.pdf").write_bytes(b"x")
    real, held = shutil.rmtree, [1, 2, 3]
    monkeypatch.setattr(shutil, "rmtree", lambda folder, **how: held.pop() if held else real(folder, **how))
    win.ocr_job = {"proc": QProcess(win), "tmp": str(work), "keep": ""}
    job.close(win)
    win.ocr_job = None
    assert not held and not work.exists()


def test_closed_window_is_freed(win, pair, app, monkeypatch):
    monkeypatch.setattr(windows, "REST_MS", 0)
    other = windows.move_out(win).win
    windows.move_other(other)
    assert wait(app, lambda: len(win.shared.windows) == 1, 10)
    pump(app, 20, delete=True)
    assert not shiboken6.isValid(other)
    settle(win, app)
    assert names(win) == ["a.pdf", "b.pdf"]


def test_closed_window_stops_watching_its_files(win, pair):
    """Zavřené okno ještě chvíli žije, než doběhnou jeho časovače. Soubor změněný na disku v něm nesmí nic načítat ani hlásit."""
    second = windows.move_out(win, pair[1]).win
    assert second.watcher.files()
    second.close()
    assert not second.watcher.files() and not second._reload_timer.isActive()
