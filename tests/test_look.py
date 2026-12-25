"""Vzhled okna (0.3.0): moderní je výchozí, klasický zůstává funkční volbou; pruhy nástrojů a panelů, fixa tažením,
ikony kreslené kódem, převod starého nastavení. Bez obrazovky (QT_QPA_PLATFORM=offscreen)."""
import json

import pymupdf
import pytest
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtTest import QTest

from pdfboy.config import VERSION, Config
from pdfboy.core import annots
from pdfboy.ui import annot_ui, chrome_modern, glyphs, menus, theme
from pdfboy.ui.mainwin import MainWindow
import uihelp
from uihelp import settle


@pytest.fixture()
def make_win(app, tmp_path, monkeypatch):
    made = []

    def make(look: str | None = None, **settings):
        if look:
            settings["ui_style"] = look
        made.append(uihelp.open_window(monkeypatch, tmp_path / f"cfg{len(made)}", size=(1200, 800), **settings))
        return made[-1]

    yield make
    uihelp.close(*made)
    annot_ui.text_hook = None
    uihelp.default_look(tmp_path)


def test_modern_is_default_and_classic_still_works(make_win, app, pdfs, tmp_path):
    assert Config(str(tmp_path / "zadne")).get("ui.style") == "modern"
    for look in ("modern", "classic"):
        win = make_win(look)
        assert theme.name == look and theme.modern() == (look == "modern")
        tab = win.open_path(pdfs["text"])
        settle(win, app)
        img = win.grab().toImage()
        assert len({img.pixel(x, y) for x in range(40, img.width(), 97) for y in range(60, img.height(), 53)}) >= 3, look
        # lišta F2–F10 je od 0.4 zase vidět (D-036, ruší D-024); zkratky fungují i bez ní; jde vypnout
        assert win.fkeys.isVisible() and "F4" in win.cmd.keys_of("view.organizer")
        QTest.keyClick(win, Qt.Key.Key_F4)
        assert tab.organizer()
        QTest.keyClick(win, Qt.Key.Key_F4)
        assert not tab.organizer()
        assert win.fkeys.isVisible() and win.cfg.get("ui.fkeys") is True        # 0.4: F2–F10 vidět (D-036)
        win.cmd.run("view.fkeys")
        assert not win.fkeys.isVisible() and win.cfg.get("ui.fkeys") is False
        win.cmd.run("view.fkeys")
        assert win.fkeys.isVisible()
        assert win.toolbar.isVisible() and win.page_edit.text() == "1" and win.page_total.text().strip() == "/ 12"
        if look == "modern":
            assert win.menuBar().isVisible() and not win.menu_btn.isVisible()   # 0.4: řádek nabídek vidět, ☰ tedy ne (D-035)
            assert len(win.rail_tools) == 6 and len(win.rail_panels) == 5
            assert win.dockWidgetArea(win.dock) == Qt.DockWidgetArea.RightDockWidgetArea and not win.dock.isVisible()
            assert theme.c["accent"] in app.styleSheet()
            win.cmd.run("view.menubar")
            app.processEvents()
            assert not win.menuBar().isVisible() and win.menu_btn.isVisible() and win.cfg.get("ui.menubar") is False
            win.cmd.run("view.menubar")
            assert win.menuBar().isVisible() and win.cfg.get("ui.menubar") is True
        else:
            assert win.menuBar().isVisible() and not win.rail_tools and not win.rail_panels
            assert win.dockWidgetArea(win.dock) == Qt.DockWidgetArea.LeftDockWidgetArea
            assert "#ECE9D8" not in app.styleSheet() and "QTabBar#docs::tab:selected" in app.styleSheet()
            win.cmd.run("view.menubar")                      # v klasickém vzhledu řádek nabídek schovat nejde
            assert win.menuBar().isVisible()
        win.close()


