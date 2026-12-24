"""Obsah složky pro Průzkumník: seznam (podsložky, PDF, případně obrázky) a náhledy z pracovního procesu.
Náhledy jsou jen v paměti; dělá se nejdřív to, co je právě vidět, vždy jeden soubor."""
from __future__ import annotations

import base64
import json
import os
from collections import OrderedDict, namedtuple

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QObject, QProcess, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap

from ..core import safeio
from ..core import search as csearch
from ..core.vdoc import IMAGE_EXT
from .job import worker_command

PATH = Qt.ItemDataRole.UserRole
Entry = namedtuple("Entry", "path name is_dir size mtime")
Thumb = namedtuple("Thumb", "state pages pixmap")
BY_NAME, BY_TIME = "jmeno", "cas"
KEEP = 600                  # náhledů v paměti (asi 60 kB každý)
LIMIT_MS = 15000            # déle se na jeden soubor nečeká (síťový disk, obří sken)


def is_image(path: str) -> bool:
    return os.path.splitext(path)[1].lower().lstrip(".") in IMAGE_EXT


def read_folder(folder: str, images: bool = False, order: str = BY_NAME) -> list[Entry]:
    """Podsložky a soubory složky; skryté a systémové (tečka, $) vynechá. Chyba přístupu = OSError pro volajícího."""
    dirs, files = [], []
    with os.scandir(folder) as it:
        for e in it:
            if e.name.startswith((".", "$")):
                continue
            try:
                if e.is_dir():
                    dirs.append(Entry(os.path.normpath(e.path), e.name, True, 0, 0.0))
                elif e.name.lower().endswith(".pdf") or (images and is_image(e.name)):
                    st = e.stat()
                    files.append(Entry(os.path.normpath(e.path), e.name, False, st.st_size, st.st_mtime))
            except OSError:
                continue
    dirs.sort(key=lambda e: safeio.natural_key(e.path))
    files.sort(key=(lambda e: -e.mtime) if order == BY_TIME else (lambda e: safeio.natural_key(e.path)))
    return dirs + files


class Thumbs(QObject):
    """Fronta náhledů a jejich pracovní proces. Proces se spustí s prvním přáním a po pádu znovu (soubor, na kterém
    spadl nebo se zasekl, dostane značku chyby a podruhé se nezkouší)."""
    ready = Signal(str)                 # cesta

    def __init__(self, parent=None):
        super().__init__(parent)
        self._done: OrderedDict = OrderedDict()     # (cesta, čas změny, px) → Thumb
        self.last: dict = {}                        # cesta → poslední Thumb (popisek dlaždice, i pro jiné rozlišení)
        self._want: OrderedDict = OrderedDict()     # totéž → None; poslední přání má přednost
        self._now = None
        self._buf = b""
        self._id = 0
        self.closed = False
        self.proc = QProcess(self)                                 # jeden objekt po celou dobu: po pádu se jen znovu spustí
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._ended)
        self.proc.errorOccurred.connect(self._failed)
        self._limit = QTimer(self)
        self._limit.setSingleShot(True)
        self._limit.setInterval(LIMIT_MS)
        self._limit.timeout.connect(self._stuck)

    def get(self, entry: Entry, px: int) -> Thumb | None:
        key = (entry.path, entry.mtime, px)
        hit = self._done.get(key)
        if hit is not None:
            self._done.move_to_end(key)
        elif key != self._now:
            self._want.pop(key, None)
            self._want[key] = None
            while len(self._want) > 80:                            # co už dávno odjelo z obrazu, se nedělá
                self._want.popitem(last=False)
            self._next()
        return hit

    def forget_wishes(self) -> None:
        self._want.clear()

    def busy(self) -> bool:
        return self._now is not None or bool(self._want)

    def _next(self) -> None:
        if self.closed or self._now is not None or not self._want:
            return
        self._now, _ = self._want.popitem()
        self._id += 1
        if not self.running():
            self._buf = b""
            self.proc.start(*worker_command(["nahledy"]))
        path, _mtime, px = self._now
        self.proc.write(json.dumps({"id": self._id, "cesta": path, "px": px}).encode("ascii") + b"\n")
        self._limit.start()

    def running(self) -> bool:
        return self.proc.state() != QProcess.ProcessState.NotRunning

    def _read(self) -> None:
        self._buf += bytes(self.proc.readAllStandardOutput())
        *lines, self._buf = self._buf.split(b"\n")
        for raw in lines:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if self._now is None or msg.get("id") != self._id:
                continue
            pm = QPixmap()
            if msg.get("png"):
                pm.loadFromData(base64.b64decode(msg["png"]))
            self._finish(Thumb(msg.get("stav", "chyba"), msg.get("stran", 0), pm))

    def _finish(self, thumb: Thumb) -> None:
        self._limit.stop()
        key, self._now = self._now, None
        self._done[key] = self.last[key[0]] = thumb
        while len(self._done) > KEEP:
            old, _ = self._done.popitem(last=False)
            self.last.pop(old[0], None)
        self.ready.emit(key[0])
        self._next()

    def _stuck(self) -> None:
        self.proc.kill()                                           # dál pokračuje _ended

    def _failed(self, _error) -> None:
        if not self.running():                                     # proces se vůbec nespustil: `finished` nepřijde
            self._ended()

    def _ended(self, *_args) -> None:
        if self._now is not None and not self.closed:
            QTimer.singleShot(0, self._give_up)                    # až po návratu ze signálu procesu, který končí

    def _give_up(self) -> None:
        if self._now is not None and not self.closed and not self.running():
            self._finish(Thumb("chyba", 0, QPixmap()))

    def close(self) -> None:
        self.closed = True
        self._limit.stop()
        self._want.clear()
        self._now = None
        if self.running():
            self.proc.closeWriteChannel()
            self.proc.kill()
            self.proc.waitForFinished(2000)


