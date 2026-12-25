"""Ctrl+C a Ctrl+V na poznámce: komentář, podpis, razítko, kresba nebo značka začernění na jinou stranu, do jiného dokumentu i na
všechny označené strany naráz. Zkopírovanou poznámku drží program stejně jako zkopírované strany (`ops_tabs.hold`)."""
from __future__ import annotations

from PySide6.QtGui import QGuiApplication

from ..core import annots, comments, noteclip
from . import annot_ui, ops_tabs
from .ops import _msg, plural


def target(win) -> dict | None:
    """Poznámka, které se týká Ctrl+C a Ctrl+X: ta pod otevřenou místní nabídkou, vybraná na straně, nebo řádek panelu Komentáře,
    když je v něm klávesnice."""
    tab, panel = win.tab(), win.annot_panel
    if tab is None or tab.organizer():
        return None
    if panel.list.hasFocus():
        return panel.current()
    picked = tab.view.picked
    return annot_ui.at_cursor(win) or (annots.annot(tab.vdoc, picked["row"], picked["xref"]) if picked else None)


def copy(win, hit: dict, cut: bool = False) -> bool:
    vdoc, what = win.tab().vdoc, annot_ui.NAMES.get(hit["type"], hit["type"])
    if hit["type"] not in noteclip.KINDS:
        if hit["text"]:
            QGuiApplication.clipboard().setText(hit["text"])
        _msg(win, f"Na jiné místo jde přenést komentář, text, kresba, podpis a razítko, {what} ne."
                  + (" Zkopírovaný je aspoň text komentáře." if hit["text"] else ""), 9000)
        return False
    clip = win.guarded("Poznámku nejde zkopírovat", noteclip.take, vdoc, hit["row"], hit["xref"])
    if not clip:
        return False
    page = vdoc.load(hit["row"])
    up = comments.replies(page)
    said = " Odpovědi na komentář se nepřenášejí." if any(up.get(a.xref) == hit["xref"] for a in comments.shown(page)) else ""
    if cut and not annot_ui.delete_note(win, hit):
        return False
    ops_tabs.hold(win, {"note": clip}, hit["text"])
    _msg(win, (f"Vyjmuto: {what} (Ctrl+Z vrátí)." if cut else f"Zkopírováno: {what}.") + said
         + " Ctrl+V vloží na stranu před tebou, v organizéru (F4) na všechny označené strany.", 10000)
    return True


def paste(win, c: dict) -> list[int]:
    """Z místní nabídky na místo kliknutí, jinak na totéž místo strany, kde poznámka byla; v organizéru a v náhledech na všechny
    označené strany jedním krokem."""
    tab, clip = win.tab(), c["note"]
    what = annot_ui.NAMES[clip.kind]
    if tab is None:
        _msg(win, "Poznámku není kam vložit. Otevři nejdřív dokument.")
        return []
    pos = None if tab.organizer() else getattr(tab.view, "menu_pos", None)
    i = tab.view.page_at(pos) if pos is not None else -1
    rows, at = ([i], tab.view.to_page(i, pos)) if i >= 0 else (tab.target_rows(), None)
    new = win.guarded("Poznámku nejde vložit", noteclip.put, tab.vdoc, rows, clip, at)
    if not new:
        return []
    annot_ui._after_edit(win, tab)
    if clip.kind == "Redact":
        _msg(win, f"K začernění označeno oblastí: {tab.vdoc.redact_pending}. Obsah se odstraní při uložení (F2).", 0)
    elif len(new) > 1 or tab.organizer():
        _msg(win, f"Vloženo na {plural(len(new), 'stranu', 'strany', 'stran')}: {what}. Vrátit jde přes Ctrl+Z.", 9000)
    else:
        _msg(win, f"Vloženo na stranu {rows[0] + 1}: {what}. Tažením posuneš, Ctrl+Z vrátí.", 9000)
    if len(new) == 1 and not tab.organizer():
        (row, xref), = new.items()
        tab.view.pick(row, xref)
        tab.view.show_rect(row, tab.view.picked["rect"], record=False)
    return list(new)
