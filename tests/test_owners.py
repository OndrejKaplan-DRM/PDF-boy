"""Stejná poznámka na dvou stranách je v souboru dvakrát: úprava jedné strany nesmí změnit druhou (D-108)."""
import pymupdf
import pytest

from pdfboy.core import annots, edits, owners, snap
from pdfboy.core.vdoc import VDoc

R, P = pymupdf.Rect, pymupdf.Point
STAMP = R(150, 250, 500, 360)


def page_file(path, *texts):
    doc = pymupdf.open()
    for t in texts:
        doc.new_page().insert_text((72, 72), t)
    doc.save(path)
    return str(path)


def stamped(tmp_path, name):
    """Soubor s razítkem a psaným textem, jaký vznikne v programu."""
    v = VDoc.open(page_file(tmp_path / f"{name}.pdf", name))
    edits.text_stamp(v, 0, P(300, 300), "SCHVÁLENO")
    annots.typewriter(v, 0, P(100, 500), "Vyřízeno", 14, (.8, 0, 0))
    out = str(tmp_path / f"{name} razítko.pdf")
    v.save_as(out)
    v.close()
    return out


def look(doc, page):
    return sorted((a.type[1], tuple(round(x) for x in a.rect)) for a in doc[page].annots())


def ids(doc, page):
    return {a.xref for a in doc[page].annots()}


@pytest.fixture()
def joined(tmp_path):
    """Titulní list a za ním dva různé soubory se stejným razítkem na stejném místě."""
    v = VDoc.open(page_file(tmp_path / "titul.pdf", "Titulní list"))
    v.insert_file(1, stamped(tmp_path, "Smlouva"))
    v.insert_file(2, stamped(tmp_path, "Dodatek"))
    out = str(tmp_path / "vše.pdf")
    v.save_as(out)
    v.close()
    return out


@pytest.fixture()
def shared(tmp_path):
    """Soubor ze starší verze: obě strany ukazují na tutéž poznámku a mají i společný seznam."""
    path = page_file(tmp_path / "a.pdf", "První", "Druhá", "Třetí")
    v = VDoc.open(path)
    edits.text_stamp(v, 0, P(300, 300), "SCHVÁLENO")
    annots.note(v, 0, P(100, 100), "Zkontrolovat")
    doc = pymupdf.open("pdf", v.build().tobytes())
    v.close()
    kind, val = doc.xref_get_key(doc.page_xref(0), "Annots")
    everyone = doc.get_new_xref()
    doc.update_object(everyone, val if kind == "array" else doc.xref_object(int(val.split()[0])))
    for i in range(3):
        doc.xref_set_key(doc.page_xref(i), "Annots", f"{everyone} 0 R")
    out = str(tmp_path / "společné.pdf")
    doc.save(out)
    again = pymupdf.open(out)
    assert ids(again, 0) == ids(again, 1) == ids(again, 2)
    return out


def test_joined_files_keep_their_own_stamps(joined):
    doc = pymupdf.open(joined)
    assert len(look(doc, 1)) == 2 and look(doc, 1) == look(doc, 2)
    assert not ids(doc, 1) & ids(doc, 2)
    for page in (1, 2):
        assert {doc.xref_get_key(x, "P")[1] for x in ids(doc, page)} == {f"{doc.page_xref(page)} 0 R"}


@pytest.mark.parametrize("what", ["posunout", "začernit", "smazat"])
@pytest.mark.parametrize("which", ["joined", "shared"])
def test_change_stays_on_its_page(request, tmp_path, which, what):
    v = VDoc.open(request.getfixturevalue(which))
    before = [look(v.sources[0].doc, i) for i in range(3)]
    stamp = next(a.xref for a in v.load(1).annots() if a.type[1] == "Stamp")
    if what == "posunout":
        edits.place_annot(v, 1, stamp, R(50, 50, 200, 100))
    elif what == "začernit":
        annots.redact_many(v, {1: [STAMP]})
    else:
        annots.delete_annot(v, 1, stamp)
    assert [look(v.sources[v.pages[i].src].doc, v.pages[i].index) for i in (0, 2)] == [before[0], before[2]]
    out = str(tmp_path / "po.pdf")
    v.save_as(out)
    doc = pymupdf.open(out)
    assert [look(doc, i) for i in (0, 2)] == [before[0], before[2]]
    assert look(doc, 1) != before[1]
    v.undo()
    assert look(v.sources[0].doc, 1) == before[1]


