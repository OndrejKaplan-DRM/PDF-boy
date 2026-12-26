"""Začernění na skenu nesmí soubor nafouknout, smazat nic vedle pruhu ani tam nechat stopu slova (D-139). MuPDF po vymazání kousku
zapíše celý obrázek bez ztrát; do 0.20.0 tak pět naskenovaných stran s jedním začerněným slovem narostlo z 5 na 26 MB."""
import io
import math

import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageDraw, JpegImagePlugin

from pdfboy.core import annots
from pdfboy.core.vdoc import VDoc

W, H = 1240, 877                                                   # list A5 na šířku, 150 bodů na palec
SIZE = (595, 421)
BAR = pymupdf.Rect(100, 100, 220, 130)                             # pruh na straně
DOTS = pymupdf.Rect(BAR * pymupdf.Matrix(W / SIZE[0], H / SIZE[1]))
SAVE = {"jpeg": dict(format="JPEG", quality=78), "jpx": dict(format="JPEG2000", quality_mode="rates", quality_layers=[30]),
        "fax": dict(format="PNG"), "png": dict(format="PNG")}


def _tight() -> pymupdf.Rect:
    """Pruh přesně podle písmen kteréhokoli ze dvou zkušebních slov, jak ho dělá začernění podle textu z OCR."""
    d = ImageDraw.Draw(Image.new("L", (W, H)))
    boxes = [d.textbbox((DOTS.x0 + 40, DOTS.y0 + 18), word, font_size=24) for word in ("Pihovaty", "Zlatny")]
    return (pymupdf.Rect(boxes[0]) | pymupdf.Rect(boxes[1])) * pymupdf.Matrix(SIZE[0] / W, SIZE[1] / H)


