"""Odkazy, zvýraznění, podtržení a přeškrtnutí jdou při opravě textu se slovy, na kterých leží (D-131). Do 0.20.0 odkaz nad opraveným
nebo posunutým slovem potichu zmizel a zvýraznění zůstalo na starém místě, tedy nad cizími slovy."""
import pymupdf
import pytest
import second_reader

from pdfboy.core import annots, comments, links, ocr_common, paper, retype
from pdfboy.core.vdoc import VDoc

LINE = "Vice najdete na strance projektu nebo v priloze smlouvy"
PARA = ("Dodavatel se zavazuje dodat objednateli zbozi podle prilohy teto smlouvy a objednatel se zavazuje zbozi prevzit a zaplatit za nej "
        "dohodnutou cenu do deseti dnu ode dne doruceni faktury na adresu sidla uvedenou v zahlavi objednavky")
URL = "https://example.com/"


def _make(path, text=LINE, turned=0, cut=False) -> VDoc:
    """Strana s jedním odstavcem, volitelně otočená a oříznutá tak, že nezačíná v rohu listu."""
    t = pymupdf.open()
    t.new_page(width=420, height=300).insert_textbox(pymupdf.Rect(60, 60, 370, 200), text, fontsize=11)
    d = pymupdf.open()
    w, h = (300, 420) if turned in (90, 270) else (420, 300)
    pg = d.new_page(width=w + 40, height=h + 60)
    pg.show_pdf_page(pymupdf.Rect(20, 40, 20 + w, 40 + h), t, 0, rotate=turned)
    if cut:
        pg.set_cropbox(pymupdf.Rect(20, 40, 20 + w, 40 + h))
    pg.set_rotation(turned)
    d.save(path)
    return VDoc.open(str(path))


def _words(page) -> list[tuple[str, pymupdf.Rect]]:
    """Slova strany v pořadí čtení, místa tak, jak je strana vidět."""
    found = [(w[4], (pymupdf.Rect(w[:4]) * page.rotation_matrix).normalize()) for w in page.get_text("words")]
    return sorted(found, key=lambda w: (round(w[1].y1 / 6), w[1].x0))


def _spots(v, *names) -> list:
    """Obdélníky slov (po jednom na řádek textu), souřadnice strany jako z výběru myší."""
    page = v.load(0)
    rows: dict = {}
    for name, r in _words(page):
        if name in names:
            rows.setdefault(round(r.y1), pymupdf.Rect(r)).include_rect(r)
    return [(r * page.derotation_matrix).normalize() for r in rows.values()]


def _tinted(v) -> str:
    """Slova, pod kterými je na vykreslené straně barva (poznámky), v pořadí čtení."""
    page, out = v.load(0), []
    pix = page.get_pixmap(dpi=144)
    raw, step, wide = pix.samples, pix.n, pix.stride
    for name, r in _words(page):
        xs = range(int(r.x0 * 2) + 1, int(r.x1 * 2) - 1)
        ys = range(int(r.y0 * 2) + 2, int(r.y1 * 2) + 2)
        share = sum(any(max(px) - min(px) > 60 for y in ys for px in [raw[y * wide + x * step:y * wide + x * step + 3]]) for x in xs) / len(xs)
        assert not 0.2 < share < 0.75, (name, share)               # barva jen na kusu slova: poznámka nesedí
        if share >= 0.75:
            out.append(name)
    return " ".join(out)


def _linked(v, path) -> list[tuple[str, str]]:
    """Odkazy uloženého souboru podle druhého čtenáře: [(slova pod odkazem, adresa)] v pořadí čtení."""
    v.save_as(str(path))
    page = VDoc.open(str(path)).load(0)
    turn = ~paper.to_pdf(page) * page.rotation_matrix
    out = []
    for a in second_reader.reader(str(path)).pages[0].get("/Annots", ()):
        a = a.get_object()
        if a["/Subtype"] == "/Link":
            r = (pymupdf.Rect([float(x) for x in a["/Rect"]]) * turn).normalize()
            under = [name for name, w in _words(page) if r.contains((w.tl + w.br) / 2)]
            out.append((round(r.y1), r.x0, " ".join(under), a["/A"]["/URI"]))
    return [x[2:] for x in sorted(out)]


