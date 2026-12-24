"""Průzkumník (volba 3d): záložka se stromem složek a náhledy PDF. Dvojklik otevře, víc označených souborů jde sloučit
jedním tlačítkem nebo přetáhnout do otevřeného dokumentu. Soubory na disku nemění, nemaže ani nepřejmenovává.
Načítá se až při prvním otevření (start okna ho neplatí)."""
from __future__ import annotations

import os

from PySide6.QtCore import QDir, QFileSystemWatcher, QRect, QRectF, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileSystemModel, QHBoxLayout, QLabel, QLineEdit,
                               QListView, QMenu, QPushButton, QSplitter, QStyle, QStyledItemDelegate, QToolButton, QTreeView,
                               QVBoxLayout, QWidget)

from . import glyphs, ops, theme
from .explorer_model import BY_NAME, BY_TIME, FolderModel, Thumbs, read_folder

BOX = QSize(132, 160)                   # místo pro náhled v dlaždici
CELL = QSize(156, 226)
TITLE = "Průzkumník"


class FolderTree(QTreeView):
    """Strom složek (jen složky a disky). Podle PicsVieweru `ui/panels.py`."""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("slozky")
        self.fs = QFileSystemModel(self)
        self.fs.setReadOnly(True)
        self.fs.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives)
        self.fs.setRootPath("")
        self.setModel(self.fs)
        for col in (1, 2, 3):
            self.hideColumn(col)
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self._own, self._want = False, ""
        self.fs.directoryLoaded.connect(self._loaded)
        self._center = QTimer(self)                                # model složky řadí až chvíli po načtení, pak se řádky posunou
        self._center.setSingleShot(True)
        self._center.setInterval(150)
        self._center.timeout.connect(lambda: self.scrollTo(self.currentIndex(), QTreeView.ScrollHint.PositionAtCenter))
        self.selectionModel().currentChanged.connect(self._changed)

    def _changed(self, cur, _prev):
        if not self._own and cur.isValid():
            self.picked.emit(os.path.normpath(self.fs.filePath(cur)))

    def _loaded(self, folder: str):
        """Strom se plní na pozadí: dokud nejsou načtené složky nad cílem, posouvá se na cíl znovu."""
        want, folder = self._want, os.path.normpath(folder)
        if want and (want == folder or os.path.dirname(want).startswith(folder)):
            self.show_path(want)
            if folder == os.path.dirname(want):
                self._want = ""
                self._center.start()

    def show_path(self, path: str):
        self._want = path
        ix = self.fs.index(path)
        if ix.isValid():
            self._own = True                                       # vlastní posun výběru není kliknutí
            try:
                self.setCurrentIndex(ix)
                self.expand(ix)
                self.scrollTo(ix, QTreeView.ScrollHint.PositionAtCenter)
            finally:
                self._own = False


