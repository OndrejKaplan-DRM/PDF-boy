"""Okno na půl obrazovky T460 (768 bodů z 1536): jde zúžit, hledání a příkazy zůstanou vidět a nic nezešedne."""
import pytest
import uihelp
from PySide6.QtWidgets import QPushButton, QToolButton

HALF, FULL = 768, 1536


@pytest.fixture()
def win(app, pdfs, monkeypatch, tmp_path):
    with uihelp.window(monkeypatch, tmp_path, size=(FULL, 793), ui_style="modern") as w:
        w.open_path(pdfs["text"])
        uihelp.settle(w, app)
        yield w
    uihelp.default_look(tmp_path)


def _to(win, app, width):
    win.resize(width, 793)
    uihelp.pump(app, 5)


def _shown(win, cid) -> bool:
    b = win.toolbar.widgetForAction(win.cmd[cid])
    return b is not None and b.isVisible()


def _keys(win) -> list[QPushButton]:
    return [b for b in win.fkeys.findChildren(QPushButton) if b.objectName() == "fkey"]


def test_half_of_the_screen(win, app):
    _to(win, app, HALF)
    assert win.width() == HALF
    assert win.palette_btn.isVisible() and _shown(win, "edit.find")
    for cid in ("file.open", "file.save_over", "file.print", "view.organizer", "tool.read"):
        assert _shown(win, cid) and win.toolbar.widgetForAction(win.cmd[cid]).toolTip()     # ikona bez popisku má nápovědu
    for b in _keys(win):
        assert b.isVisible() and (b.text() == b.full or b.toolTip() == b.full)
        assert b.fontMetrics().horizontalAdvance(b.text()) <= b.width()


def _look(win) -> list:
    out = [b.text() for b in _keys(win)] + [win.palette_btn.text()]
    for a in win.toolbar.actions():
        w = win.toolbar.widgetForAction(a)
        out.append((a.objectName(), a.isVisible(), w.width(), w.toolButtonStyle() if isinstance(w, QToolButton) else None))
    return out


def test_wide_again_brings_everything_back(win, app):
    before = _look(win)
    for width in (1400, 1100, 900, HALF, 1000, FULL):
        _to(win, app, width)
    assert _look(win) == before


@pytest.mark.parametrize("width", [1400, 1100, 950, HALF])
def test_gaps_between_groups_stay_thin(win, app, width):
    _to(win, app, width)
    for a in win.toolbar.actions():
        if a.isSeparator() and win.toolbar.widgetForAction(a).isVisible():
            assert win.toolbar.widgetForAction(a).width() <= 20


def test_search_stays_when_the_menu_button_joins_the_bar(win, app):
    """Bez řádku nabídek přibude na lištu ☰; lišta se musí přeměřit, jinak by hledání zmizelo pod šipkou."""
    need = win.fitter.need[False]
    _to(win, app, need[2] + 4)                                     # tak akorát na druhý stupeň
    assert win.fitter.level == 2
    win.cmd.run("view.menubar")
    uihelp.pump(app, 5)
    assert win.menu_btn.isVisible() and _shown(win, "edit.find") and win.fitter.level > 2


def test_zoom_by_keys_and_menu_still_works_in_a_narrow_window(win, app):
    _to(win, app, HALF)
    before = win.tab().view.zoom
    win.cmd["view.zoom_in"].trigger()
    assert win.tab().view.zoom > before and win.cmd["view.zoom_in"].isVisible()
    assert "%" in win.zoom_box.currentText()
