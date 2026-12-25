"""Úpravy se v poškozeném souboru neztratí (D-124).

Soubor má jediný vadný objekt a nic na něj neukazuje, takže se otevře i zobrazí bez chyby. MuPDF na něj narazí až při ukládání, složí
si soubor znovu z původních bytů a úpravy v paměti zahodí. V 0.19.4 tak šlo uložit „začerněný“ dokument, ve kterém začernění nebylo."""
import os

import boy_cases
import pymupdf
import pytest

from all_edits import EDITS, SECRET, damage, make, notes, text, word
from pdfboy.core import annots, ocrboy_out, recovery, steady, tools
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops
from uihelp import settle

@pytest.fixture()
def broken(tmp_path):
    return make(tmp_path / "smlouva.pdf")


def test_library_still_forgets(broken):
    """Kvůli čemu to celé je. Až tohle spadne, MuPDF úpravy nezahazuje a core/steady.py může pryč."""
    doc = pymupdf.open(broken)
    for page in doc:
        page.get_pixmap()
    assert not doc.is_repaired
    doc[0].add_text_annot((50, 50), "poznámka")
    assert notes(doc) == ["poznámka"]
    out = pymupdf.open("pdf", doc.tobytes())
    assert doc.is_repaired and notes(doc) == [] and notes(out) == []


@pytest.mark.parametrize("name", EDITS)
def test_edit_is_in_the_saved_file(broken, tmp_path, name):
    do, there = EDITS[name]
    v = VDoc.open(broken)
    do(v)
    for out in ("ven.pdf", "podruhé.pdf"):                         # první uložení nesmí o úpravu připravit ani okno
        v.save_as(str(tmp_path / out))
        assert there(pymupdf.open(str(tmp_path / out))), out


