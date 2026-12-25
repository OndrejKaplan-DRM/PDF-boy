"""Mez, která zkrátí výsledek, se musí přiznat. Do 0.19.1 se z celé začerněné strany hledalo jen prvních 80 údajů, komentáře za
stranou 3 000 seznam neukázal, písma se četla ze 400 stran a u zmenšení se „text beze změny“ týkal jen prvních 300."""
import pymupdf

from pdfboy.core import annots, docinfo, leftover, tools
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import convert_ui, ocr_result, ops

SYLLABLES = "ba ko mi de su ra vo ne".split()


def _name(n: int) -> str:
    """Vymyšlené jméno ze slabik, pro každé číslo jiné."""
    return "".join(SYLLABLES[n // 8 ** k % 8] for k in range(3)).capitalize()


def test_every_name_on_a_blackened_page_is_searched(tmp_path):
    d = pymupdf.open()
    for part in range(3):
        page = d.new_page()
        for row in range(50):
            page.insert_text((60, 60 + 14 * row), f"{_name(part * 50 + row)} {_name(500 - part * 50 - row)}")
    d.new_page().insert_text((60, 60), f"Schvaluje {_name(149)} {_name(351)}.")
    d.save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    annots.redact_many(v, {n: [pymupdf.Rect(50, 40, 400, 800)] for n in range(3)})
    assert len(leftover.secrets(v)) > 80 and list(leftover.find(v).marks) == [3]


def test_long_documents_are_read_to_the_end(tmp_path):
    d = pymupdf.open()
    for _ in range(3100):
        d.new_page()
    d[3099].add_text_annot((100, 100), "poslední")
    d[3099].insert_text((72, 72), "a", fontname="cour")
    d.save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    assert [n["row"] for n in annots.list_annots(v)] == [3099]
    assert [name for name, _type, _own in docinfo.fonts(d)] == ["Courier"]
    before = tools.text_fingerprint(d)
    d[3099].insert_text((72, 90), "b")
    assert tools.text_fingerprint(d) != before


def test_shortened_lists_say_how_much_is_missing():
    lines = [f"řádek {k}" for k in range(20)]
    assert ops.shortened(lines[:12]) == lines[:12] and ops.shortened(lines)[-1] == "… a 8 dalších"
    said = convert_ui.summary({"stran": 1, "odstavcu": 0, "tabulek": 1, "obrazku": 0, "nejistych_slov": 0, "nejistych_bunek": 0,
                               "kontroly": lines, "varovani": lines[:14], "vystupy": {}})
    assert "řádek 11\n… a 8 dalších" in said and "… a 2 další" in said


def test_reading_result_says_how_many_places_it_left_out(win, pdfs, monkeypatch):
    monkeypatch.setattr(ocr_result, "MAX_ROWS", 3)
    tab = win.open_path(pdfs["text"])
    place = {"text": "x", "jinak": "", "proc": ["nejisté"], "cislo": False, "rect": [10, 10, 40, 20]}
    page = {"semafor": "žlutá", "proc": "", "poznamky": [], "kontrola": [place] * 5}
    w = ocr_result.ResultDialog(win, tab, {"strany": [page | {"strana": 1}, page | {"strana": 2}], "vystupy": {}}, None)
    try:
        said = [[top.child(k).text(0) for k in range(top.childCount())] for top in map(w.tree.topLevelItem, range(2))]
        assert said == [["x"] * 3 + ["… a 2 další ke kontrole"], ["… a 5 dalších ke kontrole"]]
        w._jump(w.tree.topLevelItem(1).child(0))
        assert tab.view.current == 1
    finally:
        w.close()
