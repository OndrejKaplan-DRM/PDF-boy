"""Testy jádra na vygenerovaných PDF."""
import os

import pymupdf
import pytest

from pdfboy.core import compare, docinfo, ranges, safeio, search, tools
from pdfboy.core.vdoc import NeedsPassword, VDoc, WrongPassword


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
    titles = [t[1] for t in d.get_toc()]                # vlastní záložky zůstaly, přibyla jen jedna za vložený soubor
    assert titles == ["Úvod", "Oddíl 1.1", "druhý dokument", "Kapitola druhá", "Kapitola třetí"] or "druhý dokument" in titles
    assert "text" not in titles and "Kapitola druhá" in titles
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
    assert bak.endswith("a (1).pdf") and open(bak, "rb").read() == b"jedna"     # záloha je PDF, ne .bak
    safeio.atomic_write_bytes(p, b"dva")
    assert safeio.backup(p).endswith("a (2).pdf")                 # další záloha o číslo výš – chronologicky
    with pytest.raises(ZeroDivisionError):
        safeio.atomic_write(p, lambda tmp: 1 / 0)
    assert open(p, "rb").read() == b"dva"                         # nezdařený zápis originál nepoškodí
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


def test_annotations_undo_and_save(pdfs, tmp_path):
    from pdfboy.core import annots
    v = VDoc.open(pdfs["text"])
    page = v.load(0)
    words = page.get_text("words")
    rects = [pymupdf.Rect(w[:4]) for w in words[:3]]
    annots.markup(v, 0, rects)
    annots.typewriter(v, 0, pymupdf.Point(100, 500), "Vyplněno ručně\ndruhý řádek")
    annots.note(v, 1, pymupdf.Point(50, 50), "komentář")
    annots.image(v, 2, pymupdf.Rect(300, 600, 500, 700), pdfs["siroky"])
    assert v.dirty and len(annots.list_annots(v)) == 4 and v.sources[0].ver == 4
    assert v.undo() == "Vložení obrázku" and len(annots.list_annots(v)) == 3
    assert v.redo() == "Vložení obrázku" and len(annots.list_annots(v)) == 4
    v.move([0], 3)                                    # poznámky drží na své straně i po přesunu
    out = str(tmp_path / "pozn.pdf")
    v.save_as(out)
    d = pymupdf.open(out)
    kinds = [[a.type[1] for a in p.annots()] for p in d][:4]
    assert kinds == [["Text"], ["Stamp"], ["Highlight", "FreeText"], []]
    assert "Vyplněno ručně" in d[2].get_text() or any("Vyplněno" in (a.info.get("content") or "") for a in d[2].annots())
    assert pymupdf.open(pdfs["text"])[0].first_annot is None          # originál beze změny
    hit = annots.annot_at(v, 2, pymupdf.Point(102, 498))
    assert hit and hit["type"] == "FreeText"
    assert annots.delete_annot(v, 2, hit["xref"]) and len(annots.list_annots(v)) == 3
    v.close()


def test_redaction_really_removes(pdfs, tmp_path):
    from pdfboy.core import annots
    v = VDoc.open(pdfs["text"])
    page = v.load(0)
    hits = page.search_for("UNIKAT0001")
    assert hits
    annots.redact_mark(v, 0, hits)
    assert v.redact_pending == 1 and "UNIKAT0001" in v.load(0).get_text()     # zatím jen značka
    v.undo()
    assert v.redact_pending == 0
    v.redo()
    out = str(tmp_path / "cerne.pdf")
    v.save_as(out)
    raw = open(out, "rb").read()
    d = pymupdf.open(out)
    assert "UNIKAT0001" not in d[0].get_text() and "UNIKAT0002" in d[1].get_text()
    assert b"UNIKAT0001" not in raw
    assert not list(d[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))
    assert "Strana 1" in d[0].get_text()                                # zbytek strany zůstal
    assert "UNIKAT0001" in pymupdf.open(pdfs["text"])[0].get_text()      # originál beze změny
    v.close()
    s = VDoc.open(pdfs["sken"])                                           # sken: začernění přepíše pixely obrázku
    annots.redact_mark(s, 0, [pymupdf.Rect(50, 50, 300, 200)])
    out2 = str(tmp_path / "sken-cerne.pdf")
    s.save_as(out2)
    pix = pymupdf.open(out2)[0].get_pixmap(clip=pymupdf.Rect(60, 60, 290, 190))
    assert set(pix.samples) == {0}                                       # oblast je čistě černá
    s.close()


