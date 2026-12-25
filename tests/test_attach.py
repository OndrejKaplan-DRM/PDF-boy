"""Přílohy uvnitř PDF: seznam, otevření, uložení, přidání a odebrání (D-105)."""
import os

import pymupdf
import pytest

from pdfboy.core import attach, recovery
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import attach_ui, convert_ui, dialogs

ISDOC = "<?xml version='1.0'?><Invoice>vymyšlená faktura</Invoice>".encode()


def _pdf(path, files=(), pages=2):
    d = pymupdf.open()
    for n in range(pages):
        d.new_page().insert_text((72, 100), f"strana {n + 1}")
    for name, data in files:
        d.embfile_add(name, data, filename=name, desc=f"popis {name}")
    d.save(str(path))
    return str(path)


def _small_pdf(text="UVNITR"):
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), text)
    return d.tobytes()


def _names(path_or_doc):
    d = pymupdf.open(str(path_or_doc))
    return {k: d.xref_stream(i.data) for k, spec in attach.tree(d) if (i := attach._item(d, 0, k, spec))}


def _nested(path, files):
    """Strom jmen rozvětvený na Kids, jak ho píší fakturační programy; k tomu seznam AF (soubory spojené s dokumentem)."""
    d = pymupdf.open(_pdf(path))
    kids, specs = [], []
    for name, data in files:
        x = d.get_new_xref()
        d.update_object(x, "<</Type/EmbeddedFile>>")
        d.update_stream(x, data)
        s = d.get_new_xref()
        d.update_object(s, f"<</Type/Filespec/F({name})/UF({name})/AFRelationship/Alternative/EF<</F {x} 0 R>>>>")
        k = d.get_new_xref()
        d.update_object(k, f"<</Limits[({name})({name})]/Names[({name}) {s} 0 R]>>")
        kids.append(k)
        specs.append(s)
    d.xref_set_key(d.pdf_catalog(), "Names", "<</EmbeddedFiles<</Kids[" + " ".join(f"{k} 0 R" for k in kids) + "]>>>>")
    d.xref_set_key(d.pdf_catalog(), "AF", "[" + " ".join(f"{s} 0 R" for s in specs) + "]")
    d.saveIncr()
    return str(path)


# ---------- jádro ----------
def test_list_read_add_remove_and_undo(work):
    v = VDoc.open(_pdf(work / "a.pdf", [("faktura.isdoc", ISDOC)]))
    [one] = attach.items(v)
    assert (one.name, one.note, one.size, one.row, one.runs) == ("faktura.isdoc", "popis faktura.isdoc", len(ISDOC), -1, False)
    assert attach.read(v, one) == ISDOC
    assert attach.add(v, "Žluťoučký kůň.txt", b"abc") == "Žluťoučký kůň.txt"
    assert attach.add(v, "Žluťoučký kůň.txt", b"druhy") == "Žluťoučký kůň (2).txt", "stejné jméno nic nepřepíše"
    assert attach.count(v) == 3 and v.dirty
    v.save_as(str(work / "b.pdf"))
    assert _names(work / "b.pdf") == {"faktura.isdoc": ISDOC, "Žluťoučký kůň.txt": b"abc", "Žluťoučký kůň (2).txt": b"druhy"}
    v.undo()
    v.undo()
    assert [i.name for i in attach.items(v)] == ["faktura.isdoc"] and not v.dirty
    v.redo()
    assert attach.count(v) == 2


@pytest.mark.parametrize("nested", [False, True])
def test_removed_attachment_is_really_gone_from_the_file(work, nested):
    files = [("faktura.isdoc", ISDOC), ("rozpis.txt", b"ROZPIS-0123456789")]
    path = _nested(work / "a.pdf", files) if nested else _pdf(work / "a.pdf", files)
    v = VDoc.open(path)
    assert [i.name for i in attach.items(v)] == ["faktura.isdoc", "rozpis.txt"], "rozvětvený strom PyMuPDF neukáže, my ano"
    attach.remove(v, attach.items(v)[0])
    v.save_as(str(work / "b.pdf"))
    d = pymupdf.open(work / "b.pdf")
    inside = b"".join(d.xref_stream(x) or b"" for x in range(1, d.xref_length()) if d.xref_is_stream(x))
    assert "vymyšlená faktura".encode() not in inside and b"ROZPIS-0123456789" in inside
    v.undo()
    v.save_as(str(work / "c.pdf"))
    assert set(_names(work / "c.pdf")) == {"faktura.isdoc", "rozpis.txt"} and not v.dirty


