"""Strana, která nezačíná v rohu listu (ořez), a k tomu otočená: pruh začernění, posunutý podpis, razítko, opravené slovo
i vrstva po čtení musí padnout tam, kde je uživatel vidí (D-089). Míří se body zobrazené strany, měří se hotový obrázek.

Totéž platí pro strany s vlastní jednotkou (UserUnit, D-130)."""
from types import SimpleNamespace

import pymupdf
import pytest

from all_edits import EDITS, SECRET, in_units, make, word
from pdfboy.core import annots, edits, ocrboy_out, redact, retype
from pdfboy.core.ocr_common import strip_text
from pdfboy.core.vdoc import VDoc

GREEN = (0, 130, 0)


def cropped(path, turn=0, hidden=False):
    """List 600 × 800, vidět je z něj jen výřez s různým horním a dolním okrajem."""
    d = pymupdf.open()
    p = d.new_page(width=600, height=800)
    for k in range(16):
        p.insert_text((90, 100 + 40 * k), f"Radek cislo {k} a jeho text", fontsize=16, render_mode=3 if hidden else 0)
    p.set_cropbox(pymupdf.Rect(30, 40, 560, 740))
    p.set_rotation(turn)
    d.save(path)
    return path


def seen(page, rgb, tol=40):
    """Obdélník, který na obrazovce zabírají body dané barvy."""
    pix = page.get_pixmap(dpi=72)
    s, n, w = pix.samples, pix.n, pix.width
    hit = [i for i in range(w * pix.height) if all(abs(s[i * n + k] - rgb[k]) < tol for k in range(3))]
    xs, ys = [i % w for i in hit], [i // w for i in hit]
    return pymupdf.Rect(min(xs), min(ys), max(xs) + 1, max(ys) + 1) if hit else pymupdf.Rect()


def near(a, b, tol=2.5):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_bar_lies_over_what_it_removed(tmp_path, turn):
    v = VDoc.open(cropped(str(tmp_path / "a.pdf"), turn))
    want = pymupdf.Rect(150, 200, 330, 262)
    annots.redact_many(v, {0: [(want * ~v.to_view(0)).normalize()]})
    v.save_as(str(tmp_path / "b.pdf"))
    v.close()
    page = pymupdf.open(tmp_path / "b.pdf")[0]
    pix = page.get_pixmap(dpi=72)
    inside = [pix.pixel(x, y)[:3] for x in range(154, 328, 6) for y in range(204, 260, 6)]
    assert set(inside) == {(0, 0, 0)}


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_moved_picture_and_stamp_land_where_dropped(tmp_path, turn):
    pic = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 90, 30))
    pic.set_rect(pic.irect, GREEN)
    pic.save(tmp_path / "podpis.png")
    v = VDoc.open(cropped(str(tmp_path / "a.pdf"), turn))
    back = ~v.to_view(0)
    e = annots.image(v, 0, (pymupdf.Rect(100, 100, 190, 130) * back).normalize(), str(tmp_path / "podpis.png"))
    edits.place_annot(v, 0, e.xref, (pymupdf.Rect(300, 260, 390, 290) * back).normalize())
    assert near(seen(v.load(0), GREEN), (300, 260, 390, 290))
    v.undo()
    v.undo()
    edits.text_stamp(v, 0, pymupdf.Point(250, 300) * back, "SCHVÁLENO", color=(0, 130 / 255, 0))
    box = seen(v.load(0), GREEN)
    assert abs((box.x0 + box.x1) / 2 - 250) < 3 and abs((box.y0 + box.y1) / 2 - 300) < 3
    v.close()


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_corrected_word_stays_on_its_line(tmp_path, turn):
    v = VDoc.open(cropped(str(tmp_path / "a.pdf"), turn))
    line = next(pymupdf.Rect(w[:4]) for w in v.load(0).get_text("words") if w[4] == "7")
    found = retype.text_at(v, 0, [line])
    retype.replace_text(v, found, found["text"].replace("cislo", "číslo"))
    base = {s["text"].strip()[:6]: s["origin"] for b in v.load(0).get_text("dict")["blocks"] for ln in b.get("lines", ())
            for s in ln["spans"] if "7" in s["text"] or "číslo" in s["text"]}
    v.close()
    spots = list(base.values())
    assert len(spots) > 1 and max(p[1] for p in spots) - min(p[1] for p in spots) < 0.5


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_layer_after_reading_lies_on_the_words(tmp_path, turn):
    d = pymupdf.open(cropped(str(tmp_path / "a.pdf"), turn))
    word = SimpleNamespace(quad=(150, 248, 220, 248, 220, 263, 150, 263), text="Přečteno")
    ocrboy_out.add_layer(d[0], SimpleNamespace(source="ocr", lines=[SimpleNamespace(size=14.0, base=(150, 260, 300, 260), words=[word])]))
    got = next(pymupdf.Rect(w[:4]) * d[0].rotation_matrix for w in d[0].get_text("words") if w[4] == "Přečteno").normalize()
    assert abs(got.x0 - 150) < 2 and abs(got.x1 - 220) < 2 and got.y0 < 250 < 262 < got.y1 + 3


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_old_layer_leaves_whole_page(tmp_path, turn):
    d = pymupdf.open(cropped(str(tmp_path / "a.pdf"), turn, hidden=True))
    strip_text(d[0])
    assert d[0].get_text().strip() == ""


