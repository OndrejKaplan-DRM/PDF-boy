"""Ctrl+C a Ctrl+V na poznámce: podpis, razítko nebo komentář na jinou stranu, do jiného dokumentu i na všechny označené strany."""
import pymupdf
import pytest
from PIL import Image, ImageChops, ImageDraw
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent, QGuiApplication
from PySide6.QtTest import QTest
from uihelp import settle

from pdfboy.core import annots, edits, noteclip
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, menus, note_clip, ops_tabs
from pdfboy.ui.view_objects import MOVABLE

SECRET = "Pihovaty"
SPOT = pymupdf.Rect(60, 50, 180, 90)


@pytest.fixture()
def stamp(work) -> str:
    im = Image.new("RGB", (240, 80), "white")
    pen = ImageDraw.Draw(im)
    pen.rectangle((0, 0, 120, 40), fill=(200, 0, 0))
    pen.line((120, 40, 239, 79), fill=(0, 0, 200), width=9)
    im.save(str(work / "podpis.png"))
    return str(work / "podpis.png")


def _doc(pages=1, wide=400, high=300, turn=0, more=0, text="", file=None):
    """Dokument, jehož strany jsou vidět na šířku wide × high, i když jsou otočené v souboru (turn) a v programu (more)."""
    d, side = pymupdf.open(), (turn + more) % 180
    for n in range(pages):
        p = d.new_page(width=high if side else wide, height=wide if side else high)
        if text:
            p.insert_text((70, 75), f"{text} {n + 1}", fontname="helv", fontsize=11)
        p.set_rotation(turn)
    if file:
        d.save(str(file))
        return str(file)
    v = VDoc()
    v.insert_bytes(0, d.tobytes(), "x.pdf", "x")
    if more:
        v.rotate(list(range(pages)), more)
    v._undo.clear()
    return v