def _link(v, rects) -> None:
    links.add(v, {0: rects}, (URL, -1))


def _correct(v, start, new, whole=False) -> dict:
    found = retype.text_at(v, 0, [r + (2, 2, -2, -2) for r in _spots(v, start)[:1]], whole)
    assert found["whole"] == whole
    return retype.replace_text(v, found, new)


# ---------- jeden řádek ----------
@pytest.mark.parametrize(("turned", "cut"), [(0, False), (0, True), (90, False), (90, True), (180, True), (270, False), (270, True)])
@pytest.mark.parametrize("new", ["Mnohem vice toho najdete na strance projektu nebo v priloze smlouvy", "Vice je na strance projektu nebo v priloze smlouvy"])
def test_notes_follow_the_words_they_lie_on(tmp_path, turned, cut, new):
    v = _make(tmp_path / "a.pdf", turned=turned, cut=cut)
    _link(v, _spots(v, "strance", "projektu"))
    annots.markup(v, 0, _spots(v, "strance", "projektu"))
    annots.markup(v, 0, _spots(v, "smlouvy"), kind="underline")
    assert _tinted(v) == "strance projektu smlouvy" and _linked(v, tmp_path / "b.pdf") == [("strance projektu", URL)]
    before = v.load(0).get_pixmap().samples
    assert _correct(v, "Vice", new) == {"pozn": "", "zmena": True}
    assert " ".join(n for n, _r in _words(v.load(0))) == new
    assert _tinted(v) == "strance projektu smlouvy"
    assert _linked(v, tmp_path / "c.pdf") == [("strance projektu", URL)]
    after = v.load(0).get_pixmap().samples
    v.undo()
    assert v.load(0).get_pixmap().samples == before and _linked(v, tmp_path / "d.pdf") == [("strance projektu", URL)]
    v.redo()
    assert v.load(0).get_pixmap().samples == after and _linked(v, tmp_path / "e.pdf") == [("strance projektu", URL)]


@pytest.mark.parametrize(("new", "under"), [
    ("Vice najdete na webu projektu nebo v priloze smlouvy", "webu projektu"),                      # slovo pod poznámkou jiné
    ("Vice najdete na strance noveho projektu nebo v priloze smlouvy", "strance noveho projektu"),   # slovo vložené dovnitř
    ("Vice najdete na strance nebo v priloze smlouvy", "strance"),                                  # část smazaná
    ("Vice najdete na nasich novych strankach projektu nebo v priloze smlouvy", "nasich novych strankach projektu"),
    ("Vice najdete na tomhle miste nebo v priloze smlouvy", "tomhle miste")])
def test_changed_words_keep_their_link_and_highlight(tmp_path, new, under):
    v = _make(tmp_path / "a.pdf")
    _link(v, _spots(v, "strance", "projektu"))
    annots.markup(v, 0, _spots(v, "strance", "projektu"), content="ověřit adresu")
    _correct(v, "Vice", new)
    assert _tinted(v) == under and _linked(v, tmp_path / "b.pdf") == [(under, URL)]
    assert [n["text"] for n in annots.list_annots(v)] == ["ověřit adresu"]


def test_link_without_its_words_goes_and_a_comment_stays(tmp_path):
    v = _make(tmp_path / "a.pdf")
    _link(v, _spots(v, "strance", "projektu"))
    annots.markup(v, 0, _spots(v, "strance", "projektu"), content="ověřit adresu")
    _correct(v, "Vice", "Vice najdete v priloze smlouvy")
    assert _linked(v, tmp_path / "b.pdf") == []
    assert [n["text"] for n in annots.list_annots(v)] == ["ověřit adresu"]
    v.undo()
    assert _linked(v, tmp_path / "c.pdf") == [("strance projektu", URL)]


