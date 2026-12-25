"""Stavba okna: střed se záložkami, boční panel, stavový řádek, lišta nástrojů a lišta funkčních kláves.

Funkce berou hlavní okno a věší na něj své části (win.tabs, win.dock, win.toolbar…); stav dokumentů řeší mainwin."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QLabel, QLineEdit, QSizePolicy,
                               QSplitter, QStackedWidget, QTabWidget, QToolBar, QVBoxLayout, QWidget)

from ..core import annots, attach, docinfo, safeio
from ..core.source import COPY
from . import annot_ui, chrome_modern, history_ui, menus, mybar, narrow, ocr_ui, ops, ops_pages, ops_tabs, theme, welcome, windows
from .doctab import SIDE_THUMB
from .pagegrid import MIME as PAGES_DRAG
from .pagegrid import PageGrid
from .outline_ui import OutlinePanel
from .panels import FindBar, FolderPanel, ResultsPanel


class TabMarks(QObject):
    """Ctrl+klik na záložku dokumentu ji označí ke sloučení (i s aktuální), Shift+klik rozsah, klik bez Ctrl/Shift
    označení zruší. Sloučení: Soubor → Sloučit otevřené dokumenty (Ctrl+Shift+M).
    Tažení nad pruhem záložek: strany z organizéru nechá na QTabBar (po chvilce nad záložkou na ni přepne, pustit jdou
    až do dokumentu); soubor z Průzkumníka puštěný na pruh se otevře jako kdekoli jinde v okně."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.Drop):
            md = e.mimeData()
            if md.hasFormat(PAGES_DRAG) or not md.hasUrls():
                return False
            if e.type() == QEvent.Type.Drop:
                self.win.dropEvent(e)
            else:
                e.acceptProposedAction()
            return True
        if e.type() == QEvent.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            mods = e.modifiers()
            idx = obj.tabAt(e.position().toPoint())
            if idx >= 0 and mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
                ops_tabs.mark_tab(self.win, idx, bool(mods & Qt.KeyboardModifier.ShiftModifier))
                return True                                        # označení nepřepíná záložku
            if getattr(self.win, "marked_tabs", None):
                self.win.marked_tabs = set()
                ops_tabs.paint_marks(self.win)
        return False


def build_central(win):
    central = QWidget()
    lay = QVBoxLayout(central)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    win.pages = QStackedWidget()
    win.welcome_page = welcome.build(win)
    win.tabs = QTabWidget()
    win.tabs.setObjectName("dokumenty")
    win.tabs.setDocumentMode(True)
    win.tabs.setTabsClosable(True)
    win.tabs.setMovable(True)
    win.tabs.tabCloseRequested.connect(win.close_tab)
    win.tabs.currentChanged.connect(win._tab_changed)
    win.tabs.tabBar().setObjectName("docs")                    # výrazná aktivní záložka (ui/style.py)
    win.tab_marks = TabMarks(win)                              # Ctrl/Shift+klik označí záložky ke sloučení
    win.tabs.tabBar().installEventFilter(win.tab_marks)
    win.tear_off = windows.TearOff(win)                        # záložka vytažená myší z pruhu dostane vlastní okno (D-113)
    win.tabs.tabBar().installEventFilter(win.tear_off)
    win.tabs.tabBar().setAcceptDrops(True)                     # tažené strany: záložka pod kurzorem se sama přepne (D-063)
    win.tabs.tabBar().setChangeCurrentOnDrag(True)
    win.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    win.tabs.tabBar().customContextMenuRequested.connect(lambda pos: _tab_menu(win, pos))
    win.pages.addWidget(win.welcome_page)
    win.pages.addWidget(win.tabs)
    win.split = QSplitter(Qt.Orientation.Horizontal)           # vpravo přibude druhý dokument (ui/beside), když si o něj řeknu
    win.split.setObjectName("dvojice")
    win.split.setChildrenCollapsible(False)
    win.split.addWidget(win.pages)
    lay.addWidget(win.split, 1)
    win.findbar = FindBar()
    win.findbar.setObjectName("hledani")
    if theme.modern():
        chrome_modern.dress_findbar(win.findbar)
    win.findbar.hide()
    win.findbar.changed.connect(win.find_start)
    win.findbar.next.connect(win.find_next)
    win.findbar.closed.connect(win._find_closed)
    win.ocr_bar = ocr_ui.HintBar(win)                         # nabídka a průběh OCR (nemodální pruh)
    if theme.modern():                                        # D-034: hledání a nabídka OCR nahoře, hned pod horní lištou
        lay.insertWidget(0, win.findbar)
        lay.insertWidget(1, win.ocr_bar)
        win.ocr_bar.set_top()
    else:
        lay.addWidget(win.ocr_bar)
        lay.addWidget(win.findbar)
    win.setCentralWidget(central)


