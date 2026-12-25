"""Obsluha příkazů nad stranami dokumentu: otočit, smazat, vytáhnout, vyměnit, rozdělit, vyvézt. Každá funkce bere hlavní okno."""
from __future__ import annotations

import os

import pymupdf
from PySide6.QtWidgets import QFileDialog, QInputDialog

from ..core import ranges, safeio, tools
from ..core.vdoc import VDoc
from . import dialogs
from .ops import INSERT_FILTER, _base, _msg, plural, target_ok


def rotate(win, deg: int):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if rows:
        tab.vdoc.rotate(rows, deg)
        tab.refresh(rows if tab.organizer() else None)


def delete_pages(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if not rows:
        return
    try:
        n = tab.vdoc.delete(rows)
    except ValueError as e:
        _msg(win, str(e))
        return
    tab.refresh([min(rows[0], tab.vdoc.page_count - 1)])
    _msg(win, f"Smazáno: {plural(n)} (Ctrl+Z vrátí). Na disku se nic nezměnilo, dokud neuložíš.")


def duplicate(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if rows:
        tab.refresh(tab.vdoc.duplicate(rows))


def reverse(win):
    tab = win.tab()
    if not tab:
        return
    rows = tab.target_rows()
    tab.vdoc.reverse(rows if len(rows) > 1 else None)
    tab.refresh()


def undo(win, direction: int):
    tab = win.tab()
    if not tab:
        return
    label = tab.vdoc.undo() if direction > 0 else tab.vdoc.redo()
    if label:
        tab.refresh()
        tab.view.viewport().update()
        _msg(win, ("Vráceno: " if direction > 0 else "Znovu: ") + label, 3000)


def extract(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if not rows:
        return
    folder, base = _base(tab)
    default = safeio.unique_path(os.path.join(folder, f"{base} (strany {ranges.fmt(rows)}).pdf"))
    ans = dialogs.ask(win, "Vytáhnout strany", [
        {"key": "rows", "label": "Strany", "kind": "str", "default": ranges.fmt(rows), "tip": "např. 1-3, 5, 8-"},
        {"key": "path", "label": "Uložit do", "kind": "save", "default": default},
        {"key": "remove", "label": "", "kind": "bool", "text": "odebrat tyto strany z dokumentu", "default": False},
        {"key": "open", "label": "", "kind": "bool", "text": "otevřít nový soubor", "default": False}], ok_text="Vytáhnout")
    if not ans or not ans["path"]:
        return
    if not ans["path"].lower().endswith(".pdf"):
        ans["path"] += ".pdf"
    if not target_ok(win, ans["path"]):
        return
    try:
        idx = ranges.parse(ans["rows"], tab.vdoc.page_count)
        tab.vdoc.save_as(ans["path"], idx) if idx == sorted(set(idx)) else _save_ordered(tab.vdoc, ans["path"], idx)
    except Exception as e:
        dialogs.error(win, "Vytažení se nepodařilo", str(e))
        return
    if ans["remove"]:
        try:
            tab.vdoc.delete(idx)
            tab.refresh()
        except ValueError as e:
            _msg(win, str(e))
    _msg(win, f"Vytaženo: {plural(len(idx))} → {ans['path']}", 8000)
    if ans["open"]:
        win.open_path(ans["path"])


def _save_ordered(vdoc, path: str, idx: list[int]):
    """Uloží strany v zadaném (i přeházeném nebo opakovaném) pořadí."""
    tmp = VDoc()
    tmp.sources = vdoc.sources
    tmp.pages = [vdoc.pages[i] for i in idx]
    tmp.save_as(path)


def replace_page(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if len(rows) != 1:
        _msg(win, "Vyber právě jednu stranu, kterou chceš vyměnit.")
        return
    folder, _b = _base(tab)
    path, _ = QFileDialog.getOpenFileName(win, f"Vyměnit stranu {rows[0] + 1} za…", folder, INSERT_FILTER)
    if not path:
        return
    page = 0
    try:
        probe = pymupdf.open(path)
        count = probe.page_count if not probe.needs_pass else 1
        probe.close()
    except Exception:
        count = 1
    if count > 1:
        n, ok = QInputDialog.getInt(win, "Která strana", f"Soubor má {plural(count)}. Použít stranu:", 1, 1, count)
        if not ok:
            return
        page = n - 1
    try:
        tab.vdoc.replace(rows[0], path, page)
    except Exception as e:
        dialogs.error(win, "Výměna se nepodařila", str(e))
        return
    tab.refresh(rows)
    _msg(win, f"Strana {rows[0] + 1} vyměněna (Ctrl+Z vrátí).")


def split(win):
    tab = win.tab()
    if not tab:
        return
    folder, base = _base(tab)
    ans = dialogs.ask(win, "Rozdělit dokument", [
        {"key": "mode", "label": "Jak", "kind": "choice", "default": "each",
         "choices": [("each", "po N stranách"), ("ranges", "podle rozsahů (části odděl středníkem)"),
                     ("bookmarks", "podle záložek první úrovně")]},
        {"key": "value", "label": "N nebo rozsahy", "kind": "str", "default": "1", "tip": "např. 5   nebo   1-3; 4-10; 11-"},
        {"key": "folder", "label": "Do složky", "kind": "folder", "default": os.path.join(folder, base + " – části")}],
        ok_text="Rozdělit")
    if not ans:
        return
    prog = dialogs.Progress(win, "Rozděluji…")
    try:
        groups = tools.split_groups(tab.vdoc, ans["mode"], ans["value"])
        files = tools.split_to_folder(tab.vdoc, groups, ans["folder"], base, prog.step)
    except Exception as e:
        prog.close()
        dialogs.error(win, "Rozdělení se nepodařilo", str(e))
        return
    prog.close()
    _msg(win, f"Rozděleno na {plural(len(files), 'soubor', 'soubory', 'souborů')} ve složce {ans['folder']}", 10000)
    return files


def export_images(win):
    tab = win.tab()
    if not tab:
        return
    folder, base = _base(tab)
    rows = tab.target_rows()
    ans = dialogs.ask(win, "Strany jako obrázky", [
        {"key": "rows", "label": "Strany", "kind": "str", "default": ranges.fmt(rows) if len(rows) > 1 else "vše"},
        {"key": "fmt", "label": "Formát", "kind": "choice", "default": "png", "choices": [("png", "PNG (bezztrátový)"), ("jpg", "JPEG (menší)")]},
        {"key": "dpi", "label": "Rozlišení", "kind": "int", "default": 150, "min": 36, "max": 1200, "suffix": "DPI"},
        {"key": "gray", "label": "", "kind": "bool", "text": "ve stupních šedi", "default": False},
        {"key": "folder", "label": "Do složky", "kind": "folder", "default": os.path.join(folder, base + " – obrázky")}],
        ok_text="Exportovat")
    if not ans:
        return
    prog = dialogs.Progress(win, "Exportuji obrázky…")
    try:
        idx = ranges.parse(ans["rows"], tab.vdoc.page_count)
        files = tools.export_images(tab.vdoc, idx, ans["folder"], base, ans["fmt"], ans["dpi"], gray=ans["gray"], progress=prog.step)
    except Exception as e:
        prog.close()
        dialogs.error(win, "Export se nepodařil", str(e))
        return
    prog.close()
    _msg(win, f"Uloženo: {plural(len(files), 'obrázek', 'obrázky', 'obrázků')} do {ans['folder']}", 10000)
    return files


def export_text(win):
    tab = win.tab()
    if not tab:
        return
    folder, base = _base(tab)
    path, _ = QFileDialog.getSaveFileName(win, "Text do souboru", os.path.join(folder, base + ".txt"), "Text (*.txt)")
    if path:
        n = tools.export_text(tab.vdoc, range(tab.vdoc.page_count), path)
        _msg(win, f"Uloženo {n} znaků textu → {path}" if n > 50 else "Dokument nemá textovou vrstvu (sken) – soubor je skoro prázdný.", 8000)
        from . import ocr_ui
        ocr_ui.hint(win, "text")
