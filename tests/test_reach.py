"""0.4: nic důležitého není schované (D-035 až D-038). K nabídkám se jde dostat vždy, i se starým nastavením;
zavření s neuloženými změnami nabízí uložit; místní nabídka má ikony a víc voleb; stavový řádek ukáže komentáře
a doby startu a otevření. Bez obrazovky (QT_QPA_PLATFORM=offscreen)."""
import json
import os
import shutil

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from pdfboy.config import VERSION, Config
from pdfboy.core import annots
from pdfboy.ui import chrome, dialogs, menus, style
from pdfboy.ui.mainwin import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def make_win(app, tmp_path, monkeypatch):
    made = []

    def make(folder=None, **settings):
        folder = folder or tmp_path / f"cfg{len(made)}"
        monkeypatch.setenv("PDFBOY_CONFIG", str(folder))
        cfg = Config()
        for k, v in settings.items():
            cfg.set(k.replace("_", ".", 1), v, save=False)
        style.apply(app, cfg)
        w = MainWindow(cfg)
        w.resize(1366, 768)
        w.show()
        made.append(w)
        return w

    yield make
    dialogs.save_hook = None
    dialogs.confirm_hook = lambda title, text: True      # zavření okna se nesmí ptát (jinak test visí)
    for w in made:
        w.close()
    dialogs.confirm_hook = None
    style.apply(app, Config(str(tmp_path / "po")))


def test_settings_from_030_with_everything_hidden_show_bar_menus_and_fkeys(make_win, app, tmp_path):
    folder = tmp_path / "z030"
    folder.mkdir()
    (folder / "nastaveni.json").write_text(json.dumps({"_verze": 3, "ui.style": "modern", "ui.toolbar": False,
                                                       "ui.menubar": False, "ui.fkeys": False, "print.dpi": 150}), encoding="utf-8")
    win = make_win(folder)
    app.processEvents()
    assert win.cfg.migrated and win.cfg.get("print.dpi") == 150
    assert win.toolbar.isVisible() and win.menuBar().isVisible() and win.fkeys.isVisible()
    assert json.loads((folder / "nastaveni.json").read_text(encoding="utf-8"))["_verze"] == VERSION


def test_menus_stay_reachable_whatever_is_switched_off(make_win, app):
    win = make_win(ui_menubar=False, ui_toolbar=False)
    app.processEvents()
    assert win.toolbar.isVisible() and win.menu_btn.isVisible()          # bez řádku nabídek je ☰ v liště, a lišta je vidět
    win.cmd.run("view.toolbar")                                          # pokus lištu schovat, když nabídky nejsou
    assert win.toolbar.isVisible() and win.cfg.get("ui.toolbar") is True
    win.cmd.run("view.menubar")
    app.processEvents()                                                  # lišta přeskládá tlačítka až v další události
    assert win.menuBar().isVisible() and not win.menu_btn.isVisible()
    win.cmd.run("view.toolbar")                                          # s řádkem nabídek lišta schovat jde
    assert not win.toolbar.isVisible() and win.menuBar().isVisible()


def test_toolbar_has_labelled_basics_and_export(make_win, app):
    win = make_win()
    app.processEvents()
    texts = {win.toolbar.widgetForAction(win.cmd[c]).text() for c in ("file.open", "file.save_over", "file.print",
                                                                       "view.organizer", "tool.read")}
    assert texts == {"Otevřít", "Uložit", "Tisk", "Strany", "Přečíst sken"}
    more = [a.objectName() for a in win.read_btn.menu().actions() if a.objectName()]   # šipka u „Přečíst sken“
    assert more == ["tool.read_page", "tool.read_full", "tool.ocr", "tool.ocr_trial", "tool.convert"]
    assert win.cmd.keys_of("tool.read") == "Ctrl+Shift+R" and not win.cmd.keys_of("tool.ocr")
    assert win.undo_btn.text() == "Zpět" and win.redo_btn.text() == "Znovu" and win.export_btn.text() == "Export"
    exported = [a.text().replace("&", "") for a in win.export_btn.menu().actions() if a.text()]
    assert any("obrázky" in t for t in exported) and any("Text" in t for t in exported)
    assert win.cmd.keys_of("file.save_over").split(", ")[0] == "Ctrl+S"
    assert [m.title().replace("&", "") for m in win.menuBar().findChildren(type(win.export_btn.menu())) if m.title()][:1] == ["Soubor"]


