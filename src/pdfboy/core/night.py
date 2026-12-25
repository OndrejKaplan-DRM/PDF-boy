"""Tmavé čtení: tmavě šedý papír a světlé písmo, barvy zůstanou barvami (červená je pořád červená) a fotky se nemění.
Týká se jen obrazovky; soubor, tisk ani obrázky ze stran se nemění."""
from __future__ import annotations

import pymupdf

PAPER, INK = 0x1E, 0xDD           # ne černá a bílá: ostrý kontrast unavuje oči víc než tmavě šedá
SMALL = 260                       # delší strana zmenšeniny, na které se poznávají fotky
# Barva + bílá − 2 × její jas: šedá se jen obrátí a odstín zůstane. Podíl modré v jasu je vyšší, než ji vidí oko, aby byl modrý
# odkaz na tmavém papíru čitelný a žluté zvýraznění vidět (kontrast písma 4,7 a víc, změřeno na běžných barvách).
WEIGHTS = (0.30, 0.52, 0.18)
MATRIX = [v for c in range(3) for v in (*((INK - PAPER) / 255 * ((j == c) - 2 * WEIGHTS[j]) for j in range(3)), float(INK))]


def photos(page, dl) -> list[pymupdf.Rect]:
    """Co má zůstat v původních barvách, v bodech zobrazené strany: fotky a barevné obrázky; celá strana, je-li už sama tmavá
    (snímek prezentace). Sken, graf nebo tabulka vložené jako obrázek na bílém pozadí se obrátí jako ostatní papír."""
    from PIL import Image
    whole = pymupdf.Rect(page.rect)
    k = SMALL / max(whole.width, whole.height, 1)
    pix = dl.get_pixmap(matrix=pymupdf.Matrix(k, k), alpha=False)
    im = Image.frombuffer("RGB", (pix.width, pix.height), pix.samples, "raw", "RGB", pix.stride, 1)
    if _share(im, dark=True) > 0.55:
        return [whole]
    out = []
    for r in _pictures(page):
        r = (r * page.rotation_matrix).normalize() & whole
        box = (r * k).round() & pymupdf.IRect(0, 0, pix.width, pix.height)
        if r.is_empty or min(box.width, box.height) < 8:
            continue
        cut = im.crop(tuple(box))
        if _share(cut, scan=r.get_area() > 0.6 * whole.get_area()) < 0.5:
            out.append(r)
    return out


def _pictures(page) -> list[pymupdf.Rect]:
    """Obrázky na neotočené straně. Jeden obrázek bývá uložený po pruzích nebo dlaždicích, ty se spojí; jednobitové jsou
    vždy text nebo čárová kresba."""
    if not page.get_images():
        return []
    rects = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info() if i["bpc"] != 1]
    if len(rects) > 400:                                           # písmena jako obrázky, ne fotky
        return []
    joined = True
    while joined:
        joined = False
        rects.sort(key=lambda r: (r.y0, r.x0))
        for a in range(len(rects)):
            for b in range(a + 1, len(rects)):
                if _one(rects[a], rects[b]):
                    rects[a] |= rects.pop(b)
                    joined = True
                    break
            if joined:
                break
    return rects


def _one(a, b, tol: float = 1.5) -> bool:
    """Pruhy nebo dlaždice jednoho obrázku: stejně široké a hned pod sebou, nebo stejně vysoké a hned vedle sebe."""
    column = abs(a.x0 - b.x0) < tol and abs(a.x1 - b.x1) < tol and max(a.y0, b.y0) - min(a.y1, b.y1) < tol
    row = abs(a.y0 - b.y0) < tol and abs(a.y1 - b.y1) < tol and max(a.x0, b.x0) - min(a.x1, b.x1) < tol
    return column or row


def _share(im, dark: bool = False, scan: bool = False) -> float:
    """Jaká část obrázku je papír (téměř bílá; u skenu celé strany i našedlá nebo zažloutlá), nebo naopak tma."""
    from PIL import ImageChops
    r, g, b = im.split()
    hi = ImageChops.lighter(ImageChops.lighter(r, g), b)
    if dark:
        h = hi.histogram()
        return sum(h[:100]) / max(1, sum(h))
    lo = ImageChops.darker(ImageChops.darker(r, g), b)
    if not scan:
        h = lo.histogram()
        return sum(h[225:]) / max(1, sum(h))
    plain = ImageChops.subtract(hi, lo).point([255 if v <= 70 else 0 for v in range(256)])
    h = ImageChops.darker(hi, plain).histogram()                   # jas bodů bez výrazné barvy, ostatní 0
    return sum(h[120:]) / max(1, sum(h))


def turn(pix: pymupdf.Pixmap, keep=()) -> bytes:
    """Obrátí jas a nechá odstín: bílá → tmavě šedá, černá → světlá, sytá červená → světlejší červená. `keep` jsou obdélníky
    v bodech obrazu, které zůstanou, jak jsou. Vrací body RGB bez výplně řádků."""
    from PIL import Image
    im = Image.frombuffer("RGB", (pix.width, pix.height), pix.samples, "raw", "RGB", pix.stride, 1)
    if (0, 0, pix.width, pix.height) in keep:
        return im.tobytes()
    out = im.convert("RGB", MATRIX)
    for box in keep:
        out.paste(im.crop(box), box)
    return out.tobytes()
