"""Podpis obrázkem, kopie „napevno“ a pole i podpisy na stranách, které putují do jiného dokumentu."""
import os
import re

import pymupdf
import pytest

from pdfboy.core import annots, catalog, edits
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import chrome, dialogs, sign_ui
from uihelp import settle


def _acro(d):
    """(objekt, předpona klíče) formuláře; PyMuPDF ho zapisuje rovnou do kořene dokumentu."""
    kind, val = d.xref_get_key(d.pdf_catalog(), "AcroForm")
    return (int(val.split()[0]), "") if kind == "xref" else (d.pdf_catalog(), "AcroForm/")


def _form(path, signed=False, empty_sign=False, xfa=False):
    """Dvě strany: text, vyplněné pole, zaškrtávátko, odkaz zapsaný přímo na straně a případně pole pro podpis."""
    d = pymupdf.open()
    for n in (1, 2):
        pg = d.new_page()
        pg.insert_text((72, 72), f"Smlouva strana {n}", fontsize=14)
        for k, (kind, value) in enumerate(((pymupdf.PDF_WIDGET_TYPE_TEXT, f"hodnota {n}"), (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, True))):
            w = pymupdf.Widget()
            w.field_type, w.field_name, w.rect = kind, f"pole{n}{k}", pymupdf.Rect(72, 100 + 30 * k, 240, 120 + 30 * k)
            w.field_value = value
            pg.add_widget(w)
    if signed or empty_sign:
        w = pymupdf.Widget()
        w.field_type, w.field_name, w.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "podpis", pymupdf.Rect(300, 600, 500, 660)
        w.field_value = "Podepsal Vzor Vzorový"
        d[0].add_widget(w)
        x = next(w.xref for w in d[0].widgets() if w.field_name == "podpis")
        d.xref_set_key(x, "FT", "/Sig")
        d.xref_set_key(x, "V", "<</Type/Sig/Filter/Adobe.PPKLite/SubFilter/adbe.pkcs7.detached/ByteRange[0 1 2 3]/Contents<00>>>"
                       if signed else "null")
    form, key = _acro(d)
    if signed:
        d.xref_set_key(form, key + "SigFlags", "3")
    if xfa:
        d.xref_set_key(form, key + "XFA", "(<xdp/>)")
    at = d[0].xref                                                # odkaz jako přímý objekt v poli Annots, ne odkazem na objekt
    old = d.xref_get_key(at, "Annots")[1].strip()[1:-1]
    d.xref_set_key(at, "Annots", f"[{old} <</Type/Annot/Subtype/Link/Rect[72 700 200 720]/Border[0 0 0]/A<</S/URI/URI(https://priklad.cz)>>>>]")
    d.save(path)
    return path


def _fields(path):
    d = pymupdf.open(path)
    return [{w.field_name.split(" [")[0]: w.field_value for w in pg.widgets()} for pg in d]


def test_fields_survive_extract_and_paste(work, pdfs):
    """Výtah strany z formuláře měl pole na straně, ale ne v seznamu dokumentu, a při vložení jinam se tiše ztratila."""
    src = _form(str(work / "formular.pdf"))
    part, both, twice = str(work / "vytah.pdf"), str(work / "oba.pdf"), str(work / "dvakrat.pdf")
    VDoc.open(src).save_as(part, rows=[1])
    assert _fields(part) == [{"pole20": "hodnota 2", "pole21": "Yes"}]
    v = VDoc.open(pdfs["druhy"])
    n = v.page_count
    v.insert_file(1, part)
    for _ in range(2):                                            # i druhé uložení ze stejného okna
        v.save_as(both)
        got = _fields(both)
        assert len(got) == n + 1 and got[1] == {"pole20": "hodnota 2", "pole21": "Yes"}
    v = VDoc.open(part)
    v.duplicate([0])
    v.save_as(twice)
    assert [sorted(f.values()) for f in _fields(twice)] == [["Yes", "hodnota 2"]] * 2


