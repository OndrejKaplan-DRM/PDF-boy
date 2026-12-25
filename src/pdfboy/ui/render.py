"""Vykreslování stránek po dlaždicích s mezipamětí. Kreslí se v hlavním vlákně po jedné dlaždici
na průchod smyčkou událostí (PyMuPDF neumí pracovat ve více vláknech), takže okno zůstává živé."""
from __future__ import annotations

from collections import OrderedDict

import pymupdf
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from ..core import look
from ..core.vdoc import page_matrix

TILE = 1024                       # hrana dlaždice v pixelech obrazovky
SEPIA = (0x3C2814, 0xF4ECD8)      # barva „černé“ a „bílé“ v sépiovém režimu
PAPER = {"normal": 0xFFFFFF, "sepia": 0xF4ECD8, "dark": 0x000000}


def to_qpixmap(pix: pymupdf.Pixmap, mode: str = "normal") -> QPixmap:
    if mode == "dark":
        pix.invert_irect()
    elif mode == "sepia":
        pix.tint_with(*SEPIA)
    samples = pix.samples
    fmt = QImage.Format.Format_RGB888 if pix.n == 3 else QImage.Format.Format_Grayscale8
    img = QImage(samples, pix.width, pix.height, pix.stride, fmt)
    return QPixmap.fromImage(img)       # fromImage data zkopíruje, samples smí zaniknout


