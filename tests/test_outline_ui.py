"""Panel Osnova v okně: skok na přesné místo, přepsání názvu v řádku, přidání, přesun a mazání záložek (D-104)."""
import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pdfboy.core import outline, outline_edit
from pdfboy.core.vdoc import VDoc
from test_outline_edit import _make, _toc

ORDER = ["Smlouva", "Čl. 1", "odst. 1", "Čl. 2", "Přílohy"]


@pytest.fixture()
def tab(win, app, work):
    t = win.open_path(_make(work / "smlouva.pdf"))
    app.processEvents()
    return t


def _names(win):
    return [it.text(0) for it in win.outline.items()]


def _pick(win, name):
    win.outline.pick(_names(win).index(name))


def _write(win, app, text, key=Qt.Key.Key_Return):
    """Napíše název do řádku, který se právě přepisuje."""
    app.processEvents()
    line = win.outline.editor()
    assert line is not None, "název se nepřepisuje"
    line.setText(text)                                             # QTest neumí psát písmena s diakritikou
    QTest.keyClick(line, key)
    app.processEvents()


def test_click_goes_to_the_exact_place(win, app, work):
    d = pymupdf.open(_make(work / "a.pdf", None))
    d.set_toc([[1, "Půlka strany", 3, {"kind": pymupdf.LINK_GOTO, "to": pymupdf.Point(0, 421), "page": 2}], [1, "Strana 5", 5]])
    d.save(str(work / "b.pdf"))
    t = win.open_path(str(work / "b.pdf"))
    app.processEvents()
    win.outline.tree.itemClicked.emit(win.outline.items()[0], 0)
    row, high = t.view.location()
    assert row == 2 and high == pytest.approx(0.5, abs=0.01)
    win.outline.tree.itemClicked.emit(win.outline.items()[1], 0)
    assert t.view.current == 4


def test_new_bookmark_takes_selected_text_and_its_place(win, app, tab, work):
    tab.view.goto(3)
    tab.view.sel = ((3, 0), (3, 0))
    win.cmd["outline.add"].trigger()
    assert _names(win) == ["Smlouva", "Čl. 1", "odst. 1", "Čl. 2", "UNIKAT4", "Přílohy"], "patří mezi stranu 3 a 6"
    assert win.side.currentWidget() is win.outline
    _write(win, app, "Čtvrtá strana")
    assert ("Čtvrtá strana", 4) in [(t, p) for _lv, t, p in _toc(tab.vdoc)] and tab.vdoc.dirty
    tab.vdoc.save_as(str(work / "ven.pdf"))
    again = VDoc.open(str(work / "ven.pdf"))
    mark, row = next((m, r) for m, r in outline.shown(again) if m.title == "Čtvrtá strana")
    assert row == 3 and mark.at[1] == pytest.approx(88, abs=3), "míří na horní okraj označeného slova"


def test_new_bookmark_without_selection_and_escape(win, app, tab):
    tab.view.goto(1, 0.4)
    win.cmd["outline.add"].trigger()
    _write(win, app, "nic", Qt.Key.Key_Escape)
    assert "Strana 2" in _names(win), "Esc nechá navržený název"
    win.outline.tree.itemClicked.emit(win.outline.items()[_names(win).index("Strana 2")], 0)
    row, high = tab.view.location()
    assert row == 1 and high == pytest.approx(0.4, abs=0.01)


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_bookmark_on_a_turned_page_returns_to_the_same_place(win, app, work, turn):
    t = win.open_path(_make(work / "otocena.pdf", None, turn=turn))
    app.processEvents()
    t.view.goto(2, 0.3)
    win.cmd["outline.add"].trigger()
    _write(win, app, "Tady", Qt.Key.Key_Return)
    t.view.goto(0)
    win.outline.tree.itemClicked.emit(win.outline.items()[0], 0)
    row, high = t.view.location()
    assert row == 2 and high == pytest.approx(0.3, abs=0.01)


def test_rename_in_place_and_undo(win, app, tab):
    _pick(win, "Čl. 1")
    win.outline.b_name.click()
    _write(win, app, "Článek první")
    assert _names(win)[1] == "Článek první" == outline.shown(tab.vdoc)[1][0].title
    win.outline.b_name.click()
    _write(win, app, "   ")
    assert _names(win)[1] == "Článek první", "prázdný název se nevezme"
    win.cmd["edit.undo"].trigger()
    app.processEvents()
    assert _names(win) == ORDER and not tab.vdoc.dirty


def test_unfinished_name_is_not_lost(win, app, tab, work):
    """Ctrl+S ani přepnutí na jiný dokument nesmí zahodit název, který ještě nepotvrdil Enter."""
    def half(text):
        app.processEvents()
        win.outline.editor().setText(text)

    win.cmd["outline.add"].trigger()
    half("Rozepsaná")
    win.cmd["edit.find"].trigger()
    assert "Rozepsaná" in [m.title for m, _row in outline.shown(tab.vdoc)]
    app.processEvents()
    _pick(win, "Přílohy")
    win.outline.rename()
    half("Přílohy a dodatky")
    win.open_path(_make(work / "druha.pdf", None))
    assert _names(win) == [] and "Přílohy a dodatky" in [m.title for m, _row in outline.shown(tab.vdoc)]