class FolderModel(QAbstractListModel):
    def __init__(self, thumbs: Thumbs, parent=None):
        super().__init__(parent)
        self.thumbs = thumbs
        self.all: list[Entry] = []
        self.rows: list[Entry] = []
        self.text = ""
        thumbs.ready.connect(self._ready)

    def fill(self, entries: list[Entry]) -> None:
        self.all = entries
        self.set_filter(self.text)

    def set_filter(self, text: str) -> None:
        self.text = text
        want = csearch.fold(text.strip())
        self.beginResetModel()
        self.thumbs.forget_wishes()
        self.rows = [e for e in self.all if want in csearch.fold(e.name)]
        self.endResetModel()

    def files(self) -> list[Entry]:
        return [e for e in self.rows if not e.is_dir]

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        e = self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return e.name
        if role == PATH:
            return e.path
        if role == Qt.ItemDataRole.ToolTipRole:
            return e.name if e.is_dir else f"{e.name}\n{self.detail(e)}\nDvojklik otevře. Ctrl+klik označí víc souborů ke sloučení."
        return None

    def detail(self, e: Entry) -> str:
        """Počet stran (až ho náhled zjistí) a velikost."""
        t = self.thumbs.last.get(e.path)
        pages = ""
        if t and t.state == "ok" and not is_image(e.path):
            n = t.pages
            pages = f"{n} {'strana' if n == 1 else 'strany' if n < 5 else 'stran'} · "
        elif t and t.state != "ok":
            pages = "zaheslovaný · " if t.state == "zamceno" else "náhled nejde · "
        return pages + safeio.human_size(e.size)

    def flags(self, index):
        base = super().flags(index)
        return base | Qt.ItemFlag.ItemIsDragEnabled if index.isValid() and not self.rows[index.row()].is_dir else base

    def _ready(self, path: str) -> None:
        for i, e in enumerate(self.rows):
            if e.path == path:
                self.dataChanged.emit(self.index(i), self.index(i))
                return

    # tažení souborů do otevřeného dokumentu (záložka se při tažení sama přepne) nebo do jiného programu
    def mimeTypes(self):
        return ["text/uri-list"]

    def mimeData(self, indexes):
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(self.rows[i.row()].path) for i in sorted(indexes, key=lambda i: i.row())])
        return md

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction
