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
    ("jan.hornicek@example.cz", "(jan.hornicek@example.cz)"), ("12 500", "12500 Kč"), ("8001011234", "DIČ CZ8001011234"), ("12345678", "IČ12345678"),
    ("Dvorková-Zlatná", "Dvorkové-Zlatné"), ("Eva O'Pihovatá", "Evy O’Pihovaté"), ("CZ65 0800 0000 1920 0014 5399", "CZ6508000000192000145399")])
def test_the_same_person_is_found_in_every_case(hidden, other):
    assert leftover.mentions([hidden], other)


@pytest.mark.parametrize("other", [
    "MUDr.Pihovatý", "MUDr.Jan Pihovatý,CSc.", "J.Pihovatý", "J.P.Pihovatý", "Pihovatý,Ph.D.", "Dvorek/Pihovatý", "Pihovatý-Dvorek", "Dvorek–Pihovatý",
    "Pihovatý:", "Pihovatý2", "Smlouva_Pihovatý.docx", "smlouva_pihovaty_2024.pdf", "Microsoft Word - Pihovatý.docx", "D:\\Smlouvy\\pihovaty\\Dodatek",
    "facebook.com/jan.pihovaty", "linkedin.com/in/janpihovaty"])
def test_name_glued_to_something_else_is_found(other):
    """Mezera za titulem nebo čárkou v českých textech často chybí a název dokumentu bývá jméno souboru."""
    assert leftover.mentions(["Jan Pihovatý", "Pihovatý"], other)


@pytest.mark.parametrize("text, wanted", [
    ("MUDr.Pihovatý a Dvorek", "MUDr.█████ a Dvorek"), ("Dvorek/Pihovatý/Dvorek", "Dvorek/█████/Dvorek"), ("Pihovatý+Pihovatá: Jan Pihovatý.", "█████+█████: █████."),
    ("smlouva_pihovaty.pdf", "█████"), ("bez jména", "bez jména")])
def test_only_the_name_is_blocked(text, wanted):
    assert leftover._blocked([leftover.Secret("Jan Pihovatý"), leftover.Secret("Pihovatý")], text) == wanted


@pytest.mark.parametrize("hidden, other", [
    ("Novák", "Nový"), ("Novák", "Nováček"), ("Malý", "Malík"), ("Urban", "Urbanec"), ("Horák", "horák"), ("Kovář", "Kovárna"), ("Jan Novák", "Jan Nový"),
    ("12 500", "112 500"), ("12345", "9123456")])
def test_other_people_and_numbers_are_left_alone(hidden, other):
    assert not leftover.mentions([hidden], other)


@pytest.mark.parametrize("line, wanted", [
    ("Jméno: Ing. Jan Horníček, Ph.D.", ["Jan Horníček", "Horníček"]), ("J. Horníček", ["Horníček"]), ("Horníčková Kateřina", ["Horníčková Kateřina", "Horníčková"]),
    ("Jméno a příjmení:", []), ("Telefon", []), ("strany se dohodly, že cena je 5 000 Kč", []), ("Strany se dohodly na dodání do konce roku", []),
    ("tel. +420 777 000 111", ["+420 777 000 111"]), ("MUDr.Pihovatý", ["Pihovatý"]), ("Ing. Jan Pihovatý,CSc.", ["Jan Pihovatý", "Pihovatý"]),
    ("J.Pihovatý", ["Pihovatý"]), ("prof. MUDr. Pihovatý, DrSc.", ["Pihovatý"]), ("Jméno:Jan Pihovatý", ["Jan Pihovatý", "Pihovatý"]),
    ("Eva O'Pihovatá", ["Eva O'Pihovatá", "O'Pihovatá"]), ("RČ:800101/1234", ["800101/1234"]), ("IČO:12345678,", ["12345678"]), ("CZ8001011234", ["8001011234"]), ("tel.777 000 111", ["777 000 111"]),
    ("CZ65 0800 0000 1920 0014 5399", ["CZ65 0800 0000 1920 0014 5399"]), ("č.5", [])])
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


