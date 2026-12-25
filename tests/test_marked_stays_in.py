"""Co je označené k začernění, nesmí z programu ven žádnou cestou, i když dokument ještě není uložený.

Rozhodují značky na stranách, ne počítadlo vedle nich: to se s nimi rozešlo, takže se strany vytažené v jiném pořadí uložily čitelné
(do 0.19.1) a tisk, obrázky ani text o začernění nevěděly vůbec (D-119). Nová cesta ven = nový řádek v tabulce WAYS."""
import os

import pymupdf
import pytest
from PySide6.QtGui import QGuiApplication

from pdfboy.core import annots, recovery, resize, retype, tools
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops, ops_pages, ops_tabs, ops_view, printing

from all_edits import EDITS, PICTURE, SECRET, dark_pictures, make, word
from second_reader import everything
from uihelp import pump, wait

NAME = "Pihovaty Dvorek"
SPOT = pymupdf.Rect(70, 84, 260, 112)                              # místo se jménem; na druhé straně je táž strana otočená


@pytest.fixture
def tab(app, win, tmp_path):
    """Tři strany: na první a druhé (otočené) je jméno označené k začernění, na třetí není nic."""
    path = str(tmp_path / "a.pdf")
    with pymupdf.open() as d:
        for i in range(3):
            d.new_page().insert_text((72, 104), NAME if i < 2 else "nic", fontsize=18)
        d.save(path)
    t = win.open_path(path)
    pump(app)
    t.vdoc.rotate([1], 90)
    annots.redact_many(t.vdoc, {0: [SPOT], 1: [SPOT]})
    t.refresh()
    pump(app)
    return t


def pages(path) -> tuple[int, str]:
    with pymupdf.open(path) as d:
        return d.page_count, everything(path)


def asked(monkeypatch, **answers):
    monkeypatch.setattr(dialogs, "ask_hook", lambda title, fields: answers)


def extracted(rows):
    def way(win, tab, folder, monkeypatch):
        asked(monkeypatch, rows=rows, path=f"{folder}/ven.pdf", remove=False, open=False)
        ops_pages.extract(win)
        return [f"{folder}/ven.pdf"]
    return way


def split(win, tab, folder, monkeypatch):
    return tools.split_to_folder(tab.vdoc, [("1", [0]), ("2", [1]), ("3", [2])], folder, "ven")


def saved(win, tab, folder, monkeypatch):
    monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: True)
    assert ops.save_copy(win, f"{folder}/ven.pdf")
    return [f"{folder}/ven.pdf"]


def merged(win, tab, folder, monkeypatch):
    with pymupdf.open() as d:
        d.new_page()
        d.save(f"{folder}/b.pdf")
    other = win.open_path(f"{folder}/b.pdf")
    ops_tabs.merge_open(win, [tab, other]).vdoc.save_as(f"{folder}/ven.pdf")
    return [f"{folder}/ven.pdf"]


def pasted(win, tab, folder, monkeypatch):
    tab.set_organizer(True)
    tab.grid.selectAll()
    assert ops_tabs.copy_pages(win) == 3
    with pymupdf.open() as d:
        d.new_page()
        d.save(f"{folder}/b.pdf")
    other = win.open_path(f"{folder}/b.pdf")
    assert ops_tabs.paste_pages(win)
    other.vdoc.save_as(f"{folder}/ven.pdf")
    return [f"{folder}/ven.pdf"]


WAYS = {"uložení kopie": saved, "vytažené strany": extracted("1-2"), "vytažené v jiném pořadí": extracted("2, 1"), "vytažené dvakrát": extracted("1, 1"),
        "rozdělení": split, "sloučení otevřených": merged, "schránka do jiného dokumentu": pasted}


@pytest.mark.parametrize("way", WAYS.values(), ids=WAYS)
def test_no_pdf_holds_the_marked_name(app, win, tab, tmp_path, monkeypatch, way):
    folder = tmp_path / "ven"
    folder.mkdir()
    for path in way(win, tab, str(folder), monkeypatch):
        n, text = pages(path)
        assert n and "Pihovaty" not in text and "Dvorek" not in text


