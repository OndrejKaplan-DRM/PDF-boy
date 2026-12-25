"""Úpravy strany v okně: oprava textu, razítka, kreslení, vodoznak, číslování, ořez, poznámky myší a pole formuláře na místě."""
from __future__ import annotations

import time

import pymupdf
from PySide6.QtCore import QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QInputDialog, QMenu

from ..core import annots, ranges
from . import annot_ui, dialogs, tools_ui
from .annot_ui import _after_edit, _msg, set_tool

COLORS = {"červená": (0.85, 0.1, 0.1), "modrá": (0.1, 0.3, 0.75), "zelená": (0.05, 0.5, 0.15), "černá": (0, 0, 0), "šedá": (0.5, 0.5, 0.5),
          "oranžová": (0.95, 0.5, 0.05)}
DRAW = {"draw_pen": "pero", "draw_line": "čára", "draw_arrow": "šipka", "draw_rect": "obdélník", "draw_ellipse": "elipsa"}
KINDS = {"fix": "point", "stamp": "point", "crop": "rect", "draw_pen": "ink", "draw_line": "line", "draw_arrow": "line",
         "draw_rect": "rect", "draw_ellipse": "rect"}
HINTS = {"fix": "Oprava textu: klikni na řádek, který chceš přepsat. Esc nástroj ukončí.",
         "stamp": "Razítko: klikni na místo, kam patří. Pak ho jde myší posunout i smazat. Esc nástroj ukončí.",
         "crop": "Ořez: táhni myší obdélník, který má ze strany zůstat. Esc nástroj ukončí.",
         "draw_pen": "Pero: kresli tažením. Barvu a tloušťku změníš v Nástroje › Poznámky › Kreslení. Esc nástroj ukončí.",
         "draw_line": "Čára: táhni od začátku ke konci. Esc nástroj ukončí.",
         "draw_arrow": "Šipka: táhni od začátku k místu, kam má ukazovat. Esc nástroj ukončí.",
         "draw_rect": "Obdélník: táhni myší přes oblast. Esc nástroj ukončí.",
         "draw_ellipse": "Elipsa: táhni myší přes oblast. Esc nástroj ukončí."}
NOTHING = "Na tomhle místě není žádný text. Je-li strana naskenovaná, napřed ji nech přečíst (Přečíst sken)."


def _done(win, tab, text: str, ms: int = 9000):
    _after_edit(win, tab)
    _msg(win, text + " Vrátit jde přes Ctrl+Z, na disk se zapíše až uložením.", ms)


# ---------- oprava textu ----------
def fix_text(win):
    """Opraví řádky s označeným textem; bez označení zapne nástroj, kterým se na řádek klikne."""
    tab = win.tab()
    if not tab:
        return None
    rng = tab.view.sel_range() if not tab.organizer() else None
    if not rng:
        set_tool(win, None if tab.tool_name == "fix" else "fix")
        return None
    row = rng[0][0]
    return _fix(win, tab, row, tab.view.sel_rects(row))


def fix_here(win):
    """Opraví řádek pod otevřenou místní nabídkou; spuštěno odjinud se chová jako „Opravit text“."""
    tab = win.tab()
    pos = getattr(tab.view, "menu_pos", None) if tab else None
    row = tab.view.page_at(pos) if pos is not None else -1
    return _fix(win, tab, row, [_spot(tab.view.to_page(row, pos))]) if row >= 0 else fix_text(win)


def _spot(p) -> pymupdf.Rect:
    return pymupdf.Rect(p.x - 1.5, p.y - 1.5, p.x + 1.5, p.y + 1.5)


def _fix(win, tab, row: int, rects: list):
    from ..core import retype                                      # až při použití, start okna ho nepotřebuje
    found = retype.text_at(tab.vdoc, row, rects)
    if not found:
        _msg(win, NOTHING)
        return None
    many = len(found["lines"]) > 1
    new = _ask_line(win, "Opravit text", ("Celé řádky, jak jsou na straně" if many else "Celý řádek, jak je na straně")
                    + ". Přepiš, co je potřeba; ostatní slova zůstanou, jak jsou:", found["text"])
    if new is None or new == found["text"]:
        return None
    try:
        res = retype.replace_text(tab.vdoc, found, new)
    except Exception as e:
        dialogs.error(win, "Text nejde opravit", str(e))
        return None
    tab.view.clear_selection()
    _done(win, tab, "Text opraven." + (f" {res['pozn']}" if res["pozn"] else ""), 15000)
    return res


