"""Boční panely (Záložky, Hledání, Složka), lišta hledání a stav hledání v dokumentu."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QPushButton, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core import search as csearch
from ..core.safeio import human_size
from ..core.source import COPY
from .narrow import Part


class OutlinePanel(QTreeWidget):
    """Osnova (záložky) dokumentu; u sloučeného dokumentu osnova každého zdroje."""
    jump = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.itemClicked.connect(self._clicked)
        self.itemActivated.connect(self._clicked)

    def fill(self, vdoc):
        self.clear()
        if vdoc is None:
            return
        where = {(p.src, p.index): row for row, p in reversed(list(enumerate(vdoc.pages)))}
        used = sorted({p.src for p in vdoc.pages if vdoc.sources[p.src].kind != COPY})
        for s in used:
            src = vdoc.sources[s]
            try:
                toc = src.doc.get_toc()
            except Exception:
                toc = []
            parent_item = None
            if len(used) > 1:
                parent_item = QTreeWidgetItem([os.path.basename(src.path)])
                first = min((row for (ss, _i), row in where.items() if ss == s), default=-1)
                parent_item.setData(0, Qt.ItemDataRole.UserRole, first)
                self.addTopLevelItem(parent_item)
            stack: list[tuple[int, QTreeWidgetItem]] = []
            for lvl, title, page in toc:
                row = where.get((s, page - 1), -1)
                item = QTreeWidgetItem([title])
                item.setData(0, Qt.ItemDataRole.UserRole, row)
                if row < 0:
                    item.setDisabled(True)
                    item.setToolTip(0, "strana v dokumentu není")
                else:
                    item.setToolTip(0, f"strana {row + 1}")
                while stack and stack[-1][0] >= lvl:
                    stack.pop()
                if stack:
                    stack[-1][1].addChild(item)
                elif parent_item is not None:
                    parent_item.addChild(item)
                else:
                    self.addTopLevelItem(item)
                stack.append((lvl, item))
        self.expandToDepth(0 if len(used) == 1 else 1)
        if self.topLevelItemCount() == 0:
            empty = QTreeWidgetItem(["(dokument nemá záložky)"])
            empty.setDisabled(True)
            self.addTopLevelItem(empty)

    def _clicked(self, item, _col=0):
        row = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(row, int) and row >= 0:
            self.jump.emit(row)


class SearchState:
    """Nálezy v dokumentu, počítané líně po stránkách."""

    def __init__(self, vdoc):
        self.vdoc = vdoc
        self.needle = ""
        self.opts = {"case": False, "whole": False, "accents": True}
        self.cache: dict[int, list] = {}
        self.current: tuple[int, int] | None = None
        self.rev = vdoc.rev
        self.blank: set[int] = set()             # prohledané strany, na kterých žádný text není (skeny)

    def set(self, needle: str, **opts):
        self.needle = needle.strip()
        self.opts.update(opts)
        self.cache.clear()
        self.blank.clear()
        self.current = None
        self.rev = self.vdoc.rev

    def hits(self, i: int):
        if not self.needle:
            return None
        if self.rev != self.vdoc.rev:
            self.cache.clear()
            self.current = None
            self.rev = self.vdoc.rev
        h = self.cache.get(i)
        if h is None:
            try:
                page = self.vdoc.load(i)
                h = csearch.find_on_page(page, self.needle, **self.opts)
                if not h and not page.get_text("text").strip() and page.get_images():
                    self.blank.add(i)
            except Exception:
                h = []
            self.cache[i] = h
        return h

    def exact(self, i: int) -> list:
        """Obdélníky všech nálezů strany podle skutečných okrajů písmen (k začernění)."""
        return [r for hit in csearch.find_on_page(self.vdoc.load(i), self.needle, exact=True, **self.opts) for r in hit]

    def step(self, start: tuple[int, int] | None, direction: int):
        """Další/předchozí nález od pozice start (stránka, pořadí); prochází dokola. Bez časového limitu –
        okno používá vlastní krokování po částech (MainWindow._find_tick)."""
        n = self.vdoc.page_count
        if not self.needle or n == 0:
            return None
        page, k = start if start else (0, -1)
        for _ in range(n + 1):
            hits = self.hits(page)
            k += direction
            if 0 <= k < len(hits):
                return (page, k)
            page = (page + direction) % n
            k = -1 if direction > 0 else len(self.hits(page))
        return None


class FindBar(QWidget):
    """Lišta hledání. Když se do okna nevejde (půl obrazovky), schovají se volby pod tlačítko; okno kvůli ní nesmí poskočit do šířky."""
    changed = Signal()          # text nebo volby se změnily
    next = Signal(int)          # +1 / -1
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        self.head = QLabel("Hledat:")
        lay.addWidget(self.head)
        self.edit = QLineEdit()
        self.edit.setClearButtonEnabled(True)
        lay.addWidget(self.edit)
        self.b_prev, self.b_next = QToolButton(), QToolButton()
        self.b_prev.setText("▲ Předchozí")
        self.b_next.setText("▼ Další")
        lay.addWidget(self.b_prev)
        lay.addWidget(self.b_next)
        self.c_case = QCheckBox("Velikost písmen")
        self.c_whole = QCheckBox("Celá slova")
        self.c_acc = QCheckBox("Rozlišovat háčky a čárky")
        self.c_acc.setToolTip("Běžně „smlouva o dilo“ najde i „smlouva o dílo“. Zapni, když má sedět i diakritika.")
        self.b_opts = QToolButton()
        self.b_opts.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_opts.setMenu(QMenu(self.b_opts))
        self.checks = (self.c_case, self.c_whole, self.c_acc)
        for c in self.checks:
            lay.addWidget(c)
            act = self.b_opts.menu().addAction(c.text())
            act.setCheckable(True)
            act.toggled.connect(c.setChecked)
            c.toggled.connect(act.setChecked)
            c.toggled.connect(self._changed)
        lay.addWidget(self.b_opts)
        self.info = Part("")
        lay.addWidget(self.info, 1)
        self.b_close = b_close = QToolButton()
        b_close.setText("✕")
        b_close.setToolTip("Zavřít hledání (Esc)")
        lay.addWidget(b_close)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self.changed.emit)
        self.edit.textChanged.connect(lambda _t: self._timer.start())
        self.edit.returnPressed.connect(lambda: self.next.emit(1))
        self.b_next.clicked.connect(lambda: self.next.emit(1))
        self.b_prev.clicked.connect(lambda: self.next.emit(-1))
        b_close.clicked.connect(self.close_bar)
        self.wide_field = 220                                      # nejmenší šířka hledaného textu, když je místa dost
        self._fit(False)

    def _changed(self, _on: bool):
        self.b_opts.setText("Volby •" if any(c.isChecked() for c in self.checks) else "Volby")
        self.changed.emit()

    def _fit(self, tight: bool):
        for w in (self.head, *self.checks):
            w.setVisible(not tight)
        self.b_opts.setVisible(tight)
        self.b_opts.setText("Volby •" if any(c.isChecked() for c in self.checks) else "Volby")
        self.edit.setMinimumWidth(150 if tight else self.wide_field)

    def _need(self, tight: bool) -> int:
        """Kolik bodů lišta potřebuje, aby zbylo místo i na počet nálezů."""
        parts = [self.b_prev, self.b_next, self.b_close, *([self.b_opts] if tight else [self.head, *self.checks])]
        gap, sides = self.layout().spacing(), self.layout().contentsMargins()
        return (sum(w.sizeHint().width() + gap for w in parts) + (150 if tight else self.wide_field) + 2 * gap
                + sides.left() + sides.right() + (60 if tight else 110))

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(self._need(True))
        return size

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit(self.width() < self._need(False))

    def opts(self) -> dict:
        return {"case": self.c_case.isChecked(), "whole": self.c_whole.isChecked(), "accents": not self.c_acc.isChecked()}

    def open_bar(self, text: str = ""):
        self.show()
        if text:
            self.edit.setText(text)
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self):
        self._timer.stop()                 # odložené hledání po posledním úhozu už nesmí proběhnout
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close_bar()
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.next.emit(-1)
        else:
            super().keyPressEvent(e)


class ResultsPanel(QWidget):
    """Seznam nálezů (v dokumentu nebo ve složce)."""
    jump = Signal(object)        # (stránka, pořadí) nebo (soubor, stránka)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel("Hledání: Ctrl+F v dokumentu, Ctrl+Shift+F ve složce")
        self.head.setWordWrap(True)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setAlternatingRowColors(True)
        lay.addWidget(self.head)
        lay.addWidget(self.list)
        self.list.itemClicked.connect(lambda it: self.jump.emit(it.data(Qt.ItemDataRole.UserRole)))
        self.list.itemActivated.connect(lambda it: self.jump.emit(it.data(Qt.ItemDataRole.UserRole)))

    def clear(self, head: str = ""):
        self.list.clear()
        self.head.setText(head)

    def add(self, text: str, data, tip: str = ""):
        if self.list.count() >= 3000:
            return
        it = QListWidgetItem(text)
        it.setData(Qt.ItemDataRole.UserRole, data)
        if tip:
            it.setToolTip(tip)
        self.list.addItem(it)


class FolderPanel(QWidget):
    """Soubory PDF ve složce aktuálního dokumentu + oblíbené složky."""
    openFile = Signal(str)
    favoritesChanged = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.folder = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setToolTip("Oblíbené složky")
        self.b_fav = QPushButton("★")
        self.b_fav.setFixedWidth(26)
        self.b_fav.setToolTip("Přidat / odebrat tuto složku z oblíbených")
        row.addWidget(self.combo, 1)
        row.addWidget(self.b_fav)
        lay.addLayout(row)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("filtr jména…")
        self.filter.setClearButtonEnabled(True)
        lay.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        lay.addWidget(self.list)
        self.path_label = QLabel("")
        self.path_label.setWordWrap(True)
        lay.addWidget(self.path_label)
        self.current = ""
        self.combo.activated.connect(lambda _i: self.set_folder(self.combo.currentData() or self.folder))
        self.b_fav.clicked.connect(self.toggle_fav)
        self.filter.textChanged.connect(lambda _t: self.refill())
        self.list.itemActivated.connect(lambda it: self.openFile.emit(it.data(Qt.ItemDataRole.UserRole)))
        self.list.itemClicked.connect(lambda it: self.openFile.emit(it.data(Qt.ItemDataRole.UserRole)))
        self.fill_favs()

    def fill_favs(self):
        self.combo.clear()
        self.combo.addItem("(složka dokumentu)", "")
        for f in self.cfg.state.get("favorites", []):
            self.combo.addItem(f, f)

    def toggle_fav(self):
        if not self.folder:
            return
        favs = self.cfg.state.setdefault("favorites", [])
        if self.folder in favs:
            favs.remove(self.folder)
        else:
            favs.append(self.folder)
        self.cfg.save_state()
        self.fill_favs()
        self.favoritesChanged.emit()

    def set_folder(self, folder: str, current: str = ""):
        if current:
            self.current = current
        if folder:
            self.folder = folder
        self.refill()

    def files(self) -> list[str]:
        return csearch.list_pdfs(self.folder) if self.folder else []

    def refill(self):
        self.list.clear()
        flt = csearch.fold(self.filter.text())
        for p in self.files():
            name = os.path.basename(p)
            if flt and flt not in csearch.fold(name):
                continue
            try:
                size = human_size(os.path.getsize(p))
            except OSError:
                size = "?"
            it = QListWidgetItem(f"{name}   ({size})")
            it.setData(Qt.ItemDataRole.UserRole, p)
            it.setToolTip(p)
            if p == self.current:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            self.list.addItem(it)
        self.path_label.setText(self.folder)

    def neighbour(self, path: str, step: int) -> str | None:
        files = csearch.list_pdfs(os.path.dirname(path))
        if path not in files or len(files) < 2:
            return None
        return files[(files.index(path) + step) % len(files)]