@pytest.mark.parametrize("name", EDITS)
def test_marked_place_survives_another_edit(tmp_path, name):
    """Mezi označením a uložením se na straně změní ještě něco. Do 0.19.4 oprava textu provedla čekající značky s sebou, jenže bez
    obrázků: na straně byla černá plocha, pod ní v souboru celý podpis, a uložení se na začernění už neptalo (D-126)."""
    do, there = EDITS[name]
    v = VDoc.open(make(tmp_path / "smlouva.pdf", whole=True))
    annots.redact_mark(v, 1, [word(v, 1, SECRET), PICTURE])
    do(v)
    assert v.marked()[0] >= 2
    v.save_as(str(tmp_path / "ven.pdf"))
    with pymupdf.open(str(tmp_path / "ven.pdf")) as d:
        assert there(d), "druhá úprava v souboru není"
        said = [p.get_text() for p in d]
        assert any("strana 2" in t or "KOPIE" in t for t in said) and not any("strana 2" in t and SECRET in t for t in said)
        assert dark_pictures(d) == 0


@pytest.mark.parametrize("name", EDITS)
def test_marked_places_of_a_joined_document_survive_another_edit(tmp_path, name):
    """Dokument složený ze dvou stejně postavených souborů: čísla objektů se v nich opakují. Do 0.19.4 „Stejná velikost stran“ měla
    značku z druhého souboru za hotovou, nechala ji na starém místě a údaj vedle ní se uložil čitelný (D-127)."""
    do, there = EDITS[name]
    v = VDoc.open(make(tmp_path / "smlouva.pdf", whole=True))
    v.insert_file(3, make(tmp_path / "dodatek.pdf", words="Dodatek", whole=True))
    for row in (1, 4):
        annots.redact_mark(v, row, [word(v, row, SECRET), PICTURE])
    if name == "velikost stran":
        resize.unify(v, range(6), (420, 595))
    else:
        do(v)
    v.save_as(str(tmp_path / "ven.pdf"))
    with pymupdf.open(str(tmp_path / "ven.pdf")) as d:
        d.authenticate("heslo")
        said = [p.get_text() for p in d if "strana 2" in p.get_text() or "KOPIE" in p.get_text()]
        assert len(said) >= 2 and not any("strana 2" in t and SECRET in t for t in said)
        assert dark_pictures(d) == 0


@pytest.mark.parametrize("before, after", [("Jméno: Pihovatý", "Celé jméno: Pihovatý"), ("Jméno: Pihovatý", "Jméno: Pihovatá")])
def test_marked_word_does_not_slide_from_under_its_mark(tmp_path, before, after):
    """Oprava slova před jménem jméno posune, značka by zůstala na starém místě a jméno by se uložilo čitelné."""
    v = VDoc.open(make(tmp_path / "smlouva.pdf", whole=True))
    spot = word(v, 1, SECRET)
    annots.redact_mark(v, 1, [spot])
    found = retype.text_at(v, 1, [spot])
    assert found["text"] == before
    with pytest.raises(retype.Marked, match="označené k začernění"):
        retype.replace_text(v, found, after)
    assert v.marked() == (1, 0) and before in v.load(1).get_text()
    found = retype.text_at(v, 0, [word(v, 0, SECRET)])              # stejný řádek na jiné straně značku nemá
    retype.replace_text(v, found, after)
    assert after in " ".join(v.load(0).get_text().split())


def black(pix_or_image, rect, scale) -> bool:
    """Je místo celé černé? Bere pymupdf.Pixmap i QImage."""
    at = pix_or_image.pixel if isinstance(pix_or_image, pymupdf.Pixmap) else lambda x, y: pix_or_image.pixelColor(x, y).getRgb()[:3]
    r = pymupdf.Rect(rect) * scale
    return all(sum(at(x, y)) < 30 for x in range(int(r.x0) + 3, int(r.x1) - 3, 5) for y in range(int(r.y0) + 3, int(r.y1) - 3, 3))


