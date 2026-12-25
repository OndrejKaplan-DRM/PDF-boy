"""Komentáře: odškrtnutí jako hotové, stavy od kolegy z Acrobatu, přepsání textu, bublina pod myší a panel (D-101)."""
import time

import pymupdf
import pytest
from PIL import Image, ImageChops
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from uihelp import settle

from pdfboy.core import annots, comments, edits, redact
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, menus

HIDDEN = 30


def _note(page, at, text, who="", to=0, **keys):
    a = page.add_text_annot(at, text)
    a.set_info(content=text, title=who)
    a.update()
    if to:
        a.set_irt_xref(to)
    for k, v in keys.items():
        page.parent.xref_set_key(a.xref, k, v)
    return a.xref


def _state(page, to, state, model="Review", when="D:20260101120000Z"):
    return _note(page, (300, 200), state, "Kolega", to, StateModel=f"({model})", State=f"({state})", M=f"({when})", F=str(HIDDEN))


@pytest.fixture()
def reviewed(work):
    """Smlouva po připomínkách: (cesta, {jméno: číslo objektu})."""
    d, x = pymupdf.open(), {}
    for n in range(2):
        d.new_page().insert_text((72, 100), f"Smlouva o dilo, strana {n + 1}", fontsize=14)
    p = d[0]
    x["castka"] = _note(p, (300, 200), "Zkontrolovat částku", "Kolega")
    x["odpoved"] = _note(p, (300, 200), "Opraveno", "Účetní", x["castka"])
    x["datum"] = _note(p, (300, 300), "Doplnit datum")
    h = p.add_highlight_annot(p.search_for("Smlouva o dilo")[0])
    h.set_info(content="Sjednotit název")
    h.update()
    x["nazev"] = h.xref
    path = str(work / "smlouva.pdf")
    d.save(path)
    return path, x


def _done(vdoc):
    return {n["text"] for n in annots.list_annots(vdoc) if n["done"]}


def _hidden(vdoc):
    d = vdoc.sources[0].doc
    return [a for p in d for a in p.annots() if comments.is_state(a)]


# ---------- odškrtnutí ----------
def test_ticked_comment_is_completed_for_acrobat_too(reviewed, work):
    path, x = reviewed
    v = VDoc.open(path)
    assert comments.set_done(v, 0, x["castka"]) and not comments.set_done(v, 0, x["castka"]), "podruhé se nezapisuje nic"
    assert _done(v) == {"Zkontrolovat částku"} and len(annots.list_annots(v)) == 4, "stav není v seznamu jako další komentář"
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        page = d[0]
        notes = {a.xref: a for a in page.annots()}
        state = next(a for a in notes.values() if comments.is_state(a))
        assert [d.xref_get_key(state.xref, k)[1] for k in ("StateModel", "State", "F")] == ["Review", "Completed", str(HIDDEN)]
        assert notes[state.irt_xref].info["content"] == "Zkontrolovat částku" and state.rect == notes[state.irt_xref].rect
    assert _done(VDoc.open(str(work / "ven.pdf"))) == {"Zkontrolovat částku"}


def test_tick_goes_there_and_back_in_one_place(reviewed):
    path, x = reviewed
    v = VDoc.open(path)
    look = v.load(0).get_pixmap().samples
    for on in (True, False, True, False):
        assert comments.set_done(v, 0, x["datum"], on) and _done(v) == ({"Doplnit datum"} if on else set())
    assert len(_hidden(v)) == 1, "opakované odškrtávání nesmí soubor plnit dalšími objekty"
    assert v.load(0).get_pixmap().samples == look, "stav není na straně vidět"
    assert [v.undo() for _ in range(5)] == ["Zrušení hotového", "Označení za hotové"] * 2 + [None]
    assert not _hidden(v) and not v.dirty and v.redo() and _done(v) == {"Doplnit datum"}


def test_state_from_a_colleague_is_read_and_never_overwritten(reviewed):
    path, x = reviewed
    d = pymupdf.open(path)
    first = _state(d[0], x["castka"], "Accepted")
    last = _state(d[0], first, "Completed", when="D:20260102120000Z")                   # Acrobat umí odpovědět i na stav
    _state(d[0], x["datum"], "Marked", "Marked")
    _state(d[0], x["nazev"], "Rejected")
    d.saveIncr()
    v = VDoc.open(path)
    assert _done(v) == {"Zkontrolovat částku", "Doplnit datum"}
    assert {n["text"]: n["verdict"] for n in annots.list_annots(v)}["Sjednotit název"] == "zamítnuto"
    for name in ("castka", "datum"):
        assert comments.set_done(v, 0, x[name], False)
    doc = v.sources[0].doc
    assert _done(v) == set() and len(_hidden(v)) == 6
    assert [doc.xref_get_key(n, "State")[1] for n in (first, last)] == ["Accepted", "Completed"]
    assert comments.set_done(v, 0, x["datum"]) and _done(v) == {"Doplnit datum"}