def test_attachments_survive_merging_and_page_work(work):
    a = _nested(work / "a.pdf", [("faktura.isdoc", ISDOC)])
    b = _pdf(work / "b.pdf", [("faktura.isdoc", b"jina"), ("smlouva.txt", b"text")])
    v = VDoc()
    v.pages = v._all_pages(v.add_source(a)) + v._all_pages(v.add_source(b))
    v.save_as(str(work / "c.pdf"))
    assert _names(work / "c.pdf") == {"faktura.isdoc": ISDOC, "faktura (2).isdoc": b"jina", "smlouva.txt": b"text"}
    v = VDoc.open(a)
    v.move([1], 0)
    v.delete([1])
    v.save_as(str(work / "d.pdf"))
    assert _names(work / "d.pdf") == {"faktura.isdoc": ISDOC}


def test_file_pinned_to_a_page(work):
    d = pymupdf.open(_pdf(work / "a.pdf"))
    d[1].add_file_annot((100, 100), b"pripnuto", "poznámky.txt", desc="k bodu 3")
    d.saveIncr()
    v = VDoc.open(str(work / "a.pdf"))
    [one] = attach.items(v)
    assert (one.name, one.note, one.row) == ("poznámky.txt", "k bodu 3", 1) and attach.read(v, one) == b"pripnuto"
    assert attach.remove(v, one) and attach.items(v) == []
    v.undo()
    assert len(attach.items(v)) == 1


@pytest.mark.parametrize("raw, name", [
    ("..\\..\\Windows\\zlo.exe", "zlo.exe"), ("/etc/passwd", "passwd"), ("C:\\a\\smlouva.pdf", "smlouva.pdf"), ("nul.txt", "_nul.txt"),
    ("fak\u202efdp.exe", "fak_fdp.exe"), ("a<b>:c?.txt", "a_b__c_.txt"), ("...", "příloha"), ("x" * 300 + ".pdf", "x" * 120 + ".pdf")])
def test_name_of_an_attachment_cannot_leave_the_folder(raw, name):
    assert attach.clean_name(raw) == name


def test_what_can_run_something_is_recognised():
    kinds = {n: attach.Item(0, n, n, "", 1, 1).runs for n in ("a.EXE", "faktura.pdf.js", "tabulka.xlsm", "a.lnk", "faktura.isdoc", "a.pdf", "a.docx", "bez")}
    assert kinds == {"a.EXE": True, "faktura.pdf.js": True, "tabulka.xlsm": True, "a.lnk": True, "faktura.isdoc": False, "a.pdf": False, "a.docx": False,
                     "bez": False}


# ---------- okno ----------
@pytest.fixture()
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(convert_ui, "open_hook", lambda p: seen.append(p) or True)
    return seen


def _dialog(win):
    win.cmd.run("file.attachments")
    return win.findChildren(attach_ui.AttachDialog)[-1]


def _pick(dlg, *names):
    dlg.list.clearSelection()
    for n, i in enumerate(dlg.items):
        dlg.list.topLevelItem(n).setSelected(i.name in names)


def test_open_and_save_again_and_again(win, app, work, opened, monkeypatch):
    """Tlačítka se použijí víckrát a okno Příloh taky (opakované použití z hlavního okna)."""
    tab = win.open_path(_pdf(work / "a.pdf", [("faktura.isdoc", ISDOC), ("vložené.pdf", _small_pdf())]))
    assert "2 přílohy" in win.lbl["files"].text()
    for _ in range(2):
        dlg = _dialog(win)
        assert [dlg.list.topLevelItem(n).text(0) for n in range(2)] == ["faktura.isdoc", "vložené.pdf"]
        _pick(dlg, "faktura.isdoc")
        dlg.b_open.click()
        with open(opened[-1], "rb") as f:
            assert f.read() == ISDOC and os.path.basename(opened[-1]) == "faktura.isdoc"
        dlg.close()
        app.processEvents()
    assert len(opened) == 2 and opened[0] != opened[1]
    dlg = _dialog(win)
    _pick(dlg, "vložené.pdf")
    dlg.b_open.click()                                             # PDF se otevře tady, v nové záložce
    new = win.tab()
    assert not dlg.isVisible(), "okno Příloh nezakrývá, co se otevřelo"
    assert new is not tab and new.path is None and "UVNITR" in new.vdoc.sources[0].doc[0].get_text()
    assert win.tabs.tabText(win.tabs.indexOf(new)).strip().startswith("vložené.pdf") and not new.vdoc.dirty
    s = recovery.Session(str(work / "cfg"))                        # po pádu programu má zachráněná příloha pořád své jméno
    s.snapshot("a", new.vdoc, 0.0)()
    assert recovery.load(os.path.join(s.folder, "a"))[0].name == "vložené.pdf"
    s.close()
    asked = []
    monkeypatch.setattr(dialogs, "path_hook", lambda title, default: asked.append(default) or str(work / "ven.pdf"))
    win.cmd.run("file.save_copy")
    assert os.path.dirname(asked[-1]) == str(work) and os.path.basename(asked[-1]).startswith("vložené")
    assert pymupdf.open(work / "ven.pdf").page_count == 1


