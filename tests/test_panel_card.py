"""Boční panel se příště otevře tak, jak zůstal: stejná karta, a když byl zavřený, zůstane zavřený."""
import json

import pymupdf
import pytest
import uihelp

from pdfboy.core import annots
from pdfboy.core.vdoc import VDoc


@pytest.fixture()
def again(app, monkeypatch, tmp_path):
    """Okno, které se dá zavřít a otevřít znovu se stejným nastavením."""
    opened = []

    def make(style="modern"):
        if opened:
            opened.pop().close()
        w = uihelp.open_window(monkeypatch, tmp_path / "cfg", size=(1300, 800), ui_style=style)
        opened.append(w)
        uihelp.pump(app, 5)
        return w
    yield make
    uihelp.close(*opened)
    uihelp.default_look(tmp_path)


@pytest.mark.parametrize("attr", ["side_grid", "outline", "folder", "annot_panel"])
def test_panel_opens_on_the_same_card(again, app, attr):
    win = again()
    win.rail_panels["side_grid" if attr != "side_grid" else "outline"].trigger()
    win.rail_panels[attr].trigger()
    win = again()
    assert win.dock.isVisible() and win.side.currentWidget() is getattr(win, attr)
    assert [a for a, act in win.rail_panels.items() if act.isChecked()] == [attr] and win.dock_title.text() == win.rail_panels[attr].text()


def test_closed_panel_stays_closed_and_f9_brings_the_last_card(again, app):
    win = again()
    win.rail_panels["outline"].trigger()
    win.dock.hide()
    uihelp.pump(app, 3)
    win = again()
    assert not win.dock.isVisible() and not any(a.isChecked() for a in win.rail_panels.values())
    win.cmd.run("view.sidebar")
    assert win.dock.isVisible() and win.side.currentWidget() is win.outline


def test_search_results_are_not_remembered(again, app):
    win = again()
    win.rail_panels["folder"].trigger()
    win.side.setCurrentWidget(win.results)
    win = again()
    assert win.side.currentWidget() is win.folder


@pytest.mark.parametrize("value", ["nesmysl", ["osnova"], None, 3])
def test_damaged_state_opens_the_pages(again, app, tmp_path, value):
    again().close()
    path = next(p for p in (tmp_path / "cfg").glob("*.json") if "geometry" in p.read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8")) | {"panel": value}
    path.write_text(json.dumps(data), encoding="utf-8")
    win = again()
    assert win.side.currentWidget() is win.side_grid


def test_comments_are_listed_right_after_the_start(again, app, pdfs, tmp_path):
    """Panel otevřený na komentářích se naplní, jakmile se otevře dokument."""
    v = VDoc.open(pdfs["text"])
    annots.note(v, 0, pymupdf.Point(60, 60), "Zkontrolovat částku")
    path = str(tmp_path / "s_komentarem.pdf")
    v.save_as(path)
    v.close()
    win = again()
    win.rail_panels["annot_panel"].trigger()
    win = again()
    win.open_path(path)
    uihelp.settle(win, app)
    assert win.annot_panel.isVisible() and "Zkontrolovat částku" in win.annot_panel.list.item(0).text()