def test_part_of_a_word_stays_marked(tmp_path):
    """Zvýrazněný kus slova zůstane na témže kusu; u přepsaného slova je pod značkou celé. Druhá oprava vidí řádek zase celý (D-132)."""
    v = _make(tmp_path / "a.pdf")
    r = _spots(v, "projektu")[0]
    annots.markup(v, 0, [pymupdf.Rect(r.x0 + 15, r.y0, r.x0 + 30, r.y1)])
    mark = annots.list_annots(v)[0]["rect"]
    _correct(v, "Vice", "Vice najdete na nove strance projektu nebo v priloze smlouvy")
    move = _spots(v, "projektu")[0].x0 - r.x0
    now = annots.list_annots(v)[0]["rect"]
    assert move > 10 and abs(now.x0 - mark.x0 - move) < 0.6 and abs(now.width - mark.width) < 0.6
    _correct(v, "Vice", "Vice najdete na nove strance prospektu nebo v priloze smlouvy")
    assert _tinted(v) == "prospektu"


@pytest.mark.parametrize("turned", [0, 90])
def test_marker_pen_follows_too(tmp_path, turned):
    v = _make(tmp_path / "a.pdf", turned=turned)
    annots.markup(v, 0, _spots(v, "projektu"), style="fixa")
    assert _tinted(v) == "projektu"
    _correct(v, "Vice", "Mnohem vice toho najdete na strance projektu nebo v priloze smlouvy")
    assert _tinted(v) == "projektu"


def test_untouched_line_keeps_its_notes_byte_for_byte(tmp_path):
    v = _make(tmp_path / "a.pdf", PARA)
    annots.markup(v, 0, _spots(v, "dohodnutou", "cenu"))
    _link(v, _spots(v, "faktury"))
    page = v.load(0)
    was = [(x, page.parent.xref_object(x)) for x, *_ in page.parent.page_annot_xrefs(0)]
    _correct(v, "Dodavatel", PARA.replace("Dodavatel", "dodavatel", 1), whole=True)
    page = v.load(0)
    assert [(x, page.parent.xref_object(x)) for x, *_ in page.parent.page_annot_xrefs(0)] == was


# ---------- celý odstavec ----------
@pytest.mark.parametrize(("turned", "cut"), [(0, False), (90, True), (180, False), (270, True)])
@pytest.mark.parametrize("add", ["", "vcas a v dohodnute kvalite ", "vcas, radne, uplne a v kvalite dohodnute v priloze cislo dva "])
def test_notes_follow_words_to_another_line(tmp_path, turned, cut, add):
    """Odkaz a zvýraznění přes konec řádku se po novém zalomení rozdělí jinak, slova pod nimi zůstanou táž."""
    v = _make(tmp_path / "a.pdf", PARA, turned, cut)
    names = ("dohodnutou", "cenu", "deseti", "dnu")
    _link(v, _spots(v, "teto", "smlouvy"))
    annots.markup(v, 0, _spots(v, "dohodnutou", "cenu", "do", "deseti", "dnu", "ode"))
    annots.markup(v, 0, _spots(v, "faktury", "na", "adresu"), kind="strikeout")
    want = "dohodnutou cenu do deseti dnu ode faktury na adresu"
    assert _tinted(v) == want and set(names) <= set(want.split())
    new = PARA.replace("dodat ", "dodat " + add) if add else PARA.replace("zavazuje dodat", "doda")
    assert _correct(v, "Dodavatel", new, whole=True)["zmena"]
    assert " ".join(n for n, _r in _words(v.load(0))) == new
    assert _tinted(v) == want
    links = _linked(v, tmp_path / "b.pdf")
    assert " ".join(under for under, _u in links) == "teto smlouvy" and {u for _n, u in links} == {URL}
    page = v.load(0)
    for a in page.annots():                                        # na každém řádku jeden kus, ne po slovech
        rows = {round((pymupdf.Rect(q[0], q[3]) * page.rotation_matrix).normalize().y1) for q in zip(*[iter(a.vertices)] * 4)}
        assert len(a.vertices) // 4 == len(rows)


