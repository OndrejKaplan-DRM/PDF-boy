"""Obrázky v souboru zapsané co nejúsporněji, aniž by se na nich něco změnilo (D-139).

MuPDF po začernění zapíše celý obrázek bez ztrát: barevný sken jedné strany naroste z 1 MB na 5 MB. Tady se zapíše znovu tak, jak byl
zapsaný předtím. JPEG dostane stejné tabulky, jaké měl, a zbytek obrázku se proto změní v průměru o desetinu odstínu z 255; černobílý
sken zůstane do bodu stejný. Vymazané místo je v tu chvíli už prázdné, do nového zápisu se z něj nic nedostane. Obrázek, který byl
uložený bez ztrát, bez ztrát zůstane.

JPEG skládá obrázek ze čtverců. Čtverec, kterým vede okraj pruhu, nese slabý šum ze začerněných písmen i v bodech vedle pruhu a kdo by
vybíral z několika jmen, mohl by podle něj poznat to pravé. Papír v těch čtvercích se proto vyhladí na barvu okolí."""
from __future__ import annotations

import io
import zlib

import pymupdf

from . import catalog

PHOTO, FAX = {"/DCTDecode", "/JPXDecode"}, {"/CCITTFaxDecode", "/JBIG2Decode"}
MODES = {1: "L", 3: "RGB", 4: "CMYK"}
INVERTED = bytes(range(255, -1, -1))
GRAIN, NOISE = 12, 45                                              # o kolik (z 255) kolísá papír a jak silný bývá šum kolem písmen
TILE = 64                                                          # po kolika bodech se zjišťuje barva papíru


def pictures(page) -> dict[int, tuple[int, int]]:
    """Obrázky strany i jejích vnořených částí: číslo objektu → (šířka, výška)."""
    return {im[0]: im[2:4] for im in page.get_images(full=True)}


def pack(page, before: dict[int, tuple[int, int]], bars: list) -> None:
    """Obrázky, které od `before` přibyly po začernění pruhů `bars`, zapíše tak úsporně, jak byly zapsané ty, které nahradily."""
    doc, now, places = page.parent, pictures(page), None
    for new in sorted(now.keys() - before.keys()):
        same = [x for x, size in before.items() if size == now[new]]
        same = [x for x in same if x not in now] or same           # napřed ty, které ze strany zmizely
        kinds = {_written(doc, x) for x in same}
        if kinds and kinds <= PHOTO:
            places = places or _places(page, bars)
            _as_photo(doc, new, now[new], same, places.get(now[new], []))
        elif kinds and kinds <= FAX:
            as_fax(doc, new)


def _written(doc, x: int) -> str:
    """Čím je obrázek zapsaný; z několika obalů po sobě platí poslední."""
    return "/" + doc.xref_get_key(x, "Filter")[1].strip("[] ").rpartition("/")[2]


def _places(page, bars: list) -> dict[tuple[int, int], list]:
    """Velikost obrázku → kde pruhy vymazaly obrázky téhle velikosti na jednotlivých místech strany (obdélníky v bodech obrázku)."""
    out: dict[tuple[int, int], list] = {}
    for im in page.get_image_info():
        size, turn, box = (im["width"], im["height"]), pymupdf.Matrix(im["transform"]), pymupdf.Rect(im["bbox"])
        hit = [pymupdf.Rect(r) for r in bars if box.intersects(r)]
        if hit and abs(turn.a * turn.d - turn.b * turn.c) > 1e-6:
            into = ~turn * pymupdf.Matrix(*size)
            out.setdefault(size, []).append([(r * into).normalize().irect & pymupdf.IRect(0, 0, *size) for r in hit])
    return out


def _as_photo(doc, x: int, size: tuple[int, int], same: list[int], places: list) -> None:
    from PIL import Image, JpegImagePlugin
    raw = doc.xref_stream(x)
    mode = MODES.get(len(raw) / (size[0] * size[1]))
    if mode is None or doc.xref_get_key(x, "BitsPerComponent")[1] != "8":
        return
    old, gone = _origin(doc, raw, size, same, places)
    how, step, noise = {"quality": 90, "subsampling": 0}, 16, NOISE      # JPEG 2000 tabulky nemá
    try:
        if _written(doc, old) == "/DCTDecode":
            with Image.open(io.BytesIO(doc.extract_image(old)["image"])) as first:
                how = {"qtables": first.quantization, "subsampling": JpegImagePlugin.get_sampling(first)}
                step = 8 if mode == "L" or how["subsampling"] == 0 else 16
                noise = min(70, max(NOISE, GRAIN + sum(first.quantization[0]) / 64))      # hrubší zápis = silnější šum
        if gone is not None:
            raw = _smooth_edges(raw, size, gone, step, noise)
        if mode == "CMYK":                                         # Pillow ho zapisuje obráceně a úsporou barev by rozmazal i černou
            raw, how["subsampling"] = raw.translate(INVERTED), 0
        out = io.BytesIO()
        Image.frombytes(mode, size, raw).save(out, "JPEG", optimize=True, **how)
    except (OSError, ValueError):                                  # JPEG, se kterým si Pillow neporadí: zůstane bez ztrát
        return
    if out.tell() < 1.5 * len(doc.xref_stream_raw(old)) or out.tell() < len(zlib.compress(raw, 1)):
        doc.update_stream(x, out.getvalue(), compress=False)
        catalog.unset(doc, x, "DecodeParms")
        doc.xref_set_key(x, "Filter", "/DCTDecode")


