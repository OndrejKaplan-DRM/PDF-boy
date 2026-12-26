"""Písma při opravě textu: posunutá slova zůstanou nakreslená stejně a nové slovo má písmo sousedů, ať dokument znaky kóduje jakkoli (D-134,
D-136). Písma si zkoušky sestavují samy, tak jak je do souborů zapisuje Word, CorelDRAW a TeX."""
import struct

import pymupdf
import pytest

from pdfboy.core import annots, faces, leftover, redact, retype
from pdfboy.core.vdoc import VDoc

FONT = pymupdf.Font("cjk")                                         # TrueType z PyMuPDF, má i českou abecedu
LINE = "Nova smlouva plati jeden rok"


def _gid(char: str) -> int:
    return FONT.has_glyph(ord(char))


def _stream(doc, data: bytes, head: str = "<<>>") -> int:
    x = doc.get_new_xref()
    doc.update_object(x, head)
    doc.update_stream(x, data, new=True, compress=False)
    return x


def _file(doc, blank: str = "", thin: str = "") -> int:
    """Soubor písma; písmenům z `blank` chybí obrys, i když je tabulky slibují, písmena z `thin` mají nulovou šířku."""
    data = bytearray(FONT.buffer)
    table = {bytes(data[k:k + 4]): struct.unpack(">L", data[k + 8:k + 12])[0] for k in range(12, 12 + 16 * data[5], 16)}
    for at in (table[b"loca"] + 4 * _gid(c) for c in blank):
        data[at:at + 4] = data[at + 4:at + 8]
    for at in (table[b"hmtx"] + 4 * _gid(c) for c in thin):
        data[at:at + 2] = bytes(2)
    return _stream(doc, bytes(data))


def _descriptor(doc, name: str, file: int, flags: int = 32) -> int:
    x = doc.get_new_xref()
    doc.update_object(x, f"<</Type/FontDescriptor/FontName/{name}/Flags {flags}/FontBBox[-100 -300 1100 1000]/ItalicAngle 0/Ascent 1000/Descent -300"
                         f"/CapHeight 720/StemV 80/FontFile2 {file} 0 R>>")
    return x


def _composite(doc, codes: dict, said: dict | None = None, name: str = "Vzorove", blank: str = "", thin: str = "") -> int:
    """Dvoubajtové písmo. codes: písmeno → kód, said: kód → co o něm tvrdí převodní tabulka (None = písmo tabulku nemá), thin: písmena,
    která mají v souboru písma nulovou šířku (dokument je přesto uvádí s běžnou)."""
    glyphs = bytearray(2 * (max(codes.values()) + 1))
    for c, code in codes.items():
        glyphs[2 * code:2 * code + 2] = struct.pack(">H", _gid(c))
    fd, cmap = _descriptor(doc, name, _file(doc, blank, thin)), _stream(doc, bytes(glyphs))
    below, x = doc.get_new_xref(), doc.get_new_xref()
    doc.update_object(below, f"<</Type/Font/Subtype/CIDFontType2/BaseFont/{name}/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
                             f"/FontDescriptor {fd} 0 R/CIDToGIDMap {cmap} 0 R/DW 0/W["
                             + "".join(f"{code}[{1000 * FONT.glyph_advance(ord(c)):.0f}]" for c, code in codes.items()) + "]>>")
    table = ""
    if said is not None:
        rows = "\n".join(f"<{code:04X}> <{text.encode('utf-16-be').hex()}>" for code, text in said.items())
        table = f"/ToUnicode {_stream(doc, f'1 begincodespacerange <0000> <FFFF> endcodespacerange {len(said)} beginbfchar {rows} endbfchar'.encode())} 0 R"
    doc.update_object(x, f"<</Type/Font/Subtype/Type0/BaseFont/{name}/Encoding/Identity-H/DescendantFonts[{below} 0 R]{table}>>")
    return x


def _sheet(doc, fonts: dict, content: str):
    page = doc.new_page(width=420, height=200)
    doc.xref_set_key(page.xref, "Resources", "<</Font<<" + "".join(f"/{key} {x} 0 R" for key, x in fonts.items()) + ">>>>")
    page.set_contents(_stream(doc, content.encode()))
    return page


