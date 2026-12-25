"""Odkazy v okně: kliknutí na odkaz, přidání, změna, odebrání a odkazy z adres napsaných v textu (core/links.py, D-106)."""
from __future__ import annotations

import os
import re

import pymupdf
from PySide6.QtGui import QGuiApplication

from ..core import links
from . import annot_ui, dialogs, tools_ui
from .annot_ui import _after_edit, _msg, set_tool

HINT = "Odkaz: táhni myší přes místo, na které se má klikat. Klik na orámovaný odkaz ho změní. Esc nástroj ukončí."
WHERE = "Webová adresa (www.example.cz), e-mail, nebo číslo strany v tomto dokumentu."
# příkazy prohlížeči v odkazu: listování jde do poloviny okna, ve které se kliklo, ostatní spouští okno
MOVES = {"NextPage": lambda v: v.current + 1, "PrevPage": lambda v: v.current - 1, "FirstPage": lambda v: 0,
         "LastPage": lambda v: v.vdoc.page_count - 1}
CALLS = {"GoBack": "go.back", "GoForward": "go.fwd", "Print": "file.print", "Find": "edit.find", "SaveAs": "file.save_copy"}


# ---------- kliknutí na odkaz ----------
def follow(win, tab, _row: int, link: links.Link):
    if link.web:
        _open_web(win, link.web)
    elif link.page:
        to = links.landing(tab.vdoc, link)
        if to is None:
            _msg(win, "Strana, na kterou odkaz vedl, v dokumentu není.")
            return
        high = tab.vdoc.page_size(to[0])[1]
        tab.view.goto(to[0], max(0.0, min(0.95, to[1] / high if high else 0.0)))
    elif link.file:
        _open_file(win, tab, link.file)
    elif link.act in MOVES:
        tab.view.goto(MOVES[link.act](tab.view))
    elif link.act in CALLS and tab.view is not win.tab().view:     # příkazy okna platí pro dokument vlevo, tady by se spletly
        _msg(win, "Tenhle odkaz spouští příkaz a příkazy platí pro levou polovinu. Prohoď poloviny a klikni znovu.")
    elif link.act in CALLS:
        win.cmd.run(CALLS[link.act])
    else:
        _msg(win, f"Odkaz spouští příkaz ({link.act}). PDF-boy příkazy z dokumentů nespouští.")


def _open_web(win, web: str):
    """Prohlížeči nebo poště se předá jen webová adresa a e-mail. „file:“ a příkazy jiných programů může mít v odkazu i cizí PDF."""
    if re.match(r"(https?|ftp|mailto|tel):", web, re.I):
        win.open_external(web)
    else:
        _msg(win, f"Odkaz vede na „{web}“. PDF-boy z odkazů otevírá jen webové adresy a e-maily.", 10000)


def _open_file(win, tab, name: str):
    """Odkaz na jiný soubor: PDF, které leží, kde má, se otevře v nové záložce. Nic jiného se nespouští a na síťové disky se
    nesahá (už samotný dotaz na ně prozradí cizímu serveru jméno a otisk hesla do Windows)."""
    path = re.sub(r"^/([a-zA-Z])/", r"\1:/", name.replace("\\", "/"))        # „/C/složka“ je v PDF zápis disku
    if re.match(r"(https?|ftp|mailto):", path, re.I):
        _open_web(win, path)
        return
    remote = path.startswith("//") or re.match(r"[a-zA-Z][\w+.-]+:", path)
    full = "" if remote or not (tab.path or os.path.isabs(path)) else os.path.normpath(os.path.join(os.path.dirname(tab.path or ""), path))
    if full.lower().endswith(".pdf") and os.path.isfile(full):
        win.open_path(full)
    elif full.lower().endswith(".pdf"):
        _msg(win, f"Odkaz vede na soubor {full}, ten tam není.", 10000)
    else:
        _msg(win, f"Odkaz vede na „{name}“. PDF-boy z odkazů otevírá jen PDF na tomto počítači.", 10000)


