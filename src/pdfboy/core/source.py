"""Jeden zdrojový soubor dokumentu: co o něm víme, co je heslo a jak se z obrázku stane PDF."""
from __future__ import annotations

import os

import pymupdf

IMAGE_EXT = {"png", "jpg", "jpeg", "bmp", "gif", "tif", "tiff", "webp", "jp2", "jpx", "pnm", "pgm", "ppm", "pbm"}
OTHER_EXT = {"xps", "oxps", "epub", "cbz", "fb2", "mobi", "svg", "txt"}
A4 = (595.276, 841.89)
COPY = "kopie"                      # druh zdroje: zdvojené strany téhož dokumentu, ne jiný soubor


class NeedsPassword(Exception):
    """Soubor je zaheslovaný a heslo nebylo zadáno."""


class WrongPassword(Exception):
    """Zadané heslo neplatí."""


class Source:
    """Jeden otevřený zdrojový soubor (vždy jako PDF; obrázky a jiné formáty se převedou)."""

    def __init__(self, path: str, doc: pymupdf.Document, *, data: bytes | None = None,
                 password: str | None = None, kind: str = "pdf"):
        self.path = path
        self.doc = doc
        self.data = data            # původní bajty (None = otevřeno z disku, soubor je zamčený)
        self.password = password
        self.kind = kind            # "pdf" | "image" | COPY | jiný původní formát
        self.encrypted = is_encrypted(doc)
        self.modified = False       # změněn obsah zdroje (poznámky, oprava textu…), ne jen pořadí stránek
        self.hard = 0               # úpravy, které neumí krok zpět (jen starší cesty); roste s každou
        self.ver = 0                # roste s každou změnou obsahu (zneplatní vykreslené dlaždice)
        try:
            st = os.stat(path)
            self.size, self.mtime = st.st_size, st.st_mtime
        except OSError:
            self.size, self.mtime = (len(data) if data else 0), 0.0

    @property
    def synthetic(self) -> bool:
        return self.kind != "pdf"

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


def image_to_pdf(path: str, fit_a4: bool = False) -> pymupdf.Document:
    """Obrázek (i vícestránkový TIFF) → PDF v paměti. fit_a4: stránka A4, obrázek vepsaný s okrajem."""
    img = pymupdf.open(path)
    try:
        raw = pymupdf.open("pdf", img.convert_to_pdf())
    finally:
        img.close()
    if not fit_a4:
        return raw
    out = pymupdf.open()
    margin = 28.35  # 1 cm
    for pg in raw:
        w, h = pg.rect.width, pg.rect.height
        pw, ph = (A4[1], A4[0]) if w > h else A4
        page = out.new_page(width=pw, height=ph)
        scale = min((pw - 2 * margin) / w, (ph - 2 * margin) / h)
        tw, th = w * scale, h * scale
        rect = pymupdf.Rect((pw - tw) / 2, (ph - th) / 2, (pw + tw) / 2, (ph + th) / 2)
        page.show_pdf_page(rect, raw, pg.number)
    raw.close()
    return out