def _tab_menu(win, pos):
    bar = win.tabs.tabBar()
    if bar.tabAt(pos) >= 0:
        menus.tab_menu(win, bar.tabAt(pos)).exec(bar.mapToGlobal(pos))


# Karta panelu, na které se příště otevře. Nálezy mezi nimi nejsou, po startu by byly prázdné.
CARDS = {"strany": "side_grid", "osnova": "outline", "slozka": "folder", "poznamky": "annot_panel"}


def _keep_card(win):
    for name, attr in CARDS.items():
        if win.side.currentWidget() is getattr(win, attr):
            win.cfg.state["panel"] = name


def build_side(win):
    win.dock = QDockWidget("Panel", win)
    win.dock.setObjectName("panel")
    win.dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetClosable)
    win.side = QTabWidget()
    win.side.setObjectName("panel")
    win.side.setDocumentMode(True)
    win.side_grid = PageGrid(SIDE_THUMB, big=False)
    win.outline = OutlinePanel(win)
    win.results = ResultsPanel()
    win.folder = FolderPanel(win.cfg)
    win.side.setUsesScrollButtons(False)
    win.side.addTab(win.side_grid, "Strany")
    win.side.addTab(win.outline, "Osnova")
    win.side.addTab(win.results, "Nálezy")
    win.side.addTab(win.folder, "Složka")
    win.annot_panel = annot_ui.AnnotPanel(win)
    win.side.addTab(win.annot_panel, "Pozn.")
    for i, tip in enumerate(("Miniatury stran (tažením přesouváš)", "Záložky (osnova) dokumentu", "Výsledky hledání",
                             "PDF ve složce a oblíbené složky", "Poznámky v dokumentu")):
        win.side.setTabToolTip(i, tip)
    win.side.setCurrentWidget(getattr(win, CARDS.get(str(win.cfg.state.get("panel")), "side_grid")))
    win.side.currentChanged.connect(lambda _i: _keep_card(win))
    win.side.currentChanged.connect(lambda _i: win.side.currentWidget() is win.annot_panel and win.annot_panel.refill(win.tab()))
    win.dock.setWidget(win.side)
    win.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, win.dock)
    if theme.modern():
        chrome_modern.side(win)
    win.dock.setVisible(win.cfg.get("ui.sidebar"))
    win.side_grid.currentRowChanged.connect(win._side_row)
    win.side_grid.activatedRow.connect(win._side_row)
    win.side_grid.rowsMoved.connect(lambda rows: win.tab() and win.tab().refresh(rows))
    win.side_grid.filesDropped.connect(lambda paths, at: ops.insert_files(win, paths, at))
    win.side_grid.pagesDropped.connect(lambda info, at: win.guarded("Strany se nepodařilo vložit", ops_tabs.drop_pages, win, info, at))
    win.side_grid.deleteRequested.connect(lambda: ops_pages.delete_pages(win))
    win.side_grid.menuRequested.connect(lambda pos: menus.page_menu(win).exec(pos))
    win.outline.jump.connect(lambda row, high: win.tab() and (win.tab().set_organizer(False), win.tab().view.goto(row, high)))
    win.results.jump.connect(win._result_jump)
    win.folder.openFile.connect(lambda p: win.open_path(p))
    win.dock.visibilityChanged.connect(lambda v: _panel_seen(win, bool(v)))


def _panel_seen(win, on: bool):
    """Zapamatuje si, jestli člověk chce boční panel. Panel, který zmizel jen s celým oknem (minimalizace, plocha Win+D), vypnutý není:
    jinak by po zavření z hlavního panelu Windows příště chyběl."""
    if not (win._closing or win.dock_quiet) and (on or win.dock.isHidden()):
        win.cfg.set("ui.sidebar", on)


def build_status(win):
    sb = win.statusBar()
    win.lbl = {k: narrow.Part("") for k in ("time", "notes", "files", "page", "zoom", "size", "fsize", "ver", "flags")}
    win.lbl["flags"].setObjectName("priznaky")
    win.lbl["notes"].setObjectName("komentare")
    win.lbl["notes"].setToolTip("Komentáře a zvýraznění v dokumentu: klikni a otevře se jejich seznam")
    win.lbl["notes"].linkActivated.connect(lambda _h: _show_notes(win))
    win.lbl["files"].setObjectName("prilohy")
    win.lbl["files"].setToolTip("Soubory uložené uvnitř PDF: klikni a jdou otevřít nebo uložit")
    win.lbl["files"].linkActivated.connect(lambda _h: win.cmd.run("file.attachments"))
    win.lbl["time"].setObjectName("casy")
    win.lbl["time"].setToolTip("Jak dlouho trval start aplikace a otevření posledního dokumentu (cíl: do 2 s)")
    for k in ("flags", "notes", "files", "time", "ver", "fsize", "size", "zoom", "page"):
        sb.addPermanentWidget(win.lbl[k])
    win.status_fit = narrow.Status(win)


