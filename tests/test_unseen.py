"""Začerněný údaj tam, kde ho na straně nikdo neuvidí: za ořezem, ve vypnuté vrstvě, ve skrytých polích, popisech a podpisu (D-116).
Všechna jména jsou vymyšlená."""
import unicodedata
from urllib.parse import unquote

import pymupdf
import pytest

from pdfboy.core import annots, docinfo, leftover, search
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops

NAME = pymupdf.get_pdf_str("Jan Pihovatý")
MAIL = "/S/URI/URI(mailto:jan.pihovaty@example.cz)"
BOLD = dict(fontname="hebo", encoding=pymupdf.TEXT_ENCODING_LATIN)


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", unquote(text)) if unicodedata.category(c) != "Mn").casefold()


def _obj(d, text: str) -> int:
    x = d.get_new_xref()
    d.update_object(x, text)
    return x


def _root(d, key: str, value: str) -> None:
    d.xref_set_key(d.pdf_catalog(), key, value)


def _note(d, text: str, row: int = 1) -> int:
    x = _obj(d, text)
    d.xref_set_key(d[row].xref, "Annots", f"[{x} 0 R]")
    return x


def _field(d, text: str, row: int = 1, name: str = "pole1", rect: str = "72 600 300 620") -> int:
    x = _note(d, f"<</Type/Annot/Subtype/Widget/FT/Tx/T({name})/Rect[{rect}]/P {d[row].xref} 0 R{text}>>", row)
    old = d.xref_get_key(d.pdf_catalog(), "AcroForm/Fields")[1].strip("[]") if d.is_form_pdf else ""
    font = _obj(d, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    _root(d, "AcroForm", f"<</Fields[{old} {x} 0 R]/DA(/Helv 10 Tf 0 g)/DR<</Font<</Helv {font} 0 R>>>>>>")
    return x


def _tag(d, text: str, row: int = 1) -> None:
    top = d.get_new_xref()
    x = _obj(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {d[row].xref} 0 R/K 0{text}>>")
    d.update_object(top, f"<</Type/StructTreeRoot/K[{x} 0 R]>>")
    _root(d, "StructTreeRoot", f"{top} 0 R")


def _bookmark(d, text: str) -> None:
    top = d.get_new_xref()
    x = _obj(d, f"<</Title(Kapitola)/Parent {top} 0 R{text}>>")
    d.update_object(top, f"<</Type/Outlines/First {x} 0 R/Last {x} 0 R/Count 1>>")
    _root(d, "Outlines", f"{top} 0 R")


def _photo(d) -> None:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20))
    pix.clear_with(200)
    x = d[1].insert_image(pymupdf.Rect(100, 200, 200, 300), pixmap=pix)
    d.xref_set_key(x, "Metadata", f"{_stream(d, 'Foto: Jan Pihovatý', '<</Type/Metadata/Subtype/XML>>')} 0 R")


def _stream(d, text: str, head: str = "<<>>") -> int:
    x = _obj(d, head)
    d.update_stream(x, text.encode("utf-8"))
    return x


def _signature(d) -> None:
    """Podpis, jak ho dělají skutečné programy: jméno je i v certifikátu a na údaje podpisu vede cesta také mimo pole."""
    cert = b"0\x82\x01\x0c\x0eJan Pihovat\xc3\xbd1\x0b\x00\xff" + bytes(40)
    sig = _obj(d, f"<</Type/Sig/Filter/Adobe.PPKLite/ByteRange[0 1 2 3]/Contents<{cert.hex()}>/Name{NAME}>>")
    _field(d, f"/FT/Sig/V {sig} 0 R")
    _root(d, "Perms", f"<</DocMDP {sig} 0 R>>")
    _root(d, "DSS", f"<</Certs[{_stream(d, 'Jan Pihovatý')} 0 R]>>")


