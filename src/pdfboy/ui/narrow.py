"""Úzké okno, třeba na půl obrazovky: co se nevejde, zkrátí se. Horní lišta nejdřív schová popisky (od méně důležitých), pak zúží pole
příkazů a nakonec vynechá mezery a tlačítka, která zastoupí kolečko myši a nabídka; hledání a příkazy zůstanou na očích.
Spodní řádek kláves zkrátí popisky a ze stavového řádku zmizí méně důležité údaje. Dřív řádek kláves držel okno na 951 bodech a hledání
mizelo pod šipkou už pod 1 480 body."""
from __future__ import annotations

from contextlib import contextmanager

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QToolButton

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

    def sizeHint(self):
        """Podle celého popisku, i když je zrovna zkrácený."""
        size, fm = super().sizeHint(), self.fontMetrics()
        shown = self.text() or "XXXX"                              # tlačítko bez textu si Qt měří, jako by na něm bylo tohle
        size.setWidth(size.width() - fm.horizontalAdvance(shown) + fm.horizontalAdvance(self.full))
        return size

    def minimumSizeHint(self):
        size, fm = self.sizeHint(), self.fontMetrics()             # ne z předka: ten se ptá zpátky sizeHint a nejmenší šířka by rostla
        size.setWidth(size.width() - fm.horizontalAdvance(self.full) + fm.horizontalAdvance(self.full.split()[0] + " …"))
        return size

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fm = self.fontMetrics()
        room = self.width() - (self.sizeHint().width() - fm.horizontalAdvance(self.full))
        self.setText(fm.elidedText(self.full, Qt.TextElideMode.ElideRight, max(0, room)))
        self.setToolTip("" if self.text() == self.full else self.full)


class Part(QLabel):
    """Údaj ve stavovém řádku. Okno kvůli němu nesmí zůstat široké: co se nevejde, o tom rozhodne Status."""

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(0)
        return size


class Status(QObject):
    """Stavový řádek: v úzkém okně a při delší zprávě programu ustoupí údaje od nejméně důležitých, číslo strany zůstane."""
    ORDER = ("time", "ver", "fsize", "size", "zoom", "files", "notes", "flags")
    GAP = 6                                                        # mezera mezi údaji
    EDGE = 24                                                      # úchyt v rohu okna a okraj

    def __init__(self, win):
        super().__init__(win)
        self.bar, self.lbl = win.statusBar(), win.lbl
        self.bar.installEventFilter(self)
        self.bar.messageChanged.connect(lambda _text: self.fit())

    def eventFilter(self, _obj, e):
        if e.type() == QEvent.Type.Resize:
            self.fit()
        return False

    def fit(self):
        text = self.bar.currentMessage()
        room = self.bar.width() - self.EDGE - (self.bar.fontMetrics().horizontalAdvance(text) + 2 * self.GAP if text else 0)
        wide = {k: lab.sizeHint().width() + self.GAP for k, lab in self.lbl.items() if lab.text()}
        for k in self.ORDER:
            if sum(wide.values()) <= room:
                break
            wide.pop(k, None)
        for k, lab in self.lbl.items():
            lab.setVisible(k in wide)


class Fitter(QObject):
    """Hlídá šířku horní lišty a volí stupeň úspory: 0 = všechno s popisky, 1 a 2 = ubývají popisky, 3 = úzké pole příkazů,
    4 = bez mezer, 5 = i bez tlačítek zvětšení."""
    LEVELS = 6

    def __init__(self, win):
        super().__init__(win)
        self.win, self.tb, self.level, self.busy = win, win.toolbar, 0, False
        self.field = (win.palette_btn.text(), win.palette_btn.width(), win.zoom_box.width())
        self.read()
        self.tb.installEventFilter(self)

    @contextmanager
    def changing(self):
        """Tlačítka na liště se skrývají nebo vracejí (ui/mybar.py): po celou dobu platí stupeň 0 a podle šířky se srovná až výsledek.
        Každá změna by jinak srovnala lištu hned uprostřed, za výchozí by se pak vzala už zkrácená a popisky by se nevrátily."""
        self.busy = True
        try:
            self.set(0)
            yield
            self.read()
        finally:
            self.busy = False
        self.refit()

    def read(self):
        """Co na liště je. Volá se jen ve stupni 0."""
        win, row, self.need = self.win, self.tb.actions(), {}
        self.gaps = [a for a in row if a.isSeparator() and a.isVisible() and a is not win.menu_sep_act]
        for a in (*self.gaps, win.menu_sep_act):                   # jinak se do nich v úzkém okně rozlije volné místo a zešednou
            w = self.tb.widgetForAction(a)
            w.setMaximumWidth(max(1, w.sizeHint().width()))
        texts = [b for b in map(self.tb.widgetForAction, row) if isinstance(b, QToolButton) and b.toolButtonStyle() == WITH_TEXT]
        less = [b for b in texts if b.defaultAction() is None or b.defaultAction().objectName() in FIRST]
        self.labels = (less, [b for b in texts if b not in less])
        self.spare = [(win.cmd[c], row[row.index(win.cmd[c]) + 1]) for c in SPARE if win.cmd[c] in row]

    def eventFilter(self, _obj, e):
        if e.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.ActionChanged):
            self.refit()
        return False

    def refit(self):
        if not self.busy and self.tb.isVisible():
            self.busy = True
            try:
                self.fit()
            finally:
                self.busy = False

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
        for act, before in reversed(self.spare):                   # od konce: další tlačítko v řadě už na liště je
            if level < 5 and act not in self.tb.actions():
                self.tb.insertAction(before, act)
            elif level == 5:
                self.tb.removeAction(act)