def _lines(path: str, *pages, turn: int = 0) -> str:
    d = pymupdf.open()
    for lines in pages:
        p = d.new_page()
        for n, line in enumerate(lines):
            p.insert_text((72, 100 + 30 * n), line, fontname="hebo", encoding=pymupdf.TEXT_ENCODING_LATIN)
        p.set_rotation(turn)
    d.save(path)
    d.close()
    return path


def _left(page, bars) -> str:
    """Písmena, která značky nezakrývají, i kousky slov."""
    raw = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_WORDS)
    chars = [ch for b in raw["blocks"] for ln in b["lines"] for s in ln["spans"] for ch in s["chars"]]
    return "".join(ch["c"] for ch in chars if not any((pymupdf.Rect(ch["bbox"]).tl + pymupdf.Rect(ch["bbox"]).br) / 2 in b for b in bars))


@pytest.mark.parametrize("turn", [0, 90])
def test_bar_covers_only_the_name_in_a_glued_word(tmp_path, turn):
    v = VDoc.open(_lines(str(tmp_path / "a.pdf"), ["Lékař: MUDr.Jan Pihovatý,CSc."],
                         ["strany Dvorek/Pihovatý/Zlatný", "podepsán J.Pihovatý, také Piho-", "vatý a Zlatný"], turn=turn))
    _mark(v, 0, "Jan Pihovatý")
    assert leftover.secrets(v) == ["Jan Pihovatý", "Pihovatý"]                       # titul a čárka k údaji nepatří
    got = leftover.find(v)
    assert got.places == 3 and "strany Dvorek//Zlatný" in _left(v.load(1), got.marks[1])
    assert "podepsán J., také  a Zlatný" in _left(v.load(1), got.marks[1])            # i jméno rozdělené na konci řádku
    annots.redact_many(v, got.marks)
    assert not leftover.find(v)                                                      # všechno je zakryté, i když jen kus slova
    v.close()


def test_names_without_a_space_between_them():
    """Některá PDF mají mezi slovy mezeru nulové šířky: slova na sebe navazují, a přece jsou dvě."""
    words = [(72, 100, 90, 112, "Jan", 0, 0, 0), (90, 100, 130, 112, "Pihovatý", 0, 0, 1), (130, 100, 170, 112, "Zlatný", 0, 0, 2)]
    assert [h for _s, h in leftover._hits([leftover.Secret("Pihovatý")], words)] == [(1, 0, 1, 7)]
    broken = [(72, 100, 90, 112, "Piho", 0, 0, 0), (90, 100, 110, 112, "vatý", 0, 0, 1)]          # rozseknuté slovo
    assert [h for _s, h in leftover._hits([leftover.Secret("Pihovatý")], broken)] == [(0, 0, 1, 3)]


def test_half_of_a_word_under_the_bar(tmp_path):
    """Pruh jen přes druhé jméno ve slově: hledá se to pod ním, sousední ne."""
    v = VDoc.open(_lines(str(tmp_path / "a.pdf"), ["Dvorek/Pihovatý"], ["Dvorek a Pihovatý"]))
    _mark(v, 0, "Pihovatý")
    assert leftover.secrets(v) == ["Pihovatý"]
    assert "Dvorek a" in _left(v.load(1), leftover.find(v).marks[1])
    v.close()


