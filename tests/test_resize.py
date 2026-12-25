"""Podpis, razítko a obrázek se tažením za rožek nezkreslí; se Shiftem jde poměr stran změnit. Tvary se mění volně jako dřív."""
import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from uihelp import copy_of, settle

from pdfboy.core import annots, edits

LEFT, NONE, SHIFT = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier


def _send(view, kind, pos, mods):
    vp = view.viewport()
    held = LEFT if kind != QEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton
    button = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else LEFT
    QApplication.sendEvent(vp, QMouseEvent(kind, QPointF(pos), QPointF(vp.mapToGlobal(pos)), button, held, mods))


def _pull(view, a, b, mods=NONE):
    _send(view, QEvent.Type.MouseButtonPress, a, mods)
    for k in (0.4, 1):
        _send(view, QEvent.Type.MouseMove, a + QPoint(round((b - a).x() * k), round((b - a).y() * k)), mods)
    _send(view, QEvent.Type.MouseButtonRelease, b, mods)


def _corner(view, rect) -> QPoint:
    return view.on_screen(0, rect).bottomRight()


@pytest.fixture()
def tab(win, app, pdfs, tmp_path):
    win.open_path(copy_of(pdfs, "text", tmp_path))
    settle(win, app)
    return win.tab()


def _put(tab, app, kind):
    if kind == "Stamp":
        edits.text_stamp(tab.vdoc, 0, (200, 200), "SCHVÁLENO", "25. 12. 2026")
    elif kind == "Ink":
        edits.shape(tab.vdoc, 0, "pero", [(120, 220), (160, 180), (200, 230), (300, 200)])
    else:
        edits.shape(tab.vdoc, 0, "obdélník", [(120, 180), (300, 230)])
    tab.view.viewport().update()
    app.processEvents()
    return next(a for a in annots.list_annots(tab.vdoc) if a["type"] == kind)


def _pick(tab, a):
    r = a["rect"]
    line = next(n for n in tab.view.things(0)[0] if n["xref"] == a["xref"])
    tab.view.picked = line
    return r


@pytest.mark.parametrize("kind, mods, move, kept", [("Stamp", NONE, (90, 10), True), ("Stamp", NONE, (-40, -4), True), ("Stamp", SHIFT, (90, 0), False),
                                                    ("Ink", NONE, (0, 60), True), ("Square", NONE, (90, 0), False)])
def test_corner_keeps_the_ratio(tab, app, kind, mods, move, kept):
    r = _pick(tab, _put(tab, app, kind))
    corner = _corner(tab.view, r)
    _pull(tab.view, corner, corner + QPoint(*move), mods)
    now = next(a for a in annots.list_annots(tab.vdoc) if a["type"] == kind)["rect"]
    assert abs(now.width - r.width) > 5 or abs(now.height - r.height) > 5
    assert abs(now.x0 - r.x0) < 2 and abs(now.y0 - r.y0) < 2
    change = (now.width / now.height) / (r.width / r.height)
    assert (abs(change - 1) < 0.03) is kept, change


def test_a_tiny_signature_does_not_collapse(tab, app):
    r = _pick(tab, _put(tab, app, "Stamp"))
    corner = _corner(tab.view, r)
    _pull(tab.view, corner, tab.view.on_screen(0, pymupdf.Rect(r.x0 - 50, r.y0 - 50, r.x0, r.y0)).topLeft())
    now = next(a for a in annots.list_annots(tab.vdoc) if a["type"] == "Stamp")["rect"]
    assert min(now.width, now.height) > 2 and abs((now.width / now.height) / (r.width / r.height) - 1) < 0.15
