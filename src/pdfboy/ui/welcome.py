"""Úvodní stránka bez dokumentu: jak otevřít soubor a seznam naposledy otevřených.

V moderním vzhledu je to list papíru na ploše (stejný, jako budou stránky dokumentu); v klasickém prostý seznam."""
from __future__ import annotations

import os

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from . import menus, theme

PATH = Qt.ItemDataRole.UserRole


class _RecentRow(QStyledItemDelegate):
    """Řádek seznamu: vlevo název souboru, vpravo šedě složka (zkrácená uprostřed)."""

    def sizeHint(self, option, index):
        return QSize(200, option.fontMetrics.height() + 14)

    def paint(self, p, option, index):
        path = index.data(PATH) or ""
        r = option.rect
        if option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.c["accent_soft" if option.state & QStyle.StateFlag.State_Selected else "hover"]))
            p.setRenderHint(p.RenderHint.Antialiasing, True)
            p.drawRoundedRect(r.adjusted(0, 1, 0, -1), 6, 6)
            p.restore()
        fm = option.fontMetrics
        name = os.path.basename(path)
        left = QRect(r.left() + 10, r.top(), min(fm.horizontalAdvance(name) + 8, r.width() * 6 // 10), r.height())
        p.setPen(QColor(theme.c["ink"]))
        p.drawText(left, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, fm.elidedText(name, Qt.TextElideMode.ElideMiddle, left.width()))
        right = QRect(left.right() + 16, r.top(), r.right() - left.right() - 26, r.height())
        p.setPen(QColor(theme.c["ink2"]))
        p.drawText(right, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   fm.elidedText(os.path.dirname(path), Qt.TextElideMode.ElideMiddle, right.width()))


def _list(win) -> QListWidget:
    w = QListWidget()
    w.itemActivated.connect(lambda it: it.data(PATH) and win.open_path(it.data(PATH)))
    w.itemClicked.connect(lambda it: it.data(PATH) and win.open_path(it.data(PATH)))
    w.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    w.customContextMenuRequested.connect(lambda pos: menus.welcome_menu(win, w.itemAt(pos), w.mapToGlobal(pos)))
    QShortcut(QKeySequence(Qt.Key.Key_Delete), w, context=Qt.ShortcutContext.WidgetShortcut,
              activated=lambda: menus.welcome_remove(win, w.currentItem()))
    return w


def build(win) -> QWidget:
    """Vrátí stránku do zásobníku okna a nastaví win.welcome (seznam naposledy otevřených)."""
    win.welcome = _list(win)
    if not theme.modern():
        return win.welcome
    page = QWidget()
    page.setObjectName("uvod")
    sheet = QFrame()
    sheet.setObjectName("uvod_list")
    sheet.setMaximumWidth(660)
    lay = QVBoxLayout(sheet)
    lay.setContentsMargins(44, 40, 44, 28)
    lay.setSpacing(6)
    title = QLabel(APP_NAME)
    title.setObjectName("uvod_nadpis")
    lead = QLabel("Přetáhni sem PDF, nebo ho otevři z disku.")
    row = QHBoxLayout()
    row.setSpacing(12)
    button = QPushButton("Otevřít soubor…")
    button.setObjectName("hlavni")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(win.open_dialog)
    row.addWidget(button)
    row.addWidget(QLabel("Ctrl+O"))
    browse = QPushButton("Procházet složky")
    browse.setToolTip("Průzkumník: strom složek a náhledy PDF (Ctrl+Shift+O)")
    browse.setCursor(Qt.CursorShape.PointingHandCursor)
    browse.clicked.connect(lambda: win.show_explorer())
    row.addWidget(browse)
    row.addStretch(1)
    win.welcome_head = QLabel("Naposledy otevřené")
    win.welcome_head.setObjectName("uvod_oddil")
    win.welcome.setObjectName("uvod_seznam")
    win.welcome.setItemDelegate(_RecentRow(win.welcome))
    win.welcome.setMouseTracking(True)
    win.welcome.setFrameShape(QFrame.Shape.NoFrame)
    win.welcome_empty = QLabel("Otevřené soubory se tu budou objevovat, ať se k nim rychle vrátíš.")
    foot = QLabel(f"Všechno ostatní najdeš pod F10: stačí napsat, co chceš udělat.   Verze {__version__}")
    for w in (lead, win.welcome_empty, foot):                      # delší věta nesmí držet okno široké
        w.setWordWrap(True)
    for w in (title, lead):
        lay.addWidget(w)
    lay.addSpacing(10)
    lay.addLayout(row)
    lay.addSpacing(22)
    lay.addWidget(win.welcome_empty)
    lay.addWidget(win.welcome_head)
    lay.addWidget(win.welcome, 1)
    lay.addWidget(foot)
    outer = QHBoxLayout(page)
    outer.setContentsMargins(24, 12, 24, 0)
    outer.addStretch(1)
    outer.addWidget(sheet, 20)
    outer.addStretch(1)
    return page


def fill(win):
    win.welcome.clear()
    rec = [p for p in win.cfg.state.get("recent", []) if os.path.isfile(p)]
    if theme.modern():
        win.welcome_head.setVisible(bool(rec))
        win.welcome_empty.setVisible(not rec)
    else:
        head = QListWidgetItem(f"{APP_NAME} {__version__} — přetáhni sem PDF, nebo stiskni Ctrl+O.  Příkazy: F10.")
        head.setFlags(Qt.ItemFlag.NoItemFlags)
        win.welcome.addItem(head)
        if rec:
            sep = QListWidgetItem("Naposledy otevřené:")
            sep.setFlags(Qt.ItemFlag.NoItemFlags)
            win.welcome.addItem(sep)
    for p in rec[:25]:
        it = QListWidgetItem(os.path.basename(p) if theme.modern() else f"   {os.path.basename(p)}     —  {os.path.dirname(p)}")
        it.setToolTip(f"{p}\nEnter nebo klik otevře; Delete nebo pravé tlačítko odebere ze seznamu (soubor zůstane).")
        it.setData(PATH, p)
        win.welcome.addItem(it)
