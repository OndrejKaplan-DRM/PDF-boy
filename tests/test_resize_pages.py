"""Sjednocení velikosti stran: obsah se zmenší nebo zvětší na nový list, nic se neořízne a všechno na straně sedí dál."""
import pymupdf
import pytest
import uihelp

from pdfboy.core import annots, edits, resize
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs

A4, A3 = resize.SIZES["A4"], resize.SIZES["A3"]


def _source(folder, sizes=((841.89, 1190.55), (400, 300), A4), turn=0):
    """Dokument s různě velkými stranami: slovo v každém rohu, odkaz a vyplněné pole."""
    doc = pymupdf.open()
    for n, (w, h) in enumerate(sizes):
        p = doc.new_page(width=w, height=h)
        for x, y, word in ((10, 20, "VLEVO"), (w - 60, 20, "VPRAVO"), (10, h - 10, "DOLE"), (w - 60, h - 10, "ROH")):
            p.insert_text((x, y), word, fontsize=11)
        p.draw_rect(pymupdf.Rect(5, 5, w - 5, h - 5), color=(0.8, 0, 0), width=2)
        p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(10, 10, 60, 24), "uri": "https://example.com"})
        f = pymupdf.Widget()
        f.field_name, f.field_type, f.rect, f.field_value, f.text_fontsize = f"pole{n}", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(100, 100, 220, 120), "hodnota", 12
        p.add_widget(f)
        p.set_rotation(turn)
    path = str(folder / "ruzne.pdf")
    doc.save(path)
    return path


def _words(page) -> dict:
    return {w[4]: pymupdf.Rect(w[:4]) for w in page.get_text("words")}


def _shot(page, box=None):
    return page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), clip=box, alpha=False, annots=True)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_every_page_gets_the_size_and_nothing_is_cut(tmp_path, turn):
    v = VDoc.open(_source(tmp_path, turn=turn))
    was = [v.page_size(r) for r in range(3)]
    assert resize.unify(v, range(3), A4) == 2                      # třetí strana už A4 má
    out = pymupdf.open("pdf", _saved(v, tmp_path))
    for r, page in enumerate(out):
        w, h = page.rect.width, page.rect.height
        assert sorted((round(w), round(h))) == [595, 842] and (w > h) == (was[r][0] > was[r][1])       # na šířku zůstává na šířku
        words = _words(page)
        assert set(words) >= {"VLEVO", "VPRAVO", "DOLE", "ROH"} and all(page.rect.contains(b * page.rotation_matrix) for b in words.values())


def _saved(v, folder) -> bytes:
    path = str(folder / "vysledek.pdf")
    v.save_as(path)
    return open(path, "rb").read()


def _place(old, new) -> pymupdf.Matrix:
    k = min(new.width / old.width, new.height / old.height)
    return pymupdf.Matrix(k, 0, 0, k, (new.width - k * old.width) / 2, (new.height - k * old.height) / 2)


def test_links_fields_and_notes_move_with_the_content(tmp_path):
    v = VDoc.open(_source(tmp_path))
    annots.markup(v, 0, [pymupdf.Rect(10, 8, 60, 24)], "highlight")
    annots.note(v, 0, pymupdf.Point(300, 300), "poznámka")
    edits.shape(v, 0, "pero", [(100, 400), (200, 450), (300, 400)], width=4)
    doc = v.sources[0].doc
    before = [(a.type[1], pymupdf.Rect(a.rect)) for a in doc[0].annots()]
    field, link = pymupdf.Rect(next(doc[0].widgets()).rect), pymupdf.Rect(doc[0].get_links()[0]["from"])
    old = pymupdf.Rect(doc[0].rect)
    resize.unify(v, [0], A4)
    page = doc[0]
    m = _place(old, page.rect)
    for (kind, was), a in zip(before, page.annots()):
        now, should = a.rect, was * m
        if kind == "Text":                                         # lísteček poznámky se nezmenšuje
            should = pymupdf.Rect(should.tl, should.tl + (was.width, was.height))
        assert a.type[1] == kind and max(abs(p - q) for p, q in zip(should, now)) < 2.5, kind
    w = next(page.widgets())
    assert w.field_value == "hodnota" and max(abs(p - q) for p, q in zip(field * m, w.rect)) < 0.1 and abs(w.text_fontsize - 12 * m.a) < 0.1
    assert max(abs(p - q) for p, q in zip(link * m, page.get_links()[0]["from"])) < 0.1
    assert abs(next(a for a in page.annots() if a.type[1] == "Ink").border["width"] - 4 * m.a) < 0.05


def test_notes_move_in_every_file_of_a_composed_document(tmp_path):
    """Čísla objektů platí jen v jednom souboru. Do 0.19.4 se ve vloženém souboru přeskočila každá poznámka, jejíž číslo už se jednou
    posunulo: pole zůstalo, kde bylo, a značka začernila místo vedle jména, takže se uložilo čitelné."""
    path = _source(tmp_path, sizes=((400, 300),))
    v = VDoc.open(path)
    v.insert_file(1, path)
    v.duplicate([1])
    for r in range(3):
        annots.redact_mark(v, r, [_words(v.load(r))["VPRAVO"]])
    resize.unify(v, range(3), A4)
    out = pymupdf.open("pdf", _saved(v, tmp_path))
    fields = [next(p.widgets()).rect for p in out]
    assert [set(_words(p)) & {"VLEVO", "VPRAVO"} for p in out] == [{"VLEVO"}] * 3
    assert all(max(abs(a - b) for a, b in zip(f, fields[0])) < 0.1 for f in fields) and round(fields[0].width) > 200