LEAD = "adresa nebo skript za tlačítkem či záložkou"
PLACES = {
    "skrytá hodnota pole": ("pole formuláře", lambda d: _field(d, f"/F 2/V{NAME}")),
    "výchozí hodnota pole": ("pole formuláře", lambda d: _field(d, f"/DV{NAME}")),
    "nápověda pole": ("pole formuláře", lambda d: _field(d, f"/TU{NAME}")),
    "nabídka jmen": ("pole formuláře", lambda d: _field(d, f"/FT/Ch/Ff 131072/Opt[(Eva Dvorkova){NAME}]/V(Eva Dvorkova)")),
    "jméno pole": ("pole formuláře", lambda d: _field(d, "", name="Podpis_Pihovaty")),
    "tlačítko": (LEAD, lambda d: _field(d, "/FT/Btn/Ff 65536/A<</S/SubmitForm/F(mailto:jan.pihovaty@example.cz)>>")),
    "skript tlačítka": (LEAD, lambda d: _field(d, f"/FT/Btn/Ff 65536/A<</S/JavaScript/JS {_stream(d, 'var kdo = "Jan Pihovatý";')} 0 R>>")),
    "druhá akce odkazu": (LEAD, lambda d: _note(d, f"<</Subtype/Link/Rect[72 700 200 720]/A<</S/URI/URI(https://example.cz)/Next<<{MAIL}>>>>>>")),
    "adresa záložky": (LEAD, lambda d: _bookmark(d, f"/A<<{MAIL}>>")),
    "popis obrázku": ("popis pro čtečky", lambda d: _tag(d, f"/Alt{NAME}")),
    "název značky": ("popis pro čtečky", lambda d: _tag(d, f"/T{NAME}")),
    "podpis": ("údaje podpisu", _signature),
    "vrstva": ("název vrstvy", lambda d: d.add_ocg("Podpis Pihovatý")),
    "fotografie": ("vlastnosti obrázku", _photo),
    "příloha": ("jméno přílohy", lambda d: d.embfile_add("Smlouva_Pihovaty.txt", b"nic", desc="Pro: Jan Pihovaty")),
    "číslování": ("označení stran", lambda d: _root(d, "PageLabels", f"<</Nums[0<</S/D/P{NAME}>>]>>")),
    "článek": ("jiné údaje mimo stránky", lambda d: _root(d, "Threads", f"[<</I<</Title{NAME}>>>>]")),
    "formátovaný komentář": ("poznámka", lambda d: _note(d, "<</Subtype/Square/Rect[100 100 200 200]/RC(<p>Jan Pihovaty</p>)>>"))}


def _paper(path: str, make=None, second: str = "Druhá strana beze jmena.") -> str:
    d = pymupdf.open()
    for text in ("Smlouva: Jan Pihovatý", second, "Konec."):
        d.new_page().insert_text((72, 100), text, **BOLD)
    if make:
        make(d)
    d.save(path)
    d.close()
    return path


def _open(path: str) -> VDoc:
    """Dokument s pruhem přes jméno na první straně."""
    v = VDoc.open(path)
    annots.redact_many(v, {0: [r for boxes in search.find_on_page(v.load(0), "Jan Pihovatý", exact=True) for r in boxes]})
    return v


def _save(vdoc, path: str, everywhere: bool = True) -> pymupdf.Document:
    vdoc.redact_clean = leftover.secrets(vdoc) if everywhere else []
    vdoc.save_as(path)
    return pymupdf.open(path)


def _left(d) -> bool:
    """Je jméno ještě kdekoli v souboru: v objektech, v proudech nebo na straně, i mimo její viditelnou část?"""
    said = [d.xref_object(x) + "".join(str(d.xref_get_key(x, k)[1]) for k in d.xref_get_keys(x)) for x in range(1, d.xref_length())]
    said += [d.xref_stream(x).decode("utf-8", "replace") for x in range(1, d.xref_length()) if d.xref_is_stream(x)]
    said += [p.get_text(clip=pymupdf.INFINITE_RECT()) for p in d]
    return any("pihovat" in _fold(s) or b"Pihovat".hex() in s.lower() for s in said)