# ---------- co je pod myší ----------
def at_cursor(win) -> tuple[int, links.Link] | None:
    """(strana, odkaz) na místě, kde se otevřela místní nabídka."""
    tab = win.tab()
    pos = getattr(tab.view, "menu_pos", None) if tab and not tab.organizer() else None
    i = tab.view.page_at(pos) if pos is not None else -1
    link = tab.view._link_at(i, tab.view.to_page(i, pos)) if i >= 0 else None
    return (i, link) if link else None


def _need(win) -> tuple[int, links.Link] | None:
    hit = at_cursor(win)
    if not hit:
        _msg(win, "Klikni pravým tlačítkem přímo na odkaz.")
    return hit


def open_here(win):
    if hit := _need(win):
        follow(win, win.tab(), *hit)


def copy_here(win):
    hit = _need(win)
    if hit:
        text = hit[1].web.removeprefix("mailto:") or links.describe(win.tab().vdoc, hit[1])
        QGuiApplication.clipboard().setText(text)
        _msg(win, f"Zkopírováno: {text}")


def edit_here(win):
    if hit := _need(win):
        _edit(win, win.tab(), *hit)


def remove_here(win):
    hit = _need(win)
    if hit and hit[1].n >= 0:
        tab = win.tab()
        win.guarded("Odkaz nejde odebrat", links.remove, tab.vdoc, {hit[0]: [hit[1].n]})
        _done(win, tab, "Odkaz odebraný, text pod ním zůstal.")
    elif hit:
        _msg(win, "Tohle je jen adresa napsaná v textu, odkaz na ní není. Že se dá na adresy v textu klikat, se vypíná v Nastavení.")


# ---------- přidání a změna ----------
def _done(win, tab, text: str):
    _after_edit(win, tab)
    _msg(win, text + " Vrátit jde přes Ctrl+Z.", 9000)


def ask_target(win, pages: int, now: str = "", title: str = "Odkaz") -> tuple[str, int] | None:
    """Zeptá se, kam má odkaz vést; dokud odpovědi nerozumí, řekne proč a ptá se znovu."""
    say = WHERE
    while True:
        ans = dialogs.ask(win, title, [{"key": "to", "label": "Kam vede", "kind": "str", "default": now}], say, ok_text="Hotovo")
        if ans is None or not ans["to"].strip():
            return None
        now = ans["to"]
        try:
            return links.parse(now, pages)
        except ValueError as e:
            say = str(e)


def _make(win, tab, spots: dict[int, list], now: str = ""):
    target = ask_target(win, tab.vdoc.page_count, now, "Nový odkaz")
    if target is None:
        return False
    win.guarded("Odkaz nejde přidat", links.add, tab.vdoc, spots, target)
    tab.view.clear_selection()
    _done(win, tab, f"Odkaz přidaný: {target[0] or f'strana {target[1] + 1}'}.")
    return True


def _edit(win, tab, row: int, link: links.Link):
    """Změní, kam odkaz vede. Z adresy, která je jen napsaná v textu, odkaz teprve udělá."""
    if link.n < 0:
        _make(win, tab, {row: [link.rect]}, link.web)
        return
    to = links.landing(tab.vdoc, link) if link.page else None
    target = ask_target(win, tab.vdoc.page_count, link.web or (f"strana {to[0] + 1}" if to else ""), "Změnit odkaz")
    if target is not None:
        win.guarded("Odkaz nejde změnit", links.change, tab.vdoc, row, link.n, target)
        _done(win, tab, f"Odkaz teď vede jinam: {target[0] or f'strana {target[1] + 1}'}.")