def test_properties_nobody_sees(tmp_path):
    """Vlastnosti, které ukládá Outlook a Acrobat ve Wordu, atributy XMP, přihlašovací jméno v komentáři a záložka ze jména souboru."""
    path, out = _lines(str(tmp_path / "a.pdf"), ["Jan Pihovatý"], ["Bez jména"]), str(tmp_path / "b.pdf")
    d = pymupdf.open(path)
    d.set_metadata({"title": "Microsoft Word - Pihovatý.docx", "author": "jpihovaty", "subject": "Smlouva"})
    info = int(d.xref_get_key(-1, "Info")[1].split()[0])
    for key, value in (("_AuthorEmailDisplayName", "Jan Pihovatý"), ("_AuthorEmail", "jan.pihovaty@example.cz"), ("Company", "Firma")):
        d.xref_set_key(info, key, pymupdf.get_pdf_str(value))
    d.set_xml_metadata('<x xmlns:p="http://example.cz/1"><y p:CaptionWriter="Jan Pihovat&#253;"/></x>')
    d.set_toc([[1, "smlouva-pihovaty", 2]])
    a = d[1].add_text_annot((400, 100), "Doplnit cenu")
    a.set_info(title="pihovatyj")
    a.update()
    d.saveIncr()
    d.close()
    v = VDoc.open(path)
    _mark(v, 0, "Jan Pihovatý")
    texts = leftover.secrets(v)
    got = leftover.find(v, texts)
    assert got.title == ["název", "autor", "_AuthorEmailDisplayName", "_AuthorEmail"] and got.outline == ["smlouva-pihovaty"] and got.notes == [1]
    v.redact_clean = texts
    v.save_as(out)
    v.close()
    assert "pihovat" not in search.fold(_everything(out))
    d = pymupdf.open(out)
    assert d.metadata["subject"] == "Smlouva" and "Firma" in _everything(out) and d[1].first_annot.info["content"] == "Doplnit cenu"
    d.close()


def test_only_the_hidden_copy_in_xmp(tmp_path):
    path = _lines(str(tmp_path / "a.pdf"), ["Jan Pihovatý"])
    d = pymupdf.open(path)
    d.set_xml_metadata('<x xmlns:Pihovaty="http://example.cz/Pihovaty"><y/></x>')
    d.saveIncr()
    d.close()
    v = VDoc.open(path)
    _mark(v, 0, "Jan Pihovatý")
    assert not leftover.find(v)                                    # deklarace jmenného prostoru údaj není
    v.main.doc.set_xml_metadata("<x><y kdo='Jan Pihovatý'/></x>")
    assert leftover.find(v).title == ["skryté vlastnosti"]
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


@pytest.mark.parametrize("hidden, address", [
    ("Jan Pihovatý", "mailto:jan.pihovaty@example.cz"), ("Pihovatý", "jpihovaty@example.cz"), ("Pihovatá", "eva-pihovata2@example.cz"),
    ("Jan Pihovatý", "https://www.example.cz/lide/pihovaty-jan"), ("Jan Horníček", "file:///C:/Smlouvy/Jan%20Horn%C3%AD%C4%8Dek.pdf"),
    ("Pihovatým", "mailto:jpihovaty@example.cz"), ("Pihovatý", "https://www.mudrpihovaty.cz"), ("Jan Pihovatý", "https://example.cz/pihovatyjan"),
    ("Pihovatý", "file:///D:/Smlouvy/pihovatyj/Dodatek.docx"),
    ("Jan.Hornicek@example.cz", "mailto:jan.hornicek@example.cz?subject=Smlouva"), ("777 000 111", "tel:+420777000111"),
    ("+420 777 000 111", "tel:777-000-111"), ("800101/1234", "https://example.cz/karta/8001011234"), ("12 500", "https://example.cz/?cena=12500")])
def test_address_with_the_data_is_recognised(hidden, address):
    assert leftover.Secret(hidden).inside(address)


@pytest.mark.parametrize("hidden, address", [
    ("Jan Pihovatý", "mailto:info@example.cz"), ("Jan Pihovatý", "jana.dvorska@example.cz"), ("Dvorek", "https://www.example.cz/dvorana"),
    ("Malý", "malysek@example.cz"), ("Novák", "https://example.cz/novacek"), ("Horák", "horacek@example.cz"),
    ("12 500", "https://example.cz/clanek/4512500"), ("777 000 111", "tel:+420777000112"),
    ("jan.hornicek@example.cz", "mailto:hornicek@example.cz")])
