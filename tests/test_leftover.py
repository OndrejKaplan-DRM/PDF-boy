"""Začerněný údaj, který v dokumentu zůstává jinde: další strany, název, záložky, komentáře (D-102). Všechna jména jsou vymyšlená."""
import os

import pymupdf
import pytest

from pdfboy.core import annots, leftover, search
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops


def _contract(path: str, turn: int = 0) -> str:
    """Smlouva o třech stranách: jméno je na první straně, skloňované na třetí, v názvu, v záložce, v komentáři i v jeho autorovi."""
    d = pymupdf.open()
    for lines in (["Smlouva o dílo", "Objednatel: Marek Dvorek", "Rodné číslo: 800101/1234", "Cena 1 250 Kč"],
                  ["Předmět smlouvy", "Dvorek u lesa je pěkný."],
                  ["Podpisy", "Předáno Marku Dvorkovi, r. č. 8001011234.", "Svědek: Jan Dvorský"]):
        p = d.new_page()
        for n, line in enumerate(lines):
            p.insert_text((72, 100 + 30 * n), line, fontname="hebo", encoding=pymupdf.TEXT_ENCODING_LATIN)
    d[2].set_rotation(turn)
    a = d[1].add_text_annot((400, 100), "Zavolat panu Dvorkovi")
    a.set_info(title="Marek Dvorek")
    a.update()
    b = d[1].add_text_annot((400, 300), "Doplnit cenu")
    b.set_info(title="Eva")
    b.update()
    d.set_metadata({"title": "Smlouva Dvorek", "author": "Kancelář", "keywords": "dílo"})
    d.set_xml_metadata('<x:xmpmeta xmlns:x="adobe:ns:meta/"><t>Smlouva Dvorek</t></x:xmpmeta>')
    d.set_toc([[1, "Smlouva", 1], [2, "Objednatel Marek Dvorek", 1], [1, "Podpisy", 3]])
    d.save(path)
    d.close()
    return path


def _mark(vdoc, row: int, *texts: str) -> None:
    page = vdoc.load(row)
    annots.redact_many(vdoc, {row: [r for t in texts for boxes in search.find_on_page(page, t, exact=True) for r in boxes]})


def _everything(path: str) -> str:
    """Všechno, co se dá ze souboru přečíst: strany, záložky, vlastnosti, poznámky a rozbalené proudy."""
    d = pymupdf.open(path)
    out = [p.get_text() for p in d] + [t[1] for t in d.get_toc()] + [str(d.metadata), d.get_xml_metadata()]
    out += [str(a.info) for p in d for a in p.annots()]
    out += [d.xref_object(x) for x in range(1, d.xref_length())]
    d.close()
    return "\n".join(out)


# ---------- co se hledá ----------
@pytest.mark.parametrize("hidden, other", [
    ("Dvorek", "Dvorka"), ("Dvorkem", "Dvorkovi"), ("Zlatného", "Zlatným"), ("Zajdoba", "Zajdobou"), ("Pavel Krutec", "Pavla Krutce"),
    ("Pavel Lesní", "Pavla Lesního"), ("Eliška Dlouhá", "Elišce Dlouhé"), ("Eva Pihovatá", "Evy Pihovaté"), ("Dvořáček", "(Dvořáčkem),"),
    ("Jan Horníček", "JANA HORNÍČKA"), ("800101/1234", "8001011234"), ("8001011234", "r. č. 800101 / 1234."), ("+420 777 000 111", "tel. 777000111"),
    ("jan.hornicek@example.cz", "(jan.hornicek@example.cz)"), ("12 500", "12500 Kč")])
def test_the_same_person_is_found_in_every_case(hidden, other):
    assert leftover.mentions([hidden], other)


@pytest.mark.parametrize("hidden, other", [
    ("Novák", "Nový"), ("Novák", "Nováček"), ("Malý", "Malík"), ("Urban", "Urbanec"), ("Horák", "horák"), ("Kovář", "Kovárna"), ("Jan Novák", "Jan Nový"),
    ("12 500", "112 500"), ("12345", "9123456")])
def test_other_people_and_numbers_are_left_alone(hidden, other):
    assert not leftover.mentions([hidden], other)


@pytest.mark.parametrize("line, wanted", [
    ("Jméno: Ing. Jan Horníček, Ph.D.", ["Jan Horníček", "Horníček"]), ("J. Horníček", ["Horníček"]), ("Horníčková Kateřina", ["Horníčková Kateřina", "Horníčková"]),
    ("Jméno a příjmení:", []), ("Telefon", []), ("strany se dohodly, že cena je 5 000 Kč", []), ("Strany se dohodly na dodání do konce roku", []),
    ("tel. +420 777 000 111", ["+420 777 000 111"])])
def test_labels_and_sentences_are_not_personal_data(line, wanted):
    words = line.split()
    assert leftover._numbers(words) + leftover._names(words) == wanted


@pytest.mark.parametrize("turn", [0, 90])
def test_finds_every_other_place(tmp_path, turn):
    v = VDoc.open(_contract(str(tmp_path / "a.pdf"), turn))
    assert not leftover.find(v)                                                      # nic není označené, nic se nehledá
    _mark(v, 0, "Marek Dvorek", "800101/1234")
    got = leftover.find(v)
    assert got.title == ["název"] and got.outline == ["Objednatel Marek Dvorek"] and got.notes == [1]
    assert {r: len(b) for r, b in got.marks.items()} == {1: 1, 2: 2} and got.places == 3 and got.searched == 3
    page = v.load(2)
    under = " ".join(w[4] for w in page.get_text("words") if any(pymupdf.Rect(w[:4]).intersects(b + (1, 1, -1, -1)) for b in got.marks[2]))
    assert "Marku Dvorkovi" in under and "8001011234" in under and "Jan" not in under and "Předáno" not in under
    annots.redact_many(v, got.marks)
    again = leftover.find(v)
    assert not again.marks and again.title and again.outline                         # strany jsou hotové, zbývá, co není vidět
    v.close()


