"""Okno Přílohy: soubory uložené uvnitř PDF (třeba ISDOC u faktury). Otevřít, uložit, přidat a odebrat (D-105)."""
from __future__ import annotations

import os
import shutil
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from ..core import attach, safeio
from . import convert_ui, dialogs, ops

INTRO = "Soubory uložené uvnitř tohoto PDF. Nový přidáš tlačítkem nebo přetažením sem."
folder_hook = None        # testy: funkce () → složka (místo dialogu)


class AttachDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.tab = win, win.tab()
        self.setWindowTitle(f"Přílohy – {self.tab.vdoc.name}")
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.items: list[attach.Item] = []
        lay = QVBoxLayout(self)
        intro = QLabel(INTRO)
        intro.setWordWrap(True)
        self.list = QTreeWidget()
        self.list.setHeaderLabels(["Soubor", "Velikost", "Kde", "Popis"])
        self.list.setRootIsDecorated(False)
        self.list.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.list.itemActivated.connect(lambda *_: self.open_current())
        self.list.itemSelectionChanged.connect(self._ready)
        QShortcut(QKeySequence("Del"), self.list, self.remove)
        row = QHBoxLayout()
        for name, text, job in (("b_open", "Otevřít", self.open_current), ("b_save", "Uložit…", self.save),
                                ("b_all", "Uložit všechny…", lambda: self.save(self.items)), ("b_add", "Přidat…", self.add),
                                ("b_del", "Odebrat", self.remove), ("b_close", "Zavřít", self.close)):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, j=job: j())
            setattr(self, name, b)
            if name == "b_close":
                row.addStretch(1)
            row.addWidget(b)
        lay.addWidget(intro)
        lay.addWidget(self.list)
        lay.addLayout(row)
        self.resize(640, 320)
        self.refill()

    def refill(self, pick: str = ""):
        self.items = attach.items(self.tab.vdoc)
        self.list.clear()
        for i in self.items:
            it = QTreeWidgetItem([i.name, safeio.human_size(i.size), f"strana {i.row + 1}" if i.row >= 0 else "celý dokument", i.note])
            it.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.list.addTopLevelItem(it)
            it.setSelected(i.name == pick)
        if self.items and not pick:
            self.list.topLevelItem(0).setSelected(True)
        for n in range(3):
            self.list.resizeColumnToContents(n)
        self._ready()

    def picked(self) -> list[attach.Item]:
        return [i for n, i in enumerate(self.items) if self.list.topLevelItem(n).isSelected()]

    def _ready(self):
        n = len(self.picked())
        self.b_open.setEnabled(n == 1)
        self.b_save.setEnabled(n > 0)
        self.b_del.setEnabled(n > 0)
        self.b_save.setText("Uložit…" if n < 2 else f"Uložit ({n})…")
        self.b_all.setVisible(len(self.items) > 1)

    # ---------- co jde udělat ----------
    def open_current(self):
        if len(self.picked()) == 1:
            open_item(self.win, self.tab, self.picked()[0])
            if self.win.tab() is not self.tab:                     # PDF se otevřelo v nové záložce, okno by ho zakrývalo
                self.close()

    def save(self, items: list[attach.Item] | None = None) -> list[str]:
        """Jeden soubor pod vybraným jménem, víc souborů do vybrané složky; nic se nepřepíše bez dotazu."""
        items, vdoc = items or self.picked(), self.tab.vdoc
        home = _home(self.win, self.tab)
        if len(items) == 1:
            path = dialogs.save_path(self, "Uložit přílohu", safeio.unique_path(os.path.join(home, items[0].name)), items[0].name.rpartition(".")[2] or "*")
            paths = [path] if path else []
        else:
            folder = folder_hook() if folder_hook else QFileDialog.getExistingDirectory(self, "Kam uložit přílohy", home)
            paths = [os.path.join(folder, i.name) for i in items] if folder else []
        done = []
        try:
            for item, path in zip(items, paths):
                path = path if len(items) == 1 else safeio.unique_path(path)
                if ops._open_elsewhere(self.win, path):
                    raise OSError("soubor je v programu otevřený, zvol jiné jméno")
                safeio.atomic_write_bytes(path, attach.read(vdoc, item))
                safeio.mark_foreign(path)
                done.append(path)
        except OSError as e:
            dialogs.error(self, "Přílohu nejde uložit", f"{path}\n\n{e}")
        if done:
            many = f"{ops.plural(len(done), 'soubor', 'soubory', 'souborů')} do {os.path.dirname(done[0])}"
            self.win.statusBar().showMessage(f"Uloženo: {done[0] if len(done) == 1 else many}", 8000)
        return done

    def add(self, files: list[str] | None = None):
        if files is None:
            files, _ = QFileDialog.getOpenFileNames(self, "Přidat přílohy do PDF", _home(self.win, self.tab), "Všechny soubory (*)")
        name = ""
        for path in files:
            try:
                with open(path, "rb") as f:
                    data = f.read()
                name = attach.add(self.tab.vdoc, os.path.basename(path), data)
            except Exception as e:
                dialogs.error(self, "Soubor nejde přidat", f"{path}\n\n{e}")
        if name:
            self._changed("Příloha přidaná, uloží se s dokumentem (F2). Vrátit jde přes Ctrl+Z.", name)

    def remove(self):
        items = self.picked()
        if not items or not dialogs.confirm(self, "Odebrat přílohu", "Odebrat z PDF: " + ", ".join(f"„{i.name}“" for i in items)
                                            + "?\n\nZ uloženého souboru zmizí i jejich obsah. Do uložení jde krok vrátit přes Ctrl+Z.", "Odebrat", "Storno", danger=True):
            return
        for item in items:
            attach.remove(self.tab.vdoc, item)
        self._changed("Příloha odebraná. Vrátit jde přes Ctrl+Z.")

    def _changed(self, text: str, pick: str = ""):
        self.win.update_ui()
        self.refill(pick)
        self.win.statusBar().showMessage(text, 9000)

    # ---------- přetažení ----------
    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add([u.toLocalFile() for u in e.mimeData().urls() if os.path.isfile(u.toLocalFile())])


