"""Oprava textu v okně (E, pravé tlačítko): text odstavce nebo řádku, na který se kliklo, v políčku k přepsání (D-073, D-121)."""
from __future__ import annotations

from PySide6.QtCore import QPoint
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import QButtonGroup, QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QRadioButton, QStackedWidget, QVBoxLayout

from ..core import onscan, retype
from . import annot_ui, dialogs

NOTHING = "Na tomhle místě není žádný text. Je-li strana naskenovaná, napřed ji nech přečíst (Přečíst sken)."
INTRO = "Přepiš, co je potřeba. Slova, kterých se oprava netýká, zůstanou přesně, jak jsou."


def ways(vdoc, row: int, rects: list) -> list[dict]:
    """Co jde na tomhle místě opravit: [celý odstavec, jen řádek], nebo jen řádek, když odstavcem není. Prázdné = není tu text."""
    line = retype.text_at(vdoc, row, rects)
    if not line:
        return []
    whole = retype.text_at(vdoc, row, rects, whole=True)
    return [whole, line] if whole["whole"] else [line]


def fix(win, tab, row: int, rects: list):
    """Zeptá se na nové znění a přepíše ho na straně. Když oprava nejde udělat, okno se vrátí i s tím, co už bylo napsané."""
    options = ways(tab.vdoc, row, rects)
    if not options:
        annot_ui._msg(win, NOTHING)
        return None
    words = [(line["dir"], w) for line in options[-1]["blocks"] for w in line["words"]]
    if len(onscan.unprinted(tab.vdoc.load(row), words)) == len(words):
        annot_ui._msg(win, str(onscan.InPicture()), 15000)
        return None
    pick, text = int(len(options) > 1 and win.cfg.state.get("fix_line", False)), None
    while True:
        pick, text = _ask(win, tab, options, pick, text)
        if text is None or text == options[pick]["text"]:
            return None
        try:
            res = retype.replace_text(tab.vdoc, options[pick], text)
            break
        except Exception as e:
            dialogs.error(win, "Text nejde opravit", str(e))
            if annot_ui.text_hook is not None:
                return None
    tab.view.clear_selection()
    annot_ui._after_edit(win, tab)
    note = f" {res['pozn']}" if res["pozn"] else ""
    annot_ui._msg(win, f"Text opraven.{note} Vrátit jde přes Ctrl+Z, na disk se zapíše až uložením.", 15000)
    return res


def _ask(win, tab, options: list[dict], pick: int, text: str | None) -> tuple[int, str | None]:
    """(která možnost, nové znění, nebo None při stornu)"""
    if annot_ui.text_hook is not None:
        return pick, annot_ui.text_hook("Opravit text")
    box = FixDialog(win, options, pick, text)
    row = options[0]["row"]
    tab.view.show_edited(row, options[box.pick()]["area"])
    box.group.idToggled.connect(lambda n, on: on and tab.view.show_edited(row, options[n]["area"]))
    try:
        box.beside(tab.view, tab.view.on_screen(row, options[0]["area"]))
        done = box.exec() == QDialog.DialogCode.Accepted
    finally:
        tab.view.show_edited()
    if done and len(options) > 1:
        win.cfg.state["fix_line"] = bool(box.pick())
    return box.pick(), box.text() if done else None


class FixDialog(QDialog):
    """Políčko s textem. Patří-li řádek k odstavci, jde přepnout mezi celým odstavcem a řádkem; každá možnost si drží svoje rozepsané znění."""

    def __init__(self, parent, options: list[dict], pick: int = 0, text: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("Opravit text")
        self.setMinimumWidth(420)
        self.resize(680, 300 if len(options) > 1 else 210)
        lay = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.pages, self.group = QStackedWidget(), QButtonGroup(self)
        lay.addWidget(self.pages, 1)
        many = options[-1]["text"].count("\n")
        names = ("Celý odstavec: řádky se podle nového textu znovu zalomí", "Jen označené řádky" if many else "Jen tenhle řádek: ostatní zůstanou, kde jsou")
        for n, found in enumerate(options):
            edit = QPlainTextEdit(text if text is not None and n == pick else found["text"])
            edit.setTabChangesFocus(True)
            cursor, (a, b) = edit.textCursor(), found["at"] if text is None or n != pick else (len(text), len(text))
            cursor.setPosition(a)
            cursor.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
            edit.setTextCursor(cursor)
            self.pages.addWidget(edit)
            if len(options) > 1:
                radio = QRadioButton(names[n])
                self.group.addButton(radio, n)
                lay.addWidget(radio)
        self.group.idToggled.connect(lambda n, on: on and self._turn(n))
        if len(options) > 1:
            self.group.button(pick).setChecked(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Opravit")
        ok.setToolTip("Ctrl+Enter")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Storno")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        for key in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(key), self, activated=self.accept)
        self.pages.currentWidget().setFocus()

    def _turn(self, n: int):
        self.pages.setCurrentIndex(n)
        self.pages.currentWidget().setFocus()

    def pick(self) -> int:
        return self.pages.currentIndex()

    def text(self) -> str:
        return self.pages.currentWidget().toPlainText()

    def beside(self, view, spot):
        """Postaví okno pod opravovaný text, a když tam není místo, nad něj, ať je vidět, co se opravuje."""
        port, size = view.viewport(), self.size()
        top, bottom = (port.mapToGlobal(QPoint(0, y)).y() for y in (max(0, spot.top()), min(port.height(), spot.bottom())))
        area = (view.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        x = min(max(area.left() + 8, port.mapToGlobal(QPoint(spot.left(), 0)).x()), area.right() - size.width() - 8)
        if bottom + 16 + size.height() + 40 < area.bottom():
            self.move(x, bottom + 16)
        elif top - size.height() - 56 > area.top():
            self.move(x, top - size.height() - 56)
