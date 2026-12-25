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
    assert [len(look(after, i)) for i in range(3)] == [2, 2, 3]
    assert not ids(after, 0) & ids(after, 1)
    assert all("/Square" in after.xref_get_key(after.page_xref(i), "Annots")[1] for i in range(3))