def _typed(text: str, codes: dict, key: str = "F0", at=(40, 120), size: int = 12) -> str:
    """Obsah strany: každé slovo zvlášť na svém místě, jak to dělají tiskárny."""
    x, out = at[0], []
    for word in text.split():
        out.append(f"BT /{key} {size} Tf 1 0 0 1 {x:.3f} {at[1]} Tm <{''.join(f'{codes[c]:04X}' for c in word)}> Tj ET")
        x += FONT.text_length(word, size) + 0.28 * size
    return "\n".join(out)


def _open(doc, tmp_path) -> VDoc:
    doc.save(tmp_path / "psane.pdf")
    return VDoc.open(str(tmp_path / "psane.pdf"))


def _drawn(page) -> list[tuple]:
    """Slova strany tak, jak jsou nakreslená, zleva: ((písmo, číslo obrysu, velikost, vzdálenost od prvního písmene), …)."""
    marks = sorted((round(y), x, box[2], sp["font"], gid, round(sp["size"], 2)) for sp in page.get_texttrace() for ucs, gid, (x, y), box in sp["chars"]
                   if ucs != 32 and gid > 0)
    out, end = [], None
    for y, x, right, font, gid, size in marks:
        if end is None or end[0] != y or x - end[1] > 0.12 * size:
            out.append([])
            first = x
        out[-1].append((font, gid, size, round(x - first, 1)))
        end = (y, right)
    return [tuple(w) for w in out]


def _fix(v: VDoc, old: str, new: str, line: str = "") -> dict:
    found = retype.text_at(v, 0, [pymupdf.Rect(35, 60, 400, 90)])
    assert not line or found["text"] == line
    return retype.replace_text(v, found, found["text"].replace(old, new))


def _abc(text: str) -> list[str]:
    return sorted(set(text) - {" "})


# ---------- písmo bez převodní tabulky ----------
@pytest.mark.parametrize("new, similar", [("nejen", False), ("Zcela", True)])
def test_font_coded_in_unicode_is_used_again(tmp_path, new, similar):
    """CorelDRAW tabulku nepíše a kódem znaku je rovnou Unicode. Do 0.20.0 dostala všechna posunutá slova podobné písmo."""
    codes = {c: ord(c) for c in _abc(LINE + "bdhkgpqyn")}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes)}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    res = _fix(v, "plati", f"plati {new}", LINE)
    after = _drawn(v.load(0))
    assert after[:3] == before[:3] and after[4:] == before[3:]     # ostatní slova jsou nakreslená týmiž obrysy
    assert ("neobsahuje" in res["pozn"]) == similar and (after[3][0][0] != "Vzorove") == similar
    assert LINE.replace("plati", f"plati {new}") in " ".join(v.load(0).get_text().split())


def test_font_coded_by_outline_numbers_is_never_written_in_unicode(tmp_path):
    """Totéž písmo, ale kódy jsou čísla obrysů: text se čte jako hatmatilka. Posunutá slova se nezmění, nové slovo z něj být nesmí."""
    codes = {c: _gid(c) for c in _abc(LINE)}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes)}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    found = retype.text_at(v, 0, [pymupdf.Rect(35, 60, 400, 90)])
    first, rest = found["text"].split(" ", 1)
    assert first != "Nova"
    retype.replace_text(v, found, f"{first} dalsi {rest}")
    after = _drawn(v.load(0))
    assert after[0] == before[0] and after[2:] == before[1:] and after[1][0][0] != "Vzorove"


def test_letter_unknown_to_the_table_is_not_changed(tmp_path):
    """Tabulka nezná „ř“ a „ž“: text strany místo nich hlásí číslo kódu. Do 0.20.0 se takové písmeno při posunutí vytisklo jako jiný znak."""
    text = "Dobry hospodář drží zásoby"
    codes = {c: 40 + k for k, c in enumerate(_abc(text))}
    said = {code: c for c, code in codes.items() if c not in "řž"}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes, said)}, _typed(text, codes))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    _fix(v, "Dobry", "Dobry a dobry")
    after = _drawn(v.load(0))
    assert after[0] == before[0] and after[3:] == before[1:]


