"""Práce s více záložkami: označení Ctrl/Shift+klikem a sloučení otevřených dokumentů (vzhled 0.7, Ondřej 2026-12-10),
strany mezi dokumenty přes schránku i tažením a více souborů přetažených do okna (volba 3b, 2026-12-17; D-062, D-063)."""
from __future__ import annotations

import os
import uuid
import weakref

import pymupdf
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QGuiApplication

from ..core import safeio, steady
from ..core.vdoc import VDoc
from . import dialogs, windows
from .ops import _msg, plural

PAGES_MIME = "application/x-pdfboy-strany"     # ve schránce systému jen značka; strany nebo poznámku drží okno (win.page_clip)
DOCS = ("dokument", "dokumenty", "dokumentů")
DROP_ASK, DROP_MERGE, DROP_OPEN = "zeptat", "sloucit", "zvlast"       # hodnoty nastavení files.drop_many


def merge_open(win, tabs: list | None = None):
    """Sloučí otevřené dokumenty (v jejich aktuálním stavu, i neuložené změny) do nového dokumentu. Které: záložky
    označené Ctrl/Shift+klikem, jinak výběr v dialogu (Ondřej 2026-12-10 čekal sloučení přímo ze záložek)."""
    from ..core.vdoc import PageRef, Source
    every = windows.tabs(win)
    if tabs is None:
        marked = [t for t in every if t in getattr(win, "marked_tabs", set())]
        tabs = marked if len(marked) >= 2 else None
    if tabs is None:
        if len(every) < 2:
            dialogs.info(win, "Sloučit otevřené dokumenty", "Otevřený je jen jeden dokument. Další otevři, "
                         "nebo použij Soubor → Sloučit soubory do nového dokumentu.")
            return None
        ans = dialogs.ask(win, "Sloučit otevřené dokumenty", [
            {"key": f"t{i}", "label": "Dokumenty" if i == 0 else "", "kind": "bool", "default": True,
             "text": t.vdoc.name + (" (neuložené změny)" if t.vdoc.dirty else "")} for i, t in enumerate(every)],
            "Sloučí se v pořadí záložek, neuložené změny se vezmou, jak jsou. Pořadí stran pak upravíš v organizéru.\n"
            "Tip: Ctrl+klik nebo Shift+klik na záložky je označí rovnou.", ok_text="Sloučit")
        if ans is None:
            return None
        tabs = [t for i, t in enumerate(every) if ans.get(f"t{i}")]
    if len(tabs) < 2:
        return None
    v = VDoc()
    refs = []
    for t in tabs:
        data = steady.tobytes(t.vdoc.build(), garbage=1, deflate=True)
        v.sources.append(Source(t.vdoc.name, pymupdf.open("pdf", data), data=data))
        refs += [PageRef(len(v.sources) - 1, i) for i in range(v.sources[-1].doc.page_count)]
    v.insert(0, refs, "Sloučení otevřených dokumentů")
    v._undo.clear()
    win.marked_tabs = set()
    paint_marks(win)
    tab = win.add_tab(v)
    tab.set_organizer(True)
    win.update_ui()
    _msg(win, f"Sloučeno: {plural(len(tabs), *DOCS)}, {plural(v.page_count)}. Pořadí uprav tažením, pak Uložit kopii (F2).", 10000)
    return tab


