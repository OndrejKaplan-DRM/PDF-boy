"""Rozdíly textu dvou dokumentů: rozhoduje text, ne to, jak je zalomený do řádků a stran (D-093)."""
import random
import time

import pytest

from pdfboy.core.textdiff import Aligned, Side, compare

HEIGHT = 842.0


def side(pages) -> Side:
    """Dokument ze stran; strana je seznam řádků, řádek (text) nebo (text, y)."""
    s = Side()
    for lines in pages:
        words = []
        for n, line in enumerate(lines):
            text, y = line if isinstance(line, tuple) else (line, 120 + 14 * n)
            x = 60
            for k, w in enumerate(text.split()):
                words.append((x, y, x + 6 * len(w), y + 12, w, 0, n, k))
                x += 6 * len(w) + 4
        s.add(words, HEIGHT)
    return s.finish()


def wrapped(words, width, rows=40):
    """Slova zalomená po `width` do řádků a po `rows` řádcích do stran."""
    lines = [" ".join(words[k:k + width]) for k in range(0, len(words), width)]
    return [lines[k:k + rows] for k in range(0, len(lines), rows)] or [[]]


def text(n, seed=1):
    rnd = random.Random(seed)
    stock = ["smlouva", "strana", "nájemce", "platí", "podle", "článku", "odstavce", "lhůta", "do", "a", "v", "na", "se", "za"]
    return [rnd.choice(stock) if k % 5 else f"slovo{rnd.randrange(10 ** 6)}" for k in range(n)]


def test_same_text_wrapped_differently_has_no_changes():
    words = text(1500)
    result = compare(side(wrapped(words, 11)), side(wrapped(words, 8, 55)))
    assert result.changes == [] and result.pairs[0][0] == result.pairs[0][2] == 0


def test_inserted_paragraph_is_one_change_even_when_pages_shift():
    words, new = text(2000), "nový odstavec vložený doprostřed dokumentu má přesně devět slov".split()
    result = compare(side(wrapped(words, 10)), side(wrapped(words[:700] + new + words[700:], 10)))
    (c,) = result.changes
    assert (c.kind, c.old_text, c.new_text) == ("přidáno", "", " ".join(new)) and not c.old
    assert {p for p, _box in c.new} == {1}                          # slovo 700 leží na druhé straně
    assert c.at[0][0] == 1 and result.pairs[-1][0] == 4 and result.pairs[-1][2] == 5       # poslední řádek se posunul o stranu


def test_changed_number_and_removed_word():
    a = "Cena díla činí 125 000 Kč bez DPH a je splatná do 14 dnů od předání celého díla"
    b = "Cena díla činí 128 000 Kč bez DPH a je splatná do 30 dnů od předání díla"
    changes = compare(side([[a]]), side([[b]])).changes
    assert [(c.kind, c.old_text, c.new_text) for c in changes] == [
        ("změněno", "125", "128"), ("změněno", "14", "30"), ("vypuštěno", "celého", "")]
    assert all(len(c.old) == 1 for c in changes) and changes[2].at[1][0] == 0


def test_header_on_every_page_counts_once_and_page_numbers_do_not():
    body = wrapped(text(1200), 10, 20)
    old = [[("Smlouva č. 15 verze první", 30), *[(ln, 120 + 14 * k) for k, ln in enumerate(p)], (f"Strana {i + 1}", 810)] for i, p in enumerate(body)]
    new = [[("Smlouva č. 15 verze druhá", 30), *p[1:-1], (f"Strana {i + 41}", 810)] for i, p in enumerate(old)]
    (c,) = compare(side(old), side(new)).changes
    assert c.running and (c.kind, c.old_text, c.new_text) == ("změněno", "první", "druhá") and len(c.new) == len(body)


@pytest.mark.parametrize("a, b", [
    (["předloží objed-", "natel do konce"], ["předloží objednatel", "do konce"]),          # rozdělené slovo na konci řádku
    (["dávka 10 mg denně"], ["dávka 10mg denně"]),                                      # jinak rozsekané na slova
    (["„uvozovky“ – pomlčka"], ['"uvozovky" - pomlčka']),                               # typografie
])
def test_the_same_text_written_differently(a, b):
    assert compare(side([a]), side([b])).changes == []


def test_rewritten_sentence_stays_together():
    a = "úvod zhotovitel předá dílo objednateli nejpozději do konce roku na svém pracovišti závěr"
    b = "úvod objednatel si převezme dílo v sídle zhotovitele kdykoli během příštího pololetí závěr"
    changes = compare(side([[a]]), side([[b]])).changes
    assert len(changes) == 1 and changes[0].kind == "změněno"


