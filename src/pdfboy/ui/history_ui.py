"""Kroky zpět a znovu na liště: tlačítka s rozbalovacím seznamem kroků, aby bylo vidět, kde v historii jsem.
Nic se neztrácí: když po kroku zpět udělám novou úpravu, kroky „znovu“ se odloží jako větev a jdou vrátit."""
from __future__ import annotations

from PySide6.QtWidgets import QMenu, QToolButton

from .ops import plural

STEPS = ("krok", "kroky", "kroků")

SHOWN = 15


def _jump(win, tab, n: int):
    """n < 0: tolik kroků zpět; n > 0: tolik kroků znovu."""
    done = 0
    for _ in range(abs(n)):
        if not (tab.vdoc.undo() if n < 0 else tab.vdoc.redo()):
            break
        done += 1
    if done:
        tab.refresh()
        tab.view.viewport().update()
        win.update_ui()
        made, ahead = tab.vdoc.history()
        win.statusBar().showMessage(f"{'Vráceno' if n < 0 else 'Znovu'}: {done} {'krok' if done == 1 else 'kroky' if done < 5 else 'kroků'}. "
                                    f"Jsi na kroku {len(made)} z {len(made) + len(ahead)}; nic se neztratilo.", 6000)


def _switch(win, tab):
    n = tab.vdoc.switch_branch()
    tab.refresh()
    tab.view.viewport().update()
    win.update_ui()
    win.statusBar().showMessage(f"Odložená větev je zpět, pod „Znovu“ má {plural(n, *STEPS)}. Tu, ve které jsi byl, jsem odložila místo ní.", 8000)


def _fill(win, menu: QMenu, back: bool):
    menu.clear()
    tab = win.tab()
    if not tab:
        return
    made, ahead = tab.vdoc.history()
    steps = list(reversed(made)) if back else ahead
    for k, label in enumerate(steps[:SHOWN], 1):
        menu.addAction(f"{k}.  {label}", lambda _c=False, n=k: _jump(win, tab, -n if back else n))
    if len(steps) > SHOWN:
        menu.addAction(f"… všech {len(steps)} kroků", lambda _c=False: _jump(win, tab, -len(steps) if back else len(steps)))
    if not steps:
        menu.addAction("(žádný krok)").setEnabled(False)
    menu.addSeparator()
    menu.addAction(f"Jsi na kroku {len(made)} z {len(made) + len(ahead)}").setEnabled(False)
    lost = tab.vdoc.branch()
    if lost and not back:
        menu.addSeparator()
        menu.addAction(f"Vrátit odloženou větev ({len(lost)}: {lost[0]}{' …' if len(lost) > 1 else ''})", lambda _c=False: _switch(win, tab))


def buttons(win) -> list[QToolButton]:
    out = []
    for back, text, cid, tip in ((True, "↶ Zpět", "edit.undo", "Krok zpět (Ctrl+Z). Šipka vedle ukáže seznam kroků."),
                                 (False, "↷ Znovu", "edit.redo", "Krok znovu (Ctrl+Y). Šipka vedle ukáže seznam kroků i odloženou větev.")):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        b.clicked.connect(win.cmd[cid].trigger)
        m = QMenu(b)
        m.aboutToShow.connect(lambda menu=m, bk=back: _fill(win, menu, bk))
        b.setMenu(m)
        out.append(b)
    win.undo_btn, win.redo_btn = out
    return out


def refresh(win, tab):
    """Stav tlačítek; a jednou oznámí, že kroky „znovu“ byly odloženy, ne zahozeny."""
    made, ahead = tab.vdoc.history() if tab else ([], [])
    lost = tab.vdoc.branch() if tab else []
    win.undo_btn.setEnabled(bool(made))
    win.redo_btn.setEnabled(bool(ahead) or bool(lost))
    if tab and lost and getattr(tab, "_branch_seen", None) != id(tab.vdoc._branch):
        tab._branch_seen = id(tab.vdoc._branch)
        if not ahead:
            win.statusBar().showMessage(f"Udělal jsi novou úpravu po kroku zpět: {plural(len(lost), *STEPS)} „Znovu“ jsem odložila, ne zahodila. "
                                        "Vrátit to jde v nabídce u tlačítka Znovu.", 9000)
