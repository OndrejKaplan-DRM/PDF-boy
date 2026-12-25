"""Úpravy strany: oprava textu, vodoznak, číslování, ořez, razítka, kreslení, posun poznámek a pole formuláře na místě."""
import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from uihelp import copy_of, settle

from pdfboy.core import annots, edits, retype, textfix
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, dialogs, edit_ui


def _doc(path, turned=0):
    """Strana s textem ve vloženém písmu (tučný kus uprostřed) a s druhou stranou."""
    t = pymupdf.open()
    tp = t.new_page(width=420, height=300)
    tp.insert_htmlbox(pymupdf.Rect(30, 40, 400, 130), '<p style="font-family:serif;font-size:14px">Kupující zaplatí cenu <b>1 250 Kč</b> do deseti '
                      'dnů.<br>Druhý řádek textu smlouvy.</p>')
    tp.draw_line((30, 166), (260, 166))
    t.subset_fonts()                                               # jako z Wordu: ve vloženém písmu jen použitá písmena
    d = pymupdf.open()
    w, h = (300, 420) if turned in (90, 270) else (420, 300)
    pg = d.new_page(width=w, height=h)
    pg.show_pdf_page(pg.rect, t, 0, rotate=turned)
    pg.set_rotation(turned)
    d.new_page(width=420, height=300).insert_text((50, 50), "strana dve")
    d.save(path)
    return VDoc.open(path)


def _rects(vdoc, row, start):
    return [pymupdf.Rect(w[:4]) for w in vdoc.load(row).get_text("words") if w[4].startswith(start)]


def _flat(vdoc, row=0):
    return " ".join(w[4] for w in textfix.words(vdoc.load(row), sort=False))


# ---------- oprava textu ----------
@pytest.mark.parametrize("turned", [0, 90, 180, 270])
def test_correction_keeps_the_font_and_the_rest(work, turned):
    v = _doc(str(work / "smlouva.pdf"), turned)
    before = v.load(0).get_pixmap().samples
    fonts = {f[3] for f in v.load(0).get_fonts()}
    found = retype.text_at(v, 0, _rects(v, 0, "Kupuj"))
    assert found["text"] == "Kupující zaplatí cenu 1 250 Kč do deseti dnů."
    res = retype.replace_text(v, found, "Kupující zaplatí cenu 1 520 Kč do deseti dnů.")
    assert res == {"pozn": "", "zmena": True}
    assert "cenu 1 520 Kč do deseti dnů. Druhý řádek textu smlouvy." in _flat(v)
    assert "250" not in _flat(v) and {f[3] for f in v.load(0).get_fonts()} == fonts      # stejné písmo, starý text je pryč
    v.undo()
    assert v.load(0).get_pixmap().samples == before
    v.redo()
    v.save_as(str(work / "nova.pdf"))
    assert "cenu 1 520 Kč do deseti dnů." in _flat(VDoc.open(str(work / "nova.pdf")))


def test_correction_moves_only_the_words_behind(work):
    """Slova před opravou se nehnou ani o bod; slova za ní se posunou a vypadají stejně."""
    v = _doc(str(work / "a.pdf"))
    old = {w[4]: w[:4] for w in v.load(0).get_text("words")}
    retype.replace_text(v, retype.text_at(v, 0, _rects(v, 0, "Kupuj")), "Kupující zaplatí celou cenu 1 250 Kč do deseti dnů.")
    new = {w[4]: w[:4] for w in v.load(0).get_text("words")}
    assert old["Kupující"] == new["Kupující"] and old["zaplatí"] == new["zaplatí"]
    assert new["deseti"][0] > old["deseti"][0] + 10 and abs((new["deseti"][2] - new["deseti"][0]) - (old["deseti"][2] - old["deseti"][0])) < 0.5
    assert old["smlouvy."] == new["smlouvy."]


