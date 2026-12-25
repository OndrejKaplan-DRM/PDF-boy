"""Úpravy osnovy: přidat, přejmenovat, přesunout, smazat a nově zamířit záložku (D-104)."""
import pymupdf
import pytest

from pdfboy.core import outline, outline_edit, recovery
from pdfboy.core.vdoc import VDoc

CONTRACT = [[1, "Smlouva", 1], [2, "Čl. 1", 2], [3, "odst. 1", 2], [2, "Čl. 2", 3], [1, "Přílohy", 6]]


def _make(path, toc=CONTRACT, pages=6, turn=0, crop=None):
    d = pymupdf.open()
    for n in range(pages):
        p = d.new_page()
        p.insert_text((72, 100), f"UNIKAT{n + 1}")
        if crop:
            p.set_cropbox(pymupdf.Rect(*crop))
        p.set_rotation(turn)
    if toc:
        d.set_toc(toc)
    d.save(str(path))
    return str(path)


@pytest.fixture()
def doc(work):
    return VDoc.open(_make(work / "smlouva.pdf"))


def _toc(v):
    return [(m.level, m.title, row + 1) for m, row in outline.shown(v)]


def _saved(v, work):
    """Osnova z uloženého souboru, přečtená znovu; musí být stejná jako v panelu."""
    out = str(work / "ven.pdf")
    v.save_as(out)
    now = _toc(VDoc.open(out))
    assert now == _toc(v)
    return now


def _file(work):
    return pymupdf.open("pdf", (work / "ven.pdf").read_bytes())


def test_new_bookmark_takes_its_place_by_position(doc, work):
    assert outline_edit.add(doc, "Čl. 3", 4, (0, 300)) == 4        # za Čl. 2, na stejnou úroveň
    assert outline_edit.add(doc, "  mezi \n nimi ", 1, (0, 50)) == 3      # za odst. 1 na téže straně
    assert _saved(doc, work) == [(1, "Smlouva", 1), (2, "Čl. 1", 2), (3, "odst. 1", 2), (3, "mezi nimi", 2), (2, "Čl. 2", 3),
                                 (2, "Čl. 3", 5), (1, "Přílohy", 6)]
    outline_edit.add(doc, "", 0, (0, 500))                         # pod Smlouvu, protože ta podřízené má
    assert _saved(doc, work)[1] == (2, "Strana 1", 1)
    assert outline_edit.add(doc, "a", 5, (0, 10), under=6) == 7    # pod Čl. 3
    assert _saved(doc, work)[6:8] == [(2, "Čl. 3", 5), (3, "a", 6)]
    for _ in range(4):
        doc.undo()
    assert _toc(doc) == [tuple(r) for r in CONTRACT] and doc.marks is None and not doc.dirty


def test_first_bookmark_of_a_document_without_any(work):
    v = VDoc.open(_make(work / "bez.pdf", None))
    outline_edit.add(v, "Druhá", 3, (0, 0))
    outline_edit.add(v, "První", 0, (0, 0))
    assert _saved(v, work) == [(1, "První", 1), (1, "Druhá", 4)] and v.dirty
    d = _file(work)
    assert d.xref_get_key(int(d.xref_get_key(d.pdf_catalog(), "Outlines")[1].split()[0]), "Count")[1] == "2"


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("more", [0, 90])
@pytest.mark.parametrize("crop", [None, (50, 60, 500, 700)])
def test_bookmark_leads_to_the_place_that_was_seen(work, turn, more, crop):
    """Výška na straně, jak je vidět, po uložení sedí i na otočené a oříznuté straně a cíl je u levého okraje."""
    v = VDoc.open(_make(work / "o.pdf", None, 2, turn, crop))
    v.rotate([1], more)
    seen = pymupdf.Point(30, 200)
    outline_edit.add(v, "tady", 1, seen * ~v.to_view(1))
    v.save_as(str(work / "ven.pdf"))
    w = VDoc.open(str(work / "ven.pdf"))
    (m, row), = outline.shown(w)
    high = w.page_size(1)[1]
    assert row == 1 and abs(outline_edit.height(w, m, 1) * high - 200) < 1 and abs(outline_edit.height(v, outline.shown(v)[0][0], 1) * high - 200) < 1
    assert abs((pymupdf.Point(m.at) * ~w.load(1).rotation_matrix * w.to_view(1)).x) < 1


