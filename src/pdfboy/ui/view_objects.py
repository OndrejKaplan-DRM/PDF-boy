"""Věci na straně, na které jde kliknout: poznámky (výběr, posun, velikost, smazání) a pole formuláře (vyplnění na místě).

Přimíchává se do PageView. Myš v režimu čtení se nejdřív zeptá tady; když pod ní nic takového není, označuje se text jako dosud."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

from ..core import annots, comments

MOVABLE = {"FreeText": "text", "Stamp": "razítko nebo obrázek", "Ink": "kresba", "Line": "čára", "Square": "obdélník",
           "Circle": "elipsa", "Polygon": "tvar", "PolyLine": "tvar", "Text": "komentář", "Redact": "značka začernění"}
SIZABLE = {"Stamp", "Ink", "Square", "Circle", "Redact", "FreeText"}
KEEP_RATIO = {"Stamp", "Ink"}                                      # podpis, razítko a obrázek se rožkem nezkreslí (Shift = volně)
EDGE_ONLY = {"Square", "Circle", "Polygon"}                        # uvnitř tvaru jde dál označovat text
TOL = 6                                                            # jak blízko čáry stačí kliknout (obrazové body)
HANDLE = 9
HIDDEN = pymupdf.PDF_ANNOT_IS_HIDDEN | pymupdf.PDF_ANNOT_IS_NO_VIEW


def _near(a, b, p) -> float:
    """Vzdálenost bodu p od úsečky a–b."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    k = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / ((vx * vx + vy * vy) or 1)))
    return ((a[0] + k * vx - p[0]) ** 2 + (a[1] + k * vy - p[1]) ** 2) ** 0.5