def test_other_addresses_are_left_alone(hidden, address):
    assert not leftover.Secret(hidden).inside(address)


def _mailed(path: str, how: str, turn: int = 0) -> str:
    """Tři strany s textem „ozvete se nám“; na druhé a třetí pod ním vede odkaz na e-mail člověka z první, na třetí je e-mail i vidět."""
    d = pymupdf.open()
    for text in ("Kontakt: Jan Pihovatý", "Ozvete se nám", "Ozvete se nám na j.pihovaty@example.cz, nebo volejte."):
        d.new_page().insert_text((72, 100), text, fontname="hebo", encoding=pymupdf.TEXT_ENCODING_LATIN)
    spots = [f"<</Type/Annot/Subtype/Link/Rect[72 737 130 757]/Border[0 0 0]/Contents(Napsat: {what})/A<</S/URI/URI({uri})>>>>"
             for uri, what in (("mailto:jan.pihovaty@example.cz", "Jan Pihovat\\341"), ("https://www.example.cz", "web"))]
    for n in (1, 2):
        if how == "přímo":                                         # odkazy zapsané rovnou v seznamu strany, bez vlastního objektu
            d.xref_set_key(d[n].xref, "Annots", "[" + "".join(spots) + "]")
        elif n == 1 or how == "zvlášť":
            xs = [d.get_new_xref() for _ in spots]
            for x, spot in zip(xs, spots):
                d.update_object(x, spot)
        if how != "přímo":                                         # „společně“: obě strany ukazují na tytéž objekty
            d.xref_set_key(d[n].xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xs) + "]")
    if how != "přímo":                                             # přístupné PDF: na odkaz vede i strom značek
        leaf, root = d.get_new_xref(), d.get_new_xref()
        d.update_object(leaf, f"<</Type/StructElem/S/Link/P {root} 0 R/K<</Type/OBJR/Obj {xs[0]} 0 R/Pg {d[2].xref} 0 R>>>>")
        d.update_object(root, f"<</Type/StructTreeRoot/K[{leaf} 0 R]>>")
        d.xref_set_key(d.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    for p in d:
        p.set_rotation(turn)
    d.save(path)
    d.close()
    return path


@pytest.mark.parametrize("turn", [0, 90])
@pytest.mark.parametrize("how", ["zvlášť", "společně", "přímo"])
def test_hidden_address_of_a_link(tmp_path, how, turn):
    """„Ozvete se nám“ s odkazem na mailto:jan.pihovaty@… – adresa na straně vidět není a začernění jména se jí netýkalo."""
    out = str(tmp_path / "b.pdf")
    v = VDoc.open(_mailed(str(tmp_path / "a.pdf"), how, turn))
    _mark(v, 0, "Jan Pihovatý")
    texts = leftover.secrets(v)
    got = leftover.find(v, texts)
    assert got and got.links == [1, 2] and not got.notes and not got.outline
    assert list(got.marks) == [2] and got.places == 1              # e-mail psaný na straně se začerní jako každé jiné slovo
    annots.redact_many(v, got.marks)
    v.redact_clean = texts
    v.save_as(out)
    v.close()
    left = _everything(out).lower()
    assert "pihovat" not in left and left.count("ozvete se nám") == 2 and "nebo volejte" in left
    d = pymupdf.open(out)
    assert [[ln["uri"] for ln in p.get_links()] for p in d] == [[], ["https://www.example.cz"], ["https://www.example.cz"]]
    d.close()


def test_link_under_the_bar_is_not_reported(tmp_path):
    """Odkaz pod pruhem zmizí s ním, není co hlásit."""
    v = VDoc.open(_mailed(str(tmp_path / "a.pdf"), "zvlášť", 90))
    _mark(v, 0, "Jan Pihovatý")
    _mark(v, 1, "Ozvete se nám")
    assert leftover.find(v).links == [2]
    v.close()


def test_stopped_search_says_how_far_it_got(tmp_path):
    """Dlouhý dokument se prohledává celý; ukončit to jde a výsledek pak ví, že je neúplný."""
    v = VDoc.open(_contract(str(tmp_path / "a.pdf")))
    _mark(v, 0, "Marek Dvorek")
    told = []
    got = leftover.find(v, step=lambda k, n: told.append((k, n)) or True)
    assert got.done and got.searched == 3 and told[0] == (0, 4) and got.marks
    got = leftover.find(v, step=lambda k, n: k < 1)
    assert not got.done and got.searched == 1 and not got.marks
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


def test_window_removes_the_link_too(win, app, tmp_path, monkeypatch):
    said, out = _choices(monkeypatch, "Smazat i tam", "Uložit jen"), str(tmp_path / "ven.pdf")
    for n, name in enumerate(("a.pdf", "b.pdf")):                  # podruhé s jiným souborem a s ponecháním odkazů
        win.open_path(_mailed(str(tmp_path / name), "zvlášť"))
        tab = win.tab()
        _mark(tab.vdoc, 0, "Jan Pihovatý")
        _mark(tab.vdoc, 2, "j.pihovaty@example.cz")
        assert ops._write(win, tab, out)
        assert "adresa, na kterou vede odkaz: strany 2 a 3" in said[n]
        assert ("mailto:" in _everything(out)) == bool(n)


def test_cancel_and_nothing_elsewhere(win, app, tmp_path, monkeypatch):
    said = _choices(monkeypatch, None)
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    tab, out = win.tab(), str(tmp_path / "ven.pdf")
    _mark(tab.vdoc, 0, "Marek Dvorek")
    assert not ops._write(win, tab, out) and not os.path.exists(out) and tab.vdoc.redact_pending == 1
    tab.vdoc.undo()
    _mark(tab.vdoc, 0, "1 250")                                                      # tohle číslo jinde není
    assert ops._write(win, tab, out) and "jinde" not in said[1] and "Pokračovat?" in said[1]


def test_unfinished_search_is_never_silent(win, app, tmp_path, monkeypatch):
    """Do 0.19.0 se po dvou vteřinách přestalo hledat, a když se do té doby nic nenašlo, program to neřekl."""
    stop = {"at": 1}

    class Halted:
        def __init__(self, *a, **k):
            pass

        def step(self, k, n):
            return k < stop["at"]

        def close(self):
            pass
    monkeypatch.setattr(dialogs, "Progress", Halted)
    said = _choices(monkeypatch, "Začernit i tam", "Začernit i tam")
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    tab, out = win.tab(), str(tmp_path / "ven.pdf")
    _mark(tab.vdoc, 0, "800101/1234")                              # je i na třetí straně, kam se hledání nedostalo
    assert ops._write(win, tab, out) and "nedoběhlo (prohledáno prvních 1 z 3 stran)" in said[0]
    win.open_path(_contract(str(tmp_path / "druha.pdf")))
    tab, stop["at"] = win.tab(), 2
    _mark(tab.vdoc, 0, "Marek Dvorek")
    assert not ops._write(win, tab, out) and "(prohledáno prvních 2 z 3 stran)" in said[1] and tab.vdoc.redact_pending == 1
    stop["at"] = 9
    assert ops._write(win, tab, out) and "prohledáno" not in said[2] and "Dvork" not in _everything(out)


def test_broken_bookmarks_do_not_stop_the_save(win, app, tmp_path, monkeypatch):
    said = _choices(monkeypatch)
    win.open_path(_contract(str(tmp_path / "smlouva.pdf")))
    tab = win.tab()
    _mark(tab.vdoc, 0, "Marek Dvorek")

    def broken(*a, **k):
        raise RuntimeError("vadný strom")
    monkeypatch.setattr(leftover, "find", broken)
    assert ops._write(win, tab, str(tmp_path / "ven.pdf")) and "Nepodařilo se zjistit" in said[0]
