"""Co MuPDF při začernění sám nesmaže nebo přehlédne: vrstvy, vzorky, masky, písmo bez převodu na text, odpovědi na poznámky.
A co se o tom řekne v okně (D-091)."""
import os
import struct

import pymupdf
import pytest

from pdfboy.core import annots, safeio
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops

BAR = pymupdf.Rect(60, 80, 400, 110)                               # nad řádkem s účařím y = 100


def _redacted(doc, folder, bars=(BAR,)):
    """Uloží dokument, začerní ho běžnou cestou a otevře výsledek: (převedené strany, výsledek)."""
    src, out = str(folder / "zdroj.pdf"), str(folder / "zacerneno.pdf")
    doc.save(src)
    doc.close()
    v = VDoc.open(src)
    annots.redact_many(v, {0: list(bars)})
    v.save_as(out)
    pictures = list(v.redact_pictures)
    v.close()
    return pictures, pymupdf.open(out)


def _inside(doc, word) -> bool:
    """Je slovo kdekoli v souboru (objekty i rozbalené proudy, písmena i šestnáctkově)?"""
    raw = b"".join((doc.xref_object(x).encode() + (doc.xref_stream(x) or b"" if doc.xref_is_stream(x) else b""))
                   for x in range(1, doc.xref_length()))
    return word.encode() in raw or word.encode().hex().encode() in raw.lower()


def _content(page, data: bytes) -> None:
    doc, x = page.parent, page.parent.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, data, new=True)
    page.set_contents(x)


def _resource(page, key: str, value: str) -> None:
    kind, at = page.parent.xref_get_key(page.xref, "Resources")
    if kind == "xref":
        page.parent.xref_set_key(int(at.split()[0]), key, value)
    else:
        page.parent.xref_set_key(page.xref, f"Resources/{key}", value)


def _stream(doc, head: str, data: bytes) -> int:
    x = doc.get_new_xref()
    doc.update_object(x, head)
    doc.update_stream(x, data, new=True)
    return x


# ---------- písmo bez převodu na text ----------
def _coded(mode="", blank=" "):
    """Dva řádky písmem, které nemá převod na text. Mezi slovy prvního je `blank`, znak, kterému ve vloženém písmu chybí šířka
    (takhle vypadá mezera, kterou program při vkládání písma ořezal)."""
    font = pymupdf.Font("cjk")
    data = bytearray(font.buffer)
    tables = {bytes(data[k:k + 4]): struct.unpack(">L", data[k + 8:k + 12])[0] for k in range(12, 12 + 16 * data[5], 16)}
    at = tables[b"hmtx"] + 4 * font.has_glyph(ord(blank))
    data[at:at + 2] = b"\0\0"
    d = pymupdf.open()
    p = d.new_page()
    p.insert_font(fontname="F0", fontbuffer=bytes(data))
    x = p.get_fonts()[0][0]
    d.xref_set_key(x, "ToUnicode", "null")
    d.xref_set_key(int(d.xref_get_key(x, "DescendantFonts")[1].strip("[] ").split()[0]), "W", f"[0 {font.glyph_count - 1} 560]")
    word, gap = "".join(f"{font.has_glyph(ord(c)):04X}" for c in "Novak"), f"{font.has_glyph(ord(blank)):04X}"
    _content(p, f"BT {mode} /F0 14 Tf 70 742 Td <{word}{gap}{word}> Tj ET BT 0 Tr /F0 14 Tf 70 642 Td <{word}> Tj ET".encode())
    return d


def test_space_missing_in_the_font_does_not_stop_the_redaction(tmp_path):
    """0.14.4 takové začernění odmítla uložit: mezeru, která v písmu nemá šířku ani tvar, brala jako zbylé písmeno."""
    pictures, d = _redacted(_coded(), tmp_path)
    assert pictures == []
    left = [c["origin"][1] for b in d[0].get_text("rawdict")["blocks"] for ln in b["lines"] for s in ln["spans"] for c in s["chars"]]
    assert sum(y > 180 for y in left) == 5 and sum(y < 120 for y in left) <= 1      # vedlejší řádek celý, pod pruhem jen mezera


