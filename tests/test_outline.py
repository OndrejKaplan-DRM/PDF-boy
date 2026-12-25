"""Záložky po úpravách stran: nic nesmí zmizet jen proto, že chybí strana nadřazené záložky (D-103)."""
import pymupdf
import pytest

from pdfboy.core import annots, outline, recovery, tools
from pdfboy.core.vdoc import VDoc


def _make(path, toc, pages=6, size=(595, 842), turn=0, crop=None):
    d = pymupdf.open()
    for n in range(pages):
        p = d.new_page(width=size[0], height=size[1])
        p.insert_text((72, 100), f"UNIKAT{n + 1}")
        if crop:
            p.set_cropbox(pymupdf.Rect(*crop))
        p.set_rotation(turn)
    if toc:
        d.set_toc(toc)
    d.save(str(path))
    return str(path)


CONTRACT = [[1, "Smlouva", 1], [2, "Čl. 1", 2], [3, "odst. 1", 2], [2, "Čl. 2", 3], [2, "Čl. 3", 5], [1, "Přílohy", 6]]


@pytest.fixture()
def contract(work):
    return _make(work / "smlouva.pdf", CONTRACT)


def _objects(doc):
    return [x for _level, x in outline._objects(doc)]


def _saved(v, work, rows=None):
    v.save_as(str(work / "ven.pdf"), rows)
    return pymupdf.open("pdf", (work / "ven.pdf").read_bytes())


def _spots(doc):
    """[(název, strana, výška na straně, jak je vidět; None = neuvedená)] přečtené znovu ze souboru."""
    return [(i.title, i.page, None if i.y != i.y else round(i.y)) for _lvl, i in outline._items(doc)]


def _tree(doc):
    """Ověří vazby a počty podle normy (12.3.3) a vrátí {název: Count}."""
    def ref(x, key):
        kind, val = doc.xref_get_key(x, key)
        return int(val.split()[0]) if kind == "xref" else 0
    counts = {}

    def walk(x):
        prev, last, rows, k = 0, 0, 0, ref(x, "First")
        while k:
            assert (ref(k, "Parent"), ref(k, "Prev")) == (x, prev)
            rows += walk(k)
            prev = last = k
            k = ref(k, "Next")
        assert ref(x, "Last") == last
        kind, val = doc.xref_get_key(x, "Count")
        n = int(val) if kind == "int" else 0
        assert abs(n) == rows
        counts[doc.xref_get_key(x, "Title")[1]] = n
        return 1 + (rows if n > 0 else 0)
    walk(ref(doc.pdf_catalog(), "Outlines"))
    return counts


def test_chapters_stay_when_the_page_of_the_main_bookmark_is_deleted(contract, work):
    v = VDoc.open(contract)
    v.delete([0])
    d = _saved(v, work)
    assert d.get_toc() == [[1, "Smlouva", 1], [2, "Čl. 1", 1], [3, "odst. 1", 1], [2, "Čl. 2", 2], [2, "Čl. 3", 4], [1, "Přílohy", 5]]
    _tree(d)
    v.delete([0, 1])                                               # strany 2 a 3: pod „Čl. 1“ nic nezbylo, „Smlouva“ vede dál
    assert _saved(v, work).get_toc() == [[1, "Smlouva", 2], [2, "Čl. 3", 2], [1, "Přílohy", 3]]
    v.delete([1, 2])
    d = _saved(v, work)
    assert d.get_toc() == [] and d.xref_get_key(d.pdf_catalog(), "Outlines")[0] == "null"
    while v.undo():
        pass
    v.rotate([5], 90)
    assert _saved(v, work).get_toc() == CONTRACT


def test_signed_scan_takes_over_the_bookmarks_of_the_replaced_page(contract, work):
    scan = _make(work / "podepsaná.pdf", None, 1)
    v = VDoc.open(contract)
    v.replace(0, scan)
    v.replace(4, scan)
    v.replace(0, _make(work / "druhý.pdf", None, 1))               # vyměněná strana vyměněná ještě jednou
    assert _saved(v, work).get_toc() == CONTRACT
    v.move([0], 6)
    assert _saved(v, work).get_toc()[0] == [1, "Smlouva", 6]
    for _ in range(4):
        v.undo()
    assert not v.dirty and _saved(v, work).get_toc() == CONTRACT


def test_replaced_page_keeps_its_bookmark_after_a_crash(contract, work):
    v = VDoc.open(contract)
    v.replace(0, _make(work / "podepsaná.pdf", None, 1))
    session = recovery.Session(str(work / "nastaveni"))
    session.snapshot("a", v, 0.0)()
    session._lock.close()
    back, _note = recovery.load(recovery.found(str(work / "nastaveni"))[0]["slozka"])
    assert _saved(back, work).get_toc() == CONTRACT