def test_letter_that_cannot_be_checked_stops_the_correction(tmp_path, monkeypatch):
    """Když písmo znak nezná a nejde použít znovu, nesmí se místo něj vytisknout, co hlásí text strany."""
    codes = {c: 40 + k for k, c in enumerate(_abc(LINE))}
    said = {code: c for c, code in codes.items() if c != "j"}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes, said)}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    monkeypatch.setattr(faces.Faces, "_same", lambda self, word: None)
    before = v.load(0).get_pixmap().samples
    with pytest.raises(ValueError, match="poškozenou tabulku"):
        _fix(v, "smlouva", "velka smlouva")
    assert v.load(0).get_pixmap().samples == before and not v.dirty


# ---------- jeden znak, víc kódů nebo víc písem ----------
def test_two_codes_for_one_letter(tmp_path):
    """TeX: tabulka má „a“ dvakrát a první z kódů ve výřezu nic nekreslí."""
    codes = {c: 40 + k for k, c in enumerate(_abc(LINE))}
    said = {20: "a", **{code: c for c, code in codes.items()}}
    d = pymupdf.open()
    x = _composite(d, {"\u3042": 20, **codes}, said, blank="\u3042")
    _sheet(d, {"F0": x}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    res = _fix(v, "plati", "plati a plati", LINE)
    after = _drawn(v.load(0))
    assert after[:3] == before[:3] and after[5:] == before[3:] and res["pozn"] == ""
    assert after[3] == (("Vzorove", _gid("a"), 12.0, 0.0),)


@pytest.mark.parametrize("order", [("F1", "F0"), ("F0", "F1")])
def test_subset_without_the_outline_is_not_chosen(tmp_path, order):
    """Dva výřezy téhož písma mají stejná čísla obrysů, v tom druhém ale obrys chybí: posunuté slovo by zmizelo."""
    codes = {c: _gid(c) for c in _abc(LINE)}
    said = {code: c for c, code in codes.items()}
    d = pymupdf.open()
    made = {"F0": _composite(d, codes, said), "F1": _composite(d, codes, said, blank="aeiouj")}
    _sheet(d, {key: made[key] for key in order}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    ink = v.load(0).get_pixmap(dpi=150, colorspace=pymupdf.csGRAY).samples.count(0)
    _fix(v, "Nova", "Nova nova", LINE)
    more = v.load(0).get_pixmap(dpi=150, colorspace=pymupdf.csGRAY).samples.count(0)
    assert more > ink * 1.08                                       # přibylo slovo a žádné písmeno nezmizelo


@pytest.mark.parametrize("both", ["fi", "\ufb01"])
def test_ligature_moves_whole_and_new_word_uses_it(tmp_path, both):
    """Slitek „ﬁ“ je jeden obrys, tabulka o něm říká buď dvě písmena, nebo jeden znak. Do 0.20.0 se posunuté slovo rozpadlo."""
    codes = {c: 40 + k for k, c in enumerate([*_abc("Nase finance a fialka stoji penize"), "ﬁ"])}
    said = {code: both if c == "ﬁ" else c for c, code in codes.items()}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes, said)}, _typed("Nase ﬁnance a ﬁalka stoji penize", codes))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    res = _fix(v, "Nase", "Nase fikce a", "Nase finance a fialka stoji penize")
    after = _drawn(v.load(0))
    assert after[0] == before[0] and after[3:] == before[1:] and res["pozn"] == ""
    assert after[1][0][:2] == ("Vzorove", _gid("ﬁ")) and len(after[1]) == 4
    assert "Nase fikce a finance a fialka stoji penize" in retype.text_at(v, 0, [pymupdf.Rect(35, 60, 400, 90)])["text"]