def test_correction_with_letters_the_font_does_not_have(work):
    v = _doc(str(work / "a.pdf"))
    res = retype.replace_text(v, retype.text_at(v, 0, _rects(v, 0, "Druh")), "Druhý řádek textu WXQ.")
    assert res["zmena"] and "Druhý řádek textu WXQ." in _flat(v)
    assert "neobsahuje" in res["pozn"]                             # uživatel se dozví, že písmo je jen podobné


@pytest.mark.parametrize("turned", [0, 90])
@pytest.mark.parametrize("new", ["však", "nejdříve však"])
def test_letter_without_an_outline_is_never_printed_blank(work, new, turned):
    """Výřez písma v tabulkách slibuje „š“, obrys k němu ale nemá. Do 0.19.3 to zakryly přesahy sousedních písmen a vytisklo se „v ak“."""
    d = pymupdf.open()
    p = d.new_page(width=420, height=500)
    p.insert_htmlbox(pymupdf.Rect(40, 60, 380, 480), '<p style="font-family:serif;font-size:12px">Tato smlouva se uzavírá mezi společností Příkladná, '
                     's. r. o., jako pronajímatelem, a panem Řehořem Příkladným jako nájemcem na dobu určitou do konce roku.</p>')
    d.subset_fonts()
    p.set_rotation(turned)
    path = str(work / "vyrez.pdf")
    d.save(path)
    v = VDoc.open(path)
    found = retype.text_at(v, 0, _rects(v, 0, "určitou"))
    res = retype.replace_text(v, found, found["text"].replace("určitou", new))
    page = v.load(0)
    assert f"dobu {new} do konce" in _flat(v) and "neobsahuje" in res["pozn"]
    inks = [_ink(page, c) for b in page.get_text("rawdict")["blocks"] for ln in b["lines"] for s in ln["spans"] for c in s["chars"] if c["c"] == "š"]
    assert inks and min(inks) > 0.03, "písmeno je v textu, ale na straně po něm zůstalo prázdné místo"


def _ink(page, char) -> float:
    """Jaký podíl vnitřku znaku je opravdu nakreslený."""
    box = pymupdf.Rect(char["bbox"]) * page.rotation_matrix
    inside = pymupdf.Rect(box.x0 + 0.25 * box.width, box.y0 + 0.25 * box.height, box.x1 - 0.25 * box.width, box.y1 - 0.25 * box.height)
    pix = page.get_pixmap(clip=inside, dpi=300, colorspace=pymupdf.csGRAY)
    return sum(v < 128 for v in pix.samples) / max(1, len(pix.samples))


def test_removed_word_closes_the_gap(work):
    v = _doc(str(work / "a.pdf"))
    old = {w[4]: w[:4] for w in v.load(0).get_text("words")}
    retype.replace_text(v, retype.text_at(v, 0, _rects(v, 0, "Druh")), "Druhý textu smlouvy.")
    new = {w[4]: w[:4] for w in v.load(0).get_text("words")}
    assert "řádek" not in new and new["Druhý"] == old["Druhý"]
    assert abs((new["textu"][0] - new["Druhý"][2]) - (old["řádek"][0] - old["Druhý"][2])) < 1


@pytest.mark.parametrize("narrow", [0.7, 1.0])
def test_correction_follows_narrowed_type(work, narrow):
    """Zúžené písmo (Tz) a font bez převodní tabulky: oprava má stejnou šířku písma jako zbytek řádku."""
    d = pymupdf.open()
    p = d.new_page(width=400, height=200)
    tw = pymupdf.TextWriter(p.rect)
    tw.append((50, 100), "Cena celkem 1000 korun", font=pymupdf.Font("helv"), fontsize=12)
    tw.write_text(p, morph=(pymupdf.Point(50, 100), pymupdf.Matrix(narrow, 1)))
    path = str(work / "uzke.pdf")
    d.save(path)
    v = VDoc.open(path)
    old = {w[4]: w[:4] for w in v.load(0).get_text("words")}
    retype.replace_text(v, retype.text_at(v, 0, _rects(v, 0, "Cena")), "Cena celkem 2000 korun")
    new = {w[4]: w[:4] for w in v.load(0).get_text("words")}
    assert abs((new["2000"][2] - new["2000"][0]) - (old["1000"][2] - old["1000"][0])) < 1.2
    assert max(abs(a - b) for a, b in zip(new["korun"], old["korun"])) < 0.01      # vešlo se: zbytek řádku se nehnul


