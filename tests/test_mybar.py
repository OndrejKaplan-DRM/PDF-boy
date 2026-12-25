"""Vlastní tlačítka na horní liště: připnout, spustit, přesunout, odebrat, přežít nové spuštění i poškozené nastavení."""
import pytest
import uihelp
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton

from pdfboy.ui import mybar
from pdfboy.ui.commands import Palette


def _texts(menu):
    return [a.text() for a in menu.actions() if a.text()]


def _click(menu, start):
    next(a for a in menu.actions() if a.text().startswith(start)).trigger()


def _mine(win, cid):
    return next(a for a in win.bar_mine if a.objectName() == cid)


@pytest.fixture(params=["modern", "classic"])
def bar(request, app, tmp_path, monkeypatch):
    """(okno, lišta s vlastními tlačítky) v obou vzhledech."""
    w = uihelp.open_window(monkeypatch, tmp_path / "cfg", size=(1536, 800), ui_style=request.param)
    yield w, (w.tool_rail if request.param == "modern" else w.toolbar)
    uihelp.close(w)
    uihelp.default_look(tmp_path)


def test_pin_run_move_and_remove(bar, app, pdfs):
    win, strip = bar
    tab = win.open_path(pdfs["text"])
    app.processEvents()
    before, top = strip.actions(), win.toolbar.actions()
    assert mybar.pin(win, "page.duplicate") and mybar.pin(win, "file.merge") and mybar.pin(win, "page.watermark")
    app.processEvents()
    if strip is not win.toolbar:
        assert win.toolbar.actions() == top, "horní lišta se nesmí hnout"
        assert all(strip.widgetForAction(a).isVisible() for a in win.bar_mine), "tlačítko musí být vidět, ne schované pod šipkou"
        assert [a for a in strip.actions() if a not in win.bar_mine] == before
    assert all(not a.icon().isNull() and a.toolTip().endswith("odebereš.") for a in win.bar_mine[1:])
    n = tab.vdoc.page_count
    strip.widgetForAction(_mine(win, "page.duplicate")).click()
    assert tab.vdoc.page_count == n + 1
    assert not mybar.pin(win, "page.duplicate"), "dvakrát totéž tlačítko ne"
    assert not mybar.pin(win, "file.open"), "tlačítko, které na liště je od výroby"
    m = mybar.menu(win, _mine(win, "file.merge"))
    assert _texts(m)[0].startswith("Odebrat „Sloučit soubory") and all(a.isEnabled() for a in m.actions()[:3])
    _click(m, "Posunout nahoru" if strip is not win.toolbar else "Posunout doleva")
    assert mybar.chosen(win) == ["file.merge", "page.duplicate", "page.watermark"] == [a.objectName() for a in win.bar_mine[1:]]
    assert not mybar.menu(win, _mine(win, "file.merge")).actions()[1].isEnabled(), "první už výš nejde"
    _click(mybar.menu(win, _mine(win, "file.merge")), "Odebrat „")
    assert mybar.chosen(win) == ["page.duplicate", "page.watermark"] and win.cmd["file.merge"].isVisible()
    win.close_tab()
    assert not _mine(win, "page.duplicate").isEnabled(), "bez dokumentu je tlačítko šedé jako v nabídce"
    _click(mybar.menu(win), "Odebrat všechna")
    assert strip.actions() == before


def test_checkable_command_stays_in_step(win, app, pdfs):
    win.open_path(pdfs["text"])
    mybar.pin(win, "view.facing")
    b = _mine(win, "view.facing")
    b.trigger()
    assert b.isChecked() and win.cmd["view.facing"].isChecked()
    win.cmd.run("view.facing")
    assert not b.isChecked() and not win.cmd["view.facing"].isChecked()


def test_buttons_survive_restart_and_damaged_settings(app, tmp_path, monkeypatch):
    w = uihelp.open_window(monkeypatch, tmp_path / "cfg")
    assert mybar.pin(w, "tool.shrink") and mybar.pin(w, "page.watermark")
    uihelp.close(w)
    w = uihelp.open_window(monkeypatch, tmp_path / "cfg")
    mine = ["tool.shrink", "page.watermark"]
    assert mybar.chosen(w) == mine == [a.objectName() for a in w.bar_mine[1:]], "po novém spuštění jsou tlačítka zpátky"
    w.cfg.state["buttons"] = ["neexistuje", *mine, "file.open", 7]
    mybar.fill(w)
    assert mybar.chosen(w) == mine
    for junk in ("text", None, 5, {"a": 1}):
        w.cfg.state["buttons"] = junk
        mybar.fill(w)
        assert mybar.chosen(w) == [] == w.bar_mine
    w.cfg.state["buttons"] = [c for c in w.cmd.actions if c not in w.bar_fixed]
    mybar.fill(w)
    assert len(mybar.chosen(w)) == mybar.MAX and not mybar.pin(w, "help.about")
    w.cfg.state["buttons"] = []
    uihelp.close(w)


def test_every_button_has_a_readable_name(win):
    for cid, act in win.cmd.actions.items():
        name = mybar._label(act.text())
        assert 2 <= len(name) <= mybar.SHORT + 1 and "&" not in name, cid


def test_pick_from_palette_without_document(win, monkeypatch):
    """Vybrat na lištu jde i příkaz, který bez otevřeného PDF spustit nejde; nic se při tom nespustí."""
    def choose(pal):
        pal.edit.setText("otočit")
        item = pal.list.currentItem()
        assert item.flags() & Qt.ItemFlag.ItemIsEnabled and "teď nejde" not in item.text()
        pal.accept_current()
        return True
    monkeypatch.setattr(Palette, "exec", choose)
    win.cmd.run("view.my_buttons")
    assert mybar.chosen(win) and mybar.chosen(win)[0].startswith("page.rot")


@pytest.mark.parametrize("text", ["přizpůsobit lištu", "připnout", "vlastní tlačítka"])
def test_found_by_words(win, text):
    pal = Palette(win.cmd, win)
    pal.refill(text)
    assert any(pal.list.item(i).data(Qt.ItemDataRole.UserRole) == "view.my_buttons" for i in range(3) if pal.list.item(i))


def test_arrow_to_hidden_buttons_is_visible(bar, app):
    """Do užšího okna se horní lišta nevejde. Šipka na jejím konci musí být vidět, jinak tlačítka vypadají jako ztracená."""
    win, _ = bar
    for k in range(5):                                             # samotná moderní lišta se vejde i na půl obrazovky
        win.toolbar.addAction(f"Tlačítko navíc {k}")
    win.resize(690, 600)
    uihelp.settle(win, app)
    more = win.toolbar.findChild(QToolButton, "qt_toolbar_ext_button")
    assert more.isVisible() and more.toolTip()
    shot = more.grab().toImage()
    paper = shot.pixelColor(shot.width() // 2, 4).lightness()
    dark = sum(abs(shot.pixelColor(x, y).lightness() - paper) > 60 for x in range(shot.width()) for y in range(shot.height()))
    assert dark >= 8, f"šipka má jen {dark} viditelných bodů"
