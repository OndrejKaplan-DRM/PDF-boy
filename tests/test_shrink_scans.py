"""Zmenšení souboru: černobílé skeny zůstanou čitelné, jejich body se přebalí beze ztráty a větší výsledek se neuloží."""
import io
import os

import pymupdf
import pytest
from PIL import Image

from pdfboy import cli
from pdfboy.core import tools
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import tools_ui

LINES = "\n".join(f"{k}. Objednatel uhradí částku {k * 7919} {k * 613 % 1000:03d},50 Kč do {k + 11} dnů od převzetí." for k in range(1, 40))


def scan(dpi: int, cut: int = 0) -> bytes:
    """Strana s černobílým, trochu křivým skenem (1 bit na bod) uloženým obecnou kompresí."""
    paper = pymupdf.open()
    page = paper.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 800), LINES, fontsize=9)
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples).rotate(0.4, Image.Resampling.BICUBIC, fillcolor=255)
    img = img.crop((0, 0, pix.width - cut, pix.height)).point(lambda v: 255 * (v > 150)).convert("1")
    raw = io.BytesIO()
    img.save(raw, "TIFF")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=raw.getvalue())
    return doc.tobytes(deflate=True)


def picture(data: bytes) -> tuple:
    doc = pymupdf.open("pdf", data)
    x = doc[0].get_images()[0][0]
    pix = pymupdf.Pixmap(doc, x)
    return (pix.width, pix.height), pix.samples, doc.xref_get_key(x, "Filter")[1]


def shrunk(data: bytes, preset: str) -> bytes:
    p = tools.SHRINK_PRESETS[preset]
    return tools.shrink_bytes(pymupdf.open("pdf", data), p["dpi"], p["quality"])


@pytest.mark.parametrize("preset", list(tools.SHRINK_PRESETS))
@pytest.mark.parametrize("cut", [0, 3])                             # šířka, která není násobkem osmi, má na konci řádku výplň
def test_black_and_white_scan_keeps_every_dot(preset, cut):
    data = scan(300, cut)
    after = shrunk(data, preset)
    size, dots, kind = picture(after)
    assert (size, dots) == picture(data)[:2]
    assert kind == "/CCITTFaxDecode" and len(after) < len(data) * 0.9


def test_only_finer_scans_are_reduced_and_not_below_300_dpi():
    data = scan(600)
    width = picture(data)[0][0]
    assert picture(shrunk(data, "bezztratove"))[0][0] == width
    for preset in ("tisk", "email", "obrazovka"):
        assert abs(picture(shrunk(data, preset))[0][0] - width / 2) <= 1


def test_target_size_goes_lower_only_when_nothing_else_helps():
    data = scan(300)
    make = lambda: pymupdf.open("pdf", data)                        # noqa: E731
    easy, step, fit = tools.shrink_to_target(make, len(data) - 1)
    assert fit and step == (None, None) and picture(easy)[1] == picture(data)[1]
    hard, step, fit = tools.shrink_to_target(make, 1000)
    assert not fit and step[0] < 96 and picture(hard)[0][0] < picture(data)[0][0]


@pytest.mark.parametrize("change", [{"Decode": "[1 0]"}, {"ImageMask": "true", "ColorSpace": "null"}, {"ColorSpace": "[/Indexed/DeviceRGB 1<ffff80203060>]"}])
def test_inverted_mask_and_two_colour_scans_look_the_same(change):
    doc = pymupdf.open("pdf", scan(300))
    x = doc[0].get_images()[0][0]
    for key, val in change.items():
        doc.xref_set_key(x, key, val)
    data = doc.tobytes()
    after = shrunk(data, "email")
    assert picture(after)[2] == "/CCITTFaxDecode"
    a, b = (pymupdf.open("pdf", d)[0].get_pixmap(dpi=100).samples for d in (data, after))
    assert a == b


def test_noise_that_would_grow_stays_as_it_was():
    doc = pymupdf.open()
    raw = io.BytesIO()
    Image.frombytes("1", (800, 800), os.urandom(80000)).save(raw, "TIFF")
    doc.new_page().insert_image(pymupdf.Rect(50, 50, 242, 242), stream=raw.getvalue())
    data = doc.tobytes(deflate=True)
    assert picture(shrunk(data, "bezztratove"))[1:] == picture(data)[1:]


TINY = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


def test_bigger_result_is_not_saved(win, tmp_path, capsys):
    folder = tmp_path / "smlouvy"
    folder.mkdir()
    path = str(folder / "malý.pdf")
    with open(path, "wb") as f:
        f.write(TINY)
    assert len(tools.shrink_bytes(VDoc.open(path).build(), None, None)) > len(TINY)
    win.open_path(path)
    out = str(folder / "zmenšený.pdf")
    assert tools_ui.shrink(win, "email", 0, out) is None
    assert not cli.main(["zmensit", path]) and "menší už nebude" in capsys.readouterr().out
    assert os.listdir(folder) == ["malý.pdf"] and open(path, "rb").read() == TINY
