"""Ikona aplikace kreslená kódem (žádný obrázek z cizího zdroje)."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPolygon
from PySide6.QtCore import QPoint


def pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 64
    p.setPen(QPen(QColor("#404040"), max(1.0, 2 * s)))
    p.setBrush(QColor("#FFFFFF"))
    fold = int(16 * s)
    left, top, right, bottom = int(10 * s), int(4 * s), int(54 * s), int(60 * s)
    p.drawPolygon(QPolygon([QPoint(left, top), QPoint(right - fold, top), QPoint(right, top + fold),
                            QPoint(right, bottom), QPoint(left, bottom)]))
    p.setBrush(QColor("#D0D0D0"))
    p.drawPolygon(QPolygon([QPoint(right - fold, top), QPoint(right, top + fold), QPoint(right - fold, top + fold)]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#C62828"))
    band = QRect(int(4 * s), int(30 * s), int(46 * s), int(20 * s))
    p.drawRect(band)
    f = QFont("Arial")
    f.setBold(True)
    f.setPixelSize(max(6, int(15 * s)))
    p.setFont(f)
    p.setPen(QColor("#FFFFFF"))
    p.drawText(band, Qt.AlignmentFlag.AlignCenter, "PDF")
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(pixmap(size))
    return icon
