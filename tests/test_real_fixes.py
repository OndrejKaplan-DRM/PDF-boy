"""Opravy podle Ondřejových skutečných skenů (D-042, 0.6.1), na vymyšlených napodobeninách vad: pomlčkové výplně notářských
zápisů, tmavý text s barevným nádechem (nesmí být razítko), formulář bez linek jako tabulka, rámeček slova přes dva řádky,
částky bez mezery tisíců. Skutečné dokumenty měří tests/real_bench.py (soukromě)."""
import pytest
from PIL import Image, ImageDraw, ImageFont

from pdfboy.core import conv_layout, ocr, ocr_img, ocr_layout
from pdfboy.core.conv_model import Table, number
from pdfboy.core.convert import TWord

cv2 = pytest.importorskip("cv2")
from pdfboy.core import ocr_clean  # noqa: E402  (potřebuje OpenCV, jako proces OCR)


def _font(size):
    for name in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _page_with_fillers() -> tuple[Image.Image, tuple]:
    img = Image.new("L", (1800, 400), 255)
    d = ImageDraw.Draw(img)
    f = _font(40)
    for k, text in enumerate(("Za druhé:", "Firma společnosti je: Modrá louka s.r.o.", "Článek II: Předmět podnikání")):
        y = 40 + k * 110
        d.text((60, y), text, fill=0, font=f)
        x = 60 + d.textlength(text, font=f) + 30
        while x < 1740:                                            # výplň: krátké čárky ve výšce středu písma
            d.rectangle((x, y + 24, x + 16, y + 29), fill=0)
            x += 24
    return img, (60, 1740)


def test_dash_fillers_are_found_and_erased_but_text_stays():
    img, (_x0, x1) = _page_with_fillers()
    runs = ocr_clean.dash_runs(img)
    assert len(runs) == 3 and all(r[2] > x1 - 40 for r in runs)
    before = sum(1 for v in img.crop((60, 30, 250, 95)).tobytes() if v < 128)
    n = ocr_clean.erase_dash_runs(img)
    assert n == 3
    assert sum(1 for v in img.crop((60, 30, 250, 95)).tobytes() if v < 128) == before      # „Za druhé:“ beze změny
    assert all(v > 200 for v in img.crop((runs[0][0] + 20, runs[0][1] - 1, runs[0][2] - 20, runs[0][3] + 1)).tobytes())


def test_character_height_ignores_filler_dashes():
    img, _ = _page_with_fillers()
    plain = Image.new("L", img.size, 255)                          # tentýž text bez výplní (písmo podle systému: DejaVu, Arial)
    d = ImageDraw.Draw(plain)
    for k, text in enumerate(("Za druhé:", "Firma společnosti je: Modrá louka s.r.o.", "Článek II: Předmět podnikání")):
        d.text((60, 40 + k * 110), text, fill=0, font=_font(40))
    ch, want = ocr_clean.char_height(img), ocr_clean.char_height(plain)
    assert ch is not None and want and abs(ch - want) <= 0.1 * want and ch > 12     # čárky 6 px vysoké se nepočítají


