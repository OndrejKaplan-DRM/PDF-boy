"""Strany, které v dokumentu nejsou, nesmí v uloženém souboru zůstat ani skrytě (D-107)."""
import pymupdf
import pytest

from pdfboy.core import annots, catalog, edits, tools
from pdfboy.core.vdoc import VDoc


def _doc(pages=4):
    d = pymupdf.open()
    for n in range(pages):
        d.new_page().insert_text((72, 72), f"OBSAH{n + 1}")
    return d


def _new(d, text) -> int:
    x = d.get_new_xref()
    d.update_object(x, text)
    return x


def _save(d, path) -> str:
    d.save(str(path))
    d.close()
    return str(path)


def _tagged(path, pages=4):
    """PDF se značkami, jak ho ukládá Word: odstavec na každé straně, jeden odstavec přes strany 1 a 2, obrázky s popisem na 1 a 3."""
    d = _doc(pages)
    root, top = d.get_new_xref(), d.get_new_xref()
    page = [d.page_xref(n) for n in range(pages)]
    rows = [[_new(d, f"<</Type/StructElem/S/P/P {top} 0 R/Pg {p} 0 R/K 0>>")] for p in page]
    both = _new(d, f"<</Type/StructElem/S/P/P {top} 0 R/Pg {page[0]} 0 R/K[1<</Type/MCR/Pg {page[1]} 0 R/MCID 1>>]/ActualText(POPIS12)>>")
    rows[0].append(both)
    rows[1].append(both)
    for n in (0, 2):
        rows[n] += [_new(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {page[n]} 0 R/K 2/Alt(POPIS{n + 1})>>")]
    cell = _new(d, f"<</Type/StructElem/S/TD/P {top} 0 R/K[]>>")   # prázdná buňka tabulky stranu uvedenou nemá
    kids = dict.fromkeys(x for r in rows for x in r)
    d.update_object(top, f"<</Type/StructElem/S/Document/P {root} 0 R/K[{' '.join(f'{x} 0 R' for x in (*kids, cell))}]>>")
    half = [_new(d, f"<</Limits[{a} {b - 1}]/Nums[{' '.join(f'{n}[' + ' '.join(f'{x} 0 R' for x in rows[n]) + ']' for n in range(a, b))}]>>")
            for a, b in ((0, 2), (2, pages))]
    tree = _new(d, f"<</Kids[{half[0]} 0 R {half[1]} 0 R]>>")
    d.update_object(root, f"<</Type/StructTreeRoot/K[{top} 0 R]/ParentTree {tree} 0 R/ParentTreeNextKey {pages}>>")
    d.xref_set_key(d.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    for n, p in enumerate(page):
        d.xref_set_key(p, "StructParents", str(n))
        x = d[n].get_contents()[0]
        d.update_stream(x, b"/P <</MCID 0>> BDC\n" + d.xref_stream(x) + b"\nEMC")
    return _save(d, path)


def _in_file(path) -> tuple[int, set[str]]:
    """Projde soubor po objektech: (kolik objektů je strana, která z hesel „OBSAH1“ a „POPIS1“ v něm jsou)."""
    with open(path, "rb") as f:
        d = pymupdf.open("pdf", f.read())
    pages, found = 0, set()
    words = [f"{w}{n}" for w in ("OBSAH", "POPIS") for n in (1, 2, 3, 4, 12)]
    for x in range(1, d.xref_length()):
        raw = d.xref_object(x, compressed=1).encode() + (d.xref_stream(x) or b"" if d.xref_is_stream(x) else b"")
        pages += d.xref_get_key(x, "Type")[1] == "/Page"
        found |= {w for w in words if w.encode() + b")" in raw or w.encode().hex().encode() + b">" in raw}
    return pages, found


def test_deleted_page_is_gone_from_a_tagged_file(work):
    v, out = VDoc.open(_tagged(work / "z_wordu.pdf")), str(work / "ven.pdf")
    v.delete([0])
    v.save_as(out)
    assert _in_file(out) == (3, {"OBSAH2", "OBSAH3", "OBSAH4", "POPIS3"})
    v.delete([1])
    v.save_as(out)
    assert _in_file(out) == (2, {"OBSAH2", "OBSAH4"})


def test_extracted_and_split_pages_carry_nothing_of_the_others(work):
    v, out = VDoc.open(_tagged(work / "z_wordu.pdf")), str(work / "ven.pdf")
    v.save_as(out, [1])
    assert _in_file(out) == (1, {"OBSAH2"})
    parts = tools.split_to_folder(v, tools.split_groups(v, "each", "1"), str(work / "části"), "z_wordu")
    assert [_in_file(p) for p in parts] == [(1, {"OBSAH1", "POPIS1"}), (1, {"OBSAH2"}), (1, {"OBSAH3", "POPIS3"}), (1, {"OBSAH4"})]
    doc = v.build([2])
    v.insert_bytes(4, doc.tobytes(garbage=1), "schránka", "Vložení")
    v.delete([0, 1, 2, 3])
    v.save_as(out)
    assert _in_file(out)[1] <= {"OBSAH3", "POPIS3"} and _in_file(out)[0] == 1


def test_replaced_and_duplicated_page(work):
    out = str(work / "ven.pdf")
    v = VDoc.open(_tagged(work / "z_wordu.pdf"))
    v.replace(0, _save(_doc(1), work / "sken.pdf"))                # sken má text „OBSAH1“ taky, z původní strany ale nesmí zbýt popis
    v.save_as(out)
    assert _in_file(out) == (4, {"OBSAH1", "OBSAH2", "OBSAH3", "OBSAH4", "POPIS3"})
    v = VDoc.open(_tagged(work / "z_wordu.pdf"))
    v.duplicate([0])
    v.delete([0])
    v.save_as(out)
    assert _in_file(out) == (4, {"OBSAH1", "OBSAH2", "OBSAH3", "OBSAH4", "POPIS3"})
    v.delete([0])
    v.save_as(out)
    assert _in_file(out) == (3, {"OBSAH2", "OBSAH3", "OBSAH4", "POPIS3"})


def test_tags_of_the_remaining_pages_stay(work):
    v, out = VDoc.open(_tagged(work / "z_wordu.pdf")), str(work / "ven.pdf")
    v.delete([0])
    v.save_as(out)
    with open(out, "rb") as f:
        d = pymupdf.open("pdf", f.read())
    root = int(d.xref_get_key(d.pdf_catalog(), "StructTreeRoot")[1].split()[0])
    top = int(d.xref_get_key(root, "K")[1].strip("[]").split()[0])
    kids = [int(x) for x in d.xref_get_key(top, "K")[1].strip("[]").replace("0 R", "").split()]
    page = [f"{d.page_xref(n)} 0 R" for n in range(3)]
    facts = [tuple(d.xref_get_key(x, k)[1] for k in ("S", "Pg", "Alt", "ActualText")) for x in kids]
    assert facts == [("/P", "null", "null", "null"), ("/P", page[0], "null", "null"), ("/P", page[1], "null", "null"),
                     ("/Figure", page[1], "POPIS3", "null"), ("/P", page[2], "null", "null"), ("/TD", "null", "null", "null")]
    assert d.xref_object(kids[0], compressed=1).count("MCID") == 1 and page[0] in d.xref_get_key(kids[0], "K")[1]
    assert d.xref_get_key(root, "ParentTree/Nums")[1].replace(" ", "") == (
        f"[1[{kids[1]}0R{kids[0]}0R]2[{kids[2]}0R{kids[3]}0R]3[{kids[4]}0R]]")
    assert [d.xref_get_key(d.page_xref(n), "StructParents")[1] for n in range(3)] == ["1", "2", "3"]


def _next(d, first, page):
    return f"<<{first}/Next<</S/GoTo/D[{d.page_xref(page)} 0 R/Fit]>>>>"


def _link(d):
    d.xref_set_key(d.page_xref(1), "Annots", f"[<</Type/Annot/Subtype/Link/Rect[9 9 90 90]/A{_next(d, '/S/URI/URI(https://example.com)', 0)}>>]")


def _page_action(d):
    d.xref_set_key(d.page_xref(1), "AA", f"<</O<</S/GoTo/D[{d.page_xref(0)} 0 R/Fit]>>>>")


def _reply(d):
    note = _new(d, f"<</Type/Annot/Subtype/Text/Rect[9 9 30 30]/Contents(POPIS1)/P {d.page_xref(0)} 0 R>>")
    reply = _new(d, f"<</Type/Annot/Subtype/Text/Rect[9 9 30 30]/Contents(ano)/IRT {note} 0 R/P {d.page_xref(0)} 0 R>>")
    d.xref_set_key(d.page_xref(0), "Annots", f"[{note} 0 R]")
    d.xref_set_key(d.page_xref(1), "Annots", f"[{reply} 0 R]")


def _article(d):
    beads = [d.get_new_xref() for _ in range(2)]
    for n, x in enumerate(beads):
        d.update_object(x, f"<</N {beads[1 - n]} 0 R/V {beads[1 - n]} 0 R/P {d.page_xref(n)} 0 R/R[0 0 9 9]>>")
        d.xref_set_key(d.page_xref(n), "B", f"[{x} 0 R]")


def _bookmark(d):
    d.set_toc([[1, "b", 2]])
    el = _new(d, f"<</Type/StructElem/S/P/Pg {d.page_xref(0)} 0 R/K 0>>")
    d.xref_set_key(d.get_outline_xrefs()[0], "SE", f"{el} 0 R")


def _button(d):
    """Pole přes dvě strany a tlačítko, které na první stranu vede."""
    group = d.get_new_xref()
    kids = [_new(d, f"<</Type/Annot/Subtype/Widget/Parent {group} 0 R/Rect[9 9 90 90]/P {d.page_xref(n)} 0 R>>") for n in (0, 1)]
    d.update_object(group, f"<</FT/Tx/T(jméno)/V(x)/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    go = _new(d, f"<</Type/Annot/Subtype/Widget/FT/Btn/Ff 65536/T(zpět)/Rect[99 9 190 90]/A<</S/GoTo/D[{d.page_xref(0)} 0 R/Fit]>>"
                 f"/P {d.page_xref(1)} 0 R>>")
    d.xref_set_key(d.page_xref(0), "Annots", f"[{kids[0]} 0 R]")
    d.xref_set_key(d.page_xref(1), "Annots", f"[{kids[1]} 0 R {go} 0 R]")
    d.xref_set_key(d.pdf_catalog(), "AcroForm", f"<</Fields[{group} 0 R {go} 0 R]>>")


def _xfa(d):
    """Formulář Adobe s hodnotami polí ještě podruhé v XFA."""
    x = _new(d, "<<>>")
    d.update_stream(x, b"<xdp>(OBSAH1)</xdp>")
    _button(d)
    d.xref_set_key(d.pdf_catalog(), "AcroForm/XFA", f"{x} 0 R")


@pytest.mark.parametrize("held", [_link, _page_action, _reply, _article, _bookmark, _button, _xfa])
def test_nothing_else_holds_a_dropped_page(work, held):
    d = _doc()
    held(d)
    path, out = _save(d, work / "držená.pdf"), str(work / "ven.pdf")
    rest = {"OBSAH2", "OBSAH3", "OBSAH4"}
    v = VDoc.open(path)
    v.delete([0])
    v.save_as(out)
    assert _in_file(out) == (3, rest)
    v.undo()
    v.save_as(out, [1])
    assert _in_file(out) == (1, {"OBSAH2"})
    v = VDoc()                                                     # totéž, když je soubor až druhý ve sloučeném dokumentu
    v.insert_file(0, _save(pymupdf.open("pdf", _blank()), work / "první.pdf"))
    v.insert_file(1, path)
    v.delete([1])
    v.save_as(out)
    assert _in_file(out) == (4, rest)


def _blank() -> bytes:
    d = pymupdf.open()
    d.new_page()
    return d.tobytes()


def test_saving_cleans_a_file_from_an_older_version(work):
    d = pymupdf.open(_tagged(work / "z_wordu.pdf"))
    d.select([1, 2, 3])                                            # tak strany mazal PDF-boy do 0.16.0
    old = str(work / "stará_verze.pdf")
    d.save(old, garbage=3)
    assert _in_file(old)[0] == 4 and "OBSAH1" in _in_file(old)[1]
    v, out = VDoc.open(old), str(work / "ven.pdf")
    v.save_as(out)
    assert _in_file(out) == (3, {"OBSAH2", "OBSAH3", "OBSAH4", "POPIS3"})


def test_pages_hidden_on_purpose_and_miscounted_pages_stay(work):
    out = str(work / "ven.pdf")
    d = _doc(3)
    extra = d.page_xref(2)
    d.delete_page(2)
    d.xref_set_key(d.pdf_catalog(), "Names", f"<</Templates<</Names[(další list){extra} 0 R]>>>>")       # předloha listu, který si formulář přidává
    v = VDoc.open(_save(d, work / "předloha.pdf"))
    v.save_as(out)
    assert _in_file(out)[0] == 3
    d = _doc(3)
    d.xref_set_key(int(d.xref_get_key(d.pdf_catalog(), "Pages")[1].split()[0]), "Count", "2")            # poškozený počet: strana 3 v seznamu je
    v = VDoc.open(_save(d, work / "počet.pdf"))
    v.save_as(out)
    assert "OBSAH3" in _in_file(out)[1]


def test_form_data_of_adobe_stay_until_a_page_is_dropped(work):
    d = _doc()
    _xfa(d)
    v, out = VDoc.open(_save(d, work / "xfa.pdf")), str(work / "ven.pdf")
    v.move([3], 0)
    v.save_as(out)
    with open(out, "rb") as f:
        d = pymupdf.open("pdf", f.read())
    assert catalog._xfa(d) and _in_file(out)[0] == 4


# ---------- smazané poznámky a odkazy ----------
def _noted(path, *items) -> str:
    """Strana s textem OBSAH2 a s poznámkami, které drží strom značek, jak ho zapisuje Acrobat a Word.
    items: (poznámka, značka, její další obsah, popis) s číslem poznámky místo {}."""
    d = _doc(0)
    p = d.new_page()
    p.insert_text((72, 72), "OBSAH2")
    root, top = d.get_new_xref(), d.get_new_xref()
    kids, nums, on = [], [], []
    for n, (note, kind, more, alt) in enumerate(items):
        x = _new(d, note.replace("{}", str(on[0] if on else 0)))
        d.xref_set_key(x, "StructParent", str(n + 1))
        kids.append(_new(d, f"<</Type/StructElem/S/{kind}/P {top} 0 R/Pg {p.xref} 0 R/K[{more}<</Type/OBJR/Obj {x} 0 R>>]{alt}>>"))
        nums.append(f"{n + 1} {kids[-1]} 0 R")
        on.append(x)
    d.update_object(top, f"<</Type/StructElem/S/Document/P {root} 0 R/Alt(POPIS2)/K[{' '.join(f'{x} 0 R' for x in kids)}]>>")
    d.update_object(root, f"<</Type/StructTreeRoot/K {top} 0 R/ParentTree<</Nums[{' '.join(nums)}]>>>>")
    d.xref_set_key(d.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    d.xref_set_key(p.xref, "Annots", f"[{' '.join(f'{x} 0 R' for x in on)}]")
    return _save(d, path)


NOTE = "<</Type/Annot/Subtype/Highlight/Rect[70 750 130 780]/QuadPoints[70 780 130 780 70 750 130 750]/C[1 1 0]/Contents(OBSAH1)>>"
LINK = "<</Type/Annot/Subtype/Link/Rect[70 750 130 780]/A<</S/URI/URI(https://priklad.cz/OBSAH3)>>>>"
REPLY = "<</Type/Annot/Subtype/Text/Rect[70 750 90 770]/IRT {} 0 R/Contents(OBSAH4)>>"


def _tags(path) -> list[str]:
    d = pymupdf.open(path)
    return [d.xref_object(x, compressed=1) for x in range(1, d.xref_length()) if d.xref_get_key(x, "S")[1] in ("/Annot", "/Link")]


def test_deleted_comment_does_not_stay_in_a_tagged_file(work):
    f = _noted(work / "s.pdf", (NOTE, "Annot", "", "/Alt(POPIS1)"), (LINK, "Link", "0", "/Alt(POPIS3)"))
    v, out = VDoc.open(f), str(work / "ven.pdf")
    v.save_as(out)
    assert _in_file(out) == (1, {"OBSAH1", "OBSAH2", "OBSAH3", "POPIS1", "POPIS2", "POPIS3"}) and len(_tags(out)) == 2
    annots.delete_annot(v, 0, annots.list_annots(v)[0]["xref"])
    v.save_as(out)
    assert _in_file(out) == (1, {"OBSAH2", "OBSAH3", "POPIS2", "POPIS3"}) and len(_tags(out)) == 1
    v.undo()
    v.save_as(out)
    assert "OBSAH1" in _in_file(out)[1] and len(_tags(out)) == 2


def test_link_removed_by_another_program_leaves_only_the_tag_of_its_text(work):
    f, out = _noted(work / "s.pdf", (LINK, "Link", "0", "/Alt(POPIS3)")), str(work / "ven.pdf")
    d = pymupdf.open(f)
    d.xref_set_key(d.page_xref(0), "Annots", "null")
    v = VDoc.open(_save(d, work / "bez_odkazu.pdf"))
    v.save_as(out)
    assert _in_file(out) == (1, {"OBSAH2", "POPIS2"})
    tag, d = _tags(out), pymupdf.open(out)
    assert len(tag) == 1 and "/K[0]" in tag[0] and "/Alt" not in tag[0]
    assert d.xref_get_key(int(d.xref_get_key(d.pdf_catalog(), "StructTreeRoot")[1].split()[0]), "ParentTree/Nums")[1] == "[]"


def test_answers_go_with_their_comment_and_do_not_hold_it(work):
    d = _doc(0)
    p = d.new_page()
    x = [_new(d, NOTE)]
    for n in (2, 3):                                               # odpověď a odpověď na odpověď
        x.append(_new(d, REPLY.replace("{}", str(x[-1])).replace("OBSAH4", f"OBSAH{n}")))
    d.xref_set_key(p.xref, "Annots", f"[{' '.join(f'{k} 0 R' for k in x)}]")
    v, out = VDoc.open(_save(d, work / "vlákno.pdf")), str(work / "ven.pdf")
    doc = v.build()
    edits.flatten(doc)                                             # napevno: odpovědi zůstanou lístky, text zvýraznění zmizí
    v.save_as(out, doc=doc)
    assert _in_file(out)[1] == {"OBSAH2", "OBSAH3"}
    annots.delete_annot(v, 0, annots.list_annots(v)[0]["xref"])
    v.save_as(out)
    assert _in_file(out)[1] == set() and not annots.list_annots(v)
    v.undo()
    assert len(annots.list_annots(v)) == 3


def test_notes_without_a_place_that_belong_to_the_document_stay(work):
    """Pole, které na žádné straně není (součty formuláře), a komentář, jehož okénko na straně zůstalo."""
    d = _doc(1)
    note = _new(d, NOTE.replace("OBSAH1", "OBSAH2"))
    popup = _new(d, f"<</Type/Annot/Subtype/Popup/Rect[200 700 300 780]/Open true/Parent {note} 0 R>>")
    field = _new(d, "<</Type/Annot/Subtype/Widget/FT/Tx/T(soucet)/V(OBSAH3)/Rect[0 0 0 0]>>")
    lone = _new(d, "<</Type/Annot/Subtype/Widget/FT/Tx/T(ztraceno)/V(OBSAH4)/Rect[0 0 0 0]>>")
    d.xref_set_key(d.page_xref(0), "Annots", f"[{popup} 0 R]")
    d.xref_set_key(d.page_xref(0), "PieceInfo", f"<</Xyz<</Private {lone} 0 R>>>>")
    d.xref_set_key(d.pdf_catalog(), "AcroForm", f"<</Fields[{field} 0 R]>>")
    v, out = VDoc.open(_save(d, work / "pole.pdf")), str(work / "ven.pdf")
    v.save_as(out)
    assert _in_file(out)[1] == {"OBSAH1", "OBSAH2", "OBSAH3"}