def test_find_bar_is_on_top_in_modern_and_at_bottom_in_classic(make_win, app, pdfs):
    """D-034: lišta hledání a nabídka OCR jsou v moderním vzhledu nahoře pod horní lištou; klasický je má dole."""
    for look, on_top in (("modern", True), ("classic", False)):
        win = make_win(look)
        tab = win.open_path(pdfs["text"])
        settle(win, app)
        win.find_open()
        win.findbar.edit.setText("UNIKAT")
        win.find_start()
        settle(win, app)
        app.processEvents()
        assert win.findbar.isVisible() and tab.search.hits(0), look
        bar_y = win.findbar.mapTo(win, QPoint(0, 0)).y()
        tabs_y = win.tabs.mapTo(win, QPoint(0, 0)).y()
        assert (bar_y < tabs_y) == on_top, (look, bar_y, tabs_y)
        lay = win.centralWidget().layout()
        assert (lay.indexOf(win.findbar) < lay.indexOf(win.split)) == on_top
        assert (lay.indexOf(win.ocr_bar) < lay.indexOf(win.split)) == on_top
        QTest.keyClick(win.findbar.edit, Qt.Key.Key_Escape)
        assert not win.findbar.isVisible()
        win.close()


def test_tool_rail_follows_tab_and_marker_highlights_by_drag(make_win, app, pdfs):
    win = make_win("modern")
    tab = win.open_path(pdfs["text"])
    other = win.open_path(pdfs["druhy"])
    win.tabs.setCurrentWidget(tab)
    settle(win, app)
    rail = win.rail_tools
    assert rail[None].isChecked() and all(a.isEnabled() for a in rail.values())
    rail["marker"].trigger()
    assert tab.tool_name == "marker" and rail["marker"].isChecked() and not rail[None].isChecked()
    view, vp = tab.view, tab.view.viewport()
    words = view.words(0)

    def at(k):
        r = view.page_rect_on_screen(0, pymupdf.Rect(words[k][:4]))
        d = view.devicePixelRatioF()
        return QPoint(round(r.center().x() / d), round(r.center().y() / d))

    QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(3))       # pouhé kliknutí nic nezvýrazní
    assert annots.list_annots(tab.vdoc) == [] and view.sel is None
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(2))
    QTest.mouseMove(vp, at(4))
    QTest.mouseMove(vp, at(7))
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(7))
    notes = annots.list_annots(tab.vdoc)
    assert len(notes) == 1 and notes[0]["type"] == "Ink" and tab.vdoc.dirty and tab.tool_name == "marker"
    # nástroj patří záložce: jiná záložka čte, po návratu je fixa zpět
    win.tabs.setCurrentWidget(other)
    assert rail[None].isChecked() and not rail["marker"].isChecked()
    win.tabs.setCurrentWidget(tab)
    assert rail["marker"].isChecked()
    # klávesa H: bez označení fixu vypne a zapne; s označením zvýrazní výběr a nástroj nemění
    win.cmd.run("annot.highlight")
    assert tab.tool_name is None and rail[None].isChecked()
    view.sel = ((0, 10), (0, 12))
    win.cmd.run("annot.highlight")
    assert tab.tool_name is None and len(annots.list_annots(tab.vdoc)) == 2
    win.cmd.run("annot.highlight")
    assert tab.tool_name == "marker"
    QTest.keyClick(view, Qt.Key.Key_Escape)
    assert tab.tool_name is None and rail[None].isChecked()
    # ostatní nástroje pruhu a organizér
    for name in ("note", "typewriter", "redact"):
        rail[name].trigger()
        assert tab.tool_name == name and rail[name].isChecked()
    win.cmd.run("view.organizer")
    assert tab.organizer() and not any(a.isEnabled() for a in rail.values())
    win.cmd.run("view.organizer")
    assert all(a.isEnabled() for a in rail.values())