def _origin(doc, raw: bytes, size: tuple[int, int], same: list[int], places: list) -> tuple:
    """(obrázek z `same`, který je teď zapsaný jako `raw`; které body jsou vymazané). Pozná se podle toho, že se body změnily jen uvnitř
    některého z míst `places`. Když takový není, nevědělo by se, co je vymazané, a místo bodů vrátí None."""
    import numpy as np
    w, h = size
    now = np.frombuffer(raw, np.uint8).reshape(h, w, -1)
    for old in same if places else ():
        was = np.frombuffer(pymupdf.Pixmap(doc, old).samples, np.uint8)
        if was.size != now.size:
            continue
        changed = was.reshape(now.shape) != now
        for spots in places:
            box = np.zeros((h, w), bool)
            for x0, y0, x1, y1 in spots:
                box[y0:y1, x0:x1] = True
            if np.count_nonzero(changed[box]) == np.count_nonzero(changed):
                box[box] = (now[box] == (0 if now.shape[2] == 4 else 255)).all(axis=1)      # z pootočeného je vymazaná jen část
                return old, box
    return same[0], None


def _smooth_edges(raw: bytes, size: tuple[int, int], gone, step: int, noise: float) -> bytes:
    """Ve čtvercích, kterými vede okraj vymazaného místa `gone`, nahradí papír i vymazanou část barvou papíru z okolí. Co se od papíru
    liší víc než o `noise` (sousední písmena, čára), zůstane; kde pozadí není jednolité (fotka), se nezmění nic. O ničem se nesmí
    rozhodovat podle toho, co na vymazaném místě bylo, jinak by stopu zanechala sama úprava."""
    import numpy as np
    w, h = size
    now, edge = np.frombuffer(raw, np.uint8).reshape(h, w, -1), np.zeros((h, w), bool)
    starts = [np.arange(0, n, step) for n in size]
    some, whole = (f.reduceat(f.reduceat(gone, starts[1], axis=0), starts[0], axis=1) for f in (np.logical_or, np.logical_and))
    for y, x in np.argwhere(some & ~whole) * step:
        edge[max(0, y - 2):y + step + 2, max(0, x - 2):x + step + 2] = True      # barva se roztírá i o bod přes hranu čtverce
    out, free = now.copy(), ~(gone | edge)
    for y, x in np.ndindex(-(-h // TILE), -(-w // TILE)):
        tile = np.s_[y * TILE:(y + 1) * TILE, x * TILE:(x + 1) * TILE]
        if edge[tile].any() and (paper := _paper(now, free, y * TILE, x * TILE)) is not None:
            out[tile][edge[tile] & (gone[tile] | (np.abs(now[tile] - paper).max(axis=2) <= noise))] = paper
    return out.tobytes()


def _paper(now, free, y: int, x: int):
    """Barva papíru kolem dlaždice podle bodů `free`; None, když tam jednolitý papír není."""
    import numpy as np
    for far in (40, 160, 640):
        near = tuple(slice(max(0, at - far), at + TILE + far, far // 40) for at in (y, x))
        around = now[near][free[near]]
        if len(around) >= 200:
            paper = np.median(around, axis=0)
            return paper if (np.abs(around - paper).max(axis=1) <= GRAIN).mean() >= 0.5 else None
    return None


def as_fax(doc, x: int) -> bool:
    """Černobílý obrázek uložený obecnou kompresí přebalí do faxové (CCITT G4), když vyjde menší. Body zůstanou stejné."""
    mu = pymupdf.mupdf
    have = {key: doc.xref_get_key(x, key) for key in ("BitsPerComponent", "ImageMask", "Filter", "DecodeParms", "Width", "Height")}
    if have["BitsPerComponent"][1] != "1" and have["ImageMask"][1] != "true":
        return False
    if have["Filter"][1] not in ("/FlateDecode", "[/FlateDecode]", "null") or have["Width"][0] != "int" or have["Height"][0] != "int":
        return False
    w, h = int(have["Width"][1]), int(have["Height"][1])
    row, raw = (w + 7) // 8, doc.xref_stream_raw(x)
    bits = doc.xref_stream(x) or b""
    if w < 64 or h < 1 or len(bits) != row * h:                    # víc barev na bod nebo poškozená data
        return False
    fax = mu.fz_compress_ccitt_fax_g4(mu.python_buffer_data(bits), w, h, row).fz_buffer_extract_copy()
    if len(fax) >= len(raw if have["Filter"][0] != "null" else zlib.compress(raw)):
        return False
    doc.update_stream(x, fax, compress=False)
    doc.xref_set_key(x, "Filter", "/CCITTFaxDecode")
    doc.xref_set_key(x, "DecodeParms", f"<</K -1/Columns {w}/Rows {h}>>")
    if _same_bits(doc.xref_stream(x), bits, w):
        return True
    doc.update_stream(x, raw, compress=False)                      # raději větší soubor než jiný obrázek
    for key in ("Filter", "DecodeParms"):
        if have[key][0] != "null":
            doc.xref_set_key(x, key, have[key][1])
        else:                                                      # zapsané „null“ jiné programy neunesou
            catalog.unset(doc, x, key)
    return False


def _same_bits(a: bytes | None, b: bytes, w: int) -> bool:
    """Stejné body? Výplň za koncem řádku se nepočítá."""
    if a == b or not a or len(a) != len(b) or w % 8 == 0:
        return a == b
    row, mask = (w + 7) // 8, 0xFF << (8 - w % 8) & 0xFF
    return all(a[k:k + row - 1] == b[k:k + row - 1] and (a[k + row - 1] ^ b[k + row - 1]) & mask == 0 for k in range(0, len(b), row))
