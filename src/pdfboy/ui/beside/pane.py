"""Pravá polovina okna: druhý otevřený dokument, společný posun a zvětšení, rozdíly textu.

Vlevo zůstává aktuální záložka se vším, co umí. Vpravo je další zobrazení dokumentu jiné záložky a slouží ke čtení: text jde označit
a zkopírovat, odkazy fungují, upravuje se po prohození polovin. Vlastní kopie dokumentu nevzniká, takže neuložené úpravy
jsou vidět v obou polovinách a zavřením poloviny se nic neztratí."""
from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMenu, QSplitter, QToolButton, QVBoxLayout, QWidget

from ...core import textdiff
from .. import glyphs, link_ui, theme, windows
from ..ops import plural
from ..view import PageView
from . import ask_file
from .diffs import Differences

LINE = 0.25              # v jaké části výšky okna se poloviny srovnávají (tam se čte)
AGAIN = 900              # za jak dlouho po úpravě se rozdíly spočítají znovu (ms)
NARROW = 500             # pod touto šířkou se záhlaví zkrátí, aby druhá polovina neroztahovala okno
OTHER = "Otevřít jiný soubor…"


def _names(tabs) -> list[str]:
    """Jména dokumentů do výběru; u stejných i složka, ve které leží."""
    plain = [t.title() for t in tabs]
    return [n if plain.count(n) == 1 or not t.path else f"{n}   ({os.path.basename(os.path.dirname(t.path))})"
            for n, t in zip(plain, tabs)]


class _Pick(QComboBox):
    """Výběr dokumentu; v moderním vzhledu se šipkou nakreslenou stejně jako ostatní ikony (tu z šablony stylů Qt kreslí po svém)."""

    def paintEvent(self, e):
        super().paintEvent(e)
        if theme.modern():
            p = QPainter(self)
            glyphs.draw(p, QRectF(self.width() - 21, (self.height() - 15) / 2, 15, 15), "down", QColor(theme.c["ink2"]))
            p.end()


