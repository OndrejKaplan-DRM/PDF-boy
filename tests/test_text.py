"""Hledání v proudu znaků a kopírování po odstavcích."""
import pymupdf
import pytest

from pdfboy.core import flow, search, textfix


def _words(*lines, block=0):
    """Řádky textu → slova jako z PyMuPDF (písmeno 6 bodů široké, řádek 12 vysoký, řádkování 14)."""
    out = []
    for n, ln in enumerate(lines):
        x = 50.0
        for k, w in enumerate(ln.split(" ")):
            if w:
                out.append((x, 100 + 14 * n, x + 6 * len(w), 112 + 14 * n, w, block, n, k))
            x += 6 * (len(w) + 1)
    return out


def _found(words, needle, **kw):
    kw.setdefault("accents", True)
    return [" ".join(w[4] for w in words[a:c + 1]) for a, _i, c, _j in search.matches(words, needle, **kw)]


@pytest.mark.parametrize("lines, needle, hits", [
    (["Smlouva o dílo"], "smlouva o dilo", ["Smlouva o dílo"]),
    (["uzavřená smlou-", "va o dílo"], "smlouva", ["smlou- va"]),                        # slovo rozdělené na konci řádku
    (["Rakousko-", "Uhersko"], "Rakousko-Uhersko", ["Rakousko- Uhersko"]),               # spojovník, který tam patří
    (["celkem 1 250,50 Kč"], "1250,50", ["1 250,50"]),
    (["celkem 1250,50 Kč"], "1 250,50", ["1250,50"]),
    (["dne 12. 3. 2026"], "12.3.2026", ["12. 3. 2026"]),
    (["dne 12.3.2026"], "12. 3. 2026", ["12.3.2026"]),
    (["S M L O U V A"], "smlouva", ["S M L O U V A"]),
    (["finanční \ufb01nancování"], "financování", ["\ufb01nancování"]),                  # slitek ﬁ
    (["Pˇríloha"], "příloha", ["Pˇríloha"]),                                             # háček jako zvláštní znak
    (["v zákoně č.\u00a089/2012"], "č. 89/2012", ["č.\u00a089/2012"]),
    (["má leda"], "ale", []),                                                            # přes hranici dvou slov ne
    (["první řádek", "druhý řádek"], "řádek druhý", ["řádek druhý"]),
])
def test_search_finds_what_a_reader_sees(lines, needle, hits):
    assert _found(_words(*lines), needle) == hits


def test_search_options():
    w = _words("Kůň a kun, koně Koně")
    assert _found(w, "kun") == ["Kůň", "kun,"]
    assert _found(w, "kun", accents=False) == ["kun,"]
    assert _found(w, "kůň", accents=False) == ["Kůň"]
    assert _found(w, "Koně", case=True) == ["Koně"]
    assert _found(w, "kon", whole=True) == [] and _found(w, "koně", whole=True) == ["koně", "Koně"]


def test_hit_across_lines_is_one_and_covers_only_the_found_letters():
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((50, 100), "prodavajici se zavazuje dodat zbo-\nzi do deseti dnu", fontsize=12)
    hits = search.find_on_page(p, "dodat zbozi", accents=True)
    assert len(hits) == 1 and len(hits[0]) == 2 and hits[0][0].y1 <= hits[0][1].y0 + 5
    one = search.find_on_page(p, "zavaz", accents=True)[0][0]
    whole = next(w for w in p.get_text("words") if w[4] == "zavazuje")
    assert abs(one.x0 - whole[0]) < 0.5 and one.x1 < whole[2] - 5


def test_word_cut_by_the_pdf_is_whole_again():
    """Výroční zprávy z Wordu mívají „společ nosti“: mezi kusy není žádná mezera, jen je PDF uložilo zvlášť."""
    w = [(50, 100, 86, 114, "společ", 0, 0, 0), (86, 100, 116, 114, "nosti", 0, 0, 1), (119, 100, 131, 114, "ke", 0, 0, 2)]
    assert _found(w, "společnosti ke") == ["společ nosti ke"]
    assert flow.paragraphs(w) == "společnosti ke"


def test_snippet_shows_the_place():
    text = "Úvod dokumentu.\n" + "Vata " * 40 + "\ncena je 1 250,50 Kč včetně daně\n" + "vata " * 40
    assert "1 250,50" in search.snippet(text, "1250,50", 20)


# ---------- kopírování ----------
def test_lines_of_a_paragraph_are_joined():
    w = _words("Prodávající se zavazuje dodat", "kupujícímu zboží uvedené v pří-", "loze této smlouvy.")
    assert flow.paragraphs(w) == "Prodávající se zavazuje dodat kupujícímu zboží uvedené v příloze této smlouvy."


def test_lists_addresses_and_short_lines_keep_their_lines():
    w = _words("1. dodat zboží v dohodnutém množství a čase", "2. předat doklady")
    assert flow.paragraphs(w).splitlines() == ["1. dodat zboží v dohodnutém množství a čase", "2. předat doklady"]
    w = _words("Vymyšlená nemocnice v Dolních Lhotách", "Lesní 1", "100 00 Lhota")
    assert flow.paragraphs(w).splitlines() == ["Vymyšlená nemocnice v Dolních Lhotách", "Lesní 1", "100 00 Lhota"]


def test_paragraph_continues_even_when_the_pdf_has_a_block_per_line():
    a = _words("Tento odstavec má každý řádek uložený zvlášť", "a přesto je to pořád jedna věta.")
    w = [(*x[:5], x[6], 0, x[7]) for x in a]
    assert flow.paragraphs(w) == "Tento odstavec má každý řádek uložený zvlášť a přesto je to pořád jedna věta."


def test_two_paragraphs_stay_two():
    a = _words("První odstavec končí tady.")
    b = [(x[0], x[1] + 40, x[2], x[3] + 40, x[4], 1, 0, x[7]) for x in _words("Druhý odstavec začíná níž.")]
    assert flow.paragraphs(a + b) == "První odstavec končí tady.\n\nDruhý odstavec začíná níž."


def test_words_written_later_are_read_on_their_place():
    """Slovo dopsané do řádku dodatečně (oprava textu) je v souboru až na konci; číst, hledat a kopírovat se má v řádku."""
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((50, 100), "Cena je")
    p.insert_text((160, 100), "Kc bez dane.")
    p.insert_text((50, 130), "Dalsi radek")
    p.insert_text((400, 100), "jiny sloupec")
    p.insert_text((50 + pymupdf.get_text_length("Cena je ", fontsize=11), 100), "1520 az")
    got = " ".join(w[4] for w in textfix.words(p, sort=False))
    assert got == "Cena je 1520 az Kc bez dane. Dalsi radek jiny sloupec"