def test_dark_tinted_text_is_not_colored_ink_but_a_stamp_is():
    img = Image.new("RGB", (900, 300), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((30, 40), "Tmavý text s nádechem ze skenovací aplikace", fill=(0, 10, 60), font=_font(36))   # sytost HSV 100 %
    d.ellipse((600, 120, 860, 290), outline=(60, 170, 200), width=10)                                    # tyrkysové razítko
    m = ocr_img.color_mask(img)
    text = sum(1 for v in m.crop((30, 40, 580, 100)).tobytes() if v)
    stamp = sum(1 for v in m.crop((600, 120, 860, 290)).tobytes() if v)
    assert text == 0 and stamp > 1000


def _payslip_words() -> list:
    """Výplatní páska bez svislých linek: tři skupiny popisek → hodnota vedle sebe, mezery mezi skupinami ~ 1 výška písma."""
    rows = [("Osobní náklady", "14 049", "Dovolená", "0", "Osobní ohodnocení", "0"),
            ("Základní mzda", "10 500", "Svátky", "0", "Prémie", "0"),
            ("Hrubá mzda", "10 500", "Sociální zaměstnanec", "746", "Zdravotní zaměstnanec", "473"),
            ("", "", "Sociální zaměstnavatel", "2 604", "Zdravotní zaměstnavatel", "945"),
            ("Sleva na poplatníka", "2 570", "Sleva na invaliditu", "0", "Ostatní slevy", "0"),
            ("Čistá mzda", "9 281", "Srážky", "0", "Náhrady", "0")]
    xs = [(37, 160, 191), (205, 330, 367), (381, 500, 536)]          # popisek od, hodnota do (zarovnaná vpravo)
    out = []
    for r, row in enumerate(rows):
        y = 100 + r * 12.5
        for g, (lx, _vx0, vx1) in enumerate(xs):
            lab, val = row[2 * g], row[2 * g + 1]
            x = lx
            for wd in lab.split():
                out.append(TWord(wd, x, y, x + 5.2 * len(wd), y + 11))
                x += 5.2 * len(wd) + 3
            if val:
                parts = val.split()
                x = vx1 - sum(5.2 * len(p) + 3 for p in parts) + 3
                for p in parts:
                    out.append(TWord(p, x, y, x + 5.2 * len(p), y + 11))
                    x += 5.2 * len(p) + 3
    return out


def test_form_without_lines_becomes_one_table_with_label_value_pairs():
    items, _w = conv_layout.page_blocks(_payslip_words(), [], 595)
    tables = [b for _y, b in items if isinstance(b, Table)]
    assert len(tables) == 1
    rows = [[c.text for c in r] for r in tables[0].rows]
    flat = [" | ".join(c for c in r if c) for r in rows]
    assert "Osobní náklady | 14 049 | Dovolená | 0 | Osobní ohodnocení | 0" in flat
    assert "Sociální zaměstnavatel | 2 604 | Zdravotní zaměstnavatel | 945" in flat
    assert tables[0].ncols == 6


def test_rows_next_to_a_ruled_table_are_not_taken_as_a_form():
    """Vybledlý laboratorní list: záhlaví a poslední řádky bez viditelných linek patří k linkované tabulce, ne k formuláři."""
    words = _payslip_words()
    lines = ocr_layout.lines_of(words)
    y0 = min(w.y0 for w in words)
    grid = {"ys": [y0 + 40, y0 + 52, y0 + 64], "xs": [37, 191, 367, 536]}     # linky začínají pod prvními řádky
    near = ocr_layout.near_grids(lines, [grid])
    assert near and min(near) == 0
    assert not ocr_layout.form_tables(lines, skip=set(range(len(lines))))
    assert ocr_layout.form_tables(lines)                                   # bez tabulky poblíž zůstane formulář


def test_faded_header_rows_join_the_ruled_table_but_a_sentence_does_not():
    def row(y, cells):
        out = []
        for x, text in cells:
            for wd in text.split():
                out.append(TWord(wd, x, y, x + 6 * len(wd), y + 11))
                x += 6 * len(wd) + 3
        return out
    xs = [40, 160, 260, 360, 460]
    words = (row(60, [(42, "Vzorek odebrán ráno, výsledky vydány odpoledne téhož dne laboratoří")])
             + row(82, [(45, "Analyt"), (165, "Výsledek"), (265, "Jednotka"), (365, "Meze")])
             + row(100, [(45, "Vitamin D"), (165, "48,3"), (265, "nmol/l"), (365, "75-250")])
             + row(122, [(45, "Sodík"), (165, "139"), (265, "mmol/l"), (365, "136-145")])
             + row(140, [(45, "Draslík"), (165, "4,1"), (265, "mmol/l"), (365, "3,5-5,1")]))
    grids = [{"ys": [118, 136, 154], "xs": xs}]                    # linky jen kolem posledních dvou řádků
    items, _w = conv_layout.page_blocks(words, grids, 595)
    tables = [b for _y, b in items if isinstance(b, Table)]
    assert len(tables) == 1
    rows = [[c.text for c in r] for r in tables[0].rows]
    assert rows[0] == ["Analyt", "Výsledek", "Jednotka", "Meze"] and rows[1][0] == "Vitamin D" and len(rows) == 4
    assert any("Vzorek odebrán" in b.text for _y, b in items if not isinstance(b, Table))


def test_word_box_over_two_rows_goes_to_the_row_with_its_ink():
    img = Image.new("L", (600, 120), 255)
    d = ImageDraw.Draw(img)
    f = _font(26)
    d.text((20, 10), "Tarif", fill=0, font=f)                     # horní řádek
    d.text((20, 62), "Příplatek osobní", fill=0, font=f)          # dolní řádek, širší
    d.text((300, 10), "15 700", fill=0, font=f)
    raw = [("Tarif", 20, 8, 80, 92), ("15", 300, 8, 330, 40), ("700", 335, 8, 380, 40), ("Příplatek", 20, 60, 140, 92),
           ("osobní", 150, 60, 230, 92), ("x", 400, 8, 410, 40)]
    out = ocr._tighten(raw, img)
    tarif = out[0]
    assert tarif[2] < 30 and tarif[4] < 50                         # rámeček přes oba řádky → horní řádek (inkoust „Tarif“)


@pytest.mark.parametrize("text, value", [("14049", 14049.0), ("11 000", 11000.0), ("10.2024", None), ("5.2025", None),
                                         ("405 02", None), ("131,47", 131.47)])
def test_amount_without_thousands_space_is_a_number_month_year_is_text(text, value):
    assert number(text) == value