def _show_notes(win):
    win.side.setCurrentWidget(win.annot_panel)
    win.dock.show()


def _plural(n: int, one: str, few: str, many: str) -> str:
    return one if n == 1 else few if 2 <= n <= 4 else many


def _state(tab) -> tuple:
    """Podle čeho se pozná, že se dokument od minula změnil, i krokem zpět a znovu."""
    done, todo = tab.vdoc.history()
    return tab.vdoc.rev, tab.vdoc.page_count, len(done), len(todo)


def notes_count(tab) -> int | None:
    """Počet komentářů a zvýraznění; počítá se jednou na verzi dokumentu, u velkých dokumentů (nad 400 stran) ne."""
    key = _state(tab)
    if getattr(tab, "_notes", (None,))[0] != key:
        tab._notes = (key, sum(not n["to"] for n in annots.list_annots(tab.vdoc)) if tab.vdoc.page_count <= 400 else None)
    return tab._notes[1]


def marks_count(tab) -> int:
    """Kolik míst je označených k začernění, i těch, která označil jiný program; počítá se jednou na verzi dokumentu."""
    key = _state(tab)
    if getattr(tab, "_marks", (None,))[0] != key:
        tab._marks = (key, sum(tab.vdoc.marked()))
    return tab._marks[1]


def files_count(tab) -> int:
    """Počet příloh dokumentu, i připnutých na strany (u velkých dokumentů bez nich); počítá se znovu jen po změně."""
    vdoc = tab.vdoc
    key = (vdoc.rev, len(vdoc.sources), tuple(s.ver for s in vdoc.sources))
    if getattr(tab, "_files", (None,))[0] != key:
        tab._files = (key, len(attach.items(vdoc)) if vdoc.page_count <= 400 else attach.count(vdoc))
    return tab._files[1]


def _link(text: str) -> str:
    return f'<a href="k" style="color:{theme.c["accent"]}; text-decoration:none;">{text}</a>'


def show_times(win):
    parts = []
    if getattr(win, "start_ms", None) is not None:
        parts.append(f"start {win.start_ms / 1000:.2f} s")
    if getattr(win, "open_ms", None) is not None:
        parts.append(f"otevření {win.open_ms / 1000:.2f} s")
    win.lbl["time"].setText(" · ".join(parts).replace(".", ","))
    win.status_fit.fit()


def ensure_reachable(win):
    """K nabídkám se jde dostat vždy: řádkem nabídek, nebo tlačítkem ☰ v horní liště. V 0.3.0 šlo schovat obojí
    (☰ byl v liště a lištu vypínalo staré nastavení), takže uživatel nenašel ani uložit, ani O aplikaci (D-035)."""
    if not theme.modern():
        win.menuBar().setVisible(True)
        return
    menubar = bool(win.cfg.get("ui.menubar"))
    if not menubar and not win.cfg.get("ui.toolbar"):
        win.cfg.set("ui.toolbar", True)
        win.toolbar.setVisible(True)
    win.menu_btn_act.setVisible(not menubar)
    win.menu_sep_act.setVisible(not menubar)


def build_toolbar(win):
    if theme.modern():
        return chrome_modern.toolbar(win)
    tb = QToolBar("Nástroje", win)
    tb.setObjectName("nastroje")
    tb.setMovable(False)
    tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    for cid in ("file.open", "file.explorer", "file.save_copy", None):
        tb.addSeparator() if cid is None else tb.addAction(win.cmd[cid])
    for b, key, text in zip(history_ui.buttons(win), ("undo", "redo"), ("Zpět", "Znovu")):     # kroky hned na ráně, se seznamem
        mybar.named(tb.addWidget(b), "bar." + key, text)
    tb.addSeparator()
    for cid in ("go.prev", "go.next"):
        tb.addAction(win.cmd[cid])
    win.page_edit = QLineEdit()
    win.page_edit.setFixedWidth(52)
    win.page_edit.setAlignment(Qt.AlignmentFlag.AlignRight)
    win.page_edit.setValidator(QIntValidator(1, 999999, win))
    win.page_edit.returnPressed.connect(win._page_entered)
    win.page_total = QLabel(" / 0 ")
    for w in (win.page_edit, win.page_total):
        mybar.named(tb.addWidget(w), "bar.page", "Číslo strany")
    tb.addSeparator()
    tb.addAction(win.cmd["view.zoom_out"])
    win.zoom_box = QComboBox()
    win.zoom_box.setEditable(True)
    win.zoom_box.setFixedWidth(82)
    for z in (25, 50, 75, 100, 125, 150, 200, 300, 400, 800):
        win.zoom_box.addItem(f"{z} %", z)
    win.zoom_box.lineEdit().returnPressed.connect(win._zoom_entered)
    win.zoom_box.activated.connect(lambda _i: win._zoom_entered())
    mybar.named(tb.addWidget(win.zoom_box), "bar.zoom", "Zvětšení v procentech")
    for cid in ("view.zoom_in", "view.fit_width", "view.fit_page", None, "view.organizer", "edit.find",
                None, "page.rot_r", "page.delete", "page.insert", "page.extract", None, "tool.palette"):
        tb.addSeparator() if cid is None else tb.addAction(win.cmd[cid])
    win.addToolBar(tb)
    win.toolbar = tb
    tb.setVisible(win.cfg.get("ui.toolbar"))