@pytest.mark.parametrize("which", ["joined", "shared"])
def test_look_belongs_to_one_page_too(request, tmp_path, which):
    """Přepsaný vzhled poznámky (obsah kreslení, ne jen místo) se na jiné straně neukáže a uložený soubor nemá prázdné klíče."""
    v = VDoc.open(request.getfixturevalue(which))
    before = [v.load(i).get_pixmap(dpi=50).samples for i in range(3)]
    with snap.edit(v, "Vzhled", [1], content=False) as ed:
        for page in ed.pages():
            stamp = next(a for a in page.annots() if a.type[1] == "Stamp")
            stamp._setAP(b"0 1 0 rg 0 0 400 400 re f")
    out = str(tmp_path / "po.pdf")
    v.save_as(out)
    doc = pymupdf.open(out)
    after = [doc[i].get_pixmap(dpi=50).samples for i in range(3)]
    assert after[0] == before[0] and after[2] == before[2] and after[1] != before[1]
    assert not any(" null" in doc.xref_object(x, compressed=True) for x in range(1, doc.xref_length()))


def test_new_note_does_not_appear_on_other_pages(shared, tmp_path):
    v = VDoc.open(shared)
    annots.note(v, 1, P(400, 400), "Jen sem")
    out = str(tmp_path / "po.pdf")
    v.save_as(out)
    doc = pymupdf.open(out)
    assert [len(look(doc, i)) for i in range(3)] == [2, 3, 2]


def test_popup_goes_with_its_copy(shared):
    doc = pymupdf.open(shared)
    owners.mark(doc)
    for i in range(3):
        for a in doc[i].annots():
            kind, val = doc.xref_get_key(a.xref, "Popup")
            if kind == "xref":
                assert doc.xref_get_key(int(val.split()[0]), "Parent")[1] == f"{a.xref} 0 R"
    assert not ids(doc, 0) & ids(doc, 1) and not ids(doc, 1) & ids(doc, 2)


def test_nothing_shared_nothing_changed(tmp_path):
    v = VDoc.open(stamped(tmp_path, "Smlouva"))
    have = ids(v.sources[0].doc, 0)
    annots.note(v, 0, P(400, 400), "Další")
    assert have < ids(v.sources[0].doc, 0)
    assert owners.mark(v.sources[0].doc) == 0


def test_broken_and_inline_notes_do_not_stop_saving(shared, tmp_path):
    """Odkaz na poznámku, která v souboru není (starší verze ji smazala), prázdná položka a poznámka zapsaná přímo v seznamu."""
    doc = pymupdf.open(shared)
    ghost = doc.get_new_xref()
    inline = "<</Type/Annot/Subtype/Square/Rect[400 600 450 650]/C[1 0 0]/F 4>>"
    for i in range(3):
        kept = " ".join(f"{x} 0 R" for x in sorted(ids(doc, 0)))
        doc.xref_set_key(doc.page_xref(i), "Annots", f"[{ghost} 0 R null {kept} 99999 0 R {inline}]")
    broken = str(tmp_path / "poškozené.pdf")
    doc.save(broken)
    v = VDoc.open(broken)
    annots.note(v, 1, P(400, 400), "Jen sem")
    v.move([2], 0)
    out = str(tmp_path / "po.pdf")
    v.save_as(out)
    after = pymupdf.open(out)
    assert [len(look(after, i)) for i in range(3)] == [3, 3, 4]     # i poznámka ze seznamu, dostala vlastní objekt
    assert not ids(after, 0) & ids(after, 1)
    assert all("Square" in dict(look(after, i)) for i in range(3))


