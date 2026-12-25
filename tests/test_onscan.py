"""Slovo, které je na straně vidět jen v obrázku, se pozná, ať ho soubor schovává jakkoli (D-137). Do 0.20.0 se oprava textu na
přečteném skenu vytiskla přes původní slovo a okno ohlásilo „Text opraven“."""
import pymupdf
import pytest
from uihelp import settle

from pdfboy.core import ocr, ocr_out, onscan, retype
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, fix_ui

LINE = "Smlouva plati do konce roku"
AT = pymupdf.Point(60, 100)


def _paper(turned=0, cut=False):
    d = pymupdf.open()
    page = d.new_page(width=400, height=260)
    if cut:
        page.set_cropbox((20, 30, 390, 240))
    page.set_rotation(turned)
    return page


def _photo(text=LINE, alpha=False, size=14) -> bytes:
    """Obrázek celého listu s vytištěným textem."""
    d = pymupdf.open()
    page = d.new_page(width=400, height=260)
    page.insert_text(AT, text, fontsize=size)
    return page.get_pixmap(dpi=150, alpha=alpha).tobytes("png")


def _write(page, text=LINE, **how):
    """Text na místo AT listu, i když strana začíná jinde."""
    page.insert_text(AT - page.cropbox_position, text, fontsize=14, rotate=0, **how)


def _show(page, picture: bytes, box=(0, 0, 400, 260)):
    where = pymupdf.Rect(box)
    page.insert_image((where - (page.cropbox_position.x, page.cropbox_position.y) * 2), stream=picture, keep_proportion=False)


def _under(page):
    _write(page)
    _show(page, _photo())


def _ghost(page):
    _show(page, _photo())
    _write(page, render_mode=3)


def _clear(page):
    _show(page, _photo())
    _write(page, fill_opacity=0, stroke_opacity=0)


def _spoken(page):
    """Místo písmen je tu jen mezera a obrázek a soubor k nim říká, co je na nich napsané: takhle ukládá Word text převedený na obrázky."""
    _write(page, " ")
    _show(page, _photo())
    doc, xs = page.parent, page.get_contents()
    doc.update_stream(xs[0], b"/Span <</ActualText (%s)>> BDC\n%s" % (LINE.encode(), doc.xref_stream(xs[0])))
    doc.update_stream(xs[-1], doc.xref_stream(xs[-1]) + b"\nEMC")


def _whitened(page):
    _write(page)
    page.draw_rect((0, 40, 380, 120), color=None, fill=(1, 1, 1))


def _words(page) -> list[tuple]:
    return [(ln["dir"], w) for ln in retype.lines(page) for w in ln["words"]]


def _said(pairs) -> str:
    return " ".join(w["text"] for _d, w in pairs)


@pytest.mark.parametrize("cut", (False, True))
@pytest.mark.parametrize("turned", (0, 90, 180, 270))
@pytest.mark.parametrize("hide", (_ghost, _clear, _under, _spoken, _whitened))
def test_text_nobody_sees_is_found(hide, turned, cut):
    page = _paper(turned, cut)
    hide(page)
    words = _words(page)
    assert words, "zkouška nemá na čem zkoušet"
    before = page.read_contents(), page.parent.xref_length(), page.rotation
    assert onscan.unprinted(page, words) == words
    assert (page.read_contents(), page.parent.xref_length(), page.rotation) == before


def _plain(page):
    _write(page)


def _on_picture(page):
    _show(page, _photo(""))
    _write(page)


def _stamped(page):
    """Přes text je podpis: obrázek přes celý řádek, ale skrz něj je text vidět."""
    _write(page)
    _show(page, _photo("        /////////", alpha=True, size=30))


def _marked(page):
    _write(page)
    page.draw_rect((0, 40, 380, 120), color=None, fill=(1, 1, 0), fill_opacity=0.4)


def _struck(page):
    _write(page)
    page.draw_line((30, 65), (330, 65), width=1)
    page.draw_line((30, 95), (330, 95), width=1)


def _outlined(page):
    _write(page, render_mode=1, border_width=0.05)


def _twice(page):
    """Neviditelná vrstva a přes ni totéž viditelně: slovo vidět je."""
    _write(page, render_mode=3)
    _write(page)


def _cut_out(page):
    """Písmena jako díra, kterou je vidět barva: tak kreslí nadpisy grafické programy."""
    doc = page.parent
    _write(page, render_mode=7)
    x = page.get_contents()[-1]
    body = doc.xref_stream(x)
    end = body.rindex(b"ET") + 2
    doc.update_stream(x, body[:end] + b"\n0.8 0 0 rg 0 0 400 260 re f\n" + body[end:])


