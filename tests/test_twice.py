"""Druhá oprava téhož řádku a krok zpět: co po první opravě stojí v obsahu strany jinde, patří pořád ke stejnému řádku (D-132)."""
import pymupdf
import pytest

from pdfboy.core import retype
from pdfboy.core.vdoc import VDoc


def _open(d, path) -> VDoc:
    d.save(path)
    return VDoc.open(str(path))


def _line(v, word) -> dict:
    return retype.text_at(v, 0, [pymupdf.Rect(w[:4]) + (1, 3, -1, -3) for w in v.load(0).get_text("words") if w[4] == word][:1])


def _fix(v, word, old, new) -> dict:
    found = _line(v, word)
    assert old in found["text"]
    return retype.replace_text(v, found, found["text"].replace(old, new))


@pytest.mark.parametrize("divided", [True, False])
def test_neighbour_cell_is_not_taken_in(tmp_path, divided):
    """Po opravě stojí text buňky až za ostatním obsahem a sousední buňka je blízko. Rozhoduje čára mezi nimi."""
    d = pymupdf.open()
    p = d.new_page(width=400, height=200)
    end = 50 + pymupdf.get_text_length("Cena za kus", fontsize=11)
    p.insert_text((end + 5, 100), "1200 korun", fontsize=11)
    p.insert_text((50, 100), "Cena za kus", fontsize=11)           # druhá v obsahu: řádek z nich MuPDF sám nesloží
    if divided:
        p.draw_line((end + 2.5, 85), (end + 2.5, 108), width=0.5)
    v = _open(d, tmp_path / "a.pdf")
    whole = "Cena za kus" if divided else "Cena za kus 1200 korun"
    assert _line(v, "Cena")["text"] == whole
    _fix(v, "Cena", "kus", "ks")
    assert _line(v, "Cena")["text"] == whole.replace("kus", "ks")
    was = [w[:5] for w in v.load(0).get_text("words") if w[4] in ("1200", "korun")]
    _fix(v, "Cena", "Cena", "Sazba")
    assert ([w[:5] for w in v.load(0).get_text("words") if w[4] in ("1200", "korun")] == was) == divided


def _ink(page, box) -> tuple[float, float]:
    """(výška, šířka) toho, co je v rámečku opravdu nakreslené."""
    pix = page.get_pixmap(clip=pymupdf.Rect(box) + (-0.5, -3, 0.5, 3), dpi=288, colorspace=pymupdf.csGRAY)
    dark = [(x, y) for y in range(pix.height) for x in range(pix.width) if pix.pixel(x, y)[0] < 128]
    xs, ys = zip(*dark)
    return (max(ys) - min(ys)) / 4, (max(xs) - min(xs)) / 4


@pytest.mark.parametrize("narrow", [0.6, 0.8, 1.3])
def test_condensed_letters_keep_their_height(tmp_path, narrow):
    """U zúženého textu hlásí MuPDF menší velikost písma: po každé další opravě byla slova za opravou o kus nižší."""
    d = pymupdf.open()
    p = d.new_page(width=500, height=200)
    tw = pymupdf.TextWriter(p.rect)
    tw.append((50, 100), "Cena celkem 1000 korun bez DPH", font=pymupdf.Font("helv"), fontsize=12)
    tw.write_text(p, morph=(pymupdf.Point(50, 100), pymupdf.Matrix(narrow, 1)))
    v = _open(d, tmp_path / "uzke.pdf")

    def last() -> tuple[float, float]:
        page = v.load(0)
        return _ink(page, next(w[:4] for w in page.get_text("words") if w[4] == "DPH"))
    was = last()
    for old, new in (("1000", "12000"), ("12000", "125000"), ("celkem", "za celek"), ("125000", "99")):
        _fix(v, "Cena", old, new)
        now = last()
        assert abs(now[0] - was[0]) <= 0.5 and abs(now[1] - was[1]) <= 0.5
        assert _line(v, "Cena")["text"].endswith("korun bez DPH")


def _spoken_page(path) -> VDoc:
    """Odstavec se značkou, která drží jeho znění pro čtečky (tak ho zapisuje Word i InDesign)."""
    d = pymupdf.open()
    p = d.new_page(width=400, height=200)
    p.insert_text((50, 100), "Smlouva na dobu neurcitou", fontsize=11)
    x = p.get_contents()[0]
    d.update_stream(x, b"/P <</MCID 0>> BDC\n" + d.xref_stream(x) + b"\nEMC")
    root, tag = d.get_new_xref(), d.get_new_xref()
    d.update_object(tag, f"<</Type/StructElem/S/P/P {root} 0 R/Pg {p.xref} 0 R/K 0/ActualText(Smlouva na dobu neurcitou)/Lang(cs-CZ)>>")
    d.update_object(root, f"<</Type/StructTreeRoot/K[{tag} 0 R]/ParentTree<</Nums[0[{tag} 0 R]]>>/ParentTreeNextKey 1>>")
    d.xref_set_key(p.xref, "StructParents", "0")
    d.xref_set_key(d.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    d.xref_set_key(d.pdf_catalog(), "MarkInfo", "<</Marked true>>")
    return _open(d, path)


def _tags(v) -> list[str]:
    doc = v.main.doc
    return [doc.xref_object(x, compressed=1) for x in range(1, doc.xref_length()) if "/StructElem" in doc.xref_object(x, compressed=1)]


def test_step_back_returns_the_spoken_text(tmp_path):
    """Oprava textu starou větu ze značky odstraní (jinak by se dál kopírovala a předčítala) a krok zpět ji musí vrátit."""
    v = _spoken_page(tmp_path / "a.pdf")
    before, look = _tags(v), v.load(0).get_pixmap().samples
    assert "neurcitou" in before[0]
    _fix(v, "Smlouva", "neurcitou", "urcitou")
    assert "neurcitou" not in "".join(_tags(v))
    after = _tags(v)
    v.undo()
    assert _tags(v) == before and v.load(0).get_pixmap().samples == look
    v.redo()
    assert _tags(v) == after and "neurcitou" not in v.load(0).get_text()
