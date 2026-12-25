"""Skrytí jednotlivých výchozích tlačítek: zmizí jen z lišty, vrátí se na své místo a přežijí nové spuštění i úzké okno."""
import pytest
import uihelp
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton

from pdfboy.ui import mybar, ops_pages
from pdfboy.ui.commands import Palette


@pytest.fixture(params=["modern", "classic"])
def win2(request, app, tmp_path, monkeypatch):
    w = uihelp.open_window(monkeypatch, tmp_path / "cfg", size=(1536, 800), ui_style=request.param)
    yield w
    uihelp.close(w)
    uihelp.default_look(tmp_path)


def row(win) -> list[str]:
    """Co je na horní liště vidět, čáry jako „|“."""
    return ["|" if a.isSeparator() else a.objectName() for a in win.toolbar.actions() if a.isVisible() and (a.objectName() or a.isSeparator())]


def click(menu, start: str):
    next(a for a in menu.actions() if a.text().startswith(start)).trigger()


def at(win, key: str):
    return next(a for bar, line in win.bar_rows for a in line if a.objectName() == key)


def widen(win, app):
    """Okno tak široké, aby se lišta vešla celá i s popisky; jak široké písmo je, záleží na počítači. Rezerva je na počet stran,
    který je v otevřeném dokumentu delší než při měření."""
    win.resize(1536, 800)
    uihelp.settle(win, app)
    win.resize(win.width() - win.toolbar.width() + win.fitter.need[False][0] + 80, 800)
    uihelp.settle(win, app)
    assert win.fitter.level == 0


def tidy(line: list[str]) -> bool:
    return "||" not in "".join(x if x == "|" else "x" for x in line) and line[0] != "|" != line[-1]


def test_every_default_button_can_go_and_come_back(win2, app, pdfs):
    win = win2
    win.open_path(pdfs["text"])
    app.processEvents()
    before, names = row(win), list(mybar.defaults(win))
    assert len(names) >= 15 and "tool.palette" not in names and all(mybar.defaults(win).values())
    for key in names:
        mybar.show(win, key, False)
        assert key not in row(win) and tidy(row(win)), key
        if key in win.cmd.actions:
            assert win.cmd[key].isVisible(), "z nabídek zmizet nesmí"
        mybar.show(win, key, True)
        assert row(win) == before, key
    for key in names:                                              # všechna naráz a zpátky jedním klikem
        mybar.show(win, key, False)
    assert not [x for x in row(win) if x != "|" and x != "tool.palette"]
    click(mybar.menu(win), "Vrátit všechna")
    assert row(win) == before and mybar.hidden(win) == [] and all(at(win, k).isVisible() for k in names)


def test_right_click_hides_and_function_stays(win2, app, pdfs, monkeypatch):
    win = win2
    win.open_path(pdfs["text"])
    menu = mybar.menu(win, win.cmd["file.open"])
    assert menu.actions()[0].text() == "Skrýt „Otevřít“"
    menu.actions()[0].trigger()
    assert "file.open" not in row(win) and "pravým tlačítkem" in win.statusBar().currentMessage()
    ran = []
    monkeypatch.setattr(win.cmd, "run", lambda cid: ran.append(cid))
    assert win.cmd["file.open"].isEnabled() and win.cmd["file.open"].shortcuts()
    rest = next(a.menu() for a in mybar.menu(win).actions() if a.text() == "Výchozí tlačítka")
    shown = {a.text(): a.isChecked() for a in rest.actions()}
    assert shown.pop("Otevřít") is False and all(shown.values()) and "Číslo strany" in shown
    click(rest, "Otevřít")
    assert "file.open" in row(win)


def test_names_are_what_the_button_says(win2):
    """Dvě tlačítka se v seznamu nesmí jmenovat stejně a ikona bez popisku má celý název příkazu."""
    names = mybar.defaults(win2)
    assert len(set(names.values())) == len(names)
    modern = hasattr(win2, "tool_rail")
    assert names["view.fit_width"] == ("Na šířku okna" if modern else "Šířka") and names["view.organizer"] == ("Strany" if modern else "Organizér")


def test_command_list_and_menu_cannot_be_hidden(win):
    """Tudy se najde každá funkce: bez nich by člověk, který si skryje moc, zůstal bez cesty."""
    keys = mybar.defaults(win)
    for act in (win.menu_btn_act, *(a for a in win.toolbar.actions() if win.toolbar.widgetForAction(a) is win.palette_btn), win.tool_rail.actions()[-1]):
        assert act.objectName() not in keys
        assert not any(a.text().startswith("Skrýt") for a in mybar.menu(win, act).actions())


def test_returned_button_looks_and_works_like_before(win, app, pdfs):
    win.open_path(pdfs["text"])
    widen(win, app)
    more = [a.objectName() for a in win.read_btn.menu().actions()]
    for key in ("tool.read", "file.print"):
        mybar.show(win, key, False)
        app.processEvents()
        mybar.show(win, key, True)
        b = win.toolbar.widgetForAction(win.cmd[key])
        assert b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon and b.text()
    assert win.read_btn is win.toolbar.widgetForAction(win.cmd["tool.read"])
    assert [a.objectName() for a in win.read_btn.menu().actions()] == more
    assert win.read_btn.popupMode() == QToolButton.ToolButtonPopupMode.MenuButtonPopup


