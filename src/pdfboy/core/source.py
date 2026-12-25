"""Jeden zdrojový soubor dokumentu: co o něm víme, co je heslo a jak se z obrázku stane PDF."""
from __future__ import annotations

import io
import os

import pymupdf

IMAGE_EXT = {"png", "jpg", "jpeg", "bmp", "gif", "tif", "tiff", "webp", "jp2", "jpx", "pnm", "pgm", "ppm", "pbm"}
OTHER_EXT = {"xps", "oxps", "epub", "cbz", "fb2", "mobi", "svg", "txt"}
A4 = (595.276, 841.89)
TURNS = {3: 180, 6: 90, 8: 270}     # natočení zapsané v obrázku (EXIF) → o kolik stupňů ho otočit, aby stál
COPY = "kopie"                      # druh zdroje: zdvojené strany téhož dokumentu, ne jiný soubor


class NeedsPassword(Exception):
    """Soubor je zaheslovaný a heslo nebylo zadáno."""


class WrongPassword(Exception):
    """Zadané heslo neplatí."""


class Source:
    """Jeden otevřený zdrojový soubor (vždy jako PDF; obrázky a jiné formáty se převedou)."""

    def __init__(self, path: str, doc: pymupdf.Document, *, data: bytes | None = None,
                 password: str | None = None, kind: str = "pdf", lost: int | None = None):
        self.path = path
        self.doc = doc
        self.data = data            # původní bajty, u poškozeného souboru srovnané (None = otevřeno z disku, soubor je zamčený)
        self.password = password
        self.kind = kind            # "pdf" | "image" | COPY | jiný původní formát
        self.encrypted = is_encrypted(doc)
        self.lost = lost            # kolik stran v poškozeném souboru chybí (0 = jen srovnaný seznam stran, None = byl v pořádku)
        self.modified = False       # změněn obsah zdroje (poznámky, oprava textu…), ne jen pořadí stránek
        self.pinned = kind == COPY  # může mít odkazy, které vedou na strany jiných zdrojů (core/links.py)
        self.hard = 0               # úpravy, které neumí krok zpět (jen starší cesty); roste s každou
        self.ver = 0                # roste s každou změnou obsahu (zneplatní vykreslené dlaždice)
        try:
            st = os.stat(path)
            self.size, self.mtime = st.st_size, st.st_mtime
        except OSError:
            self.size, self.mtime = (len(data) if data else 0), 0.0

    @property
    def damaged(self) -> bool:
        return self.doc.is_repaired or self.lost is not None

    @property
    def synthetic(self) -> bool:
        return self.kind != "pdf"

    def again(self) -> pymupdf.Document:
        """Tentýž soubor otevřený znovu a odemčený, beze změn, které v něm od otevření vznikly."""
        doc = pymupdf.open(stream=self.data, filetype="pdf") if self.data is not None else pymupdf.open(self.path)
        if doc.needs_pass:
            doc.authenticate(self.password or "")
        return doc

    def unchanged(self) -> bool:
        """Je na disku ještě ten soubor, který je načtený? (Po uložení nebo po zásahu jiného programu už ne.)"""
        try:
            return os.stat(self.path).st_mtime == self.mtime
        except OSError:
            return False


def is_encrypted(doc: pymupdf.Document) -> bool:
    """Dokument je šifrovaný (i když už je odemčený heslem).
    POZOR: po authenticate() se nesmí volat doc.needs_pass – MuPDF při něm zkusí prázdné heslo,
    zahodí platný klíč a uložení s PDF_ENCRYPT_KEEP pak vyrobí nečitelný soubor."""
    try:
        return bool(doc.is_encrypted or (doc.metadata or {}).get("encryption"))
    except Exception:
        return False


def file_ext(path: str) -> str:
    return os.path.splitext(path)[1].lower().lstrip(".")


def known_to_mupdf(path: str) -> bytes:
    """Obrázek, který MuPDF neumí (WebP, i když se jmenuje .jpg), jako JPEG nebo PNG; z pohyblivého první snímek."""
    from PIL import Image, ImageOps                                # až teď, start programu je nepotřebuje
    with open(path, "rb") as f:
        photo = b"VP8 " in f.read(4096)                            # ztrátový WebP: jako PNG by fotka zabrala desítky MB
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        clear = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        im = im.convert("RGBA" if clear else "RGB")
    if clear and im.getchannel("A").getextrema()[0] == 255:
        im, clear = im.convert("RGB"), False
    out = io.BytesIO()
    if photo and not clear:
        im.save(out, "JPEG", quality=95, subsampling=0)
    else:
        im.save(out, "PNG", compress_level=3)
    return out.getvalue()


def _turns(path: str) -> list[int]:
    """Natočení jednotlivých snímků PNG a TIFF; u JPEG ho MuPDF použije samo, u těchhle ne."""
    if file_ext(path) not in ("png", "tif", "tiff"):
        return []
    from PIL import Image
    try:
        with Image.open(path) as im:
            tags = getattr(im, "tag_v2", None)
            if tags is None:
                return [TURNS.get(im.getexif().get(0x0112), 0)]
            out = []
            for k in range(getattr(im, "n_frames", 1)):
                im.seek(k)
                out.append(TURNS.get(im.tag_v2.get(0x0112), 0))
            return out
    except (OSError, ValueError, SyntaxError):                     # MuPDF obrázek přečetl, jen se neví, jak má stát
        return []


def open_image(path: str) -> pymupdf.Document:
    """Obrázek jako PDF v paměti, snímek na stranu, otočený tak, jak ho ukáže prohlížeč fotek."""
    try:
        with pymupdf.open(path) as img:
            raw = pymupdf.open("pdf", img.convert_to_pdf())
    except Exception as e:
        try:
            data = known_to_mupdf(path)
        except Exception:                                          # nezná ho ani Pillow: platí, co řekl MuPDF
            raise e from None
        with pymupdf.open(stream=data) as img:
            return pymupdf.open("pdf", img.convert_to_pdf())
    for page, turn in zip(raw, _turns(path)):
        if turn:
            page.set_rotation(turn)
    return raw


def image_to_pdf(path: str, fit_a4: bool = False) -> pymupdf.Document:
    """Obrázek (i vícestránkový TIFF) → PDF v paměti. fit_a4: stránka A4, obrázek vepsaný s okrajem."""
    raw = open_image(path)
    if not fit_a4:
        return raw
    out = pymupdf.open()
    margin = 28.35  # 1 cm
    for pg in raw:
        w, h, turn = pg.rect.width, pg.rect.height, pg.rotation
        pg.set_rotation(0)                                         # PyMuPDF by velikost otočené strany počítal špatně
        pw, ph = (A4[1], A4[0]) if w > h else A4
        page = out.new_page(width=pw, height=ph)
        scale = min((pw - 2 * margin) / w, (ph - 2 * margin) / h)
        tw, th = w * scale, h * scale
        rect = pymupdf.Rect((pw - tw) / 2, (ph - th) / 2, (pw + tw) / 2, (ph + th) / 2)
        page.show_pdf_page(rect, raw, pg.number, rotate=-turn)
    raw.close()
    return out