class Pane(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.tab = None                                            # záložka, jejíž dokument je vpravo; None = zavřeno
        self.left = None                                           # záložka vlevo
        self.sync = True                                           # přání uživatele; platí jen pro dva různé dokumenty
        self.offset = 0.0                                          # o kolik je pravý dokument dál (ve stranách)
        self.align = textdiff.Aligned()
        self._busy = self._held = self._dock = self._narrow = False
        self._place = (0, 0.0)
        self._shown: tuple = ()
        self._revs: tuple = ()
        self.view = PageView(win.renderer)
        self.view.readonly = True
        self.view.spot_addresses = win.cfg.get("links.text")
        v = self.view
        v.verticalScrollBar().valueChanged.connect(lambda _v: self.moved(v))
        v.horizontalScrollBar().valueChanged.connect(lambda _v: self.moved(v))
        v.zoomChanged.connect(lambda: self.zoomed(v))
        v.pageChanged.connect(lambda _i: self._say_page())
        v.statusText.connect(lambda s: win.statusBar().showMessage(s, 6000) if s else win.statusBar().clearMessage())
        v.linkActivated.connect(lambda i, ln: win.guarded("Odkaz nejde otevřít", link_ui.follow, win, self, i, ln))
        v.menuRequested.connect(lambda pos: self.menu().exec(pos))
        self.foot = Differences(self.compare_look, lambda text: win.statusBar().showMessage(text, 5000))
        self.foot.ready.connect(self._compared)
        self.foot.chosen.connect(self.go)
        self.foot.hide()
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.view)
        self.split.addWidget(self.foot)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._header())
        lay.addWidget(self.split, 1)
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(AGAIN)
        self._again.timeout.connect(self._compare)
        self.setAcceptDrops(True)
        self.setMinimumWidth(380)
        self.hide()

    def _header(self) -> QWidget:
        self.head = QWidget()
        self.head.setObjectName("vedle_hlava")
        lay = QHBoxLayout(self.head)
        lay.setContentsMargins(8, 2, 6, 2)
        lay.setSpacing(4)
        self.pick = _Pick()
        self.pick.setToolTip("Který dokument je vpravo")
        self.pick.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pick.setMinimumContentsLength(8)
        self.pick.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.pick.activated.connect(self._picked)
        self.page = QLabel("")
        self.b_sync = self._button("Posouvat společně", "Obě poloviny se posouvají a zvětšují zároveň. Když nesedí, vypni to, posuň "
                                   "jednu z nich a zapni to znovu.", self.set_sync, check=True)
        self.b_sync.setChecked(True)
        self.b_diff = self._button("Rozdíly", "Porovná text obou dokumentů a vyznačí, co je jen vlevo, jen vpravo a co se liší",
                                   self.set_diffs, check=True)
        self.b_swap = self._button("Prohodit", "Dokument zprava půjde doleva, kde se dá upravovat", lambda _on: self.swap())
        close = self._button("", "Zavřít druhou polovinu (dokument zůstane otevřený v záložce)", lambda _on: self.shut())
        close.setIcon(glyphs.icon("close"))
        close.setIconSize(QSize(14, 14))
        lay.addWidget(self.pick, 1)
        for w in (self.page, self.b_sync, self.b_diff, self.b_swap, close):
            lay.addWidget(w)
        return self.head

    def _button(self, text: str, tip: str, fn, check: bool = False) -> QToolButton:
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(check)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(fn)
        return b

    @property
    def vdoc(self):
        return self.view.vdoc

    @property
    def path(self) -> str:
        """Soubor vpravo (odkazy v něm na jiné soubory se počítají od jeho složky)."""
        return self.tab.path if self.tab else ""

    # ---------- otevření a zavření ----------
    def open_file(self, path: str) -> bool:
        """Soubor vpravo: otevře se jako další záložka, ale vlevo zůstane, co tam je."""
        front = self.win.tabs.currentWidget()
        self._held = True
        try:
            tab = self.win.open_path(path)
            if tab is not None and tab.win is not self.win:        # byl otevřený v jiném okně: vedle se ukáže, jen když přejde sem
                tab = windows.move(tab, self.win)
            self.win.tabs.setCurrentWidget(front)
        finally:
            self._held = False
        return tab is not None and self.open_tab(tab)

    def open_tab(self, tab) -> bool:
        """Dokument záložky vpravo. První otevření zároveň schová boční panel, dva dokumenty potřebují místo na šířku."""
        if self.win.tab() is None:                                 # vpředu je Průzkumník
            return False
        first = self.tab is None
        self.left = self.win.tab()
        self.show_doc(tab)
        if first:
            self.foot.hide()
            self._dock = not self.win.dock.isHidden()
            if self._dock:
                self._hide_dock(True)
            self.win.pages.setMinimumWidth(240)                    # jinak drží šířku úvodní strana, i když není vidět, a okno by se roztáhlo
            self.show()
            w = max(2, self.win.split.width())
            self.win.split.setSizes([w // 2, w - w // 2])
            QTimer.singleShot(0, self.settle)
        self.win.update_ui()
        return True

    def _hide_dock(self, hide: bool):
        """Schování kvůli místu není přání uživatele, do nastavení se nezapíše."""
        self.win.dock_quiet = True
        self.win.dock.setVisible(not hide)
        self.win.dock_quiet = False

    def show_doc(self, tab, at: tuple | None = None):
        """Vymění dokument vpravo; ukáže se místo `at` (strana, díl), jinak to, kde se v něm četlo naposled."""
        self.tab = tab
        v, like = self.view, (self.left or tab).view
        self._busy = True
        v.marks = None
        v.mode, v.fit, v.zoom = like.mode, like.fit, like.zoom
        v.set_doc(tab.vdoc, *(at or tab.view.location()))
        self._busy = False
        self._joined()

    def shut(self, quiet: bool = False):
        """Zavře druhou polovinu; dokument zůstává otevřený ve své záložce."""
        if self.tab is None:
            return
        self._again.stop()
        self.foot.forget()
        self.b_diff.setChecked(False)
        self.align = textdiff.Aligned()
        for view in (self.left.view if self.left else None, self.view):
            if view is not None:
                view.marks = None
        focus = self.view.hasFocus()
        self.tab, self.left = None, None
        self.view.set_doc(None)
        self.hide()
        self.win.pages.setMinimumWidth(0)
        if self._dock and self.win.dock.isHidden() and not self.win._closing:
            self._hide_dock(False)
        self._dock = False
        if quiet:                                                  # zavírá se záložka: zbytek okna obnoví ten, kdo ji zavírá
            return
        self.win.update_ui()
        now = self.win.tab()
        if now is not None:
            now.view.viewport().update()
            if focus:
                now.view.setFocus()

    # ---------- co hlásí hlavní okno ----------
    def tab_changed(self):
        """Vlevo je jiná záložka. Když je to dokument z pravé poloviny, poloviny se prohodí a dvojice zůstane vidět."""
        if self._held or self.tab is None:
            return
        new = self.win.tab()
        self.setVisible(new is not None)                           # Průzkumník má pro sebe celé okno
        if new is None or new is self.left:
            return
        was, self.left = self.left, new
        if was is not None:
            was.view.marks = None
        if new is self.tab and was is not None:
            self._busy = True
            new.view.goto(*self.view.location(), record=False)
            self._busy = False
            self.show_doc(was)
        else:
            self._joined()

    def tab_gone(self, tab):
        """Záložka se zavírá, její dokument hned nato také: dál se kreslit nesmí."""
        if self.tab is None:
            return
        self.foot.forget()
        if self._held:                                             # znovu načítaný soubor: za chvíli přijde nová záložka
            if tab is self.tab:
                self.view.set_doc(None)
        elif tab in (self.tab, self.left):
            self.shut(quiet=True)

    def pause(self):
        """Okno mění záložku za nově načtenou (soubor se na disku změnil)."""
        self._place, self._held = self.view.location(), True

    def resume(self, old, new):
        self._held = False
        if self.tab is None:
            return
        if self.left is old:
            self.left = new
        if self.tab is old:
            self.show_doc(new, self._place)
        else:
            self._joined()

    def refresh(self):
        """Po každé změně v okně (update_ui): jména dokumentů, stav tlačítek a úpravy v některé z polovin."""
        if self.tab is None or self._held or self.left is None:
            return
        tabs = self.win.all_tabs()
        names = _names(tabs)
        shown = (tuple(names), tabs.index(self.tab) if self.tab in tabs else -1)
        if shown != self._shown:
            self._shown = shown
            self.pick.clear()
            self.pick.addItems(names)
            self.pick.insertSeparator(len(names))
            self.pick.addItem(OTHER)
            self.pick.setCurrentIndex(shown[1])
        two = self.left is not self.tab
        for b in (self.b_sync, self.b_diff, self.b_swap):
            b.setEnabled(two)
        self._say_page()
        revs = (self.left.vdoc.rev, self.tab.vdoc.rev)
        if revs != self._revs:
            self._revs = revs
            self.view.forget_text()
            self.view.viewport().update()
            if self.b_diff.isChecked():
                self._clear_marks()                                # do nového porovnání by ukazovaly vedle
                self._again.start()

    def _say_page(self):
        n = self.tab.vdoc.page_count if self.tab else 0
        self.page.setText(f"{min(self.view.current + 1, n)} / {n}")

    # ---------- výběr dokumentu ----------
    def _picked(self, k: int):
        tabs = self.win.all_tabs()
        if k < len(tabs):
            if tabs[k] is not self.tab:
                self.open_tab(tabs[k])
            return
        self._shown = ()                                           # výběr se vrátí na dokument, který vpravo opravdu je
        path = ask_file(self.win)
        if path:
            self.win.guarded("Soubor se nepodařilo otevřít", self.open_file, path)
        self.refresh()

    def swap(self):
        """Pravý dokument doleva a levý doprava, každý na místě, kde právě je."""
        if self.tab is not None and self.left is not None and self.left is not self.tab:
            self.win.tabs.setCurrentWidget(self.tab)               # zbytek udělá tab_changed

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if len(paths) != 1 or not os.path.isfile(paths[0]):        # složka nebo víc souborů: jako kdekoli jinde v okně
            self.win.dropEvent(e)
            return
        e.acceptProposedAction()
        QTimer.singleShot(0, lambda: self.win.guarded("Soubor se nepodařilo otevřít", self.open_file, paths[0]))

    def menu(self) -> QMenu:
        m = QMenu(self)
        m.addAction("Kopírovat označený text\tCtrl+C", self.copy).setEnabled(self.view.sel_range() is not None)
        m.addAction("Vybrat vše", self.view.select_all)
        m.addSeparator()
        m.addAction("Prohodit poloviny a upravovat tenhle dokument", self.swap).setEnabled(self.left is not self.tab)
        m.addAction("Zavřít druhou polovinu", self.shut)
        return m

    def copy(self, lines: bool = False) -> bool:
        text = self.view.selected_text(lines=lines, out=True)
        if text:
            QGuiApplication.clipboard().setText(text)
            self.win.statusBar().showMessage(f"Zkopírováno z dokumentu vpravo: {plural(len(text), 'znak', 'znaky', 'znaků')}.", 3500)
        return bool(text)

    # ---------- společný posun a zvětšení ----------
    def linked(self) -> bool:
        return bool(self.sync and self.tab and self.left and self.left is not self.tab and not self.isHidden()
                    and not self.left.organizer())

    def line(self) -> int:
        """Kolik pixelů pod horním okrajem se poloviny srovnávají."""
        return round(LINE * min(self.view._vsize()[1], self.left.view._vsize()[1]))

    def _here(self, view) -> float:
        """Co je v místě srovnání: strana a díl její výšky jako jedno číslo."""
        i, f = view.spot(self.line()) or (0, 0.0)
        return i + min(1.0, f)

    def _apart(self) -> float:
        """O kolik stran je pravý dokument teď dál. Měří se u horního okraje, ten zůstane i po změně velikosti a zvětšení;
        proužek nad stranou (při každém zvětšení jinak velký) se nepočítá."""
        (i, f), (j, g) = self.left.view.location(), self.view.location()
        return j + max(0.0, g) - i - max(0.0, f)

    def _joined(self):
        """Poloviny od teď patří k sobě tak, jak právě stojí; se zapnutými rozdíly se srovnají podle textu."""
        self._clear_marks()
        self._revs = (self.left.vdoc.rev, self.tab.vdoc.rev) if self.left and self.tab else ()
        self.align, self.offset = textdiff.Aligned(), 0.0
        if self.left is None or self.left is self.tab:
            self.foot.stop()
            self._show_foot(False)
            return
        self.offset = self._apart()
        if self.b_diff.isChecked():
            self._show_foot(True)
            self._compare()

    def set_sync(self, on: bool):
        self.sync = on
        self.b_sync.setChecked(on)
        if on and self.left is not None:
            self.offset = 0.0 if self.align.old else self._apart()
            self.follow(self.left.view)

    def moved(self, view):
        """Jedna polovina se posunula: druhá jde s ní. Posun, který dělá samo okno při změně velikosti, se nepočítá."""
        if not self._busy and not view.laying and self.linked() and view in (self.left.view, self.view):
            self.follow(view)

    def follow(self, view):
        back = view is self.view
        other = self.left.view if back else self.view
        down = self.line()
        if view.spot(down) is None or not other._rects:
            return
        x = self._here(view)
        y = self.align.there(x - self.offset, True) if back else self.align.there(x) + self.offset
        i = max(0, min(int(y), len(other._rects) - 1))
        bar, bar2 = view.horizontalScrollBar(), other.horizontalScrollBar()
        self._busy = True
        try:
            other.set_spot(i, y - i, down)
            if bar.maximum() > 0:
                bar2.setValue(round(bar2.maximum() * bar.value() / bar.maximum()))
        finally:
            self._busy = False

    def zoomed(self, view):
        if self._busy or not self.linked() or view not in (self.left.view, self.view):
            return
        other = self.left.view if view is self.view else self.view
        self._busy = True
        try:
            if view.fit:
                if other.fit != view.fit:
                    other.set_fit(view.fit)
            elif other.fit or abs(other.zoom - view.zoom) > 1e-6:
                other.set_zoom(view.zoom)
        finally:
            self._busy = False
        self.follow(view)

    def set_mode(self, mode: str):
        """Jedna strana, nebo dvě vedle sebe: obě poloviny stejně."""
        if self.tab is not None and self.view.mode != mode:
            self._busy = True
            self.view.set_mode(mode)
            self._busy = False
            self.settle()

    def settle(self):
        """Po otevření a po změně velikosti: strany obou polovin začínají ve stejné výšce a místa zůstávají srovnaná."""
        if self.tab is None or self.left is None or self.isHidden():
            return
        if not self.left.organizer():
            top = self.left.view.mapTo(self.win.split, QPoint(0, 0)).y()
            if 0 < top != self.head.height():
                self.head.setFixedHeight(top)
        if self.linked():
            self.follow(self.left.view)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        narrow = self.width() < NARROW
        if narrow != self._narrow:
            self._narrow = narrow
            self.page.setVisible(not narrow)
            self.b_sync.setText("Společně" if narrow else "Posouvat společně")
        QTimer.singleShot(0, self.settle)

    # ---------- rozdíly ----------
    def set_diffs(self, on: bool):
        self.b_diff.setChecked(on)
        self._show_foot(on)
        if on:
            self._compare()
        else:
            self._again.stop()
            self.foot.stop()
            self._joined()
        self.win.update_ui()

    def _show_foot(self, on: bool):
        if on and self.foot.isHidden():
            h = max(300, self.split.height())
            self.split.setSizes([h - h // 4, h // 4])
        self.foot.setVisible(on)

    def _compare(self):
        if self.tab is not None and self.left is not None and self.left is not self.tab and self.b_diff.isChecked():
            self.foot.start(self.left.vdoc, self.tab.vdoc)

    def _compared(self):
        self.align, self.offset = self.foot.align, 0.0
        self._paint()
        if self.linked():
            self.follow(self.left.view)
        self.win.statusBar().showMessage(self.foot.message, 6000)
        self.win.update_ui()

    def _clear_marks(self):
        for view in (self.left.view if self.left else None, self.view):
            if view is not None and view.marks:
                view.marks = None
                view.viewport().update()

    def _paint(self):
        self.left.view.marks, self.view.marks = self.foot.marks()
        self.left.view.viewport().update()
        self.view.viewport().update()

    def count(self) -> int:
        return len(self.foot.changes) if self.tab is not None else 0

    def go(self, k: int):
        """Ukáže rozdíl v obou polovinách ve stejné výšce."""
        ch = self.foot.changes[k]
        self.left.set_organizer(False)
        down = self.line()
        self._busy = True
        try:
            for view, spots, at in ((self.left.view, ch.old, ch.at[0]), (self.view, ch.new, ch.at[1])):
                page, y = (spots[0][0], spots[0][1][1]) if spots else at
                if page < view.vdoc.page_count:
                    view.set_spot(page, y / view.vdoc.page_size(page)[1], down)
        finally:
            self._busy = False
        self._paint()

    def step(self, n: int):
        """Další nebo předchozí rozdíl; poprvé od místa, kde se právě čte."""
        here = self._here(self.left.view) + 1e-3
        spots = [(c.old[0][0], c.old[0][1][1]) if c.old else c.at[0] for c in self.foot.changes]
        left = self.left.vdoc                                      # po smazání stran platí staré rozdíly, než se spočítají znovu
        places = [p + (y / left.page_size(p)[1] if p < left.page_count else 0) for p, y in spots]
        first = next((k for k, x in enumerate(places) if x >= here), 0) if n > 0 else \
            next((k for k in reversed(range(len(places))) if places[k] < here - 2e-3), len(places) - 1)
        self.foot.step(n, first)

    def compare_look(self):
        from .. import tools_ui
        self.win.guarded("Porovnání se nepodařilo", tools_ui.compare_look, self.win, None, self.tab.vdoc)
