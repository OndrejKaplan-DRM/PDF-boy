"""Slovník z jazykových dat Tesseractu (core/ocr_lex.py, D-044)."""
import pytest

from pdfboy.core import ocr, ocr_lex

needs_data = pytest.mark.skipif(not ocr.languages(), reason="chybí jazyková data OCR (packaging/get_tessdata.py)")


@needs_data
def test_czech_word_list_is_read_from_the_language_data():
    lex = ocr_lex.words("ces", ocr.tessdata_dir())
    assert lex is not None and len(lex) > 250_000                  # 290 431 tvarů (shoda s dawg2wordlist)
    for w in ("Potvrzení", "rozsahu", "srážky", "výpočtu", "ZÁKLAD", "příjem"):
        assert ocr_lex.known(w, lex), w
    assert not ocr_lex.known("Purvrzeni", lex)


@needs_data
def test_garbled_reading_is_told_from_rare_but_real_words():
    lex, main = ocr_lex.words("ces+eng", ocr.tessdata_dir()), ocr_lex.words("ces", ocr.tessdata_dir())
    for w in ("vcrcjuus:", "savcicmuy", "přůem", "Výpo&t", "CXLU"):
        assert ocr_lex.garbled(w, lex, main), w                    # trojice písmen, které čeština nezná
    for w in ("nekardiální", "vertebrogenní.", "Koudelák", "MultiSport", "Izolačka", "oběhově", "den", "Page", "µmol/l", "mIU/l",
              "žluťoučký", "úpěl"):
        assert not ocr_lex.garbled(w, lex, main), w                # odborná slova, jména a anglická slova bez poplachu


@needs_data
def test_word_without_diacritics_gets_the_czech_form_as_the_other_reading():
    main = ocr_lex.words("ces", ocr.tessdata_dir())
    assert ocr_lex.accented("snizeno.", main) == ["sníženo."]
    assert ocr_lex.accented("Draslik", main) == ["Draslík"]
    assert set(ocr_lex.accented("oznaceny", main)) == {"označeny", "označený"}
    for w in ("Draslík", "oběhově", "pacient", "Koudelák", "kreatinin", "12,5", "Ve"):
        assert ocr_lex.accented(w, main) == [], w                  # správně, neznámé bez protějšku, číslo, krátké


def test_capital_letter_inside_a_word_is_suspicious():
    assert ocr.suspicious("verteLrogenni.")
    for w in ("MultiSport", "PowerPoint", "kHz", "pH", "iPhone", "Vertebrogenní", "lékaře", "šetřící,", "ložiskových"):
        assert not ocr.suspicious(w), w


def test_missing_data_gives_no_lexicon(tmp_path):
    assert ocr_lex.words("ces", str(tmp_path)) is None