def _ask_line(win, title: str, label: str, text: str) -> str | None:
    if annot_ui.text_hook is not None:
        return annot_ui.text_hook(title)
    new, ok = QInputDialog.getMultiLineText(win, title, label, text)
    return new if ok else None


# ---------- razítka a kreslení ----------
def pick_stamp(win):
    """Zeptá se na razítko a zapne nástroj, kterým se umístí kliknutím."""
    tab = win.tab()
    if not tab:
        return
    from ..core import edits
    last = win.cfg.state.get("stamp", {})
    ans = dialogs.ask(win, "Razítko", [
        {"key": "name", "label": "Razítko", "kind": "choice", "default": last.get("name", "SCHVÁLENO"),
         "choices": [(k, k) for k in edits.STAMPS] + [("", "vlastní text")]},
        {"key": "text", "label": "Vlastní text", "kind": "str", "default": last.get("text", "")},
        {"key": "sub", "label": "Druhý řádek", "kind": "choice", "default": last.get("sub", "datum"),
         "choices": [("", "nic"), ("datum", "dnešní datum"), ("cas", "datum a čas"), ("vlastni", "vlastní text")]},
        {"key": "subtext", "label": "Vlastní druhý řádek", "kind": "str", "default": last.get("subtext", "")},
        {"key": "color", "label": "Barva", "kind": "choice", "default": last.get("color", ""),
         "choices": [("", "podle razítka")] + [(k, k) for k in COLORS]},
        {"key": "size", "label": "Velikost písma", "kind": "int", "default": last.get("size", 20), "min": 8, "max": 72, "suffix": "b"}],
        "Po potvrzení klikni na místo, kam razítko patří. Obrázek razítka nebo podpisu vložíš přes „Vložit obrázek / podpis“ (I).",
        ok_text="Umístit")
    if ans is None:
        return
    if not (ans["name"] or ans["text"].strip()):
        _msg(win, "Razítko nemá žádný text.")
        return
    win.cfg.state["stamp"] = ans
    tab.stamp = ans
    set_tool(win, "stamp")


def _stamp(tab, row: int, point):
    from ..core import edits
    a = tab.stamp
    now = time.localtime()
    day = f"{now.tm_mday}. {now.tm_mon}. {now.tm_year}"
    sub = {"": "", "datum": day, "cas": f"{day} {now.tm_hour}:{now.tm_min:02d}", "vlastni": a["subtext"].strip()}[a["sub"]]
    color = COLORS.get(a["color"]) or edits.STAMPS.get(a["name"], COLORS["červená"])
    edits.text_stamp(tab.vdoc, row, point, a["name"] or a["text"].strip(), sub, color, a["size"])


def _style(win) -> tuple:
    st = win.cfg.state.get("draw", {})
    return COLORS.get(st.get("color"), COLORS["červená"]), st.get("width", 2)


def draw_style(win):
    st = win.cfg.state.get("draw", {})
    ans = dialogs.ask(win, "Barva a tloušťka kreslení", [
        {"key": "color", "label": "Barva", "kind": "choice", "default": st.get("color", "červená"), "choices": [(k, k) for k in COLORS]},
        {"key": "width", "label": "Tloušťka", "kind": "int", "default": st.get("width", 2), "min": 1, "max": 20, "suffix": "b"}])
    if ans:
        win.cfg.state["draw"] = ans
        _pen(win, win.tab())


def _pen(win, tab):
    if tab:
        tab.view.pen_color = "#" + "".join(f"{round(c * 255):02x}" for c in _style(win)[0])


# ---------- vodoznak, číslování, ořez ----------
ROWS = {"key": "rows", "label": "Strany", "kind": "str", "default": "vše", "tip": "např. 1-3, 5, 8- · liché · sudé · vše"}


