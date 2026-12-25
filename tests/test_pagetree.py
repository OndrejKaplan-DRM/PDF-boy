"""Poškozený seznam stran (D-117): soubor se otevře, jde upravit i uložit a je vidět, že v něm něco chybí."""
import re

import pymupdf
import pytest

from pdfboy import cli
from pdfboy.core import annots, pagetree, sigs
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, dialogs, ops

mu = pymupdf.mupdf


def root(doc) -> int:
    return int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])


def kids(doc, x: int) -> list[str]:
    return re.findall(r"\d+ 0 R|null", doc.xref_get_key(x, "Kids")[1])


def put(doc, x: int, items: list[str]) -> None:
    doc.xref_set_key(x, "Kids", f"[{' '.join(items)}]")


def count(value: str):
    return lambda doc: doc.xref_set_key(root(doc), "Count", value)


def third(value: str):
    """Místo odkazu na třetí stranu je v seznamu něco jiného."""
    return lambda doc: put(doc, root(doc), [*kids(doc, root(doc))[:2], *value.split("+"), *kids(doc, root(doc))[3:]])


def ghost(doc) -> None:
    doc.update_object(int(kids(doc, root(doc))[2].split()[0]), "null")


def branches(doc) -> list[int]:
    """Seznam stran se rozdělí do větví po dvou."""
    top, every, out = root(doc), kids(doc, root(doc)), []
    for a in range(0, len(every), 2):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Pages/Parent {top} 0 R/Count 2/Kids[{' '.join(every[a:a + 2])}]>>")
        for r in every[a:a + 2]:
            doc.xref_set_key(int(r.split()[0]), "Parent", f"{x} 0 R")
        out.append(x)
    put(doc, top, [f"{x} 0 R" for x in out])
    return out


def lost_branch(doc) -> None:
    doc.update_object(branches(doc)[1], "null")


def circle(doc) -> None:
    x = branches(doc)[1]
    put(doc, x, [*kids(doc, x), f"{root(doc)} 0 R"])


def damaged(path, change) -> str:
    """Šest stran s čísly a poškození: funkce nad dokumentem, nebo dvojice (co, čím) přímo v souboru."""
    doc = pymupdf.open()
    for k in range(6):
        doc.new_page().insert_text((72, 100), f"strana {k + 1}")
    if callable(change):
        change(doc)                                                # zápis přímo: PyMuPDF dokument bez stran uložit odmítne
        mu.pdf_save_document(pymupdf._as_pdf_document(doc), str(path), mu.PdfWriteOptions())
    else:
        data = doc.tobytes()
        assert data.count(change[0]) == 1
        path.write_bytes(data.replace(*change))
    doc.close()
    return str(path)


def numbers(doc) -> str:
    return "".join(p.get_text().split()[1] for p in doc)


CASES = {
    "počet větší": (count("9"), "123456", 0),
    "počet menší": (count("4"), "123456", 0),                      # dvě strany by se mlčky ztratily
    "počet nula": (count("0"), "123456", 0),
    "počet záporný": (count("-1"), "123456", 0),
    "počet chybí": ((b"/Count 6", b"/Coont 6"), "123456", 0),
    "kořen nejde přečíst": ((b"/Count 6", b"/Count-1"), "123456", 0),
    "seznam chybí": ((b"/Kids[", b"/Kiiids["[:6]), "123456", 0),
    "odkaz za konec souboru": (third("999 0 R"), "12456", 1),
    "prázdné místo": (third("null"), "12456", 1),
    "strana bez obsahu objektu": (ghost, "12456", 1),
    "seznam vede sám do sebe": (lambda doc: put(doc, root(doc), [*kids(doc, root(doc)), f"{root(doc)} 0 R"]), "123456", 0),
    "větev vede zpátky nahoru": (circle, "123456", 0),
    "chybí celá větev": (lost_branch, "1256", 2),
}


@pytest.mark.parametrize("name", CASES)
def test_damaged_list_of_pages_opens_and_can_be_saved(tmp_path, name):
    change, expect, lost = CASES[name]
    path = damaged(tmp_path / "poškozený.pdf", change)
    before = open(path, "rb").read()
    out = str(tmp_path / "uložený.pdf")
    for what, want in ((None, expect), ("poznámka", expect), ("smazat", expect[1:]), ("přesunout", expect[1:] + expect[0])):
        v = VDoc.open(path)
        assert (v.main.lost, v.main.damaged, numbers(v.main.doc)) == (lost, True, expect)
        if what == "poznámka":
            annots.note(v, 0, pymupdf.Point(300, 300), "zkontrolovat")
        elif what == "smazat":
            v.delete([0])
        elif what == "přesunout":
            v.move([0], len(expect))
        v.save_as(out)
        v.close()
        with pymupdf.open(out) as saved:
            assert numbers(saved) == want and pagetree.mend(saved) is None, what
    assert open(path, "rb").read() == before                       # otevření poškozený soubor na disku nemění