def _sheet(mode="RGB", word="Pihovaty", seed=1) -> Image.Image:
    """Nahnědlý papír se zrnem, řádky textu a barevným razítkem; pod budoucím pruhem je slovo."""
    grain = np.random.default_rng(seed).normal(0, 4, (H, W, 1))
    im = Image.fromarray(np.clip(np.array([236, 230, 214]) + grain, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    letters = np.random.default_rng(7).choice(list("aceimnorstuvz   "), (12, 60))      # opakovaný řádek by se zabalil líp než skutečný text
    for n, row in enumerate(letters):
        d.text((90, 60 + 62 * n), "".join(row), fill=(30, 30, 40), font_size=26)
    d.ellipse((800, 560, 1060, 760), outline=(190, 30, 60), width=7)
    d.rectangle(DOTS, fill=(236, 230, 214))                        # kolem slova je volno: vedle pruhu z něj není nic ani v původním JPEG
    d.text((DOTS.x0 + 40, DOTS.y0 + 18), word, fill=(20, 20, 30), font_size=24)
    return im.convert(mode) if mode != "1" else im.convert("L").point(lambda v: 255 * (v > 128)).convert("1")


def _file(path, pictures: list, pages=((0,),)) -> str:
    """PDF, na jehož stranách jsou obrázky (kind, Image) podle čísel; týž obrázek na víc stranách je v souboru jednou."""
    d, known = pymupdf.open(), {}
    for page_pictures in pages:
        page = d.new_page(width=SIZE[0], height=SIZE[1])
        for k, n in enumerate(page_pictures):
            box = pymupdf.Rect(0, 0, *SIZE) + (0, k * SIZE[1], 0, k * SIZE[1])
            if n in known:
                page.insert_image(box, xref=known[n])
            else:
                out = io.BytesIO()
                pictures[n][1].save(out, **SAVE[pictures[n][0]])
                known[n] = page.insert_image(box, stream=out.getvalue())
                if pictures[n][0] == "fax":
                    _fax(d, known[n])
        page.set_mediabox((0, 0, SIZE[0], SIZE[1] * len(page_pictures)))
    d.save(path, garbage=3, deflate=True)
    return str(path)


def _fax(doc, x):
    """Takhle zapisují černobílé strany skenery a datové schránky; PyMuPDF je vložit neumí."""
    mu, bits = pymupdf.mupdf, doc.xref_stream(x)
    doc.update_stream(x, mu.fz_compress_ccitt_fax_g4(mu.python_buffer_data(bits), W, H, (W + 7) // 8).fz_buffer_extract_copy(), compress=False)
    doc.xref_set_key(x, "Filter", "/CCITTFaxDecode")
    doc.xref_set_key(x, "DecodeParms", f"<</K -1/Columns {W}/Rows {H}>>")


def _redacted(path, bars: dict) -> pymupdf.Document:
    v = VDoc.open(str(path))
    annots.redact_many(v, bars)
    v.save_as(str(path) + ".cerne.pdf")
    return pymupdf.open(str(path) + ".cerne.pdf")


def _dots(doc, x) -> np.ndarray:
    pix = pymupdf.Pixmap(doc, x)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, -1).astype(int)


def _how(doc, x) -> str:
    return doc.xref_get_key(x, "Filter")[1]


def _outside(a, b) -> float:
    """Průměrný rozdíl mimo pruh."""
    keep = np.ones(a.shape[:2], bool)
    x0, y0, x1, y1 = (DOTS + (-2, -2, 2, 2)).irect
    keep[y0:y1, x0:x1] = False
    return float(np.abs(a - b)[keep].mean())


@pytest.mark.parametrize("kind, mode, how, grows, change", (
    ("jpeg", "RGB", "/DCTDecode", 1.1, 0.5), ("jpeg", "L", "/DCTDecode", 1.1, 0.2), ("jpeg", "CMYK", "/DCTDecode", 4.0, 1.5),
    ("jpx", "RGB", "/DCTDecode", 4.0, 2.0), ("fax", "1", "/CCITTFaxDecode", 1.2, 0.0), ("png", "RGB", "/FlateDecode", 1.5, 0.0)))
def test_scan_stays_as_small_as_it_was(tmp_path, kind, mode, how, grows, change):
    before = pymupdf.open(_file(tmp_path / "sken.pdf", [(kind, _sheet(mode))]))
    after = _redacted(tmp_path / "sken.pdf", {0: [BAR]})
    (old,), (new,) = ([im[0] for im in d[0].get_images()] for d in (before, after))
    assert _how(after, new) == how
    assert len(after.xref_stream_raw(new)) < grows * len(before.xref_stream_raw(old))
    a, b = _dots(before, old), _dots(after, new)
    assert a.shape == b.shape and _outside(a, b) <= change
    x0, y0, x1, y1 = (DOTS + (3, 3, -3, -3)).irect
    ink = [np.abs(im[y0:y1, x0:x1] - np.median(im[:40, 400:], axis=(0, 1))).max() for im in (a, b)]
    assert ink[0] > 150 and ink[1] < 60                            # slovo tam bylo a není; vymazané místo je bílé nebo jako papír


@pytest.mark.parametrize("bar", (BAR, _tight()), ids=("volny", "tesny"))
@pytest.mark.parametrize("kind, mode", (("jpeg", "RGB"), ("jpeg", "L"), ("jpeg", "CMYK"), ("fax", "1")))
def test_nothing_of_the_word_is_left(tmp_path, kind, mode, bar):
    """Dva skeny, které se liší jen slovem pod pruhem, jsou po začernění bajt za bajtem stejné. JPEG nechává kolem písmen šum, u těsného
    pruhu i vedle něj; do 0.20.0 v něm zůstával a šlo podle něj poznat, které z několika jmen tam bylo."""
    seen = set()
    for n, word in enumerate(("Pihovaty", "Zlatny")):
        _file(tmp_path / f"{n}.pdf", [(kind, _sheet(mode, word))])
        after = _redacted(tmp_path / f"{n}.pdf", {0: [bar]})
        seen.add(after.xref_stream_raw(after[0].get_images()[0][0]))
    assert len(seen) == 1


def test_letters_next_to_the_bar_stay(tmp_path):
    """Vyhlazuje se jen papír: razítko a řádek, kterých se pruh skoro dotýká, zůstanou."""
    before = pymupdf.open(_file(tmp_path / "sken.pdf", [("jpeg", _sheet())]))
    dots = pymupdf.Rect(860, 640, 1000, 755)                       # uvnitř razítka, dole až na jeho čáru
    after = _redacted(tmp_path / "sken.pdf", {0: [dots * pymupdf.Matrix(SIZE[0] / W, SIZE[1] / H)]})
    a, b = (_dots(d, d[0].get_images()[0][0]) for d in (before, after))
    near = np.zeros(a.shape[:2], bool)
    near[600:790, 820:1040] = True
    near[639:756, 859:1001] = False
    ink = near & (np.abs(a - (236, 230, 214)).max(axis=2) > 60)
    assert ink.sum() > 1000 and np.abs(a - b)[ink].mean() < 6      # čtverec se zapsal znovu, okem je to stejné


@pytest.mark.parametrize("turn", (0.4, -1.5, 4))
@pytest.mark.parametrize("kind, mode", (("jpeg", "RGB"), ("fax", "1"), ("png", "L")))
def test_tilted_scan_loses_only_what_the_bar_covers(tmp_path, kind, mode, turn):
    """Acrobat narovná křivý sken tím, že ho na stranu položí pootočeně. MuPDF pak mazal obdélník opsaný kolem pruhu a pod dlouhým
    pruhem bez náhrady zmizel i kus sousedních řádků."""
    d = pymupdf.open(_file(tmp_path / "rovny.pdf", [(kind, _sheet(mode))]))
    page, a = d[0], math.radians(turn)
    x = page.get_contents()[0]
    d.update_stream(x, b"q %f %f %f %f 0 0 cm\n" % (math.cos(a), math.sin(a), -math.sin(a), math.cos(a)) + d.xref_stream(x) + b"\nQ")
    d.save(tmp_path / "krivy.pdf")
    bar = pymupdf.Rect(40, 200, 560, 214)
    after = _redacted(tmp_path / "krivy.pdf", {0: [bar]})
    a, b = (np.frombuffer(p.samples, np.uint8).reshape(p.height, p.width).astype(int)
            for p in (doc[0].get_pixmap(dpi=144, colorspace=pymupdf.csGRAY) for doc in (d, after)))
    x0, y0, x1, y1 = ((bar + (-1, -1, 1, 1)) * 2).irect
    a[y0:y1, x0:x1] = b[y0:y1, x0:x1] = 255
    assert (a < 110).sum() > 5000 and ((a < 110) & (b > 180)).sum() < 40      # hrany písmen se při novém zápisu nepatrně pohnou
    x = after[0].get_images()[0][0]
    _box, m = after[0].get_image_rects(x, transform=True)[0]
    left, top = np.meshgrid((np.arange(W) + 0.5) / W, (np.arange(H) + 0.5) / H)
    across, down = left * m.a + top * m.c + m.e, left * m.b + top * m.d + m.f
    under = (across > bar.x0) & (across < bar.x1) & (down > bar.y0) & (down < bar.y1)
    assert under.sum() > 10000 and _dots(after, x)[under].min() > 180


def test_picture_shared_by_two_pages(tmp_path):
    """Hlavička na všech stranách: začernění na jedné se druhé nedotkne a její obrázek zůstane, jak byl."""
    before = pymupdf.open(_file(tmp_path / "sken.pdf", [("jpeg", _sheet())], pages=((0,), (0,))))
    after = _redacted(tmp_path / "sken.pdf", {0: [BAR]})
    first, second = (after[n].get_images()[0][0] for n in (0, 1))
    assert first != second and _how(after, first) == "/DCTDecode"
    assert after.xref_stream_raw(second) == before.xref_stream_raw(before[0].get_images()[0][0])


@pytest.mark.parametrize("hit, how", ((0, "/DCTDecode"), (1, "/FlateDecode")))
def test_neighbour_of_the_same_size_does_not_decide(tmp_path, hit, how):
    """Na straně je JPEG a stejně velký obrázek bez ztrát: každý si drží svůj zápis."""
    pictures = [("jpeg", _sheet(seed=1)), ("png", _sheet(seed=2))]
    before = pymupdf.open(_file(tmp_path / "dva.pdf", pictures, pages=((0, 1),)))
    page = before[0]
    spot = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()][hit]
    was = {im[0] for im in page.get_images()}
    after = _redacted(tmp_path / "dva.pdf", {0: [BAR + (spot.x0, spot.y0, spot.x0, spot.y0)]})
    looks = {_how(after, im[0]) for im in after[0].get_images()}
    assert len(was) == 2 and looks == {"/DCTDecode", "/FlateDecode"}
    size = {_how(after, im[0]): len(after.xref_stream_raw(im[0])) for im in after[0].get_images()}
    assert size["/DCTDecode"] < 0.5 * size["/FlateDecode"]


def test_picture_inside_a_nested_page(tmp_path):
    src = pymupdf.open(_file(tmp_path / "vnitrni.pdf", [("jpeg", _sheet())]))
    d = pymupdf.open()
    d.new_page(width=SIZE[0], height=SIZE[1]).show_pdf_page(pymupdf.Rect(0, 0, *SIZE), src, 0)
    d.save(tmp_path / "obal.pdf")
    after = _redacted(tmp_path / "obal.pdf", {0: [BAR]})
    assert [_how(after, im[0]) for im in after[0].get_images(full=True)] == ["/DCTDecode"]
    assert (tmp_path / "obal.pdf.cerne.pdf").stat().st_size < 1.2 * (tmp_path / "obal.pdf").stat().st_size


def test_see_through_picture_keeps_its_mask(tmp_path):
    clear = _sheet().convert("RGBA")
    clear.putalpha(Image.linear_gradient("L").resize((W, H)))
    d = pymupdf.open()
    page = d.new_page(width=SIZE[0], height=SIZE[1])
    photo, mask = io.BytesIO(), io.BytesIO()
    clear.convert("RGB").save(photo, **SAVE["jpeg"])
    clear.getchannel("A").save(mask, "PNG")
    page.insert_image(page.rect, stream=photo.getvalue(), mask=mask.getvalue())
    d.save(tmp_path / "pruhledny.pdf")
    old = page.get_pixmap()
    after = _redacted(tmp_path / "pruhledny.pdf", {0: [BAR]})
    new, x = after[0].get_pixmap(), after[0].get_images()[0][0]
    assert _how(after, x) == "/DCTDecode" and after.xref_get_key(x, "SMask")[0] == "xref"
    a, b = (np.frombuffer(p.samples, np.uint8).reshape(p.height, p.width, 3).astype(int) for p in (old, new))
    x0, y0, x1, y1 = (BAR + (-2, -2, 2, 2)).irect
    a[y0:y1, x0:x1] = b[y0:y1, x0:x1] = 0
    assert np.abs(a - b).mean() < 1.5


def test_picture_pillow_cannot_write_stays_lossless(tmp_path, monkeypatch):
    _file(tmp_path / "sken.pdf", [("jpeg", _sheet())])

    def refuse(_im):
        raise ValueError("neznámé tabulky")
    monkeypatch.setattr(JpegImagePlugin, "get_sampling", refuse)
    after = _redacted(tmp_path / "sken.pdf", {0: [BAR]})
    assert _how(after, after[0].get_images()[0][0]) == "/FlateDecode"
