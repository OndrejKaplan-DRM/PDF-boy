"""Odkazy a záložky vedou i po „Sjednotit velikost stran“ a po ořezu na totéž slovo (core/goals.py, D-135).

Čte se uložený soubor, a to každé místo na straně, které je v něm zapsané, ať leží kdekoli."""
import re

import pymupdf
import pytest
import uihelp

from pdfboy.core import edits, links, outline, outline_edit, paper, resize
from pdfboy.core.source import COPY
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, edit_ui

A4, A2, A1 = resize.SIZES["A4"], (1190.551, 1683.78), (1683.78, 2383.937)
KINDS = {"XYZ": (0, 3), "FitH": (3,), "FitBH": (3,), "FitV": (0,), "FitBV": (0,), "FitR": (0, 1, 2, 3)}      # které okraje slova v cíli jsou
GOAL = re.compile(r"\[\s*(\d+) 0 R\s*/(XYZ|Fit\w*)([^\]]*)\]")


def _box(page) -> pymupdf.Rect:
    """Jediné slovo strany: vlevo, dole, vpravo a nahoře v zápisu PDF."""
    return (pymupdf.Rect(page.get_text("words")[0][:4]) * paper.to_pdf(page)).normalize()


def _file(path, turn=0, crop=None, unit=1) -> str:
    """Tři strany po jednom slovu. Na slovo na druhé z nich vede z první strany, ze záložek, ze jmen i z pokynu, kde soubor otevřít,
    všechno, čím to v PDF jde: 13 zapsaných míst."""
    d = pymupdf.open()
    for word in ("TADY", "SEM", "KONEC"):
        d.new_page(width=842, height=1191).insert_text((300, 500), word, fontsize=20)
    if crop:
        d[1].set_cropbox(pymupdf.Rect(*crop))
    d[1].set_rotation(turn)
    d.xref_set_key(d[1].xref, "UserUnit", str(unit))
    d.set_toc([[1, "Pole", 1], [1, "Akce", 1], [1, "Jméno", 1]])
    d = pymupdf.open("pdf", d.tobytes())
    page, root, box = d[1], d.pdf_catalog(), _box(d[1])
    to = {k: f"[{page.xref} 0 R/{k} {' '.join(f'{box[i]:.3f}' for i in at)}{' null' * (k == 'XYZ')}]" for k, at in KINDS.items()}

    def new(text: str) -> str:
        x = d.get_new_xref()
        d.update_object(x, text)
        return f"{x} 0 R"
    names = new(f"<</Limits[(prime)(zvlast)]/Names[(prime){to['XYZ']}(slovnik)<</D{to['FitH']}>>(zvlast){new(to['FitR'])}]>>")
    d.xref_set_key(root, "Names", f"<</Dests<</Kids[{names}]>>>>")
    d.xref_set_key(root, "Dests", f"<</stare{to['XYZ']}>>")
    d.xref_set_key(root, "OpenAction", f"<</S/GoTo/D{to['FitBH']}>>")
    shared = new(to["FitV"])                                       # jedno pole pro dva odkazy se smí posunout jen jednou
    ways = (f"/Dest{to['XYZ']}", f"/A<</S/GoTo/D{to['FitR']}>>", f"/Dest {shared}", f"/A<</S/GoTo/D {shared}>>", "/Dest(prime)", "/Dest/stare",
            f"/AA<</U<</S/GoTo/D{to['FitBV']}>>>>", "/A<</S/URI/URI(https://example.com)>>")
    link = "<</Type/Annot/Subtype/Link/Border[0 0 0]/Rect[50 {0} 90 {1}]{2}>>"
    notes = [new(link.format(600 - 30 * k, 620 - 30 * k, how)) for k, how in enumerate(ways)]
    notes.append(link.format(300, 320, f"/Dest{to['XYZ']}"))       # odkaz zapsaný přímo v seznamu, bez vlastního čísla
    notes.append(new(f"<</Type/Annot/Subtype/Widget/FT/Btn/Ff 65536/T(tlacitko)/F 4/Rect[50 200 90 220]/A<</S/GoTo/D{to['XYZ']}>>>>"))
    d.xref_set_key(d[0].xref, "Annots", f"[{' '.join(notes)}]")
    d.xref_set_key(root, "AcroForm", f"<</Fields[{notes[-1]}]>>")
    for (_level, x), goal in zip(outline._objects(d), ({"Dest": to["XYZ"]}, {"A": f"<</S/GoTo/D{to['FitH']}>>"}, {"Dest": "/stare"})):
        for key in ("Dest", "A"):
            d.xref_set_key(x, key, goal.get(key, "null"))
    d.save(path)
    return str(path)


