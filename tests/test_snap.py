"""Vratné úpravy přes otisk objektů stránky (core/snap.py): krok zpět vrátí stranu přesně, krok znovu dá totéž co poprvé."""
import pymupdf
import pytest

from pdfboy.core import annots, snap
from pdfboy.core.vdoc import VDoc


def look(v, row=0):
    """Obraz, text a poznámky strany – podle toho se pozná, že se vrátila celá."""
    page = v.load(row)
    pix = page.get_pixmap(dpi=60)
    return pix.samples, page.get_text(), [(a.type[1], tuple(round(c, 2) for c in a.rect)) for a in page.annots()], tuple(page.rect)


def base(tmp_path, name="zaklad.pdf", **save):
    """Dokument, který už poznámku a zvýraznění má v sobě, a obě strany sdílejí týž proud obsahu."""
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 100), "Prvni radek textu", fontsize=14)
    p.insert_text((72, 130), "Druhy radek textu", fontsize=14)
    p.add_text_annot((300, 90), "komentář ze souboru").update()
    p.add_highlight_annot(p.search_for("Prvni")[0]).update()
    q = d.new_page()
    q.insert_text((72, 100), "Druha strana", fontsize=14)
    path = str(tmp_path / name)
    d.save(path, **save)
    return path


OPS = {
    "zvýraznění": lambda v: annots.markup(v, 0, [v.load(0).search_for("radek")[0]]),
    "fixa": lambda v: annots.markup(v, 0, [v.load(0).search_for("radek")[0]], style="fixa"),
    "text": lambda v: annots.typewriter(v, 0, pymupdf.Point(100, 300), "Příliš žluťoučký kůň"),
    "komentář": lambda v: annots.note(v, 0, pymupdf.Point(200, 300), "nový"),
    "začernění": lambda v: annots.redact_mark(v, 0, [pymupdf.Rect(70, 85, 200, 105)]),
    "smazání": lambda v: annots.delete_annot(v, 0, annots.list_annots(v)[0]["xref"]),
}


@pytest.mark.parametrize("name", OPS)
def test_undo_and_redo_return_the_page_exactly(name, tmp_path):
    v = VDoc.open(base(tmp_path))
    first = look(v)
    assert not v.dirty
    OPS[name](v)
    changed = look(v)
    assert changed != first and v.dirty
    for _ in range(3):                                             # opakovaně: poprvé to jde snadno
        assert v.undo() and look(v) == first and not v.dirty, "po kroku zpět není co ukládat"
        assert v.redo() and look(v) == changed and v.dirty
    v.undo()
    out = str(tmp_path / "po.pdf")
    v.save_as(out)
    w = VDoc.open(out)
    assert look(w)[:3] == first[:3]


def test_deleted_comment_from_file_comes_back_after_other_edits(tmp_path):
    v = VDoc.open(base(tmp_path))
    first = look(v)
    note = next(a for a in annots.list_annots(v) if a["type"] == "Text")
    assert annots.delete_annot(v, 0, note["xref"])
    OPS["text"](v)
    assert len(annots.list_annots(v)) == 2
    v.undo()
    v.undo()
    assert look(v) == first and "komentář ze souboru" in [a["text"] for a in annots.list_annots(v)]


def test_content_edits_crop_and_removed_text_are_reversible(tmp_path):
    v = VDoc.open(base(tmp_path))
    first = [look(v, 0), look(v, 1)]
    with snap.edit(v, "Číslování", [0, 1]) as ed:
        for row, page in ed.rows():
            page.insert_text((280, 800), f"{row + 1}", fontsize=10)
    with snap.edit(v, "Ořez", [1]) as ed:
        for page in ed.pages():
            page.set_cropbox(pymupdf.Rect(50, 50, 400, 500))
    assert v.page_size(1) == (350, 450)
    with snap.edit(v, "Odstranění textu", [0]) as ed:
        for page in ed.pages():
            page.add_redact_annot(page.search_for("Druhy radek")[0])
            page.apply_redactions()
    assert "Druhy" not in v.load(0).get_text() and v.history()[0] == ["Číslování", "Ořez", "Odstranění textu"]
    done = [look(v, 0), look(v, 1)]
    while v.undo():
        pass
    assert [look(v, 0), look(v, 1)] == first and not v.dirty and v.page_size(1) == (595, 842)
    while v.redo():
        pass
    assert [look(v, 0), look(v, 1)] == done


def test_failed_edit_leaves_nothing_behind(tmp_path):
    v = VDoc.open(base(tmp_path))
    first = look(v)
    with pytest.raises(ValueError):
        with snap.edit(v, "Nepovede se", [0]) as ed:
            for page in ed.pages():
                page.insert_text((72, 300), "půlka práce")
                raise ValueError("chyba uprostřed")
    assert look(v) == first and v.can_undo() is None and not v.dirty


def test_empty_edit_is_not_a_step(tmp_path):
    v = VDoc.open(base(tmp_path))
    with snap.edit(v, "Nic", [0]) as ed:
        list(ed.pages())
    assert ed.result is None and v.can_undo() is None and not v.dirty
    assert annots.delete_annot(v, 0, 999999) is False


def test_same_page_twice_in_document_is_edited_once(tmp_path):
    v = VDoc.open(base(tmp_path))
    v.insert(1, [v.pages[0]])                                      # tatáž strana dvakrát (zdvojení dělá od 0.14.4 vlastní kopii)
    with snap.edit(v, "Razítko", [0, 1, 2]) as ed:
        n = sum(1 for page in ed.pages() if page.insert_text((72, 400), "x"))
    assert n == 2 and look(v, 0) == look(v, 1)


def test_undo_works_in_encrypted_document(tmp_path):
    path = base(tmp_path, "heslo.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="tajné", owner_pw="tajné")
    v = VDoc.open(path, "tajné")
    first = look(v)
    OPS["komentář"](v)
    OPS["smazání"](v)
    v.undo()
    v.undo()
    assert look(v) == first
    out = str(tmp_path / "zas s heslem.pdf")
    OPS["text"](v)
    v.save_as(out)
    w = VDoc.open(out, "tajné")
    assert len(annots.list_annots(w)) == 3 and "Prvni radek" in w.load(0).get_text()


def test_more_than_200_steps_keep_document_dirty(tmp_path):
    v = VDoc.open(base(tmp_path))
    OPS["komentář"](v)
    for _ in range(201):
        v.rotate([1], 180)
    while v.undo():
        pass
    assert v.dirty, "úprava, která z historie vypadla, v dokumentu pořád je"


@pytest.mark.parametrize("key", ["Popup", "Parent", "AP", "AP/N", "Contents", "Resources"])
def test_page_that_points_to_missing_objects_can_still_be_edited(key, tmp_path):
    """Poškozený soubor: poznámka nebo strana odkazuje na objekt, který v souboru není. Nová poznámka i krok zpět fungují dál."""
    d = pymupdf.open(base(tmp_path))
    note = next(iter(d[0].annots())).xref
    d.xref_set_key(d.page_xref(0) if key in ("Contents", "Resources") else note, key, "99999 0 R")
    d.save(tmp_path / "vadny.pdf")
    v = VDoc.open(str(tmp_path / "vadny.pdf"))
    first = look(v)
    annots.typewriter(v, 0, pymupdf.Point(100, 300), "nový text")
    assert "nový text" in look(v)[1]
    v.undo()
    assert look(v) == first
    v.redo()
    v.save_as(str(tmp_path / "po.pdf"))
    assert "nový text" in pymupdf.open(tmp_path / "po.pdf")[0].get_text()