# ---------- poznámky zapsané přímo v seznamu strany (D-115) ----------
KINDS = {"Text": "/Contents(Dotaz)", "Square": "/C[1 0 0]", "Highlight": "/C[1 1 0]/QuadPoints[72 700 200 700 72 680 200 680]",
         "Ink": "/InkList[[80 80 90 90 100 80]]/C[1 0 0]", "Stamp": "/Name/Draft"}


def loose(path, kind, form=False):
    """Druhá strana má poznámku bez vlastního objektu a bez uloženého vzhledu, jak ji píšou některé programy."""
    doc = pymupdf.open(page_file(path, "První", "Druhá", "Třetí"))
    if form:
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect = "jméno", pymupdf.PDF_WIDGET_TYPE_TEXT, R(72, 200, 200, 220)
        doc[2].add_widget(w)
    link = "<</Type/Annot/Subtype/Link/Rect[300 300 400 320]/A<</S/URI/URI(https://example.cz)>>>>"
    doc.xref_set_key(doc.page_xref(1), "Annots", f"[{link}<</Type/Annot/Subtype/{kind}/Rect[72 72 200 200]{KINDS[kind]}/F 4>>]")
    doc.saveIncr()
    return str(path)


def seen(vdoc, times=2):
    for _ in range(times):
        for row in range(vdoc.page_count):
            vdoc.load(row).get_pixmap(dpi=40)


@pytest.mark.parametrize("form", [False, True])
@pytest.mark.parametrize("kind", KINDS)
def test_loose_note_keeps_its_own_look(tmp_path, kind, form):
    """Do 0.19.0 dostala po prohlédnutí a začernění jiné strany vzhled cizího objektu, a formulář s ní nešel uložit („bad xref“)."""
    src, out = loose(tmp_path / "a.pdf", kind, form), str(tmp_path / "b.pdf")
    right = pymupdf.open(src)[1].get_pixmap().samples
    v = VDoc.open(src)
    seen(v)
    annots.redact_many(v, {0: [R(70, 55, 110, 80)]})
    seen(v)
    v.save_as(out)
    after = pymupdf.open(out)
    assert after[1].get_pixmap().samples == right and [ln["uri"] for ln in after[1].get_links()] == ["https://example.cz"]
    assert [a.type[1] for a in after[1].annots()] == [kind]


def test_loose_note_is_listed_and_can_be_deleted(tmp_path):
    v = VDoc.open(loose(tmp_path / "a.pdf", "Text"))
    note = [a for a in annots.list_annots(v) if a["row"] == 1]
    assert [a["text"] for a in note] == ["Dotaz"]
    assert annots.delete_annot(v, 1, note[0]["xref"]) and not annots.list_annots(v)
    v.undo()
    v.save_as(str(tmp_path / "b.pdf"))
    v.close()
    assert len(ids(pymupdf.open(tmp_path / "b.pdf"), 1)) == 1


def test_form_with_missing_notes_can_be_saved(tmp_path):
    """Odkaz na číslo, které v souboru vůbec není, končil u formuláře chybou „bad xref“."""
    doc = pymupdf.open(loose(tmp_path / "a.pdf", "Square", form=True))
    for i in range(3):
        kind, val = doc.xref_get_key(doc.page_xref(i), "Annots")
        doc.xref_set_key(doc.page_xref(i), "Annots", "[99999 0 R " + (val.lstrip("[") if kind == "array" else "]"))
    doc.save(tmp_path / "b.pdf")
    v = VDoc.open(str(tmp_path / "b.pdf"))
    annots.note(v, 0, P(300, 300), "Poznámka")
    v.move([2], 0)
    v.save_as(str(tmp_path / "c.pdf"))
    after = pymupdf.open(tmp_path / "c.pdf")
    assert [w.field_name for w in after[0].widgets()] == ["jméno"] and len(ids(after, 1)) == 1 and len(ids(after, 2)) == 1