def test_text_is_not_found_on_an_empty_place(work, pdfs):
    v = _doc(str(work / "a.pdf"))
    assert retype.text_at(v, 0, [pymupdf.Rect(300, 250, 303, 253)]) is None


# ---------- vodoznak, číslování, ořez ----------
def test_watermark_numbers_and_crop_go_back(work):
    v = _doc(str(work / "a.pdf"), 90)
    v.rotate([1], 180)
    before = [v.load(r).get_pixmap().samples for r in (0, 1)]
    assert edits.watermark(v, [0, 1], "KOPIE") == 2 and all("KOPIE" in _flat(v, r) for r in (0, 1))
    assert edits.running_text(v, [0, 1], "Strana {n} z {N}", "dole vpravo", start=5) == 2
    assert "Strana 5 z 6" in _flat(v, 0) and "Strana 6 z 6" in _flat(v, 1)
    for r in (0, 1):                                               # vpravo dole tak, jak je strana vidět
        box = (_rects(v, r, "Strana")[0] * v.to_view(r)).normalize()
        w, h = v.page_size(r)
        assert box.y0 > h * 0.85 and box.x0 > w * 0.5
    w, h = v.page_size(0)
    want = (pymupdf.Rect(20, 30, 220, 130) * ~v.to_view(0)).normalize()
    assert edits.crop(v, [0], 0, want) == 1
    assert tuple(round(x) for x in v.page_size(0)) == (200, 100)
    assert edits.uncrop(v, [0, 1]) == 1 and tuple(v.page_size(0)) == (w, h)
    while v.can_undo():
        v.undo()
    assert [v.load(r).get_pixmap().samples for r in (0, 1)] == before


# ---------- poznámky ----------
def test_stamp_shape_and_move(work):
    v = _doc(str(work / "a.pdf"))
    edits.text_stamp(v, 0, (200, 200), "SCHVÁLENO", "25. 12. 2026")
    edits.shape(v, 0, "šipka", [(50, 250), (150, 250)])
    edits.shape(v, 0, "pero", [(10, 10), (20, 30), (30, 10)])
    kinds = {a["type"]: a for a in annots.list_annots(v)}
    assert set(kinds) == {"Stamp", "Line", "Ink"}
    a = kinds["Stamp"]
    assert edits.place_annot(v, 0, a["xref"], a["rect"] + (30, -50, 30, -50))
    now = next(x for x in annots.list_annots(v) if x["type"] == "Stamp")["rect"]
    assert abs(now.x0 - a["rect"].x0 - 30) < 0.6 and abs(now.y0 - a["rect"].y0 + 50) < 0.6
    v.undo()
    now = next(x for x in annots.list_annots(v) if x["type"] == "Stamp")["rect"]
    assert abs(now.x0 - a["rect"].x0) < 0.6


# ---------- v okně ----------
def _at(view, row, x, y) -> QPoint:
    """Bod strany → bod v okně."""
    return view.on_screen(row, pymupdf.Rect(x, y, x + 0.1, y + 0.1)).topLeft()


def _drag(view, a: QPoint, b: QPoint):
    vp, left, none = view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    QTest.mousePress(vp, left, none, a)
    for k in (0.3, 0.7, 1):
        QTest.mouseMove(vp, a + QPoint(round((b - a).x() * k), round((b - a).y() * k)))
    QTest.mouseRelease(vp, left, none, b)


def _click(view, p: QPoint):
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p)