def test_hidden_buttons_survive_restart_and_damaged_settings(app, tmp_path, monkeypatch):
    w = uihelp.open_window(monkeypatch, tmp_path / "cfg")
    for key in ("file.print", "bar.export", "rail.marker"):
        mybar.show(w, key, False)
    uihelp.close(w)
    w = uihelp.open_window(monkeypatch, tmp_path / "cfg")
    assert mybar.hidden(w) == ["file.print", "bar.export", "rail.marker"]
    assert not {"file.print", "bar.export"} & set(row(w)) and not w.rail_tools["marker"].isVisible() and tidy(row(w))
    for junk in ("text", None, 5, {"a": 1}, ["neexistuje", 7]):
        w.cfg.state["buttons_off"] = junk
        mybar._arrange(w)
        assert mybar.hidden(w) == [] and "file.print" in row(w) and w.rail_tools["marker"].isVisible()
    w.cfg.state["buttons_off"] = []
    uihelp.close(w)


def test_narrow_window_keeps_hidden_buttons_hidden(win, app, pdfs):
    """V úzkém okně lišta sama ubírá a vrací tlačítka zvětšení; skryté se tím nesmí vrátit a pořadí se nesmí změnit."""
    win.open_path(pdfs["text"])
    widen(win, app)
    full, wide = row(win), win.width()
    mybar.show(win, "view.zoom_in", False)
    mybar.show(win, "view.fit_width", False)
    less = [x for x in full if x not in ("view.zoom_in", "view.fit_width")]
    assert row(win) == less
    for width in (760, wide, 700, 1100, wide):
        win.resize(width, 700)
        uihelp.settle(win, app)
        assert "view.zoom_in" not in row(win) and "edit.find" in row(win)
    assert row(win) == less and win.fitter.level == 0
    win.resize(760, 700)
    uihelp.settle(win, app)
    mybar.show(win, "view.zoom_in", True)                          # vrátit jde i v úzkém okně
    mybar.show(win, "view.fit_width", True)
    widen(win, app)
    assert row(win) == full


@pytest.mark.parametrize("width", [760, 900])
def test_labels_come_back_after_a_change_in_a_narrow_window(win, app, pdfs, width):
    """Tlačítka se skryjí nebo vrátí v okně na půl obrazovky a okno se zase roztáhne: popisky jsou zpátky. Do 0.19.2 se ztratily až do
    nového spuštění, protože lišta se změřila uprostřed změny, už zkrácená."""
    win.open_path(pdfs["text"])
    widen(win, app)
    wide, full = win.width(), row(win)

    def labels():
        pairs = ((x, win.toolbar.widgetForAction(x)) for x in win.toolbar.actions() if x.isVisible())
        return [x.objectName() for x, b in pairs if isinstance(b, QToolButton) and b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon]

    said = labels()
    assert len(said) >= 8
    for keys in (["file.print"], ["bar.export", "view.zoom_in"], list(mybar.defaults(win))):
        for gone, change in ((keys, lambda k=keys: [mybar.show(win, x, False) for x in k]), ([], lambda: mybar._hide(win, []))):
            win.resize(width, 700)
            uihelp.settle(win, app)
            change()
            win.resize(wide, 700)
            uihelp.settle(win, app)
            assert labels() == [x for x in said if x not in gone]
            assert [x for x in row(win) if x != "|"] == [x for x in full if x != "|" and x not in gone] and (gone or row(win) == full)


def test_returned_undo_stays_grey_when_there_is_nothing_to_undo(win2, app, pdfs):
    win2.open_path(pdfs["text"])
    app.processEvents()
    for usable in (False, True):
        assert win2.undo_btn.isEnabled() == usable
        for key in ("bar.undo", "bar.redo"):
            mybar.show(win2, key, False)
            mybar.show(win2, key, True)
        assert win2.undo_btn.isEnabled() == usable and not win2.redo_btn.isEnabled()
        ops_pages.rotate(win2, 90)


def test_hidden_button_makes_room_for_labels(win, app, pdfs):
    win.open_path(pdfs["text"])
    widen(win, app)
    need = win.fitter.need[False][0]
    mybar.show(win, "file.explorer", False)
    uihelp.settle(win, app)
    assert win.fitter.need[False][0] < need - 20


def test_adding_a_hidden_default_brings_it_back(win):
    mybar.show(win, "file.print", False)
    assert mybar.pin(win, "file.print") and mybar.chosen(win) == [] and "file.print" in row(win)


@pytest.mark.parametrize("text", ["skrýt tlačítko", "vrátit tlačítko", "přizpůsobit"])
def test_found_by_words(win, text):
    pal = Palette(win.cmd, win)
    pal.refill(text)
    assert any(pal.list.item(i).data(Qt.ItemDataRole.UserRole) == "view.bar_buttons" for i in range(3) if pal.list.item(i))