def _goals(d, marks=True) -> list[tuple[int, str, list[float]]]:
    """(číslo objektu strany, druh, čísla) každého místa na straně zapsaného v souboru; marks=False: kromě záložek."""
    text = " ".join(t for x in range(1, d.xref_length()) for t in [d.xref_object(x, compressed=1)] if marks or "/Title" not in t)
    return [(int(x), k, [float(v) for v in rest.split() if v != "null"]) for x, k, rest in GOAL.findall(text)]


def _hits(v, work, marks=True) -> int:
    """Uloží dokument a přečte ho znovu. Každé zapsané místo musí být u slova na své straně; vrací, kolik jich je."""
    out = work / "ven.pdf"
    v.save_as(str(out))
    d = pymupdf.open("pdf", out.read_bytes())
    box, goals = {p.xref: _box(p) for p in d}, _goals(d, marks)
    for x, kind, got in goals:
        assert got == pytest.approx([box[x][i] for i in KINDS[kind]], abs=0.6), kind
    return len(goals)


def _objects(v) -> list[dict]:
    return [{x: s.doc.xref_object(x) for x in range(1, s.doc.xref_length())} for s in v.sources]


# ---------- velikost stran ----------
@pytest.mark.parametrize("size", [A4, A2], ids=["mensi", "vetsi"])
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("crop", [None, (120, 90, 800, 1100)], ids=["cela", "vyrez"])
def test_everything_leads_to_the_same_word_after_resizing(work, size, turn, crop):
    v = VDoc.open(_file(work / "a.pdf", turn, crop))
    assert _hits(v, work) == 13
    was = _objects(v)
    resize.unify(v, range(3), size)
    assert _hits(v, work) == 13
    v.undo()
    assert [{x: now[x] for x in old} for old, now in zip(was, _objects(v))] == was, "krok zpět vrátí i to, co leží mimo upravené strany"
    v.redo()
    assert _hits(v, work) == 13


@pytest.mark.parametrize("turn", [0, 90])
def test_page_with_its_own_unit(work, turn):
    v = VDoc.open(_file(work / "a.pdf", turn, unit=2))
    resize.unify(v, [1], A4)
    assert _hits(v, work) == 13


def test_targets_on_other_pages_stay_as_they_were(work):
    v = VDoc.open(_file(work / "a.pdf"))
    was = _goals(v.sources[0].doc)
    resize.unify(v, [0, 2], A4)
    assert _goals(v.sources[0].doc) == was and _hits(v, work) == 13


def test_edge_of_the_page_stays_the_edge(work):
    """Zvětšený list má kolem obsahu místo navíc. Odkaz na začátek strany vede na jeho horní okraj, i když mířil kousek nad stranu."""
    d = pymupdf.open()
    for _ in range(2):
        d.new_page(width=600, height=600)
    rest = ("/XYZ 0 600 0", "/FitH 640", "/XYZ null 0 null", "/Fit")
    notes = " ".join(f"<</Type/Annot/Subtype/Link/Rect[50 50 90 90]/Dest[{d[1].xref} 0 R{to}]>>" for to in rest)
    d.xref_set_key(d[0].xref, "Annots", f"[{notes}]")
    d.save(work / "b.pdf")
    v = VDoc.open(str(work / "b.pdf"))
    resize.unify(v, [1], A2)
    top = pytest.approx(v.page_size(1)[1], abs=0.01)
    assert [g[1:] for g in _goals(v.sources[0].doc)] == [("XYZ", [0, top, 0]), ("FitH", [top]), ("XYZ", [0]), ("Fit", [])]