@pytest.mark.parametrize("turned", (0, 90))
@pytest.mark.parametrize("draw", (_plain, _on_picture, _stamped, _marked, _struck, _outlined, _twice, _cut_out))
def test_text_people_can_see_is_not_refused(draw, turned):
    page = _paper(turned)
    draw(page)
    words = _words(page)
    assert _said(words) in (LINE, f"{LINE} {LINE}")
    assert onscan.unprinted(page, words) == []


def test_word_typed_into_a_scan():
    """Do naskenovaného formuláře někdo dopsal slovo: opravit jde to, zbytek řádku je obrázek."""
    page = _paper()
    _ghost(page)
    page.insert_text((250, 100), "Dvorek", fontsize=14)
    words = _words(page)
    assert "Dvorek" in _said(words)
    assert _said(onscan.unprinted(page, words)) == LINE


def test_text_running_up_the_page():
    page = _paper()
    page.insert_text((100, 220), LINE, fontsize=14, rotate=90)
    page.insert_text((200, 220), LINE, fontsize=14, rotate=90, render_mode=3)
    page.insert_text((300, 220), LINE, fontsize=14, rotate=90)
    page.draw_rect((280, 10, 310, 250), color=None, fill=(1, 1, 1))
    lost = onscan.unprinted(page, _words(page))
    assert _said(lost) == f"{LINE} {LINE}" and {round(w["origin"].x) for _d, w in lost} == {200, 300}


def test_layer_written_by_the_program_itself():
    page, twin = _paper(), _paper()
    _show(page, _photo())
    _write(twin)
    words = [ocr.Word(w[4], *w[:4]) for w in twin.get_text("words")]
    assert ocr_out.add_layer(page, ocr.PageResult(words, (400, 260), [], 1.0)) == len(words)
    assert _said(onscan.unprinted(page, _words(page))) == LINE


def test_page_full_of_dots():
    """Tečkovaná mřížka má tisíce čárek; na otázku kvůli jednomu řádku se nesmí čekat."""
    page = _paper()
    _write(page)
    shape = page.new_shape()
    for n in range(4000):
        shape.draw_rect(pymupdf.Rect(4 * (n % 100), 6 * (n // 100), 4 * (n % 100) + 1, 6 * (n // 100) + 1))
    shape.finish(color=None, fill=(0.6, 0.6, 0.6))
    shape.commit()
    assert onscan.unprinted(page, _words(page)) == []


def test_nothing_to_ask_about():
    assert onscan.unprinted(_paper(), []) == []


# ---------- oprava textu na skenu ----------
def _open(tmp_path, *steps) -> VDoc:
    page = _paper()
    for step in steps:
        step(page)
    page.parent.save(tmp_path / "sken.pdf")
    return VDoc.open(str(tmp_path / "sken.pdf"))


def _spot(vdoc, word: str) -> list:
    return [pymupdf.Rect(w[:4]) for w in vdoc.load(0).get_text("words") if w[4] == word]


@pytest.mark.parametrize("hide", (_ghost, _clear, _under, _spoken))
def test_word_is_not_printed_over_the_scan(tmp_path, hide):
    v = _open(tmp_path, hide)
    before = v.load(0).get_pixmap().samples
    found = retype.text_at(v, 0, [pymupdf.Rect(40, 80, 380, 110)])
    with pytest.raises(onscan.InPicture, match="součást obrázku"):
        retype.replace_text(v, found, found["text"].replace("Smlouva", "Dohoda"))
    assert v.load(0).get_pixmap().samples == before and not v.dirty


def test_word_typed_into_a_scan_can_be_fixed(tmp_path):
    v = _open(tmp_path, _ghost, lambda page: page.insert_text((250, 140), "Dvorek", fontsize=14))
    retype.replace_text(v, retype.text_at(v, 0, _spot(v, "Dvorek")), "Dvorek a syn")
    assert "Dvorek a syn" in v.load(0).get_text() and LINE in v.load(0).get_text()


def test_window_says_it_before_anything_is_typed(win, app, tmp_path, monkeypatch):
    _open(tmp_path, _ghost).close()
    win.open_path(str(tmp_path / "sken.pdf"))
    settle(win, app)
    asked, tab = [], win.tab()
    monkeypatch.setattr(annot_ui, "text_hook", asked.append)
    assert fix_ui.fix(win, tab, 0, _spot(tab.vdoc, "konce")) is None
    assert not asked and "součást obrázku" in win.statusBar().currentMessage() and not tab.vdoc.dirty