def turned(rect, height):
    """Obdélník na straně otočené o 90° po směru hodin."""
    return pymupdf.Rect(height - rect.y1, rect.x0, height - rect.y0, rect.x1)


def test_pictures_and_text_leave_blackened(app, win, tab, tmp_path):
    v = tab.vdoc
    high = v.page_size(0)[1]
    files = tools.export_images(v, range(3), str(tmp_path / "obr"), "s", dpi=144)
    shots = [pymupdf.Pixmap(f) for f in files]
    assert black(shots[0], SPOT, 2) and black(shots[1], turned(SPOT, high), 2) and shots[1].width > shots[1].height
    tools.export_text(v, range(3), str(tmp_path / "t.txt"))
    said = (tmp_path / "t.txt").read_text(encoding="utf-8")
    assert "Dvorek" not in said and "nic" in said and said.count("strana") == 3
    tab.view.goto(0)
    ops_view.copy_page_image(win)
    assert black(QGuiApplication.clipboard().image(), SPOT, 150 / 72)
    assert black(tab.view.render_clip(1, SPOT, dpi=144), (0, 0, *turned(SPOT, high).br - turned(SPOT, high).tl), 2), "výřez z otočené strany"
    assert v.marked() == (2, 0) and v.dirty and NAME in v.load(0).get_text(), "v okně zůstává jen značka, jde ji vrátit"


def test_copied_text_leaves_blackened(app, win, tab):
    """Jméno je na straně pod značkou pořád vidět, do mailu ale nesmí: zkopírovaný text ho má jako █, na otočené straně taky."""
    tab.view.select_all()
    ops_view.copy(win)
    text = QGuiApplication.clipboard().text()
    assert text.split() == ["█" * 8, "█" * 6] * 2 + ["nic"] and "█" in win.statusBar().currentMessage()
    ops_view.copy(win, lines=True)
    assert QGuiApplication.clipboard().text().split() == text.split()
    assert "Dvorek" in tab.view.selected_text(), "hledání vybraného slova a název záložky uvnitř programu dál čtou, co je na straně"
    tab.vdoc.undo()
    tab.refresh()
    tab.view.select_all()
    ops_view.copy(win)
    assert QGuiApplication.clipboard().text().split() == NAME.split() * 2 + ["nic"] and "█" not in win.statusBar().currentMessage()


def test_only_the_covered_letters_are_blackened(app, win, tmp_path):
    """Pruh přes část slova: zbytek slova je na straně i po začernění, takže zůstane i v kopii."""
    path = str(tmp_path / "b.pdf")
    with pymupdf.open() as d:
        d.new_page().insert_text((72, 104), "Smlouva: Dvorek/Pihovaty s.r.o.", fontname="cour", fontsize=10)
        d.save(path)
    t = win.open_path(path)
    annots.redact_mark(t.vdoc, 0, [pymupdf.Rect(72 + 16 * 6 + 0.5, 92, 72 + 24 * 6 - 0.5, 108)])
    t.view.select_all()
    ops_view.copy(win)
    assert QGuiApplication.clipboard().text() == "Smlouva: Dvorek/████████ s.r.o."
    t.vdoc.save_as(str(tmp_path / "ven.pdf"))
    assert "Dvorek/" in everything(str(tmp_path / "ven.pdf")) and "Pihovaty" not in everything(str(tmp_path / "ven.pdf"))


def test_other_half_and_list_of_differences_leave_blackened(app, win, tab, tmp_path):
    path = str(tmp_path / "b.pdf")
    with pymupdf.open() as d:
        for _i in range(3):
            d.new_page().insert_text((72, 104), "jina veta", fontsize=18)
        d.save(path)
    win.open_path(path)
    win.cmd.run("tool.compare")                                    # vlevo druhý soubor, vpravo ten se značkami
    half = win.beside
    assert half.tab is tab and wait(app, lambda: not half.foot.busy(), 20)
    half.view.select_all()
    assert half.copy()
    text = QGuiApplication.clipboard().text()
    assert "nic" in text and "█" in text and "Dvorek" not in text
    assert any("Dvorek" in c.new_text for c in half.foot.changes), "v okně seznam říká, co na stranách je"
    half.foot.copy_list()
    text = QGuiApplication.clipboard().text()
    assert "Dvorek" not in text and "Pihovaty" not in text and "█████" in text and "jina veta" in text