def _with_names(work):
    """Tak píše záložky LaTeX: cíl je jméno a místo na straně je zapsané jinde. K tomu barva, tučné písmo a odkaz na web."""
    d = pymupdf.open(_make(work / "clanek.pdf", [[1, "Úvod", 1], [2, "Metody", 2], [1, "Závěr", 3], [1, "Web", 1]], 3))
    names = ""
    for k, n in ((0, 0), (1, 1), (2, 2)):
        x = _objects(d)[k]
        d.xref_set_key(x, "A", f"<</S/GoTo/D(section.{k + 1})>>")
        names += f"(section.{k + 1})[{d[n].xref} 0 R/XYZ 72 {700 - 100 * k} null]"
    x = _objects(d)
    d.xref_set_key(x[1], "C", "[1 0 0]")
    d.xref_set_key(x[1], "F", "2")
    d.xref_set_key(x[3], "A", "<</S/URI/URI(https://example.com/)>>")
    d.xref_set_key(d.pdf_catalog(), "Names", f"<</Dests<</Names[{names}]>>>>")
    path = str(work / "latex.pdf")
    d.save(path)
    return path


def test_named_targets_survive_an_inserted_file(work):
    path = _with_names(work)
    was = _spots(pymupdf.open(path))
    assert was[:3] == [("Úvod", 0, 142), ("Metody", 1, 242), ("Závěr", 2, 342)]
    v = VDoc.open(path)
    v.insert_file(1, _make(work / "příloha.pdf", [[1, "Obsah přílohy", 2]], 2))
    d = _saved(v, work)
    assert [(lvl, t, n) for lvl, t, n in d.get_toc()] == [
        (1, "Úvod", 1), (2, "Metody", 4), (1, "příloha", 2), (2, "Obsah přílohy", 3), (1, "Závěr", 5), (1, "Web", -1)]
    assert [s for s in _spots(d) if s[0] in ("Úvod", "Metody", "Závěr")] == [("Úvod", 0, 142), ("Metody", 3, 242), ("Závěr", 4, 342)]
    x = _objects(d)
    assert [d.xref_get_key(x[1], k)[1] for k in ("C", "F")] == ["[1 0 0]", "2"] and "example.com" in d.xref_object(x[-1], compressed=1)
    _tree(d)


def test_own_order_and_folding_stay_when_a_file_is_inserted(work):
    d = pymupdf.open(_make(work / "a.pdf", [[1, "Rejstřík", 6], [1, "Kapitola 1", 1], [2, "Oddíl", 2], [3, "Pododdíl", 2], [1, "Kapitola 2", 4]]))
    x = _objects(d)
    d.xref_set_key(x[1], "Count", "1")                             # rozbalená kapitola se sbaleným oddílem
    d.saveIncr()
    v = VDoc.open(d.name)
    v.insert_file(3, _make(work / "vložený.pdf", None, 2))
    out = _saved(v, work)
    assert [t[1:] for t in out.get_toc()] == [["Rejstřík", 8], ["Kapitola 1", 1], ["Oddíl", 2], ["Pododdíl", 2], ["vložený", 4], ["Kapitola 2", 6]]
    counts = _tree(out)
    assert counts["Kapitola 1"] == 1 and counts["Oddíl"] == -1


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_merged_file_keeps_the_height_of_its_bookmarks(work, turn):
    a = _make(work / "a.pdf", None, 1)
    b = _make(work / "b.pdf", [[1, "Místo", 1, {"kind": pymupdf.LINK_GOTO, "to": pymupdf.Point(0, 0), "zoom": 0}]], 2, (500, 800), turn, (50, 60, 400, 700))
    d = pymupdf.open(b)
    d.xref_set_key(_objects(d)[0], "A", "null")
    d.xref_set_key(_objects(d)[0], "Dest", f"[{d[0].xref} 0 R/XYZ 120 650 null]")
    d.saveIncr()
    was = _spots(d)[0]
    v = VDoc()
    v.pages = v._all_pages(v.add_source(a)) + v._all_pages(v.add_source(b))
    out = _saved(v, work)
    assert out.get_toc() == [[1, "a", 1], [1, "b", 2], [2, "Místo", 2]]
    assert _spots(out) == [("a", 0, 0), ("b", 1, 0), ("Místo", 1, was[2])]
    _tree(out)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_new_target_is_the_top_of_the_page_as_it_is_seen(contract, work, turn):
    v = VDoc.open(contract)
    v.rotate([1], turn)
    v.delete([0])
    out = _saved(v, work)
    item = next(outline._items(out))[1]
    assert item.page == 0 and abs(item.x) < 1 and abs(item.y) < 1 and out[0].rotation == turn