def test_small_pages_may_keep_their_real_size(tmp_path):
    v = VDoc.open(_source(tmp_path))
    resize.unify(v, range(3), A4, grow=False)
    page = v.sources[0].doc[1]
    box = _words(page)["VLEVO"]
    assert abs(page.rect.width - 841.89) < 0.1 and abs(box.x0 - (10 + (841.89 - 400) / 2)) < 0.5       # uprostřed listu na šířku
    assert abs(_words(v.sources[0].doc[0])["VLEVO"].height - box.height * _place(pymupdf.Rect(0, 0, *A3), pymupdf.Rect(0, 0, *A4)).a) < 0.2


def test_what_was_cropped_away_stays_hidden(tmp_path):
    """Oříznutá strana: okolí výřezu se na novém listu nesmí ukázat."""
    v = VDoc.open(_source(tmp_path))
    edits.crop(v, [0], 0, pymupdf.Rect(80, 80, 500, 500))
    resize.unify(v, [0], A4)
    pix = _shot(v.sources[0].doc[0])
    edge = [pix.pixel(x, 3) for x in range(0, pix.width, 7)] + [pix.pixel(3, y) for y in range(0, pix.height, 7)]
    assert set(edge) == {(255, 255, 255)}


def test_added_rotation_decides_the_orientation(tmp_path):
    """Strana otočená v okně a zatím neuložená: list je na šířku podle toho, jak je vidět."""
    v = VDoc.open(_source(tmp_path))
    v.rotate([0], 90)
    resize.unify(v, [0], A4)
    w, h = v.page_size(0)
    assert (round(w), round(h)) == (842, 595)
    out = pymupdf.open("pdf", _saved(v, tmp_path))
    assert (round(out[0].rect.width), round(out[0].rect.height)) == (842, 595) and "ROH" in out[0].get_text()


def test_pattern_fill_keeps_its_place(tmp_path):
    """Výplň vzorkem a přechodem má vlastní měřítko od rohu listu; po zmenšení musí sedět pod svým tvarem."""
    doc = pymupdf.open()
    page = doc.new_page(width=800, height=1000)
    tile, shade, x = (doc.get_new_xref() for _ in range(3))
    doc.update_object(tile, "<</Type/Pattern/PatternType 1/PaintType 1/TilingType 1/BBox[0 0 80 80]/XStep 80/YStep 80/Resources<<>>/Matrix[1 0 0 1 30 10]>>")
    doc.update_stream(tile, b"1 0 0 rg 0 0 40 40 re f 0 0 1 rg 40 40 40 40 re f", new=True)
    doc.update_object(shade, "<</Type/Pattern/PatternType 2/Shading<</ShadingType 2/ColorSpace/DeviceRGB/Coords[100 0 700 0]"
                             "/Function<</FunctionType 2/Domain[0 1]/C0[1 1 0]/C1[0 0.4 0]/N 1>>/Extend[true true]>>>>")
    doc.update_object(x, "<<>>")
    doc.update_stream(x, b"/Pattern cs /P1 scn 100 100 600 300 re f /P2 scn 100 500 600 300 re f", new=True)
    page.set_contents(x)
    doc.xref_set_key(page.xref, "Resources", f"<</Pattern<</P1 {tile} 0 R/P2 {shade} 0 R>>>>")
    was = page.get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
    path = str(tmp_path / "vzorek.pdf")
    doc.save(path)
    v = VDoc.open(path)
    resize.unify(v, [0], (400, 500))
    now = v.sources[0].doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    assert (was.width, was.height) == (now.width, now.height)
    for at in ((120, 620), (160, 660), (330, 700), (610, 880), (150, 300), (400, 300), (690, 300)):
        assert max(abs(p - q) for p, q in zip(was.pixel(*at), now.pixel(*at))) < 12, at


def test_step_back_returns_everything(tmp_path):
    v = VDoc.open(_source(tmp_path))
    doc = v.sources[0].doc
    was = [_shot(p).samples for p in doc]
    resize.unify(v, range(3), A3)
    assert _shot(doc[1]).samples != was[1]
    v.undo()
    assert [_shot(p).samples for p in doc] == was and [round(v.page_size(r)[0]) for r in range(3)] == [842, 400, 595]
    v.redo()
    assert round(v.page_size(1)[0]) == 1191


def test_command_in_the_window(app, monkeypatch, tmp_path):
    path = _source(tmp_path)
    with uihelp.window(monkeypatch, tmp_path) as win:
        win.open_path(path)
        uihelp.settle(win, app)
        seen = {}

        def answer(title, fields):
            seen.update({f["key"]: f for f in fields})
            return {"size": "A4", "grow": True, "rows": "vše"}
        monkeypatch.setattr(dialogs, "ask_hook", answer)
        win.cmd.run("page.same_size")
        uihelp.settle(win, app)
        assert {tuple(sorted(map(round, win.tab().vdoc.page_size(r)))) for r in range(3)} == {(595, 842)}
        assert seen["size"]["default"] == "A4" and seen["rows"]["default"] == "vše"
        win.cmd.run("page.same_size")                              # podruhé už není co měnit
        assert win.tab().vdoc.can_undo() == "Velikost stran"
        win.cmd.run("edit.undo")
        assert round(win.tab().vdoc.page_size(0)[0]) == 842 and not win.tab().vdoc.can_undo()