def _seen(vdoc, row=0) -> Image.Image:
    pix = vdoc.build()[row].get_pixmap(dpi=144, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _draw(vdoc, kind, stamp):
    """Poznámka na místě SPOT, jak je strana vidět; vrací její číslo."""
    back = ~vdoc.to_view(0)
    box = (SPOT * back).normalize()
    at = [pymupdf.Point(x, y) * back for x, y in ((60, 50), (120, 90), (180, 55))]
    {"komentář": lambda: annots.note(vdoc, 0, at[0], SECRET), "text": lambda: annots.typewriter(vdoc, 0, at[0], "Žluťoučký kůň", 14, (1, 0, 0)),
     "podpis": lambda: annots.image(vdoc, 0, box, stamp), "kresba": lambda: edits.shape(vdoc, 0, "pero", at, (0, 0, 1), 3),
     "šipka": lambda: edits.shape(vdoc, 0, "šipka", at[:2], (0, 0, 1), 2)}[kind]()
    return annots.list_annots(vdoc)[-1]["xref"]


def _same(a: Image.Image, b: Image.Image) -> bool:
    off = ImageChops.difference(a, b).convert("L").point(lambda v: 255 * (v > 60)).histogram()[255]
    return a.size == b.size and off <= 40


# ---------- jádro ----------
@pytest.mark.parametrize("kind", ["komentář", "text", "podpis", "kresba", "šipka"])
@pytest.mark.parametrize("turns", [(0, 0, 0), (0, 90, 0), (90, 0, 90), (180, 270, 0), (270, 180, 90)])
def test_copy_looks_the_same_however_the_page_is_turned(stamp, kind, turns):
    """Otočení předlohy v souboru, otočení cíle v souboru a k tomu v programu."""
    a, b = _doc(turn=turns[0]), _doc(turn=turns[1], more=turns[2])
    noteclip.put(b, [0], noteclip.take(a, 0, _draw(a, kind, stamp)))
    assert ImageChops.invert(_seen(a)).getbbox() and _same(_seen(a), _seen(b))


def test_smaller_page_gets_the_stamp_whole(stamp):
    a, b = _doc(), _doc(wide=100, high=80)
    new = noteclip.put(b, [0], noteclip.take(a, 0, _draw(a, "podpis", stamp)))
    r = annots.annot(b, 0, new[0])["rect"]
    assert pymupdf.Rect(0, 0, 100, 80).contains(r) and abs(r.width / r.height - 3) < 0.05


def test_nothing_else_from_the_first_document_travels_with_the_note(work, stamp):
    """Odkazy na stranu, strom značek, odpověď kolegy, jméno autora ani soukromá data razítka nesmějí do druhého souboru."""
    d = pymupdf.open(_doc(text=SECRET, file=work / "a.pdf"))
    page = d[0]
    other = page.add_text_annot((300, 200), f"Komentář: {SECRET}")
    a = page.add_stamp_annot(SPOT, stamp=stamp)
    a.set_info(title=SECRET, content="Schváleno")
    look = int(d.xref_get_key(a.xref, "AP/N")[1].split()[0])
    picture = int(d.xref_get_key(look, "Resources/XObject")[1].split()[1])
    for x, key in ((a.xref, "Parent"), (a.xref, "StructParent"), (look, "PieceInfo"), (picture, "Metadata"), (look, "StructParents")):
        d.xref_set_key(x, key, f"{other.xref} 0 R")
    d.xref_set_key(a.xref, "Popup", f"{page.xref} 0 R")
    d.xref_set_key(a.xref, "PMO", f"<</Uzivatel({SECRET})>>")
    d.save(str(work / "b.pdf"))
    v = VDoc.open(str(work / "b.pdf"))
    clip = noteclip.take(v, 0, next(n["xref"] for n in annots.list_annots(v) if n["type"] == "Stamp"))
    t = _doc()
    noteclip.put(t, [0], clip)
    t.save_as(str(work / "c.pdf"))
    for raw in (clip.doc, pymupdf.open(str(work / "c.pdf"))):
        every = "\n".join(raw.xref_object(x) for x in range(1, raw.xref_length()))
        said = [n.info["content"] for n in raw[0].annots()]
        assert said == ["Schváleno"] and SECRET not in raw[0].get_text()
        assert not any(k in every for k in ("StructParent", "PieceInfo", "/Popup", "/PMO", "/T ", "/T(", SECRET))
        assert not any(raw.xref_get_key(x, "Metadata")[0] != "null" for x in range(1, raw.xref_length()) if x != raw.pdf_catalog())


def test_stamp_on_every_page_is_one_step_and_every_copy_is_its_own(work, stamp):
    v = _doc(pages=6, text="strana")
    clip = noteclip.take(v, 0, _draw(v, "podpis", stamp))
    new = noteclip.put(v, range(1, 5), clip)
    assert sorted(new) == [1, 2, 3, 4] and len(annots.list_annots(v)) == 5
    edits.place_annot(v, 3, new[3], (200, 200, 320, 240))
    places = [tuple(round(c) for c in n["rect"]) for n in annots.list_annots(v)]
    assert places == [tuple(SPOT)] * 3 + [(200, 200, 320, 240)] + [tuple(SPOT)], "posun jedné kopie nesmí pohnout ostatními"
    noteclip.put(v, [5], clip)
    v.save_as(str(work / "b.pdf"))
    with pymupdf.open(str(work / "b.pdf")) as d:
        pictures = {x for x in range(1, d.xref_length()) if d.xref_get_key(x, "Subtype")[1] == "/Image"}
        assert len(pictures) == 2 and len({a.xref for p in d for a in p.annots()}) == 6, "předloha a jedna kopie, ne šest obrázků"
    for _ in range(3):
        v.undo()
    assert [n["row"] for n in annots.list_annots(v)] == [0]
    v.redo()
    assert len(annots.list_annots(v)) == 5


def test_note_taken_back_is_not_left_in_the_saved_file(work):
    v, a = _doc(), _doc()
    noteclip.put(v, [0], noteclip.take(a, 0, _draw(a, "komentář", None)))
    v.undo()
    annots.note(v, 0, pymupdf.Point(20, 20), "Jiný komentář")
    v.save_as(str(work / "b.pdf"))
    with pymupdf.open(str(work / "b.pdf")) as d:
        assert not any(SECRET in d.xref_object(x) for x in range(1, d.xref_length())) and len(list(d[0].annots())) == 1


def test_second_copy_on_the_same_place_is_moved_aside(stamp):
    v = _doc()
    clip = noteclip.take(v, 0, _draw(v, "podpis", stamp))
    for _ in range(2):
        noteclip.put(v, [0], clip)
    assert [round(n["rect"].x0) for n in annots.list_annots(v)] == [60, 72, 84]


def test_locked_note_is_copied_unlocked(work):
    v = _doc()
    x = _draw(v, "komentář", None)
    v.sources[0].doc.xref_set_key(x, "F", str(4 | pymupdf.PDF_ANNOT_IS_LOCKED | pymupdf.PDF_ANNOT_IS_READ_ONLY))
    new = noteclip.put(v, [0], noteclip.take(v, 0, x))
    assert v.sources[0].doc.xref_get_key(new[0], "F") == ("int", "4")


def test_copied_black_mark_blackens_the_same_place_on_every_page(work):
    """Totéž místo na všech stranách, třeba jméno v záhlaví: stačí označit ho jednou."""
    v = _doc(pages=4, text="Dvorek")
    annots.redact_mark(v, 0, [SPOT])
    noteclip.put(v, [1, 3], noteclip.take(v, 0, annots.list_annots(v)[0]["xref"]))
    assert v.marked() == (3, 0) and v.redact_pending == 3
    v.save_as(str(work / "b.pdf"))
    with pymupdf.open(str(work / "b.pdf")) as d:
        assert ["Dvorek" in p.get_text() for p in d] == [False, False, True, False]


def test_highlight_and_field_stay_where_they_are():
    v = _doc(text="x")
    annots.markup(v, 0, [SPOT], "highlight", annots.COLORS["žlutá"], "text")
    assert noteclip.take(v, 0, annots.list_annots(v)[0]["xref"]) is None
    assert set(noteclip.KINDS) == set(MOVABLE), "zkopírovat jde právě to, co jde vybrat a posunout"


# ---------- okno ----------
@pytest.fixture()
def two(win, app, work, stamp):
    """Dva otevřené dokumenty; vpředu je první, na jeho druhé straně je podpis a komentář."""
    b = win.open_path(_doc(pages=5, text="druhy", file=work / "b.pdf"))
    a = win.open_path(_doc(pages=3, text="prvni", file=work / "a.pdf"))
    annots.image(a.vdoc, 1, SPOT, stamp)
    annots.note(a.vdoc, 1, pymupdf.Point(300, 200), "Doplnit datum")
    annot_ui._after_edit(win, a)
    a.view.goto(1)
    settle(win, app)
    return win, a, b


def _click(tab, kind):
    n = next(n for n in annots.list_annots(tab.vdoc) if n["type"] == kind)
    QTest.mouseClick(tab.view.viewport(), Qt.MouseButton.LeftButton, pos=tab.view.on_screen(n["row"], n["rect"]).center())
    assert tab.view.picked["type"] == kind


def _press(tab, key, mod=Qt.KeyboardModifier.ControlModifier):
    QTest.keyClick(tab.grid if tab.organizer() else tab.view, key, mod)


def _said(win) -> str:
    return win.statusBar().currentMessage()


def _kinds(tab):
    return [(n["row"], n["type"]) for n in annots.list_annots(tab.vdoc)]


def test_signature_goes_to_the_other_document_by_keys(two, app):
    win, a, b = two
    _click(a, "Stamp")
    _press(a, Qt.Key.Key_C)
    assert _said(win).startswith("Zkopírováno: obrázek/razítko.") and "F4" in _said(win)
    win.close_tab(win.tabs.indexOf(a))                             # zdroj jde mezitím zavřít
    win.tabs.setCurrentWidget(b)
    b.view.goto(3)
    settle(win, app)
    _press(b, Qt.Key.Key_V)
    assert _kinds(b) == [(3, "Stamp")] and _said(win).startswith("Vloženo na stranu 4: obrázek/razítko.")
    assert b.view.picked["row"] == 3 and tuple(round(c) for c in b.view.picked["rect"]) == tuple(SPOT), "hned jde posunout nebo smazat"
    QTest.keyClick(b.view, Qt.Key.Key_Delete)
    assert _kinds(b) == []


def test_copied_note_goes_on_all_marked_pages(two, app):
    win, a, b = two
    _click(a, "Stamp")
    _press(a, Qt.Key.Key_C)
    win.tabs.setCurrentWidget(b)
    win.cmd.run("view.organizer")
    b.grid.selectAll()
    settle(win, app)
    _press(b, Qt.Key.Key_V)
    assert _kinds(b) == [(n, "Stamp") for n in range(5)] and _said(win).startswith("Vloženo na 5 stran") and b.vdoc.page_count == 5
    win.cmd.run("edit.undo")
    assert _kinds(b) == [] and not b.vdoc.dirty


def test_menu_copies_the_note_under_it_and_pastes_where_it_is_opened(two, app, monkeypatch):
    win, a, b = two
    offered, real = [], menus.view_menu

    def right(tab, pos, cid):
        class Menu:
            def __init__(self, w):
                self.menu = real(w)

            def exec(self, _pos):
                offered[:] = [x.objectName() for x in self.menu.actions()]
                next(x for x in self.menu.actions() if x.objectName() == cid).trigger()
        monkeypatch.setattr(menus, "view_menu", Menu)
        app.sendEvent(tab.view.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, tab.view.viewport().mapToGlobal(pos)))
    _click(a, "Text")
    right(a, a.view.on_screen(1, SPOT).center(), "edit.copy")
    assert offered[:4] == ["annot.edit", "annot.done", "edit.copy", "annot.delete"] and win.page_clip["note"].kind == "Stamp"
    win.tabs.setCurrentWidget(b)
    settle(win, app)
    at = b.view.on_screen(0, pymupdf.Rect(200, 150, 202, 152)).center()
    right(b, at, "edit.paste")
    (n,), spot = annots.list_annots(b.vdoc), b.view.to_page(0, at)
    middle = (n["rect"].tl + n["rect"].br) / 2
    assert n["row"] == 0 and abs(middle - spot) < 1.5
    QGuiApplication.clipboard().setText("jiné kopírování")
    right(b, at + QPoint(0, 90), "annot.note")
    assert "edit.paste" not in offered, "vložit se nabízí, jen když je co"


