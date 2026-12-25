"""Víc oken téhož programu: dokument jde vytáhnout do vlastního okna, třeba na druhý monitor, a zase vrátit (D-113).

Okna běží v jednom procesu. Společné mají nastavení, zkopírované strany a záchranu neuložené práce a týž soubor se neotevře dvakrát.
Při přesunu se nic neukládá ani nenačítá: dokument přejde celý, i s neuloženými úpravami a kroky zpět."""
from __future__ import annotations

import base64
import os

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from . import dialogs, job as jobs
from .doctab import DocTab

AWAY = 50                    # o kolik bodů mimo pruh záložek se musí myš dostat, aby to nebylo jen neklidné přesouvání v něm
STEP = 40                    # o kolik se posune další okno, aby nezakrylo to předchozí
REST_MS = 10_000             # zavřené okno ještě chvíli existuje: doběhnou jeho časovače, teprve pak se uvolní
CARRY = ("mtime", "told_mtime", "_xfa", "_note_dismissed", "_ocr_dismissed")       # co o dokumentu ví záložka: verze na disku, zavřené pruhy


class Shared:
    """Co mají okna jednoho programu společné."""

    def __init__(self):
        self.windows: list = []                                    # otevřená okna v pořadí, jak vznikla
        self.keeper = None                                         # záchrana neuložené práce (ui/recovery_ui.py)
        self.page_clip: dict | None = None                         # zkopírované strany (ui/ops_tabs.py)
        self.clip_watched = False                                  # sleduje se schránka? (od prvního zkopírování stran)
        self.saved_over: dict = {}                                 # soubory přepsané v této relaci (ui/ops.py)
        self.kept: dict = {}                                       # přepsaný soubor → kopie jeho původní verze (ui/ops.py)
        self.server = None                                         # tudy přijdou soubory otevřené v Průzkumníku (app.py)
        self.leaving = False                                       # program končí, co se má příště otevřít, už je zapsané

    def clip_changed(self) -> None:
        """Ve schránce je něco jiného: zkopírované strany z paměti pryč."""
        from .ops_tabs import clip
        clip(self)


def tabs(win) -> list[DocTab]:
    """Otevřené dokumenty všech oken."""
    return [t for w in win.shared.windows for t in w.all_tabs()]


def others(win) -> list:
    """Ostatní okna, naposled použité první."""
    return sorted((w for w in win.shared.windows if w is not win), key=lambda w: -w.used)


def front(shared: Shared):
    """Okno, se kterým člověk pracoval naposled."""
    return max(shared.windows, key=lambda w: w.used, default=None)