def test_renamed_and_aimed_bookmark_keeps_its_looks(work):
    d = pymupdf.open(_make(work / "a.pdf"))
    x = outline._objects(d)[1][1]
    d.xref_set_key(x, "C", "[1 0 0]")
    d.xref_set_key(x, "F", "3")
    d.save(str(work / "b.pdf"))
    v = VDoc.open(str(work / "b.pdf"))
    assert outline_edit.rename(v, 1, "Článek\tprvní") and not outline_edit.rename(v, 1, "Článek první") and not outline_edit.rename(v, 1, "  ")
    outline_edit.aim(v, 1, 3, (0, 400))
    assert _saved(v, work)[1] == (2, "Článek první", 4)
    out = _file(work)
    x = outline._objects(out)[1][1]
    assert out.xref_get_key(x, "F")[1] == "3" and out.xref_get_key(x, "C")[1] == "[1 0 0]"
    assert next(m for m, _r in outline.shown(v) if m.title == "odst. 1").level == 3
    v.undo()
    assert _saved(v, work)[1] == (2, "Článek první", 2)
    v.redo()
    assert _saved(v, work)[1] == (2, "Článek první", 4)


def test_web_bookmark_can_be_aimed_at_a_page(work):
    d = pymupdf.open(_make(work / "a.pdf"))
    x = outline._objects(d)[4][1]
    d.xref_set_key(x, "Dest", "null")
    d.xref_set_key(x, "A", "<</S/URI/URI(https://priklad.cz)>>")
    d.save(str(work / "web.pdf"))
    v = VDoc.open(str(work / "web.pdf"))
    assert outline.shown(v)[4][0].web == "https://priklad.cz"
    outline_edit.rename(v, 4, "Web")
    assert _saved(v, work)[4] == (1, "Web", 0) and outline.shown(VDoc.open(str(work / "ven.pdf")))[4][0].web == "https://priklad.cz"
    outline_edit.aim(v, 4, 2, (0, 0))
    assert _saved(v, work)[4] == (1, "Web", 3) and outline.shown(v)[4][0].web is None


def test_deleted_bookmark_takes_what_is_under_it(doc, work):
    assert outline_edit.remove(doc, 1) == 2
    assert _saved(doc, work) == [(1, "Smlouva", 1), (2, "Čl. 2", 3), (1, "Přílohy", 6)]
    assert outline_edit.remove(doc, 0) == 2 and outline_edit.remove(doc, 0) == 1
    assert _saved(doc, work) == []
    d = _file(work)
    assert d.xref_get_key(d.pdf_catalog(), "Outlines")[0] == "null"
    for _ in range(3):
        doc.undo()
    assert _saved(doc, work) == [tuple(r) for r in CONTRACT]


def test_moves_keep_the_tree_whole(doc, work):
    assert outline_edit.move(doc, 1, 4, 2) == 2                    # Čl. 1 i s odstavcem za Čl. 2
    assert _saved(doc, work) == [(1, "Smlouva", 1), (2, "Čl. 2", 3), (2, "Čl. 1", 2), (3, "odst. 1", 2), (1, "Přílohy", 6)]
    assert outline_edit.move(doc, 4, 0, 1) == 0                    # Přílohy na začátek
    assert outline_edit.move(doc, 0, 3, 2) == 2                    # a mezi články
    assert _saved(doc, work) == [(1, "Smlouva", 1), (2, "Čl. 2", 3), (2, "Přílohy", 6), (2, "Čl. 1", 2), (3, "odst. 1", 2)]
    before = _toc(doc)
    for k, at, level in ((0, 3, 2), (3, 4, 4), (3, 3, 2), (2, 1, 3), (1, 3, 4), (4, 0, 2), (1, 5, 0)):       # do sebe, nikam, mimo úrovně
        assert outline_edit.move(doc, k, at, level) == -1
    assert outline_edit.move(doc, 2, 3, 1) == -1                   # vzala by si Čl. 1, který pod ni nepatří
    assert _toc(doc) == before