def test_cut_moves_the_note_and_says_what_stays_behind(two):
    win, a, b = two
    x = next(n["xref"] for n in annots.list_annots(a.vdoc) if n["type"] == "Text")
    reply = a.vdoc.load(1).add_text_annot((300, 200), "Doplněno")
    reply.set_irt_xref(x)
    del reply                                                      # drží stranu načtenou a krok zpět by na ní nebyl vidět
    _click(a, "Text")
    _press(a, Qt.Key.Key_X)
    assert _kinds(a) == [(1, "Stamp")] and _said(win).startswith("Vyjmuto: komentář (Ctrl+Z vrátí). Odpovědi na komentář se nepřenášejí.")
    a.view.goto(2)
    _press(a, Qt.Key.Key_V)
    assert _kinds(a) == [(1, "Stamp"), (2, "Text")] and annots.list_annots(a.vdoc)[1]["text"] == "Doplnit datum"
    win.cmd.run("edit.undo")
    win.cmd.run("edit.undo")
    assert len(_kinds(a)) == 3, "krokem zpět je zpátky komentář i s odpovědí"


def test_comment_can_be_pasted_into_a_mail_even_after_closing(two):
    win, a, b = two
    _click(a, "Text")
    _press(a, Qt.Key.Key_C)
    assert QGuiApplication.clipboard().text() == "Doplnit datum" and win.page_clip["note"].kind == "Text"
    ops_tabs.forget_clip(win)
    assert QGuiApplication.clipboard().text() == "Doplnit datum" and win.page_clip is None


