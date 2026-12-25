"""Obecná dialogová okna: formulář ze seznamu polí, info okno, průběh."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressDialog,
                               QPushButton, QSpinBox, QStyle, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)


class Form(QDialog):
    """fields: [{"key", "label", "kind", "default", "choices", "min", "max", "suffix", "filter", "tip"}]
    kind: str | password | int | bool | choice | text | open | save | folder | note"""

    def __init__(self, parent, title: str, fields: list[dict], intro: str = "", ok_text: str = "OK"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.fields = fields
        self.widgets: dict[str, QWidget] = {}
        lay = QVBoxLayout(self)
        if intro:
            lab = QLabel(intro)
            lab.setWordWrap(True)
            lay.addWidget(lab)
        form = QFormLayout()
        lay.addLayout(form)
        for f in fields:
            kind = f.get("kind", "str")
            w: QWidget
            if kind == "note":
                lab = QLabel(f.get("label", ""))
                lab.setWordWrap(True)
                form.addRow(lab)
                continue
            if kind == "button":                              # akce mimo hodnoty formuláře (zástupci v „Odeslat do“)
                btn = QPushButton(f.get("text", ""))
                btn.clicked.connect(lambda _c=False, ff=f: ff["run"](self))
                if f.get("tip"):
                    btn.setToolTip(f["tip"])
                row = QWidget()
                h = QHBoxLayout(row)
                h.setContentsMargins(0, 0, 0, 0)
                h.addWidget(btn)
                h.addStretch(1)
                form.addRow(f.get("label", ""), row)
                continue
            if kind in ("str", "password"):
                w = QLineEdit(str(f.get("default", "")))
                if kind == "password":
                    w.setEchoMode(QLineEdit.EchoMode.Password)
            elif kind == "int":
                w = QSpinBox()
                w.setRange(f.get("min", 0), f.get("max", 99999))
                w.setValue(int(f.get("default", 0)))
                if f.get("suffix"):
                    w.setSuffix(" " + f["suffix"])
            elif kind == "bool":
                w = QCheckBox(f.get("text", ""))
                w.setChecked(bool(f.get("default", False)))
            elif kind == "choice":
                w = QComboBox()
                for value, label in f["choices"]:
                    w.addItem(label, value)
                idx = w.findData(f.get("default"))
                w.setCurrentIndex(max(0, idx))
            elif kind == "text":
                w = QPlainTextEdit(str(f.get("default", "")))
                w.setMinimumHeight(70)
                w.setMaximumHeight(120)                            # bez meze má 192 bodů a okno s jedním řádkem textu vypadá prázdné
            elif kind in ("open", "save", "folder"):
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                edit = QLineEdit(str(f.get("default", "")))
                edit.setMinimumWidth(340)
                btn = QPushButton("…")
                btn.setFixedWidth(28)
                btn.clicked.connect(lambda _c=False, e=edit, k=kind, ff=f: self._browse(e, k, ff))
                h.addWidget(edit)
                h.addWidget(btn)
                w.edit = edit                     # type: ignore[attr-defined]
            else:
                raise ValueError(kind)
            if f.get("tip"):
                w.setToolTip(f["tip"])
            self.widgets[f["key"]] = w
            form.addRow(f.get("label", ""), w)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Ok).setText(ok_text)
        box.button(QDialogButtonBox.StandardButton.Cancel).setText("Storno")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

    def _browse(self, edit: QLineEdit, kind: str, f: dict):
        start = edit.text() or f.get("start", "")
        if kind == "open":
            path, _ = QFileDialog.getOpenFileName(self, f.get("label", ""), start, f.get("filter", "PDF (*.pdf);;Vše (*)"))
        elif kind == "save":
            path, _ = QFileDialog.getSaveFileName(self, f.get("label", ""), start, f.get("filter", "PDF (*.pdf)"))
        else:
            path = QFileDialog.getExistingDirectory(self, f.get("label", ""), start)
        if path:
            edit.setText(os.path.normpath(path))

    def values(self) -> dict:
        out = {}
        for f in self.fields:
            w = self.widgets.get(f.get("key"))
            if w is None:
                continue
            kind = f.get("kind", "str")
            if kind in ("str", "password"):
                out[f["key"]] = w.text()
            elif kind == "int":
                out[f["key"]] = w.value()
            elif kind == "bool":
                out[f["key"]] = w.isChecked()
            elif kind == "choice":
                out[f["key"]] = w.currentData()
            elif kind == "text":
                out[f["key"]] = w.toPlainText()
            else:
                out[f["key"]] = w.edit.text().strip()
        return out


def ask(parent, title: str, fields: list[dict], intro: str = "", ok_text: str = "OK") -> dict | None:
    """Zobrazí formulář; vrátí hodnoty, nebo None při stornu. V testech lze nahradit (ask_hook)."""
    if ask_hook is not None:
        return ask_hook(title, fields)
    dlg = Form(parent, title, fields, intro, ok_text)
    return dlg.values() if dlg.exec() == QDialog.DialogCode.Accepted else None


ask_hook = None          # testy: funkce (title, fields) → dict | None
confirm_hook = None      # testy: funkce (title, text) → bool
save_hook = None         # testy: funkce (title, text) → "save" | "discard" | "cancel"


path_hook = None         # testy: funkce (title, default) → cesta | "" (místo dialogu Uložit jako)


def save_path(parent, title: str, default: str, ext: str) -> str:
    """Kam uložit soubor (dialog Uložit jako); prázdný řetězec = zrušeno."""
    if path_hook is not None:
        return path_hook(title, default)
    flt = {"docx": "Word (*.docx)", "xlsx": "Excel (*.xlsx)", "pdf": "PDF (*.pdf)"}.get(ext, f"*.{ext}")
    path, _ = QFileDialog.getSaveFileName(parent, title, default, flt)
    return path


def save_changes(parent, names: list[str]) -> str:
    """Zavírání s neuloženými změnami: „save“ (uložit), „discard“ (neukládat), nebo „cancel“ (zpět k dokumentu).
    Bez save_hook a s confirm_hook (starší testy) znamená True „neukládat“ a False „zpět“."""
    one = len(names) == 1
    title = "Uložit změny?"
    text = (f"„{names[0]}“ má neuložené změny." if one else "Neuložené změny mají: " + ", ".join(f"„{n}“" for n in names) + ".") + \
        "\n\nUložit je před zavřením? Původní verze zůstane vedle jako očíslovaná kopie („soubor (1).pdf“)."
    if save_hook is not None:
        return save_hook(title, text)
    if confirm_hook is not None:
        return "discard" if confirm_hook(title, text) else "cancel"
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    b_save = box.addButton("Uložit" if one else "Uložit vše", QMessageBox.ButtonRole.AcceptRole)
    b_drop = box.addButton("Neukládat", QMessageBox.ButtonRole.DestructiveRole)
    box.addButton("Zrušit", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(b_save)
    box.exec()
    hit = box.clickedButton()
    return "save" if hit is b_save else "discard" if hit is b_drop else "cancel"


def confirm(parent, title: str, text: str, yes: str = "Ano", no: str = "Ne", danger: bool = False) -> bool:
    if confirm_hook is not None:
        return bool(confirm_hook(title, text))
    box = QMessageBox(QMessageBox.Icon.Warning if danger else QMessageBox.Icon.Question, title, text, parent=parent)
    b_yes = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    b_no = box.addButton(no, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(b_no if danger else b_yes)
    box.exec()
    return box.clickedButton() is b_yes


choice_hook = None       # testy: funkce (title, text, volby) → (pořadí | None, zaškrtnuto)


def choose(parent, title: str, text: str, options: list[str], check: str = "", cancel: str = "Storno") -> tuple[int | None, bool]:
    """Otázka s pojmenovanými tlačítky a volitelným zaškrtávátkem. Vrací (pořadí zvoleného, nebo None při stornu;
    zaškrtnuto). Esc a křížek jsou storno. Starší testy s confirm_hook: True = první volba, False = storno."""
    if choice_hook is not None:
        return choice_hook(title, text, options)
    if confirm_hook is not None:
        return (0 if confirm_hook(title, text) else None), False
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    buttons = [box.addButton(o, QMessageBox.ButtonRole.AcceptRole) for o in options]
    box.addButton(cancel, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(buttons[0])
    tick = QCheckBox(check) if check else None
    if tick is not None:
        box.setCheckBox(tick)
    box.exec()
    picked = buttons.index(box.clickedButton()) if box.clickedButton() in buttons else None
    return picked, bool(tick is not None and tick.isChecked())


def info(parent, title: str, text: str, rich: bool = False, pixmap=None):
    """Oznámení bez zvuku: ikona „i“ jako obrázek, ne jako typ zprávy (ten ve Windows spustí systémový gong;
    Ondřej 2026-12-10 u O aplikaci). Chyby a varování zvuk mají dál."""
    if confirm_hook is not None:
        return
    box = QMessageBox(QMessageBox.Icon.NoIcon, title, text, QMessageBox.StandardButton.Ok, parent)
    box.setIconPixmap(pixmap or parent.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation).pixmap(40, 40)
                      if parent is not None else QPixmap())
    if rich:
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    box.exec()


def error(parent, title: str, text: str):
    if confirm_hook is not None:
        raise RuntimeError(f"{title}: {text}")
    QMessageBox.critical(parent, title, text)


class Progress:
    """Průběh dlouhé operace se stornem: for …: if not prog.step(k, n): break. Volat se smí i po tisících, překreslí se nejvýš
    pětadvacetkrát za vteřinu."""

    def __init__(self, parent, title: str, total: int = 0, stop: str = "Storno"):
        self.dlg, self._at = None, 0.0
        if confirm_hook is None:
            self.dlg = QProgressDialog(title, stop, 0, max(total, 0), parent)
            self.dlg.setWindowTitle("PDF-boy")
            self.dlg.setWindowModality(Qt.WindowModality.WindowModal)
            self.dlg.setMinimumDuration(400)

    def step(self, k: int, n: int | None = None, text: str | None = None) -> bool:
        if self.dlg is None:
            return True
        if n is not None and self.dlg.maximum() != n:
            self.dlg.setMaximum(n)
        now = time.perf_counter()
        if text:
            self.dlg.setLabelText(text)
        elif now - self._at < 0.04 and k < self.dlg.maximum():
            return not self.dlg.wasCanceled()
        self._at = now
        self.dlg.setValue(k)
        QGuiApplication.processEvents()
        return not self.dlg.wasCanceled()

    def close(self):
        if self.dlg is not None:
            self.dlg.close()


class InfoDialog(QDialog):
    """Technický rentgen dokumentu."""

    def __init__(self, parent, title: str, sections, deep_fn=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 620)
        self.sections = sections
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Vlastnost", "Hodnota"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(True)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tree)
        row = QHBoxLayout()
        b_copy = QPushButton("Kopírovat vše")
        b_copy.clicked.connect(self.copy_all)
        row.addWidget(b_copy)
        if deep_fn is not None:
            b_deep = QPushButton("Spočítat, co zabírá místo")
            b_deep.clicked.connect(lambda: (self.fill(deep_fn()), b_deep.setEnabled(False)))
            row.addWidget(b_deep)
        row.addStretch(1)
        b_close = QPushButton("Zavřít")
        b_close.clicked.connect(self.accept)
        b_close.setDefault(True)
        row.addWidget(b_close)
        lay.addLayout(row)
        self.fill(sections)

    def fill(self, sections):
        self.sections = sections
        self.tree.clear()
        for title, rows in sections:
            top = QTreeWidgetItem([title, ""])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.tree.addTopLevelItem(top)
            for k, v in rows:
                it = QTreeWidgetItem([k, v])
                it.setToolTip(1, v)
                top.addChild(it)
            top.setExpanded(not title.startswith("Písma") or len(rows) <= 12)
        self.tree.resizeColumnToContents(0)

    def copy_all(self):
        from ..core.docinfo import as_text
        QGuiApplication.clipboard().setText(as_text(self.sections))