def test_steps_from_the_menu(doc, work):
    assert outline_edit.step(doc, 3, "up") == 1 and _toc(doc)[1:3] == [(2, "Čl. 2", 3), (2, "Čl. 1", 2)]
    assert outline_edit.step(doc, 1, "down") == 3 and _toc(doc) == [tuple(r) for r in CONTRACT]
    assert outline_edit.step(doc, 3, "in") == 3 and _toc(doc)[3] == (3, "Čl. 2", 3)      # pod Čl. 1, za odst. 1
    assert outline_edit.step(doc, 3, "out") == 3 and _toc(doc) == [tuple(r) for r in CONTRACT]
    assert outline_edit.step(doc, 1, "out") == 2 and _toc(doc)[1:4] == [(2, "Čl. 2", 3), (1, "Čl. 1", 2), (2, "odst. 1", 2)]
    for k, way in ((0, "up"), (0, "in"), (0, "out"), (4, "down"), (1, "up"), (1, "down"), (1, "in")):
        assert outline_edit.step(doc, k, way) == -1
    _saved(doc, work)


def test_edited_outline_follows_the_pages(doc, work):
    outline_edit.add(doc, "Nová", 4, (0, 100))
    doc.delete([4])
    assert (2, "Nová", 5) not in _saved(doc, work) and "Nová" not in str(_toc(doc))
    doc.undo()
    assert (2, "Nová", 5) in _saved(doc, work)
    doc.move([4], 0)
    assert (2, "Nová", 1) in _saved(doc, work)
    other = _make(work / "dodatek.pdf", [[1, "Dodatek 1", 2]], 3)
    doc.insert_file(6, other)                                      # vložený soubor se do upravené osnovy přidá jako do každé jiné
    assert _saved(doc, work)[-2:] == [(1, "dodatek", 7), (2, "Dodatek 1", 8)]
    outline_edit.remove(doc, len(_toc(doc)) - 2)
    assert "odatek" not in str(_saved(doc, work))                  # smazaná se sama nevrátí
    out = str(work / "vytah.pdf")
    doc.save_as(out, [0, 1])
    assert _toc(VDoc.open(out)) == [(1, "Smlouva", 2), (2, "Nová", 1)]


def test_edited_outline_of_joined_files(work):
    v = VDoc()
    for name in ("a", "b"):
        v.insert_file(v.page_count, _make(work / f"{name}.pdf", [[1, f"Kapitola {name}", 2]], 2))
    assert _toc(v) == [(1, "a", 1), (2, "Kapitola a", 2), (1, "b", 3), (2, "Kapitola b", 4)]
    outline_edit.rename(v, 0, "Smlouva")
    outline_edit.step(v, 2, "in")
    assert _saved(v, work) == [(1, "Smlouva", 1), (2, "Kapitola a", 2), (2, "b", 3), (3, "Kapitola b", 4)]


def test_crash_brings_the_edited_outline_back(tmp_path, doc, work):
    outline_edit.add(doc, "Nová", 4, (0, 100))
    outline_edit.rename(doc, 0, "Smlouva o dílo")
    s = recovery.Session(str(tmp_path))
    s.snapshot("k1", doc, 0)()
    s._lock.close()
    note, = recovery.found(str(tmp_path))
    v, _note = recovery.load(note["slozka"])
    assert v.marks == doc.marks and _saved(v, work) == _toc(doc)


def test_leaf_that_got_children_is_open(doc, work):
    outline_edit.add(doc, "pod", 5, (0, 300), under=4)
    v = VDoc.open((_saved(doc, work), str(work / "ven.pdf"))[1])
    assert [(m.title, m.shut) for m, _r in outline.shown(v)][4:] == [("Přílohy", False), ("pod", False)]


def test_long_title_is_cut_at_a_word():
    assert outline_edit.neat("a\n b\t") == "a b" and len(outline_edit.neat("slovo " * 99)) <= outline_edit.LONGEST + 1
    assert outline_edit.neat("slovo " * 99).endswith("slovo…")
