"""Testy jádra na vygenerovaných PDF."""
import os

import pymupdf
import pytest

from pdfboy.core import compare, docinfo, ranges, safeio, search, tools
from pdfboy.core.vdoc import NeedsPassword, PageRef, VDoc, WrongPassword


def marks(path_or_doc, password=None):
    """Seznam značek UNIKATnnnn po stranách – pořadí stran po operaci."""
    doc = pymupdf.open(path_or_doc) if isinstance(path_or_doc, str) else path_or_doc
    if doc.needs_pass:
        assert doc.authenticate(password or "")
    out = []
    for p in doc:
        t = p.get_text()
        out.append(int(t.split("UNIKAT")[1][:4]) if "UNIKAT" in t else None)
    return out


def test_ranges():
    assert ranges.parse("1-3, 5, 8-", 10) == [0, 1, 2, 4, 7, 8, 9]
    assert ranges.parse("-2", 5) == [0, 1]
    assert ranges.parse("5-3", 5) == [4, 3, 2]
    assert ranges.parse("liché", 5) == [0, 2, 4]
    assert ranges.parse("", 3) == [0, 1, 2]
    assert ranges.fmt([0, 1, 2, 4, 7, 8]) == "1-3, 5, 8-9"
    with pytest.raises(ValueError):
        ranges.parse("7", 5)


def test_open_and_sizes(pdfs):
    v = VDoc.open(pdfs["ruzne"])
    assert v.page_count == 5 and not v.dirty and v.is_identity()
    assert [round(x) for x in v.page_size(0)] == [595, 842]
    assert [round(x) for x in v.page_size(1)] == [842, 595]
    assert [round(x) for x in v.page_size(4)] == [842, 595]      # stránka s /Rotate 90
    v.rotate([0], 90)
    assert [round(x) for x in v.page_size(0)] == [842, 595] and v.dirty
    v.close()


def test_page_ops_and_undo(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    assert v.move([0, 1], 12) == [10, 11]
    v.delete([0])
    v.rotate([0], 270)
    v.duplicate([1])
    v.reverse([2, 3])
    out = str(tmp_path / "ops.pdf")
    v.save_as(out)
    exp = [4, 5, 6, 5, 7, 8, 9, 10, 11, 12, 1, 2]
    assert marks(out) == exp
    d = pymupdf.open(out)
    assert d[0].rotation == 270 and d[1].rotation == 0
    assert "UNIKAT0004" in d[0].get_text()
    for _ in range(5):
        assert v.undo()
    assert v.undo() is None and v.is_identity() and not v.dirty
    assert v.redo() == "Přesun stránek"
    assert marks(v.build()) == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2]
    with pytest.raises(ValueError):
        v.delete(range(v.page_count))
    v.close()


