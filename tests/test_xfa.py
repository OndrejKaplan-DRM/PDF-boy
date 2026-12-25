"""Formulář Adobe XFA: místo něj je v souboru jen strana „Please wait…“. PDF-boy to má říct česky a hned, ne nechat čekat."""
import pymupdf
import pytest
import uihelp

from pdfboy.core import catalog
from pdfboy.ui import dialogs, ocr_ui, xfa_ui

WAIT = ("Please wait...\n\nIf this message is not eventually replaced with the proper contents of the document, your PDF\n"
        "viewer may not be able to display this type of document.\n\nYou can upgrade to the latest version of Adobe Reader.")
FORM = b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/"><template><subform name="zadost"/></template></xdp:xdp>'


def make(path, text=WAIT, xfa=True, field=False, pages=1) -> str:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page(width=595, height=842).insert_text((60, 90), text, fontsize=11)
    if field:
        w = pymupdf.Widget()
        w.field_type, w.field_name, w.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "jmeno", pymupdf.Rect(60, 300, 260, 320)
        doc[0].add_widget(w)
    if xfa:
        x = doc.get_new_xref()
        doc.update_object(x, "<<>>")
        doc.update_stream(x, FORM, new=True)
        kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
        if kind == "xref":
            doc.xref_set_key(int(val.split()[0]), "XFA", f"{x} 0 R")
        elif kind == "dict":
            doc.xref_set_key(doc.pdf_catalog(), "AcroForm/XFA", f"{x} 0 R")
        else:
            doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[]/XFA {x} 0 R>>")
            doc.xref_set_key(doc.pdf_catalog(), "NeedsRendering", "true")
    doc.save(str(path))
    doc.close()
    return str(path)


def bar(win) -> str:
    return win.ocr_bar.label.text() if win.ocr_bar.isVisible() else ""


def test_only_a_form_without_fields_needs_adobe_reader(tmp_path):
    for name, kw, expect in (("dynamicky", {}, True), ("s poli na stranach", {"field": True}, False), ("bez XFA", {"xfa": False}, False),
                             ("obycejny formular", {"xfa": False, "field": True}, False)):
        with pymupdf.open(make(tmp_path / "f.pdf", **kw)) as doc:
            assert catalog.reader_only(doc) is expect, name


def test_dropping_xfa_also_drops_the_order_to_render_it(tmp_path):
    with pymupdf.open(make(tmp_path / "f.pdf")) as doc:
        catalog.drop_xfa(doc)
        assert catalog.reader_only(doc) is False
        assert doc.xref_get_key(doc.pdf_catalog(), "NeedsRendering")[0] == "null"


def test_the_bar_explains_the_form_and_comes_back_with_its_tab(app, win, tmp_path, pdfs):
    win.open_path(make(tmp_path / "zadost.pdf"))
    assert uihelp.wait(app, lambda: bar(win), 5)
    assert "Adobe XFA" in bar(win) and "Čekat není na co" in bar(win) and "get.adobe.com" in bar(win)
    assert not win.ocr_bar.action.isVisible()                      # bez Adobe Readeru není co nabídnout tlačítkem
    win.open_path(pdfs["text"])
    uihelp.pump(app)
    assert not bar(win)
    win.tabs.setCurrentIndex(0)
    assert "Adobe XFA" in bar(win)
    win.ocr_bar.close_btn.click()
    win.tabs.setCurrentIndex(1)
    win.tabs.setCurrentIndex(0)
    assert not bar(win)                                            # zavřené vysvětlení se nevrací


def test_the_button_opens_the_original_in_adobe_reader(app, win, tmp_path, monkeypatch):
    run = []
    monkeypatch.setattr(xfa_ui, "adobe", lambda: r"C:\Adobe\Acrobat.exe")
    monkeypatch.setattr(xfa_ui.subprocess, "Popen", lambda argv: run.append(argv))
    path = make(tmp_path / "zadost.pdf")
    win.open_path(path)
    assert uihelp.wait(app, lambda: bar(win), 5)
    assert win.ocr_bar.action.isVisible() and win.ocr_bar.action.text() == "Otevřít v Adobe Readeru" and "get.adobe" not in bar(win)
    win.ocr_bar.action.click()
    assert run == [[r"C:\Adobe\Acrobat.exe", path]]
    win.ocr_bar.offer("Celý dokument je sken bez textu.")          # další nabídka v témže pruhu má zase svoje tlačítko
    assert win.ocr_bar.action.isVisible() and win.ocr_bar.action.text() == ocr_ui.READ_TEXT


@pytest.mark.parametrize("pages, said", [(1, True), (2, False)])
def test_a_leftover_message_is_explained_too(app, win, tmp_path, pages, said):
    win.open_path(make(tmp_path / "zbytek.pdf", xfa=False, pages=pages))
    uihelp.wait(app, lambda: hasattr(win.tab(), "_xfa"), 5)
    assert ("Vyžádej si původní soubor" in bar(win)) is said


def test_merging_says_that_the_form_itself_did_not_come(app, win, tmp_path, pdfs, monkeypatch):
    told = []
    monkeypatch.setattr(dialogs, "error", lambda parent, title, text, *a, **k: told.append(text))
    win.open_path(pdfs["text"])
    n = win.tab().vdoc.page_count
    from pdfboy.ui import ops
    ops.insert_files(win, [make(tmp_path / "zadost.pdf")], at=n, fit_a4=False)
    assert win.tab().vdoc.page_count == n + 1
    assert len(told) == 1 and "zadost.pdf" in told[0] and "Please wait" in told[0] and "vytiskni do PDF" in told[0]


def test_ordinary_documents_say_nothing(app, win, pdfs):
    for key in ("text", "formular", "vadny"):
        win.open_path(pdfs[key])
        assert uihelp.wait(app, lambda: hasattr(win.tab(), "_xfa"), 5)
        assert not bar(win), key
