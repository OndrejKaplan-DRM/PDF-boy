"""Vyrobí packaging/pdfboy.ico z kreslené ikony (spouští se při sestavení)."""
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from pdfboy.ui.icon import pixmap  # noqa: E402

sizes = (16, 24, 32, 48, 64, 256)
blobs = []
for s in sizes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap(s).save(buf, "PNG")
    blobs.append(bytes(buf.data()))
out = os.path.join(ROOT, "packaging", "pdfboy.ico")
with open(out, "wb") as f:                         # ICO s vloženými PNG (Windows Vista a novější)
    f.write(struct.pack("<HHH", 0, 1, len(sizes)))
    offset = 6 + 16 * len(sizes)
    for s, b in zip(sizes, blobs):
        f.write(struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(b), offset))
        offset += len(b)
    for b in blobs:
        f.write(b)
print(out, os.path.getsize(out))
