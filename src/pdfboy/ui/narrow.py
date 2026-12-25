"""Úzké okno, třeba na půl obrazovky: co se nevejde, zkrátí se. Horní lišta nejdřív schová popisky (od méně důležitých), pak zúží pole
příkazů a nakonec vynechá mezery a tlačítka, která zastoupí kolečko myši a nabídka; hledání a příkazy zůstanou na očích.
Spodní řádek kláves zkrátí popisky. Dřív řádek kláves držel okno na 951 bodech a hledání mizelo pod šipkou už pod 1 480 body."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QPushButton, QSizePolicy, QToolButton

FIRST = ("file.explorer", "file.print")                            # popisky, bez kterých se člověk obejde nejdřív
SPARE = ("view.zoom_out", "view.zoom_in", "view.fit_page")         # zvětšení umí Ctrl+kolečko, pole s procenty a nabídka Zobrazení
WITH_TEXT = Qt.ToolButtonStyle.ToolButtonTextBesideIcon
ONLY_ICON = Qt.ToolButtonStyle.ToolButtonIconOnly


class FKey(QPushButton):
    """Tlačítko spodního řádku: popisek se zkrátí podle místa, celý zůstane v nápovědě."""

    def __init__(self, text: str):
        super().__init__(text)
        self.full = text
        self.setSizePolicy(QSizePolicy.Policy.Preferred, self.sizePolicy().verticalPolicy())     # smí se i zmenšit

    def _hint(self, size, text: str):
        fm = self.fontMetrics()
        size.setWidth(size.width() - fm.horizontalAdvance(self.text()) + fm.horizontalAdvance(text))
        return size

    def sizeHint(self):
        return self._hint(super().sizeHint(), self.full)           # podle celého popisku, i když je zrovna zkrácený

    def minimumSizeHint(self):
        return self._hint(super().minimumSizeHint(), self.full.split()[0] + " …")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fm = self.fontMetrics()
        room = self.width() - (self.sizeHint().width() - fm.horizontalAdvance(self.full))
        self.setText(fm.elidedText(self.full, Qt.TextElideMode.ElideRight, max(0, room)))
        self.setToolTip("" if self.text() == self.full else self.full)


class Fitter(QObject):
    """Hlídá šířku horní lišty a volí stupeň úspory: 0 = všechno s popisky, 1 a 2 = ubývají popisky, 3 = úzké pole příkazů,
    4 = bez mezer, 5 = i bez tlačítek zvětšení."""
    LEVELS = 6

    def __init__(self, win):
        super().__init__(win)
        self.win, self.tb, self.level, self.need, self.busy = win, win.toolbar, 0, {}, False
        self.gaps = [a for a in self.tb.actions() if a.isSeparator() and a is not win.menu_sep_act]
        for a in (*self.gaps, win.menu_sep_act):                   # jinak se do nich v úzkém okně rozlije volné místo a zešednou
            w = self.tb.widgetForAction(a)
            w.setMaximumWidth(max(1, w.sizeHint().width()))
        texts = [b for b in self.tb.findChildren(QToolButton) if b.toolButtonStyle() == WITH_TEXT]
        less = [self.tb.widgetForAction(win.cmd[c]) for c in FIRST] + [b for b in texts if b.defaultAction() is None]
        self.labels = (less, [b for b in texts if b not in less])
        self.field = (win.palette_btn.text(), win.palette_btn.width(), win.zoom_box.width())
        row = self.tb.actions()
        self.spare = [(win.cmd[c], row[row.index(win.cmd[c]) + 1]) for c in SPARE]
        self.tb.installEventFilter(self)

    def eventFilter(self, _obj, e):
        if e.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.ActionChanged) and not self.busy and self.tb.isVisible():
            self.busy = True
            try:
                self.fit()
            finally:
                self.busy = False
        return False

    def fit(self):
        key = self.win.menu_btn_act.isVisible()                    # bez řádku nabídek přibude na lištu tlačítko ☰
        if key not in self.need:                                   # kolik který stupeň potřebuje, stačí změřit jednou
            wide = []
            for n in range(self.LEVELS):
                self.set(n)
                self.tb.layout().invalidate()
                wide.append(self.tb.sizeHint().width())
            self.need[key] = wide
        self.set(next((n for n, w in enumerate(self.need[key]) if w <= self.tb.width()), self.LEVELS - 1))

    def set(self, level: int):
        if level == self.level:
            return
        self.level, win = level, self.win
        for n, group in enumerate(self.labels, 1):
            for b in group:
                b.setToolButtonStyle(WITH_TEXT if level < n else ONLY_ICON)
        text, wide, zoom = self.field
        win.palette_btn.setText(text if level < 3 else "Příkazy")
        win.palette_btn.setFixedWidth(wide if level < 3 else 104)
        for a in self.gaps:
            a.setVisible(level < 4)
        for a in win.zoom_box.lineEdit().actions():                # šipka v poli zvětšení
            a.setVisible(level < 5)
        win.zoom_box.setFixedWidth(zoom if level < 5 else 60)
        for act, before in self.spare:
            if level < 5 and act not in self.tb.actions():
                self.tb.insertAction(before, act)
            elif level == 5:
                self.tb.removeAction(act)