def test_text_of_a_deleted_page_does_not_stay_because_of_a_bookmark(contract, work):
    v = VDoc.open(contract)
    v.delete([0, 5])
    d = _saved(v, work)
    streams = b"".join(d.xref_stream(x) or b"" for x in range(1, d.xref_length()) if d.xref_is_stream(x))
    assert "UNIKAT2" in d[0].get_text() and streams.count(b"BT") == 4
    assert sum(d.xref_object(x, compressed=1).count("/Type/Page/") + d.xref_object(x, compressed=1).endswith("/Type/Page>>")
               for x in range(1, d.xref_length())) == 4


def test_splitting_uses_what_the_panel_shows(contract, work):
    v = VDoc.open(contract)
    v.delete([0])
    assert tools.split_groups(v, "bookmarks") == [("01 Smlouva", [0, 1, 2, 3]), ("02 Přílohy", [4])]


def test_panel_shows_what_will_be_saved(win, app, contract):
    tab = win.open_path(contract)
    tab.vdoc.delete([0])
    tab.refresh()
    tree = win.outline.tree
    top = [tree.topLevelItem(k) for k in range(tree.topLevelItemCount())]
    assert [(t.text(0), t.toolTip(0), t.childCount()) for t in top] == [("Smlouva", "strana 1", 3), ("Přílohy", "strana 5", 0)]
    tree.itemClicked.emit(top[1], 0)
    assert tab.view.current == 4


def test_damaged_outline_is_saved_whole(contract, work):
    """Kruh v osnově: MuPDF ji nepřečte a přesun strany kvůli ní dřív skončil chybou."""
    d = pymupdf.open(contract)
    d.xref_set_key(_objects(d)[2], "Next", f"{_objects(d)[0]} 0 R")
    d.saveIncr()
    v = VDoc.open(contract)
    v.move([5], 0)
    v.delete([1])
    d = _saved(v, work)
    assert [t[1:] for t in d.get_toc()] == [["Smlouva", 2], ["Čl. 1", 2], ["odst. 1", 2], ["Čl. 2", 3], ["Čl. 3", 5], ["Přílohy", 1]]
    _tree(d)


def test_bookmarks_go_with_the_copy_when_the_original_is_deleted(contract, work):
    v = VDoc.open(contract)
    v.duplicate([2, 4])                                            # za stranu 5 přibudou kopie stran 3 a 5
    assert _saved(v, work).get_toc() == CONTRACT[:-1] + [[1, "Přílohy", 8]]
    v.delete([2, 4])
    assert _saved(v, work).get_toc() == [[1, "Smlouva", 1], [2, "Čl. 1", 2], [3, "odst. 1", 2], [2, "Čl. 2", 4], [2, "Čl. 3", 5], [1, "Přílohy", 6]]


def test_cut_and_paste_in_one_document_is_a_move(win, app, contract, work):
    """Ctrl+X a Ctrl+V v témže dokumentu: dřív strana přišla o záložky a ze dvou a víc stran vznikl v osnově oddíl se jménem souboru."""
    tab = win.open_path(contract)
    tab.set_organizer(True)
    for rows in ([2], [3, 4]):                                     # dvakrát po sobě, pokaždé jiné strany
        tab.grid.select_rows(rows)
        win.cmd.run("edit.cut")
        tab.grid.select_rows([0])
        win.cmd.run("edit.paste")
    assert [p.index for p in tab.vdoc.pages] == [0, 3, 4, 2, 1, 5] and len(tab.vdoc.sources) == 1
    assert _saved(tab.vdoc, work).get_toc() == [[1, "Smlouva", 1], [2, "Čl. 1", 5], [3, "odst. 1", 5], [2, "Čl. 2", 4], [2, "Čl. 3", 3], [1, "Přílohy", 6]]
    win.cmd.run("edit.paste")                                      # potřetí z téže schránky: strany už v dokumentu jsou, přibudou kopie
    assert tab.vdoc.page_count == 8 and len(tab.vdoc.sources) == 2
    assert len(_saved(tab.vdoc, work).get_toc()) == len(CONTRACT), "kopie do osnovy nic nepřidá"
    while tab.vdoc.undo():
        pass
    assert not tab.vdoc.dirty and _saved(tab.vdoc, work).get_toc() == CONTRACT