def test_stamp_from_menu_then_move_and_delete_by_mouse(win, app, pdfs, work, monkeypatch):
    win.open_path(copy_of(pdfs, "text", work))
    settle(win, app)
    tab = win.tab()
    monkeypatch.setattr(dialogs, "ask_hook", lambda title, fields: {f["key"]: f["default"] for f in fields})
    win.cmd["annot.stamp"].trigger()
    _click(tab.view, _at(tab.view, 0, 300, 300))
    win.cmd["annot.draw_arrow"].trigger()                          # druhý nástroj hned po prvním
    _drag(tab.view, _at(tab.view, 0, 80, 500), _at(tab.view, 0, 200, 520))
    QTest.keyClick(tab.view, Qt.Key.Key_Escape)
    assert tab.view.tool is None
    stamp = next(a for a in annots.list_annots(tab.vdoc) if a["type"] == "Stamp")
    mid = (stamp["rect"].tl + stamp["rect"].br) / 2
    _drag(tab.view, _at(tab.view, 0, *mid), _at(tab.view, 0, mid.x + 60, mid.y + 40))
    moved = next(a for a in annots.list_annots(tab.vdoc) if a["type"] == "Stamp")
    assert abs(moved["rect"].x0 - stamp["rect"].x0 - 60) < 3 and abs(moved["rect"].y0 - stamp["rect"].y0 - 40) < 3
    _click(tab.view, _at(tab.view, 0, 140, 510))                   # na čáru šipky
    assert tab.view.picked["type"] == "Line"
    QTest.keyClick(tab.view, Qt.Key.Key_Delete)
    assert [a["type"] for a in annots.list_annots(tab.vdoc)] == ["Stamp"]
    win.cmd["edit.undo"].trigger()
    assert len(annots.list_annots(tab.vdoc)) == 2


def test_text_under_the_mouse_is_still_selected(win, app, pdfs, work):
    """Rámeček kolem odstavce nesmí vzít označování textu uvnitř."""
    win.open_path(copy_of(pdfs, "text", work))
    settle(win, app)
    tab = win.tab()
    w = tab.vdoc.load(0).get_text("words")[3]
    edits.shape(tab.vdoc, 0, "obdélník", [(w[0] - 60, w[1] - 60), (w[2] + 60, w[3] + 60)])
    tab.view.viewport().update()
    app.processEvents()
    _drag(tab.view, _at(tab.view, 0, w[0] + 2, (w[1] + w[3]) / 2), _at(tab.view, 0, w[2] - 2, (w[1] + w[3]) / 2))
    assert w[4] in tab.view.selected_text()


def test_fix_text_from_selection_and_by_click(win, app, work, monkeypatch):
    v = _doc(str(work / "smlouva.pdf"))
    v.close()
    win.open_path(str(work / "smlouva.pdf"))
    settle(win, app)
    tab = win.tab()
    monkeypatch.setattr(annot_ui, "text_hook", lambda title: "Druhý odstavec textu smlouvy.")
    win.cmd["edit.fix_text"].trigger()                             # nic není označené: nástroj na kliknutí
    r = _rects(tab.vdoc, 0, "smlouvy")[0]
    _click(tab.view, _at(tab.view, 0, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))
    assert "Druhý odstavec textu smlouvy." in _flat(tab.vdoc)
    win.cmd["edit.undo"].trigger()
    assert "Druhý řádek textu smlouvy." in _flat(tab.vdoc)


def test_numbers_watermark_and_all_hits_from_window(win, app, pdfs, work, monkeypatch):
    win.open_path(copy_of(pdfs, "text", work))
    settle(win, app)
    tab = win.tab()
    monkeypatch.setattr(dialogs, "ask_hook", lambda title, fields: {f["key"]: f["default"] for f in fields})
    n = tab.vdoc.page_count
    assert edit_ui.running_text(win) == n and f"1 / {n}" in _flat(tab.vdoc)
    assert edit_ui.watermark(win) == n and "KOPIE" in _flat(tab.vdoc, n - 1)
    monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: True)
    tab.search.set("KOPIE")
    assert edit_ui.redact_hits(win) == n == tab.vdoc.redact_pending
    win.cmd["edit.undo"].trigger()
    assert tab.vdoc.redact_pending == 0