def test_big_area_is_removed_in_one_sweep(monkeypatch):
    """Po jedné značce na písmeno trvala strana s 3 500 písmeny dvě minuty a okno mezitím stálo."""
    d = pymupdf.open()
    p = d.new_page()
    for k in range(60):
        p.insert_text((40, 40 + 12 * k), "Drobny text pres celou stranu, aby bylo pod pruhem hodne pismen " * 2, fontsize=7)
    p.add_redact_annot(pymupdf.Rect(30, 25, 560, 790).quad, fill=(0, 0, 0), cross_out=False)
    marks, add = [], pymupdf.Page.add_redact_annot
    monkeypatch.setattr(pymupdf.Page, "add_redact_annot", lambda page, *a, **k: marks.append(1) or add(page, *a, **k))
    assert redact.finalize_redactions(d) == 1
    assert len(marks) == 2 and d[0].get_text().strip() == ""


# ---------- strany s vlastní jednotkou ----------
def edited(raw, name, path):
    """Uložený dokument po jedné úpravě: jestli v něm je a co je kde vidět. Lísteček poznámky má všude svou velikost, proto se neměří."""
    do, there = EDITS[name]
    v = VDoc()
    v.insert_bytes(0, raw, "smlouva.pdf", "Otevření")
    do(v)
    v.save_as(str(path))
    v.close()
    doc, boxes, shots = pymupdf.open(path), [], []
    done = there(doc)
    for page in doc:
        found = [(a.type[1], a.rect) for a in page.annots()]
        boxes += [("strana", page.rect), *((w[4], w[:4]) for w in page.get_text("words")), *(("odkaz", ln["from"]) for ln in page.get_links())]
        boxes += [f for f in found if f[0] != "Text"]
        shots.append(None if any(kind == "Text" for kind, _r in found) else page.get_pixmap(dpi=72))
    return done, [b[0] for b in boxes], [tuple(b[1]) for b in boxes], shots


def off(a, b) -> int:
    """Kolik bodů dvou obrázků se výrazně liší."""
    assert (a is None) == (b is None)
    return sum(abs(x - y) > 120 for x, y in zip(a.samples[::3], b.samples[::3], strict=True)) if a else 0


@pytest.mark.parametrize("name", EDITS)
def test_edit_lands_the_same_on_a_page_with_its_own_unit(tmp_path, name):
    turn, raw = list(EDITS).index(name) % 4 * 90, open(make(tmp_path / "a.pdf", whole=True), "rb").read()
    done, what, where, shots = edited(in_units(raw, 1, turn), name, tmp_path / "b.pdf")
    done2, what2, where2, shots2 = edited(in_units(raw, 2, turn), name, tmp_path / "c.pdf")
    assert done == done2 and what == what2 and all(near(a, b) for a, b in zip(where, where2))
    if name != "formulář":                                          # text v poli odsazuje od rámečku prohlížeč, v jednotkách strany
        assert max(off(a, b) for a, b in zip(shots, shots2, strict=True)) < 60


@pytest.mark.parametrize("unit", [0.5, 10])
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_marked_word_leaves_a_page_with_its_own_unit(tmp_path, turn, unit):
    """Na otočené straně padla značka vedle, slovo v souboru zůstalo a program ohlásil uloženo."""
    raw = open(make(tmp_path / "a.pdf", whole=True), "rb").read()
    v = VDoc()
    v.insert_bytes(0, in_units(raw, unit, turn), "vykres.pdf", "Otevření")
    annots.redact_mark(v, 0, [word(v, 0, SECRET)])
    v.save_as(str(tmp_path / "b.pdf"))
    v.close()
    page = pymupdf.open(tmp_path / "b.pdf")[0]
    assert SECRET not in page.get_text() and "Smlouva strana 1" in page.get_text()