def test_panel_rail_opens_and_closes_side_panel(make_win, app, pdfs):
    win = make_win("modern")
    win.open_path(pdfs["text"])
    settle(win, app)
    panels = win.rail_panels
    assert not win.dock.isVisible() and not any(a.isChecked() for a in panels.values())
    panels["side_grid"].trigger()
    app.processEvents()
    assert win.dock.isVisible() and panels["side_grid"].isChecked() and win.dock_title.text() == "Strany"
    assert win.side.tabBar().isHidden() and win.side.currentWidget() is win.side_grid
    panels["outline"].trigger()
    app.processEvents()
    assert win.dock.isVisible() and panels["outline"].isChecked() and not panels["side_grid"].isChecked()
    assert win.dock_title.text() == "Osnova" and win.side.currentWidget() is win.outline
    panels["outline"].trigger()                               # druhý klik na otevřený panel ho zavře
    app.processEvents()
    assert not win.dock.isVisible() and not any(a.isChecked() for a in panels.values())
    win.cmd.run("view.sidebar")                               # F9 dál funguje
    app.processEvents()
    assert win.dock.isVisible() and panels["outline"].isChecked()
    annot_ui.show_panel(win)
    app.processEvents()
    assert panels["annot_panel"].isChecked() and win.dock_title.text() == "Komentáře"


def test_rails_survive_saved_layout(make_win, app, monkeypatch, tmp_path):
    """Uložené rozložení se schovaným pruhem (nebo z klasického vzhledu) nesmí pruhy v moderním vzhledu schovat."""
    win = make_win("modern")
    assert win.contextMenuPolicy() == Qt.ContextMenuPolicy.NoContextMenu
    win.tool_rail.hide()
    win.panel_rail.hide()
    win.save_session()
    folder = win.cfg.folder
    win.close()
    cfg = Config(folder)
    again = MainWindow(cfg)
    again.show()
    assert again.tool_rail.isVisible() and again.panel_rail.isVisible()
    assert again.dockWidgetArea(again.dock) == Qt.DockWidgetArea.RightDockWidgetArea
    again.close()


def test_icons_are_drawn_in_screen_pixels_and_menus_know_their_commands(make_win, app):
    theme.use("modern")
    for name in glyphs.ICONS:
        pm = glyphs.icon(name).pixmap(QSize(20, 20), 1.25, QIcon.Mode.Normal, QIcon.State.Off)
        assert (pm.width(), pm.height()) == (25, 25), name       # ostré při 125 %: kreslí se v pixelech obrazovky
        img = pm.toImage()
        assert any(img.pixelColor(x, y).alpha() > 0 for x in range(25) for y in range(25)), name
    win = make_win("modern")
    used = [g for _n, g, _t, _tip in chrome_modern.TOOLS] + [g for _a, g, _t in chrome_modern.PANELS] + list(chrome_modern.BAR_ICONS.values())
    assert set(used) <= set(glyphs.ICONS)
    ids = [i for it in menus.TASKS if it for i in (it[1] if isinstance(it, tuple) else [it]) if i]
    assert ids and all(i in win.cmd.actions for i in ids + list(chrome_modern.BAR_ICONS))
    assert all(hasattr(win, attr) for attr, _g, _t in chrome_modern.PANELS)
    menu = win.menu_btn.menu()
    assert [a.text() for a in menu.actions()] == [t.replace("&", "") for t, _items in menus.MENUS]


def test_old_settings_move_to_modern_once(tmp_path):
    folder = tmp_path / "stare"
    folder.mkdir()
    (folder / "nastaveni.json").write_text(json.dumps({"ui.style": "classic", "ui.fkeys": False, "ui.sidebar": True, "print.dpi": 150}), encoding="utf-8")
    cfg = Config(str(folder))
    assert cfg.migrated and cfg.get("ui.style") == "modern" and cfg.get("ui.fkeys") is True and cfg.get("ui.sidebar") is False
    assert cfg.get("print.dpi") == 150                                   # ostatní volby zůstávají
    assert json.loads((folder / "nastaveni.json").read_text(encoding="utf-8"))["_verze"] == VERSION
    cfg.set("ui.style", "classic")                                       # vlastní volba po převodu už platí napořád
    again = Config(str(folder))
    assert not again.migrated and again.get("ui.style") == "classic"
    assert not Config(str(tmp_path / "nove")).migrated


