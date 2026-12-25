"""Vstup do zobrazení dokumentu: myš (výběr textu, posun, odkazy, nástroje, výřez) a klávesy."""
from __future__ import annotations

from html import escape

import pymupdf
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QCursor, QGuiApplication, QImage

from ..core import links, look


class InputMixin:
    """Přimíchává se do PageView; používá jeho stav (vdoc, tool, sel, _drag, _band) a převody souřadnic."""

    # ---------- myš ----------
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.vdoc is None:
            return super().mousePressEvent(e)
        pos = e.position().toPoint()
        i = self.page_at(pos)
        if self.tool in ("rect", "point", "ink", "line") and i >= 0:
            self._drag = ("tool", i, pos)
            self._band = QRect(pos, pos) if self.tool == "rect" else None
            self._path = [pos] if self.tool in ("ink", "line") else []
            return
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier and i >= 0:
            self._drag = ("snap", i, pos)
            self._band = QRect(pos, pos)
            return
        if i >= 0 and self.tool is None and self.press_object(i, pos):
            return
        self.drop_pick()
        if i >= 0:
            pt = self.to_page(i, pos)
            link = self._link_at(i, pt) if self.tool is None else None
            if link:
                self._drag = ("link", i, pos, link)
                return
            k = self._word_at(i, pt)
            if k >= 0:
                if e.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.sel:
                    self.sel = (self.sel[0], (i, k))
                else:
                    self.sel = ((i, k), (i, k))
                self._drag = ("select", i, pos)
                self.viewport().update()
                return
        self.clear_selection()
        self._drag = ("pan", pos, self.horizontalScrollBar().value(), self.verticalScrollBar().value())
        self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._drag is None:
            self._hover(pos)
            return
        kind = self._drag[0]
        if kind == "pan":
            _k, start, hx, vy = self._drag
            d = self._d()
            self.horizontalScrollBar().setValue(hx - round((pos.x() - start.x()) * d))
            self.verticalScrollBar().setValue(vy - round((pos.y() - start.y()) * d))
        elif kind == "link":
            k = self._word_at(self._drag[1], self.to_page(self._drag[1], self._drag[2]), nearest=True)
            if (pos - self._drag[2]).manhattanLength() >= 6 and k >= 0:                # tažení přes odkaz označuje jeho text
                self.sel = ((self._drag[1], k), (self._drag[1], k))
                self._drag = ("select", self._drag[1], self._drag[2])
        elif kind == "select":
            i = self.page_at(pos, clamp=True)
            if i >= 0:
                k = self._word_at(i, self.to_page(i, pos), nearest=True)
                if k >= 0:
                    self.sel = (self.sel[0], (i, k))
                    self.viewport().update()
            self._autoscroll(pos)
        elif kind in ("snap", "tool") and self._band is not None:
            self._band = QRect(self._drag[2], pos)
            self.viewport().update()
        elif kind == "tool" and self._path:
            self._path = [*self._path, pos] if self.tool == "ink" else [self._path[0], pos]
            self.viewport().update()
        elif kind == "object":
            self.drag_object(pos, bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._drag is None:
            return super().mouseReleaseEvent(e)
        pos = e.position().toPoint()
        drag, self._drag = self._drag, None
        kind = drag[0]
        band, self._band = self._band, None
        if kind == "pan":
            self._hover(pos)
        elif kind == "select":
            self.selectionChanged.emit()
            if self.tool == "text" and self.sel:
                if (pos - drag[2]).manhattanLength() >= 4:         # až po tažení; pouhé kliknutí nic nezvýrazní
                    self.toolEvent.emit("text", self.sel_range()[0][0], None)
                else:
                    self.clear_selection()
        elif kind == "link":
            if (pos - drag[2]).manhattanLength() < 6:
                self.linkActivated.emit(drag[1], drag[3])
        elif kind == "snap" and band is not None:
            self._snapshot(drag[1], band.normalized())
        elif kind == "object":
            self.release_object(drag, pos)
        elif kind == "tool" and self.tool in ("ink", "line"):
            path, self._path = self._path, []
            if (path[-1] - path[0]).manhattanLength() >= 3 or len(path) > 3:
                self.toolEvent.emit(self.tool, drag[1], [self.to_page(drag[1], q) for q in path])
        elif kind == "tool":
            i = drag[1]
            if self.tool == "point" or band is None or band.normalized().width() < 4:
                self.toolEvent.emit("point", i, self.to_page(i, pos))
            else:
                b = band.normalized()
                a, c = self.to_page(i, b.topLeft()), self.to_page(i, b.bottomRight())
                r = pymupdf.Rect(a, c)
                r.normalize()
                self.toolEvent.emit("rect", i, r)
        self.viewport().update()

    def mouseDoubleClickEvent(self, e):
        pos = e.position().toPoint()
        i = self.page_at(pos)
        if i >= 0:
            n = self.note_at(i, pos) if self.tool is None and not self.readonly else None
            if n:
                self.toolEvent.emit("edit", i, n["xref"])
                return
            k = self._word_at(i, self.to_page(i, pos))
            if k >= 0:
                self.sel = ((i, k), (i, k))
                self.selectionChanged.emit()
                self.viewport().update()

    def _autoscroll(self, pos: QPoint):
        h = self.viewport().height()
        vb = self.verticalScrollBar()
        if pos.y() < 12:
            vb.setValue(vb.value() - vb.singleStep())
        elif pos.y() > h - 12:
            vb.setValue(vb.value() + vb.singleStep())

    def _hover(self, pos: QPoint):
        i = self.page_at(pos)
        cur = Qt.CursorShape.ArrowCursor
        tip = ""
        if self.tool in ("rect", "point", "ink", "line"):
            cur = Qt.CursorShape.CrossCursor
        elif i >= 0 and self.tool is None and self.object_cursor(i, pos) is not None:
            cur, tip = self.object_cursor(i, pos)
        elif i >= 0:
            pt = self.to_page(i, pos)
            link = self._link_at(i, pt) if self.tool is None else None
            if link:
                cur = Qt.CursorShape.PointingHandCursor
                tip = links.describe(self.vdoc, link)
            elif self._word_at(i, pt) >= 0:
                cur = Qt.CursorShape.IBeamCursor
        self.viewport().setCursor(QCursor(cur))
        self.statusText.emit(tip)
        said = self.talk_at(i, pos) if i >= 0 and self.tool is None else ""
        self.viewport().setToolTip(f"<qt>{escape(said[:2000])}</qt>".replace("\n", "<br>") if said else "")

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            dy = e.angleDelta().y()
            if dy:
                self.zoom_step(1 if dy > 0 else -1, e.position().toPoint())
            e.accept()
            return
        super().wheelEvent(e)

    def contextMenuEvent(self, e):
        pos = e.pos()
        if e.reason() == e.Reason.Keyboard and self.picked:        # klávesa Nabídka patří poznámce, která je vybraná
            pos = self.on_screen(self.picked["row"], self.picked["rect"]).center()
        elif self.vdoc is not None and not self.readonly and not self.sel_range():
            self.pick_at(pos)
        self.menu_pos = pos                        # místo, kterého se příkazy z nabídky týkají…
        self.menuRequested.emit(e.globalPos())
        self.menu_pos = None                       # …ale jen dokud je otevřená, ne příkaz spuštěný později z klávesnice

    # ---------- klávesy ----------
    def keyPressEvent(self, e):
        key, mod = e.key(), e.modifiers()
        vb, hb = self.verticalScrollBar(), self.horizontalScrollBar()
        plain = not (mod & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier))
        if key == Qt.Key.Key_Down and plain:
            vb.setValue(vb.value() + vb.singleStep())
        elif key == Qt.Key.Key_Up and plain:
            vb.setValue(vb.value() - vb.singleStep())
        elif key == Qt.Key.Key_Right and plain:
            if hb.maximum() > 0:
                hb.setValue(hb.value() + hb.singleStep())
            else:
                self.goto(self.current + 1, record=False)
        elif key == Qt.Key.Key_Left and plain:
            if hb.maximum() > 0:
                hb.setValue(hb.value() - hb.singleStep())
            else:
                self.goto(self.current - 1, record=False)
        elif key in (Qt.Key.Key_PageDown, Qt.Key.Key_Space) and plain:
            self.scroll_screens(-1 if mod & Qt.KeyboardModifier.ShiftModifier else 1)
        elif key in (Qt.Key.Key_PageUp, Qt.Key.Key_Backspace) and plain:
            self.scroll_screens(-1)
        elif key == Qt.Key.Key_Home:
            self.goto(0)
        elif key == Qt.Key.Key_End:
            self.goto(len(self._rects) - 1)
        elif key == Qt.Key.Key_Delete and self.picked:
            self.toolEvent.emit("drop", self.picked["row"], self.picked["xref"])
        elif key == Qt.Key.Key_Escape:
            self.clear_selection()
            self.drop_pick()
            self._drag, self._band, self._path = None, None, []
            if self.tool:
                self.toolEvent.emit("cancel", -1, None)
            e.ignore()
        else:
            super().keyPressEvent(e)

    # ---------- výřez do schránky ----------
    def _snapshot(self, i: int, band: QRect):
        if band.width() < 4 or band.height() < 4:
            return
        a, c = self.to_page(i, band.topLeft()), self.to_page(i, band.bottomRight())
        clip = pymupdf.Rect(a, c)
        clip.normalize()
        img = self.render_clip(i, clip)
        if img is not None:
            QGuiApplication.clipboard().setImage(img)
            self.statusText.emit(f"Výřez zkopírován do schránky ({img.width()} × {img.height()} px)")

    def render_clip(self, i: int, clip: pymupdf.Rect | None = None, dpi: int | None = None) -> QImage | None:
        """Stránka (nebo její část) jako obrázek; bez dpi se použije dvojnásobek zobrazení (nejvýš 300 DPI).
        clip je v souřadnicích strany bez otočení (jako vrací to_page)."""
        scale = (dpi / 72) if dpi else min(max(self.scale() * 2, 150 / 72), 300 / 72)
        try:
            with self.vdoc.outgoing() as shown, look.plain(shown.load(i)) as page:
                if clip is not None:                               # get_pixmap chce výřez v souřadnicích otočené strany
                    clip = (pymupdf.Rect(clip) * page.rotation_matrix).normalize()
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale).prerotate(shown.pages[i].rot), clip=clip, alpha=False)
        except Exception:
            return None
        return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