def test_sound_file_is_left_exactly_as_it_was(tmp_path):
    for k, change in enumerate((lambda doc: None, branches)):
        path = damaged(tmp_path / f"{k}.pdf", change)
        v = VDoc.open(path)
        assert v.main.lost is None and not v.main.damaged and v.main.data == open(path, "rb").read() and v.on_disk()


def test_file_without_any_page_stays_empty(tmp_path):
    path = damaged(tmp_path / "prázdný.pdf", lambda doc: [doc.update_object(int(k.split()[0]), "null") for k in kids(doc, root(doc))])
    with pymupdf.open(path) as doc:
        assert pagetree.mend(doc) is None


def test_file_cut_off_in_the_middle(win, pdfs, tmp_path, monkeypatch):
    """Přerušené stahování: zbytek stran jde uložit a je řečeno, kolik jich chybí. Když nezbylo nic čitelného, otevře se česká chyba."""
    from pdfboy.ui import xfa_ui
    tab = win.open_path(pdfs["vadny"])                             # první dvě třetiny souboru o dvanácti stranách
    assert (tab.vdoc.page_count, tab.vdoc.main.lost) == (9, 3) and xfa_ui.hint(win)
    assert "chybí v něm 3 strany z 12" in win.ocr_bar.label.text()
    tab.vdoc.save_as(str(tmp_path / "uložený.pdf"))
    with pymupdf.open(tmp_path / "uložený.pdf") as saved:
        assert saved.page_count == 9 and all(saved[i].get_text().strip() for i in range(8))
    told, stub = [], tmp_path / "zbytek.pdf"
    monkeypatch.setattr(dialogs, "error", lambda _w, title, text: told.append(text))
    stub.write_bytes(open(pdfs["text"], "rb").read()[:3000])
    assert win.open_path(str(stub)) is None
    assert len(told) == 1 and "nezbyla v něm žádná čitelná strana (původně jich měl 12)" in told[0]


def test_password_and_rights_survive_the_repair(tmp_path):
    path, out = str(tmp_path / "zamčený.pdf"), str(tmp_path / "uložený.pdf")
    doc = pymupdf.open()
    for k in range(3):
        doc.new_page().insert_text((72, 100), f"strana {k + 1}")
    count("7")(doc)
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="tajne", owner_pw="majitel", permissions=pymupdf.PDF_PERM_PRINT)
    v = VDoc.open(path, "tajne")
    assert (v.page_count, v.main.lost, v.main.encrypted) == (3, 0, True)
    v.save_as(out)
    with pymupdf.open(out) as saved:
        assert saved.needs_pass and saved.authenticate("tajne") and numbers(saved) == "123"
        assert not saved.permissions & pymupdf.PDF_PERM_COPY


def test_window_says_that_a_page_is_missing(win, tmp_path):
    path = damaged(tmp_path / "poškozený.pdf", third("999 0 R"))
    tab = win.open_path(path)
    from pdfboy.ui import xfa_ui
    assert tab.vdoc.page_count == 5 and xfa_ui.hint(win)
    assert "chybí v něm 1 strana z 6" in win.ocr_bar.label.text() and not win.ocr_bar.action.isVisible()
    assert not tab.vdoc.on_disk()                                  # převod i čtení dostanou srovnanou kopii, ne soubor, který nejde otevřít
    info = dict(sum((rows for _t, rows in ops_info(win)), []))
    assert info["Opraven při načtení"] == "ano (soubor byl poškozený, chybějících stran: 1)"
    sound = win.open_path(damaged(tmp_path / "zdravý.pdf", lambda doc: None))
    assert sound.vdoc.on_disk() and not xfa_ui.hint(win)


def ops_info(win):
    from pdfboy.core import docinfo
    src = win.tab().vdoc.file_source()
    return docinfo.collect(src.doc, src.path, lost=src.lost)


def test_inserting_a_damaged_file_names_the_missing_pages(win, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(dialogs, "error", lambda _w, title, text: told.append(text))
    win.open_path(damaged(tmp_path / "zdravý.pdf", lambda doc: None))
    ops.insert_files(win, [damaged(tmp_path / "poškozený.pdf", lost_branch)], 6)
    assert win.tab().vdoc.page_count == 10
    assert len(told) == 1 and "poškozený.pdf: soubor je poškozený, podařilo se z něj načíst 4 strany; chybí v něm 2 strany" in told[0]


def test_signature_is_checked_against_the_file_on_disk(win, tmp_path, monkeypatch):
    path, seen = damaged(tmp_path / "poškozený.pdf", count("9")), []
    monkeypatch.setattr(sigs, "verify", lambda doc, data: seen.append(data) or [])
    win.open_path(path)
    annot_ui.verify_signatures(win)
    assert seen == [open(path, "rb").read()]


def test_command_line_reads_a_damaged_file(tmp_path, capsys):
    assert not cli.main(["info", damaged(tmp_path / "poškozený.pdf", ghost)])
    assert "chybějících stran: 1" in capsys.readouterr().out