def test_fields_without_a_list_are_adopted(work, pdfs):
    """Soubor z jiného programu (i výtah z PDF-boye do 0.14.0): pole na stranách jsou, seznam polí v dokumentu chybí."""
    src, out = _form(str(work / "formular.pdf")), str(work / "sloucene.pdf")
    d = pymupdf.open(src)
    d.xref_set_key(d.pdf_catalog(), "AcroForm", "null")
    lost = str(work / "bez_seznamu.pdf")
    d.save(lost)
    assert not pymupdf.open(lost).is_form_pdf
    v = VDoc.open(pdfs["druhy"])
    v.insert_file(v.page_count, lost)
    v.save_as(out)
    assert _fields(out)[-2:] == [{"pole10": "hodnota 1", "pole11": "Yes"}, {"pole20": "hodnota 2", "pole21": "Yes"}]


def test_signature_becomes_a_picture_when_it_cannot_be_valid(work, pdfs):
    """Ve výtahu a ve sloučeném souboru podpis neplatí: zůstane jeho vzhled, ale Acrobat nemá co hlásit jako porušené."""
    src = _form(str(work / "podepsane.pdf"), signed=True)
    part, both, same = str(work / "vytah.pdf"), str(work / "oba.pdf"), str(work / "cele.pdf")
    look = pymupdf.open(src)[0].get_pixmap(clip=(300, 600, 500, 660)).samples
    VDoc.open(src).save_as(part, rows=[0])
    v = VDoc.open(pdfs["druhy"])
    v.insert_file(0, src)
    v.save_as(both)
    for path in (part, both):
        d = pymupdf.open(path)
        assert d.get_sigflags() <= 0 and not re.search(r"/Sig\b", "".join(d.xref_object(x) for x in range(1, d.xref_length())))
        assert d[0].get_pixmap(clip=(300, 600, 500, 660)).samples == look
        assert _fields(path)[0] == {"pole10": "hodnota 1", "pole11": "Yes"}
    v = VDoc.open(src)                                            # celý dokument si podpis nechá, o jeho neplatnosti mluví okno
    v.save_as(same)
    assert pymupdf.open(same).get_sigflags() == 3


def test_second_copy_of_values_is_dropped_after_filling(work):
    """Formulář Adobe s XFA: Acrobat by po vyplnění ukázal staré hodnoty. Bez vyplnění se na XFA nesahá."""
    src, out = _form(str(work / "xfa.pdf"), xfa=True), str(work / "ulozene.pdf")

    def xfa(path):
        d = pymupdf.open(path)
        form, key = _acro(d)
        return d.xref_get_key(form, key + "XFA")[0]
    v = VDoc.open(src)
    v.rotate([0], 90)
    v.save_as(out)
    assert xfa(out) != "null"
    v = VDoc.open(src)
    x = next(w.xref for w in v.sources[0].doc[0].widgets() if w.field_name == "pole10")
    assert annots.set_fields(v, {(0, x): "nová"}) == 1
    v.save_as(out)
    assert xfa(out) == "null" and _fields(out)[0]["pole10"] == "nová"


def test_flat_copy(work, pdfs):
    src = _form(str(work / "formular.pdf"), empty_sign=True)
    v = VDoc.open(src)
    annots.image(v, 0, pymupdf.Rect(300, 100, 400, 160), pdfs["siroky"])
    annots.note(v, 0, pymupdf.Point(500, 100), "lístek zůstane")
    page = v.sources[0].doc[1]
    page.add_highlight_annot(page.search_for("Smlouva")[0]).update()
    doc = v.build()
    before = [doc[i].get_pixmap(clip=(0, 0, 480, 590)).samples for i in range(2)]
    done, notes = edits.flatten(doc)
    assert (done, notes) == (6, 1)                                # 4 pole, obrázek a zvýraznění; prázdné místo pro podpis zmizí
    out = str(work / "napevno.pdf")
    doc.save(out)
    d = pymupdf.open(out)
    assert not d.is_form_pdf and [a.type[1] for a in d[0].annots()] == ["Text"] and not list(d[1].annots())
    assert [x["uri"] for x in d[0].get_links()] == ["https://priklad.cz"]
    assert "hodnota 1" in d[0].get_text() and "hodnota 2" in d[1].get_text()
    after = [d[i].get_pixmap(clip=(0, 0, 480, 590)).samples for i in range(2)]
    assert max(abs(a - b) for a, b in zip(b"".join(before), b"".join(after))) <= 3, "napevno vypadá strana jinak"
    assert len(annots.list_annots(v)) >= 3, "otevřený dokument se kopií napevno nemění"