def test_replies_in_a_circle_do_not_stop_the_program(reviewed):
    path, x = reviewed
    d = pymupdf.open(path)
    d.xref_set_key(x["castka"], "IRT", f"{x['odpoved']} 0 R")
    d.saveIncr()
    assert {"Doplnit datum", "Sjednotit název"} <= {n["text"] for n in annots.list_annots(VDoc.open(path))}


def test_list_puts_the_reply_under_its_comment(reviewed):
    path, x = reviewed
    v = VDoc.open(path)
    assert [(n["text"], n["who"], n["to"]) for n in annots.list_annots(v)] == [
        ("Zkontrolovat částku", "Kolega", 0), ("Opraveno", "Účetní", x["castka"]), ("Doplnit datum", "", 0), ("Sjednotit název", "", 0)]


def test_replies_move_with_the_comment_and_a_state_is_not_a_note(reviewed, work):
    path, x = reviewed
    v = VDoc.open(path)
    comments.set_done(v, 0, x["castka"])
    old = annots.annot(v, 0, x["castka"])["rect"]
    assert edits.place_annot(v, 0, x["castka"], old + (50, 40, 50, 40))
    spots = {a.rect for a in v.load(0).annots() if a.xref == x["castka"] or a.irt_xref == x["castka"]}
    assert len(spots) == 1 and abs(spots.pop().x0 - old.x0 - 50) < 0.1
    annots.redact_mark(v, 0, [annots.annot(v, 0, x["castka"])["rect"]])
    assert redact.losses(v) == (0, 2), "komentář a odpověď; stav se nepočítá"
    v.undo()
    d = pymupdf.open("pdf", v.sources[0].doc.tobytes())
    assert edits.flatten(d) == (1, 3)                              # zvýraznění napevno, tři lístky zůstanou


# ---------- přepsání ----------
def test_rewritten_comment_drops_the_formatted_copy_of_the_old_text(reviewed, work):
    path, x = reviewed
    d = pymupdf.open(path)
    d.xref_set_key(x["nazev"], "RC", "(<body>Sjednotit</body>)")
    d.saveIncr()
    v = VDoc.open(path)
    look = v.load(0).get_pixmap().samples
    assert comments.rewrite(v, 0, x["nazev"], "Příliš žluťoučký kůň\n„druhý řádek“ (100 %)")
    assert not comments.rewrite(v, 0, x["nazev"], "Příliš žluťoučký kůň\n„druhý řádek“ (100 %)"), "beze změny žádný krok"
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        a = next(a for a in d[0].annots() if a.type[1] == "Highlight")
        assert a.info["content"] == "Příliš žluťoučký kůň\n„druhý řádek“ (100 %)" and d.xref_get_key(a.xref, "RC")[0] == "null"
        assert d[0].get_pixmap().samples == look, "zvýraznění vypadá stejně"
    assert v.undo() == "Přepsání poznámky" and annots.annot(v, 0, x["nazev"])["text"] == "Sjednotit název"


