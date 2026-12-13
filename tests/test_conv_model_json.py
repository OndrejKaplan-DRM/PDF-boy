"""Model převodu jako JSON (proces `PDFboy-cli prevod --model` → okno pracovní kopie): nic se cestou neztratí,
rámečky bloků jsou v bodech původní stránky."""
import json
import os
import subprocess
import sys

import pymupdf

from pdfboy.core import conv_model
from pdfboy.core.conv_model import Cell, Doc, Page, Para, Picture, Run, Table

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_round_trip_keeps_text_flags_boxes_and_pictures():
    png = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 4), False).tobytes("png")
    m = Doc([Page([Para([Run("Nadpis", bold=True)], "h1", "center", (50, 40, 300, 70)),
                   Para([Run("text "), Run("15. 1. 2026", unsure=True)], "p", "left", (50, 80, 500, 100)),
                   Table([[Cell("A", bold=True), Cell("1 275,50", unsure=True)]], False, ["poznámka"], "form0", (50, 110, 500, 140)),
                   Picture(png, 40, 20, "razítko", (400, 600, 440, 620))], "ocr", ["varování"], (595.0, 842.0))], "dok")
    back = conv_model.from_dict(json.loads(json.dumps(conv_model.to_dict(m))))
    a, b = m.pages[0], back.pages[0]
    assert b.size == (595.0, 842.0) and b.warnings == ["varování"] and back.title == "dok"
    assert [type(x) for x in a.blocks] == [type(x) for x in b.blocks]
    assert b.blocks[0].kind == "h1" and b.blocks[0].align == "center" and b.blocks[0].box == (50, 40, 300, 70)
    assert [r.unsure for r in b.blocks[1].runs] == [False, True]
    t = b.blocks[2]
    assert t.rows[0][1].text == "1 275,50" and t.rows[0][1].unsure and t.notes == ["poznámka"] and t.group == "form0"
    assert b.blocks[3].png == png and b.blocks[3].box == (400, 600, 440, 620)


def test_prevod_writes_model_with_source_and_boxes(tmp_path):
    src = str(tmp_path / "text.pdf")
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((60, 80), "Nadpis dokumentu", fontsize=20)
    y = 130
    for row in (("Položka", "Množství", "Cena"), ("Papír", "10", "275,50"), ("Toner", "2", "2 400"), ("Sešit", "5", "60")):
        for x, t in zip((60, 260, 420), row):
            pg.insert_text((x, y), t, fontsize=11)
        y += 18
    d.save(src)
    out = str(tmp_path / "model.json")
    code = "import sys; from pdfboy.cli import main; sys.exit(main(sys.argv[1:]))"
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    r = subprocess.run([sys.executable, "-c", code, "prevod", src, "--model", out, "--bez-docx", "--bez-xlsx"],
                       capture_output=True, encoding="utf-8", errors="replace", env=env)
    assert r.returncode == 0, r.stderr
    data = json.load(open(out, encoding="utf-8"))
    assert data["zdroj"].endswith("text.pdf") and data["strany_zdroje"] == [0]
    model = conv_model.from_dict(data)
    assert model.tables() and all(b.box is not None for b in model.pages[0].blocks)
    x0, y0, x1, y1 = model.tables()[0].box
    assert 50 < x0 < 70 and 110 < y0 < 130 and x1 > 420
