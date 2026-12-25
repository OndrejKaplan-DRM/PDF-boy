"""Čtecí rámeček v zobrazení dokumentu, zatímco OCR nebo převod čte stránku na pozadí (Ondřej 2026-12-10: „něco dělá,
něco mele, posouvá se… lítá nějaké čtení, kurzor, kde zrovna čteš“).

Proces OCR (PDFboy-cli … --json) hlásí kroky: „strana“ (začíná stránka), text kroku a „slova“ (rámečky přečtených
slov na zobrazené stránce a jejich nejistota). Podle toho se kreslí:
  čtení      červený paprsek jede přes stránku shora dolů (stránka se právě čte),
  proud      OCR-boy hlásí řádek po řádku, jak je opravdu čte („řádek“): přečtená slova se hned podbarví
             a červený čtecí rámeček stojí na řádku, který právě dočetl,
  slova      vestavěné OCR pošle slova až najednou: červený čtecí rámeček po nich přeskakuje v pořadí čtení;
             přečtená slova zůstanou podbarvená: jistá zeleně, nejistá žlutě,
  dozvuk     po stránce zůstanou žlutá místa ke kontrole ještě chvíli vidět.
Je to jen ukázka postupu: vadná událost nic neshodí a na výsledek nemá vliv. Dokument za čtením sám listuje, dokud se člověk nepohne;
po konci se vrátí tam, kde byl, a do míst pro „Zpět v prohlížení“ se nic z toho nepíše."""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen

RED = QColor("#E5484D")
SURE = QColor(46, 158, 91, 45)
UNSURE = QColor(255, 214, 0, 120)
BEAM_PERIOD = 2.4                  # s na jeden průchod paprsku
WORDS_PER_S = 40.0                 # rychlost čtecího rámečku
SWEEP_MAX = 4.0                    # nejdéle s na stránku (dlouhá strana jede rychleji)
AFTERGLOW = 4.0                    # s, po které zůstanou vidět žlutá místa
STILL = 0.01                       # o kolik výšky strany se místo smí lišit, aby šlo jen o zaokrouhlení, ne o pohyb člověka