def test_original_untouched(pdfs, tmp_path):
    before = open(pdfs["text"], "rb").read()
    v = VDoc.open(pdfs["text"])
    v.delete([0, 1, 2])
    v.rotate([0], 90)
    v.save_as(str(tmp_path / "x.pdf"))
    v.close()
    assert open(pdfs["text"], "rb").read() == before
    assert not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_select_keeps_toc_and_text(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    v.delete([1, 2])                       # zmizí strana s „Oddíl 1.1“
    out = str(tmp_path / "toc.pdf")
    v.save_as(out)
    d = pymupdf.open(out)
    titles = [t[1] for t in d.get_toc()]
    assert "Úvod" in titles and "Kapitola druhá" in titles and "Oddíl 1.1" not in titles
    assert [t for t in d.get_toc() if t[1] == "Kapitola druhá"][0][2] == 2
    assert "žluťoučký" in d[0].get_text()
    v.close()


def test_merge_with_images_and_toc(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    v.insert_file(2, pdfs["druhy"])
    v.insert_file(v.page_count, pdfs["png"])
    v.insert_file(0, pdfs["jpg"], fit_a4=True)
    assert v.page_count == 12 + 5 + 2
    out = str(tmp_path / "merge.pdf")
    v.save_as(out)
    d = pymupdf.open(out)
    assert d.page_count == 19
    assert [round(x) for x in (d[0].rect.width, d[0].rect.height)] == [595, 842]
    assert marks(d)[1:8] == [1, 2, 1, 2, 3, 4, 5]
    titles = [t[1] for t in d.get_toc()]
    assert "text" in titles and "druhý dokument" in titles and "Kapitola druhá" in titles
    assert len(d[18].get_images()) == 1
    v.close()


def test_replace_page_and_extract(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    v.replace(11, pdfs["png"])
    out = str(tmp_path / "rep.pdf")
    v.save_as(out)
    d = pymupdf.open(out)
    assert d.page_count == 12 and len(d[11].get_images()) == 1 and marks(d)[:11] == list(range(1, 12))
    ex = str(tmp_path / "ex.pdf")
    v.save_as(ex, [0, 3, 4])
    assert marks(ex) == [1, 4, 5]
    v.close()


def test_passwords(pdfs, tmp_path):
    with pytest.raises(NeedsPassword):
        VDoc.open(pdfs["heslo"])
    with pytest.raises(WrongPassword):
        VDoc.open(pdfs["heslo"], "spatne")
    v = VDoc.open(pdfs["heslo"], "tajne")
    keep = str(tmp_path / "keep.pdf")
    v.rotate([0], 90)
    v.save_as(keep)
    d = pymupdf.open(keep)
    assert d.needs_pass and d.authenticate("tajne") and d[0].rotation == 90
    tools.remove_password(v)
    free = str(tmp_path / "free.pdf")
    v.save_as(free)
    assert not pymupdf.open(free).needs_pass
    v.close()
    v = VDoc.open(pdfs["text"])
    tools.set_password(v, "abc", "majitel", tools.perm_mask(copy=False))
    locked = str(tmp_path / "locked.pdf")
    v.save_as(locked)
    d = pymupdf.open(locked)
    assert d.needs_pass and d.authenticate("abc") and not d.permissions & pymupdf.PDF_PERM_COPY
    assert d.permissions & pymupdf.PDF_PERM_PRINT
    v.close()


def test_corrupt_does_not_crash(pdfs):
    try:
        v = VDoc.open(pdfs["vadny"])
        assert v.page_count >= 0
        v.close()
    except Exception as e:                  # srozumitelná chyba je v pořádku, pád ne
        assert str(e)


def test_metadata(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    assert tools.current_meta(v)["author"] == "Tester Testovič"
    tools.set_meta(v, {"title": "Nový název", "author": ""})
    a = str(tmp_path / "m1.pdf")
    v.save_as(a)
    md = pymupdf.open(a).metadata
    assert md["title"] == "Nový název" and not md["author"]
    tools.clean_meta(v)
    b = str(tmp_path / "m2.pdf")
    v.save_as(b)
    d = pymupdf.open(b)
    assert not any(d.metadata.get(k) for k in ("title", "author", "subject", "keywords", "creator", "producer"))
    assert not d.get_xml_metadata()
    assert b"Tester" not in open(b, "rb").read()
    v.close()


def test_shrink(pdfs):
    v = VDoc.open(pdfs["sken"])
    size = os.path.getsize(pdfs["sken"])
    data = tools.shrink_bytes(v.build(), 96, 50)
    assert len(data) < size * 0.5
    d = pymupdf.open("pdf", data)
    assert d.page_count == 3 and len(d[0].get_images()) == 1
    target = size // 6
    data2, step, ok = tools.shrink_to_target(v.build, target)
    assert ok and len(data2) <= target and step[0] is not None
    v.close()
    t = VDoc.open(pdfs["text"])
    fp = tools.text_fingerprint(t.sources[0].doc)
    data3 = tools.shrink_bytes(t.build(), 96, 50)
    assert tools.text_fingerprint(pymupdf.open("pdf", data3)) == fp      # text se zmenšením nezmění
    t.close()


def test_split(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    g = tools.split_groups(v, "each", "5")
    assert [len(i) for _, i in g] == [5, 5, 2]
    files = tools.split_to_folder(v, g, str(tmp_path / "s1"), "text")
    assert [pymupdf.open(f).page_count for f in files] == [5, 5, 2]
    g = tools.split_groups(v, "ranges", "1-2; 5, 7-8")
    assert [i for _, i in g] == [[0, 1], [4, 6, 7]]
    g = tools.split_groups(v, "bookmarks")
    assert [len(i) for _, i in g] == [3, 5, 4]
    v.close()


def test_export(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    v.rotate([1], 90)
    files = tools.export_images(v, [0, 1], str(tmp_path / "img"), "text", "png", 72)
    a, b = (pymupdf.Pixmap(f) for f in files)
    assert (a.width, a.height) == (595, 842) and (b.width, b.height) == (842, 595)
    jpg = tools.export_images(v, [0], str(tmp_path / "img"), "text", "jpg", 100)
    assert jpg[0].endswith(".jpg") and os.path.getsize(jpg[0]) > 1000
    txt = str(tmp_path / "t.txt")
    tools.export_text(v, [0, 2], txt)
    s = open(txt, encoding="utf-8").read()
    assert "UNIKAT0001" in s and "UNIKAT0003" in s and "UNIKAT0002" not in s and "žluťoučký" in s
    v.close()
    out = str(tmp_path / "zobr.pdf")
    assert tools.images_to_pdf([pdfs["png"], pdfs["jpg"]], out) == 2


def test_search(pdfs):
    d = pymupdf.open(pdfs["text"])
    assert len(search.find_on_page(d[0], "žluťoučký")) >= 4
    assert len(search.find_on_page(d[0], "ZLUTOUCKY")) == 0
    assert len(search.find_on_page(d[0], "zlutoucky kun", accents=True)) >= 4
    assert len(search.find_on_page(d[0], "kůň", whole=True)) >= 4
    assert len(search.find_on_page(d[0], "ků", whole=True)) == 0
    assert len(search.find_on_page(d[0], "strana", case=True)) == 0 and search.find_on_page(d[0], "Strana", case=True)
    hits = search.search_file(pdfs["text"], "unikat0007")
    assert [h[0] for h in hits] == [6] and "UNIKAT0007" in hits[0][1]
    assert search.search_file(pdfs["heslo"], "x") is None
    folder = os.path.dirname(pdfs["text"])
    assert pdfs["text"] in search.list_pdfs(folder)


def test_compare(pdfs, tmp_path):
    v = VDoc.open(pdfs["text"])
    v.delete([4])
    v.replace(0, pdfs["druhy"], 4)        # první strana má jiný text
    out = str(tmp_path / "nova.pdf")
    v.save_as(out)
    v.close()
    res = compare.compare_docs(pymupdf.open(pdfs["text"]), pymupdf.open(out))
    states = [p[2] for p in res["pairs"]]
    assert states.count("změněno") == 1 and states.count("jen ve staré") == 1 and states.count("stejné") == 10
    assert 0.5 < res["pairs"][0][3] < 1.0
    same = compare.compare_docs(pymupdf.open(pdfs["text"]), pymupdf.open(pdfs["text"]))
    assert "shodný" in same["summary"]
    assert ("+", "nové") in compare.word_diff("staré slovo zde", "nové slovo zde")


def test_docinfo(pdfs):
    d = pymupdf.open(pdfs["ruzne"])
    sec = dict(docinfo.collect(d, pdfs["ruzne"], deep=True))
    doc = dict(sec["Dokument"])
    assert doc["Počet stran"] == "5" and "smíšené" in doc["Rozměry stran"] and "A0" in doc["Rozměry stran"]
    assert "Co zabírá místo" in sec
    assert "sken bez textu" in dict(dict(docinfo.collect(pymupdf.open(pdfs["sken"]), pdfs["sken"]))["Dokument"])["Textová vrstva"]
    assert docinfo.format_name(595, 842) == "210 × 297 mm (A4 na výšku)"
    assert docinfo.pdf_date("D:20261207004500+01'00'") == "2026-12-07 00:45:00 +01:00"
    f = dict(dict(docinfo.collect(pymupdf.open(pdfs["formular"]), pdfs["formular"]))["Zabezpečení a obsah"])
    assert f["Formulářová pole"] != "žádná"
    a = dict(dict(docinfo.collect(pymupdf.open(pdfs["priloha"]), pdfs["priloha"]))["Zabezpečení a obsah"])
    assert a["Přílohy"] == "1"
    e = pymupdf.open(pdfs["heslo"])
    e.authenticate("tajne")
    s = dict(dict(docinfo.collect(e, pdfs["heslo"]))["Zabezpečení a obsah"])
    assert "AES" in s["Šifrování"] and "kopírování" in s["Zakázáno"]


def test_safeio(tmp_path):
    p = str(tmp_path / "a.pdf")
    safeio.atomic_write_bytes(p, b"jedna")
    assert safeio.unique_path(p).endswith("a (2).pdf")
    assert safeio.copy_name(p).endswith("a (upraveno).pdf")
    bak = safeio.backup(p)
    assert open(bak, "rb").read() == b"jedna"
    with pytest.raises(ZeroDivisionError):
        safeio.atomic_write(p, lambda tmp: 1 / 0)
    assert open(p, "rb").read() == b"jedna"                       # nezdařený zápis originál nepoškodí
    assert safeio.human_size(1536) == "1,50 kB" and safeio.human_size(5 * 1024 ** 2) == "5,00 MB"


def test_big_doc_speed(pdfs):
    import time
    t = time.perf_counter()
    v = VDoc.open(pdfs["velky"])
    sizes = [v.page_size(i) for i in range(v.page_count)]
    dt = time.perf_counter() - t
    assert v.page_count == 1200 and len(sizes) == 1200 and dt < 2.0
    v.move(range(600, 1200), 0)
    assert marks(v.build())[:2] == [601, 602]
    v.close()
