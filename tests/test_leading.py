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
