"""Čárové ikony kreslené kódem: žádné soubory, žádné písmo ikon, nic se nenačítá při startu (kreslí se až při zobrazení).

Ikona je seznam tahů na mřížce 24 × 24. Barvu tahu určuje stav tlačítka (běžný, pod myší, zapnutý, vypnutý) a vzhled
(ui/theme.py). Barevné jsou jen dva tahy, které říkají, co nástroj na stránce zanechá: žlutá fixa a černé začernění."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QIconEngine, QPainter, QPainterPath, QPen, QPixmap

from . import theme

GRID = 24.0
STROKE = 1.7

# tahy: ("l", x1, y1, x2, y2) úsečka · ("p", body, uzavřít) lomená čára · ("r", x, y, š, v, roh) obdélník
#       ("c", sx, sy, r) kružnice · ("d", sx, sy, r) tečka · ("path", kroky) křivka z kroků M, L, C, A (oblouk: x, y, š, v, od, o kolik)
#       ("bar", x1, y1, x2, y2, tloušťka, barva) tlustý barevný tah · ("fill", x, y, š, v, roh, barva) plný obdélník
_FOLDER = [("p", [(3.5, 18.5), (3.5, 5.5), (9, 5.5), (11.2, 8.2), (20.5, 8.2), (20.5, 18.5)], True)]
_BUBBLE = ("p", [(4, 4.8), (20, 4.8), (20, 15.8), (12.6, 15.8), (8, 20), (8, 15.8), (4, 15.8)], True)
_UNDO = [("p", [(8, 4.5), (4, 8.5), (8, 12.5)], False),
         ("path", [("M", 4, 8.5), ("L", 14.5, 8.5), ("A", 9.5, 8.5, 10, 10, 90, -180), ("L", 9.5, 18.5)])]
_ROT = [("path", [("M", 9.8, 18.1), ("A", 5.5, 5.5, 13, 13, 250, -220)]), ("p", [(17.9, 5.2), (17.6, 8.8), (14.4, 7.2)], False)]
ICONS: dict[str, list] = {
    "menu": [("l", 4, 7, 20, 7), ("l", 4, 12, 20, 12), ("l", 4, 17, 20, 17)],
    "open": _FOLDER,
    "folder": _FOLDER,
    "explorer": [("r", 3.5, 4, 17, 16, 1.6), ("l", 9.5, 4, 9.5, 20), ("l", 5.8, 8, 7.2, 8), ("l", 5.8, 11.5, 7.2, 11.5),
                 ("r", 12.3, 7.2, 5.4, 6.8, 0.8)],
    "save": [("p", [(4, 4), (16.5, 4), (20, 7.5), (20, 20), (4, 20)], True), ("p", [(8, 4), (8, 9), (15, 9), (15, 4)], False),
             ("p", [(7.5, 20), (7.5, 14), (16.5, 14), (16.5, 20)], False)],
    "print": [("p", [(7, 8.5), (7, 3.5), (17, 3.5), (17, 8.5)], False),
              ("p", [(7, 16.5), (3.5, 16.5), (3.5, 8.5), (20.5, 8.5), (20.5, 16.5), (17, 16.5)], False),
              ("p", [(7, 13.5), (17, 13.5), (17, 20.5), (7, 20.5)], True)],
    "undo": _UNDO,
    "redo": [("mirror", _UNDO)],
    "up": [("p", [(6, 15), (12, 9), (18, 15)], False)],
    "down": [("p", [(6, 9), (12, 15), (18, 9)], False)],
    "minus": [("l", 5, 12, 19, 12)],
    "plus": [("l", 5, 12, 19, 12), ("l", 12, 5, 12, 19)],
    "fit_width": [("l", 3.5, 5, 3.5, 19), ("l", 20.5, 5, 20.5, 19), ("l", 7, 12, 17, 12),
                  ("p", [(9.6, 9.2), (6.8, 12), (9.6, 14.8)], False), ("p", [(14.4, 9.2), (17.2, 12), (14.4, 14.8)], False)],
    "fit_page": [("r", 6, 3.5, 12, 17, 1.4), ("l", 12, 7.6, 12, 16.4),
                 ("p", [(9.7, 9.9), (12, 7.6), (14.3, 9.9)], False), ("p", [(9.7, 14.1), (12, 16.4), (14.3, 14.1)], False)],
    "grid": [("r", 4, 4, 6.8, 6.8, 1.3), ("r", 13.2, 4, 6.8, 6.8, 1.3), ("r", 4, 13.2, 6.8, 6.8, 1.3), ("r", 13.2, 13.2, 6.8, 6.8, 1.3)],
    "search": [("c", 10.5, 10.5, 6), ("l", 15, 15, 20, 20)],
    "more": [("d", 6, 12, 1.5), ("d", 12, 12, 1.5), ("d", 18, 12, 1.5)],
    "close": [("l", 6.5, 6.5, 17.5, 17.5), ("l", 17.5, 6.5, 6.5, 17.5)],
    # nástroje na stránku (levý pruh)
    "select": [("p", [(6.5, 3.5), (6.5, 18.6), (10.4, 15), (13, 20.6), (15.3, 19.5), (12.7, 14), (17.9, 14)], True)],
    "note": [_BUBBLE, ("l", 8, 8.6, 16, 8.6), ("l", 8, 12, 13.5, 12)],
    "marker": [("bar", 4.5, 20.3, 19.5, 20.3, 3.4, "marker"),
               ("p", [(19.1, 9.1), (14.9, 4.9), (7.4, 12.4), (11.6, 16.6)], True),
               ("p", [(8.3, 13.3), (5.6, 18.2), (10.7, 15.7)], False)],
    "text": [("l", 5, 5.5, 19, 5.5), ("l", 12, 5.5, 12, 19), ("l", 9.2, 19, 14.8, 19), ("l", 5, 5.5, 5, 8.2), ("l", 19, 5.5, 19, 8.2)],
    "sign": [("l", 3.5, 20, 20.5, 20),
             ("path", [("M", 4, 15.5), ("C", 6, 5.5, 9.8, 5.5, 8.6, 12), ("C", 8, 16.2, 11.4, 15.4, 12.8, 11.2),
                       ("C", 13.6, 9, 15.4, 9.6, 14.8, 12.2), ("C", 14.4, 14.6, 17.2, 15, 20, 11.6)])],
    "redact": [("l", 4, 6, 20, 6), ("fill", 3.5, 9.6, 17, 5, 1, "ink"), ("l", 4, 18.2, 14, 18.2)],
    "tools": [("r", 3.5, 8, 17, 11.5, 2), ("p", [(9, 8), (9, 4.8), (15, 4.8), (15, 8)], False), ("l", 3.5, 13, 20.5, 13)],
    # panely (pravý pruh)
    "pages": [("r", 6.5, 3.5, 11, 7.6, 1.3), ("r", 6.5, 13, 11, 7.6, 1.3)],
    "outline": [("d", 5, 6, 1.3), ("l", 9, 6, 20, 6), ("d", 8.5, 12, 1.3), ("l", 12.5, 12, 20, 12), ("d", 8.5, 18, 1.3), ("l", 12.5, 18, 18, 18)],
    "comments": [_BUBBLE, ("d", 8.5, 10.3, 1.1), ("d", 12, 10.3, 1.1), ("d", 15.5, 10.3, 1.1)],
    "results": [("c", 8.5, 8.3, 4.6), ("l", 11.9, 11.7, 14.6, 14.4), ("l", 16, 5.5, 20.5, 5.5), ("l", 17.5, 9.8, 20.5, 9.8),
                ("l", 4, 17, 20.5, 17), ("l", 4, 20.5, 14.5, 20.5)],
    # příkazy v nabídkách a v liště (0.4)
    "link": [("r", 2.8, 8.5, 10.8, 7, 3.5), ("r", 10.4, 8.5, 10.8, 7, 3.5)],
    "attach": [("p", [(8.2, 8), (8.2, 16.2), (9.4, 19), (12, 20.2), (14.6, 19), (15.8, 16.2), (15.8, 6.6), (14.9, 4.6), (13.2, 3.8), (11.5, 4.6),
                       (10.7, 6.6), (10.7, 15.4), (12, 16.8), (13.3, 15.4), (13.3, 8)], False)],
    "copy": [("p", [(15.5, 7.5), (15.5, 4), (4, 4), (4, 16.5), (8, 16.5)], False), ("r", 8, 7.5, 12, 13, 1.6)],
    "check": [("r", 4, 4, 16, 16, 2), ("p", [(8, 12.3), (11, 15.2), (16.2, 8.8)], False)],
    "trash": [("l", 4, 6.5, 20, 6.5), ("p", [(9, 6.5), (9, 4), (15, 4), (15, 6.5)], False),
              ("p", [(6, 6.5), (7, 20.5), (17, 20.5), (18, 6.5)], False), ("l", 10, 10.5, 10, 16.5), ("l", 14, 10.5, 14, 16.5)],
    "rotate_r": _ROT,
    "rotate_l": [("mirror", _ROT)],
    "underline": [("path", [("M", 7.5, 4), ("L", 7.5, 11), ("A", 7.5, 6.5, 9, 9, 180, 180), ("L", 16.5, 4)]), ("l", 5.5, 20, 18.5, 20)],
    "strike": [("path", [("M", 16.3, 6.8), ("C", 15, 4, 8, 4, 8, 7.8), ("C", 8, 11.2, 16, 12, 16, 15.8), ("C", 16, 20, 9, 20.2, 7.6, 17.2)]),
               ("l", 4, 12, 20, 12)],
    "info": [("c", 12, 12, 8.5), ("l", 12, 11, 12, 16.5), ("d", 12, 7.9, 1.1)],
    "help": [("c", 12, 12, 8.5), ("path", [("M", 9.4, 9.6), ("C", 9.4, 6.6, 14.6, 6.6, 14.6, 9.6), ("C", 14.6, 11.8, 12, 11.6, 12, 14)]),
             ("d", 12, 17, 1.1)],
    "image": [("r", 3.5, 5, 17, 14, 1.8), ("p", [(3.5, 16.5), (9, 11), (13, 15), (15.5, 12.5), (20.5, 17.5)], False), ("c", 15.5, 9, 1.6)],
    "export": [("p", [(10, 4.5), (4.5, 4.5), (4.5, 19.5), (19.5, 19.5), (19.5, 14)], False), ("l", 11, 13, 19.5, 4.5),
               ("p", [(13.5, 4.5), (19.5, 4.5), (19.5, 10.5)], False)],
    "ocr": [("p", [(4, 8.5), (4, 4), (8.5, 4)], False), ("p", [(15.5, 4), (20, 4), (20, 8.5)], False),
            ("p", [(20, 15.5), (20, 20), (15.5, 20)], False), ("p", [(8.5, 20), (4, 20), (4, 15.5)], False),
            ("l", 8.5, 8.5, 15.5, 8.5), ("l", 12, 8.5, 12, 16)],
    "lock": [("r", 5.5, 10.5, 13, 9.5, 1.6), ("path", [("M", 8.5, 10.5), ("L", 8.5, 8), ("A", 8.5, 4.5, 7, 7, 180, -180), ("L", 15.5, 10.5)])],
    "page_add": [("r", 5.5, 3.5, 13, 17, 1.4), ("l", 12, 9, 12, 15), ("l", 9, 12, 15, 12)],
    "settings": [("l", 4, 7, 7.2, 7), ("c", 9.6, 7, 2.4), ("l", 12, 7, 20, 7), ("l", 4, 17, 12, 17), ("c", 14.4, 17, 2.4), ("l", 16.8, 17, 20, 17)],
}


def _path(steps) -> QPainterPath:
    path = QPainterPath()
    for s in steps:
        if s[0] == "M":
            path.moveTo(s[1], s[2])
        elif s[0] == "L":
            path.lineTo(s[1], s[2])
        elif s[0] == "C":
            path.cubicTo(s[1], s[2], s[3], s[4], s[5], s[6])
        elif s[0] == "A":
            path.arcTo(QRectF(s[1], s[2], s[3], s[4]), s[5], s[6])
    return path


def _strokes(p: QPainter, items, pen: QPen):
    for it in items:
        kind = it[0]
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "l":
            p.drawLine(QPointF(it[1], it[2]), QPointF(it[3], it[4]))
        elif kind == "p":
            path = QPainterPath(QPointF(*it[1][0]))
            for pt in it[1][1:]:
                path.lineTo(*pt)
            if it[2]:
                path.closeSubpath()
            p.drawPath(path)
        elif kind == "r":
            p.drawRoundedRect(QRectF(it[1], it[2], it[3], it[4]), it[5], it[5])
        elif kind == "c":
            p.drawEllipse(QPointF(it[1], it[2]), it[3], it[3])
        elif kind == "d":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pen.color())
            p.drawEllipse(QPointF(it[1], it[2]), it[3], it[3])
        elif kind == "path":
            p.drawPath(_path(it[1]))
        elif kind == "bar":
            wide = QPen(QColor(theme.c[it[6]]), it[5], Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(wide)
            p.drawLine(QPointF(it[1], it[2]), QPointF(it[3], it[4]))
        elif kind == "fill":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.c[it[6]]) if pen.color().alpha() == 255 else pen.color())
            p.drawRoundedRect(QRectF(it[1], it[2], it[3], it[4]), it[5], it[5])
        elif kind == "mirror":
            p.save()
            p.translate(GRID, 0)
            p.scale(-1, 1)
            _strokes(p, it[1], pen)
            p.restore()


def draw(p: QPainter, rect: QRectF, name: str, color: QColor):
    """Nakreslí ikonu do obdélníku (na střed, čtvercově)."""
    side = min(rect.width(), rect.height())
    k = side / GRID
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2)
    p.scale(k, k)
    pen = QPen(color, max(STROKE, 1.25 / k), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    if name.startswith("text:"):                                   # příkaz bez vlastní ikony: první písmena názvu
        font = QFont(p.font())
        font.setPixelSize(14)
        font.setBold(True)
        p.setFont(font)
        p.setPen(color)
        p.drawText(QRectF(0, 0, GRID, GRID), Qt.AlignmentFlag.AlignCenter, name[5:])
    else:
        _strokes(p, ICONS[name], pen)
    p.restore()


def _color(mode, state) -> QColor:
    if mode == QIcon.Mode.Disabled:
        col = QColor(theme.c["ink3"])
        col.setAlpha(150)                      # i barevné tahy vyblednou
        return col
    if state == QIcon.State.On:
        return QColor(theme.c["accent"])
    return QColor(theme.c["ink"] if mode in (QIcon.Mode.Active, QIcon.Mode.Selected) else theme.c["ink2"])


class _Engine(QIconEngine):
    def __init__(self, name: str):
        super().__init__()
        self.name = name
        self._cache: dict = {}

    def paint(self, painter, rect, mode, state):
        draw(painter, QRectF(rect), self.name, _color(mode, state))

    def _render(self, w: int, h: int, mode, state) -> QPixmap:
        key = (w, h, int(mode.value), int(state.value), theme.name)
        pm = self._cache.get(key)
        if pm is None:
            pm = QPixmap(w, h)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            self.paint(p, QRect(QPoint(0, 0), QSize(w, h)), mode, state)
            p.end()
            self._cache[key] = pm
        return pm

    def pixmap(self, size, mode, state):
        return self._render(size.width(), size.height(), mode, state)

    def scaledPixmap(self, size, mode, state, scale):
        """Qt 6.12 posílá logickou velikost a měřítko zvlášť: kreslí se přímo v pixelech obrazovky, takže je ikona
        ostrá i při 125 % (výchozí chování by zvětšilo menší obrázek)."""
        pm = QPixmap(self._render(round(size.width() * scale), round(size.height() * scale), mode, state))
        pm.setDevicePixelRatio(scale)
        return pm

    def actualSize(self, size, mode, state):
        return QSize(size)

    def clone(self):
        return _Engine(self.name)


_icons: dict[str, QIcon] = {}


def solid(name: str, color: str, size: int = 16) -> QIcon:
    """Ikona jednou pevnou barvou (např. bílá na modré hlavičce panelu), ostrá i při měřítku 125–200 %."""
    ic = QIcon()
    for scale in (1.0, 1.25, 1.5, 2.0):
        px = QPixmap(round(size * scale), round(size * scale))
        px.fill(Qt.GlobalColor.transparent)
        px.setDevicePixelRatio(scale)
        p = QPainter(px)
        draw(p, QRectF(0, 0, size, size), name, QColor(color))
        p.end()
        ic.addPixmap(px)
    return ic


def icon(name: str) -> QIcon:
    ic = _icons.get(name)
    if ic is None:
        ic = _icons[name] = QIcon(_Engine(name))
    return ic