def test_case_and_diacritics_are_a_change():
    assert [c.new_text for c in compare(side([["Účet platí"]]), side([["účet platí"]])).changes] == ["účet"]
    assert [c.new_text for c in compare(side([["radek dane"]]), side([["rádek dane"]])).changes] == ["rádek"]


def test_page_without_text():
    result = compare(side([[], []]), side([["jediný řádek"]]))
    assert [c.kind for c in result.changes] == ["přidáno"] and result.pairs == []
    assert compare(side([[]]), side([[]])).changes == []


def test_long_document_is_compared_quickly():
    words = text(90_000)
    changed = list(words)
    for k in range(300, len(changed), 900):
        changed[k] = "úplně_jiné_slovo"
    a, b = side(wrapped(words, 12)), side(wrapped(changed, 12))
    t = time.perf_counter()
    result = compare(a, b)
    took = time.perf_counter() - t
    assert len(result.changes) == len(range(300, len(changed), 900)) and took < 6, took


def test_the_same_place_is_found_in_both_documents():
    """Vložené tři strany: místo za nimi se najde o tři strany dál, uvnitř nich zůstane druhý dokument stát."""
    pairs = [(p, y, p + (3 if p >= 2 else 0), y) for p in range(5) for y in range(50, 800, 50)]
    al = Aligned(pairs, [842] * 5, [842] * 8)
    assert al.there(1.5) == pytest.approx(1.5) and al.there(3.25) == pytest.approx(6.25)
    assert al.there(6.25, back=True) == pytest.approx(3.25)
    assert 1.9 < al.there(3.5, back=True) < 2.1                    # uprostřed vložených stran
    assert al.there(-0.2) == pytest.approx(-0.2) and al.there(5.4) == pytest.approx(8.4)
    steps = [al.there(k / 200) for k in range(1000)]
    assert steps == sorted(steps)                                  # posun dolů nikdy neskočí zpátky


def test_two_columns_do_not_confuse_the_place():
    pairs = [(0, y, 0, y + 10) for y in range(50, 800, 15)] * 2    # levý a pravý sloupec ve stejných výškách
    al = Aligned(pairs, [842], [842])
    assert al.there(0.5) == pytest.approx(0.5 + 10 / 842, abs=1e-6)
    assert Aligned().there(3.3) == 3.3


def test_how_much_the_documents_have_in_common():
    words = [f"slovo{n}" for n in range(400)]
    assert compare(side(wrapped(words, 10)), side(wrapped(words, 7))).common == 1
    assert compare(side(wrapped(words, 10)), side(wrapped([f"jine{n}" for n in range(300)], 7))).common == 0


def table(rows, start=0, per_page=50):
    """Tabulka přes víc stran bez záhlaví: řádky se liší jen čísly."""
    lines = [f"položka {k} cena {k * 7919 % 9973} Kč" for k in range(start, start + rows)]
    return [[(ln, 40 + 15 * n) for n, ln in enumerate(lines[k:k + per_page])] for k in range(0, rows, per_page)]


def test_numbers_of_a_table_across_pages_are_never_skipped():
    """Řádky tabulky u kraje strany vypadají jako záhlaví, které se liší jen číslem strany. Změněná cena se nesmí ztratit."""
    old = table(200)
    for page, row in ((0, 0), (1, 0), (2, 1), (2, 49), (3, 48)):
        new = [list(p) for p in old]
        text, y = new[page][row]
        new[page][row] = (text.replace("cena ", "cena 1"), y)
        (c,) = compare(side(old), side(new)).changes
        assert (c.kind, c.new[0][0], c.new_text) == ("změněno", page, text.replace("cena ", "cena 1").split()[3]) and not c.running
    assert compare(side(old), side(table(200, per_page=46))).changes == []


def test_page_numbers_in_all_their_forms_are_not_a_change():
    body = text(1600)

    def doc(per, head, foot):
        pages = wrapped(body, 10, per)
        return side([[(head.format(i + 1, len(pages)), 30), *[(ln, 120 + 11 * k) for k, ln in enumerate(p)],
                      (foot.format(i + 1, len(pages)), 810)] for i, p in enumerate(pages)])
    for head, foot in (("Protokol 7 verze 2", "Strana {} z {}"), ("Protokol 7 {}/{}", "- {} -"), ("{}", "list č. {} ze {}")):
        assert compare(doc(40, head, foot), doc(32, head, foot)).changes == [], (head, foot)
    (c,) = compare(doc(40, "Protokol verze 5", "Strana {} z {}"), doc(32, "Protokol verze 6", "Strana {} z {}")).changes
    assert c.running and (c.old_text, c.new_text) == ("5", "6")    # číslo verze, i když je shodou okolností stejné jako počet stran


