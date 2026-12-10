"""Práce s více záložkami: označení Ctrl/Shift+klikem a sloučení otevřených dokumentů (vzhled 0.7, Ondřej 2026-12-10)."""
from __future__ import annotations

import pymupdf

from ..core.vdoc import VDoc
from . import dialogs
from .ops import _msg


def merge_open(win, tabs: list | None = None):
    """Sloučí otevřené dokumenty (v jejich aktuálním stavu, i neuložené změny) do nového dokumentu. Které: záložky
    označené Ctrl/Shift+klikem, jinak výběr v dialogu (Ondřej 2026-12-10 čekal sloučení přímo ze záložek)."""
    from ..core.vdoc import PageRef, Source
    every = [win.tabs.widget(i) for i in range(win.tabs.count())]
    if tabs is None:
        marked = [t for t in every if t in getattr(win, "marked_tabs", set())]
        tabs = marked if len(marked) >= 2 else None
    if tabs is None:
        if len(every) < 2:
            dialogs.info(win, "Sloučit otevřené dokumenty", "Otevřený je jen jeden dokument. Další otevřete, "
                         "nebo použijte Soubor → Sloučit soubory do nového dokumentu.")
            return None
        ans = dialogs.ask(win, "Sloučit otevřené dokumenty", [
            {"key": f"t{i}", "label": "Dokumenty" if i == 0 else "", "kind": "bool", "default": True,
             "text": t.vdoc.name + (" (neuložené změny)" if t.vdoc.dirty else "")} for i, t in enumerate(every)],
            "Sloučí se v pořadí záložek, neuložené změny se vezmou, jak jsou. Pořadí stran pak upravíte v organizéru.\n"
            "Tip: Ctrl+klik nebo Shift+klik na záložky je označí rovnou.", ok_text="Sloučit")
        if ans is None:
            return None
        tabs = [t for i, t in enumerate(every) if ans.get(f"t{i}")]
    if len(tabs) < 2:
        return None
    v = VDoc()
    refs = []
    for t in tabs:
        data = t.vdoc.build().tobytes(garbage=1, deflate=True)
        v.sources.append(Source(t.vdoc.name, pymupdf.open("pdf", data), data=data))
        refs += [PageRef(len(v.sources) - 1, i) for i in range(v.sources[-1].doc.page_count)]
    v.insert(0, refs, "Sloučení otevřených dokumentů")
    v._undo.clear()
    win.marked_tabs = set()
    paint_marks(win)
    tab = win.add_tab(v)
    tab.set_organizer(True)
    win.update_ui()
    _msg(win, f"Sloučeno {len(tabs)} dokumentů, {v.page_count} stran. Pořadí uprav tažením, pak Uložit kopii (F2).", 10000)
    return tab


def mark_tab(win, index: int, shift: bool) -> int:
    """Ctrl+klik na záložku: označit/odznačit (s ní i aktuální); Shift+klik: označit rozsah od aktuální. Vrací počet."""
    marks = win.__dict__.setdefault("marked_tabs", set())
    cur = win.tabs.currentIndex()
    if shift:
        lo, hi = sorted((cur, index))
        marks.clear()
        marks.update(win.tabs.widget(i) for i in range(lo, hi + 1))
    else:
        if not marks and cur >= 0:
            marks.add(win.tabs.widget(cur))
        t = win.tabs.widget(index)
        marks.symmetric_difference_update({t})
    paint_marks(win)
    n = len(marks)
    if n >= 2:
        _msg(win, f"Označeno {n} dokumentů – sloučit: Soubor → Sloučit otevřené dokumenty (Ctrl+Shift+M). "
                  "Klik bez Ctrl označení zruší.", 12000)
    return n


def paint_marks(win):
    from PySide6.QtGui import QColor

    from . import theme
    bar, marks = win.tabs.tabBar(), getattr(win, "marked_tabs", set())
    for i in range(win.tabs.count()):
        on = win.tabs.widget(i) in marks
        bar.setTabTextColor(i, QColor(theme.c["accent"]) if on else QColor())
        name = win.tabs.tabText(i).removeprefix("✓ ")
        win.tabs.setTabText(i, ("✓ " if on else "") + name)


# ---------- stránkové operace ----------
