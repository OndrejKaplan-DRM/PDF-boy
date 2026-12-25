"""Obrázky: všechno, co dialogy nabízejí, jde opravdu otevřít a stojí tak, jak je ukáže prohlížeč fotek."""
import base64

import pymupdf
import pytest
from PIL import Image, ImageDraw

from pdfboy.core import annots, thumbs
from pdfboy.core.source import image_to_pdf
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import mainwin, ops, sign_ui


@pytest.fixture()
def photo():
    """Obrázek na šířku s červeným obdélníkem vlevo nahoře."""
    im = Image.new("RGB", (600, 300), "white")
    ImageDraw.Draw(im).rectangle((20, 20, 200, 80), fill="red")
    return im


def red_at(page) -> tuple:
    """Kde na straně (0–1, 0–1) je střed červené."""
    pix = page.get_pixmap(dpi=48, alpha=False)
    spots = [(x, y) for y in range(0, pix.height, 4) for x in range(0, pix.width, 4) if pix.pixel(x, y)[0] > 200 > 80 > pix.pixel(x, y)[1]]
    return tuple(round(sum(v) / len(spots) / size, 1) for v, size in zip(zip(*spots), (pix.width, pix.height)))


def test_every_offered_image_type_opens(photo, tmp_path):
    offered = {e for f in (mainwin.OPEN_FILTER, ops.INSERT_FILTER, sign_ui.FILES) for e in f.replace(")", " ").split() if e.startswith("*.")}
    assert "*.webp" in offered
    for ext in sorted(e[2:] for e in offered if e[2:] not in ("pdf", "xps", "epub", "cbz") and e != "*.*"):
        path = str(tmp_path / f"obrazek.{ext}")
        photo.save(path)
        vd = VDoc.open(path)
        assert vd.page_count == 1 and red_at(vd.load(0)) == (0.2, 0.2), ext
        vd.close()
        with pymupdf.open(stream=base64.b64decode(thumbs.make(path, 200)["png"])) as d:
            assert red_at(d[0]) == (0.2, 0.2), ext


@pytest.mark.parametrize("how", [{"quality": 80}, {"lossless": True}])
def test_webp_downloaded_under_another_name(photo, tmp_path, how):
    path = str(tmp_path / "z_webu.jpg")
    photo.save(path, "WEBP", **how)
    assert red_at(image_to_pdf(path)[0]) == (0.2, 0.2)


def test_webp_keeps_transparency_and_a_photo_stays_small(tmp_path):
    clear = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
    ImageDraw.Draw(clear).rectangle((50, 25, 150, 75), fill=(255, 0, 0, 255))
    clear.save(tmp_path / "pruhledny.webp", quality=80)
    page = image_to_pdf(str(tmp_path / "pruhledny.webp"))[0]
    assert page.get_images()[0][1] and page.get_pixmap(alpha=False).pixel(2, 2) == (255, 255, 255)           # má masku průhlednosti
    noise = Image.effect_noise((900, 900), 60).convert("RGB")
    noise.save(tmp_path / "fotka.webp", quality=80)
    assert len(image_to_pdf(str(tmp_path / "fotka.webp")).tobytes()) < 0.6 * 900 * 900 * 3


@pytest.mark.parametrize("ext", ["jpg", "png", "tif", "webp"])
@pytest.mark.parametrize("turn, where", [(3, (0.8, 0.8)), (6, (0.8, 0.2)), (8, (0.2, 0.8))])
def test_image_stands_as_the_camera_noted(photo, tmp_path, ext, turn, where):
    path = str(tmp_path / f"natoceny.{ext}")
    exif = Image.Exif()
    exif[0x0112] = turn
    photo.save(path, **({"tiffinfo": {0x0112: turn}} if ext == "tif" else {"exif": exif}))
    page = image_to_pdf(path)[0]
    assert (page.rect.width > page.rect.height) == (turn == 3) and red_at(page) == where
    sheet = image_to_pdf(path, fit_a4=True)[0]
    assert (sheet.rect.width > sheet.rect.height) == (turn == 3)
    x, y = red_at(sheet)
    assert (x > 0.5, y > 0.5) == (where[0] > 0.5, where[1] > 0.5)


def test_each_page_of_a_tiff_has_its_own_turn(photo, tmp_path):
    from PIL import TiffImagePlugin
    path = str(tmp_path / "fax.tif")
    frames = []
    for turn in (1, 6, 1):
        im = photo.copy()
        im.encoderinfo = {"tiffinfo": TiffImagePlugin.ImageFileDirectory_v2()}
        im.encoderinfo["tiffinfo"][0x0112] = turn
        frames.append(im)
    photo.save(path, save_all=True, append_images=frames[1:])
    d = image_to_pdf(path)
    assert [p.rotation for p in d] == [0, 90, 0]


def test_broken_image_says_so(tmp_path):
    path = tmp_path / "vadny.webp"
    path.write_bytes(b"RIFF\x10\x00\x00\x00WEBPVP8 nesmysl")
    with pytest.raises(pymupdf.FileDataError):
        image_to_pdf(str(path))
    assert thumbs.make(str(path), 100) == {"stav": "chyba"}


def test_signature_from_webp(pdfs, photo, tmp_path):
    photo.save(tmp_path / "podpis.webp", lossless=True)
    vd = VDoc.open(pdfs["text"])
    annots.image(vd, 0, pymupdf.Rect(100, 100, 300, 200), str(tmp_path / "podpis.webp"))
    x, y = red_at(vd.load(0))
    assert 0 < x < 0.5 and 0 < y < 0.3
    annots.image(vd, 0, pymupdf.Rect(100, 300, 300, 400), str(tmp_path / "podpis.webp"), clear=True)
    vd.close()
