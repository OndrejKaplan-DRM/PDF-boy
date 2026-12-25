"""Dva dokumenty vedle sebe a porovnání jejich textu (Zobrazení → Dva dokumenty vedle sebe, Nástroje → Porovnat s jiným PDF).

Okno se dá otevřít bez tohohle balíčku: načte se až při prvním použití a do té doby je `win.beside` None."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QFileDialog

from .. import dialogs


def ask_file(win) -> str:
    """Soubor do druhé poloviny; prázdný text = nic."""
    if dialogs.path_hook is not None:
        return dialogs.path_hook("Druhý dokument vedle", "")
    from ..mainwin import OPEN_FILTER
    tab = win.tab()
    start = os.path.dirname(tab.path) if tab and tab.path else win.cfg.state.get("last_dir", "")
    return QFileDialog.getOpenFileName(win, "Druhý dokument vedle", start, OPEN_FILTER)[0]


def other_tab(win):
    """Otevřený dokument, který byl vpředu naposled před tím, který je tam teď."""
    now = win.tab()
    return max((t for t in win.all_tabs() if t is not now), key=lambda t: t.seen, default=None)


def show(win, path: str | None = None, diffs: bool = False, tab=None):
    """Otevře druhou polovinu okna: se záložkou `tab`, se souborem `path`, jinak s naposled čteným dalším dokumentem; když
    žádný jiný otevřený není, zeptá se na soubor. Vrací polovinu, nebo None (není co ukázat, zrušený dotaz)."""
    if win.tab() is None:
        return None
    pane = win.beside
    if pane is None or pane.tab is None or path or tab:
        tab = tab or (None if path else other_tab(win))
        if tab is None and not path:
            path = ask_file(win)
            if not path:
                win.update_ui()                                    # zaškrtnutí v nabídce zase zmizí
                return None
        if pane is None:
            from .pane import Pane
            pane = win.beside = Pane(win)
            win.split.addWidget(pane)
        if not (pane.open_file(path) if tab is None else pane.open_tab(tab)):
            win.update_ui()
            return None
    if diffs:
        pane.set_diffs(True)
    return pane


def toggle(win, on: bool):
    if on:
        win.guarded("Druhou polovinu se nepodařilo otevřít", show, win)
    elif win.beside is not None:
        win.beside.shut()
