"""Obsluha příkazů zobrazení a okna: schránka, info, přechod na stranu, barvy, lišty, odkazy, hledání ve složce.
Každá funkce bere hlavní okno."""
from __future__ import annotations

import os
import subprocess
import sys

import pymupdf
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QInputDialog

from ..core import docinfo, search as csearch
from . import dialogs
from .ops import _msg


def active_view(win):
    """Zobrazení, se kterým se právě pracuje: pravá polovina, když je v ní klávesnice, jinak dokument v záložce."""
    if win.beside is not None and win.beside.tab is not None and win.beside.view.hasFocus():
        return win.beside.view
    tab = win.tab()
    return tab.view if tab else None


def copy(win, lines: bool = False):
    """Označený text do schránky: běžně po odstavcích, lines=True přesně po řádcích, jak jsou na straně."""
    tab = win.tab()
    if tab and active_view(win) is not tab.view:
        win.beside.copy(lines)
        return
    if not tab:
        return
    from . import ops_tabs
    if ops_tabs.on_pages(win, tab):                                # v organizéru a v náhledech se kopírují strany (D-063)
        ops_tabs.copy_pages(win)
        return
    text = tab.view.selected_text(lines=lines)
    if text:
        QGuiApplication.clipboard().setText(text)
        _msg(win, f"Zkopírováno {len(text)} znaků" + ("." if lines else " po odstavcích; po řádcích Ctrl+Shift+C."), 3500)
        from . import ocr_ui
        ocr_ui.hint(win, "copy")                                   # rozbitá vrstva skenu → nabídnout rozpoznat znovu (D-039)
    else:
        from . import ocr_ui
        ocr_ui.hint(win, "select")                                 # na skenu není co kopírovat → nabídnout OCR


def select_all(win):
    tab = win.tab()
    if tab:
        tab.grid.selectAll() if tab.organizer() and active_view(win) is tab.view else active_view(win).select_all()


def copy_page_image(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if rows:
        img = tab.view.render_clip(rows[0], dpi=150)
        if img is not None:
            QGuiApplication.clipboard().setImage(img)
            _msg(win, f"Strana {rows[0] + 1} zkopírována jako obrázek ({img.width()} × {img.height()} px).")


def show_info(win):
    tab = win.tab()
    if not tab or not tab.vdoc.main:
        return
    src = tab.vdoc.file_source()
    dlg = dialogs.InfoDialog(win, f"Info – {tab.vdoc.name}", docinfo.collect(src.doc, src.path),
                             deep_fn=lambda: docinfo.collect(src.doc, src.path, deep=True))
    dlg.exec()


def reveal(win, tab=None):
    tab = tab or win.tab()
    if not tab or not tab.path:
        return
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(tab.path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(tab.path)))


def copy_path(win, tab=None):
    tab = tab or win.tab()
    if tab and tab.path:
        QGuiApplication.clipboard().setText(os.path.normpath(tab.path))
        _msg(win, "Cesta zkopírována.", 2500)


def goto_page(win):
    tab, view = win.tab(), active_view(win)
    if not tab:
        return
    count = view.vdoc.page_count
    n, ok = QInputDialog.getInt(win, "Na stranu", f"Strana (1–{count}):", view.current + 1, 1, count)
    if ok:
        if view is tab.view:
            tab.set_organizer(False)
        view.goto(n - 1)


def set_facing(win, on: bool):
    tab = win.tab()
    if tab:
        tab.view.set_mode("facing" if on else "single")
        win.tell_beside("set_mode", tab.view.mode)
    win.cfg.set("view.mode", "facing" if on else "single")


def set_colors(win, mode: str):
    win.renderer.set_mode(mode)
    win.cfg.set("view.colors", mode)
    for t in win.all_tabs():
        t.grid_model.reset()
        t.side_model.reset()
        t.view.viewport().update()


def toggle_colors(win, mode: str):
    """Týž příkaz podruhé barvy vypne: na tmavé čtení stačí jedna zkratka nebo vlastní tlačítko na liště."""
    set_colors(win, "normal" if win.renderer.mode == mode else mode)


def set_organizer(win, on: bool):
    tab = win.tab()
    if tab:
        tab.set_organizer(on)
        win.update_ui()


def toggle_bar(win, key: str, widget):
    vis = not widget.isVisible()
    widget.setVisible(vis)
    win.cfg.set(key, vis)
    from . import chrome
    chrome.ensure_reachable(win)


def toggle_menubar(win):
    from . import theme
    if not theme.modern():
        _msg(win, "V klasickém vzhledu je řádek nabídek vidět vždy.")
        return
    toggle_bar(win, "ui.menubar", win.menuBar())


def follow_link(win, tab, i: int, link: dict):
    kind = link.get("kind")
    if kind == pymupdf.LINK_GOTO and "page" in link:
        row = tab.vdoc.find_ref(tab.vdoc.pages[i].src, link["page"])
        if row < 0:
            _msg(win, "Cílová strana odkazu v dokumentu není.")
            return
        to = link.get("to")
        h = tab.vdoc.page_size(row)[1]
        y = (pymupdf.Point(to) * tab.vdoc.to_view(row)).y if to is not None else 0.0
        tab.view.goto(row, max(0.0, min(0.95, y / h if h else 0.0)))
    elif kind == pymupdf.LINK_URI and link.get("uri"):
        win.open_external(link["uri"])
    else:
        _msg(win, f"Odkaz mimo dokument: {link.get('file') or link.get('uri') or link.get('name') or ''}")


def tool_event(win, tab, kind: str, i: int, data):
    from . import tools_ui
    tools_ui.tool_event(win, tab, kind, i, data)


def find_in_folder(win, needle: str | None = None, folder: str | None = None, recursive: bool = False):
    tab = win.tab()
    if needle is None:
        start = os.path.dirname(tab.path) if tab and tab.path else win.cfg.state.get("last_dir", "")
        ans = dialogs.ask(win, "Hledat ve všech PDF ve složce", [
            {"key": "needle", "label": "Hledat", "kind": "str", "default": win.findbar.edit.text()},
            {"key": "folder", "label": "Složka", "kind": "folder", "default": start},
            {"key": "rec", "label": "", "kind": "bool", "text": "včetně podsložek", "default": False}], ok_text="Hledat")
        if not ans or not ans["needle"].strip() or not ans["folder"]:
            return
        needle, folder, recursive = ans["needle"], ans["folder"], ans["rec"]
    files = csearch.list_pdfs(folder, recursive)
    win.results.clear(f"Hledám „{needle}“ v {len(files)} souborech…")
    win.side.setCurrentWidget(win.results)
    win.dock.show()
    prog = dialogs.Progress(win, "Hledám ve složce…", len(files))
    total = found_files = skipped = 0
    for k, path in enumerate(files):
        if not prog.step(k, len(files), os.path.basename(path)):
            break
        hits = csearch.search_file(path, needle)
        if hits is None:
            skipped += 1
            continue
        if hits:
            found_files += 1
        for page, snip in hits:
            total += 1
            win.results.add(f"{os.path.basename(path)} · str. {page + 1}: {snip}", (path, page), path)
    prog.close()
    win.results.head.setText(f"„{needle}“: {total} stran s nálezem v {found_files} souborech z {len(files)}"
                             + (f" ({skipped} přeskočeno – heslo nebo vada)" if skipped else ""))
    return total