def test_marked_text_is_copied_as_before(two):
    win, a, b = two
    _click(a, "Stamp")
    a.view.sel = ((1, 0), (1, 1))
    _press(a, Qt.Key.Key_C)
    assert QGuiApplication.clipboard().text() == "prvni 2" and win.page_clip is None


def test_highlight_gives_at_least_its_comment(two, app):
    win, a, b = two
    annots.markup(a.vdoc, 0, [SPOT], "highlight", annots.COLORS["žlutá"], "Sjednotit název")
    annot_ui.show_panel(win)
    win.annot_panel.list.setCurrentRow(0)
    win.annot_panel.list.setFocus()
    settle(win, app)
    assert note_clip.target(win)["type"] == "Highlight"
    win.cmd.run("edit.copy")
    assert QGuiApplication.clipboard().text() == "Sjednotit název" and win.page_clip is None and "zvýraznění ne" in _said(win)
    win.annot_panel.list.setCurrentRow(1)
    win.cmd.run("edit.copy")
    assert win.page_clip["note"].kind == "Stamp"


def test_nothing_to_copy_or_paste_says_what_to_do(two):
    win, a, b = two
    QGuiApplication.clipboard().setText("text z jiného programu")
    before = a.vdoc.state_key()
    _press(a, Qt.Key.Key_V)
    assert "Klikni na poznámku" in _said(win)
    _press(a, Qt.Key.Key_X)
    assert "poznámka, na kterou klikneš" in _said(win) and a.vdoc.state_key() == before
    assert QGuiApplication.clipboard().text() == "text z jiného programu"