def test_form_is_filled_right_on_the_page(win, app, pdfs, work):
    win.open_path(copy_of(pdfs, "formular", work))
    settle(win, app)
    tab = win.tab()
    fields = tab.view.things(0)[1]
    text = next(f for f in fields if f["type"] == "Text")
    mid = (text["rect"].tl + text["rect"].br) / 2
    _click(tab.view, _at(tab.view, 0, *mid))
    ed = tab.view.field_edit
    assert ed is not None and ed.hasFocus() or ed.isVisible()
    ed.selectAll()
    QTest.keyClicks(ed, "Tomas Horak")                             # T a H jsou jinak zkratky okna
    QTest.keyClick(ed, Qt.Key.Key_Return)
    assert annots.field(tab.vdoc, 0, text["xref"])["value"] == "Tomas Horak"
    box = next((f for f in fields if f["type"] == "CheckBox"), None)
    if box:
        was = annots.field(tab.vdoc, 0, box["xref"])["on"]
        mid = (box["rect"].tl + box["rect"].br) / 2
        _click(tab.view, _at(tab.view, 0, *mid))
        assert annots.field(tab.vdoc, 0, box["xref"])["on"] != was


def _radio_doc(path):
    """Otázka se dvěma přepínači, jak ji dělá Acrobat: jedno pole, dvě kolečka, popisek vedle kolečka."""
    d = pymupdf.open()
    page = d.new_page(width=400, height=300)
    group = d.get_new_xref()
    d.update_object(group, "<<>>")
    kids = []
    for k, text in enumerate(("1 měsíc", "3 měsíce")):
        y = 60 + 30 * k
        page.insert_htmlbox((92, y - 2, 200, y + 16), text)
        looks = []
        for body in (b"0 0 12 12 re f", b"0 0 12 12 re S"):
            x = d.get_new_xref()
            d.update_object(x, "<</Type/XObject/Subtype/Form/BBox[0 0 12 12]>>")
            d.update_stream(x, body)
            looks.append(x)
        w = d.get_new_xref()
        d.update_object(w, f"<</Type/Annot/Subtype/Widget/Rect[72 {300 - y - 12} 84 {300 - y}]/F 4/Parent {group} 0 R/P {page.xref} 0 R"
                           f"/AS/{'Choice1' if k == 0 else 'Off'}/MK<</CA(l)>>/AP<</N<</Choice{k + 1} {looks[0]} 0 R/Off {looks[1]} 0 R>>>>>>")
        kids.append(f"{w} 0 R")
    d.update_object(group, f"<</FT/Btn/Ff 49152/T(obdobi)/V/Choice1/Kids[{' '.join(kids)}]>>")
    d.xref_set_key(page.xref, "Annots", f"[{' '.join(kids)}]")
    form = d.get_new_xref()                                        # samostatný objekt jako z Acrobatu (vkládání PyMuPDF ho umělo vymazat)
    d.update_object(form, f"<</Fields[{group} 0 R]/DA(/Helv 0 Tf 0 g)>>")
    d.xref_set_key(d.pdf_catalog(), "AcroForm", f"{form} 0 R")
    d.save(path)
    return VDoc.open(path), group


