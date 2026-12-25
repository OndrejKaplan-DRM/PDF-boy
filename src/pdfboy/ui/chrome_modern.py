"""Moderní vzhled okna (výchozí od 0.3.0): řádek nabídek, horní lišta s popisky u nejčastějších příkazů, vlevo pruh
šesti nástrojů na stránku, vpravo pruh panelů, dole F2–F10 (0.4: nic důležitého není schované, D-035).
Příkazy a zkratky zůstávají v menus.py; tady se jen rozmísťují. Klasický vzhled staví chrome.py."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QIntValidator
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSizePolicy,
                               QTabBar, QToolBar, QToolButton, QWidget)

from . import annot_ui, glyphs, history_ui, menus, mybar, narrow, ocr_ui

ICON = QSize(20, 20)
RAIL_ICON = QSize(22, 22)
# ikony příkazů: v liště, v nabídkách i v místní nabídce (pravé tlačítko)
BAR_ICONS = {"file.open": "open", "file.explorer": "explorer", "file.save_over": "save", "file.save_copy": "save", "file.print": "print", "file.info": "info",
             "file.export_images": "image", "file.export_text": "export", "file.merge": "page_add", "file.close": "close",
             "edit.undo": "undo", "edit.redo": "redo", "edit.copy": "copy", "edit.select_all": "select", "edit.find": "search",
             "edit.copy_page_image": "image", "edit.settings": "settings", "edit.keys": "settings",
             "go.prev": "up", "go.next": "down", "view.zoom_out": "minus", "view.zoom_in": "plus",
             "view.fit_width": "fit_width", "view.fit_page": "fit_page", "view.organizer": "grid", "view.sidebar": "pages",
             "page.rot_r": "rotate_r", "page.rot_l": "rotate_l", "page.delete": "trash", "page.extract": "export",
             "page.duplicate": "copy", "page.insert": "page_add",
             "annot.highlight": "marker", "annot.note": "note", "annot.typewriter": "text", "annot.image": "sign",
             "annot.edit": "text", "annot.done": "check", "annot.delete": "trash", "annot.comment_sel": "comments", "annot.underline": "underline", "annot.strike": "strike",
             "annot.panel": "comments", "outline.add": "outline", "outline.remove": "trash", "form.fill": "text",
             "link.add": "link", "link.open": "link", "link.copy": "copy", "link.edit": "text", "link.remove": "trash", "file.attachments": "attach",
             "redact.selection": "redact", "redact.area": "redact",
             "redact.hits": "redact", "edit.fix_text": "text", "edit.fix_here": "text", "annot.stamp": "sign",
             "tool.read": "ocr", "tool.read_page": "ocr", "tool.read_full": "ocr",
             "tool.ocr": "ocr", "tool.ocr_trial": "ocr", "tool.convert": "export", "tool.palette": "search", "tool.password": "lock", "tool.unlock": "lock",
             "help.about": "info", "help.keys": "help"}
# v liště s popiskem (nejčastější příkazy jsou hned vidět, ne jen ikona s nápovědou): příkaz → popisek
LABELS = {"file.open": "Otevřít", "file.explorer": "Průzkumník", "file.save_over": "Uložit", "file.print": "Tisk", "view.organizer": "Strany", "tool.read": "Přečíst sken"}
# nástroj (název v annot_ui; None = čtení), ikona, název, nápověda
TOOLS = [(None, "select", "Výběr a čtení", "Výběr a čtení: označování textu, posun stránky, odkazy (Esc)"),
         ("note", "note", "Komentář", "Komentář: klikni na místo poznámky (N)"),
         ("marker", "marker", "Fixa", "Fixa: táhni přes text a zvýrazní se (H)"),
         ("typewriter", "text", "Text", "Text na stránku: klikni, kam chceš psát (T)"),
         ("image", "sign", "Obrázek nebo podpis", "Obrázek, podpis nebo razítko: vyber soubor a táhni obdélník (I)"),
         ("redact", "redact", "Začernění", "Začernění: táhni přes oblast; obsah se nevratně odstraní při uložení")]
# panel (atribut okna), ikona, název
PANELS = [("side_grid", "pages", "Strany"), ("outline", "outline", "Osnova"), ("annot_panel", "comments", "Komentáře"),
          ("results", "results", "Nálezy"), ("folder", "folder", "Složka")]


def _tip(win, cid: str) -> str:
    title = win.cmd[cid].text().replace("&", "").rstrip("…")
    keys = win.cmd.keys_of(cid).split(", ")[0]
    return f"{title} ({keys})" if keys else title


def _bar(win, title: str, name: str, icon: QSize) -> QToolBar:
    tb = QToolBar(title, win)
    tb.setObjectName(name)
    tb.setMovable(False)
    tb.setIconSize(icon)
    tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
    tb.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
    return tb


def _menu_button(glyph: str, tip: str, menu: QMenu, icon: QSize) -> QToolButton:
    b = QToolButton()
    b.setIcon(glyphs.icon(glyph))
    b.setIconSize(icon)
    b.setToolTip(tip)
    b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    b.setMenu(menu)
    return b


def _main_menu(win) -> QMenu:
    """Všechny nabídky pod jedním tlačítkem (řádek nabídek je v moderním vzhledu schovaný; vrátí ho Zobrazení → Řádek nabídek)."""
    m = QMenu(win)
    for title, items in menus.MENUS:
        menus._fill(win, m.addMenu(title.replace("&", "")), items)
    return m


def _tasks_menu(win) -> QMenu:
    m = QMenu(win)
    for it in menus.TASKS:
        if it is None:
            m.addSeparator()
        elif isinstance(it, tuple):
            menus._fill(win, m.addMenu(it[0]), it[1])
        else:
            m.addAction(win.cmd[it])
    return m


def _dress(win, tb: QToolBar, cid: str):
    """Popisek a šipka tlačítka. Qt vyrobí při každém vložení příkazu na lištu nové, proto i po vrácení skrytého (ui/mybar.py)."""
    act = win.cmd[cid]
    b = tb.widgetForAction(act)
    if cid in LABELS:
        act.setIconText(LABELS[cid])
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    if cid == "tool.read":                                     # klik čte hned celý dokument; šipka: jen tato strana,
        win.read_btn, more = b, QMenu(b)                       # důkladně, OCR s volbami, převod dokumentu s textem
        menus._fill(win, more, [*menus.READ_MORE, None, "tool.convert"])
        b.setMenu(more)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)


def _export_button(win) -> QToolButton:
    m = QMenu(win)
    menus._fill(win, m, ["file.export_images", "file.export_text", "edit.copy_page_image", None, "tool.convert", None, "file.save_copy"])
    b = _menu_button("export", "Export: strany jako obrázky, text do souboru, do Wordu a Excelu, kopie PDF", m, ICON)
    b.setText("Export")
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    return b


def toolbar(win):
    tb = _bar(win, "Horní lišta", "nastroje", ICON)
    for cid, glyph in BAR_ICONS.items():
        if cid in win.cmd.actions:
            win.cmd[cid].setIcon(glyphs.icon(glyph))
            win.cmd[cid].setToolTip(_tip(win, cid))
    win.menu_btn = _menu_button("menu", "Nabídka: všechny příkazy podle skupin", _main_menu(win), ICON)
    win.menu_btn_act = tb.addWidget(win.menu_btn)       # jen když je řádek nabídek schovaný (chrome.ensure_reachable)
    win.menu_sep_act = tb.addSeparator()
    for cid in ("file.open", "file.explorer", "file.save_over", "file.print"):
        tb.addAction(win.cmd[cid])
        _dress(win, tb, cid)
    tb.addSeparator()
    for b, glyph, text in zip(history_ui.buttons(win), ("undo", "redo"), ("Zpět", "Znovu")):  # se seznamem kroků
        b.setIcon(glyphs.icon(glyph))
        b.setIconSize(ICON)
        b.setText(text)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        mybar.named(tb.addWidget(b), "bar." + glyph, text)
    tb.addSeparator()
    win.export_btn = _export_button(win)
    mybar.named(tb.addWidget(win.export_btn), "bar.export", "Export")
    tb.addSeparator()
    tb.addAction(win.cmd["go.prev"])
    win.page_edit = QLineEdit()
    win.page_edit.setFixedWidth(48)
    win.page_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
    win.page_edit.setValidator(QIntValidator(1, 999999, win))
    win.page_edit.setToolTip("Strana: napiš číslo a Enter (Ctrl+G)")
    win.page_edit.returnPressed.connect(win._page_entered)
    win.page_total = QLabel(" / 0 ")
    for w in (win.page_edit, win.page_total):
        mybar.named(tb.addWidget(w), "bar.page", "Číslo strany")
    tb.addAction(win.cmd["go.next"])
    tb.addSeparator()
    tb.addAction(win.cmd["view.zoom_out"])
    win.zoom_box = QComboBox()
    win.zoom_box.setEditable(True)
    win.zoom_box.setFixedWidth(84)
    win.zoom_box.setToolTip("Zvětšení (Ctrl+kolečko myši)")
    for z in (25, 50, 75, 100, 125, 150, 200, 300, 400, 800):
        win.zoom_box.addItem(f"{z} %", z)
    more = win.zoom_box.lineEdit().addAction(glyphs.icon("down"), QLineEdit.ActionPosition.TrailingPosition)
    more.setToolTip("Nabídka zvětšení")
    more.triggered.connect(win.zoom_box.showPopup)
    win.zoom_box.lineEdit().returnPressed.connect(win._zoom_entered)
    win.zoom_box.activated.connect(lambda _i: win._zoom_entered())
    mybar.named(tb.addWidget(win.zoom_box), "bar.zoom", "Zvětšení v procentech")
    for cid in ("view.zoom_in", "view.fit_width", "view.fit_page", None):
        tb.addSeparator() if cid is None else tb.addAction(win.cmd[cid])
    for cid in ("view.organizer", "tool.read"):
        tb.addAction(win.cmd[cid])
        _dress(win, tb, cid)
    win.cmd["tool.read"].setToolTip(ocr_ui.READ_TIP + "\nŠipka vedle: jen tato strana, důkladné čtení, OCR s volbami. (Ctrl+Shift+R)")
    gap = QWidget()
    gap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    tb.addWidget(gap)
    win.palette_btn = _palette_field(win)
    tb.addWidget(win.palette_btn)
    tb.addAction(win.cmd["edit.find"])
    win.addToolBar(tb)
    win.toolbar, win.bar_dress, win.bar_labels = tb, _dress, LABELS
    win.fitter = narrow.Fitter(win)                                # v úzkém okně schová popisky, ne hledání
    tb.setVisible(win.cfg.get("ui.toolbar"))


def _palette_field(win) -> QPushButton:
    """Pole „Co chceš udělat?“: jediné místo, kde stačí napsat kus názvu čehokoli, co aplikace umí (paleta příkazů)."""
    b = QPushButton("Co chceš udělat?")
    b.setObjectName("prikazy")
    b.setFlat(True)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setFixedWidth(185)
    b.setToolTip("Napiš kus názvu a Enter: všechny příkazy aplikace na jednom místě (F10)")
    b.setCursor(Qt.CursorShape.IBeamCursor)
    lay = QHBoxLayout(b)
    lay.setContentsMargins(0, 0, 9, 0)
    key = QLabel("F10")
    key.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    lay.addStretch(1)
    lay.addWidget(key)
    b.clicked.connect(win.show_palette)
    return b


def rails(win):
    rail = _bar(win, "Nástroje na stránku", "pruh_nastroju", RAIL_ICON)
    group = QActionGroup(rail)
    win.rail_tools = {}
    for name, glyph, title, tip in TOOLS:
        act = QAction(glyphs.icon(glyph), title, rail)
        act.setCheckable(True)
        act.setToolTip(tip)
        act.triggered.connect(lambda _c=False, n=name: pick_tool(win, n))
        mybar.named(act, f"rail.{name or 'select'}", title)
        group.addAction(act)
        rail.addAction(act)
        win.rail_tools[name] = act
    gap = QWidget()
    gap.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
    win.rail_gap = rail.addWidget(gap)                             # nad mezeru se přidávají vlastní tlačítka (ui/mybar.py)
    rail.addWidget(_menu_button("tools", "Všechny nástroje podle toho, co chceš udělat", _tasks_menu(win), RAIL_ICON))
    win.addToolBar(Qt.ToolBarArea.LeftToolBarArea, rail)
    win.tool_rail = rail

    pr = _bar(win, "Panely", "pruh_panelu", RAIL_ICON)
    win.rail_panels = {}
    for attr, glyph, title in PANELS:
        act = QAction(glyphs.icon(glyph), title, pr)
        act.setCheckable(True)
        act.setToolTip(title + (" (F9)" if attr == "side_grid" else ""))
        act.triggered.connect(lambda _c=False, a=attr: toggle_panel(win, getattr(win, a)))
        pr.addAction(act)
        win.rail_panels[attr] = act
    win.addToolBar(Qt.ToolBarArea.RightToolBarArea, pr)
    win.panel_rail = pr
    win.resizeDocks([win.dock], [196], Qt.Orientation.Horizontal)
    win.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)    # výchozí nabídka okna umí pruhy schovat a nic je nevrátí
    win.dock.visibilityChanged.connect(lambda v: sync_panels(win, bool(v)))
    win.side.currentChanged.connect(lambda _i: sync_panels(win))
    sync_panels(win)


def side(win):
    """Boční panel vpravo, hned vedle pruhu panelů; karty panelu nahrazuje pruh, hlavička ukazuje název panelu."""
    win.side.tabBar().hide()
    head = QWidget()
    head.setObjectName("panel_hlava")
    lay = QHBoxLayout(head)
    lay.setContentsMargins(12, 5, 5, 5)
    win.dock_title = QLabel("Strany")
    close = QToolButton()
    close.setObjectName("panel_zavrit")
    close.setIcon(glyphs.solid("close", "#FFFFFF", 14))
    close.setIconSize(QSize(14, 14))
    close.setToolTip("Zavřít panel (F9)")
    close.clicked.connect(win.dock.hide)
    lay.addWidget(win.dock_title, 1)
    lay.addWidget(close)
    win.dock.setTitleBarWidget(head)
    win.side.setMinimumWidth(150)
    win.dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
    win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, win.dock)


def dress_findbar(bar):
    """Lišta hledání: šipky a křížek stejným tahem jako ostatní ikony; prvky zarovnané vpravo, pod lupu v horní liště."""
    for b, glyph, tip in ((bar.b_prev, "up", "Předchozí nález (Shift+F3)"), (bar.b_next, "down", "Další nález (F3, Enter)"),
                          (bar.b_close, "close", "Zavřít hledání (Esc)")):
        b.setText("")
        b.setIcon(glyphs.icon(glyph))
        b.setIconSize(QSize(16, 16))
        b.setToolTip(tip)
    lay = bar.layout()
    lay.setContentsMargins(10, 5, 8, 5)
    lay.setSpacing(8)
    lay.insertStretch(0, 1)
    lay.setStretchFactor(bar.info, 0)
    bar.wide_field = 260


def tab_close_button(win, tab, index: int):
    """Křížek záložky kreslený stejným tahem jako ostatní ikony (výchozí křížek stylu Fusion je rámeček)."""
    b = QToolButton()
    b.setObjectName("zavrit_zalozku")
    b.setIcon(glyphs.icon("close"))
    b.setIconSize(QSize(13, 13))
    b.setToolTip("Zavřít (Ctrl+W)")
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.clicked.connect(lambda: win.close_tab(win.tabs.indexOf(tab)))
    win.tabs.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, b)


def after_restore(win):
    """Po obnovení uloženého rozložení: pruhy jsou vidět vždy a panel zůstává vpravo."""
    win.tool_rail.show()
    win.panel_rail.show()
    if win.dockWidgetArea(win.dock) != Qt.DockWidgetArea.RightDockWidgetArea:
        win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, win.dock)
    sync_panels(win)


def pick_tool(win, name: str | None):
    if name == "image":
        annot_ui.pick_image(win)               # zeptá se na soubor; po zrušení zůstane dosavadní nástroj
    else:
        annot_ui.set_tool(win, name)
    sync_tools(win)


def toggle_panel(win, widget):
    if not win.dock.isHidden() and win.side.currentWidget() is widget:
        win.dock.hide()
    else:
        win.side.setCurrentWidget(widget)
        win.dock.show()


def sync_tools(win):
    """Pruh nástrojů ukazuje nástroj aktuální záložky; v organizéru a bez dokumentu je vypnutý."""
    tab = win.tab()
    cur = getattr(tab, "tool_name", None) if tab else None
    usable = tab is not None and not tab.organizer()
    for name, act in win.rail_tools.items():
        act.setEnabled(usable)
        act.setChecked(name == cur)


def sync_panels(win, visible: bool | None = None):
    vis = (not win.dock.isHidden()) if visible is None else visible
    cur = win.side.currentWidget()
    for attr, act in win.rail_panels.items():
        on = vis and cur is getattr(win, attr)
        act.setChecked(on)
        if cur is getattr(win, attr):
            win.dock_title.setText(act.text())