# ---------- místa písmen ----------
def test_kerned_word_keeps_its_places(tmp_path):
    """Podřezané dvojice (AV, To) mají písmena blíž, než říkají šířky písma."""
    codes = {c: 40 + k for k, c in enumerate(_abc("Cena AVATAR Tovar celkem"))}
    d = pymupdf.open()
    x = _composite(d, codes, {code: c for c, code in codes.items()})
    kerned = " 90 ".join(f"<{codes[c]:04X}>" for c in "AVATAR")
    _sheet(d, {"F0": x}, _typed("Cena", codes) + f"\nBT /F0 12 Tf 1 0 0 1 75 120 Tm [{kerned}] TJ ET\n" + _typed("Tovar celkem", codes, at=(115, 120)))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    _fix(v, "Cena", "Cena moc", "Cena AVATAR Tovar celkem")
    after = _drawn(v.load(0))
    assert len(before[1]) == 6 and after[2:] == before[1:]


def test_first_word_behind_a_space_stays(tmp_path):
    """Řádek začíná mezerou (Word ji píše před text): první slovo se při opravě druhého nepohne a v textu nezbude znak navíc."""
    codes = {c: 40 + k for k, c in enumerate([" ", *_abc(LINE)])}
    d = pymupdf.open()
    x = _composite(d, codes, {code: c for c, code in codes.items()})
    _sheet(d, {"F0": x}, f"BT /F0 12 Tf 1 0 0 1 40 120 Tm <{''.join(f'{codes[c]:04X}' for c in ' ' + LINE)}> Tj ET")
    v = _open(d, tmp_path)
    before = v.load(0).get_text("words")[0][:4]
    _fix(v, "smlouva", "nova smlouva")
    page = v.load(0)
    assert page.get_text("words")[0][:4] == before
    assert " ".join(page.get_text().split()) == LINE.replace("smlouva", "nova smlouva") and not [c for c in page.get_text() if ord(c) < 10]


def test_words_do_not_stick_together_when_the_font_has_no_space(tmp_path):
    """Písmo nemá mezeru (slova stojí každé na svém místě): posunutá slova se i tak zkopírují oddělená."""
    codes = {c: 40 + k for k, c in enumerate(_abc(LINE))}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes, {code: c for c, code in codes.items()})}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    _fix(v, "Nova", "Nova nova", LINE)
    assert "Nova nova smlouva plati jeden rok" in " ".join(v.load(0).get_text().split())