def test_locked_file(tmp_path):
    path = make(tmp_path / "zamčená.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="tajne", owner_pw="majitel")
    v = VDoc.open(path, "tajne")
    assert not v.main.doc.is_repaired
    annots.redact_mark(v, 1, [word(v, 1, SECRET)])
    annots.note(v, 0, (60, 60), "Zavolat")
    v.save_as(str(tmp_path / "ven.pdf"))
    d = pymupdf.open(str(tmp_path / "ven.pdf"))
    assert d.needs_pass and d.authenticate("tajne")
    assert SECRET not in text(d, 1) and SECRET in text(d) and notes(d) == ["Zavolat"]


@pytest.mark.parametrize("first", ["poškozený", "zdravý"])
def test_merged_files(tmp_path, first):
    bad = make(tmp_path / "vadná.pdf", "Příloha")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Dopis")
    doc.save(str(tmp_path / "dopis.pdf"))
    one, other = (bad, str(tmp_path / "dopis.pdf")) if first == "poškozený" else (str(tmp_path / "dopis.pdf"), bad)
    v = VDoc.open(one)
    v.insert_file(v.page_count, other)
    at = 0 if first == "poškozený" else 1
    letter = 3 - 3 * at
    annots.note(v, at, (60, 60), "K příloze")
    annots.note(v, letter, (60, 60), "K dopisu")
    annots.redact_mark(v, at + 1, [word(v, at + 1, SECRET)])
    v.save_as(str(tmp_path / "ven.pdf"))
    d = pymupdf.open(str(tmp_path / "ven.pdf"))
    assert notes(d, at) == ["K příloze"] and notes(d, letter) == ["K dopisu"]
    assert [SECRET in text(d, i) for i in range(at, at + 3)] == [True, False, True]


def test_other_ways_out(broken):
    """Schránka stran a zmenšená kopie."""
    v = VDoc.open(broken)
    annots.redact_mark(v, 1, [word(v, 1, SECRET)])
    annots.note(v, 1, (60, 60), "Zavolat")
    for raw in (steady.tobytes(v.build([1], pins=True), garbage=1), tools.shrink_bytes(v.build([1]), 150, 60)):
        d = pymupdf.open("pdf", raw)
        assert notes(d) == ["Zavolat"] and SECRET not in text(d)


def test_rescue_copy_takes_nothing_from_the_window(broken, tmp_path):
    """Záchranný otisk vzniká sám po pár vteřinách; v 0.19.4 při něm úpravy zmizely rovnou z okna."""
    v = VDoc.open(broken)
    annots.note(v, 0, (60, 60), "Zavolat")
    annots.redact_mark(v, 1, [word(v, 1, SECRET)])
    session = recovery.Session(str(tmp_path / "cfg"))
    session.snapshot("a", v, 5.0)()
    assert v.redact_pending == 1 and notes(v.main.doc) == ["Zavolat"]
    session._lock.close()
    session._lock = None
    back, _note = recovery.load(recovery.found(str(tmp_path / "cfg"))[0]["slozka"])
    assert back.redact_pending == 1 and notes(back.main.doc) == ["Zavolat"]


def test_step_back_and_forth(broken, tmp_path):
    v = VDoc.open(broken)
    annots.note(v, 0, (60, 60), "první")
    annots.note(v, 0, (90, 60), "druhá")
    v.undo()
    v.save_as(str(tmp_path / "a.pdf"))
    v.redo()
    v.save_as(str(tmp_path / "b.pdf"))
    assert notes(pymupdf.open(str(tmp_path / "a.pdf"))) == ["první"] and notes(pymupdf.open(str(tmp_path / "b.pdf"))) == ["první", "druhá"]


def test_page_loaded_before_the_first_edit(broken, tmp_path):
    """MuPDF vydává jednou načtenou stranu znovu, dokud ji někdo drží. Ta ze starého souboru by úpravu spolkla."""
    v = VDoc.open(broken)
    held = v.load(0)
    assert held.get_text()
    assert annots.note(v, 0, (60, 60), "Zavolat")
    assert notes(v.main.doc) == ["Zavolat"]


# ---------- pojistka při zápisu ----------
def test_forgotten_check_ends_with_an_error(broken, tmp_path, monkeypatch):
    """Kdyby se na načtení předem někde zapomnělo: uložení nesmí ohlásit úspěch a cíl zůstane, jak byl."""
    monkeypatch.setattr(steady, "load_all", lambda doc: False)
    v = VDoc.open(broken)
    annots.note(v, 0, (60, 60), "Zavolat")
    was = open(broken, "rb").read()
    with pytest.raises(steady.Reverted, match="nepodařilo zapsat"):
        v.save_as(broken)
    assert open(broken, "rb").read() == was and os.listdir(tmp_path) == ["smlouva.pdf"]


def test_forgotten_check_on_the_assembled_document(broken, tmp_path, monkeypatch):
    """Totéž, když se soubor složí znovu až při posledním zápisu a ne při sestavení."""
    monkeypatch.setattr(steady, "load_all", lambda doc: False)
    v = VDoc.open(broken)
    v.rotate([1], 90)
    with pytest.raises(steady.Reverted):
        steady.tobytes(v.build())


# ---------- čtení nic nestojí ----------
def test_reading_does_not_load_everything(broken, monkeypatch):
    calls, real = [], steady.mu.ll_pdf_check_document
    monkeypatch.setattr(steady.mu, "ll_pdf_check_document", lambda pdf: (calls.append(1), real(pdf)))
    v = VDoc.open(broken)
    for i in range(3):
        v.load(i).get_pixmap()
        assert v.load(i).get_text()
    assert not calls and not v.main.doc.is_repaired
    annots.note(v, 0, (60, 60), "Zavolat")
    assert len(calls) == 1 and v.main.doc.is_repaired


# ---------- soubor, který by po složení měl jiné strany ----------
@pytest.fixture()
def shrunk(tmp_path):
    """Za koncem souboru zůstal zbytek nedopsané verze s jednou stranou. Platný seznam objektů o ní neví, skládání by ji vzalo."""
    path = make(tmp_path / "zbytek.pdf")
    raw = open(path, "rb").read()
    doc = pymupdf.open(path)
    top = int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])
    rest = b"\n%d 0 obj\n<</Type/Pages/Count 1/Kids[%d 0 R]>>\nendobj\n" % (top, doc.page_xref(2))
    with open(path, "wb") as f:
        f.write(raw + rest + raw[raw.rindex(b"startxref"):])
    return path


def test_edit_does_not_land_on_another_page(shrunk):
    v = VDoc.open(shrunk)
    assert v.page_count == 3 and not v.main.doc.is_repaired
    with pytest.raises(steady.Reverted, match="jiné strany"):
        annots.note(v, 0, (60, 60), "Zavolat")
    assert [f"strana {i + 1}" in v.load(i).get_text() for i in range(3)] == [True] * 3 and not v.dirty


def test_pages_are_not_mixed_up_when_saving(shrunk, tmp_path):
    v = VDoc.open(shrunk)
    v.delete([0])
    with pytest.raises(steady.Reverted):
        v.save_as(str(tmp_path / "ven.pdf"))
    assert not os.path.exists(tmp_path / "ven.pdf") and v.page_count == 2