def reading_order(boxes: list) -> list:
    """Rámečky [x0, y0, x1, y1, nejisté] v pořadí čtení: po řádcích shora, v řádku zleva."""
    if not boxes:
        return []
    hs = sorted(b[3] - b[1] for b in boxes)
    tol = 0.5 * max(1.0, hs[len(hs) // 2])
    rows: list[list] = []
    for b in sorted(boxes, key=lambda b: (b[1] + b[3]) / 2):
        c = (b[1] + b[3]) / 2
        if rows and c - rows[-1][0] <= tol:
            rows[-1][1].append(b)
        else:
            rows.append([c, [b]])
    return [b for _c, row in rows for b in sorted(row, key=lambda b: b[0])]


class LiveRead(QObject):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.page = -1
        self.boxes: list = []
        self.mode = "čtení"
        self.t0 = time.monotonic()
        self.ending = False
        self.home = self.put = view.location()                     # kde člověk čte a kam okno naposledy postavilo čtení
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)
        view.live = self
        self.timer.start()

    # --- události z procesu ---
    def start_page(self, index: int) -> None:
        self.page, self.boxes, self.mode, self.t0 = index, [], "čtení", time.monotonic()
        try:
            if self._led() and index not in self.view.visible_pages():
                self.view.goto(index, record=False)
                self.put = self.view.location()
        except Exception:
            pass

    def _led(self) -> bool:
        """Okno je pořád tam, kam ho postavilo čtení. Jakmile se člověk jednou pohne sám, čtení už ho nikam netahá ani nevrací."""
        if self.put is not None:
            (page, high), (was, there) = self.view.location(), self.put
            if page != was or abs(high - there) > STILL:
                self.put = None
        return self.put is not None

    def _back(self) -> None:
        if self._led() and self.put != self.home:
            self.view.goto(*self.home, record=False)
        self.put = None

    def add_line(self, boxes: list) -> None:
        """Právě dočtený řádek (OCR-boy): slova přibudou hned, rámeček skočí na ně."""
        line = [b for b in boxes if len(b) >= 5]
        if not line:
            return
        if self.mode != "proud":
            self.boxes, self.mode = [], "proud"
        self.boxes += line
        self.last = line
        self.t0 = time.monotonic()

    def words(self, boxes: list, swept: bool = False) -> None:
        """Všechna slova stránky. swept = už byla ukázána po řádcích (proud): rovnou dozvuk, žádné druhé čtení."""
        self.boxes = reading_order([b for b in boxes if len(b) >= 5])
        self.mode, self.t0 = ("dozvuk" if swept else "slova"), time.monotonic()

    def finish(self) -> None:
        """Konec práce: vrátit se, kde člověk četl, dojet čtecím rámečkem a dozvukem, pak zmizet."""
        self.ending = True
        self._back()
        if self.mode in ("čtení", "proud"):
            self.stop()

    def stop(self) -> None:
        self._back()
        self.timer.stop()
        if getattr(self.view, "live", None) is self:
            self.view.live = None
        self.view.viewport().update()

    # --- čas ---
    def _sweep_time(self) -> float:
        return min(SWEEP_MAX, len(self.boxes) / WORDS_PER_S) if self.boxes else 0.0

    def _tick(self) -> None:
        t = time.monotonic() - self.t0
        if self.mode == "slova" and t >= self._sweep_time():
            self.mode, self.t0 = "dozvuk", time.monotonic()
        elif self.mode == "dozvuk" and t >= AFTERGLOW and self.ending:
            self.stop()
            return
        self.view.viewport().update()

    # --- kreslení (volá view_paint._paint_overlays pro stránku `i`) ---
    def paint(self, p: QPainter, m, dx: int, dy: int, w: int, h: int) -> None:
        t = time.monotonic() - self.t0
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.mode == "čtení":
            y = dy + (t % BEAM_PERIOD) / BEAM_PERIOD * h
            top = max(dy, y - 0.12 * h)                            # stopa za paprskem
            g = QLinearGradient(0, top, 0, y)
            g.setColorAt(0, QColor(229, 72, 77, 0))
            g.setColorAt(1, QColor(229, 72, 77, 70))
            p.fillRect(QRectF(dx, top, w, y - top), g)
            p.setPen(QPen(RED, 2))
            p.drawLine(int(dx), int(y), int(dx + w), int(y))
        elif self.mode == "proud":
            for b in self.boxes:
                p.fillRect(self._rect(b, m, dx, dy), UNSURE if b[4] else SURE)
            last = getattr(self, "last", None)
            if last:
                rs = [self._rect(b, m, dx, dy) for b in last]
                frame = QRectF(min(r.left() for r in rs), min(r.top() for r in rs), 0, 0)
                frame.setRight(max(r.right() for r in rs))
                frame.setBottom(max(r.bottom() for r in rs))
                p.setPen(QPen(RED, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(frame.adjusted(-3, -3, 3, 3))
        else:
            n = len(self.boxes)
            upto = n if self.mode == "dozvuk" else min(n, int(t / max(1e-6, self._sweep_time()) * n))
            for k, b in enumerate(self.boxes[:upto]):
                r = self._rect(b, m, dx, dy)
                if self.mode == "dozvuk":
                    if b[4]:
                        p.fillRect(r, UNSURE)
                else:
                    p.fillRect(r, UNSURE if b[4] else SURE)
            if self.mode == "slova" and upto < n:
                r = self._rect(self.boxes[upto], m, dx, dy).adjusted(-3, -3, 3, 3)
                p.setPen(QPen(RED, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r)
        p.restore()

    @staticmethod
    def _rect(b, m, dx: int, dy: int) -> QRectF:
        import pymupdf
        q = pymupdf.Rect(b[:4]) * m
        return QRectF(dx + q.x0, dy + q.y0, max(1.0, q.width), max(1.0, q.height))