def watermark(win):
    tab = win.tab()
    if not tab:
        return 0
    from ..core import edits
    st = win.cfg.state.get("watermark", {})
    ans = dialogs.ask(win, "Vodoznak", [
        {"key": "text", "label": "Text", "kind": "text", "default": st.get("text", "KOPIE")}, dict(ROWS),
        {"key": "angle", "label": "Směr", "kind": "choice", "default": st.get("angle", 45), "choices": [(45, "šikmo"), (0, "vodorovně")]},
        {"key": "opacity", "label": "Sytost", "kind": "int", "default": st.get("opacity", 18), "min": 3, "max": 100, "suffix": "%"},
        {"key": "color", "label": "Barva", "kind": "choice", "default": st.get("color", "šedá"), "choices": [(k, k) for k in COLORS]},
        {"key": "under", "label": "", "kind": "bool", "text": "až za text strany (na skenu by nebyl vidět)", "default": st.get("under", False)}],
        ok_text="Přidat")
    if ans is None or not ans["text"].strip():
        return 0
    win.cfg.state["watermark"] = {k: v for k, v in ans.items() if k != "rows"}

    def work():
        rows = sorted(set(ranges.parse(ans["rows"], tab.vdoc.page_count)))
        return edits.watermark(tab.vdoc, rows, ans["text"].strip(), angle=ans["angle"], opacity=ans["opacity"] / 100, color=COLORS[ans["color"]],
                               under=ans["under"])
    n = win.guarded("Vodoznak se nepodařilo přidat", work) or 0
    if n:
        _done(win, tab, f"Vodoznak přidán na {n} str.")
    return n


def running_text(win):
    """Čísla stran, záhlaví nebo pata."""
    tab = win.tab()
    if not tab:
        return 0
    from ..core import edits
    st = win.cfg.state.get("numbers", {})
    ans = dialogs.ask(win, "Čísla stran, záhlaví a pata", [
        {"key": "text", "label": "Text", "kind": "str", "default": st.get("text", "{n} / {N}"),
         "tip": "{n} číslo strany · {N} počet stran · {datum} dnešní datum · {soubor} jméno souboru"},
        {"key": "place", "label": "Místo", "kind": "choice", "default": st.get("place", "dole uprostřed"), "choices": [(k, k) for k in edits.PLACES]},
        {"key": "start", "label": "Číslovat od", "kind": "int", "default": 1, "min": 0, "max": 1000000},
        {"key": "digits", "label": "Doplnit nulami na", "kind": "int", "default": st.get("digits", 0), "min": 0, "max": 9, "suffix": "míst"},
        {"key": "size", "label": "Velikost písma", "kind": "int", "default": st.get("size", 10), "min": 5, "max": 40, "suffix": "b"}, dict(ROWS)],
        "V textu platí {n} číslo strany, {N} počet stran, {datum} dnešní datum, {soubor} jméno souboru. "
        "Například „Strana {n} z {N}“ nebo „{soubor}, {datum}“.", ok_text="Přidat")
    if ans is None or not ans["text"].strip():
        return 0
    win.cfg.state["numbers"] = {k: ans[k] for k in ("text", "place", "digits", "size")}

    def work():
        rows = sorted(set(ranges.parse(ans["rows"], tab.vdoc.page_count)))
        return edits.running_text(tab.vdoc, rows, ans["text"], ans["place"], size=ans["size"], start=ans["start"], digits=ans["digits"])
    n = win.guarded("Text se nepodařilo přidat", work) or 0
    if n:
        _done(win, tab, f"Přidáno na {n} str.")
    return n


def _crop(win, tab, row: int, rect):
    from ..core import edits
    if min(rect.width, rect.height) < 20:
        _msg(win, "Obdélník je moc malý, táhni přes to, co má ze strany zůstat.")
        return
    ans = dialogs.ask(win, "Oříznout strany", [
        {"key": "rows", "label": "Strany", "kind": "str", "default": str(row + 1), "tip": "např. 1-3, 5, 8- · liché · sudé · vše"}],
        "Zůstane vybraný obdélník, na všech zadaných stranách na stejném místě. Okolí se jen skryje, jde vrátit příkazem „Zrušit ořez“. "
        "Citlivé údaje takhle neschovávej, na to je začernění.", ok_text="Oříznout")
    if ans is None:
        return
    n = win.guarded("Ořez se nepodařil", lambda: edits.crop(tab.vdoc, sorted(set(ranges.parse(ans["rows"], tab.vdoc.page_count))), row, rect))
    if n:
        set_tool(win, None)
        _done(win, tab, f"Oříznuto stran: {n}.")