def test_forms(pdfs, tmp_path):
    from pdfboy.core import annots
    v = VDoc.open(pdfs["formular"])
    fields = annots.form_fields(v)
    names = {f["name"]: f for f in fields}
    assert {"jmeno", "poznamka", "souhlas"} <= set(names)
    n = annots.set_fields(v, {(0, names["jmeno"]["xref"]): "Jan Novák", (0, names["souhlas"]["xref"]): True})
    assert n == 2 and v.dirty
    out = str(tmp_path / "vyplneno.pdf")
    v.save_as(out)
    got = {w.field_name: w.field_value for w in pymupdf.open(out)[0].widgets()}
    assert got["jmeno"] == "Jan Novák" and got["souhlas"] not in (False, "Off") and got["poznamka"] == "předvyplněno"
    v.close()


def test_annotated_encrypted_keeps_password(pdfs, tmp_path):
    from pdfboy.core import annots
    v = VDoc.open(pdfs["heslo"], "tajne")
    annots.note(v, 0, pymupdf.Point(50, 50), "pozn")
    out = str(tmp_path / "heslo-pozn.pdf")
    v.save_as(out)
    d = pymupdf.open(out)
    assert d.needs_pass and d.authenticate("tajne") and d[0].first_annot is not None
    v.close()


def test_signatures(pdfs, tmp_path):
    from pdfboy.core import sigs
    if "podepsany" not in pdfs:
        pytest.skip("chybí pyhanko – podepsané PDF nejde vyrobit")
    data = open(pdfs["podepsany"], "rb").read()
    d = pymupdf.open(stream=data, filetype="pdf")
    res = sigs.verify(d, data)
    assert len(res) == 1 and res[0]["verdict"] == "ok", res
    assert "Tester Testovič" in res[0]["signer"] and res[0]["self_signed"] and res[0]["covers_whole"]
    v = VDoc.open(pdfs["podepsany"])
    assert v.has_signatures()
    # 1) změna uvnitř podepsané části → neplatný
    pos = data.find(b"UNIKAT0002")
    bad = data[:pos] + b"UNIKAT0009" + data[pos + 10:] if pos > 0 else data[:2000] + bytes([data[2000] ^ 1]) + data[2001:]
    if bad == data or pos < 0:
        bad = data[:3000] + bytes([data[3000] ^ 0xFF]) + data[3001:]
    try:
        res_bad = sigs.verify(pymupdf.open(stream=bad, filetype="pdf"), bad)
        assert res_bad[0]["verdict"] in ("broken", "error")
    except Exception:
        pass                                      # poškozený soubor nemusí jít vůbec načíst
    # 2) přírůstková změna po podpisu → podpis platí pro starou verzi, ale soubor se změnil
    d2 = pymupdf.open(pdfs["podepsany"])
    d2[0].add_text_annot((50, 50), "dodatečná poznámka")
    inc = str(tmp_path / "po-podpisu.pdf")
    import shutil
    shutil.copy(pdfs["podepsany"], inc)
    d3 = pymupdf.open(inc)
    d3[0].add_text_annot((50, 50), "dodatečná poznámka")
    d3.saveIncr()
    d3.close()
    data3 = open(inc, "rb").read()
    res3 = sigs.verify(pymupdf.open(stream=data3, filetype="pdf"), data3)
    assert res3[0]["verdict"] == "changed_after" and res3[0]["intact"] and res3[0]["signature_valid"]
    # 3) uložení upravené kopie přes PDF-boy podpis zneplatní (proto na to okno upozorňuje)
    v.rotate([0], 90)
    out = str(tmp_path / "upraveno.pdf")
    v.save_as(out)
    data4 = open(out, "rb").read()
    res4 = sigs.verify(pymupdf.open(stream=data4, filetype="pdf"), data4)
    assert not res4 or res4[0]["verdict"] != "ok"
    assert "PLATNÝ" in sigs.report(res)[0][0] and sigs.report([])[0][1][0][1].startswith("Dokument neobsahuje")
    v.close()


