"""Mřížka miniatur stran: boční panel i organizér přes celé okno. Přesun tažením, vkládání souborů."""
from __future__ import annotations

import json
import os
from collections import OrderedDict

from PySide6.QtCore import QAbstractListModel, QMimeData, QModelIndex, QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate

from ..core import docinfo
from ..core.source import COPY
from . import theme

MIME = "application/x-pdfboy-rows"


class PageModel(QAbstractListModel):
    def __init__(self, vdoc, renderer, size: int, parent=None):
        super().__init__(parent)
        self.vdoc = vdoc
        self.r = renderer
        self.size = size
        self._pending: OrderedDict = OrderedDict()      # klíč náhledu → úloha
        self._blank: dict = {}
        self.r.thumbReady.connect(self._ready)

    def detach(self):
        try:
            self.r.thumbReady.disconnect(self._ready)
        except (RuntimeError, TypeError):
            pass
        self.r.drop_owner(self)

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else self.vdoc.page_count

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.ItemIsDropEnabled
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled

    def _placeholder(self, row: int) -> QPixmap:
        w, h = self.vdoc.page_size(row)
        s = self.size / max(w, h, 1)
        key = (max(1, round(w * s)), max(1, round(h * s)))
        pm = self._blank.get(key)
        if pm is None:
            pm = QPixmap(*key)
            pm.fill(QColor("#FFFFFF"))
            p = QPainter(pm)
            p.setPen(QColor("#C0C0C0"))
            p.drawRect(0, 0, key[0] - 1, key[1] - 1)
            p.end()
            self._blank[key] = pm
        return pm

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= self.vdoc.page_count:
            return None
        row = index.row()
        if role == Qt.ItemDataRole.DisplayRole:
            return str(row + 1)
        if role == Qt.ItemDataRole.DecorationRole:
            ref = self.vdoc.pages[row]
            src = self.vdoc.sources[ref.src]
            pm = self.r.thumb(src, ref.index, ref.rot, self.size)
            if pm is not None and not pm.isNull():
                return pm
            if pm is None:
                key = self.r.thumb_key(src, ref.index, ref.rot, self.size)
                self._pending.pop(key, None)
                self._pending[key] = (src, ref.index, ref.rot, self.size)
                while len(self._pending) > 120:
                    self._pending.popitem(last=False)
                self.r.want_thumbs(self, list(reversed(self._pending.values())))
            return self._placeholder(row)
        if role == Qt.ItemDataRole.ToolTipRole:
            ref = self.vdoc.pages[row]
            w, h = self.vdoc.page_size(row)
            tip = f"Strana {row + 1} · {docinfo.format_name(w, h)}"
            if len(self.vdoc.sources) > 1:
                src = self.vdoc.sources[ref.src]
                tip += "\nzdvojená strana" if src.kind == COPY else f"\n{os.path.basename(src.path)}, strana {ref.index + 1}"
            if ref.rot:
                tip += f"\notočeno o {ref.rot}°"
            return tip
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        return None

    def _ready(self, key):
        if self._pending.pop(key, None) is None:
            return
        sid, index, rot, _size, _mode = key
        for row, ref in enumerate(self.vdoc.pages):       # najdi řádky, kterých se náhled týká
            if ref.index == index and ref.rot == rot and self.r._sid(self.vdoc.sources[ref.src]) == sid:
                idx = self.index(row)
                self.dataChanged.emit(idx, idx, [Qt.ItemDataRole.DecorationRole])

    def reset(self):
        self.beginResetModel()
        self._pending.clear()
        self.endResetModel()

    # tažení
    def mimeTypes(self):
        return [MIME, "text/uri-list"]

    def mimeData(self, indexes):
        md = QMimeData()
        rows = sorted({i.row() for i in indexes})
        md.setData(MIME, json.dumps({"rows": rows, "model": id(self)}).encode())
        return md

    def supportedDropActions(self):
        return Qt.DropAction.MoveAction | Qt.DropAction.CopyAction

    def supportedDragActions(self):
        return Qt.DropAction.MoveAction


class _PageCell(QStyledItemDelegate):
    """Moderní vzhled: vybraná strana zůstane bílá a dostane modrý rámeček (výchozí kreslení ji celou přebarví)."""

    def paint(self, p, option, index):
        pm = index.data(Qt.ItemDataRole.DecorationRole)
        r = option.rect
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        label = option.fontMetrics.height() + 6
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if sel:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.c["accent_soft"]))
            p.drawRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), 6, 6)
        if isinstance(pm, QPixmap) and not pm.isNull():
            area = QRectF(r).adjusted(7, 7, -7, -label)
            size = pm.deviceIndependentSize()
            k = min(area.width() / size.width(), area.height() / size.height(), 1.0)
            w, h = size.width() * k, size.height() * k
            target = QRectF(area.x() + (area.width() - w) / 2, area.y() + (area.height() - h) / 2, w, h)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawPixmap(target, pm, QRectF(pm.rect()))
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(theme.c["accent" if sel else "page_edge"]), 2 if sel else 1))
            p.drawRect(target)
        font = p.font()
        font.setBold(sel)
        p.setFont(font)
        p.setPen(QColor(theme.c["accent" if sel else "ink2"]))
        p.drawText(QRect(r.left(), r.bottom() - label, r.width(), label), Qt.AlignmentFlag.AlignCenter, str(index.data(Qt.ItemDataRole.DisplayRole)))
        p.restore()