class Renderer(QObject):
    tileReady = Signal()
    thumbReady = Signal(object)        # klíč náhledu

    def __init__(self, cache_mb: int = 192, parent=None):
        super().__init__(parent)
        self.cache_bytes = cache_mb * 1024 * 1024
        self.mode = "normal"
        self._tiles: OrderedDict = OrderedDict()     # klíč → (QPixmap, x, y)
        self._bytes = 0
        self._thumbs: OrderedDict = OrderedDict()    # klíč → QPixmap
        self._dls: OrderedDict = OrderedDict()       # (id dokumentu, strana, verze) → DisplayList
        self._want: dict = {}                        # zobrazení → [dlaždice]; dvě zobrazení vedle sebe se střídají
        self._served = None                          # které dostalo dlaždici naposled
        self._want_thumbs: dict = {}                 # vlastník → [úlohy]
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._work)
        self.rendered = 0                            # počítadlo pro testy a měření

    # ---------- klíče ----------
    @staticmethod
    def _sid(src) -> tuple:
        return (id(src.doc), getattr(src, "ver", 0))

    def tile_key(self, src, index, rot, scale, tx, ty) -> tuple:
        return (self._sid(src), index, rot, round(scale * 100000), tx, ty, self.mode)

    def thumb_key(self, src, index, rot, size) -> tuple:
        return (self._sid(src), index, rot, size, self.mode)

    # ---------- dlaždice ----------
    def tile(self, src, index, rot, scale, tx, ty):
        key = self.tile_key(src, index, rot, scale, tx, ty)
        hit = self._tiles.get(key)
        if hit is not None:
            self._tiles.move_to_end(key)
        return hit

    def want_tiles(self, owner, jobs: list) -> None:
        """jobs: [(src, index, rot, scale, tx, ty)] v pořadí důležitosti; nahradí předchozí přání téhož zobrazení."""
        self._want.pop(owner, None)
        if jobs:
            self._want[owner] = jobs
            if not self._timer.isActive():
                self._timer.start()

    def want_thumbs(self, owner, jobs: list) -> None:
        """jobs: [(src, index, rot, size)]."""
        self._want_thumbs[owner] = jobs
        if jobs and not self._timer.isActive():
            self._timer.start()

    def drop_owner(self, owner) -> None:
        self._want.pop(owner, None)
        self._want_thumbs.pop(owner, None)
        if self._served is owner:
            self._served = None

    def thumb(self, src, index, rot, size):
        key = self.thumb_key(src, index, rot, size)
        hit = self._thumbs.get(key)
        if hit is not None:
            self._thumbs.move_to_end(key)
        return hit

    def any_thumb(self, src, index, rot):
        """Jakýkoli hotový náhled stránky (pro hrubé předkreslení, než dorazí ostré dlaždice)."""
        sid = self._sid(src)
        for size in (220, 150, 110):
            hit = self._thumbs.get((sid, index, rot, size, self.mode))
            if hit is not None:
                return hit
        return None

    def _displaylist(self, src, index):
        key = (self._sid(src), index)
        dl = self._dls.get(key)
        if dl is None:
            with look.plain(src.doc[index]) as page:
                dl = page.get_displaylist()
            self._dls[key] = dl
            while len(self._dls) > 8:
                self._dls.popitem(last=False)
        else:
            self._dls.move_to_end(key)
        return dl

    def render_tile(self, src, index, rot, scale, tx, ty):
        """Vykreslí dlaždici hned (bez fronty) a uloží ji do mezipaměti."""
        key = self.tile_key(src, index, rot, scale, tx, ty)
        page = src.doc[index]
        w, h = page.rect.width, page.rect.height
        m = page_matrix(w, h, rot, scale)
        full = pymupdf.Rect(0, 0, w, h) * m
        dev = pymupdf.Rect(tx * TILE, ty * TILE, min((tx + 1) * TILE, round(full.x1)), min((ty + 1) * TILE, round(full.y1)))
        if dev.is_empty:
            return None
        pix = self._displaylist(src, index).get_pixmap(matrix=m, clip=dev * ~m, alpha=False)
        pm = to_qpixmap(pix, self.mode)
        item = (pm, pix.x, pix.y)
        self._tiles[key] = item
        self._bytes += pm.width() * pm.height() * 4
        while self._bytes > self.cache_bytes and len(self._tiles) > 1:
            _k, (old, _x, _y) = self._tiles.popitem(last=False)
            self._bytes -= old.width() * old.height() * 4
        self.rendered += 1
        return item

    def render_thumb(self, src, index, rot, size):
        key = self.thumb_key(src, index, rot, size)
        page = src.doc[index]
        w, h = page.rect.width, page.rect.height
        if rot in (90, 270):
            w, h = h, w
        s = size / max(w, h, 1)
        with look.plain(page):
            pix = page.get_pixmap(matrix=pymupdf.Matrix(s, s).prerotate(rot), alpha=False)
        pm = to_qpixmap(pix, self.mode)
        p = QPainter(pm)                               # tenký rámeček, aby bílá strana nesplývala s pozadím
        p.setPen(QColor(0x80, 0x80, 0x80))
        p.drawRect(0, 0, pm.width() - 1, pm.height() - 1)
        p.end()
        self._thumbs[key] = pm
        while len(self._thumbs) > 4000:
            self._thumbs.popitem(last=False)
        return pm

    # ---------- pracovní smyčka ----------
    def _next_tile(self):
        """Další dlaždice, kterou ještě nikdo nevykreslil. Zobrazení vedle sebe se střídají, aby druhé nečekalo na prázdné ploše."""
        while self._want:
            owner = next((o for o in self._want if o is not self._served), self._served)
            jobs = self._want[owner]
            job = jobs.pop(0)
            if not jobs:
                del self._want[owner]
            self._served = owner
            if self.tile_key(*job) not in self._tiles:
                return job
        return None

    def _work(self):
        job = self._next_tile()
        if job is not None:
            try:
                self.render_tile(*job)
            except Exception:
                self._tiles[self.tile_key(*job)] = (QPixmap(), 0, 0)     # vadná stránka: nezkoušet dokola
            self.tileReady.emit()
            return
        for owner, jobs in list(self._want_thumbs.items()):
            while jobs:
                job = jobs.pop(0)
                key = self.thumb_key(*job)
                if key in self._thumbs:
                    continue
                try:
                    self.render_thumb(*job)
                except Exception:
                    self._thumbs[key] = QPixmap()
                self.thumbReady.emit(key)
                return
        self._timer.stop()

    def busy(self) -> bool:
        return self._timer.isActive()

    # ---------- úklid ----------
    def set_mode(self, mode: str) -> None:
        self.mode = mode if mode in PAPER else "normal"

    def forget(self, src) -> None:
        """Zahodí vše, co patří zavíranému nebo změněnému zdroji."""
        did = id(src.doc)
        for store in (self._tiles, self._thumbs, self._dls):
            for key in [k for k in store if k[0][0] == did]:
                item = store.pop(key)
                if store is self._tiles:
                    self._bytes -= item[0].width() * item[0].height() * 4

    def clear(self) -> None:
        self._tiles.clear()
        self._thumbs.clear()
        self._dls.clear()
        self._bytes = 0