# ---------- úpravy, které dělá PDF-boy sám při otevření ----------
def test_note_written_straight_in_the_page_list(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Smlouva")
    doc.xref_set_key(doc[0].xref, "Annots", "[<</Type/Annot/Subtype/Text/Rect[50 700 70 720]/Contents(Zavolat)>>]")
    unused = doc.get_new_xref()
    doc.update_object(unused, "<</Nic 1>>")
    path = str(tmp_path / "poznámka.pdf")
    with open(path, "wb") as f:
        f.write(damage(doc.tobytes(garbage=0), unused))
    v = VDoc.open(path)
    assert notes(v.main.doc) == ["Zavolat"]
    v.rotate([0], 90)
    v.save_as(str(tmp_path / "ven.pdf"))
    d = pymupdf.open(str(tmp_path / "ven.pdf"))
    assert notes(d) == ["Zavolat"] and d[0].rotation == 90


def test_page_list_and_an_object_are_both_damaged(tmp_path):
    path = make(tmp_path / "počet.pdf")
    raw = open(path, "rb").read()
    doc = pymupdf.open(path)
    top = int(doc.xref_get_key(doc.pdf_catalog(), "Pages")[1].split()[0])
    at = raw.index(b"\n%d 0 obj" % top)
    assert b"/Count 3" in raw[at:at + 200]
    with open(path, "wb") as f:
        f.write(raw[:at] + raw[at:].replace(b"/Count 3", b"/Count 2", 1))
    v = VDoc.open(path)
    assert v.page_count == 3
    annots.note(v, 2, (60, 60), "Zavolat")
    v.save_as(str(tmp_path / "ven.pdf"))
    d = pymupdf.open(str(tmp_path / "ven.pdf"))
    assert d.page_count == 3 and notes(d, 2) == ["Stará", "Zavolat"]


def test_new_note_does_not_take_the_number_of_a_missing_object(tmp_path):
    """Strana odkazuje na poznámku, která v souboru chybí. Kdyby její číslo dostala nová, byla by na straně dvakrát."""
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page()
    unused, ghost = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(unused, "<</Nic 1>>")
    doc.xref_set_key(doc.page_xref(1), "Annots", f"[{ghost} 0 R]")
    path = str(tmp_path / "chybí.pdf")
    with open(path, "wb") as f:
        f.write(damage(doc.tobytes(garbage=0), unused))
    v = VDoc.open(path)
    annots.note(v, 0, (60, 60), "Zavolat")
    v.save_as(str(tmp_path / "ven.pdf"))
    d = pymupdf.open(str(tmp_path / "ven.pdf"))
    assert notes(d) == ["Zavolat"] and notes(d, 1) == []


# ---------- textová vrstva skenu ----------
def test_text_layer_of_a_scan(boy, tmp_path):
    """Čtení skenu trvá minuty; v 0.19.4 z něj v takovém souboru zbyla kopie bez textu, ohlášená jako hotová."""
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    doc = pymupdf.open(src)
    unused = doc.get_new_xref()
    doc.update_object(unused, "<</Nic 1>>")
    raw = damage(doc.tobytes(garbage=0), unused)
    doc.close()
    with open(src, "wb") as f:
        f.write(raw)
    rep = ocrboy_out.run(src, out_pdf=str(tmp_path / "kopie.pdf"))
    assert "Faktura" in text(pymupdf.open(rep["vystupy"]["pdf"]))


# ---------- v okně ----------
def test_redaction_in_the_window(app, win, broken):
    tab = win.open_path(broken) or win.tab()
    settle(win, app)
    assert tab.vdoc.page_count == 3
    annots.redact_mark(tab.vdoc, 1, [word(tab.vdoc, 1, SECRET)])
    annots.note(tab.vdoc, 0, (60, 60), "Zavolat")
    assert ops.save_over(win, asked=True)
    settle(win, app)
    d = pymupdf.open(broken)
    assert SECRET not in text(d, 1) and notes(d) == ["Zavolat"]
    assert not win.tab().vdoc.dirty and SECRET not in win.tab().vdoc.load(1).get_text()


def test_window_says_the_file_was_not_saved(app, win, broken, monkeypatch):
    win.open_path(broken)
    settle(win, app)
    v, said = win.tab().vdoc, []
    monkeypatch.setattr(steady, "load_all", lambda doc: False)
    annots.note(v, 0, (60, 60), "Zavolat")
    monkeypatch.setattr(dialogs, "choose", lambda _w, title, body, *_a, **_k: (said.append((title, body)), (None, None))[1])
    was = open(broken, "rb").read()
    assert not ops.save_over(win, asked=True)
    assert open(broken, "rb").read() == was
    assert said and said[0][0] == "Uložení se nepodařilo" and "poškozený" in said[0][1]