def uncrop(win):
    from ..core import edits
    tab = win.tab()
    n = win.guarded("Ořez nejde zrušit", lambda: edits.uncrop(tab.vdoc, range(tab.vdoc.page_count))) if tab else 0
    if n:
        _done(win, tab, f"Ořez zrušen na {n} str.")
    elif tab:
        _msg(win, "Žádná strana není oříznutá.")
    return n or 0


def same_size(win):
    """Sjednotit velikost stran: všechny na A4 (nebo jinou velikost), obsah se zmenší nebo zvětší a nic se neořízne."""
    from ..core import docinfo, resize
    tab = win.tab()
    if not tab:
        return 0
    cur, last = tab.view.current, win.cfg.state.get("page_size", {})
    here = tab.vdoc.page_size(cur)
    sizes = [(k, docinfo.format_name(*size).replace(" na výšku", "")) for k, size in resize.SIZES.items()]
    ans = dialogs.ask(win, "Sjednotit velikost stran", [
        {"key": "size", "label": "Nová velikost", "kind": "choice", "default": last.get("size", "A4"),
         "choices": [*sizes, ("here", f"jako strana {cur + 1}: {docinfo.format_name(*here)}")]},
        {"key": "grow", "label": "Menší strany", "kind": "choice", "default": last.get("grow", True),
         "choices": [(True, "zvětšit na celý list"), (False, "nechat velké, jak jsou, uprostřed listu")]},
        {"key": "rows", "label": "Strany", "kind": "str", "default": "vše", "tip": "např. 1-3, 5, 8- · liché · sudé · vše"}],
        "Obsah se zmenší nebo zvětší podle nového listu, nic se neořízne. Strany na šířku zůstanou na šířku. "
        f"Teď v dokumentu: {resize.overview(tab.vdoc)}.", ok_text="Sjednotit")
    if ans is None:
        return 0
    win.cfg.state["page_size"] = {k: ans[k] for k in ("size", "grow")}

    def work():
        rows = sorted(set(ranges.parse(ans["rows"], tab.vdoc.page_count)))
        return resize.unify(tab.vdoc, rows, resize.SIZES.get(ans["size"], here), ans["grow"])
    n = win.guarded("Velikost stran se nepodařilo změnit", work)
    if n:
        _done(win, tab, f"Nová velikost na {n} str.")
    elif n == 0:
        _msg(win, "Strany už tuhle velikost mají.")
    return n or 0


def redact_hits(win):
    """Označí k začernění všechny nálezy hledání v celém dokumentu."""
    tab = win.tab()
    if not tab or not tab.search.needle:
        _msg(win, "Napřed slovo vyhledej (Ctrl+F), pak jde začernit všude najednou.")
        return 0
    marks = {i: tab.search.exact(i) for i in range(tab.vdoc.page_count) if tab.search.hits(i)}
    n, blank = sum(len(v) for v in marks.values()), len(tab.search.blank)
    if not n:
        _msg(win, f"„{tab.search.needle}“ v dokumentu není.")
        return 0
    warn = f"\n\nPozor: {blank} str. jsou skeny bez textu a hledání v nich nic nenajde. Zkontroluj je očima." if blank else ""
    if not dialogs.confirm(win, "Začernit všechny nálezy", f"Označit k začernění „{tab.search.needle}“ na {len(marks)} str. (míst: {n})?{warn}\n\n"
                           "Obsah se odstraní až při uložení, do té doby jde značky vrátit přes Ctrl+Z."):
        return 0
    annots.redact_many(tab.vdoc, marks)
    _after_edit(win, tab)
    _msg(win, f"K začernění označeno míst: {n}. Obsah se odstraní při uložení (F2).", 0)
    return n


# ---------- nástroje myší ----------
def on_tool(win, tab, kind: str, i: int, data):
    from ..core import edits
    name = tab.tool_name
    if kind == "cancel":
        set_tool(win, None)
        return
    if name == "crop":
        if kind == "rect":
            _crop(win, tab, i, data)
        return
    if name == "fix":
        if kind == "point":
            _fix(win, tab, i, [_spot(data)])
        return
    try:
        if name == "stamp" and kind == "point":
            _stamp(tab, i, data)
        elif name in DRAW and kind in ("ink", "line", "rect"):
            points = [data.tl, data.br] if kind == "rect" else data
            edits.shape(tab.vdoc, i, DRAW[name], points, *_style(win))
        else:
            return
    except Exception as e:
        dialogs.error(win, "Na stranu nejde kreslit", str(e))
        return
    _after_edit(win, tab)


