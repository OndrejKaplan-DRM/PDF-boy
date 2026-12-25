"""Text rozepsaný v poli formuláře se nesmí ztratit, když uživatel napřed neklikne jinam (0.14.2)."""
import os

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_edits import _at, _click
from uihelp import copy_of, settle

from pdfboy.ui import dialogs

TYPED = "Tomas Horak"


@pytest.fixture
def typing(win, app, pdfs, work):
    """(okno, záložka, soubor, rozepsané políčko): formulář s textem napsaným přímo v poli a ničím nepotvrzeným."""
    path = copy_of(pdfs, "formular", work)
    win.open_path(path)
    settle(win, app)
    tab = win.tab()
    spot = next(f for f in tab.view.things(0)[1] if f["type"] == "Text")
    _click(tab.view, _at(tab.view, 0, *((spot["rect"].tl + spot["rect"].br) / 2)))
    ed = tab.view.field_edit
    ed.selectAll()
    QTest.keyClicks(ed, TYPED)
    assert not tab.vdoc.dirty
    return win, tab, path, ed


def _texts(path):
    d = pymupdf.open(path)
    return [w.field_value for w in d[0].widgets() if w.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT]


@pytest.mark.parametrize("how", ["button", "keys"])
def test_save_takes_the_unfinished_field(typing, app, how, monkeypatch):
    win, tab, path, ed = typing
    monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: True)
    if how == "button":
        win.cmd["file.save_over"].trigger()
    else:
        win.activateWindow()
        ed.setFocus()
        app.processEvents()
        QTest.keyClick(ed, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    app.processEvents()
    assert TYPED in _texts(path) and not tab.vdoc.dirty and tab.view.field_edit is None


def test_copy_takes_the_unfinished_field(typing, work, monkeypatch):
    win, _, path, _ = typing
    out = str(work / "kopie.pdf")
    monkeypatch.setattr(dialogs, "path_hook", lambda *a, **k: out)
    win.cmd["file.save_copy"].trigger()
    assert os.path.exists(out) and TYPED in _texts(out) and TYPED not in _texts(path)


@pytest.mark.parametrize("what", ["tab", "window"])
def test_closing_asks_about_the_unfinished_field(typing, monkeypatch, what):
    win, tab, path, _ = typing
    asked = []
    monkeypatch.setattr(dialogs, "save_changes", lambda parent, names: asked.append(names) or "cancel")
    win.close_tab() if what == "tab" else win.close()
    assert asked and win.tab() is tab and tab.vdoc.dirty, "zavření se musí zeptat a po Zrušit nechat všechno, jak bylo"
    assert TYPED in [w.field_value for w in tab.vdoc.load(0).widgets()]


def test_field_stays_in_place_and_keeps_plain_letters(typing, app):
    win, tab, _, ed = typing
    spot = tab.view._field_spot
    tab.view.set_zoom(tab.view.zoom * 1.5)
    app.processEvents()
    assert (ed.geometry().center() - tab.view.on_screen(*spot).center()).manhattanLength() <= 4
    bar = tab.view.verticalScrollBar()
    bar.setValue(bar.value() + 25)
    assert (ed.geometry().center() - tab.view.on_screen(*spot).center()).manhattanLength() <= 4
    both = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
    QTest.keyClick(ed, "@", both)                                  # pravý Alt na české klávesnici
    assert tab.view.field_edit is ed and ed.value().startswith(TYPED)