def test_radio_buttons_are_one_question(work):
    """Přepínače téhož pole jsou v tabulce jedna otázka s popisky ze strany; hodnota se uloží jako jméno stavu a druhý zhasne."""
    v, _ = _radio_doc(str(work / "volby.pdf"))
    fields = annots.form_fields(v)
    (g,) = annots.radio_groups(v, fields)
    assert [t for _, t in g["choices"]] == ["1 měsíc", "3 měsíce"] and g["value"] == g["choices"][0][0]
    other = g["choices"][1][0]
    assert annots.set_fields(v, {(0, other): True}) == 1
    out = str(work / "volby2.pdf")
    v.save_as(out)
    d = pymupdf.open(out)
    page = d[0]
    states = {w.on_state(): w.field_value for w in page.widgets()}
    kid = next(iter(page.widgets()))
    parent = int(d.xref_get_key(kid.xref, "Parent")[1].split()[0])
    assert d.xref_get_key(parent, "V") == ("name", "/Choice2"), "hodnota skupiny je jméno stavu"
    assert states["Choice1"] in (False, "Off") and states["Choice2"] not in (False, "Off")
    v.undo()
    assert annots.radio_groups(v, annots.form_fields(v))[0]["value"] is not None


def test_radio_buttons_in_the_form_window(win, app, work, monkeypatch):
    """Okno Vyplnit formulář: jeden řádek na otázku, výběr z popisků."""
    from PySide6.QtWidgets import QComboBox, QDialog, QTableWidget
    _radio_doc(str(work / "volby.pdf"))
    win.open_path(str(work / "volby.pdf"))
    settle(win, app)
    seen = {}

    def answer(dlg):
        table = dlg.findChild(QTableWidget)
        box = table.cellWidget(0, 2)
        seen["rows"], seen["texts"] = table.rowCount(), [box.itemText(i) for i in range(box.count())]
        assert isinstance(box, QComboBox)
        box.setCurrentIndex(1)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, "exec", answer)
    assert annot_ui.fill_form(win) == 1
    assert seen == {"rows": 1, "texts": ["1 měsíc", "3 měsíce"]}
    v = win.tab().vdoc
    (g,) = annots.radio_groups(v, annots.form_fields(v))
    assert g["value"] == g["choices"][1][0]


def test_two_copies_of_a_form_are_filled_separately(win, app, work, monkeypatch):
    """Dva exempláře téhož formuláře v jednom dokumentu mají stejná jména i čísla polí: v tabulce jsou to dvě otázky
    a volba ve druhé nesmí přepnout první."""
    from PySide6.QtWidgets import QDialog, QTableWidget
    for name in ("prvni.pdf", "druhy.pdf"):
        _radio_doc(str(work / name))
    win.open_path(str(work / "prvni.pdf"))
    settle(win, app)
    v = win.tab().vdoc
    v.insert_file(v.page_count, str(work / "druhy.pdf"))
    seen = []

    def answer(dlg):
        table = dlg.findChild(QTableWidget)
        seen.extend((table.item(r, 1).text(), table.cellWidget(r, 2).count()) for r in range(table.rowCount()))
        table.cellWidget(1, 2).setCurrentIndex(1)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, "exec", answer)
    assert annot_ui.fill_form(win) == 1
    assert seen == [("1", 2), ("2", 2)]
    first, second = annots.radio_groups(v, annots.form_fields(v))
    assert first["value"] == first["choices"][0][0] and second["value"] == second["choices"][1][0]


@pytest.mark.parametrize("angle", [0, 45, 90])
@pytest.mark.parametrize("text", ["DŮVĚRNÉ", "NEPLATNÉ", "Jen pro vnitřní potřebu"])
def test_watermark_fits_on_the_page(pdfs, angle, text):
    """Vodorovný nápis byl širší než strana a krajní písmena chyběla."""
    v = VDoc.open(pdfs["druhy"])
    edits.watermark(v, [0], text, angle=angle)
    page = v.load(0)
    spots = [c[2] for s in page.get_texttrace() for c in s["chars"] if s["size"] > 20]
    assert len(spots) >= len(text.replace(" ", ""))
    assert all(page.rect.contains(pymupdf.Point(p)) for p in spots)
    words = page.get_text("words")
    assert text.split()[0] in " ".join(w[4] for w in words)
