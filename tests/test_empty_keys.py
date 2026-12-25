"""Smazaný klíč v uloženém PDF nezůstane zapsaný jako prázdný („/CropBox null“): na tom některé jiné programy spadnou."""
import pymupdf
import pytest

from pdfboy.core import annots, attach, catalog, comments, edits, redact, resize
from pdfboy.core.vdoc import VDoc

mu = pymupdf.mupdf


def empty_keys(path) -> list[str]:
    """Klíče s prázdnou hodnotou ve všech objektech souboru."""
    doc = pymupdf.open(path)
    pdf, found = pymupdf._as_pdf_document(doc), []

    def walk(x, o, at):
        for k in range(mu.pdf_dict_len(o) if mu.pdf_is_dict(o) else 0):
            name, val = mu.pdf_to_name(mu.pdf_dict_get_key(o, k)), mu.pdf_dict_get_val(o, k)
            if mu.pdf_is_indirect(val):
                continue
            if mu.pdf_is_null(val):
                found.append(f"{x}: {at}/{name}")
            walk(x, val, f"{at}/{name}")
        for k in range(mu.pdf_array_len(o) if mu.pdf_is_array(o) else 0):
            if not mu.pdf_is_indirect(item := mu.pdf_array_get(o, k)):
                walk(x, item, f"{at}[{k}]")
    for x in range(1, doc.xref_length()):
        walk(x, mu.pdf_load_object(pdf, x), "")
    return found


@pytest.fixture()
def v(tmp_path):
    doc = pymupdf.open()
    for k in range(3):
        page = doc.new_page()
        page.insert_text((72, 100), f"Strana {k + 1}, vymyšlené číslo 4711")
        page.set_cropbox(pymupdf.Rect(20, 20, 500, 700))
        doc.xref_set_key(page.xref, "TrimBox", "[30 30 400 600]")
        doc.xref_set_key(page.xref, "PieceInfo", "<</X<</Private(4711)>>>>")
    doc.xref_set_key(doc.pdf_catalog(), "PieceInfo", "<</X<</Private(4711)>>>>")
    path = str(tmp_path / "a.pdf")
    doc.save(path)
    have = VDoc.open(path)
    yield have
    have.close()


def test_helper_deletes_also_nested_and_missing_keys():
    doc = pymupdf.open()
    x = doc.new_page().xref
    doc.xref_set_key(x, "PieceInfo", "<</A<</B 1/C 2>>>>")
    catalog.unset(doc, x, "PieceInfo/A/B", "PieceInfo/Nic/B", "Rotate/A", "Thumb")
    assert doc.xref_get_key(x, "PieceInfo") == ("dict", "<</A<</C 2>>>>")
    catalog.unset(doc, x, "PieceInfo")
    assert "PieceInfo" not in doc.xref_object(x)


def test_saved_file_has_no_empty_keys(v, tmp_path):
    out = str(tmp_path / "po.pdf")

    def saved():
        v.save_as(out)
        return empty_keys(out)

    edits.uncrop(v, [0])
    resize.unify(v, [1], resize.SIZES["A4"])
    assert not saved()
    annots.typewriter(v, 0, pymupdf.Point(100, 300), "Psaný text")
    note = next(a["xref"] for a in annots.list_annots(v))
    v.sources[0].doc.xref_set_key(note, "RC", "(<p>Psaný text</p>)")
    comments.rewrite(v, 0, note, "Jiný text")
    attach.add(v, "a.txt", b"obsah")
    attach.remove(v, attach.items(v)[0])
    assert not saved()
    doc = v.build()
    page = doc[2]
    page.add_redact_annot(page.search_for("4711")[0])
    redact.finalize_redactions(doc)
    doc.save(out)
    assert not empty_keys(out) and "PieceInfo" not in pymupdf.open(out).xref_object(pymupdf.open(out)[2].xref)
    for _ in range(6):
        v.undo()
    assert not saved()