def add(win):
    """Označený text se stane odkazem; bez označení zapne nástroj, kterým se místo odkazu natáhne myší."""
    tab = win.tab()
    if not tab:
        return
    rng = tab.view.sel_range() if not tab.organizer() else None
    if not rng:
        set_tool(win, None if tab.tool_name == "link" else "link")
        return
    spots = {i: rects for i in range(rng[0][0], rng[1][0] + 1) if (rects := tab.view.sel_rects(i))}
    said = [ln.web for ln in links.written([(0, 0, 0, 0, tab.view.selected_text().strip(), 0, 0, 0)])]
    _make(win, tab, spots, said[0] if len(said) == 1 else "")


def on_tool(win, tab, kind: str, i: int, data):
    if kind == "cancel":
        set_tool(win, None)
    elif kind == "rect":
        _make(win, tab, {i: [data]})
    elif kind == "point":
        link = tab.view._link_at(i, pymupdf.Point(data))
        if link:
            _edit(win, tab, i, link)
        else:
            _msg(win, "Tady odkaz není. Nový uděláš tažením přes místo, na které se má klikat.")


# ---------- celý dokument ----------
def from_text(win):
    """Z webových adres a e-mailů napsaných v textu udělá odkazy, které fungují i v jiných programech."""
    tab = win.tab()
    if not tab:
        return 0
    prog = dialogs.Progress(win, "Hledám adresy v textu…", tab.vdoc.page_count)
    found = []
    try:
        for row in range(tab.vdoc.page_count):
            if not prog.step(row, tab.vdoc.page_count, f"strana {row + 1}"):
                return 0
            found += [(row, ln) for ln in links.written(tab.view.words(row), links.on_page(tab.vdoc, row))]
    finally:
        prog.close()
    if not found:
        _msg(win, "V textu není žádná webová adresa ani e-mail bez odkazu.")
        return 0
    webs = list(dict.fromkeys(ln.web.removeprefix("mailto:") for _r, ln in found))
    if not dialogs.confirm(win, "Odkazy z adres v textu", f"Adres v textu: {len(webs)}, třeba {', '.join(webs[:3])}.\n\nUdělat z nich odkazy?",
                           "Udělat odkazy", "Storno"):
        return 0
    win.guarded("Odkazy nejde přidat", links.add_many, tab.vdoc, [({row: [ln.rect]}, (ln.web, -1)) for row, ln in found], "Odkazy z adres v textu")
    _done(win, tab, f"Odkazů přidáno: {len(found)}.")
    return len(found)


def remove_all(win):
    tab = win.tab()
    every = links.everywhere(tab.vdoc) if tab else {}
    n = sum(len(v) for v in every.values())
    if not n:
        _msg(win, "V dokumentu žádné odkazy nejsou.")
        return 0
    if not dialogs.confirm(win, "Odebrat všechny odkazy", f"Odebrat z dokumentu všechny odkazy ({n})? Text pod nimi zůstane.", "Odebrat", "Storno"):
        return 0
    win.guarded("Odkazy nejde odebrat", links.remove, tab.vdoc, every, "Odebrání všech odkazů")
    _done(win, tab, f"Odebraných odkazů: {n}.")
    return n


def register(win):
    c = win.cmd.add
    c("link.add", "Přidat odkaz…", lambda: add(win), "Ctrl+K", group="Odkazy")
    c("link.open", "Otevřít odkaz", lambda: open_here(win), group="Odkazy")
    c("link.copy", "Kopírovat adresu odkazu", lambda: copy_here(win), group="Odkazy")
    c("link.edit", "Změnit odkaz…", lambda: edit_here(win), group="Odkazy")
    c("link.remove", "Odebrat odkaz", lambda: remove_here(win), group="Odkazy")
    c("link.from_text", "Udělat odkazy z adres v textu…", lambda: from_text(win), group="Odkazy")
    c("link.remove_all", "Odebrat všechny odkazy…", lambda: remove_all(win), group="Odkazy")
    annot_ui.HINTS["link"] = HINT
    annot_ui.KINDS["link"] = "rect"
    tools_ui._TOOL_HANDLERS["link"] = on_tool
