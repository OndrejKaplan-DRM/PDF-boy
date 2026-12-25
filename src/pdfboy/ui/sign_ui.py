"""Podpis a razítko z obrázku: naposledy použité obrázky po ruce, bílý papír průhledný, a kopie se vším napevno."""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCursor, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import QFileDialog, QMenu

from ..core import safeio
from . import dialogs, ops
from .annot_ui import _msg, set_tool

FILES = "Obrázky (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)"
KEEP = 8                                                           # kolik obrázků si nabídka pamatuje (jen cesty, nic nekopíruje)


def known(win) -> list[str]:
    """Obrázky použité naposledy, které na disku pořád jsou."""
    return [p for p in win.cfg.state.get("images", []) if os.path.isfile(p)]


def pick_image(win, path: str | None = None):
    """Vybere obrázek a zapne nástroj, kterým se umístí tažením. Napoprvé z disku, příště z nabídky posledních."""
    if not win.tab():
        return
    if path is None:
        if known(win) and dialogs.path_hook is None:
            _menu(win).exec(QCursor.pos())
            return
        path = _browse(win)
    if path:
        use(win, path)


def _browse(win) -> str:
    if dialogs.path_hook is not None:
        return dialogs.path_hook("Obrázek k vložení (podpis, razítko)") or ""
    last = (known(win) or [win.cfg.state.get("last_image", "")])[0]
    return QFileDialog.getOpenFileName(win, "Obrázek k vložení (podpis, razítko)", last, FILES)[0]


def use(win, path: str) -> None:
    tab = win.tab()
    path = os.path.abspath(path)
    win.cfg.state["last_image"] = path
    win.cfg.state["images"] = [path, *(p for p in known(win) if os.path.normcase(p) != os.path.normcase(path))][:KEEP]
    tab.image_path = path
    set_tool(win, "image")


def clear_paper(win) -> bool:
    return bool(win.cfg.state.get("image_clear", True))


def _icon(path: str) -> QIcon:
    """Zmenšenina do nabídky; čte se rovnou zmenšená, ať velká fotka nabídku nezdrží."""
    r = QImageReader(path)
    size = r.size()
    if size.isValid():
        r.setScaledSize(size.scaled(QSize(96, 36), Qt.AspectRatioMode.KeepAspectRatio))
    return QIcon(QPixmap.fromImage(r.read()))


def _menu(win) -> QMenu:
    m = QMenu(win)
    m.setStyleSheet("QMenu { icon-size: 96px; }")
    for p in known(win):
        a = m.addAction(_icon(p), os.path.basename(p), lambda p=p: use(win, p))
        a.setToolTip(p)
    m.setToolTipsVisible(True)
    m.addSeparator()
    m.addAction("Jiný obrázek…", lambda: (lambda p: use(win, p) if p else None)(_browse(win)))
    white = m.addAction("Bílý papír obrázku je průhledný")
    white.setCheckable(True)
    white.setChecked(clear_paper(win))
    white.toggled.connect(lambda on: win.cfg.state.__setitem__("image_clear", on))
    m.addAction("Zapomenout tenhle seznam", lambda: win.cfg.state.pop("images", None))
    return m


# ---------- kopie se vším napevno ----------
def save_flat(win, path: str | None = None) -> str:
    """Kopie, ve které jsou poznámky, podpis a vyplněná pole součástí strany: příjemce je vidí i vytiskne v každém programu
    a nejdou smazat ani posunout. Otevřený dokument se nemění."""
    tab = win.tab()
    if not tab:
        return ""
    from ..core import edits
    if path is None:
        folder = os.path.dirname(tab.path) if tab.path else win.cfg.state.get("last_dir", "")
        base = os.path.splitext(tab.vdoc.name)[0] or "dokument"
        path = dialogs.save_path(win, "Uložit kopii s podpisem a poznámkami napevno",
                                 safeio.copy_name(os.path.join(folder, base + ".pdf"), "napevno"), "pdf")
        if not path:
            return ""
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    if not ops.target_ok(win, path):
        return ""
    doc = None
    try:
        doc = tab.vdoc.build()
        done, notes = edits.flatten(doc)
        tab.vdoc.save_as(path, doc=doc)
    except Exception as e:
        dialogs.error(win, "Kopii nejde uložit", str(e))
        return ""
    _msg(win, f"Napevno: {done} prvků → {path}" + (f" (lístky s komentářem zůstaly lístky: {notes})" if notes else ""), 12000)
    return path
