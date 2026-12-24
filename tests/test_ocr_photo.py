"""Fotky dokumentů (D-040): obrázek vložený pootočený, list přesahující záběr, narovnání a textová vrstva na místě.
Jen vymyšlené fotky z tests/ocr_cases.py (skutečné fotky do repa nepatří)."""
import os
import sys

import numpy as np
import pytest

from pdfboy.core import ocr, ocr_out, ocr_photo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.slow
needs_data = pytest.mark.skipif(not ocr.languages(), reason="chybí ocr/tessdata (python packaging/get_tessdata.py)")


def _case(damage, kind="laboratorní", font="patkové"):
    import ocr_cases
    for _name, k, f, d, truth, doc in ocr_cases.cases():
        if k.startswith(kind) and f == font and d.startswith(damage):
            return truth, doc
    raise KeyError(damage)


def test_cut_edge_becomes_parallel_to_the_opposite_one():
    q = np.array([[100, 0], [500, 0], [520, 600], [80, 590]], np.float32)       # horní hrana leží na okraji záběru
    fixed = ocr_photo.fix_cut_edges(q, 640, 640)
    top = fixed[1] - fixed[0]
    bottom = fixed[2] - fixed[3]
    assert abs(top[1] / top[0] - bottom[1] / bottom[0]) < 1e-3                  # rovnoběžná s dolní
    assert ocr_photo.fix_cut_edges(np.array([[0, 0], [640, 0], [640, 639], [0, 639]], np.float32), 640, 640) is None


def test_placed_photo_is_taken_with_its_rotation_and_the_hidden_corner_is_found():
    _truth, doc = _case("foto vložené")
    canvas = ocr_photo.page_canvas(doc[0])
    assert canvas is not None                                                   # Acrobat: obrázek na výšku otočený maticí
    img, dpi, to_page = canvas
    pix = doc[0].get_pixmap(dpi=40)
    small = np.asarray(img.convert("RGB").resize((pix.width, pix.height)))
    a = small.astype(float).ravel()
    b = np.frombuffer(pix.samples, np.uint8).astype(float)[: a.size]
    assert np.corrcoef(a, b)[0, 1] > 0.9                                         # stejný obraz jako vykreslená stránka
    assert ocr_photo.looks_like_photo(img)
    q = ocr_photo.find_sheet(img)
    assert q is not None and q[0][1] < -0.02 * img.height                       # levý horní roh leží nad záběrem
    x, y = to_page(img.width, img.height)
    assert abs(x - doc[0].rect.x1) < 1 and abs(y - doc[0].rect.y1) < 1


def test_scans_from_scanners_are_not_photos():
    _truth, doc = _case("čistý sken")
    pix = doc[0].get_pixmap(dpi=40)
    from PIL import Image
    assert not ocr_photo.looks_like_photo(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    assert ocr_photo.page_canvas(doc[0]) is None                               # obyčejně vložený sken: dosavadní cesta


@needs_data
def test_desk_photo_is_straightened_read_and_layer_lands_on_the_word(tmp_path):
    truth, doc = _case("foto na stole", kind="vyúčtování")
    res = ocr.recognize_page(doc[0])
    assert res.unwarp is not None and any("narovnán" in n for n in res.notes)
    text = " ".join(w.text for w in res.words)
    assert sum(t in text for t in ("Celkem", "1 250,00", "20260931", "Odběratel")) >= 2, text[:300]
    page = doc[0]
    ocr_out.add_layer(page, res)
    word = next(w for w in res.words if w.text.startswith("Celkem"))
    hit = page.search_for("Celkem")
    assert hit, "text vrstvy se nedá najít"
    x0, y0, x1, y1 = ocr_out.word_rect(res, word)
    assert any(abs(r.x0 - x0) < 6 and abs(r.y0 - y0) < 6 for r in hit), (hit, (x0, y0, x1, y1))


@needs_data
def test_without_opencv_the_builtin_ocr_still_reads(tmp_path, monkeypatch):
    """Sestavení bez OpenCV a numpy (PDFBOY_BEZ_OPENCV): vestavěné nouzové OCR čte sken dál a fotku bere jako sken –
    list nehledá a nerovná, nespadne a nic z OpenCV nenačte. Přesné čtení fotek dělá OCR-boy (rozhodnutí 1a)."""
    import subprocess
    import sys
    truth, doc = _case("foto na stole", kind="vyúčtování")
    photo = str(tmp_path / "foto.pdf")
    doc.save(photo)
    code = ("import sys, json, pymupdf\n"
            "from pdfboy.core import ocr\n"
            "assert not ocr.has_cv()\n"
            "res = ocr.recognize_page(pymupdf.open(sys.argv[1])[0])\n"
            "print(json.dumps({'narovnano': res.unwarp is not None, 'poznamky': res.notes, 'slov': len(res.words),\n"
            "                  'nacteno': sorted(m for m in sys.modules if m in ('cv2', 'numpy'))}))\n")
    env = dict(os.environ, PDFBOY_BEZ_OPENCV="1", PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "src"))
    r = subprocess.run([sys.executable, "-c", code, photo], env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=300)
    assert r.returncode == 0, r.stderr[-800:]
    import json
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["nacteno"] == [] and not out["narovnano"] and not any("narovnán" in n for n in out["poznamky"])
    monkeypatch.setenv("PDFBOY_BEZ_OPENCV", "1")
    assert not ocr.has_cv() and ocr._erase_fillers(None) == 0     # pomlčkové výplně se bez OpenCV nemažou
    monkeypatch.delenv("PDFBOY_BEZ_OPENCV")
    assert ocr.has_cv()                                            # vývojové prostředí OpenCV má (requirements.txt)