class ObjectsMixin:
    """Používá stav PageView: vdoc, r, _rects, _drag a převody souřadnic."""

    def _init_objects(self):
        self.picked: dict | None = None                            # vybraná poznámka {"row", "xref", "type", "rect"}
        self._ghost: QRect | None = None                           # kam se právě táhne
        self._things: dict = {}                                    # strana → (verze dokumentu, poznámky, pole, texty komentářů)
        self.field_edit = None                                     # otevřené políčko formuláře
        self.readonly = False                                      # pravá polovina okna (ui/beside): jen čtení
        for bar in (self.verticalScrollBar(), self.horizontalScrollBar()):
            bar.valueChanged.connect(lambda _v: self.place_field())
        self.pen_color = "#d81a1a"
        self._edited: tuple | None = None                          # (strana, obdélník), který se právě přepisuje v okně

    def show_edited(self, row: int = 0, area=None):
        """Orámuje text, který se právě opravuje; bez obdélníku rámeček zhasne."""
        self._edited = (row, area) if area is not None else None
        self.viewport().update()

    # ---------- co je na straně ----------
    def things(self, i: int) -> tuple[list, list]:
        ref = self.vdoc.pages[i]
        key = (self.vdoc.rev, ref.src, ref.index)
        got = self._things.get(i)
        if got and got[0] == key:
            return got[1], got[2]
        notes, fields, talk = [], [], []
        try:
            page = self.vdoc.load(i)
            replies, talk = comments.replies(page), comments.talk(page)
            for a in comments.shown(page):
                kind = a.type[1]
                if kind in MOVABLE and a.xref not in replies and not a.flags & HIDDEN:
                    lines = a.vertices if kind in ("Ink", "Line", "PolyLine", "Polygon") else None
                    if lines and kind != "Ink":
                        lines = [lines]
                    notes.append({"row": i, "xref": a.xref, "type": kind, "rect": pymupdf.Rect(a.rect), "lines": lines})
            for w in page.widgets() or ():
                if w.field_type not in (pymupdf.PDF_WIDGET_TYPE_SIGNATURE, pymupdf.PDF_WIDGET_TYPE_BUTTON):
                    fields.append({"row": i, "xref": w.xref, "type": w.field_type_string, "rect": pymupdf.Rect(w.rect),
                                   "locked": bool((w.field_flags or 0) & 1), "label": w.field_label or w.field_name or ""})
        except Exception:
            pass                                                   # vadná poznámka nesmí vzít čtení dokumentu
        if len(self._things) > 60:
            self._things.clear()
        self._things[i] = (key, notes, fields, talk)
        return notes, fields

    def talk_at(self, i: int, pos: QPoint) -> str:
        """Text komentáře pod myší (i u zvýraznění), s odpověďmi."""
        self.things(i)
        pt = self.to_page(i, pos)
        return next((text for rect, text in reversed(self._things[i][3]) if rect.contains(pt)), "")

    def note_at(self, i: int, pos: QPoint) -> dict | None:
        pt = self.to_page(i, pos)
        one = self.to_page(i, pos + QPoint(TOL, 0))
        tol = max(1.0, abs(one - pt))
        for n in reversed(self.things(i)[0]):                      # poslední přidaná leží nahoře
            r = n["rect"]
            if not pymupdf.Rect(r.x0 - tol, r.y0 - tol, r.x1 + tol, r.y1 + tol).contains(pt):
                continue
            if n["lines"]:
                if any(_near(a, b, pt) <= tol for ln in n["lines"] for a, b in zip(ln, ln[1:])):
                    return n
            elif n["type"] in EDGE_ONLY:
                inner = pymupdf.Rect(r.x0 + tol, r.y0 + tol, r.x1 - tol, r.y1 - tol)
                if inner.is_empty or not inner.contains(pt):
                    return n
            elif r.contains(pt):
                return n
        return None

    def field_at(self, i: int, pos: QPoint) -> dict | None:
        pt = self.to_page(i, pos)
        return next((f for f in self.things(i)[1] if f["rect"].contains(pt) and not f["locked"]), None)

    def on_screen(self, i: int, rect) -> QRect:
        """Obdélník strany → místo v okně (v bodech Qt, tedy i při zvětšení obrazovky 125 %)."""
        q, d = self.page_rect_on_screen(i, pymupdf.Rect(rect)), self._d()
        return QRect(round(q.x() / d), round(q.y() / d), max(1, round(q.width() / d)), max(1, round(q.height() / d)))

    # ---------- myš ----------
    def _on_handle(self, i: int, pos: QPoint) -> bool:
        if not self.picked or self.picked["row"] != i or self.picked["type"] not in SIZABLE:
            return False
        c = self.on_screen(i, self.picked["rect"]).bottomRight()
        return abs(pos.x() - c.x()) <= HANDLE and abs(pos.y() - c.y()) <= HANDLE

    def press_object(self, i: int, pos: QPoint) -> bool:
        """Stisk nad poznámkou nebo polem. True = myš si bere tenhle modul."""
        if self.readonly:
            if self.field_at(i, pos) or self.note_at(i, pos):
                self.statusText.emit("Tady se jen čte. Upravovat dokument můžeš po „Prohodit“.")
            return False
        self.close_field()
        if self._on_handle(i, pos):
            self._drag = ("object", i, pos, "size")
            return True
        f = self.field_at(i, pos)
        if f:
            self._drag = ("object", i, pos, "field", f)
            return True
        n = self.note_at(i, pos)
        if not n:
            return False
        self.clear_selection()
        self.picked, self._ghost = n, None
        self._drag = ("object", i, pos, "move")
        self.setFocus()
        self.viewport().update()
        return True

    def drag_object(self, pos: QPoint, free: bool = False):
        """Tažení vybrané poznámky nebo jejího rožku; `free` (Shift) = velikost bez ohledu na poměr stran."""
        _k, i, start, how = self._drag[:4]
        if how == "field" or not self.picked:
            return
        q, d = self.on_screen(i, self.picked["rect"]), pos - start
        if self._ghost is None and d.manhattanLength() < 4:
            return
        w, h = max(8, pos.x() - q.x()), max(8, pos.y() - q.y())
        if how == "size" and self.picked["type"] in KEEP_RATIO and not free:
            k = max((w * q.width() + h * q.height()) / (q.width() ** 2 + q.height() ** 2), 8 / min(q.width(), q.height()))
            w, h = round(k * q.width()), round(k * q.height())     # rožek jde po úhlopříčce, nejblíž k myši
        self._ghost = q.translated(d) if how == "move" else QRect(q.x(), q.y(), w, h)
        self.viewport().update()

    def release_object(self, drag, pos: QPoint):
        i, how, ghost = drag[1], drag[3], self._ghost
        self._ghost = None
        if how == "field":
            if (pos - drag[2]).manhattanLength() < 6:
                self.toolEvent.emit("field", i, drag[4])
        elif ghost is not None and self.picked:
            r = pymupdf.Rect(self.to_page(i, ghost.topLeft()), self.to_page(i, ghost.topLeft() + QPoint(ghost.width(), ghost.height())))
            self.toolEvent.emit("move", i, (self.picked["xref"], r.normalize()))
        elif self.picked:
            size = ", rožkem vpravo dole změníš velikost" if self.picked["type"] in SIZABLE else ""
            size += " (se Shiftem i poměr stran)" if self.picked["type"] in KEEP_RATIO else ""
            edit = "" if self.picked["type"] in comments.FIXED else ", dvojklikem přepíšeš text"
            self.statusText.emit(f"Vybráno: {MOVABLE[self.picked['type']]}. Tažením přesuneš{size}{edit}, Delete smaže, Esc zruší výběr.")
        self.viewport().update()

    def pick_at(self, pos: QPoint):
        """Pravý klik vybere poznámku, které se nabídka bude týkat, ať je to vidět; jinde výběr zruší."""
        i = self.page_at(pos)
        hit = annots.annot_at(self.vdoc, i, self.to_page(i, pos)) if i >= 0 else None
        self.pick(i, hit["xref"] if hit else 0)

    def pick(self, i: int, xref: int):
        self._ghost = None
        self.picked = next((n for n in self.things(i)[0] if n["xref"] == xref), None) if xref else None
        self.viewport().update()

    def drop_pick(self):
        if self.picked:
            self.picked, self._ghost = None, None
            self.viewport().update()

    def object_cursor(self, i: int, pos: QPoint):
        """(kurzor, nápověda) nad poznámkou nebo polem; None = nic takového tu není."""
        if self.readonly:
            return None
        if self._on_handle(i, pos):
            return Qt.CursorShape.SizeFDiagCursor, ""
        f = self.field_at(i, pos)
        if f:
            text = f["type"] == "Text"
            return (Qt.CursorShape.IBeamCursor if text else Qt.CursorShape.PointingHandCursor), f"Pole: {f['label']}" if f["label"] else "Pole formuláře"
        n = self.note_at(i, pos)
        return (Qt.CursorShape.SizeAllCursor, "") if n else None

    # ---------- vybraná poznámka ----------
    def paint_pick(self, p: QPainter):
        if self._edited and self.vdoc is not None and self._edited[0] < len(self.vdoc.pages):
            p.resetTransform()
            p.setPen(QPen(QColor(0x1A, 0x73, 0xE8), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.on_screen(*self._edited).adjusted(-4, -3, 4, 3))
        if not self.picked or self.vdoc is None:
            return
        i = self.picked["row"]
        now = next((n for n in self.things(i)[0] if n["xref"] == self.picked["xref"]), None) if i < len(self.vdoc.pages) else None
        if now is None:                                            # poznámka mezitím zmizela (smazání, krok zpět)
            self.picked = None
            return
        self.picked = now
        p.resetTransform()
        q = self._ghost or self.on_screen(i, now["rect"])
        p.setPen(QPen(QColor(0x1A, 0x73, 0xE8), 1, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(q.adjusted(-2, -2, 2, 2))
        if now["type"] in SIZABLE:
            c = q.bottomRight()
            p.fillRect(QRect(c.x() - 3, c.y() - 3, 8, 8), QColor(0x1A, 0x73, 0xE8))

    # ---------- políčko formuláře na místě ----------
    def open_field(self, field: dict, text: str, multiline: bool, done, limit: int = 0):
        """Otevře psaní přímo v poli; done(text, směr) se zavolá po Enteru, Tabu (směr 1/−1) nebo kliknutí jinam."""
        self.close_field()
        q = self.on_screen(field["row"], field["rect"])
        self._field_spot = (field["row"], field["rect"])
        ed = FieldArea(self.viewport()) if multiline else FieldLine(self.viewport())
        ed.start(q.adjusted(-1, -1, 1, 1), text, done, limit)
        self.field_edit = ed

    def place_field(self):
        """Políčko drží na svém místě strany i při posunu a zvětšení."""
        if self.field_edit is not None:
            self.field_edit.setGeometry(self.on_screen(*self._field_spot).adjusted(-1, -1, 1, 1))

    def close_field(self):
        ed, self.field_edit = self.field_edit, None
        if ed is not None:
            ed.finish()


class _Field:
    """Společné pro jednořádkové a víceřádkové pole: dopsání potvrdí Enter, Tab nebo kliknutí jinam, Esc ho zahodí."""

    def start(self, box: QRect, text: str, done, limit: int):
        self.done, self.before = done, text
        f = self.font()
        f.setPixelSize(max(11, min(22, round(box.height() * (0.62 if isinstance(self, QLineEdit) else 0.2)))))
        self.setFont(f)
        self.setGeometry(box)
        self.setStyleSheet("background:#fffbe6; color:#111; border:1px solid #1a73e8; padding:0")
        if isinstance(self, QLineEdit):
            if limit:
                self.setMaxLength(limit)
            self.setText(text)
            self.selectAll()
        else:
            self.setPlainText(text)
        self.show()
        self.setFocus()

    def value(self) -> str:
        return self.text() if isinstance(self, QLineEdit) else self.toPlainText()

    def finish(self, step: int = 0, keep: bool = True):
        done, self.done = self.done, None
        if done is None:
            return
        text = self.value()
        self.hide()
        self.deleteLater()
        if keep:
            done(text if text != self.before else None, step)

    def event(self, e):
        if e.type() == QEvent.Type.KeyPress:
            key = e.key()
            if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                self.finish(-1 if key == Qt.Key.Key_Backtab else 1)
                return True
            if key == Qt.Key.Key_Escape:
                self.finish(keep=False)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and isinstance(self, QLineEdit):
                self.finish()
                return True
        if e.type() == QEvent.Type.ShortcutOverride:               # písmena patří do pole, ne zkratkám okna (T, H, N…);
            mods = e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
            both = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier   # pravý Alt na české klávesnici (@, €)
            if (not mods or mods == both) and not Qt.Key.Key_F1 <= e.key() <= Qt.Key.Key_F35:
                e.accept()
                return True                                        # Ctrl+S, Ctrl+P a F2 dál platí pro okno
        return super().event(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() != Qt.FocusReason.PopupFocusReason:
            self.finish()


class FieldLine(_Field, QLineEdit):
    pass


class FieldArea(_Field, QPlainTextEdit):
    pass