@pytest.mark.parametrize("mode, blank", [("", "X"), ("3 Tr", " ")])
def test_letter_without_width_is_not_taken_for_a_space(tmp_path, mode, blank):
    """Písmeno bez šířky, ale s tvarem MuPDF nesmaže také, a neviditelné písmo tvar neukáže: strana se převede na obraz."""
    pictures, d = _redacted(_coded(mode, blank), tmp_path)
    assert pictures == [0] and not d[0].get_text().strip() and len(d[0].get_images()) == 1


@pytest.mark.parametrize("turn", [0, 90, 270])
def test_page_turned_into_a_picture_looks_the_same(tmp_path, turn):
    """Oříznutá a otočená strana: obraz musí sednout přesně na místo původního obsahu."""
    d = _coded("", "X")
    p = d[0]
    p.draw_rect(pymupdf.Rect(300, 500, 420, 560), fill=(0.2, 0.4, 0.9), color=None)
    p.set_cropbox(pymupdf.Rect(40, 60, 560, 800))
    p.set_rotation(turn)
    bar = pymupdf.Rect(20, 20, 360, 50)                            # totéž místo jako BAR, v oříznuté straně
    want = p.get_pixmap(dpi=72)
    want.set_rect((bar * p.rotation_matrix).normalize().irect, (0, 0, 0))
    pictures, d = _redacted(d, tmp_path, [bar])
    got = d[0].get_pixmap(dpi=72)
    assert pictures == [0] and (got.width, got.height) == (want.width, want.height)
    far = sum(abs(a - b) > 90 for a, b in zip(want.samples, got.samples))
    assert far < 0.002 * len(got.samples), far


# ---------- vrstvy ----------
@pytest.mark.parametrize("layer", ["vypnutá", "jen pro tisk"])
def test_text_in_a_hidden_layer_goes_away_too(tmp_path, layer):
    d = pymupdf.open()
    p = d.new_page()
    ocg = d.add_ocg("skrytá", on=layer != "vypnutá")
    if layer == "jen pro tisk":
        d.xref_set_key(ocg, "Usage", "<</Print<</PrintState/ON>>/View<</ViewState/OFF>>>>")
        d.xref_set_key(d.pdf_catalog(), "OCProperties/D/AS", f"[<</Event/View/Category[/View]/OCGs[{ocg} 0 R]>>]")
    p.insert_text((70, 100), "TAJNE", oc=ocg)
    p.insert_text((70, 200), "ZUSTANE")
    assert "TAJNE" not in p.get_text() and _inside(d, "TAJNE")
    pictures, d = _redacted(d, tmp_path)
    assert pictures == [] and not _inside(d, "TAJNE") and "ZUSTANE" in d[0].get_text()


# ---------- vzorky a masky ----------
@pytest.mark.parametrize("wide, as_picture", [(300, False), (450, True)])
def test_text_inside_a_pattern_fill(tmp_path, wide, as_picture):
    """Výplň celá pod pruhem se smaže i se vzorkem. Kde pruh výplň jen protíná, vyjmout text nejde a strana se převede na obraz."""
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((70, 200), "ZUSTANE")
    font = p.get_fonts()[0][0]
    pattern = _stream(d, f"<</Type/Pattern/PatternType 1/PaintType 1/TilingType 1/BBox[0 0 60 20]/XStep 60/YStep 20/Matrix[1 0 0 1 70 735]"
                         f"/Resources<</Font<</helv {font} 0 R>>>>>>", b"BT /helv 12 Tf 2 6 Td (TAJNE) Tj ET")
    _resource(p, "Pattern", f"<</P0 {pattern} 0 R>>")
    _content(p, p.read_contents() + f"\nq /Pattern cs /P0 scn 70 735 {wide} 20 re f Q".encode())
    pictures, d = _redacted(d, tmp_path)
    assert pictures == ([0] if as_picture else []) and not _inside(d, "TAJNE")
    assert ("ZUSTANE" in d[0].get_text()) is not as_picture


