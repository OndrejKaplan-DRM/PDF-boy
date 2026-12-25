"""Tabulky ze skenů do Wordu a Excelu: buňky podle toho, jak je složil OCR-boy, i když je sken nakřivo a čísla sedí na lince
(D-088). Smlouva OCR-boy dává obaly rovnoběžné s okraji strany; tady se vyrobí z tabulky, kterou test zná."""
import math

import pymupdf
import pytest

from pdfboy.core import conv_boy
from pdfboy.core import ocrboy_page as bpage

XS, TOP, ROW, SIZE = (60, 90, 260, 340, 420, 500), 200.0, 13.0, 9.0
ROWS = [["B.", "Náklady na založení", "0", "", "0"], ["1.", "Výsledky vlastního vývoje", "4 127", "3 058", "1 069"],
        ["2.", "Software", "18 340", "6 215", "12 125"], ["3.", "Licence a práva", "3 702", "2 951", "751"],
        ["4.", "Pozemky", "0", "", "0"], ["5.", "Stavby", "415 208", "- 72 480", "342 728"], ["6.", "Ostatní majetek", "0", "", "0"]]


def _around(box, angle):
    """Obal obdélníku otočeného kolem středu strany A4."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    pts = [(297 + (x - 297) * c - (y - 421) * s, 421 + (x - 297) * s + (y - 421) * c)
           for x, y in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]


def _line(text, x, y, angle, flat=False):
    """Řádek textu v buňce. flat: obaly slov sražené k lince pod řádkem a velikost písma spočítaná z nich (2 body)."""
    words, at, h = [], x, bpage.CAP * SIZE
    for t in text.split():
        w = 0.5 * SIZE * len(t)
        box = (at, y + h + 1.0, at + w, y + h + 3.0) if flat else (at, y, at + w, y + h)
        words.append({"text": t, "box": _around(box, angle), "stav": "ok"})
        at += w + 3
    return {"box": _around((x, y, at - 3, y + h + (3.0 if flat else 0.0)), angle), "velikost": 2.0 if flat else SIZE, "slova": words}


def _contract(angle, flat=(), rows=ROWS, strip=False):
    """Strana s tabulkou. strip: svislá čára jen v záhlaví, pod ním sloučené buňky (sloupec navíc, ve kterém nic nezačíná)."""
    lines, cells = [_line("Přehled majetku", 60, 150, angle)], []
    xs = [*XS[:2], 120, *XS[2:]] if strip else list(XS)
    for r, row in enumerate(rows):
        y = TOP + r * ROW
        for c, text in enumerate(row):
            wide = strip and c == 1
            k = c + (strip and c > 1)
            cells.append({"r": r, "c": k, "rs": 1, "cs": 2 if wide else 1, "text": text,
                          "box": _around((xs[k], y, xs[k + (2 if wide else 1)], y + ROW), angle)})
            if text:
                lines.append(_line(text, xs[k] + 3, y + 3, angle, (r, c) in flat))
    return {"otoceni": 0, "radky": lines, "tabulky": [{"box": _around((XS[0], TOP, XS[-1], TOP + ROW * len(rows)), angle), "radku": len(rows),
                                                       "sloupcu": len(xs) - 1, "linky": True, "bunky": cells}]}


def _table(contract):
    page = pymupdf.open().new_page(width=595, height=842)
    out = conv_boy.page_from_boy(page, bpage.page_from_contract(0, contract))
    tables = [[[c.text for c in r] for r in b.rows] for b in out.blocks if type(b).__name__ == "Table"]
    return tables, out


@pytest.mark.parametrize("angle", [-2.5, 0, 2.5])
@pytest.mark.parametrize("flat", [(), {(1, 2), (2, 1), (2, 2), (3, 2)}])
def test_rows_of_a_crooked_table_do_not_mix(angle, flat):
    """Sken o 2,5° nakřivo: obaly buněk zasahují do sousedního řádku a část čísel sedí na lince, ne ve svém řádku."""
    tables, _page = _table(_contract(angle, flat))
    assert tables == [ROWS]


def test_strip_only_in_the_heading_is_not_a_column():
    tables, _page = _table(_contract(1.5, strip=True))
    assert tables == [ROWS]


def test_mostly_empty_form_stays_a_table():
    """Tiskopis s prázdnými sloupci (70 % buněk bez textu) složil OCR-boy jako tabulku; dřív z ní byl souvislý text."""
    rows = [[row[0] if k % 2 else "", row[1], "", "", ""] for k, row in enumerate(ROWS)]
    tables, _page = _table(_contract(0.5, rows=rows))
    assert tables == [rows]


def test_word_belongs_to_one_table_only():
    """Dvě tabulky OCR-boy přes sebe: slovo usazené v jedné se v druhé neopakuje."""
    page = _contract(0)
    one = page["tabulky"][0]
    part = [dict(b, r=b["r"] - 5) for b in one["bunky"] if b["r"] >= 5]
    one["bunky"], one["radku"] = [b for b in one["bunky"] if b["r"] < 5] + [dict(b, text="") for b in one["bunky"] if b["r"] >= 5], 7
    page["tabulky"].append({"box": one["box"], "radku": 2, "sloupcu": 5, "linky": True, "bunky": part})
    tables, _page = _table(page)
    assert sorted(t for table in tables for r in table for t in r if t) == sorted(t for r in ROWS for t in r if t)
    assert ROWS[5:] in tables


def test_word_squeezed_to_a_line_gets_its_height_back():
    """Obal slova se vrací i pro textovou vrstvu kopie PDF a pro výřez při kontrole, ne jen pro tabulky."""
    page = bpage.page_from_contract(0, _contract(0, {(2, 2)}))
    line = next(ln for ln in page.lines if ln.words[0].text == "18")
    x0, y0, x1, y1 = line.words[0].rect
    assert abs((y1 - y0) - bpage.CAP * SIZE) < 1.0 and abs((y0 + y1) / 2 - (TOP + 2 * ROW + 3 + bpage.CAP * SIZE / 2)) < 2.0
    assert abs(line.size - SIZE) < 1.0