def build_fkeys(win):
    win.fkeys = QToolBar("Funkční klávesy", win)
    win.fkeys.setObjectName("fkeys")
    win.fkeys.setMovable(False)
    holder = QWidget()
    lay = QHBoxLayout(holder)
    lay.setContentsMargins(2, 1, 2, 1)
    lay.setSpacing(2)
    for key, cid, label in menus.FKEYS:
        b = narrow.FKey(f"{key} {label}")
        b.setObjectName("fkey")
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _c=False, c=cid: win.cmd.run(c))
        lay.addWidget(b, 1)
    holder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    win.fkeys.addWidget(holder)
    win.addToolBar(Qt.ToolBarArea.BottomToolBarArea, win.fkeys)
    win.fkeys.setVisible(win.cfg.get("ui.fkeys"))


def build_rails(win):
    """Levý pruh nástrojů a pravý pruh panelů má jen moderní vzhled; klasický má vše v liště a v kartách panelu."""
    win.rail_tools, win.rail_panels = {}, {}
    if theme.modern():
        chrome_modern.rails(win)


def decorate_tab(win, tab, index: int):
    if theme.modern():
        chrome_modern.tab_close_button(win, tab, index)


def after_restore(win):
    if win.rail_tools:
        chrome_modern.after_restore(win)


def sync(win):
    if win.rail_tools:
        chrome_modern.sync_tools(win)


def update_status(win):
    tab = win.tab()
    if not tab:
        for lab in win.lbl.values():
            lab.setText("")
        win.status_fit.fit()
        win.page_edit.setText("")
        win.page_total.setText(" / 0 ")
        win.zoom_box.setEditText("")
        return
    v, vd = tab.view, tab.vdoc
    n = vd.page_count
    cur = min(v.current, max(0, n - 1))                             # po kroku zpět může být strana už za koncem
    win.lbl["page"].setText(f"Strana {cur + 1} / {n}")
    win.lbl["zoom"].setText(f"{v.zoom * 100:.0f} %" + ({"width": " (šířka)", "page": " (strana)"}.get(v.fit or "", "")))
    if n:
        win.lbl["size"].setText(docinfo.format_name(*vd.page_size(cur)))
    src = vd.main
    win.lbl["fsize"].setText(safeio.human_size(src.size) if src and src.size else "")
    fmt = (src.doc.metadata or {}).get("format", "") if src else ""
    win.lbl["ver"].setText(fmt)
    flags = []
    if vd.dirty:
        flags.append("neuložené změny" if theme.modern() else "ZMĚNĚNO")
    if vd.dirty and tab.changed_on_disk():
        flags.append("na disku je novější verze")
    if vd.has_signatures():
        flags.append("podepsáno")
    if src and src.encrypted:
        flags.append("šifrováno")
    if src and src.data is None and src.kind == "pdf":
        flags.append("zamčeno na disku")
    if len({p.src for p in vd.pages if vd.sources[p.src].kind != COPY}) > 1:
        flags.append("sloučeno")
    if marks := marks_count(tab):
        flags.append(f"k začernění: {marks}")
    win.lbl["flags"].setText(" · ".join(flags))
    n_notes = notes_count(tab)
    word = _plural(n_notes or 0, "komentář", "komentáře", "komentářů")
    win.lbl["notes"].setText(_link(f"{n_notes} {word}") if n_notes else "")
    n_files = files_count(tab)
    win.lbl["files"].setText(_link(f"{n_files} {_plural(n_files, 'příloha', 'přílohy', 'příloh')}") if n_files else "")
    win.status_fit.fit()
    if not win.page_edit.hasFocus():
        win.page_edit.setText(str(cur + 1))
    win.page_total.setText(f" / {n} ")
    if not win.zoom_box.lineEdit().hasFocus():
        win.zoom_box.setEditText(f"{v.zoom * 100:.0f} %")