def test_pasted_page_is_the_one_that_was_copied(win, app, contract, work):
    """Strana se po zkopírování změnila a smazala: vloží se tak, jak byla při kopírování, a záložky vedou na ni."""
    tab = win.open_path(contract)
    tab.set_organizer(True)
    tab.grid.select_rows([1])
    win.cmd.run("edit.copy")
    annots.note(tab.vdoc, 1, (100, 200), "až po kopii")
    tab.vdoc.delete([1])
    tab.refresh()
    tab.grid.select_rows([0])
    win.cmd.run("edit.paste")
    out = _saved(tab.vdoc, work)
    assert out.get_toc() == CONTRACT and "UNIKAT2" in out[1].get_text() and not list(out[1].annots())


def _rewrite(path, changes: dict[int, dict]):
    """Přepíše klíče záložek podle pořadí v osnově (poškozené a neobvyklé soubory)."""
    d = pymupdf.open(path)
    x = _objects(d)
    for k, keys in changes.items():
        for key, val in keys.items():
            d.xref_set_key(x[k], key, val.replace("STR1", f"{d[0].xref} 0 R"))
    d.saveIncr()
    d.close()


def test_broken_title_does_not_stop_saving(contract, work):
    """Názvy s bajty, které znakem nejsou: vložení a sloučení souboru na nich nesmí skončit chybou."""
    _rewrite(contract, {1: {"Title": "<EFBBBF41FF42>"}, 2: {"Title": "<FEFFD83D0041>"}, 3: {"A": "<</S/URI/URI(https://example.com/\\377)>>", "Dest": "null"}})
    v = VDoc.open(_make(work / "první.pdf", [[1, "Úvod", 1]], 2))
    v.insert_file(2, contract)
    d = _saved(v, work)
    assert [t[0] for t in d.get_toc()] == [1, 1, 2, 3, 4, 3, 3, 2] and d.get_toc()[3][1].startswith("A") and d.get_toc()[3][1].endswith("B")
    _tree(d)


def test_target_written_as_a_page_number(contract, work):
    """Cíl „strana číslo 5“ místo odkazu na stranu: po smazání stran by ukazoval jinam nebo za konec a MuPDF by neukázal ani zbytek."""
    _rewrite(contract, {4: {"A": "null", "Dest": "[4/Fit]"}, 5: {"Dest": "null", "A": "<</S/GoTo/D[5/Fit]>>"}})
    v = VDoc.open(contract)
    v.delete([1, 2])
    d = _saved(v, work)
    assert d.get_toc() == [[1, "Smlouva", 1], [2, "Čl. 3", 3], [1, "Přílohy", 4]]
    _tree(d)


def test_outline_with_a_target_past_the_end_is_kept(contract, work):
    """Jediný cíl za koncem dokumentu nebo odkaz za konec souboru stačí, aby MuPDF neukázal žádnou záložku."""
    _rewrite(contract, {2: {"A": "null", "Dest": "[77/Fit]"}, 5: {"Next": "9999 0 R"}})
    assert pymupdf.open(contract).get_toc() == []
    v = VDoc.open(contract)
    v.move([5], 0)
    d = _saved(v, work)
    assert [t[1:] for t in d.get_toc()] == [["Smlouva", 2], ["Čl. 1", 3], ["odst. 1", -1], ["Čl. 2", 4], ["Čl. 3", 6], ["Přílohy", 1]]


def test_parent_of_a_deleted_page_leads_to_the_first_child_with_a_page(contract, work):
    _rewrite(contract, {1: {"A": "null", "Dest": "(neexistuje)"}, 2: {"A": "null", "Dest": "(neexistuje)"}})
    v = VDoc.open(contract)
    v.delete([0])
    d = _saved(v, work)
    assert d.get_toc()[0] == [1, "Smlouva", 2]                     # na stranu 3 původního dokumentu, kam vede „Čl. 2“
    v.delete([1, 3])
    d = _saved(v, work)
    assert d.get_toc()[0][1:] == ["Smlouva", -1] and d.xref_get_key(_objects(d)[0], "Dest")[0] == "null"


def test_document_joined_from_one_file_keeps_its_own_outline(contract, work):
    v = VDoc()
    v.insert_file(0, contract)
    v.insert_file(6, _make(work / "druhý.pdf", None, 2))
    assert [m.title for m, _row in outline.shown(v)][:2] == ["smlouva", "Smlouva"]
    v.delete([6, 7])
    assert [(m.title, row + 1) for m, row in outline.shown(v)] == [tuple(t[1:]) for t in CONTRACT] and _saved(v, work).get_toc() == CONTRACT
