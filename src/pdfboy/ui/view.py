"""Zobrazení dokumentu: souvislé rolování stran, zoom, výběr textu, odkazy, zvýraznění nálezů.

Všechny souřadnice uvnitř jsou v pixelech obrazovky (ne v logických bodech Qt), takže text je
ostrý i při měřítku Windows 125 %."""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter, OrderedDict

import pymupdf
from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractScrollArea

from ..core import textfix
from .render import PAPER, TILE, page_matrix
from .view_input import InputMixin

GAP = 8
BASE = 96 / 72                   # zoom 100 % = 96 DPI
ZOOM_MIN, ZOOM_MAX = 0.05, 64.0
ZOOM_STEPS = [0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 32.0, 64.0]


class PageView(InputMixin, QAbstractScrollArea):
    pageChanged = Signal(int)
    zoomChanged = Signal()
    selectionChanged = Signal()
    statusText = Signal(str)
    linkActivated = Signal(int, object)        # stránka, slovník odkazu
    toolEvent = Signal(str, int, object)       # druh ("rect" | "point" | "text"), stránka, data
    menuRequested = Signal(object)             # globální pozice

    def __init__(self, renderer, parent=None):
        super().__init__(parent)
        self.r = renderer
        self.vdoc = None
        self.zoom = 1.0
        self.fit: str | None = "width"
        self.mode = "single"
        self.bg = QColor(0x80, 0x80, 0x80)
        self.tool: str | None = None           # None = čtení; jinak nástroj, který si bere myš
        self.search = None                     # objekt s hits(i) a current (stránka, pořadí)
        self.sel = None                        # ((strana, slovo), (strana, slovo)) kotva a konec
        self._rects: list[tuple[int, int, int, int]] = []
        self._row_y: list[int] = []
        self._row_first: list[int] = []
        self._content = (0, 0)
        self._cur = -1
        self._words: OrderedDict = OrderedDict()
        self._links: OrderedDict = OrderedDict()
        self._drag = None
        self._band: QRect | None = None
        self._rev = -1
        self.history: list[tuple[int, float]] = []
        self.hpos = -1
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.horizontalScrollBar().valueChanged.connect(lambda _v: self.viewport().update())
        self.r.tileReady.connect(self.viewport().update)

    # ---------- dokument a rozvržení ----------
    def set_doc(self, vdoc, page: int = 0, fy: float = 0.0):
        self.vdoc = vdoc
        self.sel = None
        self._words.clear()
        self._links.clear()
        self.history, self.hpos = [], -1
        self._cur = -1
        self.relayout(keep=False)
        self.goto(page, fy, record=False)

    def _d(self) -> float:
        return self.devicePixelRatioF()

    def scale(self) -> float:
        return self.zoom * BASE * self._d()

    def _vsize(self) -> tuple[int, int]:
        d = self._d()
        return int(self.viewport().width() * d), int(self.viewport().height() * d)

    def _typical(self) -> tuple[float, float]:
        n = self.vdoc.page_count
        if n == 0:
            return (595.0, 842.0)
        if n <= 400:
            sizes = [self.vdoc.page_size(i) for i in range(n)]
        else:
            sizes = [self.vdoc.page_size(i) for i in range(0, n, max(1, n // 200))]
        (w, h), _ = Counter((round(w), round(h)) for w, h in sizes).most_common(1)[0]
        return float(w), float(h)

    def _fit_zoom(self, vw: int, vh: int) -> float:
        d = self._d()
        gap = round(GAP * d)
        w, h = self._typical()
        if self.mode == "facing":
            w = w * 2 + GAP / BASE / max(self.zoom, 0.01)
        zw = (vw - 2 * gap) / (w * BASE * d)
        if self.fit == "page":
            zw = min(zw, (vh - 2 * gap) / (h * BASE * d))
        return max(ZOOM_MIN, min(ZOOM_MAX, zw))

    def relayout(self, keep: bool = True):
        if self.vdoc is None:
            self._rects = []
            self.viewport().update()
            return
        anchor = self._anchor() if keep and self._rects else None
        vw, vh = self._vsize()
        old_zoom = self.zoom
        if self.fit:
            self.zoom = self._fit_zoom(vw, vh)
        s, gap = self.scale(), round(GAP * self._d())
        n = self.vdoc.page_count
        sizes = []
        for i in range(n):
            w, h = self.vdoc.page_size(i)
            sizes.append((max(1, round(w * s)), max(1, round(h * s))))
        rows = [[i] for i in range(n)] if self.mode != "facing" else \
            ([[0]] + [list(range(i, min(i + 2, n))) for i in range(1, n, 2)] if n else [])
        widths = [sum(sizes[i][0] for i in row) + gap * (len(row) - 1) for row in rows]
        cw = max([vw] + [w + 2 * gap for w in widths])
        rects: list = [None] * n
        self._row_y, self._row_first = [], []
        y = gap
        for row, tw in zip(rows, widths):
            rh = max(sizes[i][1] for i in row)
            x = (cw - tw) // 2
            if self.mode == "facing" and len(row) == 1 and row[0] == 0 and n > 1:
                x = cw // 2 + gap // 2                      # titulní strana vpravo jako v knize
            for i in row:
                w, h = sizes[i]
                rects[i] = (x, y + (rh - h) // 2, w, h)
                x += w + gap
            self._row_y.append(y)
            self._row_first.append(row[0])
            y += rh + gap
        self._rects = rects
        self._content = (cw, y)
        self._rev = self.vdoc.rev
        hb, vb = self.horizontalScrollBar(), self.verticalScrollBar()
        hb.setRange(0, max(0, cw - vw))
        hb.setPageStep(vw)
        vb.setRange(0, max(0, y - vh))
        vb.setPageStep(vh)
        step = round(48 * self._d())
        hb.setSingleStep(step)
        vb.setSingleStep(step)
        if anchor:
            self._restore(anchor)
        if abs(old_zoom - self.zoom) > 1e-9:
            self.zoomChanged.emit()
        self._update_current()
        self.viewport().update()

    def _anchor(self):
        ox, oy = self.horizontalScrollBar().value(), self.verticalScrollBar().value()
        vw, _vh = self._vsize()
        i = self._page_at_y(oy)
        if i < 0:
            return None
        x, y, w, h = self._rects[i]
        return (i, (oy - y) / h, (ox + vw / 2 - x) / w)

    def _restore(self, anchor):
        i, fy, fx = anchor
        if not self._rects:
            return
        i = max(0, min(i, len(self._rects) - 1))
        x, y, w, h = self._rects[i]
        vw, _vh = self._vsize()
        self.verticalScrollBar().setValue(round(y + fy * h))
        self.horizontalScrollBar().setValue(round(x + fx * w - vw / 2))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()

    def _page_at_y(self, y: int) -> int:
        """První stránka, jejíž spodní okraj je pod y."""
        if not self._rects:
            return -1
        row = max(0, bisect_right(self._row_y, y) - 1)
        i = self._row_first[row]
        while i < len(self._rects) - 1 and self._rects[i][1] + self._rects[i][3] <= y:
            i += 1
        return i

    def visible_pages(self) -> list[int]:
        if not self._rects:
            return []
        oy = self.verticalScrollBar().value()
        _vw, vh = self._vsize()
        row = max(0, bisect_right(self._row_y, oy) - 1)
        out = []
        i = self._row_first[row]
        while i < len(self._rects) and self._rects[i][1] < oy + vh:
            if self._rects[i][1] + self._rects[i][3] > oy:
                out.append(i)
            i += 1
        return out

    def _scrolled(self, _v=None):
        self._update_current()
        self.viewport().update()

    def _update_current(self):
        if not self._rects:
            return
        _vw, vh = self._vsize()
        i = self._page_at_y(self.verticalScrollBar().value() + vh // 3)
        if i != self._cur:
            self._cur = i
            self.pageChanged.emit(i)

    @property
    def current(self) -> int:
        return max(0, self._cur)

    # ---------- navigace ----------
    def location(self) -> tuple[int, float]:
        a = self._anchor()
        return (a[0], a[1]) if a else (0, 0.0)

    def goto(self, page: int, fy: float = 0.0, record: bool = True):
        if not self._rects:
            return
        page = max(0, min(int(page), len(self._rects) - 1))
        if record:
            self._record()
        x, y, w, h = self._rects[page]
        gap = round(GAP * self._d())
        self.verticalScrollBar().setValue(round(y + fy * h) - (gap if fy <= 0 else 0))
        if record:
            self.history = self.history[: self.hpos + 1] + [self.location()]
            self.hpos = len(self.history) - 1
        self._update_current()

    def _record(self):
        loc = self.location()
        if self.hpos < 0 or self.history[self.hpos] != loc:
            self.history = self.history[: self.hpos + 1] + [loc]
            self.hpos = len(self.history) - 1

    def back(self) -> bool:
        if self.hpos <= 0:
            return False
        if self.hpos == len(self.history) - 1:
            self.history[self.hpos] = self.location()
        self.hpos -= 1
        self.goto(*self.history[self.hpos], record=False)
        return True

    def forward(self) -> bool:
        if self.hpos >= len(self.history) - 1:
            return False
        self.hpos += 1
        self.goto(*self.history[self.hpos], record=False)
        return True

    def show_rect(self, page: int, rect: pymupdf.Rect, record: bool = True):
        """Posune zobrazení tak, aby byl obdélník stránky vidět (asi ve třetině výšky)."""
        if not self._rects:
            return
        if record:
            self._record()
        x, y, _w, _h = self._rects[page]
        r = rect * self._matrix(page)
        vw, vh = self._vsize()
        vb, hb = self.verticalScrollBar(), self.horizontalScrollBar()
        top = y + r.y0
        if not (vb.value() + vh * 0.1 <= top <= vb.value() + vh * 0.85):
            vb.setValue(round(top - vh / 3))
        left = x + r.x0
        if not (hb.value() <= left and x + r.x1 <= hb.value() + vw):
            hb.setValue(round(left - vw / 4))
        self._update_current()
        self.viewport().update()

    def scroll_screens(self, n: float):
        vb = self.verticalScrollBar()
        _vw, vh = self._vsize()
        vb.setValue(vb.value() + round(n * (vh - 40 * self._d())))

    # ---------- zoom ----------
    def set_zoom(self, zoom: float, at: QPoint | None = None):
        zoom = max(ZOOM_MIN, min(ZOOM_MAX, zoom))
        self.fit = None
        if not self._rects:
            self.zoom = zoom
            return
        d = self._d()
        vw, vh = self._vsize()
        px, py = (at.x() * d, at.y() * d) if at is not None else (vw / 2, vh / 3)
        ox, oy = self.horizontalScrollBar().value(), self.verticalScrollBar().value()
        i = self._page_at_y(int(oy + py))
        x, y, w, h = self._rects[i]
        fx, fy = (ox + px - x) / w, (oy + py - y) / h
        self.zoom = zoom
        self.relayout(keep=False)
        x, y, w, h = self._rects[i]
        self.horizontalScrollBar().setValue(round(x + fx * w - px))
        self.verticalScrollBar().setValue(round(y + fy * h - py))
        self.zoomChanged.emit()
        self._update_current()

    def set_fit(self, fit: str | None):
        self.fit = fit
        self.relayout()
        self.zoomChanged.emit()

    def zoom_step(self, direction: int, at: QPoint | None = None):
        if direction > 0:
            nxt = next((z for z in ZOOM_STEPS if z > self.zoom * 1.001), ZOOM_MAX)
        else:
            nxt = next((z for z in reversed(ZOOM_STEPS) if z < self.zoom * 0.999), ZOOM_MIN)
        self.set_zoom(nxt, at)

    def set_mode(self, mode: str):
        self.mode = mode
        self.relayout()

    # ---------- převody souřadnic ----------
    def _matrix(self, i: int) -> pymupdf.Matrix:
        ref = self.vdoc.pages[i]
        w, h = self.vdoc.page_size(i)
        if ref.rot in (90, 270):
            w, h = h, w
        return page_matrix(w, h, ref.rot, self.scale())

    def _dev(self, pos: QPoint) -> tuple[float, float]:
        d = self._d()
        return (pos.x() * d + self.horizontalScrollBar().value(), pos.y() * d + self.verticalScrollBar().value())

    def page_at(self, pos: QPoint, clamp: bool = False) -> int:
        """Stránka pod bodem okna, nebo -1 (clamp=True vrátí nejbližší)."""
        cx, cy = self._dev(pos)
        best, bestd = -1, 1e18
        for i in self.visible_pages():
            x, y, w, h = self._rects[i]
            if x <= cx < x + w and y <= cy < y + h:
                return i
            dist = max(x - cx, 0, cx - (x + w)) + max(y - cy, 0, cy - (y + h))
            if dist < bestd:
                best, bestd = i, dist
        return best if clamp else -1

    def to_page(self, i: int, pos: QPoint) -> pymupdf.Point:
        cx, cy = self._dev(pos)
        x, y, _w, _h = self._rects[i]
        return pymupdf.Point(cx - x, cy - y) * ~self._matrix(i)

    def page_rect_on_screen(self, i: int, rect: pymupdf.Rect) -> QRect:
        """Obdélník stránky → obdélník v pixelech obrazovky vůči výřezu."""
        x, y, _w, _h = self._rects[i]
        r = rect * self._matrix(i)
        ox, oy = self.horizontalScrollBar().value(), self.verticalScrollBar().value()
        return QRect(round(x + r.x0 - ox), round(y + r.y0 - oy), max(1, round(r.width)), max(1, round(r.height)))

    # ---------- text a odkazy ----------
    def words(self, i: int) -> list:
        ref = self.vdoc.pages[i]
        key = (id(self.vdoc.sources[ref.src].doc), ref.index)
        w = self._words.get(key)
        if w is None:
            try:
                w = textfix.words(self.vdoc.load(i), sort=False)   # i u PDF se špatnou mapou znaků vyjde čeština
            except Exception:
                w = []
            self._words[key] = w
            while len(self._words) > 40:
                self._words.popitem(last=False)
        return w

    def links(self, i: int) -> list:
        ref = self.vdoc.pages[i]
        key = (id(self.vdoc.sources[ref.src].doc), ref.index)
        ln = self._links.get(key)
        if ln is None:
            try:
                ln = self.vdoc.load(i).get_links()
            except Exception:
                ln = []
            self._links[key] = ln
            while len(self._links) > 40:
                self._links.popitem(last=False)
        return ln

    def forget_text(self):
        self._words.clear()
        self._links.clear()

    def _word_at(self, i: int, pt: pymupdf.Point, nearest: bool = False) -> int:
        best, bestd = -1, 1e18
        for k, w in enumerate(self.words(i)):
            if w[0] <= pt.x <= w[2] and w[1] <= pt.y <= w[3]:
                return k
            if nearest:
                dy = max(w[1] - pt.y, 0, pt.y - w[3])
                dx = max(w[0] - pt.x, 0, pt.x - w[2])
                dist = dy * 4 + dx
                if dist < bestd:
                    best, bestd = k, dist
        return best if nearest else -1

    def _link_at(self, i: int, pt: pymupdf.Point):
        for ln in self.links(i):
            if pt in ln["from"]:
                return ln
        return None

    def sel_range(self):
        if not self.sel:
            return None
        a, b = sorted(self.sel)
        return a, b

    def sel_rects(self, i: int) -> list[pymupdf.Rect]:
        """Obdélníky výběru na stránce, slité po řádcích."""
        rng = self.sel_range()
        if not rng or not (rng[0][0] <= i <= rng[1][0]):
            return []
        words = self.words(i)
        lo = rng[0][1] if i == rng[0][0] else 0
        hi = rng[1][1] if i == rng[1][0] else len(words) - 1
        out: list[pymupdf.Rect] = []
        last = None
        for w in words[lo:hi + 1]:
            key = (w[5], w[6])
            if key == last:
                out[-1] |= pymupdf.Rect(w[:4])
            else:
                out.append(pymupdf.Rect(w[:4]))
                last = key
        return out

    def selected_text(self) -> str:
        rng = self.sel_range()
        if not rng:
            return ""
        parts = []
        for i in range(rng[0][0], rng[1][0] + 1):
            words = self.words(i)
            lo = rng[0][1] if i == rng[0][0] else 0
            hi = rng[1][1] if i == rng[1][0] else len(words) - 1
            last = None
            line: list[str] = []
            for w in words[lo:hi + 1]:
                key = (w[5], w[6])
                if last is not None and key != last:
                    parts.append(" ".join(line) + ("\n\n" if key[0] != last[0] else "\n"))
                    line = []
                line.append(w[4])
                last = key
            if line:
                parts.append(" ".join(line) + "\n")
        return "".join(parts).strip()

    def select_all(self):
        if not self._rects:
            return
        last = len(self._rects) - 1
        if len(self._rects) > 300:                       # u dlouhých dokumentů jen aktuální stránka
            last = first = self.current
        else:
            first = 0
        n = len(self.words(last))
        if n or first != last:
            self.sel = ((first, 0), (last, max(0, n - 1)))
            self.selectionChanged.emit()
            self.viewport().update()

    def clear_selection(self):
        if self.sel:
            self.sel = None
            self.selectionChanged.emit()
            self.viewport().update()

    # ---------- kreslení ----------
    def paintEvent(self, _e):
        p = QPainter(self.viewport())
        p.fillRect(self.viewport().rect(), self.bg)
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
            p.setPen(QPen(QColor(0x40, 0x40, 0x40), 1))
            p.drawRect(dx - 1, dy - 1, w + 1, h + 1)
            self._paint_overlays(p, i, dx, dy)
        if vis:                                            # přednačtení sousedních stran
            for i in (vis[-1] + 1, vis[0] - 1):
                if 0 <= i < len(self._rects):
                    ref = self.vdoc.pages[i]
                    later.append((self.vdoc.sources[ref.src], ref.index, ref.rot, s, 0, 0))
        self.r.want_tiles(want + later)
        if self._band is not None:
            p.resetTransform()
            p.setPen(QPen(QColor(0, 0, 0x80), 1, Qt.PenStyle.DashLine))
            p.setBrush(QColor(0, 0x60, 0xFF, 40))
            p.drawRect(self._band.normalized())
        p.end()

    def _paint_overlays(self, p: QPainter, i: int, dx: int, dy: int):
        m = None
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
        rects = self.sel_rects(i)
        if rects:
            m = m or self._matrix(i)
            col = QColor(0x31, 0x6A, 0xC5, 90)
            for r in rects:
                q = r * m
                p.fillRect(QRect(round(dx + q.x0), round(dy + q.y0), max(1, round(q.width)), max(1, round(q.height))), col)