def test_heading_of_the_chapter_at_the_top_of_its_pages():
    """Záhlaví s názvem kapitoly se po stranách mění; po jiném zalomení textu nesmí vyjít jako vypuštěné a přidané."""
    body = text(3000)

    def doc(per, names):
        pages = wrapped(body, 10, per)
        return side([[(names[min(2, 3 * i // len(pages))], 30), *[(ln, 120 + 11 * k) for k, ln in enumerate(p)]] for i, p in enumerate(pages)])
    names = ["Úvodní ustanovení", "Práva a povinnosti", "Závěrečná ustanovení"]
    assert compare(doc(40, names), doc(33, names)).changes == []
    (c,) = compare(doc(40, names), doc(33, [names[0], "Práva a závazky", names[2]])).changes
    assert c.running and (c.old_text, c.new_text) == ("povinnosti", "závazky")


def test_heading_missing_on_one_page_is_a_change():
    pages = [[("Důvěrné", 30), *[(ln, 120 + 14 * k) for k, ln in enumerate(p)]] for p in wrapped(text(1200), 10, 20)]
    new = [p if i != 3 else p[1:] for i, p in enumerate(pages)]
    (c,) = compare(side(pages), side(new)).changes
    assert (c.kind, c.old_text, c.at[0][0], c.running) == ("vypuštěno", "Důvěrné", 3, False)
    (c,) = compare(side(new), side(pages)).changes
    assert (c.kind, c.new_text, c.new[0][0]) == ("přidáno", "Důvěrné", 3)


def test_heading_of_a_single_page_document_is_recognized_by_the_other_one():
    words = text(400)
    old = [[("Smlouva č. 15", 30), *[(ln, 120 + 11 * k) for k, ln in enumerate(p)], (f"{i + 1}", 810)] for i, p in enumerate(wrapped(words, 10, 60))]
    new = [[("Smlouva č. 15", 30), *[(ln, 120 + 11 * k) for k, ln in enumerate(p)], (f"{i + 1}", 810)] for i, p in enumerate(wrapped(words, 10, 25))]
    assert (len(old), len(new)) == (1, 2) and compare(side(old), side(new)).changes == [] == compare(side(new), side(old)).changes


def test_moved_paragraph_is_one_change():
    words, part = text(2000), "tento odstavec se přestěhoval na jiné místo dokumentu".split()
    old, new = words[:300] + part + words[300:], words[:1500] + part + words[1500:]
    (c,) = compare(side(wrapped(old, 10)), side(wrapped(new, 10))).changes
    assert c.kind == "přesunuto" and c.old_text == c.new_text == " ".join(part)
    assert (c.at[0][0], c.at[1][0]) == (c.old[0][0], c.new[0][0]) == (0, 3)
    short = compare(side(wrapped([*words[:300], "ano", *words[300:]], 10)), side(wrapped([*words[:1500], "ano", *words[1500:]], 10))).changes
    assert [c.kind for c in short] == ["vypuštěno", "přidáno"]      # krátké slovo se jinde objeví i náhodou


def test_word_divided_between_two_pages():
    a = [[("zhotovitel předá dílo objed-", 700)], [("nateli do konce roku", 120)]]
    result = compare(side(a), side([["zhotovitel předá dílo objednateli do konce roku"]]))
    assert result.changes == []
    (c,) = compare(side(a), side([["zhotovitel předá dílo investorovi do konce roku"]])).changes
    assert c.old_text == "objednateli" and [p for p, _box in c.old] == [0, 1]      # vyznačí se na obou stranách


def test_inserted_paragraph_starts_where_the_paragraph_starts():
    """Odstavce smluv začínají stejnými slovy. Vložený odstavec se má vyznačit celý, ne od třetího slova do třetího slova dalšího."""
    old = ["5. Smluvní strany se dohodly na ceně.", "Smluvní strany se dohodly na lhůtě deseti dnů.", "Smluvní strany se zavazují mlčet."]
    more = "Smluvní strany se dohodly na pokutě."
    for at in (1, 2, 3):
        new = [*old[:at], more, *old[at:]]
        (c,) = compare(side([old]), side([new])).changes
        assert (c.kind, c.new_text) == ("přidáno", more), at
        (c,) = compare(side([new]), side([old])).changes
        assert (c.kind, c.old_text) == ("vypuštěno", more), at


def test_missing_page_among_similar_pages_is_marked_as_that_page():
    pages = [["Vysvětlivky k vyplnění: pište čitelně hůlkovým písmem."] * 6 + [f"KÓD{n}"] for n in range(6)]
    result = compare(side(pages), side(pages[:3] + pages[4:]))
    (c,) = result.changes
    assert c.kind == "vypuštěno" and {p for p, _box in c.old} == {3} and c.old_text.endswith("KÓD3")
    assert all((p, q) in ((0, 0), (1, 1), (2, 2), (4, 3), (5, 4)) for p, _y, q, _z in result.pairs)
