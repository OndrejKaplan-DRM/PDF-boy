"""Začerněný údaj tam, kde ho na straně nikdo neuvidí: za ořezem, ve vypnuté vrstvě, ve skrytých polích, popisech a podpisu (D-116).
Všechna jména jsou vymyšlená."""
import pymupdf
import pytest

from hidden_places import BEHIND, BOLD, NAME, PLACES, behind, bookmark, field, left, note, obj, opened, paper, root, saved, signature, stream, tag
from pdfboy.core import annots, docinfo, leftover, search
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops


# ---------- údaje mimo obsah stran ----------
@pytest.mark.parametrize("place", PLACES)
def test_hidden_place_is_reported_and_cleaned(tmp_path, place):
    kind, make = PLACES[place]
    v = opened(paper(str(tmp_path / "a.pdf"), make))
    found = leftover.find(v)
    assert found.unseen == [kind] and found.what and not (found.marks or found.notes or found.links or found.title or found.outline)
    assert left(saved(v, str(tmp_path / "jen.pdf"), everywhere=False))        # bez souhlasu se nemaže nic
    d = saved(v, str(tmp_path / "vse.pdf"))
    assert not left(d) and d.page_count == 3 and "Konec." in d[2].get_text()


def test_search_through_hidden_data_can_be_stopped(tmp_path):
    def make(d):
        tag(d, "")
        top = int(d.xref_get_key(d.pdf_catalog(), "StructTreeRoot")[1].split()[0])
        kids = [obj(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {d[1].xref} 0 R/Alt(Obrazek {n})>>") for n in range(400)]
        kids.append(obj(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {d[1].xref} 0 R/Alt{NAME}>>"))
        d.xref_set_key(top, "K", "[" + " ".join(f"{x} 0 R" for x in kids) + "]")
    v = opened(paper(str(tmp_path / "a.pdf"), make))
    assert leftover.find(v, step=lambda k, n: True).unseen == ["popis pro čtečky"]
    got = leftover.find(v, step=lambda k, n: k < v.page_count)
    assert not got.done and got.searched == 3


def test_nothing_hidden_means_nothing_reported(tmp_path):
    assert not leftover.find(opened(paper(str(tmp_path / "a.pdf"))))
    assert not leftover.find(opened(paper(str(tmp_path / "b.pdf"), lambda d: tag(d, "/Alt(Fotografie domu)"))))
    v = VDoc.open(paper(str(tmp_path / "c.pdf"), lambda d: note(d, "<</Subtype/Square/Rect[9 9 29 29]/NM(3f2-baca-4a7b-90cd-0123)>>")))
    assert not leftover.find(v, ["Bača"])                          # šestnáctkové číslo není jméno


@pytest.mark.parametrize("number, written", [("4111 1111 1111 1111", "4111111111111111"), ("DE89 3704 0044 0532 0130 00", "DE89370400440532013000"),
                                             ("800101/1234", "8001011234"), ("+420 777 123 456", "777123456")])
@pytest.mark.parametrize("place", ["/F 2/V", "/TU"])
def test_numbers_are_found_there_too(tmp_path, place, number, written):
    """Číslo karty i německý IBAN vypadají jako šestnáctkové číslo, a přesto se hledají."""
    v = VDoc.open(paper(str(tmp_path / "a.pdf"), lambda d: field(d, f"{place}({written})")))
    annots.redact_many(v, {0: [pymupdf.Rect(60, 60, 90, 80)]})
    assert leftover.find(v, [number]).unseen == ["pole formuláře"]
    v.redact_clean = [number]
    v.save_as(str(tmp_path / "b.pdf"))
    d = pymupdf.open(tmp_path / "b.pdf")
    assert not any(written in d.xref_object(x) for x in range(1, d.xref_length()))


def test_what_goes_with_the_bar_is_not_reported(tmp_path):
    """Popis pro čtečky na začerněné straně a pole pod pruhem zmizí samy."""
    def make(d):
        tag(d, f"/Alt{NAME}", row=0)
        field(d, f"/DV{NAME}", row=0, rect="72 735 300 750")
    v = opened(paper(str(tmp_path / "a.pdf"), make))
    assert not leftover.find(v) and not left(saved(v, str(tmp_path / "b.pdf"), everywhere=False))


def test_deleted_page_is_not_reported(tmp_path):
    v = opened(paper(str(tmp_path / "a.pdf"), lambda d: tag(d, f"/Alt{NAME}")))
    assert leftover.find(v).unseen
    v.delete([1])
    assert not leftover.find(v) and not left(saved(v, str(tmp_path / "b.pdf"), everywhere=False))


def test_named_targets_still_lead_where_they_did(tmp_path):
    """Přejmenovaný cíl musí v seznamu zůstat na správném místě, programy v něm hledají půlením."""
    names = ["Dvorek_1", "Pihovaty_1", "Pihovaty_2", "Zlatny_1"]

    def make(d):
        tree = "".join(f"({n})[{d[k % 3].xref} 0 R/Fit]" for k, n in enumerate(names))
        cut = tree.index("(Pihovaty_2)")
        kids = [obj(d, f"<</Limits[({a})({b})]/Names[{part}]>>") for a, b, part in ((names[0], names[1], tree[:cut]), (names[2], names[3], tree[cut:]))]
        root(d, "Names", f"<</Dests<</Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>>>")
        links = " ".join(f"{obj(d, f'<</Type/Annot/Subtype/Link/Rect[72 {700 - 30 * k} 200 {720 - 30 * k}]/Dest({n})>>')} 0 R" for k, n in enumerate(names))
        d.xref_set_key(d[1].xref, "Annots", f"[{links}]")
    v = opened(paper(str(tmp_path / "a.pdf"), make))
    d = saved(v, str(tmp_path / "b.pdf"))
    assert not left(d) and [ln["page"] for ln in d[1].get_links()] == [0, 1, 2, 0]


def test_renamed_fields_stay_apart(tmp_path):
    """Dvě pole se jménem v názvu: kdyby se po vymazání jmenovala stejně, měla by jednu společnou hodnotu."""
    def make(d):
        a = field(d, "/V(první)", name="Pihovaty_1")
        field(d, "/V(druhá)", name="Pihovaty_2", row=2)
        d.xref_set_key(d[1].xref, "Annots", f"[{a} 0 R]")
    d = saved(opened(paper(str(tmp_path / "a.pdf"), make)), str(tmp_path / "b.pdf"))
    fields = [w for p in d for w in p.widgets()]
    assert not left(d) and len({w.field_name for w in fields}) == 2 and [w.field_value for w in fields] == ["první", "druhá"]


def test_signature_becomes_a_picture_only_when_needed(tmp_path):
    path = paper(str(tmp_path / "a.pdf"), signature)
    kept, gone = (saved(opened(path), str(tmp_path / f"{n}.pdf"), everywhere=n) for n in (False, True))
    assert [w.field_type_string for w in kept[1].widgets()] == ["Signature"]
    assert not list(gone[1].widgets()) and [a.type[1] for a in gone[1].annots()] == ["Stamp"]
    assert all(gone.xref_get_key(gone.pdf_catalog(), k)[0] == "null" for k in ("Perms", "DSS"))


def test_private_data_of_other_programs_go_from_every_page(tmp_path):
    """Illustrator má v soukromých datech celý původní dokument; naše poznámka o čtení skenu zůstane."""
    def make(d):
        d.xref_set_key(d[1].xref, "PieceInfo", f"<</Illustrator<</Private {stream(d, 'Jan Pihovatý')} 0 R>>>>")
        docinfo.mark_own(d[2])
    d = saved(opened(paper(str(tmp_path / "a.pdf"), make)), str(tmp_path / "b.pdf"), everywhere=False)
    assert not left(d) and docinfo.own_layer(d[2])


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
    v = opened(str(tmp_path / "a.pdf"))
    assert leftover.find(v).notes == [0]
    out = saved(v, str(tmp_path / "b.pdf"))
    assert [a.info["content"] for a in out[0].annots()] == ["Volat: █████\nzítra"]          # i s koncem řádku


def test_saving_survives_a_bookmark_without_an_object(tmp_path):
    """Osnova, kterou MuPDF čte jinak, než je zapsaná: dřív se se smazáním jinde nedalo uložit."""
    v = opened(paper(str(tmp_path / "a.pdf"), lambda d: bookmark(d, f"/Title{NAME}")))
    assert leftover.find(v).outline and not left(saved(v, str(tmp_path / "b.pdf")))


# ---------- text, který se nekreslí ----------
@pytest.mark.parametrize("turn", [0, 90])
@pytest.mark.parametrize("how", BEHIND)
def test_text_nobody_sees(tmp_path, how, turn):
    def make(d):
        behind(d, how)
        d[1].set_rotation(turn)
    v = opened(paper(str(tmp_path / "a.pdf"), make))
    found = leftover.find(v)
    assert found.behind == [1] and not found.marks and found.what
    kept, d = saved(v, str(tmp_path / "jen.pdf"), everywhere=False), saved(v, str(tmp_path / "vse.pdf"))
    assert left(kept) and not left(d)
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
    v = opened(paper(str(tmp_path / "a.pdf"), make))
    assert leftover.find(v).behind == [0] and not left(saved(v, str(tmp_path / "b.pdf")))


def test_hidden_layer_under_visible_text_is_never_wiped_with_it(tmp_path):
    """Smazat by šlo jen s viditelným textem na témže místě: soubor se neuloží a řekne proč."""
    v = opened(paper(str(tmp_path / "a.pdf"), lambda d: d[1].insert_text((72, 100), "Jan Pihovatý, Jan Pihovatý", oc=d.add_ocg("Interní", on=False), **BOLD)))
    assert leftover.find(v).behind == [1]
    with pytest.raises(RuntimeError, match="strana|straně 2"):
        saved(v, str(tmp_path / "b.pdf"))
    assert not (tmp_path / "b.pdf").exists()


# ---------- okno ----------
def test_window_says_where_and_cleans_it(win, app, tmp_path, monkeypatch):
    def make(d):
        behind(d, "ořez")
        tag(d, f"/Alt{NAME}")
    path, asked = paper(str(tmp_path / "a.pdf"), make), []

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
    assert not left(pymupdf.open(out))
