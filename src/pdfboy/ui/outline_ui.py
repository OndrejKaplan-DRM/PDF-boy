"""Panel Osnova: záložky dokumentu, jak budou v uloženém souboru, a jejich úpravy (D-104).

Klik skočí na místo, kam záložka vede. Upravuje se tlačítky dole, pravým tlačítkem nebo tažením myší a název se přepisuje rovnou
v řádku. Strom sám nic nepřesouvá: každá úprava jde do dokumentu (`core/outline_edit.py`) a strom se podle něj naplní znovu, takže
ukazuje totéž i po kroku zpět."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QHBoxLayout, QLineEdit, QMenu, QPushButton, QSizePolicy,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core import outline, outline_edit

NUMBER, ROW = Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole   # pořadí v osnově; strana v dokumentu
NONE = "(dokument nemá záložky)"
At = QAbstractItemView.DropIndicatorPosition


class Tree(QTreeWidget):
    """Strom, který při puštění přetažené záložky jen řekne, kam patří: (co, vedle které, kam vůči ní)."""
    moved = Signal(int, int, str)

    def dropEvent(self, e):
        to, held = self.itemAt(e.position().toPoint()), self.currentItem()
        where = {At.OnItem: "into", At.AboveItem: "over"}.get(self.dropIndicatorPosition(), "under")
        if to is not None and where == "under" and to.isExpanded() and to.childCount():
            where = "first"                                        # čára je hned pod rozbalenou záložkou, nad její první podřízenou
        e.setDropAction(Qt.DropAction.CopyAction)                  # při přesunu by Qt řádek po puštění smazalo samo
        e.accept()
        if held is not None:                                       # cizí tažení (soubor z Průzkumníka) sem Qt vůbec nepustí
            QTimer.singleShot(0, lambda a=held.data(0, NUMBER), b=to.data(0, NUMBER) if to is not None else -1: self.moved.emit(a, b, where))


class OutlinePanel(QWidget):
    """Osnova (záložky) dokumentu; u sloučeného dokumentu osnova každého zdroje."""
    jump = Signal(int, float)                                      # strana a výška na ní (0 = nahoře)

    def __init__(self, win):
        super().__init__()
        self.win, self.vdoc, self.marks, self._busy, self.rev = win, None, [], False, 0
        self.tree = Tree()
        self.tree.setHeaderHidden(True)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.b_add, self.b_name, self.b_del = QPushButton("Přidat"), QPushButton("Upravit"), QPushButton("Smazat")
        lay, row = QVBoxLayout(self), QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        row.setContentsMargins(6, 6, 6, 6)
        for b, fn, tip in ((self.b_add, self.add, "Nová záložka na místo, které je vidět; označený text se stane jejím názvem"),
                           (self.b_name, self.rename, "Přepsat název; cíl a pořadí jsou v nabídce pravého tlačítka, pořadí jde měnit i tažením"),
                           (self.b_del, self.remove, "Smazat záložku i s tím, co je pod ní")):
            b.setToolTip(tip)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)          # tři tlačítka nesmí rozšířit úzký panel
            b.clicked.connect(lambda _checked=False, fn=fn: win.guarded("Osnovu nejde upravit", fn))
            row.addWidget(b)
        lay.addWidget(self.tree)
        lay.addLayout(row)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemActivated.connect(self._clicked)
        self.tree.itemChanged.connect(self._typed)
        self.tree.currentItemChanged.connect(lambda *_: self._buttons())
        self.tree.customContextMenuRequested.connect(lambda pos: self.menu(pos).popup(self.tree.viewport().mapToGlobal(pos)))
        self.tree.moved.connect(lambda k, to, where: win.guarded("Záložku nejde přesunout", self.drop, k, to, where))
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.tree, self.remove, context=Qt.ShortcutContext.WidgetShortcut)
        self._buttons()

    # ---------- naplnění ----------
    def fill(self, vdoc):
        """Naplní strom znovu; rozbalené větve, vybraná záložka a místo, kam je strom odrolovaný, u téhož dokumentu zůstanou."""
        self.finish()
        items, same, at = self.items(), vdoc is self.vdoc, self.tree.verticalScrollBar().value()
        was = {self._key(m): it.isExpanded() for m, it in zip(self.marks, items)} if same else {}
        now = self._key(self.marks[self.number()]) if same and self.number() >= 0 else None
        try:
            listed = outline.shown(vdoc) if vdoc is not None else []
        except Exception:                                          # poškozená osnova nesmí zabránit otevření dokumentu
            listed = []
        self.vdoc, self.marks, self._busy, self.rev = vdoc, [m for m, _row in listed], True, vdoc.rev if vdoc else 0
        self.tree.clear()
        above: list[QTreeWidgetItem] = []
        for k, (m, row) in enumerate(listed):
            item = QTreeWidgetItem([m.title or "(bez názvu)"])
            item.setData(0, ROW, row)
            item.setData(0, NUMBER, k)
            item.setToolTip(0, f"strana {row + 1}" if row >= 0 else m.web or "nevede na žádnou stranu")
            if row < 0:
                item.setForeground(0, self.palette().placeholderText())
            del above[m.level - 1:]
            (above[-1].addChild if above else self.tree.addTopLevelItem)(item)
            item.setExpanded(was.get(self._key(m), len(above) < (1 if vdoc.opened else 2)))
            above.append(item)
            if now == self._key(m):
                self.tree.setCurrentItem(item)
        if not listed and vdoc is not None:
            empty = QTreeWidgetItem([NONE])
            empty.setDisabled(True)
            self.tree.addTopLevelItem(empty)
        self._busy = False
        if same:
            self.tree.doItemsLayout()                              # rozsah posuvníku se jinak spočítá až později
            self.tree.verticalScrollBar().setValue(at)
        self._buttons()

    @staticmethod
    def _key(m):
        return m.own if m.own[1] else (m.title, m.page, m.at)

    def items(self) -> list[QTreeWidgetItem]:
        """Řádky stromu v pořadí osnovy."""
        out, todo = [], [self.tree.topLevelItem(k) for k in reversed(range(self.tree.topLevelItemCount()))]
        while todo:
            it = todo.pop()
            if it.data(0, NUMBER) is not None:
                out.append(it)
            todo += [it.child(k) for k in reversed(range(it.childCount()))]
        return out

    def number(self) -> int:
        """Pořadí vybrané záložky v osnově, nebo −1."""
        it = self.tree.currentItem()
        k = it.data(0, NUMBER) if it is not None else None
        return -1 if k is None else k

    def pick(self, k: int):
        items = self.items()
        if items:
            it = items[max(0, min(k, len(items) - 1))]
            up = it.parent()
            while up is not None:
                up.setExpanded(True)
                up = up.parent()
            self.tree.setCurrentItem(it)
            self.tree.scrollToItem(it)

    def _buttons(self):
        self.b_add.setEnabled(self.vdoc is not None and self.vdoc.page_count > 0)
        for b in (self.b_name, self.b_del):
            b.setEnabled(self.number() >= 0)

    def _clicked(self, it, _col=0):
        k, row = it.data(0, NUMBER), it.data(0, ROW)
        if k is not None and row >= 0:
            if self.rev != self.vdoc.rev:                          # ořez a nová velikost strany cíl posunou; strom se kvůli tomu znovu neplní
                self.marks, self.rev = [m for m, _row in outline.shown(self.vdoc)], self.vdoc.rev
            self.jump.emit(row, outline_edit.height(self.vdoc, self.marks[k], row))

    # ---------- úpravy ----------
    def _done(self, k: int, text: str = ""):
        """Po úpravě: naplnit strom, vybrat záložku a říct, co se stalo."""
        self.win.doc_changed(self.win.tab())
        self.pick(k)
        if text:
            self.win.statusBar().showMessage(text, 7000)

    def _here(self) -> tuple[str, int, pymupdf.Point]:
        """(název, strana, místo na ní) pro novou záložku: začátek označeného textu, jinak horní okraj toho, co je vidět."""
        tab = self.win.tab()
        view, vdoc = tab.view, tab.vdoc
        if tab.organizer():
            row = (tab.target_rows() or [0])[0]
            return "", row, pymupdf.Point(0, 0) * ~vdoc.to_view(row)
        chosen = view.sel_range()
        if chosen and (rects := view.sel_rects(chosen[0][0])):
            return view.selected_text(lines=False), chosen[0][0], rects[0].tl
        row, high = view.location()
        if row != view.current:                                    # nahoře je vidět už jen konec předchozí strany
            row, high = view.current, 0.0
        return "", row, pymupdf.Point(0, max(0.0, high) * vdoc.page_size(row)[1]) * ~vdoc.to_view(row)

    def add(self, under: bool = False):
        """Nová záložka; název se dá hned přepsat (Enter potvrdí, Esc nechá navržený)."""
        if not self.b_add.isEnabled():
            return
        self.show_card()
        title, row, point = self._here()
        self._done(outline_edit.add(self.vdoc, title, row, point, self.number() if under else -1))
        self.rename()

    def show_card(self):
        self.win.side.setCurrentWidget(self)
        self.win.dock.show()

    def _chosen(self) -> int:
        """Vybraná záložka; když žádná není, řekne to."""
        self.show_card()
        if self.number() < 0:
            self.win.statusBar().showMessage("Nejdřív v panelu Osnova klikni na záložku.", 7000)
        return self.number()

    def rename(self):
        if self._chosen() >= 0:
            it, self._busy = self.tree.currentItem(), True
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
            self._busy = False
            self.tree.editItem(it, 0)

    def editor(self) -> QLineEdit | None:
        """Políčko, ve kterém se zrovna přepisuje název (zavřená Qt chvíli drží skrytá)."""
        return next((x for x in self.tree.findChildren(QLineEdit) if not x.isHidden()), None)

    def finish(self):
        """Rozepsaný název se vezme dřív, než příkaz něco udělá (uložení, zavření) nebo než se strom naplní znovu."""
        line = self.editor()
        if line is not None and not self._busy:
            self.tree.commitData(line)
            self.tree.closeEditor(line, QAbstractItemDelegate.EndEditHint.NoHint)

    def _typed(self, it, _col):
        """Dopsaný název. Strom se přitom nestaví znovu, protože editor řádku ještě běží."""
        k = it.data(0, NUMBER)
        if self._busy or k is None:
            return
        changed = outline_edit.rename(self.vdoc, k, it.text(0))
        self.marks, self._busy = [m for m, _row in outline.shown(self.vdoc)], True
        it.setText(0, self.marks[k].title)                         # prázdný název se nevezme, vrátí se ten původní
        self._busy = False
        if changed:
            self.win.update_ui()

    def aim(self):
        k = self._chosen()
        if k >= 0:
            _title, row, point = self._here()
            outline_edit.aim(self.vdoc, k, row, point)
            self._done(k, f"Záložka teď vede na stranu {row + 1}.")

    def remove(self):
        k = self._chosen()
        if k >= 0:
            n = outline_edit.remove(self.vdoc, k)
            self._done(k, "Záložka je smazaná. Vrátí ji Ctrl+Z." if n == 1 else f"Smazáno i s podřízenými: {n}. Vrátí je Ctrl+Z.")

    def step(self, way: str):
        k = outline_edit.step(self.vdoc, self.number(), way)
        self._done(k) if k >= 0 else self.win.statusBar().showMessage("Tímhle směrem už záložku posunout nejde.", 7000)

    def drop(self, k: int, to: int | None, where: str):
        k = outline_edit.move(self.vdoc, k, *outline_edit.beside(self.vdoc, -1 if to is None else to, where))
        if k >= 0:
            self._done(k, "Záložka je přesunutá. Vrátí ji Ctrl+Z.")       # přetáhnout ji jde i omylem

    def menu(self, pos) -> QMenu:
        it, m = self.tree.itemAt(pos), QMenu(self)
        if it is None or it.data(0, NUMBER) is None:
            m.addAction("Přidat záložku na místo, které vidím", self.add).setEnabled(self.b_add.isEnabled())
            return m
        self.tree.setCurrentItem(it)
        for text, fn in (("Upravit název", self.rename), ("Nastavit cíl na místo, které vidím", self.aim),
                         ("Přidat záložku pod tuhle", lambda: self.add(True)), (None, None),
                         ("Posunout výš", lambda: self.step("up")), ("Posunout níž", lambda: self.step("down")),
                         ("Zařadit pod předchozí", lambda: self.step("in")), ("O úroveň výš", lambda: self.step("out")), (None, None),
                         ("Smazat", self.remove)):
            if text is None:
                m.addSeparator()
            else:
                m.addAction(text, lambda fn=fn: self.win.guarded("Osnovu nejde upravit", fn))
        return m


def register(win):
    c, g = win.cmd.add, "Osnova (záložky)"
    c("outline.add", "Přidat záložku do osnovy", lambda: win.outline.add(), "Ctrl+B", group=g)
    c("outline.rename", "Upravit název záložky v osnově", lambda: win.outline.rename(), group=g)
    c("outline.aim", "Nastavit cíl záložky v osnově na místo, které vidím", lambda: win.outline.aim(), group=g)
    c("outline.remove", "Smazat záložku z osnovy", lambda: win.outline.remove(), group=g)