def _dirty(win, pdfs, tmp_path):
    src = tmp_path / "doklad.pdf"
    shutil.copy(pdfs["text"], src)
    tab = win.open_path(str(src))
    win.cmd.run("page.rot_r")
    assert tab.vdoc.dirty
    return tab, src


def test_closing_with_changes_offers_save(make_win, app, pdfs, tmp_path):
    win = make_win()
    asked = []
    tab, src = _dirty(win, pdfs, tmp_path)
    before = src.read_bytes()
    dialogs.save_hook = lambda title, text: (asked.append(text), "cancel")[1]
    assert not win.close_tab() and win.tabs.count() == 1 and "doklad.pdf" in asked[0] and "Uložit" in asked[0]
    dialogs.save_hook = lambda title, text: "save"
    assert win.close_tab() and win.tabs.count() == 0
    assert src.read_bytes() != before and os.path.exists(str(src)[:-4] + " (1).pdf")      # záloha je očíslované PDF
    assert pymupdf.open(str(src))[0].rotation == 90
    (tmp_path / "jiny").mkdir()
    tab, src2 = _dirty(win, pdfs, tmp_path / "jiny")
    before = src2.read_bytes()
    dialogs.save_hook = lambda title, text: "discard"
    assert win.close_tab() and src2.read_bytes() == before


def test_second_save_does_not_ask_again(make_win, app, pdfs, tmp_path):
    win = make_win()
    tab, src = _dirty(win, pdfs, tmp_path)
    asked = []
    dialogs.confirm_hook = lambda title, text: (asked.append(title), True)[1]
    win.cmd.run("file.save_over")
    win.cmd.run("page.rot_r")
    win.cmd.run("file.save_over")
    assert asked == ["Uložit do původního souboru"] and pymupdf.open(str(src))[0].rotation == 180
    assert pymupdf.open(str(src)[:-4] + " (1).pdf")[0].rotation == 0          # záloha drží originál, ne první uložení


def test_right_click_menu_has_icons_and_more_choices(make_win, app, pdfs, tmp_path):
    win = make_win()
    tab = win.open_path(str(shutil.copy(pdfs["text"], tmp_path / "t.pdf")))
    plain = [a for a in menus.view_menu(win).actions() if not a.isSeparator()]
    tab.view.select_all() if hasattr(tab.view, "select_all") else win.cmd.run("edit.select_all")
    with_sel = [a for a in menus.view_menu(win).actions() if not a.isSeparator()]
    for acts in (plain, with_sel):
        assert len(acts) >= 14
        assert sum(not a.icon().isNull() for a in acts) >= len(acts) - 2
    names = {a.text().replace("&", "").split("\t")[0] for a in with_sel}
    assert {"Strana", "Zobrazení"} <= names and any("Podtrhnout" in n or "podtrhnout" in n for n in names)


def test_status_bar_shows_comments_and_times(make_win, app, pdfs, tmp_path):
    win = make_win()
    tab = win.open_path(str(shutil.copy(pdfs["text"], tmp_path / "k.pdf")))
    assert "otevření" in win.lbl["time"].text() and not win.lbl["notes"].isVisible()
    annots.note(tab.vdoc, 0, pymupdf.Point(100, 100), "Zkontrolovat")
    chrome.update_status(win)
    assert "1 komentář" in win.lbl["notes"].text()
    win.lbl["notes"].linkActivated.emit("k")
    assert win.dock.isVisible() and win.side.currentWidget() is win.annot_panel