def test_welcome_sheet_lists_recent_files(make_win, app, pdfs):
    win = make_win("modern")
    assert win.pages.currentWidget() is win.welcome_page and win.welcome.count() == 0 and not win.welcome_empty.isHidden()
    win.open_path(pdfs["text"])
    settle(win, app)
    win.close_tab(0, force=True)
    assert win.pages.currentWidget() is win.welcome_page and win.welcome.count() == 1 and win.welcome_empty.isHidden()
    item = win.welcome.item(0)
    assert item.data(Qt.ItemDataRole.UserRole) == pdfs["text"]
    win.welcome.itemClicked.emit(item)
    assert win.tab() is not None and win.tab().path == pdfs["text"]


def test_unsigned_signature_field_has_no_orange_label(make_win, app, pdfs, tmp_path):
    """Štítek „SIGN“ kreslí u nepodepsaného pole sám MuPDF; v dokumentu není a nesmí být v okně, exportu ani po něm v souboru."""
    import pymupdf
    from PySide6.QtGui import QImage

    from pdfboy.core import look, tools
    from pdfboy.core.vdoc import VDoc

    def orange(samples) -> int:
        return sum(1 for k in range(0, len(samples) - 2, 3) if samples[k] > 200 and 90 < samples[k + 1] < 200 and samples[k + 2] < 90)
    v = VDoc.open(pdfs["formular"])
    page = v.load(0)
    flags = {x: v.sources[0].doc.xref_get_key(x, "F") for x, *_ in page.annot_xrefs()}
    assert orange(page.get_pixmap(alpha=False).samples) > 10, "bez opravy tam štítek je (jinak zkouška nic neměří)"
    with look.plain(page):
        assert orange(page.get_pixmap(alpha=False).samples) == 0
    assert flags == {x: v.sources[0].doc.xref_get_key(x, "F") for x, *_ in v.load(0).annot_xrefs()}
    (png,) = tools.export_images(v, [0], str(tmp_path), "strana")
    assert orange(pymupdf.Pixmap(png).samples) == 0
    win = make_win()
    win.open_path(pdfs["formular"])
    settle(win, app)
    img = win.tab().view.grab().toImage().convertToFormat(QImage.Format.Format_RGB888)
    rows = [bytes(img.constScanLine(y))[:img.width() * 3] for y in range(img.height())]
    assert sum(orange(r) for r in rows) == 0


def test_the_sign_label_is_not_text_of_the_page(pdfs):
    """Štítek „SIGN“ se nesmí najít, zkopírovat ani převést. Mizel po první úpravě strany, a oprava textu ji proto napoprvé odmítla (D-133)."""
    import pymupdf

    from pdfboy.core import retype, search, textfix
    from pdfboy.core.vdoc import VDoc
    v = VDoc.open(pdfs["formular"])
    page, doc = v.load(0), v.sources[0].doc
    kept = [doc.xref_object(x) for x, *_ in page.annot_xrefs()]
    words = textfix.words(page)
    assert words and not [w for w in words if "SIGN" in w[4]] and not search.find_on_page(page, "sign")
    assert "SIGN" not in textfix.text(page)
    assert [doc.xref_object(x) for x, *_ in v.load(0).annot_xrefs()] == kept, "čtení textu nesmí na poli nic nechat"
    first = next(w for w in words if w[4].isalpha() and len(w[4]) > 3)
    found = retype.text_at(v, 0, [pymupdf.Rect(first[:4])])
    retype.replace_text(v, found, found["text"].replace(first[4], first[4][:-1]))
    assert v.can_undo and first[4] not in textfix.text(v.load(0)).split()