def test_print_leaves_blackened(app, tab, tmp_path):
    out = str(tmp_path / "tisk.pdf")
    assert printing.print_to_pdf(tab.vdoc, out, rows=[0, 2], dpi=100) == 2
    with pymupdf.open(out) as d:
        pix = d[0].get_pixmap(dpi=100)
        dark = [(x, y) for x in range(0, pix.width, 4) for y in range(0, pix.height, 2) if sum(pix.pixel(x, y)) < 60]
        assert len(dark) > 300 and min(y for _x, y in dark) > 60, "jméno je pod plným černým pruhem"
        red = [1 for x in range(0, pix.width, 2) for y in range(0, pix.height, 2) if pix.pixel(x, y)[0] > 200 and sum(pix.pixel(x, y)[1:]) < 160]
        assert not red, "značka se nevytiskne jako červený kříž přes čitelné jméno"
        assert d[1].get_pixmap(dpi=100).color_topusage()[0] > 0.9


def test_page_that_comes_back_is_still_marked(app, win, tab, tmp_path, monkeypatch):
    """Označená strana se smaže, dokument uloží a strana se krokem zpět vrátí: značka na ní je a platí."""
    monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: True)
    v = tab.vdoc
    v.delete([0, 1])
    assert v.marked() == (0, 0) and ops.save_copy(win, str(tmp_path / "bez.pdf"))
    v = win.tab().vdoc
    v.undo()
    assert v.page_count == 3 and v.marked() == (2, 0)
    v.save_as(str(tmp_path / "ven.pdf"), [0, 1])
    assert "Dvorek" not in everything(str(tmp_path / "ven.pdf"))


def test_marks_from_older_rescue_file_still_apply(tmp_path):
    """Záchranný otisk z 0.19.1 a starší má vlastní značky ještě beze jména, v popisu má jen jejich počet."""
    path = str(tmp_path / "a.pdf")
    with pymupdf.open() as d:
        d.new_page().insert_text((72, 104), NAME, fontsize=18)
        d.save(path)
    v = VDoc.open(path)
    annots.redact_mark(v, 0, [SPOT])
    doc = v.sources[0].doc
    doc.xref_set_key(doc.page_annot_xrefs(0)[0][0], "NM", "(fitz-A0)")
    v.redact_theirs = True
    session = recovery.Session(str(tmp_path))
    session.snapshot("a", v, 0.0)()
    back, note = recovery.load(os.path.join(session.folder, "a"))
    assert note["zacerneni"] == 1 and back.marked() == (0, 1) and back.redact_pending == 1
    back.save_as(str(tmp_path / "ven.pdf"))
    assert "Dvorek" not in everything(str(tmp_path / "ven.pdf"))


def test_open_file_is_never_built_when_nothing_is_marked(app, tab, monkeypatch):
    """Bez značek jde tisk a export rovnou z otevřeného dokumentu, nic se kvůli tomu nesestavuje."""
    v = tab.vdoc
    v.undo()
    assert v.marked() == (0, 0)
    monkeypatch.setattr(VDoc, "build", lambda *a, **k: pytest.fail("zbytečné sestavení"))
    with v.outgoing() as shown:
        assert shown is v


def test_every_way_out_is_named_here():
    """Kdo přidá do okna další export strany, najde ho tady: vykreslit nebo číst stranu k odeslání se smí jen přes VDoc.outgoing."""
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "pdfboy")
    using = set()
    for folder, _dirs, names in os.walk(root):
        for n in names:
            if n.endswith(".py"):
                with open(os.path.join(folder, n), encoding="utf-8") as f:
                    if ".outgoing()" in f.read():
                        using.add(n)
    assert using == {"tools.py", "printing.py", "view_input.py"}