class _Cell(QStyledItemDelegate):
    """Dlaždice: náhled (nebo složka), jméno na dva řádky, počet stran a velikost."""

    def sizeHint(self, option, index):
        return CELL

    def paint(self, p, option, index):
        model = index.model()
        e = model.rows[index.row()]
        r, fm = option.rect, option.fontMetrics
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if sel or option.state & QStyle.StateFlag.State_MouseOver:
            p.setPen(QPen(QColor(theme.c["accent"]), 1.5) if sel else Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.c["accent_soft" if sel else "hover"]))
            p.drawRoundedRect(QRectF(r).adjusted(3, 3, -3, -3), 6, 6)
        box = QRect(r.x() + (r.width() - BOX.width()) // 2, r.y() + 9, BOX.width(), BOX.height())
        if e.is_dir:
            glyphs.draw(p, QRectF(box).adjusted(30, 44, -30, -44), "folder", QColor(theme.c["ink2"]))
        else:
            self._thumb(p, box, model.thumbs.get(e, round(BOX.height() * option.widget.devicePixelRatioF())))
        p.setPen(QColor(theme.c["ink"]))
        text = QRect(r.x() + 7, box.bottom() + 5, r.width() - 14, fm.height() * 2)
        first, rest = _two_lines(fm, e.name, text.width())
        top = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        p.drawText(text, top, first)
        if rest:
            p.drawText(text.translated(0, fm.height()), top, rest)
        if not e.is_dir:
            p.setPen(QColor(theme.c["ink2"]))
            p.drawText(text.translated(0, fm.height() * (2 if rest else 1)), top, model.detail(e))
        p.restore()

    @staticmethod
    def _thumb(p, box: QRect, t):
        w, h = 113, 160                                            # dokud náhled není: prázdný list A4
        if t is not None and not t.pixmap.isNull():
            size = t.pixmap.size()
            k = min(box.width() / size.width(), box.height() / size.height())
            w, h = size.width() * k, size.height() * k
        page = QRectF(box.x() + (box.width() - w) / 2, box.y() + box.height() - h, w, h)
        p.fillRect(page, QColor(theme.c["paper"]))
        if t is not None and not t.pixmap.isNull():
            p.drawPixmap(page, t.pixmap, QRectF(t.pixmap.rect()))
        elif t is not None:
            glyphs.draw(p, page.adjusted(34, 34, -34, -34), "lock" if t.state == "zamceno" else "close", QColor(theme.c["ink3"]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(theme.c["page_edge"]), 1))
        p.drawRect(page)


def _two_lines(fm, name: str, width: int) -> tuple[str, str]:
    if fm.horizontalAdvance(name) <= width:
        return name, ""
    n = len(name)
    while n > 1 and fm.horizontalAdvance(name[:n]) > width:
        n -= 1
    cut = max(name.rfind(ch, 0, n) for ch in " _-")
    n = cut + 1 if cut > n // 2 else n
    return name[:n].rstrip(), fm.elidedText(name[n:].lstrip(), Qt.TextElideMode.ElideMiddle, width)


class FileList(QListView):
    opened = Signal()
    up = Signal()
    reload = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("soubory")
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setGridSize(CELL)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setItemDelegate(_Cell(self))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.doubleClicked.connect(lambda _i: self.opened.emit())
        self.empty = ""

    def keyPressEvent(self, e):
        for keys, sig in (((Qt.Key.Key_Return, Qt.Key.Key_Enter), self.opened), ((Qt.Key.Key_Backspace,), self.up),
                          ((Qt.Key.Key_F5,), self.reload)):
            if e.key() in keys:
                sig.emit()
                return
        super().keyPressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.empty:
            p = QPainter(self.viewport())
            p.setPen(QColor(theme.c["ink2"]))
            p.drawText(self.viewport().rect().adjusted(30, 60, -30, 0),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.empty)


class Explorer(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.folder = win, ""
        self.setObjectName("pruzkumnik")
        self.thumbs = Thumbs(self)
        self.model = FolderModel(self.thumbs, self)
        self.tree = FolderTree()
        self.list = FileList()
        self.list.setModel(self.model)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._head())
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.tree)
        split.addWidget(self.list)
        split.setStretchFactor(1, 1)
        split.setSizes([250, 900])
        lay.addWidget(split, 1)
        lay.addWidget(self._foot())
        self.tree.picked.connect(self.go)
        self.list.opened.connect(self.open_selected)
        self.list.up.connect(self.go_up)
        self.list.reload.connect(self.refresh)
        self.list.customContextMenuRequested.connect(lambda pos: self.menu().exec(self.list.viewport().mapToGlobal(pos)))
        self.list.selectionModel().selectionChanged.connect(lambda *_: self._sync())
        self.watcher = QFileSystemWatcher(self)
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(600)
        self._later.timeout.connect(self.refresh)
        self.watcher.directoryChanged.connect(lambda _p: self._later.start())

    # ---------- stavba ----------
    def _head(self) -> QWidget:
        head = QWidget()
        head.setObjectName("hledani")                              # stejný pruh jako lišta hledání (ui/style.py)
        lay = QHBoxLayout(head)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(8)
        self.b_up = QToolButton()
        self.b_up.setIcon(glyphs.icon("up"))
        self.b_up.setToolTip("O složku výš (Backspace)")
        self.b_up.clicked.connect(self.go_up)
        self.b_places = QToolButton()
        self.b_places.setText("Místa ▾")
        self.b_places.setToolTip("Plocha, Dokumenty, Stažené a oblíbené složky")
        self.b_places.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.places = QMenu(self)
        self.places.aboutToShow.connect(self._fill_places)
        self.b_places.setMenu(self.places)
        self.path = QLineEdit()
        self.path.setToolTip("Cesta ke složce: uprav nebo vlož a stiskni Enter")
        self.path.returnPressed.connect(lambda: self.go(self.path.text().strip().strip('"')))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtr jména…")
        self.filter.setClearButtonEnabled(True)
        self.filter.setMaximumWidth(220)
        self.filter.textChanged.connect(self._filter)
        self.images = QCheckBox("I obrázky")
        self.images.setToolTip("Ukázat vedle PDF i obrázky (jpg, png, tif…)")
        self.images.setChecked(bool(self.win.cfg.state.get("explorer_images")))
        self.images.toggled.connect(self._set_images)
        self.order = QComboBox()
        self.order.addItem("Podle jména", BY_NAME)
        self.order.addItem("Nejnovější nahoře", BY_TIME)
        self.order.setCurrentIndex(max(0, self.order.findData(self.win.cfg.state.get("explorer_order"))))
        self.order.activated.connect(self._set_order)
        for w, stretch in ((self.b_up, 0), (self.b_places, 0), (self.path, 1), (self.filter, 0), (self.images, 0), (self.order, 0)):
            lay.addWidget(w, stretch)
        return head

    def _foot(self) -> QWidget:
        foot = QWidget()
        foot.setObjectName("pruzkumnik_pata")
        lay = QHBoxLayout(foot)
        lay.setContentsMargins(12, 6, 12, 6)
        self.info = QLabel()
        self.b_open = QPushButton("Otevřít")
        self.b_open.clicked.connect(self.open_selected)
        self.b_merge = QPushButton("Sloučit označené")
        self.b_merge.setObjectName("hlavni")
        self.b_merge.setToolTip("Z označených souborů vznikne nový dokument v pořadí, v jakém jsou tady. Originály se nemění.")
        self.b_merge.clicked.connect(self.merge_selected)
        lay.addWidget(self.info, 1)
        lay.addWidget(self.b_open)
        lay.addWidget(self.b_merge)
        return foot

    def _fill_places(self):
        self.places.clear()
        loc = QStandardPaths.StandardLocation
        for name, where in (("Plocha", loc.DesktopLocation), ("Dokumenty", loc.DocumentsLocation), ("Stažené soubory", loc.DownloadLocation)):
            path = QStandardPaths.writableLocation(where)
            if os.path.isdir(path):
                self.places.addAction(name, lambda p=path: self.go(p))
        favs = [f for f in self.win.cfg.state.get("favorites", []) if os.path.isdir(f)]
        if favs:
            self.places.addSeparator()
        for f in favs:
            self.places.addAction(f, lambda p=f: self.go(p))
        self.places.addSeparator()
        label = "Odebrat tuto složku z oblíbených" if self.folder in favs else "Přidat tuto složku k oblíbeným"
        self.places.addAction(label, self.toggle_favorite)

    # ---------- složka ----------
    def go(self, folder: str, select: str = "") -> bool:
        folder = os.path.normpath(os.path.abspath(folder)) if folder else ""
        if folder == self.folder:
            return True
        try:
            entries = read_folder(folder, self.images.isChecked(), self.order.currentData())
        except OSError as ex:
            self.path.setText(self.folder)
            self.win.statusBar().showMessage(f"Složku nejde otevřít: {folder} ({ex.strerror or ex})", 8000)
            return False
        if self.watcher.directories():
            self.watcher.removePaths(self.watcher.directories())
        self.watcher.addPath(folder)
        self.folder = self.win.cfg.state["explorer_dir"] = folder
        self.path.setText(folder)
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.blockSignals(False)
        self.model.text = ""
        self.model.fill(entries)
        self.list.scrollToTop()
        self.tree.show_path(folder)
        self.b_up.setEnabled(os.path.dirname(folder) != folder)
        if select:
            self.select([select])
        self._sync()
        return True

    def go_up(self):
        old = self.folder
        if os.path.dirname(old) != old:
            self.go(os.path.dirname(old), select=old)

    def refresh(self):
        """Znovu načte složku (změna na disku, F5) a zachová označení i místo v seznamu."""
        keep, pos = self.selected(dirs=True), self.list.verticalScrollBar().value()
        try:
            self.model.fill(read_folder(self.folder, self.images.isChecked(), self.order.currentData()))
        except OSError:                                            # složku někdo smazal nebo odpojil disk
            self.model.fill([])
        self.select(keep)
        self.list.verticalScrollBar().setValue(pos)
        self._sync()

    def _filter(self, text: str):
        self.model.set_filter(text)
        self._sync()

    def _set_images(self, on: bool):
        self.win.cfg.state["explorer_images"] = bool(on)
        self.refresh()

    def _set_order(self, _index: int):
        self.win.cfg.state["explorer_order"] = self.order.currentData()
        self.refresh()

    def toggle_favorite(self):
        self.win.folder.folder, before = self.folder, self.win.folder.folder
        self.win.folder.toggle_fav()                               # jeden seznam oblíbených s panelem Složka
        self.win.folder.folder = before

    # ---------- výběr a práce se soubory ----------
    def selected(self, dirs: bool = False) -> list[str]:
        """Označené soubory v pořadí, v jakém jsou vidět."""
        rows = sorted(i.row() for i in self.list.selectionModel().selectedIndexes())
        return [self.model.rows[r].path for r in rows if dirs or not self.model.rows[r].is_dir]

    def select(self, paths: list[str]):
        sm, want = self.list.selectionModel(), set(paths)
        sm.clearSelection()
        for i, e in enumerate(self.model.rows):
            if e.path in want:
                sm.select(self.model.index(i), sm.SelectionFlag.Select)
                sm.setCurrentIndex(self.model.index(i), sm.SelectionFlag.NoUpdate)
                self.list.scrollTo(self.model.index(i))

    def _sync(self):
        files, sel = self.model.files(), self.selected()
        n = len(files)
        size = sum(e.size for e in files if e.path in set(sel)) if sel else 0
        word = "soubor" if n == 1 else "soubory" if 2 <= n <= 4 else "souborů"
        from ..core.safeio import human_size
        self.info.setText(f"{n} {word}" + (f" · označeno {len(sel)} ({human_size(size)})" if sel else
                                           " · Ctrl+klik označí víc souborů ke sloučení" if n > 1 else ""))
        self.b_open.setEnabled(bool(self.list.selectionModel().hasSelection()))
        self.b_merge.setEnabled(len(sel) >= 2)
        self.b_merge.setText(f"Sloučit označené ({len(sel)})" if len(sel) >= 2 else "Sloučit označené")
        what = "PDF ani obrázky" if self.images.isChecked() else "žádná PDF"
        self.list.empty = "" if self.model.rows else "Filtru nic neodpovídá." if self.model.text else f"V této složce nejsou {what}."
        self.list.viewport().update()

    def open_selected(self):
        paths = self.selected(dirs=True)
        folder = next((p for p in paths if os.path.isdir(p)), None)
        if folder:
            self.go(folder)
            return
        for p in paths:
            self.win.guarded("Soubor se nepodařilo otevřít", self.win.open_path, p)

    def merge_selected(self):
        files = self.selected()
        if len(files) >= 2:
            self.win.guarded("Soubory se nepodařilo sloučit", ops.merge_new, self.win, files)

    def menu(self) -> QMenu:
        m, paths, files = QMenu(self), self.selected(dirs=True), self.selected()
        if paths:
            m.addAction(glyphs.icon("open"), "Otevřít", self.open_selected)
        if len(files) >= 2:
            m.addAction(glyphs.icon("page_add"), f"Sloučit označené ({len(files)})", self.merge_selected)
        if paths:
            from PySide6.QtGui import QGuiApplication
            m.addAction(glyphs.icon("copy"), "Kopírovat cestu", lambda: QGuiApplication.clipboard().setText("\n".join(paths)))
            m.addSeparator()
        m.addAction("Obnovit (F5)", self.refresh)
        return m

    def shutdown(self):
        self._later.stop()
        self.thumbs.close()