def test_error_in_the_middle_leaves_the_document_as_it_was(work, monkeypatch):
    v = VDoc.open(_file(work / "a.pdf"))
    outline_edit.add(v, "Moje", 1, (0, 300))
    was, marks = _objects(v), v.marks
    monkeypatch.setattr("pdfboy.core.goals.follow_marks", lambda *_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        resize.unify(v, range(3), A4)
    assert [{x: now[x] for x in old} for old, now in zip(was, _objects(v))] == was and v.marks is marks and v.can_undo() == "Nová záložka"


# ---------- strany z víc souborů ----------
def test_links_on_copied_and_inserted_pages(work):
    """Kopie strany a strana z jiného souboru si cíl drží jinak než odkaz v témže souboru; mění se jen strana jednoho z nich.
    Záložky sem nepatří: ty složený dokument píše znovu a u kopií a vložených souborů vedou na začátek strany."""
    v = VDoc.open(_file(work / "a.pdf"))
    v.insert_file(3, _file(work / "b.pdf"))
    v.duplicate([0])
    before = _hits(v, work, marks=False)
    aim, copy = (next(r for r, p in enumerate(v.pages) if want(p)) for want in (lambda p: p[:2] == (0, 1), lambda p: v.sources[p.src].kind == COPY))
    assert [k.page for k in links.on_page(v, copy) if k.page] == [(0, 1)] * 8
    resize.unify(v, [aim], A4)
    assert _hits(v, work, marks=False) == before
    v.undo()
    assert _hits(v, work, marks=False) == before


def test_copy_that_took_the_place_of_a_deleted_page(work):
    """Originál je smazaný, odkazy na něj vedou na jeho kopii a té se mění velikost."""
    v = VDoc.open(_file(work / "a.pdf"))
    v.duplicate([1])
    v.delete([1])
    assert v.sources[v.pages[1].src].kind == COPY
    before = _hits(v, work, marks=False)
    resize.unify(v, [1], A4)
    assert _hits(v, work, marks=False) == before > 7
    v.undo()
    assert _hits(v, work, marks=False) == before


# ---------- osnova upravená v okně ----------
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_edited_outline_follows_cropping_and_resizing(work, turn):
    """Upravená osnova si místo pamatuje tak, jak je na straně vidět, takže ho posune i ořez."""
    v = VDoc.open(_file(work / "a.pdf", turn))
    word = (pymupdf.Rect(v.load(1).get_text("words")[0][:4]) * v.to_view(1)).normalize()
    outline_edit.add(v, "Slovo", 1, word.tl * ~v.to_view(1))

    def off() -> float:
        """O kolik bodů nad slovem nebo pod ním záložka v uloženém souboru skončí."""
        v.save_as(str(work / "ven.pdf"))
        page, toc = (d := pymupdf.open("pdf", (work / "ven.pdf").read_bytes()))[1], d.get_toc(simple=False)
        at = next(t[3]["to"].y for t in toc if t[1] == "Slovo")
        m, row = next((m, r) for m, r in outline.shown(v) if m.title == "Slovo")
        assert outline_edit.height(v, m, row) == pytest.approx(at / page.rect.height, abs=0.002), "panel ukazuje totéž co soubor"
        return at - (pymupdf.Rect(page.get_text("words")[0][:4]) * page.rotation_matrix).normalize().y0
    assert abs(off()) < 1.5
    w, h = v.page_size(1)
    edits.crop(v, [1], 1, pymupdf.Rect(60, 90, w - 70, h - 40) * ~v.to_view(1))
    assert abs(off()) < 1.5, "ořez"
    resize.unify(v, [1], A1)
    assert abs(off()) < 1.5, "velikost"
    v.undo()
    assert abs(off()) < 1.5, "zpět"
    edits.uncrop(v, [1])
    assert abs(off()) < 1.5, "zrušení ořezu"
    for _ in range(3):
        v.undo()
    assert v.marks is None and not v.dirty


def test_window_jumps_to_the_same_word(app, monkeypatch, tmp_path):
    """Panel Osnova si místa záložek pamatuje. Po ořezu nástrojem skákal vedle, dokud se nenaplnil znovu (do 0.19.5)."""
    path, answer = _file(tmp_path / "a.pdf"), {}
    monkeypatch.setattr(dialogs, "ask_hook", lambda _title, _fields: answer)
    with uihelp.window(monkeypatch, tmp_path) as win:
        tab = win.open_path(path)
        uihelp.settle(win, app)

        def off() -> float:
            """Jak daleko od slova okno po kliknutí na záložky skončí, nejhorší z nich (podíl výšky strany)."""
            uihelp.settle(win, app)
            high, worst = tab.vdoc.load(1).get_text("words")[0][1] / tab.vdoc.page_size(1)[1], 0.0
            for item in win.outline.items():
                tab.view.goto(0)
                win.outline.tree.itemClicked.emit(item, 0)
                assert tab.view.location()[0] == 1
                worst = max(worst, abs(tab.view.location()[1] - high))
            return worst
        assert off() < 0.01
        outline_edit.add(tab.vdoc, "Moje", 1, tab.vdoc.load(1).get_text("words")[0][:2])
        win.doc_changed(tab)
        answer = {"rows": "2"}
        edit_ui._crop(win, tab, 1, pymupdf.Rect(60, 200, 700, 1100))
        assert len(win.outline.items()) == 4 and round(tab.vdoc.page_size(1)[0]) == 640 and off() < 0.01, "po ořezu"
        answer = {"size": "A5", "grow": True, "rows": "vše"}
        win.cmd.run("page.same_size")
        assert round(tab.vdoc.page_size(1)[0]) == 420 and off() < 0.01, "po změně velikosti"
        win.cmd.run("edit.undo")
        assert round(tab.vdoc.page_size(1)[0]) == 640 and off() < 0.01, "po kroku zpět"
