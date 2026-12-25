"""Kreslení zobrazení dokumentu: papír, dlaždice, nálezy hledání, výběr a tažený obdélník (přimíchává se do PageView)."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygon

from . import theme
from .render import PAPER, TILE


class PaintMixin:
    """Používá stav PageView: vdoc, r (vykreslovač), _rects, _band, search a převody souřadnic."""

    def paintEvent(self, _e):
        p = QPainter(self.viewport())
        p.fillRect(self.viewport().rect(), QColor(theme.desk(self.r.mode)))
        if self.vdoc is None or not self._rects:
            p.end()
            return
        if self._rev != self.vdoc.rev:
            p.end()
            self.relayout()
            return
        d = self._d()
        p.scale(1 / d, 1 / d)
        ox, oy = self.horizontalScrollBar().value(), self.verticalScrollBar().value()
        vw, vh = self._vsize()
        s = self.scale()
        paper = QColor(PAPER.get(self.r.mode, 0xFFFFFF))
        want, later = [], []
        vis = self.visible_pages()
        for i in vis:
            x, y, w, h = self._rects[i]
            dx, dy = x - ox, y - oy
            p.fillRect(dx, dy, w, h, paper)
            ref = self.vdoc.pages[i]
            src = self.vdoc.sources[ref.src]
            tiles = []
            missing = False
            for ty in range(max(0, (oy - y) // TILE), min((h - 1) // TILE, (oy + vh - y) // TILE) + 1):
                for tx in range(max(0, (ox - x) // TILE), min((w - 1) // TILE, (ox + vw - x) // TILE) + 1):
                    t = self.r.tile(src, ref.index, ref.rot, s, tx, ty)
                    if t is None:
                        missing = True
                        want.append((src, ref.index, ref.rot, s, tx, ty))
                    else:
                        tiles.append(t)
            if missing:
                rough = self.r.any_thumb(src, ref.index, ref.rot)
                if rough is not None and not rough.isNull():
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                    p.drawPixmap(QRect(dx, dy, w, h), rough)
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            for pm, tx0, ty0 in tiles:
                if not pm.isNull():
                    p.drawPixmap(dx + tx0, dy + ty0, pm)
            p.setPen(QPen(QColor(theme.page_edge(self.r.mode)), 1))
            p.drawRect(dx - 1, dy - 1, w + 1, h + 1)
            self._paint_overlays(p, i, dx, dy)
        if vis:                                            # přednačtení sousedních stran
            for i in (vis[-1] + 1, vis[0] - 1):
                if 0 <= i < len(self._rects):
                    ref = self.vdoc.pages[i]
                    later.append((self.vdoc.sources[ref.src], ref.index, ref.rot, s, 0, 0))
        self.r.want_tiles(self, want + later)
        if self._band is not None:
            p.resetTransform()
            p.setPen(QPen(QColor(0, 0, 0x80), 1, Qt.PenStyle.DashLine))
            p.setBrush(QColor(0, 0x60, 0xFF, 40))
            p.drawRect(self._band.normalized())
        if len(self._path) > 1:
            p.resetTransform()
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setPen(QPen(QColor(self.pen_color), 2))
            p.drawPolyline(QPolygon(self._path))
        self.paint_pick(p)
        p.end()

    def _paint_overlays(self, p: QPainter, i: int, dx: int, dy: int):
        m = None
        marks = (self.marks or {}).get(i)                          # rozdíly proti druhému dokumentu (ui/beside)
        if marks:
            s = self.scale()
            if self.r.mode != "dark":                              # jako zvýrazňovač: podklad se obarví, písmo zůstane černé
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
            for box, col in marks:
                p.fillRect(QRect(round(dx + box[0] * s), round(dy + box[1] * s), max(2, round((box[2] - box[0]) * s)),
                                 max(2, round((box[3] - box[1]) * s))), col)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self.search is not None:
            hits = self.search.hits(i)
            if hits:
                m = self._matrix(i)
                cur = self.search.current
                for k, rects in enumerate(hits):
                    col = QColor(0xFF, 0x8C, 0x00, 130) if cur == (i, k) else QColor(0xFF, 0xE6, 0x00, 90)
                    for r in rects:
                        q = r * m
                        p.fillRect(QRect(round(dx + q.x0), round(dy + q.y0), max(1, round(q.width)), max(1, round(q.height))), col)
        if self.show_links:
            m = m or self._matrix(i)
            p.setBrush(QColor(0, 0x60, 0xFF, 24))
            for ln in self.links(i):
                q = ln.rect * m
                p.setPen(QPen(QColor(0, 0x60, 0xFF), 1, Qt.PenStyle.SolidLine if ln.n >= 0 else Qt.PenStyle.DotLine))
                p.drawRect(QRect(round(dx + q.x0), round(dy + q.y0), max(1, round(q.width)), max(1, round(q.height))))
            p.setBrush(Qt.BrushStyle.NoBrush)
        rects = self.sel_rects(i)
        if rects:
            m = m or self._matrix(i)
            col = QColor(0x31, 0x6A, 0xC5, 90)
            for r in rects:
                q = r * m
                p.fillRect(QRect(round(dx + q.x0), round(dy + q.y0), max(1, round(q.width)), max(1, round(q.height))), col)
        live = getattr(self, "live", None)                         # čtecí rámeček OCR na pozadí (ui/ocr_live.py)
        if live is not None and live.page == i:
            _x, _y, w, h = self._rects[i]
            live.paint(p, self._shown_matrix(i), dx, dy, w, h)