# ---------- otevření ze hlavního okna ----------
def find(win) -> Explorer | None:
    return next((w for w in (win.tabs.widget(i) for i in range(win.tabs.count())) if isinstance(w, Explorer)), None)


def start_folder(win) -> str:
    """Složka právě otevřeného dokumentu, jinak ta, kde Průzkumník skončil minule, jinak Dokumenty nebo domovská."""
    tab = win.tab()
    docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    for p in (os.path.dirname(tab.path) if tab and tab.path else "", win.cfg.state.get("explorer_dir", ""),
              win.cfg.state.get("last_dir", ""), docs):
        if p and os.path.isdir(p):
            return p
    return os.path.expanduser("~")


def show(win, folder: str = "") -> Explorer:
    """Otevře (nebo ukáže už otevřenou) záložku Průzkumník; je v okně nejvýš jedna a vždy první."""
    current = win.tab()
    ex, target = find(win), folder or start_folder(win)
    if ex is None:
        ex = Explorer(win)
        idx = win.tabs.insertTab(0, ex, TITLE)
        win.tabs.setTabToolTip(idx, "Složky a náhledy PDF (Ctrl+Shift+O)")
        from . import chrome
        chrome.decorate_tab(win, ex, idx)
        ex.go(target)
    elif folder:
        ex.go(folder)
    win.pages.setCurrentWidget(win.tabs)
    win.tabs.setCurrentWidget(ex)
    if current is not None and current.path and os.path.dirname(current.path) == ex.folder:
        ex.select([current.path])                                  # ať je vidět, kde leží dokument, ze kterého jdu
    ex.list.setFocus()
    win.update_ui()
    return ex
