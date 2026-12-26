"""Odstavec, který opravou naroste, posune text pod sebou níž, jako to dělá Word (D-143). Rozpracováno pro 0.22.0."""
import pymupdf
import pytest

from pdfboy.core import retype
from pdfboy.core.vdoc import VDoc

S = "font-family:serif;font-size:12px;margin:0 0 9px 0;"
TERMS = ("Kupující se zavazuje zaplatit prodávajícímu kupní cenu nejpozději do deseti dnů ode dne podpisu této smlouvy, a to bezhotovostním "
         "převodem na účet uvedený v záhlaví. V případě prodlení s úhradou je kupující povinen zaplatit smluvní pokutu.")
NEXT = "Smlouva nabývá účinnosti dnem podpisu oběma stranami a uzavírá se na dobu neurčitou s výpovědní lhůtou tří měsíců."
LONGER = "prodávajícímu i jeho právním nástupcům, dědicům a všem osobám, které na něj vykonávají práva z této smlouvy"
PAGE = (f'<p style="{S}">{TERMS}</p><h2 style="font-size:15px;margin:6px 0"><u>Čl. 4 Závěrečná ustanovení</u></h2>'
        f'<p style="{S}text-align:justify">{NEXT}</p>')


def _make(path, html, high=560) -> VDoc:
    """Text přímo v obsahu strany, jak ho píše Word (insert_htmlbox by ho zabalil do vnořeného obsahu)."""
    out, story, more = pymupdf.DocumentWriter(str(path)), pymupdf.Story(html), 1
    while more:
        dev = out.begin_page(pymupdf.Rect(0, 0, 410, high))
        more, _ = story.place(pymupdf.Rect(40, 60, 370, high - 20))
        story.draw(dev)
        out.end_page()
    out.close()
    return VDoc.open(str(path))


def _at(page) -> dict:
    """Účaří prvního výskytu slova."""
    out: dict = {}
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", ()):
            for word in "".join(s["text"] for s in ln["spans"]).split():
                out.setdefault(word, ln["spans"][0]["origin"][1])
    return out


def _grow(v) -> dict:
    page = v.load(0)
    found = retype.text_at(v, 0, [pymupdf.Rect(next(w for w in page.get_text("words") if w[4] == "prodávajícímu")[:4])], True)
    return retype.replace_text(v, found, found["text"].replace("prodávajícímu", LONGER, 1))


def test_text_below_moves_by_whole_lines(tmp_path):
    v = _make(tmp_path / "a.pdf", PAGE)
    before, look = _at(v.load(0)), v.load(0).get_pixmap(dpi=100).samples
    lines = [d["rect"].y0 for d in v.load(0).get_drawings()]
    res = _grow(v)
    after = _at(v.load(0))
    step = before["nejpozději"] - before["Kupující"]
    assert res["zmena"] and "posunul" in res["pozn"] and "menší" not in res["pozn"]
    for word in ("Závěrečná", "účinnosti", "neurčitou"):
        assert after[word] - before[word] == pytest.approx(2 * step, abs=0.05)
    assert after["Kupující"] == before["Kupující"]
    assert [d["rect"].y0 for d in v.load(0).get_drawings()] == pytest.approx([y + 2 * step for y in lines], abs=0.05)     # podtržení nadpisu jde s ním
    v.undo()
    assert v.load(0).get_pixmap(dpi=100).samples == look


def test_page_without_room_stays_as_it_was(tmp_path):
    """Pod textem není místo: nic se neposune a oprava si poradí jako dřív (stáhne mezery, zmenší písmo, nebo odmítne)."""
    v = _make(tmp_path / "a.pdf", PAGE, high=226)
    before = _at(v.load(0))
    try:
        res = _grow(v)
    except ValueError:
        res = {"pozn": ""}
    assert "posunul" not in res["pozn"] and _at(v.load(0))["účinnosti"] == before["účinnosti"]
