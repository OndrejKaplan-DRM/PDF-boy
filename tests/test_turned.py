"""Strany s uloženým otočením (/Rotate), jak je dělají skenery a jak je ukládá sám PDF-boy: text, odkazy, začernění
a psaní musí padnout tam, kam uživatel klepne. Vše myší v okně; kam klepnout, se bere z toho, co je vidět (D-070)."""
import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

import uihelp
from pdfboy.core import annots
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, ops

NOMOD, LEFT = Qt.KeyboardModifier.NoModifier, Qt.MouseButton.LeftButton
CZ = "Příliš žluťoučký kůň"


def make(path, stored):
    """Uživatel vidí vždy totéž (300 × 420 bodů, text rovně); liší se jen tím, jak je to v souboru uložené."""
    t = pymupdf.open()
    tp = t.new_page(width=300, height=420)
    for y, s in ((60, "Jmeno: TAJNE"), (120, "Verejny radek"), (180, "Hledane slovo"), (240, "Odkaz")):
        tp.insert_text((40, y), s, fontsize=16)
    seen = {w[4]: pymupdf.Rect(w[:4]) for w in tp.get_text("words")}
    d = pymupdf.open()
    w, h = (420, 300) if stored in (90, 270) else (300, 420)
    pg = d.new_page(width=w, height=h)
    pg.show_pdf_page(pg.rect, t, 0, rotate=stored)
    pg.set_rotation(stored)
    d.new_page()
    d[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": (seen["Odkaz"] * d[0].derotation_matrix).normalize(), "page": 1,
                      "to": pymupdf.Point(0, 0)})
    d.save(path)
    return seen


