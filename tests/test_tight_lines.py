"""Začernění v těsném řádkování: rámečky písma sahají do vedlejších řádků, ale zmizet a zakrýt se smějí jen vybraná písmena (D-141)."""
import numpy as np
import pymupdf
import pytest
from uihelp import settle

from pdfboy.core import annots, ink, search
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, edit_ui

SIZE = 11
ABOVE, SECRET, BELOW = "Pejsek gypsovou chodbou jde", "TAJNESLOVO", "Bdely kohout hledi do dalky"


def _sheet(leading: float, secret: bool = True, upright: bool = False) -> pymupdf.Document:
    """Tři řádky pod sebou, prostřední má uprostřed tajné slovo; `upright` = text běží zdola nahoru."""
    d = pymupdf.open()
    p = d.new_page(width=300, height=300)
    for k, text in enumerate((ABOVE, f"slovo {SECRET} dalsi", BELOW)):
        at = 150 + k * leading * SIZE
        for word, x in _places(text):
            if secret or word != SECRET:
                p.insert_text((at, 260 - x) if upright else (40 + x, at), word, fontsize=SIZE, rotate=90 if upright else 0)
    return d


def _places(text: str):
    x = 0.0
    for word in text.split():
        yield word, x
        x += pymupdf.get_text_length(word + " ", fontsize=SIZE)


def _gray(page) -> np.ndarray:
    pix = page.get_pixmap(dpi=288, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]


def _saved(v, path) -> pymupdf.Document:
    v.save_as(str(path))
    v.close()
    return pymupdf.open(path)


def _alone(now, rest) -> bool:
    """Pruh leží jen na místě, kde bez tajného slova nic není (čtvrt bodu na každém okraji je vyhlazování hran)."""
    bar = np.argwhere(np.abs(_gray(now).astype(int) - _gray(rest)) > 60)
    (y0, x0), (y1, x1) = bar.min(axis=0), bar.max(axis=0)
    return bool(len(bar)) and _gray(rest)[y0 + 1:y1, x0 + 1:x1].min() > 200


@pytest.mark.parametrize("turned", [0, 90, 180])
@pytest.mark.parametrize("upright", [False, True])
@pytest.mark.parametrize("leading", [1.0, 1.05, 1.5])
def test_bar_over_a_hit_leaves_the_neighbours_alone(tmp_path, leading, upright, turned):
    d = _sheet(leading, upright=upright)
    d[0].set_rotation(turned)
    d.save(tmp_path / "a.pdf")
    rest = _sheet(leading, secret=False, upright=upright)
    rest[0].set_rotation(turned)
    v = VDoc.open(str(tmp_path / "a.pdf"))
    hits = [r for h in search.find_on_page(v.load(0), SECRET, exact=True) for r in h]
    annots.redact_text(v, {0: hits})
    with _saved(v, tmp_path / "b.pdf") as out:
        assert sorted(out[0].get_text().split()) == sorted(rest[0].get_text().split())
        assert _alone(out[0], rest[0])


def test_drawn_bar_takes_only_letters_it_really_covers(tmp_path):
    """Pruh nakreslený myší sahá do prázdného místa pod účařím horního řádku. Do 0.20.0 z něj zmizela písmena, kterých se nedotkl."""
    _sheet(1.2).save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    word = next(pymupdf.Rect(w[:4]) for w in v.load(0).get_text("words") if w[4] == SECRET)
    annots.redact_mark(v, 0, [pymupdf.Rect(word.x0, 150 + 0.4, word.x1, 150 + 1.2 * SIZE + 2)])
    with _saved(v, tmp_path / "b.pdf") as out:
        words = out[0].get_text().split()
        assert SECRET not in "".join(words) and BELOW.split() == words[-5:]
        kept = "".join(words).replace(BELOW.replace(" ", ""), "")
        assert "chodbou" in kept or "chod" in kept                 # nad slovem stojí „gypsovou chodbou“: g, y, p sahají pod účaří


def test_letters_cut_by_the_bar_vanish_whole(tmp_path):
    """Pojistka z druhé strany: písmeno, ze kterého pruh zakryje kus, v souboru nezůstane."""
    _sheet(1.2).save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    word = next(pymupdf.Rect(w[:4]) for w in v.load(0).get_text("words") if w[4] == SECRET)
    annots.redact_mark(v, 0, [pymupdf.Rect(word.x0, 150 - 2.5, word.x1, 150 + 1.2 * SIZE + 2)])
    under = {c["c"] for ln in ink.lines(v.load(0)) for s in ln["spans"] for c in s["chars"]
             if abs(c["origin"][1] - 150) < 1 and word.x0 + 1 < c["origin"][0] < word.x1 - 6 and c["c"].strip()}
    with _saved(v, tmp_path / "b.pdf") as out:
        left = [c for ln in ink.lines(out[0]) for s in ln["spans"] for c in s["chars"] if abs(c["origin"][1] - 150) < 1]
        assert under and not [c["c"] for c in left if word.x0 + 1 < c["origin"][0] < word.x1 - 6 and c["c"].strip()]


def test_bar_over_a_scan_stays_as_tall_as_the_line(tmp_path):
    """Neviditelný text nemusí na obrázku přesně sedět: z užšího pruhu by koukaly kusy slova."""
    d = _sheet(1.0)
    pix = d[0].get_pixmap(dpi=150)
    scan = pymupdf.open()
    p = scan.new_page(width=300, height=300)
    p.insert_image(p.rect, pixmap=pix)
    for k, text in enumerate((ABOVE, f"slovo {SECRET} dalsi", BELOW)):
        p.insert_text((40, 150 + k * SIZE), text, fontsize=SIZE, render_mode=3)
    hits = [r for h in search.find_on_page(p, SECRET, exact=True) for r in h]
    assert ink.slim(p, hits) == hits
    flat = d[0]
    hits = [r for h in search.find_on_page(flat, SECRET, exact=True) for r in h]
    assert ink.slim(flat, hits)[0].height < hits[0].height - 2


@pytest.mark.parametrize("way", ["nálezy", "výběr"])
def test_window_marks_text_without_reaching_the_neighbours(win, app, tmp_path, way):
    d = _sheet(1.0)
    d.save(tmp_path / "a.pdf")
    win.open_path(str(tmp_path / "a.pdf"))
    settle(win, app)
    tab = win.tab()
    if way == "nálezy":
        tab.search.set(SECRET)
        edit_ui.redact_hits(win)
    else:
        k = next(k for k, w in enumerate(tab.view.words(0)) if w[4] == SECRET)
        tab.view.sel = ((0, k), (0, k))
        annot_ui.markup_selection(win, "redact")
    page = tab.vdoc.load(0)
    (bar,) = [pymupdf.Rect(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
    letters = [ch for ln in ink.lines(page, True) for s in ln["spans"] for ch in s["chars"] if ch["c"].strip()]
    under = {ch["c"] for ch in letters if pymupdf.Rect(ch["bbox"]).intersects(bar)}
    assert under == set(SECRET)
