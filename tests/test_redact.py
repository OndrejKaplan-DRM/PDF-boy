"""Začernění: v souboru nesmí zůstat nic z toho, co pruh zakrývá, ani v poznámce, poli, odkazu nebo skryté kopii textu (D-074)."""
from collections import Counter

import pymupdf
import pytest
from uihelp import settle

from pdfboy.core import annots, search
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, edit_ui

BAR = pymupdf.Rect(100, 100, 220, 114)


def everything(path) -> str:
    """Všechen čitelný obsah souboru: objekty, rozbalené proudy a text, jak ho čte prohlížeč."""
    out = []
    with pymupdf.open(path) as d:
        for x in range(1, d.xref_length()):
            out.append(d.xref_object(x, compressed=1))
            if d.xref_is_stream(x):
                out.append((d.xref_stream(x) or b"").decode("latin-1"))
        out += [p.get_text() for p in d]
    text = "\n".join(out)
    return text + "\n" + text.replace("\x00", "").replace("\\000", "").replace("\\x00", "")


def _text(d, p):
    p.insert_text((40, 98), "HORNIRADEK a jeste text nad nim", fontsize=11)
    p.insert_text((105, 111), "TAJNYTEXT", fontsize=11)
    p.insert_text((230, 111), "KONEC", fontsize=11)
    p.insert_text((40, 124), "DOLNIRADEK a jeste text pod nim", fontsize=11)


def _hidden(d, p):
    p.insert_text((105, 111), "SKRYTAVRSTVA", fontsize=11, render_mode=3)


def _typed(d, p):
    p.add_freetext_annot(pymupdf.Rect(102, 100, 215, 114), "PSANYTAJNY", fontsize=10).update()


def _comment(d, p):
    a = p.add_highlight_annot(pymupdf.Rect(105, 101, 180, 113))
    a.set_info(content="KOMENTARTAJNY", title="AUTORTAJNY")
    a.update()


def _field(d, p):
    for name, rect, value in (("rc", (102, 100, 215, 114), "POLETAJNE"), ("jine", (102, 150, 215, 164), "JINEPOLE")):
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect, w.field_value = name, pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(rect), value
        p.add_widget(w)


def _link(d, p):
    p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(104, 101, 160, 113), "uri": "mailto:ODKAZTAJNY@example.com"})
    p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(104, 201, 160, 213), "uri": "mailto:JINYODKAZ@example.com"})