def _ink(page, blue=False):
    """Obdélník, ve kterém se něco kreslí (nebo jen to modré); body strany, jak je vidět."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    r, _g, b = im.split()
    seen = ImageChops.multiply(r.point(lambda v: 255 * (v < 80)), b.point(lambda v: 255 * (v > 200))) if blue else ImageChops.invert(im)
    return pymupdf.Rect(seen.getbbox()) / 2


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_rewritten_typed_text_stays_in_place(work, turn):
    d = pymupdf.open()
    d.new_page(width=400, height=300).set_rotation(turn)
    d.save(str(work / "a.pdf"))
    v = VDoc.open(str(work / "a.pdf"))
    at = pymupdf.Point(60, 80) * ~v.to_view(0)
    annots.typewriter(v, 0, at, "Původní", 14, (0, 0, 1))
    before, x = _ink(v.load(0)), annots.list_annots(v)[0]["xref"]
    assert comments.rewrite(v, 0, x, "Přepsaný text\nna dva řádky")
    blue = _ink(v.load(0), blue=True)
    assert abs(blue.x0 - before.x0) < 2 and abs(blue.y0 - before.y0) < 4 and blue.width > before.width and blue.height > 1.7 * before.height
    assert annots.list_annots(v)[0]["text"] == "Přepsaný text\nna dva řádky"
    assert v.undo() == "Přepsání poznámky" and _ink(v.load(0)) == before


def test_box_from_another_program_keeps_width_paper_and_font(work):
    d = pymupdf.open()
    p = d.new_page()
    a = p.add_freetext_annot(pymupdf.Rect(100, 100, 220, 130), "Kratky", fontsize=12, fontname="tiro", text_color=(1, 0, 0), fill_color=(1, 1, 0.8), align=1)
    a.update()
    x = a.xref
    d.save(str(work / "a.pdf"))
    v = VDoc.open(str(work / "a.pdf"))
    assert comments.rewrite(v, 0, x, "Mnohem delší text, který se do rámečku musí zalomit na víc řádků")
    page = v.load(0)
    a = next(iter(page.annots()))
    assert abs(a.rect.x0 - 100) < 0.1 and abs(a.rect.width - 120) < 0.1 and a.rect.height > 45
    pix = page.get_pixmap(clip=a.rect, matrix=pymupdf.Matrix(2, 2))
    assert max(pix.color_count(colors=True), key=pix.color_count(colors=True).get) == b"\xff\xff\xcc"
    doc = v.sources[0].doc
    fonts = [f[3] for f in doc.get_page_fonts(0)] + [doc.xref_get_key(int(n), "BaseFont")[1] for n in comments.re.findall(r"(\d+) 0 R", doc.xref_get_key(
        int(doc.xref_get_key(x, "AP/N")[1].split()[0]), "Resources/Font")[1])]
    assert any("Roman" in f or "Serif" in f for f in fonts), fonts


def test_callout_and_picture_are_refused_without_a_change(work, pdfs):
    d = pymupdf.open()
    p = d.new_page()
    a = p.add_freetext_annot(pymupdf.Rect(100, 100, 220, 130), "Popisek", fontsize=12)
    a.update()
    x = a.xref
    d.xref_set_key(x, "IT", "/FreeTextCallout")
    d.save(str(work / "a.pdf"))
    v = VDoc.open(str(work / "a.pdf"))
    with pytest.raises(ValueError, match="čárou"):
        comments.rewrite(v, 0, x, "Jinak")
    annots.image(v, 0, pymupdf.Rect(300, 300, 400, 350), pdfs["siroky"])
    stamp = next(n for n in annots.list_annots(v) if n["type"] == "Stamp")
    assert not comments.rewrite(v, 0, stamp["xref"], "Jinak") and annots.annot(v, 0, x)["text"] == "Popisek"
    assert v.undo() == "Vložení obrázku" and not v.dirty


# ---------- okno ----------
@pytest.fixture()
def shown(win, app, reviewed):
    tab = win.open_path(reviewed[0])
    annot_ui.show_panel(win)
    settle(win, app)
    yield win, app, tab, reviewed[1]
    annot_ui.text_hook = None


def _rows(win):
    at = win.annot_panel.list
    return [at.item(k).text() for k in range(at.count()) if not at.item(k).isHidden()]


def _click(view, i, rect, button=Qt.MouseButton.LeftButton, double=False):
    pos = view.on_screen(i, rect).center()
    (QTest.mouseDClick if double else QTest.mouseClick)(view.viewport(), button, Qt.KeyboardModifier.NoModifier, pos)
    return pos


def test_ticking_in_the_panel(shown):
    win, app, tab, x = shown
    panel = win.annot_panel
    assert _rows(win)[1].strip().startswith("↳ Účetní: Opraveno") and panel.head.text() == "Poznámek: 3" and not panel.hide_done.isVisible()
    assert panel.list.item(1).data(Qt.ItemDataRole.CheckStateRole) is None, "odpověď čtvereček nemá, odškrtává se komentář"
    panel.list.item(0).setCheckState(Qt.CheckState.Checked)
    assert _done(tab.vdoc) == {"Zkontrolovat částku"} and panel.list.item(0).font().strikeOut()
    assert panel.head.text() == "Poznámek: 3 · hotovo 1" and panel.hide_done.isVisible()
    panel.hide_done.setChecked(True)
    assert len(_rows(win)) == 2 and win.cfg.state["notes_hide_done"], "hotový komentář zmizí i s odpovědí"
    panel.list.item(2).setCheckState(Qt.CheckState.Checked)
    assert _rows(win) == ["str. 1 · zvýraznění: Sjednotit název"]
    win.cmd.run("edit.undo")
    win.cmd.run("edit.undo")
    assert len(_rows(win)) == 4 and panel.head.text() == "Poznámek: 3", "krok zpět je v panelu hned vidět"


def test_double_click_rewrites_and_the_old_text_is_offered(shown, monkeypatch):
    win, app, tab, x = shown
    offered = []
    monkeypatch.setattr(annot_ui.QInputDialog, "getMultiLineText", lambda _w, title, label, now="": (offered.append((label, now)), ("Nový text", True))[1])
    _click(tab.view, 0, annots.annot(tab.vdoc, 0, x["castka"])["rect"], double=True)
    assert offered == [("Komentář napsal/a Kolega:", "Zkontrolovat částku")] and annots.annot(tab.vdoc, 0, x["castka"])["text"] == "Nový text"
    annots.typewriter(tab.vdoc, 0, (100, 400), "Psaný text")
    tab.refresh()
    typed = annots.list_annots(tab.vdoc)[-1]
    _click(tab.view, 0, typed["rect"], double=True)
    assert offered[-1][1] == "Psaný text" and annots.annot(tab.vdoc, 0, typed["xref"])["text"] == "Nový text"
    win.annot_panel.list.setCurrentRow(2)
    win.annot_panel.edit()
    assert offered[-1] == ("Text komentáře:", "Doplnit datum")


def test_menu_offers_editing_only_on_a_note(shown):
    win, app, tab, x = shown
    own = {"annot.edit", "annot.done", "annot.delete"}

    def offered():
        return [a.objectName() for a in menus.view_menu(win).actions()]
    tab.view.menu_pos = tab.view.on_screen(0, annots.annot(tab.vdoc, 0, x["nazev"])["rect"]).center()
    assert set(offered()[:4]) == own | {"edit.copy"}
    win.cmd.run("annot.done")
    assert _done(tab.vdoc) == {"Sjednotit název"} and win.annot_panel.list.item(3).checkState() == Qt.CheckState.Checked
    win.cmd.run("annot.done")
    assert _done(tab.vdoc) == set(), "druhé spuštění odškrtnutí zruší"
    tab.view.menu_pos = QPoint(3, 3)
    assert not own & set(offered())


def test_comment_is_readable_under_the_mouse(shown):
    win, app, tab, x = shown
    view = tab.view
    for name, text in (("castka", "Kolega: Zkontrolovat částku<br>↳ Účetní: Opraveno"), ("nazev", "Sjednotit název")):
        view._hover(view.on_screen(0, annots.annot(tab.vdoc, 0, x[name])["rect"]).center())
        assert text in view.viewport().toolTip()
    view._hover(QPoint(3, 3))
    assert view.viewport().toolTip() == ""


def test_page_shows_and_moves_the_comment_not_its_hidden_state(shown):
    win, app, tab, x = shown
    win.cmd.run("edit.undo")
    comments.set_done(tab.vdoc, 0, x["castka"])
    _click(tab.view, 0, annots.annot(tab.vdoc, 0, x["castka"])["rect"])
    assert tab.view.picked["xref"] == x["castka"]
    annot_ui.tick(win)
    assert _done(tab.vdoc) == set(), "příkaz platí pro poznámku vybranou na straně"


def test_command_never_touches_a_note_picked_in_another_document(shown, work):
    win, app, tab, x = shown
    win.annot_panel.list.setCurrentRow(2)
    win.side.setCurrentWidget(win.side_grid)
    pymupdf.open(tab.path).save(str(work / "jiny.pdf"))
    second = win.open_path(str(work / "jiny.pdf"))
    second.view.menu_pos = None
    for cid in ("annot.done", "annot.delete"):
        win.cmd.run(cid)
    assert not second.vdoc.dirty and not tab.vdoc.dirty and _done(second.vdoc) == set()
    annot_ui.show_panel(win)
    win.annot_panel.list.setCurrentRow(2)
    win.cmd.run("annot.done")
    assert _done(second.vdoc) == {"Doplnit datum"} and _done(tab.vdoc) == set()


def test_list_of_five_hundred_comments_is_quick(win, app, work):
    d = pymupdf.open()
    for n in range(100):
        p = d.new_page()
        for k in range(5):
            _note(p, (100, 100 + 40 * k), f"poznámka {k} na straně {n + 1}", "Kolega")
    d.save(str(work / "velky.pdf"))
    tab = win.open_path(str(work / "velky.pdf"))
    annot_ui.show_panel(win)
    t = time.perf_counter()
    win.annot_panel.refill(tab)
    assert win.annot_panel.list.count() == 500 and time.perf_counter() - t < 1.0
    seen = win.annot_panel.list
    seen.setCurrentRow(260)
    at = seen.verticalScrollBar().value()
    win.annot_panel.delete_current()
    assert at > 100 and (seen.count(), seen.currentRow(), seen.verticalScrollBar().value()) == (499, 260, at), "seznam neodskočí na začátek"