def test_text_used_as_a_mask(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((70, 200), "ZUSTANE")
    font = p.get_fonts()[0][0]
    form = _stream(d, f"<</Type/XObject/Subtype/Form/BBox[0 0 600 850]/Group<</S/Transparency/CS/DeviceGray>>/Resources<</Font<</helv {font} 0 R>>>>>>",
                   b"1 g BT /helv 20 Tf 70 742 Td (TAJNE) Tj ET")
    _resource(p, "ExtGState", f"<</G0<</SMask<</S/Luminosity/G {form} 0 R>>>>>>")
    _content(p, p.read_contents() + b"\nq /G0 gs 1 0 0 rg 40 600 500 200 re f Q")
    pictures, d = _redacted(d, tmp_path)
    assert pictures == [0] and not _inside(d, "TAJNE")


# ---------- poznámky a pole ----------
def test_reply_and_popup_of_a_removed_note_go_with_it(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    note = p.add_text_annot((100, 85), "TAJNE JMENO")
    note.set_popup(pymupdf.Rect(420, 300, 560, 400))
    reply = p.add_text_annot((300, 400), "odpověď: TAJNE JMENO")
    reply.set_irt_xref(note.xref)
    p.add_text_annot((300, 600), "cizí poznámka")
    pictures, d = _redacted(d, tmp_path)
    assert pictures == [] and not _inside(d, "TAJNE")
    assert [a.info["content"] for a in d[0].annots()] == ["cizí poznámka"]


def test_field_that_only_touches_the_bar_stays(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((70, 100), "TAJNE")
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.field_value = "obec", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(70, 109.4, 250, 125), "Brno"
    p.add_widget(w)
    pictures, d = _redacted(d, tmp_path)
    assert pictures == [] and not _inside(d, "TAJNE")
    assert [w.field_value for w in d[0].widgets()] == ["Brno"]


# ---------- okno ----------
def _note_field_and_attachment(path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((70, 100), "TAJNE")
    p.add_text_annot((100, 85), "TAJNE")
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.field_value = "jmeno", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(200, 85, 300, 105), "TAJNE"
    p.add_widget(w)
    d.embfile_add("priloha.txt", b"obsah")
    d.save(path)
    return path


def test_dialog_says_what_else_disappears(win, app, tmp_path):
    path = _note_field_and_attachment(str(tmp_path / "a.pdf"))
    win.open_path(path)
    tab, said = win.tab(), []
    dialogs.confirm_hook = lambda title, text: said.append(text)                    # None = storno
    assert ops._redact_ok(win, tab) and not said                                    # není co začernit, na nic se neptá
    annots.redact_many(tab.vdoc, {0: [BAR]})
    doc = tab.vdoc.load(0).parent
    before = [doc.xref_object(x) for x in range(1, doc.xref_length())]
    assert not ops._redact_ok(win, tab)
    assert "poznámky: 1" in said[0] and "pole formuláře: 1" in said[0] and "přílohy (1)" in said[0]
    assert [doc.xref_object(x) for x in range(1, doc.xref_length())] == before      # spočítat neznamená změnit


def test_window_tells_which_page_became_a_picture(win, app, tmp_path, monkeypatch):
    path, told = str(tmp_path / "kod.pdf"), []
    _coded("3 Tr").save(path)
    monkeypatch.setattr(dialogs, "info", lambda parent, title, text, **kw: told.append(text))
    win.open_path(path)
    tab = win.tab()
    annots.redact_many(tab.vdoc, {0: [BAR]})
    assert ops._write(win, tab, str(tmp_path / "ven.pdf"))
    assert len(told) == 1 and "Strana 1" in told[0] and "Přečíst sken" in told[0]
    assert ops._write(win, win.tab(), str(tmp_path / "ven2.pdf")) and len(told) == 1          # další uložení už nic nehlásí


def test_disk_that_fails_after_the_swap_is_not_called_unchanged(win, app, tmp_path, monkeypatch, pdfs):
    """Síťový disk: výměna prošla, ale soubor je useknutý. Původní už neexistuje, takže se to nesmí tvrdit."""
    path, said = str(tmp_path / "cil.pdf"), []
    with open(path, "wb") as f:
        f.write(b"puvodni")

    def cut(tmp, target, *a, **k):
        with open(target, "wb") as f:
            f.write(b"%PDF")
        os.remove(tmp)
    monkeypatch.setattr(safeio, "swap", cut)
    monkeypatch.setattr(safeio.time, "sleep", lambda s: None)
    with pytest.raises(safeio.Incomplete):
        safeio.atomic_write(path, lambda tmp: open(tmp, "wb").write(b"%PDF cely soubor"))
    win.open_path(pdfs["text"])
    dialogs.choice_hook = lambda title, text, options: said.append(text) or (None, False)
    assert not ops._write(win, win.tab(), path)
    assert "už je vyměněný" in said[0] and "beze změny" not in said[0] and win.tab().vdoc.page_count
