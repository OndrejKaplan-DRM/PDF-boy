"""Úvodní stránka bez dokumentu: nápověda a seznam naposledy otevřených souborů."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from .. import APP_NAME, __version__
from . import menus


def build(win) -> QListWidget:
    w = QListWidget()
    w.itemActivated.connect(lambda it: win.open_path(it.data(Qt.ItemDataRole.UserRole)))
    w.itemClicked.connect(lambda it: it.data(Qt.ItemDataRole.UserRole) and win.open_path(it.data(Qt.ItemDataRole.UserRole)))
    w.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    w.customContextMenuRequested.connect(lambda pos: menus.welcome_menu(win, w.itemAt(pos), w.mapToGlobal(pos)))
    QShortcut(QKeySequence(Qt.Key.Key_Delete), w, context=Qt.ShortcutContext.WidgetShortcut,
              activated=lambda: menus.welcome_remove(win, w.currentItem()))
    return w


def fill(win):
    win.welcome.clear()
    head = QListWidgetItem(f"{APP_NAME} {__version__} — přetáhni sem PDF, nebo stiskni Ctrl+O.  Příkazy: F10.")
    head.setFlags(Qt.ItemFlag.NoItemFlags)
    win.welcome.addItem(head)
    rec = [p for p in win.cfg.state.get("recent", []) if os.path.isfile(p)]
    if rec:
        sep = QListWidgetItem("Naposledy otevřené:")
        sep.setFlags(Qt.ItemFlag.NoItemFlags)
        win.welcome.addItem(sep)
    for p in rec[:25]:
        it = QListWidgetItem(f"   {os.path.basename(p)}     —  {os.path.dirname(p)}")
        it.setToolTip("Enter nebo klik otevře; Delete nebo pravé tlačítko odebere ze seznamu (soubor zůstane).")
        it.setData(Qt.ItemDataRole.UserRole, p)
        win.welcome.addItem(it)
