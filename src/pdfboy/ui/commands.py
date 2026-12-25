"""Registr příkazů: jeden zápis slouží nabídkám, zkratkám, liště kláves i paletě příkazů."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout

from .words import PARTLY, rank


class Commands:
    def __init__(self, win):
        self.win = win
        self.actions: dict[str, QAction] = {}
        self.defaults: dict[str, list[str]] = {}
        self.needs_doc: set[str] = set()
        self.groups: dict[str, str] = {}

    def add(self, cid: str, title: str, fn, keys: str | list[str] = "", *, doc: bool = True,
            checkable: bool = False, group: str = "") -> QAction:
        act = QAction(title, self.win)
        act.setObjectName(cid)
        ks = [keys] if isinstance(keys, str) and keys else list(keys or [])
        self.defaults[cid] = ks
        act.setShortcuts([QKeySequence(k) for k in ks])
        act.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        act.setCheckable(checkable)
        if checkable:
            act.toggled.connect(fn)
        else:
            act.triggered.connect(lambda _checked=False, f=fn: (self.finish_typing(), f()))
        self.win.addAction(act)
        self.actions[cid] = act
        self.groups[cid] = group
        if doc:
            self.needs_doc.add(cid)
        return act

    def finish_typing(self):
        """Rozepsané pole formuláře patří do dokumentu dřív, než příkaz cokoli udělá (uložení, tisk, zavření). Tlačítko na liště
        ani nabídka políčku nevezmou klávesnici, takže by se o napsaném textu jinak nedozvěděly."""
        for tab in self.win.all_tabs():
            tab.view.close_field()
        self.win.outline.finish()                                  # rozepsaný název záložky v osnově

    def __getitem__(self, cid: str) -> QAction:
        return self.actions[cid]

    def apply_keys(self, overrides: dict):
        """Přemapování zkratek z nastavení: {id: ["Ctrl+K", …]}."""
        for cid, act in self.actions.items():
            ks = overrides.get(cid, self.defaults[cid])
            act.setShortcuts([QKeySequence(k) for k in ks])

    def keys_of(self, cid: str) -> str:
        return ", ".join(s.toString(QKeySequence.SequenceFormat.NativeText) for s in self.actions[cid].shortcuts())

    def set_doc_state(self, has_doc: bool):
        for cid in self.needs_doc:
            self.actions[cid].setEnabled(has_doc)

    def run(self, cid: str):
        act = self.actions[cid]
        if act.isEnabled():
            act.toggle() if act.isCheckable() else act.trigger()


class Palette(QDialog):
    """Paleta příkazů: píšu kus názvu, Enter spustí. S `pick` (nápověda do pole) se příkaz jen vybere, třeba na lištu."""

    def __init__(self, cmds: Commands, parent=None, pick: str = ""):
        super().__init__(parent, Qt.WindowType.Popup)
        self.cmds, self.pick = cmds, bool(pick)
        self.chosen: str | None = None
        self.edit = QLineEdit(self)
        self.edit.setObjectName("palette")
        self.edit.setPlaceholderText(pick or "Napiš, co chceš udělat…  (Enter spustí, Esc zavře)")
        self.list = QListWidget(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.edit)
        lay.addWidget(self.list)
        self.resize(560, 420)
        self.edit.textChanged.connect(self.refill)
        self.edit.returnPressed.connect(self.accept_current)
        self.list.itemActivated.connect(lambda _i: self.accept_current())
        self.list.itemClicked.connect(lambda _i: self.accept_current())
        self.edit.installEventFilter(self)
        self.refill("")

    def refill(self, text: str):
        self.list.clear()
        found = []
        for n, (cid, act) in enumerate(self.cmds.actions.items()):
            title, group = act.text().replace("&", ""), self.cmds.groups.get(cid, "")
            score = rank(text, title, group, cid)
            ready = act.isEnabled() or self.pick
            if score is not None and (ready or text.strip()):          # co teď nejde, se ukáže až při hledání
                found.append((not ready, score, n, cid, title, group))
        if any(f[1] < PARTLY for f in found):                                  # částečná shoda jen z nouze
            found = [f for f in found if f[1] < PARTLY]
        for off, _score, _n, cid, title, group in sorted(found):
            keys = self.cmds.keys_of(cid)
            label = (f"{group}: " if group else "") + title + (f"      [{keys}]" if keys else "")
            if off:
                label += "      (teď nejde" + (", nejdřív otevři PDF)" if cid in self.cmds.needs_doc else ")")
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, cid)
            if off:
                item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
        if not found:
            item = QListWidgetItem("Nic takového tu není. Zkus jiné slovo, stačí i začátek.")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
        self.list.setCurrentRow(0)

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() == ev.Type.KeyPress:
            if ev.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: 10, Qt.Key.Key_PageUp: -10}[ev.key()]
                row = max(0, min(self.list.count() - 1, self.list.currentRow() + step))
                self.list.setCurrentRow(row)
                return True
        return super().eventFilter(obj, ev)

    def accept_current(self):
        item = self.list.currentItem()
        if item and item.flags() & Qt.ItemFlag.ItemIsEnabled:
            self.chosen = item.data(Qt.ItemDataRole.UserRole)
            self.accept()
