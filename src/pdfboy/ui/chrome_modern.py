"""Moderní vzhled okna (výchozí od 0.3.0): jedna horní lišta s ikonami, vlevo pruh šesti nástrojů na stránku,
vpravo pruh panelů. Příkazy a zkratky zůstávají v menus.py; tady se jen rozmísťují. Klasický vzhled staví chrome.py."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QIntValidator
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSizePolicy,
                               QTabBar, QToolBar, QToolButton, QWidget)

from . import annot_ui, glyphs, history_ui, menus

ICON = QSize(20, 20)
RAIL_ICON = QSize(22, 22)
BAR_ICONS = {"file.open": "open", "file.save_copy": "save", "file.print": "print", "go.prev": "up", "go.next": "down",
             "view.zoom_out": "minus", "view.zoom_in": "plus", "view.fit_width": "fit_width", "view.fit_page": "fit_page",
             "view.organizer": "grid", "edit.find": "search"}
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


def toolbar(win):
    tb = _bar(win, "Horní lišta", "nastroje", ICON)
    for cid, glyph in BAR_ICONS.items():
        win.cmd[cid].setIcon(glyphs.icon(glyph))
        win.cmd[cid].setToolTip(_tip(win, cid))
    win.menu_btn = _menu_button("menu", "Nabídka: všechny příkazy podle skupin", _main_menu(win), ICON)
    tb.addWidget(win.menu_btn)
    tb.addSeparator()
    for cid in ("file.open", "file.save_copy", "file.print"):
        tb.addAction(win.cmd[cid])
    tb.addSeparator()
    for b, glyph in zip(history_ui.buttons(win), ("undo", "redo")):     # kroky zpět a znovu se seznamem kroků
        b.setIcon(glyphs.icon(glyph))
        b.setIconSize(ICON)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        tb.addWidget(b)
    tb.addSeparator()
    tb.addAction(win.cmd["go.prev"])
    win.page_edit = QLineEdit()
    win.page_edit.setFixedWidth(48)
    win.page_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
    win.page_edit.setValidator(QIntValidator(1, 999999, win))
    win.page_edit.setToolTip("Strana: napiš číslo a Enter (Ctrl+G)")
    win.page_edit.returnPressed.connect(win._page_entered)
    win.page_total = QLabel(" / 0 ")
    tb.addWidget(win.page_edit)
    tb.addWidget(win.page_total)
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
    tb.addWidget(win.zoom_box)
    for cid in ("view.zoom_in", "view.fit_width", "view.fit_page", None, "view.organizer"):
        tb.addSeparator() if cid is None else tb.addAction(win.cmd[cid])
    gap = QWidget()
    gap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    tb.addWidget(gap)
    win.palette_btn = _palette_field(win)
    tb.addWidget(win.palette_btn)
    tb.addAction(win.cmd["edit.find"])
    win.addToolBar(tb)
    win.toolbar = tb
    tb.setVisible(win.cfg.get("ui.toolbar"))


def _palette_field(win) -> QPushButton:
    """Pole „Co chceš udělat?“: jediné místo, kde stačí napsat kus názvu čehokoli, co aplikace umí (paleta příkazů)."""
    b = QPushButton("Co chceš udělat?")
    b.setObjectName("prikazy")
    b.setFlat(True)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setFixedWidth(250)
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
        group.addAction(act)
        rail.addAction(act)
        win.rail_tools[name] = act
    gap = QWidget()
    gap.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
    rail.addWidget(gap)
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
    close.setIcon(glyphs.icon("close"))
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
    bar.info.setMinimumWidth(110)
    bar.edit.setMinimumWidth(260)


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
