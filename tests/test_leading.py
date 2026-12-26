"""Oprava textu a začernění nesmí pohnout ničím jiným na straně (řádkování z Ghostscriptu, nápis přes stranu)."""
import pymupdf
import pytest

from pdfboy.core import annots, leading, retype
from pdfboy.core.vdoc import VDoc

GHOST = (b"q BT /helv 11 Tf 13.92 TL 72 700 Td (Sidlo Praha) Tj (IC 12345678)' (Zastoupena reditelem)' T* (Po mezere) Tj ET Q\n"
         b"BT /helv 11 Tf 20 TL 300 700 Td (Vpravo prvni) Tj 1 0 (Vpravo druhy)\" T* (Vpravo \\(treti\\)) Tj ET\n"
         b"BT /helv 9 Tf 72 500 TD (Pod carou) Tj 0 -30 TD (Dalsi) Tj (Posledni radek)' ET")


def _doc(path, content: bytes):
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((72, 800), "x", fontname="helv")
    doc_xref = pg.get_contents()[0]
    d.update_stream(doc_xref, content)
    d.save(path)
    return path


def _places(page) -> dict:
    return {" ".join(s["text"].split()): tuple(round(v, 1) for v in s["origin"])
            for b in page.get_text("dict")["blocks"] for ln in b.get("lines", ()) for s in ln["spans"] if s["text"].strip()}


def test_explicit_spacing_looks_the_same(work):
    d = pymupdf.open(_doc(str(work / "ghost.pdf"), GHOST))
    page = d[0]
    look, places = page.get_pixmap(dpi=150).samples, _places(page)
    assert len(places) == 10
    assert leading.mend(page) and not leading.mend(page)          # podruhé už není co přepisovat
    raw = page.read_contents()
    assert b"T*" not in raw and b")'" not in raw and b')"' not in raw
    assert _places(page) == places and page.get_pixmap(dpi=150).samples == look


@pytest.mark.parametrize("data", [b"", b"q Q", b"BT (nedokonceny ' text", b"[(a) 12 (b)] TJ T*", b"BI /W 1 /H 1 ID \x00T*' EI Q (a)'"])
def test_odd_content_is_survived(data):
    assert isinstance(leading.explicit(data), bytes)
    assert leading.explicit(b"BI /W 2 ID \x00T* )' EI Q") == b"BI /W 2 ID \x00T* )' EI Q", "data obrázku v obsahu se nesmí měnit"


def test_redaction_moves_nothing_else(work):
    v = VDoc.open(_doc(str(work / "ghost.pdf"), GHOST))
    page = v.load(0)
    before = _places(page)
    annots.redact_mark(v, 0, [page.search_for("12345678")[0]])
    out = str(work / "zacerneno.pdf")
    v.save_as(out)
    after = _places(pymupdf.open(out)[0])
    assert "12345678" not in "".join(after)
    assert {k: p for k, p in after.items() if k in before} == {k: p for k, p in before.items() if k != "IC 12345678"}


def test_fix_moves_nothing_else(work):
    v = VDoc.open(_doc(str(work / "ghost.pdf"), GHOST))
    before = _places(v.load(0))
    line = v.load(0).search_for("Sidlo Praha")[0]
    retype.replace_text(v, retype.text_at(v, 0, [line]), "Sidlo Brno")
    after = _places(v.load(0))
    assert {k: p for k, p in after.items() if k in before} == {k: p for k, p in before.items() if k != "Sidlo Praha"}
    assert "Brno" in v.load(0).get_text()


def test_word_added_in_front_of_the_line(work):
    v = VDoc.open(_doc(str(work / "ghost.pdf"), GHOST))
    line = v.load(0).search_for("Sidlo Praha")[0]
    retype.replace_text(v, retype.text_at(v, 0, [line]), "Nove Sidlo Praha")
    assert "Nove Sidlo Praha" in " ".join(v.load(0).get_text().split())


def test_text_across_the_line_is_not_damaged(work):
    """Vodoznak šikmo přes stranu: oprava řádku pod ním by z něj vzala písmena. Raději nic a říct proč."""
    path = _doc(str(work / "napis.pdf"), b"BT /helv 11 Tf 72 700 Td (Smlouva o dilo cislo sedm) Tj ET\n"
                                         b"BT /helv 40 Tf 0.7071 0.7071 -0.7071 0.7071 60 640 Tm (NEPLATNE) Tj ET")
    v = VDoc.open(path)
    before = v.load(0).get_pixmap().samples
    spot = v.load(0).search_for("sedm")[0]
    with pytest.raises(retype.Disturbed, match="psacím strojem"):
        retype.replace_text(v, retype.text_at(v, 0, [spot]), "Dohoda o praci a jine veci sedm")
    assert v.load(0).get_pixmap().samples == before and not v.dirty and not v.can_undo()


# ---------- posuny, které MuPDF při mazání pokazí (D-140) ----------
F = "/helv 12 Tf"
START = f"BT {F} 1 0 0 1 50 700 Tm "
BACK = {                                                           # text psaný znovu od začátku řádku
    "nulové Td": "0 0 Td", "nulové TD": "0 0 TD", "nulové řádkování": "0 TL T*", "stejné Tm": "1 0 0 1 50 700 Tm",
    "tam a zpět": "5 0 Td -5 0 Td", "skoro nula": "0.0000001 0 Td"}