def test_delete_with_children_says_so_and_comes_back(win, app, tab):
    _pick(win, "Smlouva")
    win.outline.b_del.click()
    assert _names(win) == ["Přílohy"] and "Smazáno i s podřízenými: 4" in win.statusBar().currentMessage()
    win.cmd["edit.undo"].trigger()
    assert _names(win) == ORDER
    win.outline.tree.setFocus()
    _pick(win, "Přílohy")
    QTest.keyClick(win.outline.tree, Qt.Key.Key_Delete)
    assert _names(win) == ORDER[:-1]


@pytest.mark.parametrize("what,to,where,after", [
    ("Přílohy", "Smlouva", "over", [(1, "Přílohy"), (1, "Smlouva"), (2, "Čl. 1"), (3, "odst. 1"), (2, "Čl. 2")]),
    ("Přílohy", "Čl. 1", "under", [(1, "Smlouva"), (2, "Čl. 1"), (3, "odst. 1"), (2, "Přílohy"), (2, "Čl. 2")]),
    ("Přílohy", "Čl. 1", "into", [(1, "Smlouva"), (2, "Čl. 1"), (3, "odst. 1"), (3, "Přílohy"), (2, "Čl. 2")]),
    ("Přílohy", "Čl. 1", "first", [(1, "Smlouva"), (2, "Čl. 1"), (3, "Přílohy"), (3, "odst. 1"), (2, "Čl. 2")]),
    ("Čl. 1", None, "under", [(1, "Smlouva"), (2, "Čl. 2"), (1, "Přílohy"), (1, "Čl. 1"), (2, "odst. 1")]),
])
def test_dragged_bookmark_lands_where_it_was_dropped(win, app, tab, what, to, where, after):
    names = _names(win)
    win.outline.tree.moved.emit(names.index(what), names.index(to) if to else -1, where)
    assert [(lv, t) for lv, t, _p in _toc(tab.vdoc)] == after
    assert win.outline.tree.currentItem().text(0) == what, "přesunutá zůstane vybraná"
    assert "Vrátí ji Ctrl+Z" in win.statusBar().currentMessage()
    win.cmd["edit.undo"].trigger()
    assert _names(win) == ORDER


def test_bookmark_cannot_be_dropped_into_itself(win, app, tab):
    win.outline.tree.moved.emit(0, 1, "into")
    assert _names(win) == ORDER and not tab.vdoc.dirty


def test_branches_stay_as_they_were_after_an_edit(win, app, tab):
    items = win.outline.items()
    items[1].setExpanded(True)
    items[0].setExpanded(True)
    _pick(win, "Přílohy")
    win.outline.b_del.click()
    assert [it.isExpanded() for it in win.outline.items()[:2]] == [True, True]
    win.outline.items()[1].setExpanded(False)
    win.cmd["edit.undo"].trigger()
    assert [it.isExpanded() for it in win.outline.items()[:2]] == [True, False]


def test_menu_moves_and_aims(win, app, tab):
    _pick(win, "Čl. 2")
    menu = win.outline.menu(win.outline.tree.visualItemRect(win.outline.tree.currentItem()).center())
    act = {a.text(): a for a in menu.actions() if a.text()}
    act["Posunout výš"].trigger()
    assert _names(win) == ["Smlouva", "Čl. 2", "Čl. 1", "odst. 1", "Přílohy"]
    act["O úroveň výš"].trigger()
    assert dict((t, lv) for lv, t, _p in _toc(tab.vdoc))["Čl. 2"] == 1
    tab.view.goto(5)
    act["Nastavit cíl na místo, které vidím"].trigger()
    assert (1, "Čl. 2", 6) in _toc(tab.vdoc) and "stranu 6" in win.statusBar().currentMessage()


def test_empty_outline_offers_only_adding(win, app, work):
    win.open_path(_make(work / "prazdna.pdf", None))
    assert win.outline.items() == [] and win.outline.tree.topLevelItemCount() == 1
    assert win.outline.b_add.isEnabled() and not win.outline.b_name.isEnabled() and not win.outline.b_del.isEnabled()
    win.cmd["outline.remove"].trigger()
    assert "klikni na záložku" in win.statusBar().currentMessage()
    win.cmd["outline.add"].trigger()
    assert _names(win) == ["Strana 1"] and win.outline.b_del.isEnabled()


def test_without_document_nothing_can_be_added(win, app):
    assert not win.outline.b_add.isEnabled()
    win.outline.add()
    assert win.outline.items() == []


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_new_bookmark_from_the_organizer_leads_to_the_top_of_a_turned_page(win, app, tab, rot):
    tab.vdoc.rotate([2], rot)
    tab.set_organizer(True)
    tab.grid.select_rows([2])
    win.cmd["outline.add"].trigger()
    _write(win, app, "Naležato")
    m, row = next((m, r) for m, r in outline.shown(tab.vdoc) if m.title == "Naležato")
    assert row == 2 and outline_edit.height(tab.vdoc, m, row) == pytest.approx(0, abs=0.01)