def test_flat_copy_from_window(win, app, work, monkeypatch):
    tab = win.open_path(_form(str(work / "formular.pdf")))
    out = str(work / "napevno.pdf")
    monkeypatch.setattr(dialogs, "save_path", lambda *a, **k: out)
    win.cmd.run("file.save_flat")
    assert _fields(out) == [{}, {}] and "hodnota 1" in pymupdf.open(out)[0].get_text()
    assert not tab.vdoc.dirty and [w.field_value for w in tab.vdoc.sources[0].doc[0].widgets()][0] == "hodnota 1"


@pytest.mark.parametrize("clear", [True, False])
def test_white_paper_of_signature(work, clear):
    """Naskenovaný podpis má bílé pozadí: text pod ním musí zůstat vidět (vypnout to jde v nabídce)."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 60))
    pix.set_rect(pix.irect, (255, 255, 255))
    pix.set_rect(pymupdf.IRect(80, 20, 120, 40), (0, 0, 160))
    sign = str(work / "podpis.png")
    pix.save(sign)
    d = pymupdf.open()
    d.new_page().draw_rect((100, 100, 300, 160), color=None, fill=(1, 0.8, 0.8))
    src, out = str(work / "strana.pdf"), str(work / "s_podpisem.pdf")
    d.save(src)
    v = VDoc.open(src)
    annots.image(v, 0, pymupdf.Rect(100, 100, 300, 160), sign, clear=clear)
    v.save_as(out)
    shot = pymupdf.open(out)[0].get_pixmap()
    assert shot.pixel(110, 110)[1] == (204 if clear else 255) and shot.pixel(200, 130)[2] > 100 > shot.pixel(200, 130)[0]


def test_last_pictures_are_at_hand(win, app, pdfs, tmp_path):
    files = []
    for n in range(10):
        files.append(str(tmp_path / f"podpis{n}.png"))
        pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False).save(files[-1])
    tab = win.open_path(pdfs["text"])
    for p in [*files, files[4]]:
        sign_ui.use(win, p)
    assert tab.image_path == files[4] and tab.view.tool == "rect"
    assert sign_ui.known(win) == [files[4], *(f for f in files[:1:-1] if f != files[4])][:sign_ui.KEEP]
    os.remove(files[9])
    menu = sign_ui._menu(win)
    names = [a.text() for a in menu.actions() if a.text()]
    assert names[:2] == ["podpis4.png", "podpis8.png"] and "podpis9.png" not in names
    assert not menu.actions()[0].icon().isNull()
    menu.actions()[1].trigger()
    assert tab.image_path == files[8]
    white = next(a for a in menu.actions() if a.text().startswith("Bílý papír"))
    assert white.isChecked()
    white.trigger()
    assert not sign_ui.clear_paper(win)
    next(a for a in menu.actions() if a.text().startswith("Zapomenout")).trigger()
    assert sign_ui.known(win) == []


def test_status_line_after_undo_past_the_end(win, app, pdfs):
    tab = win.open_path(pdfs["text"])
    last = tab.vdoc.page_count - 1
    tab.view.goto(last)
    win.cmd.run("page.duplicate")
    settle(win, app)
    tab.view.goto(last + 1)
    tab.vdoc.undo()
    chrome.update_status(win)                                     # strana, na které se stálo, už není
    assert win.lbl["page"].text() == f"Strana {last + 1} / {last + 1}"


def test_redaction_with_a_hole_in_object_numbers(work):
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((72, 100), "TAJNE a zbytek")
    d.xref_set_key(d.pdf_catalog(), "StructTreeRoot", "<</Type/StructTreeRoot>>")
    spare = d.get_new_xref()
    d.update_object(spare, "<</Volny true>>")
    d.update_object(d.get_new_xref(), "<</Posledni true>>")
    raw = d.tobytes(garbage=0)
    at = raw.rindex(b"xref\n", 0, raw.rindex(b"startxref"))
    count = int(re.match(rb"xref\n0 (\d+)", raw[at:]).group(1))
    rows = raw[raw.index(b"\n", at + 5) + 1:][:20 * count]
    lines = [rows[20 * k:20 * k + 20] for k in range(count)]
    holed = raw[:at] + b"xref\n0 %d\n" % spare + b"".join(lines[:spare]) + b"%d %d\n" % (spare + 1, count - spare - 1) \
        + b"".join(lines[spare + 1:]) + raw[at + len(b"xref\n0 %d\n" % count) + 20 * count:]
    doc = pymupdf.open("pdf", holed)
    with pytest.raises(Exception):
        doc.xref_get_key(spare, "Type")
    page = doc[0]
    page.add_redact_annot(page.search_for("TAJNE")[0])
    from pdfboy.core.redact import finalize_redactions
    assert finalize_redactions(doc) == 1
    assert "TAJNE" not in doc[0].get_text() and "zbytek" in doc[0].get_text()


def test_catalog_helpers_tolerate_plain_documents(pdfs):
    d = pymupdf.open(pdfs["text"])
    catalog.drop_xfa(d)
    catalog.mend_form(d)
    assert catalog.unsign(d) == 0 and d.xref_get_key(d.pdf_catalog(), "AcroForm")[0] == "null"


def test_print_choices_are_remembered(win, app, pdfs, monkeypatch):
    """Papír, oboustranný a černobílý tisk se příště nabídnou znovu; poškozený záznam tisku nezabrání."""
    import json

    from PySide6.QtGui import QPageSize
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter

    from pdfboy.ui import printing
    seen = []

    class Dialog(QPrintDialog):
        def exec(self):
            seen.append(self.printer().pageLayout().pageSize().id())
            self.printer().setPageSize(QPageSize(QPageSize.PageSizeId.A5))
            return QPrintDialog.DialogCode.Accepted
    monkeypatch.setattr(printing, "QPrintDialog", Dialog)
    monkeypatch.setattr(printing, "paint_pages", lambda *a, **k: 1)
    win.open_path(pdfs["text"])
    win.cmd.run("file.print")
    win.cmd.run("file.print")
    assert seen[1] == QPageSize.PageSizeId.A5 != seen[0]
    saved = json.loads(json.dumps(win.cfg.state["print"]))        # do souboru nastavení jen čísla a texty
    win.cfg.state["print"] = {"printer": "", "paper": "nesmysl"}
    win.cmd.run("file.print")
    assert len(seen) == 3

    class Paper:                                                  # tiskárna, která umí všechno (ta ve zkoušce oboustranně neumí)
        def __getattr__(self, name):
            return lambda value: self.__dict__.setdefault("got", {}).__setitem__(name, value)
    p = Paper()
    printing.recall(p, {**saved, "printer": "", "duplex": QPrinter.DuplexMode.DuplexLongSide.value, "color": QPrinter.ColorMode.GrayScale.value})
    assert p.got["setDuplex"] == QPrinter.DuplexMode.DuplexLongSide and p.got["setColorMode"] == QPrinter.ColorMode.GrayScale
    p = Paper()
    printing.recall(p, {**saved, "printer": "Tiskárna, která tu není"})
    assert "got" not in p.__dict__


def _choice_form(path):
    d = pymupdf.open()
    pg = d.new_page()
    for k, (name, value) in enumerate((("stat", ""), ("obec", "Brno"))):
        w = pymupdf.Widget()
        w.field_type, w.field_name, w.rect = pymupdf.PDF_WIDGET_TYPE_COMBOBOX, name, pymupdf.Rect(72, 100 + 40 * k, 300, 124 + 40 * k)
        w.choice_values = [("CZ", "Česko"), ("SK", "Slovensko")] if name == "stat" else ["Praha", "Brno"]
        w.field_value = value
        pg.add_widget(w)
    w = pymupdf.Widget()
    w.field_type, w.field_name, w.rect = pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "souhlas", pymupdf.Rect(72, 200, 90, 218)
    pg.add_widget(w)
    d.save(path)
    return path


def _values(path):
    return {w.field_name: w.field_value for w in pymupdf.open(path)[0].widgets()}


def test_form_window_writes_only_what_was_touched(win, app, work, monkeypatch):
    """Tabulka polí po OK přepsala nevybraný seznam první možností („Praha“), i když se ho nikdo nedotkl."""
    from PySide6.QtWidgets import QComboBox, QDialog, QTableWidget
    src, out = _choice_form(str(work / "vyber.pdf")), str(work / "vyplneny.pdf")
    tab = win.open_path(src)
    pick = []

    def fill(dlg):
        boxes = [dlg.findChild(QTableWidget).cellWidget(r, 2) for r in range(3)]
        stat = next(b for b in boxes if isinstance(b, QComboBox) and b.findText("Česko") >= 0)
        assert stat.currentText() == (pick[-2] if len(pick) > 1 else "")
        if pick:
            stat.setCurrentText(pick[-1])
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, "exec", fill)
    win.cmd.run("form.fill")
    assert not tab.vdoc.dirty and not tab.vdoc.can_undo()
    pick.append("Česko")
    win.cmd.run("form.fill")
    tab.vdoc.save_as(out)
    assert _values(out) == {"stat": "CZ", "obec": "Brno", "souhlas": _values(src)["souhlas"]}, "do souboru patří kód možnosti"
    assert "Česko" in pymupdf.open(out)[0].get_text() and "CZ" not in pymupdf.open(out)[0].get_text()
    pick.append("Slovensko")                                      # znovu otevřená tabulka ukazuje „Česko“, ne kód
    win.cmd.run("form.fill")
    tab.vdoc.save_as(out)
    assert _values(out)["stat"] == "SK"


@pytest.mark.parametrize("own_look", [False, True])
def test_cleared_field_is_really_empty(work, own_look):
    """Vymazaná hodnota zůstávala v souboru i na straně, i když program hlásil změnu."""
    d = pymupdf.open()
    w = pymupdf.Widget()
    w.field_type, w.field_name, w.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "jmeno", pymupdf.Rect(72, 100, 300, 124)
    d.new_page().add_widget(w)
    src, out = str(work / "pole.pdf"), str(work / "prazdne.pdf")
    d.save(src)
    v = VDoc.open(src)
    x = annots.form_fields(v)[0]["xref"]
    text = "Příliš žluťoučký" if own_look else "Plain text"
    for value in (text, "", text, ""):
        assert annots.set_fields(v, {(0, x): value}) == 1
        v.save_as(out)
        assert _values(out)["jmeno"] == value
        assert " ".join(pymupdf.open(out)[0].get_text().split()) == value
    v.undo()
    assert annots.form_fields(v)[0]["value"] == text and text.split()[0] in v.load(0).get_text()


def test_signature_photographed_by_phone(work):
    """Fotka podpisu: telefon ji ukládá na bok s poznámkou „otoč mě“ a papír na ní není bílý, ale šedý se stínem."""
    import numpy as np
    from PIL import Image
    h, w = 900, 1600
    shade = np.linspace(215, 140, w)[None, :] * np.linspace(1.0, 0.85, h)[:, None]           # stín přes papír
    a = np.repeat(shade[:, :, None], 3, axis=2)
    a[400:460, 300:1300] = (30, 40, 120)                                                       # tah vodorovně
    a[200:460, 300:360] = (30, 40, 120)                                                        # a vlevo nahoru: tvar L
    side = Image.fromarray(a.astype(np.uint8)).rotate(90, expand=True)                         # uložená na bok
    exif = Image.Exif()
    exif[0x0112] = 6                                                                           # prohlížeč ji otočí o 90° zpátky
    photo = str(work / "podpis.jpg")
    side.save(photo, exif=exif, quality=92)
    d = pymupdf.open()
    d.new_page().draw_rect((90, 90, 330, 300), color=None, fill=(1, 0.9, 0.7))
    src, out = str(work / "strana.pdf"), str(work / "s_podpisem.pdf")
    d.save(src)
    v = VDoc.open(src)
    annots.image(v, 0, pymupdf.Rect(100, 100, 260, 190), photo, clear=True)
    v.save_as(out)
    shot = pymupdf.open(out)[0].get_pixmap()
    paper = shot.pixel(95, 95)
    for x, y in ((104, 104), (180, 110), (255, 186), (255, 104), (110, 186)):
        assert all(abs(p - q) <= 8 for p, q in zip(shot.pixel(x, y), paper)), f"kolem podpisu nesmí zůstat šedý obdélník {x, y}"
    assert sum(shot.pixel(180, 143)) < 330 and sum(shot.pixel(133, 125)) < 330, "podpis stojí vzhůru a je vidět"
    assert os.path.getsize(out) < 3_000_000