ROWS = {f"znovu od začátku: {k}": f"{START}(aaa bbb) Tj {v} (ccc) Tj ET" for k, v in BACK.items()} | {
    "apostrof s nulovým řádkováním": f"{START}0 TL (aaa bbb) Tj (ccc)' ET",
    "tučné přetiskem": f"{START}(aaa bbb ccc) Tj 1 0 0 1 50 700 Tm (aaa bbb ccc) Tj 0 0 Td (aaa bbb ccc) Tj ET",
    "větší písmo za slovem": f"{START}(aaa ) Tj (bbb) Tj /helv 24 Tf ( ccc) Tj ET",
    "menší písmo za dvěma slovy": f"{START}(aaa ) Tj (bbb) Tj (bbb) Tj /helv 6 Tf ( ccc) Tj ET",
    "velikost v matici": "BT /helv 1 Tf 12 0 0 12 50 700 Tm (aaa ) Tj (bbb) Tj /helv 0.5 Tf ( ccc) Tj ET",
    "každé slovo jinak zúžené": f"{START}110 Tz (aaa) Tj 226 Tz ( ) Tj 95 Tz (bbb) Tj 180 Tz ( ) Tj 104 Tz (ccc) Tj ET",
    "proložení a mezery": f"{START}1 Tc 3 Tw (aaa ) Tj (bbb bbb ) Tj 0 Tc /helv 8 Tf (ccc ccc) Tj ET",
    "další řádky po změně": f"BT {F} 14 TL 50 700 Td (aaa ) Tj (bbb) Tj /helv 6 Tf ( ccc) Tj T* (ccc) Tj 0 -14 Td (ccc) Tj 0 -14 TD (ccc) Tj "
                            "(ccc)' 1 2 (c c c)\" T* (ccc) Tj ET",
    "čísla v TJ": f"BT {F} 50 700 Td [(aaa ) -100 -200 (bbb)] TJ 50 Tz [-300 -100 ( ccc) 5 -6 ( ccc)] TJ ET",
    "šestnáctkově": f"BT {F} 50 700 Td <616161 20> Tj <626262> Tj /helv 20 Tf <2063 6363> Tj ET",
    "závorky a kódy v textu": f"BT {F} 50 700 Td (a\\(a\\)\\\\\\101a ) Tj (bbb) Tj /helv 20 Tf (ccc) Tj ET",
    "otočený text": f"BT {F} 0 1 -1 0 300 100 Tm (aaa ) Tj (bbb) Tj /helv 20 Tf ( ccc) Tj ET",
    "písmo nastavené před textem": f"q {F} BT 50 700 Td (aaa ) Tj (bbb) Tj q /helv 20 Tf (ccc) Tj Q ( ccc) Tj ET Q"}


def _spread(page) -> list[tuple]:
    """Písmena mimo smazané slovo: (znak, x, y)."""
    return [(chr(c[0]), c[2][0], c[2][1]) for s in page.get_texttrace() for c in s["chars"] if chr(c[0]) not in "b "]


def _same_places(a, b) -> bool:
    return len(a) == len(b) and all(p[0] == q[0] and abs(p[1] - q[1]) < 0.02 and abs(p[2] - q[2]) < 0.02 for p, q in zip(a, b))


def _form(path, content: bytes):
    """Totéž zapsané do vnořené části strany (tak ukládá text třeba tisk do PDF nebo hlavička)."""
    d = pymupdf.open(_doc(path, content))
    page = d[0]
    x = d.get_new_xref()
    d.update_object(x, f"<</Type/XObject/Subtype/Form/BBox[0 0 595 842]/Resources {d.xref_get_key(page.xref, 'Resources')[1]}>>")
    d.update_stream(x, content, new=True)
    d.xref_set_key(page.xref, "Resources", f"<</XObject<</Fm0 {x} 0 R>>>>")
    d.update_stream(page.get_contents()[0], b"q 1 0 0 1 0 0 cm /Fm0 Do Q")
    d.saveIncr()
    return path


@pytest.mark.parametrize("inside", [False, True], ids=["strana", "vnořená část"])
@pytest.mark.parametrize("name", ROWS)
def test_removed_word_leaves_the_rest_in_place(work, name, inside):
    v = VDoc.open((_form if inside else _doc)(str(work / "radek.pdf"), ROWS[name].encode()))
    page = v.load(0)
    before = _spread(page)
    assert len(before) > 3
    annots.redact_mark(v, 0, [r for r in page.search_for("bbb")])
    out = str(work / "zacerneno.pdf")
    v.save_as(out)
    after = pymupdf.open(out)[0]
    assert "b" not in after.get_text()
    assert _same_places(_spread(after), before)


@pytest.mark.parametrize("name", ROWS)
def test_prepared_content_looks_the_same(work, name):
    d = pymupdf.open(_doc(str(work / "radek.pdf"), ROWS[name].encode()))
    before = _spread(d[0])
    assert leading.mend(d[0]) and not leading.mend(d[0]), "podruhé už není co přepisovat"
    assert _same_places(_spread(d[0]), before)


def test_font_with_own_codes_is_left_as_it_is():
    """Šířky textu se nedají zjistit, tak se obsah nesmí přepsat podle odhadu."""
    d = pymupdf.open()
    page = d.new_page()
    page.insert_text((50, 50), "aaa")
    x = page.get_fonts()[0][0]
    widths = leading.Widths(d, {b"helv": x})
    assert widths(b"helv", b"aa a")[1:] == (4, 1) and widths(b"jine", b"aaa") is None
    d.update_object(x, "<</Type/Font/Subtype/Type0/BaseFont/A/Encoding/UniJIS-UTF16-H/DescendantFonts[]>>")
    assert leading.Widths(d, {b"helv": x})(b"helv", b"aaaa") is None
    row = ROWS["větší písmo za slovem"].encode()
    assert leading.explicit(row, leading.Widths(d, {b"helv": x})) is row and leading.explicit(row) is row