def on_pick(win, tab, kind: str, i: int, data):
    """Události bez nástroje: posun, velikost a smazání vybrané poznámky, kliknutí do pole formuláře."""
    from ..core import edits
    if kind == "move":
        win.guarded("Poznámku nejde přesunout", edits.place_annot, tab.vdoc, i, data[0], data[1])
    elif kind == "drop":
        if hit := annots.annot(tab.vdoc, i, data):
            annot_ui.delete_note(win, hit)
        return
    elif kind == "field":
        _field(win, tab, i, data)
        return
    elif kind == "edit":
        annot_ui.edit_note(win, annots.annot(tab.vdoc, i, data))
        return
    _after_edit(win, tab)


# ---------- pole formuláře ----------
def _field(win, tab, row: int, spot: dict):
    f = annots.field(tab.vdoc, row, spot["xref"])
    if not f:
        return
    if f["type"] in ("CheckBox", "RadioButton"):
        _set(win, tab, row, f["xref"], not f["on"] if f["type"] == "CheckBox" else True)
    elif f["choices"]:
        menu = QMenu(tab.view)
        for c in f["choices"]:
            act = menu.addAction(c or "(prázdné)", lambda c=c: _set(win, tab, row, f["xref"], c))
            act.setCheckable(True)
            act.setChecked(c == f["value"])
        win.field_menu = menu
        menu.popup(QCursor.pos())
    else:
        tab.view.open_field({**spot, "row": row}, str(f["value"] or ""), f["multiline"],
                            lambda text, step: _typed(win, tab, row, f["xref"], text, step), f["limit"])


def _typed(win, tab, row: int, xref: int, text: str | None, step: int):
    if text is not None:
        _set(win, tab, row, xref, text)
    if step:                                                       # Tab: další textové pole na straně
        fields = [f for f in tab.view.things(row)[1] if f["type"] == "Text" and not f["locked"]]
        at = next((k for k, f in enumerate(fields) if f["xref"] == xref), None)
        if at is not None and 0 <= at + step < len(fields):
            QTimer.singleShot(0, lambda: _field(win, tab, row, fields[at + step]))


def _set(win, tab, row: int, xref: int, value):
    win.guarded("Pole nejde vyplnit", annots.set_fields, tab.vdoc, {(row, xref): value})
    _after_edit(win, tab)


# ---------- registrace ----------
def register(win):
    c = win.cmd.add
    c("edit.fix_text", "Opravit text na straně…", lambda: fix_text(win), "E", group="Úpravy")
    c("edit.fix_here", "Opravit tento řádek…", lambda: fix_here(win), group="Úpravy")
    c("annot.stamp", "Razítko (schváleno, kopie, datum…)…", lambda: pick_stamp(win), group="Poznámky")
    for name, label in (("draw_pen", "Pero (volná kresba)"), ("draw_line", "Čára"), ("draw_arrow", "Šipka"), ("draw_rect", "Obdélník"),
                        ("draw_ellipse", "Elipsa")):
        c("annot." + name, label, lambda n=name: draw(win, n), group="Kreslení")
    c("annot.draw_style", "Barva a tloušťka…", lambda: draw_style(win), doc=False, group="Kreslení")
    c("page.numbers", "Čísla stran, záhlaví a pata…", lambda: running_text(win), group="Stránky")
    c("page.watermark", "Vodoznak…", lambda: watermark(win), group="Stránky")
    c("page.crop", "Oříznout strany…", lambda: set_tool(win, "crop"), group="Stránky")
    c("page.uncrop", "Zrušit ořez", lambda: uncrop(win), group="Stránky")
    c("page.same_size", "Sjednotit velikost stran (A4…)…", lambda: same_size(win), group="Stránky")
    c("redact.hits", "Začernit všechny nálezy hledání…", lambda: redact_hits(win), group="Začernění")
    annot_ui.HINTS.update(HINTS)
    annot_ui.KINDS.update(KINDS)
    for name in KINDS:
        tools_ui._TOOL_HANDLERS[name] = on_tool
    tools_ui._TOOL_HANDLERS[None] = on_pick


def draw(win, name: str):
    tab = win.tab()
    if tab:
        _pen(win, tab)
        set_tool(win, None if tab.tool_name == name else name)