# ---------- jednoduchá písma ----------
def test_standard_font_without_widths_is_used_again(tmp_path):
    """Helvetica bez vloženého souboru i bez šířek (starší účtárny): do dokumentu nesmí přibýt jiné písmo, na papíře by se lišilo."""
    d = pymupdf.open()
    x = d.get_new_xref()
    d.update_object(x, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    _sheet(d, {"F0": x}, f"BT /F0 12 Tf 40 120 Td ({LINE}) Tj ET")
    v = _open(d, tmp_path)
    res = _fix(v, "plati", "plati jen", LINE)
    assert res["pozn"] == "" and {f[0] for f in v.load(0).get_fonts()} == {x}
    assert "Nova smlouva plati jen jeden rok" in " ".join(v.load(0).get_text().split())


def test_encoding_hidden_inside_the_font_is_learned_from_the_page(tmp_path):
    """Jednoduché písmo bez Encoding a bez tabulky: který kód je které písmeno, ví jen soubor písma."""
    d = pymupdf.open()
    x = d.get_new_xref()
    wide = " ".join(f"{1000 * FONT.glyph_advance(c):.0f}" for c in range(32, 127))
    d.update_object(x, f"<</Type/Font/Subtype/TrueType/BaseFont/Vzorove/FirstChar 32/LastChar 126/Widths[{wide}]"
                       f"/FontDescriptor {_descriptor(d, 'Vzorove', _file(d))} 0 R>>")
    _sheet(d, {"F0": x}, f"BT /F0 12 Tf 40 120 Td ({LINE}) Tj ET")
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    res = _fix(v, "plati", "plati jen", LINE)
    after = _drawn(v.load(0))
    assert res["pozn"] == "" and after[:3] == before[:3] and after[4:] == before[3:] and after[3][0][0] == "Vzorove"


def test_long_font_name_is_found(tmp_path):
    """Jména nad 31 znaků hlásí text strany zkrácená; do 0.20.0 se takové písmo nenašlo a slova dostala podobné."""
    codes = {c: 40 + k for k, c in enumerate(_abc(LINE))}
    d = pymupdf.open()
    x = _composite(d, codes, {code: c for c, code in codes.items()}, name="ABCDEF+VzorovePismoZhusteneKondenzovane-Tucne")
    _sheet(d, {"F0": x}, _typed(LINE, codes))
    v = _open(d, tmp_path)
    before = _drawn(v.load(0))
    assert _fix(v, "Nova", "Nova nova", LINE)["pozn"] == ""
    assert _drawn(v.load(0))[2:] == before[1:]


@pytest.mark.parametrize("name, flags, want", [
    ("ABCDEF+ArialMT", 4, "Arial"), ("Arial,Bold", 0, "Arial"), ("MyriadPro-Regular", 4, "Arial"), ("Calibri-Italic", 0, "Arial"),
    ("TimesNewRomanPS-BoldMT", 0, "Times New Roman"), ("Georgia", 0, "Times New Roman"), ("Neznam", 4, "Times New Roman"), ("Neznam", 0, "Arial"),
    ("CourierNewPSMT", 0, "Courier"), ("Neznam", 8, "Courier")])
def test_similar_font_goes_by_the_name_first(name, flags, want):
    """Příznak patkového písma dává CorelDRAW i Arialu: rozhoduje jméno, příznak až u neznámých."""
    base, label = faces.similar(name, flags)
    assert label == want and pymupdf.Font(base).has_glyph(ord("ř"))


# ---------- začernění vedle znaku, který písmo nemá čím nakreslit ----------
@pytest.mark.parametrize("empty", [True, False])
def test_page_stays_text_when_the_bar_meets_a_blank(tmp_path, empty):
    """Mezera ořezaná z vloženého písma se hlásí jako neznámý znak bez šířky a MuPDF ji smazat neumí. Do 0.20.0 se kvůli ní celá strana
    převedla na obrázek a přišla o text. Neznámý znak, který něco kreslí, se ale za prázdný považovat nesmí."""
    line = "Smlouva Pihovata trva"
    codes = {c: k + 1 for k, c in enumerate(_abc(line) + ["x", "p"])}
    said = {code: c for c, code in codes.items() if c != "x"}
    d = pymupdf.open()
    content = _typed("Smlouva Pihovata", codes).replace(f"{codes['a']:04X}> Tj ET", f"{codes['a']:04X}{codes['x']:04X}> Tj ET")
    content += "\n" + _typed("trva", codes, at=(200, 120)) + "\n" + _typed(20 * "p", codes, at=(80, 131.5))     # nožky horního řádku
    _sheet(d, {"F0": _composite(d, codes, said, blank="x" if empty else "", thin="x")}, content)
    v = _open(d, tmp_path)
    word = next(pymupdf.Rect(w[:4]) for w in v.load(0).get_text("words") if w[4].startswith("Pihovata"))
    annots.redact_mark(v, 0, [word + (0, 3.5, 4, 0)])              # pruh nakreslený myší končí uprostřed neznámého znaku
    v.save_as(str(tmp_path / "cerne.pdf"))
    with pymupdf.open(tmp_path / "cerne.pdf") as out:
        text = out[0].get_text()
        assert "Pihovata" not in text
        assert ("Smlouva" in text and "trva" in text and 20 * "p" in text and not out[0].get_images()) == empty


@pytest.mark.parametrize("both", ["fi", "\ufb01"])
@pytest.mark.parametrize("word", ["ﬁnance", "ﬁialka"])
def test_page_stays_text_when_the_bar_starts_behind_a_ligature(tmp_path, both, word):
    """„ﬁ“ je v souboru jeden znak. Čtení strany z něj udělá dvě písmena a druhé postaví až na začátek dalšího, tedy pod pruh. Do 0.20.0 se
    kvůli tomu celá strana převedla na obrázek. Skutečné i hned za slitkem se ale přehlédnout nesmí."""
    codes = {c: 40 + k for k, c in enumerate([*_abc("Nase finance fialka stoji"), "ﬁ"])}
    said = {code: both if c == "ﬁ" else c for c, code in codes.items()}
    d = pymupdf.open()
    _sheet(d, {"F0": _composite(d, codes, said)}, _typed(f"Nase {word} stoji", codes))
    v = _open(d, tmp_path)
    page = v.load(0)
    behind = next(at[0] for sp in page.get_texttrace() for code, gid, at, _box in sp["chars"] if chr(code) == word[1] and gid > 0 and at[0] > 60)
    bar = pymupdf.Rect(behind - 0.5, 68, behind + 60, 84)
    with redact._bare(page) as copy:
        found = "".join(ch["c"] for ch in redact._legible(copy, [ch for _core, ch in redact.covered(copy, [bar])]))
    assert found.startswith(word[1:]) or word[1] == "i" and found.startswith("i" + word[1:])
    annots.redact_mark(v, 0, [bar])
    v.save_as(str(tmp_path / "cerne.pdf"))
    with pymupdf.open(tmp_path / "cerne.pdf") as out:
        text = "".join(out[0].get_text().split())
        assert text.startswith(("Nasefi", "Nase\ufb01")) and word[1:] not in text and not out[0].get_images()


def _borrowing(doc, up: int = 0) -> int:
    """Písmo Type3 bez vlastních prostředků, jak ho píše Chrome, pdfTeX a Ghostscript: písmena jsou kresba (`up` = o kolik výš než rámeček)."""
    box = f"600 0 0 {up} 500 {up + 500} d1 1 0 0 1 0 {up} cm ".encode()
    draws = [box + b"0 0 500 500 re f", box + b"0 0 m 500 0 l 250 500 l f"]
    procs = " ".join(f"/{c} {_stream(doc, data)} 0 R" for c, data in zip("AB", draws))
    return _stream(doc, b"", "<</Type/Font/Subtype/Type3/FontBBox[0 0 600 500]/FontMatrix[.001 0 0 .001 0 0]/FirstChar 65/LastChar 66"
                             f"/Widths[600 600]/Encoding<</Type/Encoding/Differences[65/A/B]>>/CharProcs<<{procs}>>>>")


@pytest.mark.parametrize("edit", ["cerne", "oprava"])
def test_font_that_borrows_from_the_page_does_not_kill_the_program(tmp_path, edit):
    """MuPDF takovému písmu půjčuje prostředky strany. Dotaz bez nich shodil v 0.21.0 celý program při uložení začerněného PDF."""
    d = pymupdf.open()
    body = _stream(d, b"", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    _sheet(d, {"F0": _borrowing(d), "F1": body}, "BT /F0 20 Tf 40 120 Td (ABAB) Tj /F1 12 Tf 5 Tw ( prvni slovo) Tj 0 Tw ( druhe slovo) Tj ET")
    v = _open(d, tmp_path)
    signs = pymupdf.Rect(38, 60, 88, 84)                           # kreslená písmena vlevo se nesmějí změnit
    before = v.load(0).get_pixmap(dpi=144, clip=signs).samples
    assert before.count(b"\0" * 30) > 20
    word = v.load(0).search_for("druhe")[0]
    if edit == "cerne":
        annots.redact_mark(v, 0, [word])
    else:
        found = retype.text_at(v, 0, [word], whole=False)
        retype.replace_text(v, found, found["text"].replace("druhe", "treti"))
    v.save_as(str(tmp_path / "po.pdf"))
    with pymupdf.open(tmp_path / "po.pdf") as out:
        text = out[0].get_text()
        assert "druhe" not in text and "prvni slovo" in text and ("treti" in text) == (edit == "oprava")
        assert out[0].get_pixmap(dpi=144, clip=signs).samples == before


def _two_rows(tmp_path, upper: str, lower: str, pair="fi") -> VDoc:
    """Dva řádky těsně pod sebou; slitek „ﬁ“ převodní tabulka popisuje dvěma písmeny, jak to dělá Word."""
    codes = {c: 40 + k for k, c in enumerate([*_abc(f"{upper}{lower}".replace("ﬁ", "")), "ﬁ"])}
    d = pymupdf.open()
    fonts = {"F0": _composite(d, codes, {code: pair if c == "ﬁ" else c for c, code in codes.items()})}
    _sheet(d, fonts, _typed(upper, codes, at=(40, 120), size=11) + "\n" + _typed(lower, codes, at=(40, 110), size=11))
    return _open(d, tmp_path)


@pytest.mark.parametrize("upper, lower", [("Tajne klinicke", "saﬁrovy rozdil"), ("saﬁrovy rozdil", "Tajne klinicke")])
def test_bar_over_a_found_word_leaves_a_ligature_in_the_next_row(tmp_path, upper, lower):
    """Druhé písmeno slitku nemá v textu strany šířku. V 0.21.0 ho pruh vzal za svoje a zakryl i kus slova ve vedlejším řádku."""
    v = _two_rows(tmp_path, upper, lower)
    hit = v.load(0).search_for("Tajne")[0]
    annots.redact_text(v, {0: [hit]})
    page = v.load(0)
    mark = next(iter(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))).rect
    assert mark.y0 > hit.y0 - 1 and mark.y1 < hit.y1 + 1
    v.save_as(str(tmp_path / "cerne.pdf"))
    with pymupdf.open(tmp_path / "cerne.pdf") as out:
        text = out[0].get_text()
        assert "safirovy rozdil" in text and "klinicke" in text and "Tajne" not in text


def test_veiled_word_hides_the_ligature_whole(tmp_path):
    """Kopírování textu, který čeká na začernění: z „ﬁ“ nesmí zůstat čitelné „i“."""
    v = _two_rows(tmp_path, "Pani Saﬁra podepsala", "jiny radek")
    word = next(w for w in v.load(0).get_text("words") if w[4] == "Safira")
    annots.redact_text(v, {0: [pymupdf.Rect(word[:4])]})
    words = [w[4] for w in leftover.veiled(v, 0, v.load(0).get_text("words"))]
    assert words[1] == "█" * 6 and words[0] == "Pani" and words[2] == "podepsala"
    assert "Safira" in leftover.secrets(v)


def test_drawn_font_of_the_same_name_does_not_teach_letters(tmp_path):
    """Kreslené písmo (Type3) čísluje obrysy po svém. Vložené písmo téhož jména by podle něj psalo místo „a“ třeba „~“."""
    codes = {c: 40 + k for k, c in enumerate(_abc(LINE))}
    d = pymupdf.open()
    drawn = _borrowing(d)
    d.xref_set_key(drawn, "Name", "/Vzorove")
    _sheet(d, {"F0": _composite(d, codes, codes and {k: c for c, k in codes.items()}), "F1": drawn}, _typed(LINE, codes) + "\nBT /F1 12 Tf 40 60 Td (AB) Tj ET")
    page = _open(d, tmp_path).load(0)
    known = faces.Faces(page)
    assert list(known.called.values()).count("Vzorove") == 2 and known.own("Vzorove") == []


def test_bar_stays_on_the_word_when_the_font_draws_beside_its_box(tmp_path):
    """Některá písma kreslí jinde, než kde má písmeno rámeček. Zúžený pruh pak skočil na vedlejší řádek a označené slovo zůstalo v souboru."""
    d = pymupdf.open()
    _sheet(d, {"F0": _borrowing(d, up=900)}, "BT /F0 12 Tf 40 120 Td (AAAA) Tj 0 -11 Td (ABAB) Tj 0 -11 Td (BBBB) Tj ET")
    v = _open(d, tmp_path)
    hit = v.load(0).search_for("ABAB")[0]
    annots.redact_text(v, {0: [hit]})
    page = v.load(0)                                               # drží stranu, bez ní značka neplatí
    mark = next(iter(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))).rect
    assert abs(mark.y0 - hit.y0) < 0.1 and abs(mark.y1 - hit.y1) < 0.1
    v.save_as(str(tmp_path / "cerne.pdf"))
    with pymupdf.open(tmp_path / "cerne.pdf") as out:
        assert "ABAB" not in out[0].get_text()