def mark_tab(win, index: int, shift: bool) -> int:
    """Ctrl+klik na záložku: označit/odznačit (s ní i aktuální); Shift+klik: označit rozsah od aktuální. Vrací počet."""
    marks = win.__dict__.setdefault("marked_tabs", set())
    docs = win.all_tabs()                                          # Průzkumník označit nejde
    if win.tabs.widget(index) not in docs:
        return len(marks)
    cur = win.tabs.currentIndex() if win.tab() else -1
    if shift:
        lo, hi = sorted((cur if cur >= 0 else index, index))
        marks.clear()
        marks.update(t for t in docs if lo <= win.tabs.indexOf(t) <= hi)
    else:
        if not marks and cur >= 0:
            marks.add(win.tabs.widget(cur))
        t = win.tabs.widget(index)
        marks.symmetric_difference_update({t})
    paint_marks(win)
    n = len(marks)
    if n >= 2:
        _msg(win, f"Označeno: {plural(n, *DOCS)}. Sloučit: Soubor → Sloučit otevřené dokumenty (Ctrl+Shift+M). "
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


# ---------- strany mezi dokumenty: schránka a tažení ----------
def on_pages(win, tab) -> bool:
    """Míří Ctrl+C a Ctrl+X na strany, ne na text? V organizéru vždy; při čtení jen z náhledů stran v bočním panelu."""
    side = win.side_grid
    return tab.organizer() or (side.model() is tab.side_model and side.hasFocus() and bool(side.selected_rows()))


def _pages_bytes(tab, rows: list[int]) -> bytes:
    """Strany ve stavu, v jakém jsou teď (i s neuloženými poznámkami a otočením), jako samostatné PDF v paměti."""
    doc = tab.vdoc.build(rows, pins=True)
    try:
        return steady.tobytes(doc, garbage=1, deflate=True)
    finally:
        doc.close()


def _marked(clip: dict) -> bool:
    """Nese schránka systému ještě naši značku? Jiné kopírování (i v jiném programu) ji přepíše."""
    mime = QGuiApplication.clipboard().mimeData()
    return bool(mime is not None and mime.hasFormat(PAGES_MIME) and bytes(mime.data(PAGES_MIME).data()) == clip["token"])


def hold(win, clip: dict, text: str = "") -> None:
    """Zapamatuje si zkopírované strany nebo poznámku. Do schránky systému jde jen značka a u komentáře jeho text pro jiné programy."""
    clip["token"] = uuid.uuid4().hex.encode()
    win.page_clip = None                                           # stará sada pryč dřív, než schránka ohlásí změnu
    mime = QMimeData()
    mime.setData(PAGES_MIME, clip["token"])
    if text:
        mime.setText(text)
    QGuiApplication.clipboard().setMimeData(mime)
    clip["solo"] = not _marked(clip)                               # schránka systému značku nevzala → data drží jen okno
    win.page_clip = clip
    if not win.shared.clip_watched:                                # jiné kopírování je z paměti uvolní, i když se tohle okno zavře
        win.shared.clip_watched = True
        QGuiApplication.clipboard().dataChanged.connect(win.shared.clip_changed)


def copy_pages(win, cut: bool = False) -> int:
    """Označené strany (v organizéru nebo v náhledech; jinak aktuální strana) zkopíruje do schránky, s `cut` je pak
    vyjme. Zdrojovou záložku jde potom zavřít: strany drží okno, ve schránce systému je jen značka."""
    tab = win.tab()
    rows = sorted(tab.target_rows()) if tab else []
    if not rows:
        return 0
    if cut and len(rows) >= tab.vdoc.page_count:
        _msg(win, "Vyjmout nejde všechny strany, dokument by zůstal prázdný. Zkopíruj je (Ctrl+C) a záložku pak zavři.", 9000)
        return 0
    refs = [tab.vdoc.pages[r] for r in rows]
    hold(win, {"data": _pages_bytes(tab, rows), "count": len(rows), "name": tab.vdoc.name,
               "home": weakref.ref(tab.vdoc), "refs": refs, "vers": [tab.vdoc.sources[r.src].ver for r in refs]})
    if cut:
        tab.vdoc.delete(rows)
        tab.refresh([min(rows[0], tab.vdoc.page_count - 1)])
        _msg(win, f"Vyjmuto: {plural(len(rows))} (Ctrl+Z vrátí). Vlož je Ctrl+V sem nebo do jiného dokumentu.", 9000)
    else:
        _msg(win, f"Zkopírováno: {plural(len(rows))}. Vlož je Ctrl+V – sem, nebo po přepnutí do jiného dokumentu.", 9000)
    return len(rows)


def cut_pages(win) -> int:
    """Vyjmutí jen tam, kde jsou strany označené: při čtení by Ctrl+X nepozorovaně odebralo stranu, kterou máš před sebou.
    Tam se vyjme poznámka, na kterou se kliklo."""
    tab = win.tab()
    if tab and not on_pages(win, tab):
        from . import note_clip
        if hit := note_clip.target(win):
            return int(note_clip.copy(win, hit, cut=True))
        _msg(win, "Vyjmout jde poznámka, na kterou klikneš, a strany v organizéru (F4) nebo v náhledech: označ je a stiskni Ctrl+X.", 8000)
        return 0
    return copy_pages(win, cut=True)


def clip(win) -> dict | None:
    """Zkopírované strany nebo poznámka, dokud je ve schránce systému naše značka; po jiném kopírování je okno pustí z paměti."""
    c = getattr(win, "page_clip", None)
    if c and not c["solo"] and not _marked(c):
        c = win.page_clip = None
    return c


def forget_clip(win) -> None:
    """Okno se zavírá: strany z paměti pustit a ze schránky vzít naši značku (bez okna k ničemu není; kdyby v ní zůstala,
    Qt by po ní při ukončení programu sáhlo a proces by spadl)."""
    c, board = getattr(win, "page_clip", None), QGuiApplication.clipboard()
    if c and _marked(c):
        text = board.text()                                        # zkopírovaný komentář jde vložit do mailu i po zavření
        board.setText(text) if text else board.clear()
    win.page_clip = None


def paste_pages(win) -> list[int]:
    """Vloží zkopírované strany za označené (nebo za aktuální) stranu; bez otevřeného dokumentu z nich udělá nový. Zkopírovanou
    poznámku vloží na stranu."""
    c = clip(win)
    if c is None:
        _msg(win, "Ve schránce nejsou žádné strany ani poznámka. Klikni na poznámku nebo označ strany v organizéru (F4) a stiskni Ctrl+C.", 8000)
        return []
    if "note" in c:
        from . import note_clip
        return note_clip.paste(win, c)
    tab = win.tab()
    if tab is None:
        v = VDoc()
        new = v.insert_bytes(0, c["data"], c["name"], "Vložení zkopírovaných stran")
        v._undo.clear()
        tab = win.add_tab(v)
        tab.set_organizer(True)
        win.update_ui()
        _msg(win, f"Nový dokument ze schránky: {plural(len(new))} z dokumentu {c['name']}. Ulož ho přes Uložit kopii (F2).", 9000)
        return new
    rows = tab.target_rows()
    at = (max(rows) + 1) if rows else tab.vdoc.page_count
    if c["home"]() is tab.vdoc:
        new = tab.vdoc.paste(at, c["refs"], c["vers"], c["data"], c["name"])
    else:
        new = tab.vdoc.insert_bytes(at, c["data"], c["name"], "Vložení zkopírovaných stran")
    tab.refresh(new)
    _msg(win, f"Vloženo: {plural(len(new))} (Ctrl+Z vrátí) z dokumentu {c['name']}.", 8000)
    return new


def drop_pages(win, info: dict, dest: int | None) -> list[int]:
    """Strany přetažené myší z jiného dokumentu (záložka se při tažení nad ní sama přepne): zkopírují se sem, zdroj
    zůstane, jak byl. `dest` je místo v mřížce stran, None = puštěno na stránku při čtení (za aktuální stranu)."""
    tab = win.tab()
    src = next((t for t in windows.tabs(win) if info.get("model") in (id(t.grid_model), id(t.side_model))), None)
    if tab is None or src is None:
        return []
    rows = sorted(r for r in info.get("rows", []) if 0 <= r < src.vdoc.page_count)
    if not rows:
        return []
    if src is tab:                                                 # z náhledů do organizéru téhož dokumentu = přesun
        if dest is None:
            return []
        new = tab.vdoc.move(rows, dest)
        tab.refresh(new)
        return new
    at = dest if dest is not None else min(tab.view.current + 1, tab.vdoc.page_count)
    new = tab.vdoc.insert_bytes(at, _pages_bytes(src, rows), src.vdoc.name, "Vložení stran přetažených z jiného dokumentu")
    tab.refresh(new)
    _msg(win, f"Zkopírováno sem: {plural(len(new))} (Ctrl+Z vrátí) z dokumentu {src.vdoc.name}; tam zůstaly.", 9000)
    return new


# ---------- soubory přetažené do okna ----------
def dropped(win, paths: list[str]):
    """Soubory přetažené do okna. Jeden se otevře; u více souborů, které jdou sloučit (PDF a obrázky), se okno zeptá,
    nebo udělá, co je v nastavení `files.drop_many`. Sloučení řadí podle jména: Průzkumník je dává v nahodilém pořadí."""
    from . import ops
    from ..core.vdoc import IMAGE_EXT
    files = [p for p in paths if os.path.isfile(p)]
    if not files:
        folder = next((p for p in paths if os.path.isdir(p)), None)
        if folder:                                                 # složka → Průzkumník s náhledy (3d)
            win.show_explorer(folder)
        return None
    joinable = [p for p in files if os.path.splitext(p)[1].lower().lstrip(".") in IMAGE_EXT | {"pdf"}]
    rest, tab = files, None
    if len(joinable) >= 2:
        pick = {DROP_MERGE: 0, DROP_OPEN: 1}.get(win.cfg.get("files.drop_many"))
        if pick is None:
            pick, keep = dialogs.choose(
                win, f"Přetaženo souborů: {len(joinable)}",
                "Sloučit je do jednoho nového dokumentu (v pořadí podle jména), nebo otevřít každý zvlášť?\n\n"
                "Originály se nemění; sloučený dokument uložíš až potom (Uložit kopii, F2).",
                ["Sloučit do jednoho", "Otevřít každý zvlášť"], check="Příště se neptat (jde změnit v Nastavení)")
            if pick is None:
                _msg(win, "Přetažení zrušeno, nic se neotevřelo.", 5000)
                return None
            if keep:
                win.cfg.set("files.drop_many", (DROP_MERGE, DROP_OPEN)[pick])
        if pick == 0:
            tab = ops.merge_new(win, sorted(joinable, key=safeio.natural_key))
            rest = [p for p in files if p not in joinable]
    bad = []
    for p in rest:                                                 # jeden vadný soubor nesmí zastavit ostatní
        try:
            tab = win.open_path(p) or tab
        except Exception as ex:
            bad.append(f"{os.path.basename(p)}: {ex}")
    if bad:
        dialogs.error(win, "Některé soubory nejdou otevřít", "\n".join(bad[:8]) + ("\n…" if len(bad) > 8 else ""))
    return tab
