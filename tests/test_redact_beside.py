"""Pruh začernění, který protíná barevnou tabulku, graf nebo rámeček, nesmí smazat jejich část vedle sebe, a pod ním nesmí nic
zůstat (D-095). Sem patří i háčky a čárky, které Word píše v písmu Cambria jako znaky bez šířky vydávané za mezeru."""
import struct

import pymupdf
import pytest
from test_redact_leftovers import _content, _redacted, _resource, _stream

BAR = pymupdf.Rect(40, 95, 200, 145)                     # zakrývá levou část dvou řádků tabulky
RED, GREEN, GREY = (0.75, 0, 0), (0, 0.5, 0.2), (0.4, 0.4, 0.4)


def _table(page):
    """Barevné řádky s bílým písmem, kolem nich šedé čáry; dva řádky vyplněné, jeden s průhledností a jeden čárkovaný."""
    for k, colour in enumerate((RED, GREEN, RED)):
        y = 100 + 20 * k
        page.draw_rect(pymupdf.Rect(60, y, 360, y + 20), color=None, fill=colour, fill_opacity=0.5 if k == 2 else 1)
        page.insert_text((70, y + 14), "TAJNE", fontsize=11, color=(1, 1, 1))
        page.insert_text((260, y + 14), "VEDLE", fontsize=11, color=(1, 1, 1))
        page.draw_line((60, y), (360, y), color=GREY, width=1)
    page.draw_line((220, 100), (220, 160), color=GREY, width=1, dashes="[3 2] 0")
    page.draw_rect(pymupdf.Rect(50, 90, 370, 170), color=GREY, width=2)


def _look(page, box):
    """Část strany jako obraz; `box` je v souřadnicích neotočené strany."""
    page.set_rotation(0)
    return page.get_pixmap(dpi=144, clip=box, alpha=False)


def _far(a, b) -> int:
    """O kolik se liší nejodlišnější bod."""
    assert (a.width, a.height) == (b.width, b.height)
    return max(abs(x - y) for x, y in zip(a.samples, b.samples))


@pytest.mark.parametrize("crop", [False, True])
@pytest.mark.parametrize("turn", [0, 90, 180])
def test_table_beside_the_bar_looks_the_same(tmp_path, turn, crop):
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
    _table(page)
    if crop:
        page.set_cropbox(pymupdf.Rect(20, 30, 400, 280))
    move = pymupdf.Point(20, 30) if crop else pymupdf.Point(0, 0)
    bar = BAR - (*move, *move)
    beside = [pymupdf.Rect(204, 60, 374, 200) - (*move, *move), pymupdf.Rect(45, 148, 374, 200) - (*move, *move)]
    before = [_look(page, box) for box in beside]
    page.set_rotation(turn)
    pictures, out = _redacted(doc, tmp_path, [bar])
    assert not pictures
    assert [w[4] for w in out[0].get_text("words")].count("VEDLE") == 3 and [w[4] for w in out[0].get_text("words")].count("TAJNE") == 1
    assert max(_far(a, _look(out[0], box)) for a, box in zip(before, beside)) < 40


def _under(page, bar) -> list:
    """Kresby zasahující pod pruh kromě pruhu samotného."""
    inner = bar + (0.6, 0.6, -0.6, -0.6)
    return [g for g in page.get_drawings() if g["rect"].intersects(inner) and not (g["fill"] == (0, 0, 0) and abs(g["rect"].width - bar.width) < 1)
            and any(pymupdf.Rect(min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts) + .01, max(p.y for p in pts) + .01).intersects(inner)
                    for it in g["items"] for pts in [[it[1].tl, it[1].br] if it[0] == "re" else [p for p in it[1:] if isinstance(p, pymupdf.Point)]])]


def test_nothing_drawn_stays_under_the_bar(tmp_path):
    doc = pymupdf.open()
    _table(doc.new_page(width=420, height=300))
    _pictures, out = _redacted(doc, tmp_path, [BAR])
    assert not _under(out[0], BAR)


def test_piece_of_a_signature_does_not_come_back(tmp_path):
    """Z křivky a šikmé čáry se nevrací ani kus, který by ležel vedle pruhu; rámeček kolem zůstane."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
    page.draw_rect(pymupdf.Rect(20, 50, 400, 250), color=GREY, width=2)
    shape = page.new_shape()
    for k in range(8):                                       # jeden souvislý tah, část leží vedle pruhu
        shape.draw_bezier((100 + 25 * k, 130), (108 + 25 * k, 100), (117 + 25 * k, 150), (125 + 25 * k, 130))
    shape.finish(color=(0, 0, 0.7), width=1.5, closePath=False)
    shape.commit()
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(80, 90, 210, 160)])
    left = out[0].get_drawings()
    assert not [g for g in left if any(it[0] == "c" for it in g["items"])]
    assert [g for g in left if g["color"] and abs(g["color"][0] - 0.4) < 0.01 and g["rect"].width > 370]


def _box(x, y, w, h, r):
    """Zaoblený obdélník, jak ho píší tiskopisy z InDesignu a stránky vytištěné z Chromu."""
    k = 0.4477 * r
    return (f"{x + r} {y} m {x + w - r} {y} l {x + w - k} {y} {x + w} {y + k} {x + w} {y + r} c {x + w} {y + h - r} l "
            f"{x + w} {y + h - k} {x + w - k} {y + h} {x + w - r} {y + h} c {x + r} {y + h} l {x + k} {y + h} {x} {y + h - k} {x} {y + h - r} c "
            f"{x} {y + r} l {x} {y + k} {x + k} {y} {x + r} {y} c h")


@pytest.mark.parametrize("kind", ["zaoblená políčka", "rámečky z dvou obdélníků"])
def test_form_fields_beside_the_bar_look_the_same(tmp_path, kind):
    """Pruh přes několik políček: jejich zbytek vedle pruhu, sousední políčka i barva strany zůstanou, jak byly."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
    draw = ["0.96 0.85 0.9 rg 10 10 400 280 re f"]
    for y in (60, 110, 160, 210):
        for x, w in ((40, 170), (220, 170)):
            draw.append(f"1 1 1 rg 0.2 0.2 0.2 RG 0.7 w {_box(x, y, w, 30, 6)} B" if kind.startswith("zaoblená") else
                        f"1 1 1 rg {x} {y} {w} 30 re f 0.3 0.3 0.6 rg {x} {y} {w} 30 re {x + 1.5} {y + 1.5} {w - 3} 27 re f*")
    _content(page, "\n".join(draw).encode())
    right = pymupdf.Rect(228, 20, 416, 296)                     # oblouk, na který pruh sahá, se nevrací
    was = _look(page, right)
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(30, 80, 221, 200)])       # sousedního rámečku se jen dotkne
    assert _far(was, _look(out[0], right)) < 60