def _home(win, tab) -> str:
    return os.path.dirname(tab.path) if tab.path else win.cfg.state.get("last_dir", os.path.expanduser("~"))


def open_item(win, tab, item: attach.Item) -> bool:
    """Otevře přílohu: PDF v nové záložce, ostatní programem, který pro ně systém má. Co umí něco spustit, jen uložit."""
    if item.runs:
        dialogs.info(win, "Tuhle přílohu neotevřu", f"„{item.name}“ umí spustit program nebo makro a v PDF se tak posílají viry.\n\n"
                     "Když odesílateli věříš, ulož si ji tlačítkem Uložit a otevři sám.")
        return False
    folder = tempfile.mkdtemp(prefix="pdfboy-priloha-")            # nesmazané uklidí start programu po dvou dnech
    path = os.path.join(folder, item.name)
    safeio.atomic_write_bytes(path, attach.read(tab.vdoc, item))
    safeio.mark_foreign(path)
    if not item.name.lower().endswith(".pdf"):
        if convert_ui.open_file(path):
            return True
        dialogs.info(win, "Přílohu nemá co otevřít", f"Pro „{item.name}“ není v počítači program. Uložit ji jde tlačítkem Uložit.")
        return False
    vdoc = win.load_vdoc(path)
    if vdoc is None:
        return False
    vdoc.path, vdoc.label, vdoc.home = None, item.name, _home(win, tab)      # nemá vlastní soubor: uloží se jen tam, kam uživatel řekne
    if vdoc.sources[0].data is not None:
        shutil.rmtree(folder, ignore_errors=True)
    win.add_tab(vdoc)
    win.update_ui()
    win.statusBar().showMessage(f"„{item.name}“ je příloha z „{tab.vdoc.name}“. Změny v ní se do něj nezapíšou, ulož ji zvlášť (F2).", 10000)
    return True


def open_pinned(win, tab, hit: dict) -> bool:
    """Soubor připnutý na stranu podle poznámky, na kterou uživatel poklepal."""
    item = next((i for i in attach.items(tab.vdoc) if (i.row, i.annot) == (hit["row"], hit["xref"])), None)
    return item is not None and open_item(win, tab, item)


def show(win) -> AttachDialog | None:
    if not win.tab():
        return None
    dlg = AttachDialog(win)
    dlg.open()
    return dlg
