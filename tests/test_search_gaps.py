"""Číslo se najde, ať je mezera v něm jakákoli: Word a sazba dávají úzkou (U+202F, U+2009), na té PDF slovo nerozdělí."""
import pymupdf
import pytest

from pdfboy.core.search import find_on_page, snippet

GAPS = {"|": "202F", "~": "2009", "^": "2007", "`": "200B"}        # znak v písmu → co znamená
CMAP = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Mezery def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        f"{len(GAPS)} beginbfchar " + " ".join(f"<{ord(c):02X}> <{u}>" for c, u in GAPS.items()) + " endbfchar\nendcmap end end")


@pytest.fixture(scope="module")
def page():
    doc = pymupdf.open()
    pg = doc.new_page()
    for k, gap in enumerate((" ", "\u00a0", "|", "~", "^", "")):
        pg.insert_text((60, 80 + 20 * k), f"Cena 12{gap}000{gap}EUR, celkem 1{gap}250{gap}300,50 EUR", fontsize=11)
    pg.insert_text((60, 220), "Dne 3.|4.|2026 na`pis", fontsize=11)
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, CMAP.encode(), new=True)
    doc.xref_set_key(pg.get_fonts()[0][0], "ToUnicode", f"{x} 0 R")
    with pymupdf.open("pdf", doc.tobytes()) as out:
        yield out[0]


def test_the_page_really_has_narrow_gaps(page):
    words = [w[4] for w in page.get_text("words")]
    assert "12\u202f000\u202fEUR," in words and "1\u2009250\u2009300,50" in words


@pytest.mark.parametrize("needle", ["12 000", "12000", "12\u00a0000", "12\u202f000", "1 250 300,50", "1250300,50", "celkem 1 250", "50 EUR"])
def test_number_is_found_with_any_gap(page, needle):
    assert len(find_on_page(page, needle)) == 6


@pytest.mark.parametrize("needle", ["3. 4. 2026", "3.4.2026", "napis"])
def test_date_and_zero_width_space(page, needle):
    assert len(find_on_page(page, needle)) == 1


@pytest.mark.parametrize("row", [2, 3, 4])
def test_box_covers_just_the_digits(page, row):
    """Začernění „000“ v čísle s úzkou mezerou zakryje nuly, ne celé číslo ani měnu za ním."""
    whole, tail = (find_on_page(page, needle, exact=True)[row][0] for needle in ("12 000", "000"))
    assert whole.x0 + 10 < tail.x0 and abs(tail.x1 - whole.x1) < 0.5


def test_snippet_shows_the_number():
    assert "12 000" in snippet("Cena je 12\u202f000 EUR za kus", "12000")