class PageGrid(QListView):
    activatedRow = Signal(int)                 # dvojklik / Enter
    currentRowChanged = Signal(int)
    rowsMoved = Signal(list)                   # nové pozice přesunutých stran
    filesDropped = Signal(list, int)           # cesty, pozice vložení
    pagesDropped = Signal(dict, int)           # strany přetažené z jiné mřížky (jiný dokument): {rows, model}, pozice
    deleteRequested = Signal()
    menuRequested = Signal(object)

    def __init__(self, size: int, big: bool, parent=None):
        super().__init__(parent)
        self.big = big
        self.setObjectName("pages")
        self._drop_row: int | None = None
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSpacing(4)
        if theme.modern():
            self.setItemDelegate(_PageCell(self))
        self.set_size(size)
        self.doubleClicked.connect(lambda i: self.activatedRow.emit(i.row()))

    def set_size(self, size: int):
        self.setIconSize(QSize(size, size))
        self.setGridSize(QSize(size + 18, size + 30))

    def setModel(self, model):
        super().setModel(model)
        if model is not None and self.selectionModel() is not None:
            self.selectionModel().currentChanged.connect(lambda cur, _prev: cur.isValid() and self.currentRowChanged.emit(cur.row()))

    def selected_rows(self) -> list[int]:
        sm = self.selectionModel()
        return sorted({i.row() for i in sm.selectedIndexes()}) if sm else []

    def select_rows(self, rows, current: int | None = None):
        sm, model = self.selectionModel(), self.model()
        if sm is None or model is None:
            return
        sm.clearSelection()
        for r in rows:
            if 0 <= r < model.rowCount():
                sm.select(model.index(r), sm.SelectionFlag.Select)
        cur = current if current is not None else (rows[0] if rows else None)
        if cur is not None and 0 <= cur < model.rowCount():
            sm.setCurrentIndex(model.index(cur), sm.SelectionFlag.NoUpdate)
            self.scrollTo(model.index(cur))

    def show_row(self, row: int):
        """Označí aktuální stránku (bez rušení vícenásobného výběru, když má mřížka fokus)."""
        model = self.model()
        if model is None or not (0 <= row < model.rowCount()):
            return
        if self.hasFocus() and len(self.selected_rows()) > 1:
            return
        sm = self.selectionModel()
        blocked = sm.blockSignals(True)
        sm.setCurrentIndex(model.index(row), sm.SelectionFlag.ClearAndSelect)
        sm.blockSignals(blocked)
        self.scrollTo(model.index(row))
        self.viewport().update()

    # ---------- tažení a puštění ----------
    def _insert_row(self, pos: QPoint) -> int:
        model = self.model()
        n = model.rowCount() if model else 0
        if n == 0:
            return 0
        idx = self.indexAt(pos)
        if idx.isValid():
            rect = self.visualRect(idx)
            return idx.row() + (1 if pos.x() > rect.center().x() else 0)
        left = self.indexAt(pos - QPoint(self.gridSize().width() // 2 + 6, 0))
        if left.isValid():
            return left.row() + 1
        last = self.visualRect(model.index(n - 1))
        if pos.y() > last.bottom() or (pos.y() >= last.top() and pos.x() > last.right()):
            return n
        first = self.visualRect(model.index(0))
        return 0 if pos.y() < first.top() else n

    def _accepts(self, md) -> bool:
        return md.hasFormat(MIME) or md.hasUrls()

    def dragEnterEvent(self, e):
        if self._accepts(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if not self._accepts(e.mimeData()):
            e.ignore()
            return
        self._drop_row = self._insert_row(e.position().toPoint())
        self.viewport().update()
        e.acceptProposedAction()
        margin, pos = 24, e.position().toPoint()          # samočinné rolování u okraje
        vb = self.verticalScrollBar()
        if pos.y() < margin:
            vb.setValue(vb.value() - 30)
        elif pos.y() > self.viewport().height() - margin:
            vb.setValue(vb.value() + 30)

    def dragLeaveEvent(self, e):
        self._drop_row = None
        self.viewport().update()
        super().dragLeaveEvent(e)

    def dropEvent(self, e):
        dest = self._insert_row(e.position().toPoint())
        self._drop_row = None
        self.viewport().update()
        md = e.mimeData()
        if md.hasFormat(MIME):
            info = json.loads(bytes(md.data(MIME)).decode())
            e.setDropAction(Qt.DropAction.IgnoreAction)         # model měníme sami; zdroj tažení nesmí strany odebrat
            e.accept()
            if info.get("model") == id(self.model()):
                self.move_rows(info["rows"], dest)
            else:                                               # z jiného dokumentu (přes záložku): zkopírovat sem
                self.pagesDropped.emit(info, dest)
            return
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            if paths:
                self.filesDropped.emit(paths, dest)
                e.acceptProposedAction()
                return
        e.ignore()

    def move_rows(self, rows: list[int], dest: int):
        model = self.model()
        new = model.vdoc.move(rows, dest)
        model.reset()
        self.select_rows(new)
        self.rowsMoved.emit(new)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._drop_row is None or self.model() is None:
            return
        n = self.model().rowCount()
        if n == 0:
            return
        if self._drop_row < n:
            r = self.visualRect(self.model().index(self._drop_row))
            x = r.left() - 2
        else:
            r = self.visualRect(self.model().index(n - 1))
            x = r.right() + 2
        p = QPainter(self.viewport())
        p.setPen(QPen(QColor(theme.c["accent"]), 3))
        p.drawLine(x, r.top(), x, r.bottom())
        p.end()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Delete:
            self.deleteRequested.emit()
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            idx = self.currentIndex()
            if idx.isValid():
                self.activatedRow.emit(idx.row())
        else:
            super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        self.menuRequested.emit(e.globalPos())