def test_bookmark_that_will_not_be_in_the_file_is_not_reported(tmp_path):
    path = _contract(str(tmp_path / "a.pdf"))
    d = pymupdf.open(path)
    d.set_toc([[1, "Smlouva", 1], [1, "Podpis: Marek Dvorek", 3]])
    d.saveIncr()
    d.close()
    v = VDoc.open(path)
    _mark(v, 0, "Marek Dvorek")
    assert leftover.find(v).outline == ["Podpis: Marek Dvorek"]
    v.delete([2])                                                  # se stranou zmizí i její záložka
    assert leftover.find(v).outline == []
    v.close()


def test_long_document_says_how_far_it_got(tmp_path):
    v = VDoc.open(_contract(str(tmp_path / "a.pdf")))
    _mark(v, 0, "Marek Dvorek")
    assert leftover.find(v, limit=0).searched == 1
    v.close()


# ---------- uložení z okna ----------
def _choices(monkeypatch, *picks):
    """Odpovědi na dialogy podle začátku popisku tlačítka; vrací, co dialogy říkaly."""
    said, left = [], list(picks)

    def choose(title, text, options):
        said.append(text)
        want = left.pop(0)
        return (None if want is None else next(n for n, o in enumerate(options) if o.startswith(want))), False
    monkeypatch.setattr(dialogs, "choice_hook", choose)
    dialogs.confirm_hook = lambda title, text: said.append(text) or True
    return said


def test_redacts_it_everywhere_when_asked(win, app, tmp_path, monkeypatch):
    said = _choices(monkeypatch, "Začernit i tam")
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    _mark(win.tab().vdoc, 0, "Marek Dvorek", "800101/1234")
    out = str(tmp_path / "ven.pdf")
    assert ops._write(win, win.tab(), out)
    assert "strany 2 a 3: 3 místa" in said[0] and "název" in said[0] and "Objednatel Marek" in said[0] and "komentář: strana 2" in said[0]
    left = _everything(out)
    assert not any(t in left for t in ("Dvork", "Dvorek", "Marek", "Marku", "800101"))
    d = pymupdf.open(out)
    assert [t[1:] for t in d.get_toc()] == [["Smlouva", 1], ["Objednatel █████", 1], ["Podpisy", 3]]
    assert d.metadata["title"] == "" and d.metadata["author"] == "Kancelář" and d.metadata["keywords"] == "dílo"
    assert [a.info["content"] for a in d[1].annots()] == ["Zavolat panu █████", "Doplnit cenu"] and "Jan Dvorský" in d[2].get_text()
    d.close()
    assert ops._write(win, win.tab(), str(tmp_path / "ven2.pdf")) and len(said) == 1          # hotovo, příště se už na nic neptá


def test_shows_the_other_places_first(win, app, tmp_path, monkeypatch):
    said = _choices(monkeypatch, "Nejdřív", "Smazat i tam", "Uložit jen")
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    tab, out = win.tab(), str(tmp_path / "ven.pdf")
    _mark(tab.vdoc, 0, "Marek Dvorek", "800101/1234")
    assert not ops._write(win, tab, out) and not os.path.exists(out)                 # nic se neuložilo, jen přibyly značky
    assert tab.vdoc.redact_pending == 5 and tab.view.current == 1 and "přidáno: 3 místa" in win.statusBar().currentMessage()
    tab.vdoc.undo()
    assert tab.vdoc.redact_pending == 2
    tab.vdoc.redo()
    assert ops._write(win, tab, out) and "strany" not in said[1] and "Dvork" not in _everything(out)
    win.open_path(_contract(str(tmp_path / "druha.pdf")))                            # podruhé, s jiným souborem
    _mark(win.tab().vdoc, 0, "Marek Dvorek")
    out = str(tmp_path / "Dvorek podpis.pdf")
    assert ops._write(win, win.tab(), out) and "ve jménu souboru" in said[2]
    left = _everything(out)
    assert "Marku Dvorkovi" in left and "Smlouva Dvorek" in left                     # chtěl jen označené


def test_cancel_and_nothing_elsewhere(win, app, tmp_path, monkeypatch):
    said = _choices(monkeypatch, None)
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    tab, out = win.tab(), str(tmp_path / "ven.pdf")
    _mark(tab.vdoc, 0, "Marek Dvorek")
    assert not ops._write(win, tab, out) and not os.path.exists(out) and tab.vdoc.redact_pending == 1
    tab.vdoc.undo()
    _mark(tab.vdoc, 0, "1 250")                                                      # tohle číslo jinde není
    assert ops._write(win, tab, out) and "jinde" not in said[1] and "Pokračovat?" in said[1]


def test_broken_bookmarks_do_not_stop_the_save(win, app, tmp_path, monkeypatch):
    said = _choices(monkeypatch)
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    tab = win.tab()
    _mark(tab.vdoc, 0, "Marek Dvorek")

    def broken(*a, **k):
        raise RuntimeError("vadný strom")
    monkeypatch.setattr(leftover, "find", broken)
    assert ops._write(win, tab, str(tmp_path / "ven.pdf")) and "Nepodařilo se zjistit" in said[0]