@pytest.mark.parametrize("rule", ["f", "f*"])
def test_frame_made_of_two_rectangles_stays_hollow(tmp_path, rule):
    """Rámeček jako výplň mezi dvěma obdélníky (Word, Excel): vnitřek nesmí po začernění zčernat."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
    inner = "62 6 296 96 re" if rule == "f*" else "62 102 m 358 102 l 358 6 l 62 6 l h"
    _content(page, f"0 0 1 rg 60 4 300 100 re {inner} {rule}\n"
                   "BT /F1 12 Tf 70 50 Td (TAJNE) Tj 200 0 Td (VEDLE) Tj ET".encode())
    _resource(page, "Font", "<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>")
    was = _look(page, pymupdf.Rect(204, 190, 400, 300))
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(50, 190, 200, 299)])
    assert "VEDLE" in out[0].get_text() and "TAJNE" not in out[0].get_text()
    assert _far(was, _look(out[0], pymupdf.Rect(204, 190, 400, 300))) < 40


def test_what_a_clip_hid_is_not_uncovered(tmp_path):
    """Kresba je vidět jen výřezem; vrácený kus nesmí ukázat, co výřez schovával."""
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
    _content(page, b"q 60 150 250 30 re W n 1 0 0 rg 40 100 340 120 re f Q")
    was = _look(page, pymupdf.Rect(204, 60, 410, 290))
    _pictures, out = _redacted(doc, tmp_path, [pymupdf.Rect(30, 70, 200, 230)])
    assert _far(was, _look(out[0], pymupdf.Rect(204, 60, 410, 290))) < 40


def _accented():
    """„schéma VEDLE“, kde je čárka znak bez šířky ve vloženém písmu a do textu se hlásí jako mezera (Word 2010, Cambria)."""
    font = pymupdf.Font("cjk")
    data = bytearray(font.buffer)
    tables = {bytes(data[k:k + 4]): struct.unpack(">L", data[k + 8:k + 12])[0] for k in range(12, 12 + 16 * data[5], 16)}
    mark = font.has_glyph(0x00B4)
    at = tables[b"hmtx"] + 4 * mark
    data[at:at + 2] = b"\0\0"
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=300)
    page.insert_font(fontname="F0", fontbuffer=bytes(data))
    x = page.get_fonts()[0][0]
    doc.xref_set_key(int(doc.xref_get_key(x, "DescendantFonts")[1].strip("[] ").split()[0]), "W",
                     f"[0 {mark - 1} 560 {mark} {mark} 0 {mark + 1} {font.glyph_count - 1} 560]")
    codes = {c: font.has_glyph(ord(c)) for c in "schemaVEDLE"} | {" ": mark}
    chars = "\n".join(f"<{g:04X}> <{ord(c):04X}>" for c, g in codes.items())
    cmap = _stream(doc, "<<>>", ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapType 2 def 1 begincodespacerange <0000> <FFFF> "
                                 f"endcodespacerange {len(codes)} beginbfchar {chars} endbfchar endcmap end end").encode())
    doc.xref_set_key(x, "ToUnicode", f"{cmap} 0 R")
    line = "".join(f"{codes[c]:04X}" for c in "sche ma")
    _content(page, f"BT /F0 24 Tf 60 150 Td <{line}> Tj 120 0 Td <{''.join(f'{codes[c]:04X}' for c in 'VEDLE')}> Tj ET".encode())
    return doc, page, mark


@pytest.mark.parametrize("bar", [pymupdf.Rect(55, 125, 160, 160), pymupdf.Rect(55, 138, 160, 160)])
def test_accent_without_width_goes_with_its_letter(tmp_path, bar):
    """Čárka nad písmenem nesmí zbýt pod pruhem, ani nad ním, když pruh zakrývá jen samotná písmena."""
    doc, page, mark = _accented()

    def marks(p):
        return [chr(c[0]) for s in p.get_texttrace() for c in s["chars"] if c[1] == mark]
    assert marks(page) == [" "]                                 # zkouška opravdu má čárku vydávanou za mezeru
    pictures, out = _redacted(doc, tmp_path, [bar])
    assert not pictures and "VEDLE" in out[0].get_text() and "sch" not in out[0].get_text()
    assert not marks(out[0])
