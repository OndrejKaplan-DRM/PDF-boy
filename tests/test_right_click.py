"""Místní nabídka patří věci pod pravým klikem, ne té, která byla vybraná dřív, a po zavření nabídky to místo přestává platit."""
import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from uihelp import settle

from pdfboy.core import annots
from pdfboy.ui import annot_ui, edit_ui, fix_ui, menus

A, B, C = "Vybraná poznámka", "Poznámka pod pravým klikem", "Zvýrazněná věta"


@pytest.fixture()
def shown(win, app, work, monkeypatch):
    """Dokument s poznámkami A a B a se zvýrazněním C na první straně; (okno, záložka, pravý klik)."""
    d = pymupdf.open()
    for n in range(3):
        d.new_page().insert_text((72, 400), f"Text na strane {n + 1}", fontname="helv", fontsize=14)
    d.save(str(work / "a.pdf"))
    tab = win.open_path(str(work / "a.pdf"))
    annots.note(tab.vdoc, 0, pymupdf.Point(100, 100), A)
    annots.note(tab.vdoc, 0, pymupdf.Point(300, 100), B)
    annots.markup(tab.vdoc, 0, [pymupdf.Rect(72, 388, 200, 404)], "highlight", annots.COLORS["žlutá"], C)
    annot_ui._after_edit(win, tab)
    settle(win, app)
    offered, choice, real = [], [], menus.view_menu

    class Menu:
        """Nabídka, která se neotevře: zapíše, co nabízí, a rovnou spustí zvolený příkaz."""
        def __init__(self, w):
            self.menu = real(w)

        def exec(self, _pos):
            offered[:] = [a.objectName() for a in self.menu.actions()]
            for a in self.menu.actions():
                if choice and a.objectName() == choice[0]:
                    a.trigger()
    monkeypatch.setattr(menus, "view_menu", Menu)

    def right(pos, cid="", reason=QContextMenuEvent.Reason.Mouse):
        choice[:] = [cid] if cid else []
        view = tab.view.viewport()
        app.sendEvent(view, QContextMenuEvent(reason, pos, view.mapToGlobal(pos)))
        return list(offered)
    return win, tab, right


def _at(tab, text) -> QPoint:
    n = next(n for n in annots.list_annots(tab.vdoc) if n["text"] == text)
    return tab.view.on_screen(n["row"], n["rect"]).center()


def _pick(tab, text):
    QTest.mouseClick(tab.view.viewport(), Qt.MouseButton.LeftButton, pos=_at(tab, text))
    assert _picked(tab) == text


def _picked(tab):
    p = tab.view.picked
    return annots.annot(tab.vdoc, p["row"], p["xref"])["text"] if p else None


def _state(tab):
    return {n["text"]: n["done"] for n in annots.list_annots(tab.vdoc)}


@pytest.mark.parametrize("under", [B, C])
@pytest.mark.parametrize("cid", ["annot.edit", "annot.done", "annot.delete"])
def test_menu_changes_the_note_under_it_not_the_selected_one(shown, monkeypatch, cid, under):
    win, tab, right = shown
    monkeypatch.setattr(annot_ui, "_ask_text", lambda *a: "Přepsáno")
    _pick(tab, A)
    assert cid in right(_at(tab, under), cid)
    other = {B, C} - {under}
    assert _state(tab) == {A: False, other.pop(): False, **{"annot.edit": {"Přepsáno": False}, "annot.done": {under: True}, "annot.delete": {}}[cid]}


def test_right_click_shows_which_note_the_menu_is_about(shown):
    win, tab, right = shown
    _pick(tab, A)
    right(_at(tab, B))
    assert _picked(tab) == B
    assert "annot.edit" in right(_at(tab, C)) and _picked(tab) is None, "zvýraznění rámeček nemá, na předchozí poznámce ale nezůstane"
    _pick(tab, A)
    assert "annot.edit" not in right(QPoint(3, 3)) and _picked(tab) is None


def test_menu_key_belongs_to_the_selected_note(shown):
    win, tab, right = shown
    _pick(tab, A)
    right(_at(tab, B), "annot.delete", QContextMenuEvent.Reason.Keyboard)
    assert set(_state(tab)) == {B, C}


def test_place_of_the_click_is_forgotten_when_the_menu_closes(shown, app):
    """Dřív smazal příkaz z F10 poznámku, která se po posunu strany dostala na místo dávného pravého kliku."""
    win, tab, right = shown
    at = _at(tab, C)
    right(at)
    annots.note(tab.vdoc, 2, pymupdf.Point(127, 388), "Na straně 3")
    tab.refresh()
    tab.view.goto(2)
    settle(win, app)
    bar = tab.view.verticalScrollBar()
    bar.setValue(bar.value() + _at(tab, "Na straně 3").y() - at.y())
    for cid in ("annot.delete", "annot.done", "link.remove"):
        win.cmd.run(cid)
    assert _state(tab) == {A: False, B: False, C: False, "Na straně 3": False}
    assert "klikni" in win.statusBar().currentMessage().lower()


def test_marked_text_keeps_its_own_menu(shown):
    win, tab, right = shown
    tab.view.sel = ((0, 0), (0, 2))
    assert right(_at(tab, B))[0] == "edit.copy" and tab.view.sel_range() and tab.view.picked is None


def test_message_says_what_was_deleted_and_where(shown):
    win, tab, right = shown
    _pick(tab, B)
    tab.view.goto(2)
    QTest.keyClick(tab.view, Qt.Key.Key_Delete)
    assert set(_state(tab)) == {A, C} and win.statusBar().currentMessage().startswith("Smazáno: komentář na straně 1.")
    win.cmd.run("edit.undo")
    assert set(_state(tab)) == {A, B, C}


def test_failed_delete_does_not_claim_success(shown, monkeypatch):
    win, tab, right = shown
    told = []
    monkeypatch.setattr(edit_ui.dialogs, "error", lambda _w, title, text: told.append(title))
    monkeypatch.setattr(annots, "delete_annot", lambda *a: 1 / 0)
    win.statusBar().clearMessage()
    right(_at(tab, B), "annot.delete")
    assert told == ["Poznámku nejde smazat"] and "Smazáno" not in win.statusBar().currentMessage()


def test_fix_text_here_from_elsewhere_lets_the_user_click_the_text(shown, monkeypatch):
    win, tab, right = shown
    asked = []
    monkeypatch.setattr(fix_ui, "_ask", lambda _w, _t, options, pick, _text: (pick, asked.append(options[0]["text"])))
    right(tab.view.on_screen(0, pymupdf.Rect(80, 390, 90, 400)).center(), "edit.fix_here")
    assert asked == ["Text na strane 1"] and tab.tool_name is None
    win.cmd.run("edit.fix_here")
    assert len(asked) == 1 and tab.tool_name == "fix"


def test_read_only_half_is_not_selected_by_a_right_click(shown):
    win, tab, right = shown
    tab.view.readonly = True
    right(_at(tab, B))
    assert tab.view.picked is None