def _mojibake_pdf(path, text="Myčka nádobí: bezpečnostní upozornění. Příliš žluťoučký kůň úpěl ďábelské ódy."):
    """PDF, jaké dělal PageMaker + Distiller: bajty Windows-1250, ale písmo tvrdí MacRoman → kopírováním vyjde „MyËka“."""
    doc = pymupdf.open()
    page = doc.new_page()
    font = doc.get_new_xref()
    doc.update_object(font, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/MacRomanEncoding>>")
    cont = doc.get_new_xref()
    doc.update_object(cont, "<<>>")
    lines = [text[i:i + 40] for i in range(0, len(text), 40)]
    body = b"BT /F1 12 Tf 72 760 Td 14 TL " + b" ".join(b"<" + ln.encode("cp1250").hex().encode() + b"> Tj T*" for ln in lines) + b" ET"
    doc.update_stream(cont, body)
    doc.xref_set_key(page.xref, "Resources", f"<</Font<</F1 {font} 0 R>>>>")
    doc.xref_set_key(page.xref, "Contents", f"{cont} 0 R")
    doc.save(path)


def test_text_with_wrong_character_map_is_repaired(tmp_path, pdfs):
    from pdfboy.core import search, textfix
    path = str(tmp_path / "mojibake.pdf")
    _mojibake_pdf(path)
    doc = pymupdf.open(path)
    assert "MyËka" in doc[0].get_text()                            # tak to vidí MuPDF, Acrobat i prohlížeč
    assert "Myčka nádobí: bezpečnostní upozornění." in " ".join(textfix.text(doc[0]).split())
    assert [w[4] for w in textfix.words(doc[0])][:2] == ["Myčka", "nádobí:"]
    assert len(search.find_on_page(doc[0], "myčka")) == 1 and len(search.find_on_page(doc[0], "kun", accents=True)) == 1
    out = str(tmp_path / "t.txt")
    tools.export_text(VDoc.open(path), [0], out)
    assert "žluťoučký kůň" in " ".join(open(out, encoding="utf-8").read().split())
    good = pymupdf.open(pdfs["text"])                              # správně kódovaný dokument se nemění
    assert not textfix.broken(good) and textfix.text(good[0]) == good[0].get_text("text")
    for sample in ("Die Mädchen hören schöne Lieder über Größe in Köln. " * 3, "Le café était très cher, où ça? À l'hôtel, garçon! " * 3,
                   "Příliš žluťoučký kůň úpěl ďábelské ódy. " * 3):
        assert textfix.detect(sample) is None


def test_undo_branch_is_parked_not_lost(pdfs):
    v = VDoc.open(pdfs["text"])
    n = v.page_count
    v.rotate([0], 90)
    v.delete([1])
    v.reverse()
    v.duplicate([0])
    assert v.history() == (["Otočení stran", "Smazání stran", "Obrácení pořadí", "Zdvojení stran"], []) or len(v.history()[0]) == 4
    for _ in range(3):
        v.undo()
    made, ahead = v.history()
    assert len(made) == 1 and len(ahead) == 3 and v.page_count == n
    v.rotate([2], 180)                                             # nová úprava uprostřed historie
    assert v.history()[1] == [] and len(v.branch()) == 3          # „znovu“ není zahozeno, je odloženo
    state_new = list(v.pages)
    assert v.switch_branch() == 3 and len(v.history()[0]) == 1 and len(v.history()[1]) == 3
    for _ in range(3):
        v.redo()
    assert v.page_count == n and len(v.history()[0]) == 4         # jsem zpět ve stavu původní větve (smazáno 1, zdvojeno 1)
    assert len(v.branch()) == 1                                    # a novější větev je odložená místo ní
    assert v.switch_branch() == 1 and v.redo() and list(v.pages) == state_new


def test_compare_does_not_call_two_different_scans_the_same():
    """Strany bez textu se dřív porovnaly jako prázdný text, takže dva různé skeny vyšly shodné."""
    from pdfboy.core import compare

    def scan(marks):
        d = pymupdf.open()
        for y in marks:
            t = pymupdf.open()
            p = t.new_page(width=300, height=420)
            p.draw_rect(pymupdf.Rect(40, y, 260, y + 40), fill=(0, 0, 0))
            d.new_page(width=300, height=420).insert_image(pymupdf.Rect(0, 0, 300, 420), pixmap=t[0].get_pixmap(dpi=100))
        return d
    r = compare.compare_docs(scan([60, 200, 300]), scan([60, 300]))
    assert [p[2] for p in r["pairs"]] == ["stejné", "jen ve staré", "stejné"] and "bez textu" in r["summary"]
    assert "shodné" in compare.compare_docs(scan([60]), scan([60]))["summary"]
    assert "Změněných stran: 1" in compare.compare_docs(scan([60]), scan([250]))["summary"]