def lift(win) -> None:
    win.setWindowState((win.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
    win.raise_()
    win.activateWindow()


def name(win) -> str:
    tab = win.tab()
    more = win.tabs.count() - 1
    return (tab.vdoc.name if tab else "Průzkumník" if win.tabs.count() else "prázdné okno") + (f" a další ({more})" if more > 0 else "")


def refresh(win) -> None:
    """Přibylo nebo ubylo okno: příkazy na přesun záložky platí jen, když je kam."""
    for w in win.shared.windows:
        w.update_ui()


# ---------- otevření, umístění a přesun ----------
def another(win, at: QPoint | None = None):
    """Nové okno téhož programu. `at` = místo na obrazovce, kam člověk pustil záložku."""
    new = type(win)(win.cfg, win.shared)
    _place(new, win, at)
    new.show()
    lift(new)
    refresh(win)
    return new


def _place(new, win, at: QPoint | None) -> None:
    """Kam s oknem: kam záložku pustili; jinak tam, kde vytažené okno bylo minule; jinak na monitor, na kterém ještě žádné není."""
    rest = [w for w in win.shared.windows if w is not new]
    if at is None and new.placed:
        while any((w.pos() - new.pos()).manhattanLength() < STEP // 2 for w in rest):
            new.move(new.pos() + QPoint(STEP, STEP))
        return
    free = next((s for s in QGuiApplication.screens() if all(w.screen() is not s for w in rest)), None) if at is None else None
    screen = (QGuiApplication.screenAt(at) if at is not None else free) or win.screen()
    area = screen.availableGeometry()
    size = win.normalGeometry().size().boundedTo(area.size())
    if at is not None:
        corner = at - QPoint(160, STEP)
    elif free is not None:
        corner = area.center() - QPoint(size.width() // 2, size.height() // 2)
    else:
        corner = win.normalGeometry().topLeft() + QPoint(STEP, STEP)
    new.resize(size)
    new.move(max(area.left(), min(corner.x(), area.right() - size.width())), max(area.top(), min(corner.y(), area.bottom() - size.height())))
    if win.isMaximized() and screen is not win.screen():
        new.setWindowState(new.windowState() | Qt.WindowState.WindowMaximized)


def move(tab: DocTab, to, index: int = -1) -> DocTab | None:
    """Přesune dokument do okna `to` (na místo `index`, jinak na konec). Vrací jeho novou záložku; None = teď to nejde."""
    win = tab.win
    if to is win:
        return tab
    if _stays(tab):
        return None
    win.cmd.finish_typing()                                        # rozepsané pole a název záložky patří do dokumentu
    state, organizer, jumps = tab.state(), tab.organizer(), (tab.view.history, tab.view.hpos)
    new = to.add_tab(tab.vdoc)                                     # napřed přidat, pak odebrat: kdyby to selhalo, dokument zůstane, kde byl
    vars(new).update({k: v for k, v in vars(tab).items() if k in CARRY})
    win.release(tab)
    if 0 <= index < to.tabs.count() - 1:
        to.tabs.tabBar().moveTab(to.tabs.indexOf(new), index)
    new.apply_state(state)
    new.view.history, new.view.hpos = jumps
    new.set_organizer(organizer)
    if new.path:
        to.watcher.addPath(new.path)
    lift(to)
    to.update_ui()
    if not win.tabs.count():                                       # okno, ze kterého odešel poslední dokument, by zůstalo prázdné
        close_empty(win)
    return new


def _stays(tab: DocTab) -> bool:
    """Dokument, který se právě čte nebo má otevřený dialog, zůstává, kde je: výsledek patří do okna, které ho spustilo."""
    win = tab.win
    if (jobs.running(win) or {}).get("tab") is tab:
        why = "se právě čte nebo převádí. Přesuň ho, až to skončí."
    elif any(d.isVisible() and d.isModal() for d in win.findChildren(QDialog)):
        why = "má otevřený dialog. Napřed ho zavři."
    else:
        return False
    for w in win.shared.windows:                                   # přesun mohlo chtít i druhé okno (dva dokumenty vedle sebe)
        w.statusBar().showMessage(f"„{tab.vdoc.name}“ {why}", 8000)
    return True


def move_out(win, tab: DocTab | None = None, at: QPoint | None = None) -> DocTab | None:
    """Dokument do nového okna."""
    tab = tab or win.tab()
    if tab is None:
        return None
    if win.tabs.count() < 2:
        win.statusBar().showMessage("Tenhle dokument už má okno sám pro sebe.", 6000)
        return None
    return None if _stays(tab) else move(tab, another(win, at))


def move_other(win, tab: DocTab | None = None) -> DocTab | None:
    """Dokument do druhého okna; když jich je víc, do toho naposled použitého."""
    tab, rest = tab or win.tab(), others(win)
    return move(tab, rest[0]) if tab and rest else None


def close_empty(win) -> None:
    """Zavře okno, ve kterém nic nezbylo. Až po návratu z události: volá se i z jeho vlastních nabídek a záložek."""
    if len(win.shared.windows) > 1:
        QTimer.singleShot(0, win, lambda: win.tabs.count() or len(win.shared.windows) < 2 or win.close())


# ---------- zavírání a co se má příště otevřít ----------
def may_close(some: list) -> bool:
    """Smějí se okna zavřít? Zeptá se jednou na všechny neuložené dokumenty a potom na úpravy v oknech převodu."""
    from . import convert_ui, ops
    for w in some:
        w.cmd.finish_typing()                                      # rozepsané pole: napřed zapsat, pak se ptát na uložení
    dirty = [t for w in some for t in w.all_tabs() if t.vdoc.dirty]
    answer = dialogs.save_changes(dirty[0].win, [t.vdoc.name for t in dirty]) if dirty else "discard"
    if answer == "save":
        for t in dirty:
            t.win.tabs.setCurrentWidget(t)
            if not ops.save_over(t.win, asked=True):
                return False
    return answer != "cancel" and all(convert_ui.close_all(w) for w in some)


def quit_all(win) -> bool:
    """Konec programu. Zeptá se za všechna okna předem, takže zrušený dotaz nechá otevřené všechno."""
    every = list(win.shared.windows)
    if not may_close(every):
        return False
    remember(win)
    win.shared.leaving = True
    for w in reversed(every):
        w.close()
    return True


def closed(win) -> None:
    """Okno se zavřelo a jiné zůstalo: uvolní se, až doběhnou jeho časovače."""
    shared = win.shared
    refresh(shared.windows[0])

    def free():
        nonlocal win
        win.deleteLater()
        win = None
    QTimer.singleShot(REST_MS, QApplication.instance(), free)


def remember(win, without=None) -> bool:
    """Zapíše do stavu programu, které dokumenty jsou ve kterém okně. Vrací, jestli se to od minula změnilo."""
    groups = [(w, [t.path for t in w.all_tabs() if t.path]) for w in win.shared.windows if w is not without]
    groups = [g for g in groups if g[1]] or [(win, [])]
    state, extra = win.cfg.state, groups[1:]
    same = groups[0][1] == state.get("session") and [d for _w, d in extra] == [x.get("docs") for x in _saved(win.cfg)]
    state["session"] = groups[0][1]
    state["windows"] = [{"docs": docs, "geometry": geometry(w)} for w, docs in extra]
    return not same


def _saved(cfg) -> list[dict]:
    saved = cfg.state.get("windows", [])
    return [x for x in saved if isinstance(x, dict) and isinstance(x.get("docs"), list)] if isinstance(saved, list) else []


def restore(win) -> None:
    """Dokumenty, které byly naposled ve vlastních oknech. Volá se, až když je hlavní okno vidět."""
    for x in _saved(win.cfg):
        docs = [p for p in x["docs"] if isinstance(p, str) and os.path.isfile(p)]
        if docs and not win.shared.leaving:
            new = another(win)
            set_geometry(new, x.get("geometry"))
            for p in docs:
                new.open_path(p)
            if not new.tabs.count():                               # mezitím otevřené jinde nebo nečitelné
                close_empty(new)
    lift(win)


def geometry(win) -> str:
    return base64.b64encode(bytes(win.saveGeometry())).decode()


def set_geometry(win, saved) -> bool:
    """Vrátí okno na zapamatované místo (monitor, který mezitím zmizel, nahradí Qt jiným)."""
    try:
        return bool(saved) and win.restoreGeometry(QByteArray(base64.b64decode(saved)))
    except (TypeError, ValueError):
        return False


# ---------- záložka vytažená myší ----------
class TearOff(QObject):
    """Záložka vytažená z pruhu: puštěná jinde dostane vlastní okno, nad jiným oknem programu přejde do něj. Co se stane, říká popisek
    u myši; návrat na pruh tažení zruší. Pořadí záložek v pruhu mění dál QTabBar, tenhle filtr jeho události jen sleduje."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.tab: DocTab | None = None
        self.sign: QLabel | None = None

    def eventFilter(self, bar, e):
        kind = e.type()
        if kind == QEvent.Type.MouseButtonPress:
            plain = e.button() == Qt.MouseButton.LeftButton and e.modifiers() == Qt.KeyboardModifier.NoModifier
            w = self.win.tabs.widget(bar.tabAt(e.position().toPoint())) if plain else None
            self.tab = w if isinstance(w, DocTab) else None
        elif kind == QEvent.Type.MouseMove and self.tab is not None:
            self._say(e.globalPosition().toPoint())
        elif kind == QEvent.Type.MouseButtonRelease and self.tab is not None:
            tab, self.tab, at = self.tab, None, e.globalPosition().toPoint()
            if self.sign is not None:
                self.sign.hide()
            if self._out(at):                                      # až po návratu z události, tažení musí nejdřív ukončit QTabBar
                QTimer.singleShot(0, lambda: self.win.guarded("Dokument se nepodařilo přesunout", drop, tab, at))
        elif kind == QEvent.Type.Hide and self.sign is not None:
            self.sign.hide()
        return False

    def _out(self, at: QPoint) -> bool:
        bar, win = self.win.tabs.tabBar(), self.win
        strip = QRect(win.mapToGlobal(QPoint(0, 0)).x(), bar.mapToGlobal(QPoint(0, 0)).y(), win.width(), bar.height())
        return not strip.adjusted(-AWAY, -AWAY, AWAY, AWAY).contains(at)

    def _say(self, at: QPoint) -> None:
        if not self._out(at):
            if self.sign is not None:
                self.sign.hide()
            return
        if self.sign is None:
            self.sign = QLabel(None, Qt.WindowType.ToolTip | Qt.WindowType.WindowTransparentForInput)
            self.sign.setObjectName("vytazena")
            self.sign.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        over, doc = under(self.win, at), self.tab.vdoc.name
        self.sign.setText(f"Pustit: „{doc}“ přejde do okna „{name(over)}“" if over else
                          f"Pustit: „{doc}“ dostane vlastní okno" if self.win.tabs.count() > 1 else "Pustit: okno se přesune sem")
        self.sign.adjustSize()
        self.sign.move(at + QPoint(16, 22))
        self.sign.show()


def under(win, at: QPoint):
    """Jiné okno programu, které je na tomhle místě obrazovky vidět."""
    top = QApplication.topLevelAt(at)
    return top if top is not win and top in win.shared.windows else None


def drop(tab: DocTab, at: QPoint) -> DocTab | None:
    """Záložka puštěná mimo svůj pruh na místě `at` obrazovky."""
    win = tab.win
    over = under(win, at)
    if over is not None:
        bar = over.tabs.tabBar()
        return move(tab, over, bar.tabAt(bar.mapFromGlobal(at)) if bar.isVisible() else -1)
    if win.tabs.count() > 1:
        return move_out(win, tab, at)
    _place(win, win, at)                                           # jediná záložka: s ní se přesune celé okno
    return tab
