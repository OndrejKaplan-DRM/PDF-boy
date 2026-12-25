"""Vlastní tlačítka: připnout jde kterýkoli příkaz a pravým tlačítkem ho zase odebrat (D-082).

V moderním vzhledu stojí v levém pruhu pod nástroji, kde je místo; horní lišta je na displeji T460 plná a tlačítko navíc by
skončilo schované. V klasickém vzhledu jsou na konci lišty. Výchozí tlačítka zůstávají, kde byla."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QToolButton

from . import glyphs
from .commands import Palette

MAX = 8                                                            # tolik se jich na T460 vejde do pruhu nad „Nástroje“
SHORT = 22                                                         # delší názvy se na tlačítku zkrátí po celých slovech


def attach(win) -> None:
    """Zavolá se jednou po stavbě lišt: zapamatuje si, co je na nich od výroby, a přidá připnutá tlačítka."""
    win.bar_fixed = {a.objectName() for a in win.toolbar.actions() if a.objectName()}
    win.bar_mine = []
    for bar in {win.toolbar, _bar(win)}:
        more = bar.findChild(QToolButton, "qt_toolbar_ext_button")
        if more is not None:
            more.setToolTip("Další tlačítka, která se sem nevešla")
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(lambda pos, b=bar: menu(win, b.actionAt(pos)).exec(b.mapToGlobal(pos)))
    fill(win)


def _bar(win):
    return getattr(win, "tool_rail", None) or win.toolbar


def chosen(win) -> list[str]:
    """Připnuté příkazy v pořadí; co program už nezná nebo co je na liště od výroby, se přeskočí."""
    saved = win.cfg.state.get("buttons", [])
    return [c for c in saved if c in win.cmd.actions and c not in win.bar_fixed][:MAX] if isinstance(saved, list) else []


def _label(text: str) -> str:
    text = text.replace("&", "").rstrip("…").split(" (")[0]
    if len(text) <= SHORT:
        return text
    return text[:SHORT + 1].rsplit(" ", 1)[0].rstrip(":,/ ") + "…"


def _button(win, cid: str) -> QAction:
    """Tlačítko příkazu. Vlastní akce, ne ta z nabídek: písmenová ikona patří jen sem."""
    act, bar = win.cmd[cid], _bar(win)
    name = _label(act.text())
    icon = act.icon() if not act.icon().isNull() else glyphs.icon("text:" + name[:2])
    b = QAction(icon, name, bar)
    b.setObjectName(cid)
    keys = win.cmd.keys_of(cid).split(", ")[0]
    b.setToolTip(act.text().replace("&", "").rstrip("…") + (f" ({keys})" if keys else "") + "\nVlastní tlačítko, pravým ho odebereš.")
    b.setEnabled(act.isEnabled())
    act.enabledChanged.connect(b.setEnabled)
    if act.isCheckable():
        b.setCheckable(True)
        b.setChecked(act.isChecked())
        act.toggled.connect(b.setChecked)
    b.triggered.connect(lambda _on=False: win.cmd.run(cid))
    return b


def fill(win) -> None:
    bar, before = _bar(win), getattr(win, "rail_gap", None)
    for act in win.bar_mine:
        bar.removeAction(act)
        act.deleteLater()
    ids = chosen(win)
    win.bar_mine = []
    if ids:
        line = QAction(bar)
        line.setSeparator(True)
        win.bar_mine = [line, *(_button(win, c) for c in ids)]
        bar.insertActions(before, win.bar_mine) if before else bar.addActions(win.bar_mine)


def _store(win, ids: list[str]) -> None:
    win.cfg.state["buttons"] = ids
    win.cfg.save_state()
    fill(win)


def pin(win, cid: str) -> bool:
    """Připne příkaz na konec lišty. False = už tam je, nebo je lišta plná."""
    ids = chosen(win)
    if cid in win.bar_fixed or cid in ids:
        win.statusBar().showMessage("Tohle tlačítko už na liště je.", 5000)
        return False
    if len(ids) >= MAX:
        win.statusBar().showMessage(f"Vejde se sem {MAX} vlastních tlačítek. Některé napřed odeber pravým tlačítkem.", 8000)
        return False
    _store(win, [*ids, cid])
    where = "V levém pruhu pod nástroji" if hasattr(win, "rail_gap") else "Na konci lišty"
    win.statusBar().showMessage(f"{where} je nové tlačítko „{_label(win.cmd[cid].text())}“. Odebereš ho pravým tlačítkem.", 9000)
    return True


def unpin(win, cid: str) -> None:
    _store(win, [c for c in chosen(win) if c != cid])


def move(win, cid: str, step: int) -> None:
    ids = chosen(win)
    k = ids.index(cid)
    to = max(0, min(len(ids) - 1, k + step))
    ids.insert(to, ids.pop(k))
    _store(win, ids)


def ask(win) -> None:
    """Výběr příkazu k připnutí: stejné hledání jako F10, jen se příkaz nespustí, ale přidá na lištu."""
    pal = Palette(win.cmd, win, pick="Které tlačítko přidat? Napiš část názvu…  (Enter přidá, Esc zavře)")
    geo = win.geometry()
    pal.move(geo.x() + (geo.width() - pal.width()) // 2, geo.y() + 80)
    if pal.exec() and pal.chosen:
        pin(win, pal.chosen)


def menu(win, act=None) -> QMenu:
    """Nabídka na pravé tlačítko nad lištou nebo pruhem."""
    m = QMenu(win)
    ids = chosen(win)
    if act is not None and act in win.bar_mine and act.objectName() in ids:
        cid, first = act.objectName(), hasattr(win, "rail_gap")
        m.addAction(f"Odebrat „{act.text()}“", lambda: unpin(win, cid))
        m.addAction("Posunout nahoru" if first else "Posunout doleva", lambda: move(win, cid, -1)).setEnabled(ids[0] != cid)
        m.addAction("Posunout dolů" if first else "Posunout doprava", lambda: move(win, cid, 1)).setEnabled(ids[-1] != cid)
        m.addSeparator()
    m.addAction("Přidat vlastní tlačítko…", lambda: QTimer.singleShot(0, lambda: ask(win)))
    if ids:
        m.addAction("Odebrat všechna vlastní tlačítka", lambda: _store(win, []))
    return m