# ---------- údaje mimo obsah stran ----------
@pytest.mark.parametrize("place", PLACES)
def test_hidden_place_is_reported_and_cleaned(tmp_path, place):
    kind, make = PLACES[place]
    v = _open(_paper(str(tmp_path / "a.pdf"), make))
    found = leftover.find(v)
    assert found.unseen == [kind] and found.what and not (found.marks or found.notes or found.links or found.title or found.outline)
    assert _left(_save(v, str(tmp_path / "jen.pdf"), everywhere=False))        # bez souhlasu se nemaže nic
    d = _save(v, str(tmp_path / "vse.pdf"))
    assert not _left(d) and d.page_count == 3 and "Konec." in d[2].get_text()


def test_search_through_hidden_data_can_be_stopped(tmp_path):
    def make(d):
        _tag(d, "")
        top = int(d.xref_get_key(d.pdf_catalog(), "StructTreeRoot")[1].split()[0])
        kids = [_obj(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {d[1].xref} 0 R/Alt(Obrazek {n})>>") for n in range(400)]
        kids.append(_obj(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {d[1].xref} 0 R/Alt{NAME}>>"))
        d.xref_set_key(top, "K", "[" + " ".join(f"{x} 0 R" for x in kids) + "]")
    v = _open(_paper(str(tmp_path / "a.pdf"), make))
    assert leftover.find(v, step=lambda k, n: True).unseen == ["popis pro čtečky"]
    got = leftover.find(v, step=lambda k, n: k < v.page_count)
    assert not got.done and got.searched == 3


def test_nothing_hidden_means_nothing_reported(tmp_path):
    assert not leftover.find(_open(_paper(str(tmp_path / "a.pdf"))))
    assert not leftover.find(_open(_paper(str(tmp_path / "b.pdf"), lambda d: _tag(d, "/Alt(Fotografie domu)"))))
    v = VDoc.open(_paper(str(tmp_path / "c.pdf"), lambda d: _note(d, "<</Subtype/Square/Rect[9 9 29 29]/NM(3f2-baca-4a7b-90cd-0123)>>")))
    assert not leftover.find(v, ["Bača"])                          # šestnáctkové číslo není jméno


@pytest.mark.parametrize("number, written", [("4111 1111 1111 1111", "4111111111111111"), ("DE89 3704 0044 0532 0130 00", "DE89370400440532013000"),
                                             ("800101/1234", "8001011234"), ("+420 777 123 456", "777123456")])
@pytest.mark.parametrize("place", ["/F 2/V", "/TU"])
def test_numbers_are_found_there_too(tmp_path, place, number, written):
    """Číslo karty i německý IBAN vypadají jako šestnáctkové číslo, a přesto se hledají."""
    v = VDoc.open(_paper(str(tmp_path / "a.pdf"), lambda d: _field(d, f"{place}({written})")))
    annots.redact_many(v, {0: [pymupdf.Rect(60, 60, 90, 80)]})
    assert leftover.find(v, [number]).unseen == ["pole formuláře"]
    v.redact_clean = [number]
    v.save_as(str(tmp_path / "b.pdf"))
    d = pymupdf.open(tmp_path / "b.pdf")
    assert not any(written in d.xref_object(x) for x in range(1, d.xref_length()))


def test_what_goes_with_the_bar_is_not_reported(tmp_path):
    """Popis pro čtečky na začerněné straně a pole pod pruhem zmizí samy."""
    def make(d):
        _tag(d, f"/Alt{NAME}", row=0)
        _field(d, f"/DV{NAME}", row=0, rect="72 735 300 750")
    v = _open(_paper(str(tmp_path / "a.pdf"), make))
    assert not leftover.find(v) and not _left(_save(v, str(tmp_path / "b.pdf"), everywhere=False))


def test_deleted_page_is_not_reported(tmp_path):
    v = _open(_paper(str(tmp_path / "a.pdf"), lambda d: _tag(d, f"/Alt{NAME}")))
    assert leftover.find(v).unseen
    v.delete([1])
    assert not leftover.find(v) and not _left(_save(v, str(tmp_path / "b.pdf"), everywhere=False))


def test_named_targets_still_lead_where_they_did(tmp_path):
    """Přejmenovaný cíl musí v seznamu zůstat na správném místě, programy v něm hledají půlením."""
    names = ["Dvorek_1", "Pihovaty_1", "Pihovaty_2", "Zlatny_1"]

    def make(d):
        tree = "".join(f"({n})[{d[k % 3].xref} 0 R/Fit]" for k, n in enumerate(names))
        cut = tree.index("(Pihovaty_2)")
        kids = [_obj(d, f"<</Limits[({a})({b})]/Names[{part}]>>") for a, b, part in ((names[0], names[1], tree[:cut]), (names[2], names[3], tree[cut:]))]
        _root(d, "Names", f"<</Dests<</Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>>>")
        links = " ".join(f"{_obj(d, f'<</Type/Annot/Subtype/Link/Rect[72 {700 - 30 * k} 200 {720 - 30 * k}]/Dest({n})>>')} 0 R" for k, n in enumerate(names))
        d.xref_set_key(d[1].xref, "Annots", f"[{links}]")
    v = _open(_paper(str(tmp_path / "a.pdf"), make))
    d = _save(v, str(tmp_path / "b.pdf"))
    assert not _left(d) and [ln["page"] for ln in d[1].get_links()] == [0, 1, 2, 0]


def test_renamed_fields_stay_apart(tmp_path):
    """Dvě pole se jménem v názvu: kdyby se po vymazání jmenovala stejně, měla by jednu společnou hodnotu."""
    def make(d):
        a = _field(d, "/V(první)", name="Pihovaty_1")
        _field(d, "/V(druhá)", name="Pihovaty_2", row=2)
        d.xref_set_key(d[1].xref, "Annots", f"[{a} 0 R]")
    d = _save(_open(_paper(str(tmp_path / "a.pdf"), make)), str(tmp_path / "b.pdf"))
    fields = [w for p in d for w in p.widgets()]
    assert not _left(d) and len({w.field_name for w in fields}) == 2 and [w.field_value for w in fields] == ["první", "druhá"]


def test_signature_becomes_a_picture_only_when_needed(tmp_path):
    path = _paper(str(tmp_path / "a.pdf"), _signature)
    kept, gone = (_save(_open(path), str(tmp_path / f"{n}.pdf"), everywhere=n) for n in (False, True))
    assert [w.field_type_string for w in kept[1].widgets()] == ["Signature"]
    assert not list(gone[1].widgets()) and [a.type[1] for a in gone[1].annots()] == ["Stamp"]
    assert all(gone.xref_get_key(gone.pdf_catalog(), k)[0] == "null" for k in ("Perms", "DSS"))


def test_private_data_of_other_programs_go_from_every_page(tmp_path):
    """Illustrator má v soukromých datech celý původní dokument; naše poznámka o čtení skenu zůstane."""
    def make(d):
        d.xref_set_key(d[1].xref, "PieceInfo", f"<</Illustrator<</Private {_stream(d, 'Jan Pihovatý')} 0 R>>>>")
        docinfo.mark_own(d[2])
    d = _save(_open(_paper(str(tmp_path / "a.pdf"), make)), str(tmp_path / "b.pdf"), everywhere=False)
    assert not _left(d) and docinfo.own_layer(d[2])


def test_comment_beside_the_bar_is_reported(tmp_path):
    """Zvýraznění na sousedním řádku se s pruhem o kousek překrývá, ale zůstane, i s komentářem."""
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 100), "Smlouva: Jan Pihovatý", **BOLD)
    p.insert_text((72, 112), "Dalsi radek beze jmena.", **BOLD)
    a = p.add_highlight_annot(p.search_for("Dalsi radek")[0])
    a.set_info(content="Volat: Jan Pihovatý\nzítra")
    a.update()
    d.save(str(tmp_path / "a.pdf"))
    v = _open(str(tmp_path / "a.pdf"))
    assert leftover.find(v).notes == [0]
    out = _save(v, str(tmp_path / "b.pdf"))
    assert [a.info["content"] for a in out[0].annots()] == ["Volat: █████\nzítra"]          # i s koncem řádku


def test_saving_survives_a_bookmark_without_an_object(tmp_path):
    """Osnova, kterou MuPDF čte jinak, než je zapsaná: dřív se se smazáním jinde nedalo uložit."""
    v = _open(_paper(str(tmp_path / "a.pdf"), lambda d: _bookmark(d, f"/Title{NAME}")))
    assert leftover.find(v).outline and not _left(_save(v, str(tmp_path / "b.pdf")))


# ---------- text, který se nekreslí ----------
def _behind(d, how: str) -> None:
    p = d[1]
    if how == "ořez":
        p.insert_text((72, 40), "Záhlaví: Jan Pihovatý", **BOLD)
        p.set_cropbox(pymupdf.Rect(0, 60, 595, 842))
    elif how == "mimo papír":
        p.insert_text((700, 300), "Jan Pihovatý", **BOLD)
    else:
        p.insert_text((72, 300), "Schválil Jan Pihovatý", oc=d.add_ocg("Interní", on=False), **BOLD)


@pytest.mark.parametrize("turn", [0, 90])
@pytest.mark.parametrize("how", ["ořez", "mimo papír", "vrstva"])
def test_text_nobody_sees(tmp_path, how, turn):
    def make(d):
        _behind(d, how)
        d[1].set_rotation(turn)
    v = _open(_paper(str(tmp_path / "a.pdf"), make))
    found = leftover.find(v)
    assert found.behind == [1] and not found.marks and found.what
    kept, d = _save(v, str(tmp_path / "jen.pdf"), everywhere=False), _save(v, str(tmp_path / "vse.pdf"))
    assert _left(kept) and not _left(d)
    assert kept[1].get_pixmap().samples == d[1].get_pixmap().samples          # na viditelné části se nezměnilo nic, ani nepřibyl pruh
    assert ("Schv" if how == "vrstva" else "beze jmena") in d[1].get_text(clip=pymupdf.INFINITE_RECT()) + _all_layers(d, 1)


def _all_layers(d, row: int) -> str:
    copy = pymupdf.open()
    copy.insert_pdf(d, from_page=row, to_page=row)
    return copy[0].get_text()


def test_hidden_text_on_the_blackened_page(tmp_path):
    def make(d):
        d[0].insert_text((72, 40), "Záhlaví: Jan Pihovatý", **BOLD)
        d[0].set_cropbox(pymupdf.Rect(0, 60, 595, 842))
    v = _open(_paper(str(tmp_path / "a.pdf"), make))
    assert leftover.find(v).behind == [0] and not _left(_save(v, str(tmp_path / "b.pdf")))


def test_hidden_layer_under_visible_text_is_never_wiped_with_it(tmp_path):
    """Smazat by šlo jen s viditelným textem na témže místě: soubor se neuloží a řekne proč."""
    v = _open(_paper(str(tmp_path / "a.pdf"), lambda d: d[1].insert_text((72, 100), "Jan Pihovatý, Jan Pihovatý", oc=d.add_ocg("Interní", on=False), **BOLD)))
    assert leftover.find(v).behind == [1]
    with pytest.raises(RuntimeError, match="strana|straně 2"):
        _save(v, str(tmp_path / "b.pdf"))
    assert not (tmp_path / "b.pdf").exists()


# ---------- okno ----------
def test_window_says_where_and_cleans_it(win, app, tmp_path, monkeypatch):
    def make(d):
        _behind(d, "ořez")
        _tag(d, f"/Alt{NAME}")
    path, asked = _paper(str(tmp_path / "a.pdf"), make), []

    def choose(_win, title, text, options, **_kw):
        asked.append((title, text, options))
        return 0, False
    monkeypatch.setattr(dialogs, "choose", choose)
    tab = win.open_path(path)
    annots.redact_many(tab.vdoc, {0: [r for boxes in search.find_on_page(tab.vdoc.load(0), "Jan Pihovatý", exact=True) for r in boxes]})
    out = str(tmp_path / "b.pdf")
    assert ops._write(win, tab, out)
    (title, text, options), = asked
    assert title == "Začerněný údaj je i jinde" and options[0] == "Smazat i tam a uložit"
    assert "není vidět (za ořezem, ve vypnuté vrstvě): strana 2" in text and "skryté údaje: popis pro čtečky" in text
    assert not _left(pymupdf.open(out))
