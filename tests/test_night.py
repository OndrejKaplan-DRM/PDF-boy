"""Tmavé čtení: papír ztmavne, písmo zesvětlá, odstíny zůstanou a fotky nejsou v negativu. Soubor ani výstupy se nemění."""
import io

import pymupdf
import pytest
import uihelp
from PIL import Image, ImageDraw

from pdfboy.core import night, tools
from pdfboy.ui.render import PAPER

PHOTO, SCAN, CHART = pymupdf.Rect(80, 120, 280, 270), pymupdf.Rect(0, 0, 595, 842), pymupdf.Rect(320, 120, 520, 270)
SKY = (70, 130, 200)


def png(im) -> bytes:
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def photo(size=(400, 300)) -> bytes:
    """Vymyšlená fotka: obloha a tráva se slunečním mrakem."""
    im = Image.new("RGB", size, SKY)
    d = ImageDraw.Draw(im)
    d.rectangle((0, size[1] * 2 // 3, *size), fill=(60, 120, 40))
    d.ellipse((size[0] // 10, 20, size[0] // 3, 80), fill=(250, 250, 250))
    return png(im)


def chart() -> bytes:
    im = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(im)
    for i, h in enumerate((80, 150, 220)):
        d.rectangle((60 + i * 100, 280 - h, 110 + i * 100, 280), fill=(200, 40, 40))
    return png(im)


def scan(shade=(214, 208, 190)) -> Image.Image:
    im = Image.new("RGB", (595, 842), shade)
    d = ImageDraw.Draw(im)
    for y in range(60, 800, 14):
        d.line((60, y, 520, y), fill=(40, 40, 45), width=5)
    return im


def make(path, *images, rot=0, text=True) -> str:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for rect, data in images:
        page.insert_image(rect, stream=data, keep_proportion=False)
    if text:
        page.insert_text((80, 80), "Smlouva o dílo", fontsize=20)
        page.insert_text((80, 330), "červeně zvýrazněná věta", fontsize=20, color=(1, 0, 0), fontname="hebo")
    page.set_rotation(rot)
    doc.save(str(path))
    doc.close()
    return str(path)


def found(path) -> list:
    with pymupdf.open(path) as doc:
        return [tuple(round(v) for v in r) for r in night.photos(doc[0], doc[0].get_displaylist())]


def test_only_the_photo_keeps_its_colours(tmp_path):
    f = make(tmp_path / "a.pdf", (PHOTO, photo()), (CHART, chart()))
    assert found(f) == [tuple(PHOTO)]                              # graf na bílém pozadí se obrátí jako papír


@pytest.mark.parametrize("shade", [(255, 255, 255), (214, 208, 190), (160, 158, 150)])
def test_a_scanned_page_is_paper_even_when_grey_or_yellow(tmp_path, shade):
    assert found(make(tmp_path / "s.pdf", (SCAN, png(scan(shade))), text=False)) == []


def test_a_scan_stored_in_strips_is_one_picture(tmp_path):
    im = scan()
    strips = [(pymupdf.Rect(0, y, 595, y + 60), png(im.crop((0, y, 595, y + 60)))) for y in range(0, 840, 60)]
    dark = Image.new("RGB", (595, 60), (30, 30, 30))               # pruh přes tmavou hlavičku tabulky
    strips[4] = (strips[4][0], png(dark))
    assert found(make(tmp_path / "p.pdf", *strips, text=False)) == []


def test_a_page_that_is_already_dark_stays(tmp_path):
    slide = Image.new("RGB", (595, 842), (20, 30, 60))
    assert found(make(tmp_path / "d.pdf", (SCAN, png(slide)))) == [(0, 0, 595, 842)]


def test_paper_ink_and_hue():
    doc = pymupdf.open()
    page = doc.new_page(width=80, height=20)
    for i, c in enumerate(((0, 0, 0), (1, 0, 0), (0, 0, 1), (1, 0.94, 0.4))):
        page.draw_rect(pymupdf.Rect(i * 20, 0, i * 20 + 10, 20), color=c, fill=c)
    pix = page.get_pixmap()
    im = Image.frombytes("RGB", (80, 20), night.turn(pix))
    paper, black, red, blue, marker = (im.getpixel((x, 10)) for x in (15, 5, 25, 45, 65))
    assert paper == (night.PAPER,) * 3 and black == (night.INK,) * 3
    assert red[0] > red[1] + 80 and blue[2] > blue[0] + 80         # červená zůstane červená, modrá modrá
    assert min(blue) > 120                                         # a modrý odkaz je na tmavém papíru čitelný
    assert marker[0] > night.PAPER + 40 > marker[2]                # žluté zvýraznění je vidět


def pixel(win, x, y):
    """Barva bodu strany (v bodech PDF zobrazené strany) z hotových dlaždic."""
    from pdfboy.ui.render import TILE
    view = win.tab().view
    ref = win.tab().vdoc.pages[0]
    src, s = win.tab().vdoc.sources[ref.src], view.scale()
    px, py = int(x * s), int(y * s)
    pm, ox, oy = win.renderer.tile(src, ref.index, ref.rot, s, px // TILE, py // TILE) or \
        win.renderer.render_tile(src, ref.index, ref.rot, s, px // TILE, py // TILE)
    c = pm.toImage().pixelColor(px - ox, py - oy)
    return c.red(), c.green(), c.blue()


@pytest.mark.parametrize("rot", [0, 90])
def test_window_shows_the_photo_as_it_is(app, win, tmp_path, rot):
    win.open_path(make(tmp_path / "a.pdf", (PHOTO, photo()), rot=rot))
    win.tab().view.set_zoom(2.6)                                   # víc dlaždic, fotka přes jejich hranici
    win.cmd.run("view.colors_dark")
    uihelp.settle(win, app)

    def at(x, y):
        return pixel(win, 842 - y, x) if rot == 90 else pixel(win, x, y)
    for x, y in ((90, 125), (180, 200), (275, 215)):
        assert all(abs(a - b) < 6 for a, b in zip(at(x, y), SKY)), (x, y)
    assert at(40, 40) == (night.PAPER,) * 3 == tuple(PAPER["dark"].to_bytes(3, "big"))
    win.cmd.run("page.rot_r")                                      # otočení ve pracovní kopii: fotka se otočí s ní
    uihelp.settle(win, app)
    ref, src = win.tab().vdoc.pages[0], win.tab().vdoc.sources[0]
    pix_photo = win.renderer.render_thumb(src, ref.index, ref.rot, 400).toImage()
    seen = [pix_photo.pixelColor(x, y) for x in range(0, pix_photo.width(), 4) for y in range(0, pix_photo.height(), 4)]
    assert sum(abs(c.red() - SKY[0]) < 8 and abs(c.blue() - SKY[2]) < 8 for c in seen) > 40


def test_the_same_command_switches_it_off_and_files_do_not_change(app, win, tmp_path):
    path = make(tmp_path / "a.pdf", (PHOTO, photo()))
    before = open(path, "rb").read()
    win.open_path(path)
    a, = tools.export_images(win.tab().vdoc, [0], str(tmp_path), "svetla", "png", 72)
    win.cmd.run("view.colors_dark")
    uihelp.settle(win, app)
    assert win.renderer.mode == "dark" == win.cfg.get("view.colors")
    b, = tools.export_images(win.tab().vdoc, [0], str(tmp_path), "tmava", "png", 72)
    assert open(a, "rb").read() == open(b, "rb").read() and not win.tab().vdoc.dirty
    win.cmd.run("view.colors_dark")
    assert win.renderer.mode == "normal" == win.cfg.get("view.colors")
    assert open(path, "rb").read() == before