def _tagged(d, p):
    p.insert_text((105, 111), "TAJNYTEXT", fontsize=11)
    x = p.get_contents()[-1]
    d.update_stream(x, b"/Span <</ActualText (PROUDTAJNY) /MCID 0>> BDC\n" + d.xref_stream(x) + b"\nEMC\n")
    root, el = d.get_new_xref(), d.get_new_xref()
    d.update_object(el, f"<</Type/StructElem/S/Span/P {root} 0 R/Pg {p.xref} 0 R/K 0/ActualText(STRUKTURATAJNA)/Alt(POPISTAJNY)>>")
    d.update_object(root, f"<</Type/StructTreeRoot/K {el} 0 R>>")
    d.xref_set_key(d.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")


def _copies(d, p):
    p.insert_text((105, 111), "TAJNYTEXT", fontsize=11)
    t, q = d.get_new_xref(), d.get_new_xref()
    d.update_object(t, "<</Type/XObject/Subtype/Image/Width 11/Height 1/ColorSpace/DeviceGray/BitsPerComponent 8>>")
    d.update_stream(t, b"NAHLEDTAJNY")
    d.xref_set_key(p.xref, "Thumb", f"{t} 0 R")
    d.update_object(q, "<</Illustrator<</LastModified(D:20260101)/Private(ORIGINALTAJNY)>>>>")
    d.xref_set_key(p.xref, "PieceInfo", f"{q} 0 R")


CASES = {"text strany": (_text, ["TAJNYTEXT"], ["HORNIRADEK", "DOLNIRADEK", "KONEC"]),
         "skrytá vrstva OCR": (_hidden, ["SKRYTAVRSTVA"], []),
         "text dopsaný na stranu": (_typed, ["PSANYTAJNY"], []),
         "komentář ke zvýraznění": (_comment, ["KOMENTARTAJNY", "AUTORTAJNY"], []),
         "vyplněné pole": (_field, ["POLETAJNE"], ["JINEPOLE"]),
         "odkaz": (_link, ["ODKAZTAJNY"], ["JINYODKAZ"]),
         "značkované PDF": (_tagged, ["TAJNYTEXT", "PROUDTAJNY", "STRUKTURATAJNA", "POPISTAJNY"], []),
         "náhled a data programu": (_copies, ["TAJNYTEXT", "NAHLEDTAJNY", "ORIGINALTAJNY"], [])}


def _redacted(work, make, turned, bars=(BAR,)):
    src, out = str(work / "vstup.pdf"), str(work / "vystup.pdf")
    d = pymupdf.open()
    p = d.new_page(width=400, height=300)
    make(d, p)
    p.set_rotation(turned)
    d.save(src)
    d.close()
    v = VDoc.open(src)
    annots.redact_mark(v, 0, list(bars))
    v.save_as(out)
    return out


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
@pytest.mark.parametrize("case", list(CASES))
def test_nothing_is_left_under_the_bar(work, case, turned):
    make, secret, keep = CASES[case]
    left = everything(_redacted(work, make, turned))
    assert [s for s in secret if s in left] == []
    assert [k for k in keep if k not in left] == []


@pytest.mark.parametrize("turned", [0, 90])
def test_lines_and_background_around_stay(work, turned):
    """Pozadí strany, rámeček tabulky a linka, kterých se pruh jen dotkne, zůstanou; čárový kód pod pruhem zmizí celý."""
    def frame(d, p):
        p.draw_rect(pymupdf.Rect(0, 0, 400, 300), fill=(0.9, 0.9, 0.9), color=None)
        p.draw_rect(pymupdf.Rect(90, 80, 300, 140), color=(0, 0, 0))
        p.insert_text((105, 111), "TAJNYTEXT", fontsize=11)
    with pymupdf.open(_redacted(work, frame, turned)) as d:
        boxes = [pymupdf.Rect(q["rect"]) for q in d[0].get_drawings()]
        assert any(b.width > 390 and b.height > 290 for b in boxes) and any(205 < b.width < 215 and 55 < b.height < 65 for b in boxes)

    def bars(d, p):
        sh = p.new_shape()
        for k in range(30):
            sh.draw_rect(pymupdf.Rect(110 + k * 5, 104, 112 + k * 5, 130))
        sh.finish(fill=(0, 0, 0), color=None)
        sh.commit()
    with pymupdf.open(_redacted(work, bars, turned)) as d:
        under = [it for q in d[0].get_drawings() for it in q["items"] if pymupdf.Rect(it[1]).intersects(BAR + (1, 1, -1, -1))]
        assert len(under) == 1                                     # pod pruhem zbyl jen on sám; čárky vedle něj zůstaly


# ---------- „Začernit všechny nálezy“: nález je jen část slova (D-085) ----------
HITS = ["WWWilli", "illiWWW", "mimWWWilli", "Sml.,", "(000101/0009).", "dokumenty"]


def _lines(path, texts, turned=0):
    d = pymupdf.open()
    w, h = (300, 400) if turned in (90, 270) else (400, 300)
    t = pymupdf.open()
    tp = t.new_page(width=400, height=300)
    for k, text in enumerate(texts):
        tp.insert_text((60, 60 + 24 * k), text, fontsize=12)
    p = d.new_page(width=w, height=h)
    p.show_pdf_page(p.rect, t, 0, rotate=turned)
    p.set_rotation(turned)
    d.save(path)
    return VDoc.open(path)


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
@pytest.mark.parametrize("needle", ["WWW", "Sml", "000101/0009", "dokument"])
def test_hit_inside_a_word_leaves_no_letter_and_takes_no_other(work, turned, needle):
    """Pruh podle počtu znaků nechával u úzkých a širokých písmen vedle sebe poslední písmeno hledaného textu čitelné."""
    v = _lines(str(work / "vstup.pdf"), HITS, turned)
    marks = [r for hit in search.find_on_page(v.load(0), needle, exact=True) for r in hit]
    assert len(marks) == sum(needle in t for t in HITS)
    annots.redact_many(v, {0: marks})
    v.save_as(str(work / "vystup.pdf"))
    with pymupdf.open(str(work / "vystup.pdf")) as d:
        assert Counter("".join(d[0].get_text().split())) == Counter("".join(t.replace(needle, "") for t in HITS))


def test_all_hits_from_window_leave_nothing_readable(win, app, work, monkeypatch):
    path, out = str(work / "vstup.pdf"), str(work / "vystup.pdf")
    _lines(path, ["Smlouva WWWilli a Sml., konec", "mimWWWilli"])
    monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: True)
    win.open_path(path)
    settle(win, app)
    win.tab().search.set("www")
    assert edit_ui.redact_hits(win) == 2
    win.tab().vdoc.save_as(out)
    assert "WWW" not in everything(out)
    with pymupdf.open(out) as d:
        assert "".join(d[0].get_text().split()) == "SmlouvailliaSml.,konecmimilli"