def test_save_one_and_all_without_overwriting(win, app, work, monkeypatch):
    out = work / "ven"
    out.mkdir()
    (out / "rozpis.txt").write_bytes(b"moje")
    win.open_path(_pdf(work / "a.pdf", [("faktura.isdoc", ISDOC), ("rozpis.txt", b"z prilohy")]))
    dlg = _dialog(win)
    monkeypatch.setattr(attach_ui, "folder_hook", lambda: str(out))
    dlg.b_all.click()
    assert {p.name: p.read_bytes() for p in out.iterdir()} == {"faktura.isdoc": ISDOC, "rozpis.txt": b"moje", "rozpis (2).txt": b"z prilohy"}
    _pick(dlg, "faktura.isdoc")
    monkeypatch.setattr(dialogs, "path_hook", lambda title, default: str(work / "jinak.xml"))
    dlg.b_save.click()
    assert (work / "jinak.xml").read_bytes() == ISDOC


def test_what_can_run_something_is_not_opened(win, app, work, opened, monkeypatch):
    said = []
    monkeypatch.setattr(dialogs, "info", lambda _w, title, text: said.append((title, text)))
    win.open_path(_pdf(work / "a.pdf", [("faktura.pdf.js", b"WScript")]))
    dlg = _dialog(win)
    dlg.b_open.click()
    assert not opened and said and "faktura.pdf.js" in said[0][1]
    assert not dlg.b_all.isVisibleTo(dlg), "u jediné přílohy tlačítko navíc není"


def test_double_click_on_a_pinned_file_opens_it(win, app, work, opened):
    d = pymupdf.open(_pdf(work / "a.pdf"))
    a = d[0].add_file_annot((100, 100), b"pripnuto", "poznámky.txt")
    d.saveIncr()
    tab = win.open_path(str(work / "a.pdf"))
    assert "1 příloha" in win.lbl["files"].text()
    for n in (1, 2):
        tab.view.toolEvent.emit("edit", 0, a.xref)
        assert len(opened) == n and open(opened[-1], "rb").read() == b"pripnuto"


def test_add_and_remove_from_the_window(win, app, work, monkeypatch):
    tab = win.open_path(_pdf(work / "a.pdf"))
    assert win.lbl["files"].text() == ""
    (work / "výkaz.xml").write_bytes(b"<vykaz/>")
    dlg = _dialog(win)
    dlg.add([str(work / "výkaz.xml")])
    assert [i.name for i in dlg.items] == ["výkaz.xml"] and "1 příloha" in win.lbl["files"].text() and tab.vdoc.dirty
    monkeypatch.setattr(dialogs, "confirm_hook", lambda *_a: True)
    dlg.b_del.click()
    assert dlg.items == [] and win.lbl["files"].text() == ""
    dlg.close()
    win.cmd.run("edit.undo")
    assert "1 příloha" in win.lbl["files"].text()


def test_portfolio_says_what_it_is(win, app, work):
    d = pymupdf.open(_pdf(work / "a.pdf", [("smlouva.pdf", _small_pdf())], 1))
    d.xref_set_key(d.pdf_catalog(), "Collection", "<</Type/Collection/View/T>>")
    d.saveIncr()
    from pdfboy.ui import xfa_ui
    win.open_path(str(work / "a.pdf"))
    assert xfa_ui.hint(win) and "portfolio" in win.ocr_bar.label.text() and win.ocr_bar.action.text() == "Ukázat soubory"
    win.ocr_bar.action.click()
    assert win.findChildren(attach_ui.AttachDialog)[-1].items[0].name == "smlouva.pdf"