def test_word_added_at_the_line_break_is_marked_too(tmp_path):
    """Zvýraznění přes konec řádku je pro člověka jedno, i když ho PDF drží po řádcích."""
    v = _make(tmp_path / "a.pdf", PARA)
    rows: dict = {}
    for name, r in _words(v.load(0)):
        rows.setdefault(round(r.y1), []).append(name)
    first, second = list(rows.values())[1:3]
    a, b = first[-1], second[0]
    marked = f"{first[-2]} {a} {b} {second[1]}"
    page = v.load(0)
    at = [r for _n, r in _words(page)]
    k = len(list(rows.values())[0]) + len(first)
    annots.markup(v, 0, [at[k - 2] | at[k - 1], at[k] | at[k + 1]])
    assert _tinted(v) == marked
    _correct(v, "Dodavatel", PARA.replace(f"{a} {b}", f"{a} ihned {b}", 1), whole=True)
    assert _tinted(v) == marked.replace(f"{a} {b}", f"{a} ihned {b}")


def test_ticked_comment_stays_ticked_and_moves(tmp_path):
    v = _make(tmp_path / "a.pdf")
    annots.markup(v, 0, _spots(v, "projektu"), content="sedí to?")
    was = annots.list_annots(v)[0]["xref"]
    comments.set_done(v, 0, was)
    _correct(v, "Vice", "Mnohem vice toho najdete na strance projektu nebo v priloze smlouvy")
    assert [(n["text"], n["xref"], n["done"]) for n in annots.list_annots(v)] == [("sedí to?", was, True)] and _tinted(v) == "projektu"


def test_stamp_over_the_text_stays_and_the_user_hears_about_it(tmp_path):
    v = _make(tmp_path / "a.pdf")
    page = v.load(0)
    page.add_rect_annot(_spots(v, "projektu")[0])
    was = annots.list_annots(v)[0]["rect"]
    said = _correct(v, "Vice", "Mnohem vice toho najdete na strance projektu nebo v priloze smlouvy")["pozn"]
    assert "Zůstaly, kde byly" in said and annots.list_annots(v)[0]["rect"] == was
    v.undo()
    assert _correct(v, "Vice", "Vice najdete na strance projektu nebo v priloze faktury")["pozn"] == ""      # rámeček je před opravou


def test_link_written_straight_in_the_page_survives(tmp_path):
    """Odkaz bez vlastního objektu (některé tiskárny PDF)."""
    v = _make(tmp_path / "a.pdf")
    r = (_spots(v, "strance", "projektu")[0] * paper.to_pdf(v.load(0))).normalize()
    with pymupdf.open(tmp_path / "a.pdf") as d:
        d.xref_set_key(d[0].xref, "Annots", f"[<</Type/Annot/Subtype/Link/Rect[{r.x0} {r.y0} {r.x1} {r.y1}]/A<</S/URI/URI({URL})>>>>]")
        d.save(tmp_path / "b.pdf")
    v = VDoc.open(str(tmp_path / "b.pdf"))
    _correct(v, "Vice", "Mnohem vice toho najdete na strance projektu nebo v priloze smlouvy")
    assert _linked(v, tmp_path / "c.pdf") == [("strance projektu", URL)]


def test_removing_a_text_layer_keeps_the_links(tmp_path):
    """Nové čtení skenu vymění textovou vrstvu; odkazy nad ní zůstávají."""
    v = _make(tmp_path / "a.pdf")
    _link(v, _spots(v, "strance", "projektu"))
    page = v.load(0)
    ocr_common.strip_text(page)
    page = page.parent[0]
    assert not page.get_text().strip() and [x["uri"] for x in page.get_links()] == [URL]