class Hand:
    """Ruka uživatele: body na papíře, jak ho vidí → myš v okně."""

    def __init__(self, win, app):
        self.win, self.app, self.view = win, app, win.tab().view

    def at(self, x, y) -> QPoint:
        v = self.view
        left, top, _w, _h = v._rects[0]
        k, dev = v.scale(), v._d()
        return QPoint(round((left + x * k - v.horizontalScrollBar().value()) / dev),
                      round((top + y * k - v.verticalScrollBar().value()) / dev))

    def drag(self, a, b):
        vp = self.view.viewport()
        QTest.mousePress(vp, LEFT, NOMOD, a)
        for k in range(1, 5):
            QTest.mouseMove(vp, QPoint(a.x() + (b.x() - a.x()) * k // 4, a.y() + (b.y() - a.y()) * k // 4))
        QTest.mouseRelease(vp, LEFT, NOMOD, b)
        uihelp.settle(self.win, self.app)

    def over(self, r):
        y = (r.y0 + r.y1) / 2
        self.drag(self.at(r.x0 + 2, y), self.at(r.x1 - 2, y))


def tones(page, box) -> int:
    """Počet tmavých bodů v obdélníku zobrazené strany."""
    pix = page.get_pixmap(clip=box, colorspace=pymupdf.csGRAY)
    return sum(b < 128 for b in pix.samples)


@pytest.mark.parametrize("stored", [0, 90, 180, 270])
def test_everything_lands_where_the_user_points(win, app, tmp_path, monkeypatch, stored):
    path = str(tmp_path / f"z{stored}.pdf")
    seen = make(path, stored)
    win.open_path(path)
    uihelp.settle(win, app)
    hand, view = Hand(win, app), win.tab().view
    hand.over(seen["Verejny"])
    assert view.selected_text() == "Verejny"
    r = seen["Odkaz"]
    assert view._link_at(0, view.to_page(0, hand.at((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))).page == (0, 1)
    r = seen["TAJNE"]
    annot_ui.set_tool(win, "redact")
    hand.drag(hand.at(r.x0 - 2, r.y0), hand.at(r.x1 + 2, r.y1))
    monkeypatch.setattr(annot_ui, "text_hook", lambda title: CZ)
    annot_ui.set_tool(win, "typewriter")
    QTest.mouseClick(view.viewport(), LEFT, NOMOD, hand.at(60, 320))
    annot_ui.set_tool(win, None)
    assert ops.save_over(win, asked=True)
    with pymupdf.open(path) as d:
        page = d[0]
        assert "TAJNE" not in page.get_text() and "Verejny" in page.get_text()
        assert tones(page, seen["TAJNE"]) > 0.9 * tones(page, seen["TAJNE"] + (2, 2, -2, -2)) > 100      # černý obdélník
        note = next(page.annots(types=[pymupdf.PDF_ANNOT_FREE_TEXT]))
        box = (note.rect * page.rotation_matrix).normalize()
        assert box.width > 4 * box.height and abs(box.x0 - 58) < 4 and box.y0 < 320 < box.y1, "text stojí rovně tam, kam se kliklo"
        assert note.info["content"] == CZ and tones(page, box) > 60


def test_rotate_save_and_redact_the_scan(win, app, tmp_path):
    """Sken naležato: R, uložit, začernit jméno, uložit. Ve verzi 0.12.0 jméno v souboru zůstalo."""
    path = str(tmp_path / "sken.pdf")
    seen = make(path, 0)
    win.open_path(path)
    win.cmd.run("page.rot_r")
    assert ops.save_over(win, asked=True)
    uihelp.settle(win, app)
    hand, r = Hand(win, app), seen["TAJNE"]
    shown = pymupdf.Rect(420 - r.y1, r.x0, 420 - r.y0, r.x1)       # po otočení doprava (strana je vysoká 420 bodů)
    annot_ui.set_tool(win, "redact")
    hand.drag(hand.at(shown.x0 - 1, shown.y0 - 1), hand.at(shown.x1 + 1, shown.y1 + 1))
    assert ops.save_over(win, asked=True)
    with pymupdf.open(path) as d:
        assert "TAJNE" not in d[0].get_text() and "Verejny" in d[0].get_text() and d[0].rotation == 90


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_highlight_follows_the_line(tmp_path, turn):
    """Fixa i podtržení jdou podél řádku, i když text na straně stojí svisle."""
    path = str(tmp_path / "a.pdf")
    make(path, turn)
    v = VDoc.open(path)
    page = v.load(0)
    words = [w for w in page.get_text("words") if w[4] in ("Verejny", "radek")]
    line = pymupdf.Rect(words[0][:4]) | pymupdf.Rect(words[1][:4])
    annots.markup(v, 0, [line], "highlight", style="fixa")
    page = v.load(0)
    a = next(page.annots())
    xs, ys = zip(*(pt for stroke in a.vertices for pt in stroke))  # rámeček poznámky má kolem tahu ještě okraj
    big, small = sorted((max(xs) - min(xs), max(ys) - min(ys)), reverse=True)
    assert big > 5 * small, "tah vede podél řádku"


def test_snapshot_takes_what_is_framed(win, app, tmp_path):
    path = str(tmp_path / "z.pdf")
    seen = make(path, 90)
    win.open_path(path)
    uihelp.settle(win, app)
    v, r = win.tab().view, seen["Hledane"]
    img = v.render_clip(0, (r * v.vdoc.load(0).derotation_matrix).normalize(), dpi=72)
    assert abs(img.width() - r.width) < 3 and abs(img.height() - r.height) < 3


# ---------- čeština ----------
def _ink_rows(path, box) -> tuple[int, int]:
    """Od kolikátého do kolikátého bodu výšky je v obdélníku něco nakresleno (jiným vykreslovačem než MuPDF)."""
    pdfium = pytest.importorskip("pypdfium2")
    doc = pdfium.PdfDocument(path)
    doc.init_forms()
    img = doc[0].render(scale=2, may_draw_forms=True).to_pil().convert("L").crop(tuple(int(v * 2) for v in box))
    b = img.point(lambda v: 255 if v < 110 else 0).getbbox()
    return (b[1] / 2, b[3] / 2) if b else (-1, -1)


@pytest.mark.parametrize("text", ["Jan Novak", "Žižkův šťavnatý ďatel, Řípec"])
def test_czech_text_in_a_field_is_not_cut(tmp_path, text):
    path, out = str(tmp_path / "f.pdf"), str(tmp_path / "o.pdf")
    d = pymupdf.open()
    page = d.new_page(width=300, height=100)
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect = "x", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(20, 20, 280, 60)
    w.text_font, w.text_fontsize = "Helv", 11
    page.add_widget(w)
    d.save(path)
    v = VDoc.open(path)
    f = annots.form_fields(v)[0]
    assert annots.set_fields(v, {(0, f["xref"]): text}) == 1
    v.save_as(out)
    top, bottom = _ink_rows(out, (21, 21, 279, 59))
    assert 8 < top < bottom < 30, f"text {top}–{bottom} v poli vysokém 38 bodů"
    with pymupdf.open(out) as d:
        page = d[0]
        assert next(page.widgets()).field_value == text


def test_typewriter_box_fits_czech_text_and_page(tmp_path):
    path, out = str(tmp_path / "a.pdf"), str(tmp_path / "o.pdf")
    make(path, 0)
    v = VDoc.open(path)
    annots.typewriter(v, 0, pymupdf.Point(200, 415), "Příliš žluťoučký kůň úpěl ďábelské ódy a nevejde se na šířku", 12)
    v.save_as(out)
    with pymupdf.open(out) as d:
        page = d[0]
        a = next(page.annots())
        assert a.rect in page.rect and a.rect.height > 25, "text se zalomil a zůstal na straně"
        assert "ďábelské" in a.get_text() and "šířku" in a.get_text()
