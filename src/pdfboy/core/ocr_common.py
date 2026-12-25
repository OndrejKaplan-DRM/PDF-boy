"""Společné pro oba způsoby OCR (přes OCR-boy i nouzové vestavěné): meze semaforu, odstranění staré textové vrstvy,
uložení kopie a zápis textu a tabulek. Bez Pillow – cesta přes OCR-boy z vlastního OCR nic nenačítá."""
from __future__ import annotations

import csv
import io
import os

import pymupdf

from . import docinfo, owners, safeio, steady

GREEN_UNCERTAIN = 0.04           # nejvýš tolik nejistých slov pro zelenou
RED_UNCERTAIN = 0.15             # nad tolik nejistých slov je stránka červená
MARK = docinfo.OWN_MARK          # klíčové slovo v kopii po OCR: vrstva je naše (docinfo.own_layer)
GRADES = {"zelená": "text je spolehlivý ke čtení a hledání; čísla ověř namátkou",
          "žlutá": "zkontroluj označená místa, hlavně čísla",
          "červená": "na rozpoznaný text nespoléhej; důležité údaje opiš z obrazu"}


def strip_text(page: pymupdf.Page):
    """Odstraní ze stránky textovou vrstvu; obraz skenu, kresby a poznámky zůstanou."""
    with owners.aside(page):
        page.add_redact_annot((page.rect * page.derotation_matrix).normalize())      # značka je v souřadnicích neotočené strany
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)


def save_copy(doc: pymupdf.Document, out_pdf: str) -> str:
    """Uloží kopii s textovou vrstvou: značka v klíčových slovech, nové jméno (nic nepřepíše), atomicky."""
    meta = dict(doc.metadata or {})
    keys = (meta.get("keywords") or "").strip()
    if MARK not in keys:
        meta["keywords"] = (keys + "; " if keys else "") + MARK
    doc.set_metadata(meta)
    out_pdf = safeio.unique_path(out_pdf)
    # heslo se zachová (odstranit ho jde jen výslovně); po odemčení už `is_encrypted` neplatí, pozná se z metadat,
    # a `needs_pass` se po odemčení volat nesmí (MuPDF zahodí klíč)
    locked = bool(doc.is_encrypted or (doc.metadata or {}).get("encryption"))
    enc = pymupdf.PDF_ENCRYPT_KEEP if locked else pymupdf.PDF_ENCRYPT_NONE
    safeio.atomic_write(out_pdf, lambda tmp: steady.save(doc, tmp, garbage=3, deflate=True, encryption=enc))
    return out_pdf


def write_text(out_txt: str, text: str) -> str:
    out_txt = safeio.unique_path(out_txt)
    safeio.atomic_write_bytes(out_txt, text.encode("utf-8-sig"))
    return out_txt


def csv_body(table: list) -> str:
    """Středník jako oddělovač (český Excel)."""
    buf = io.StringIO()
    csv.writer(buf, delimiter=";", lineterminator="\r\n").writerows(table)
    return buf.getvalue()


def write_csv(folder: str, files: list[tuple[str, str]]) -> list[str]:
    """[(název souboru, obsah)] → zapsané cesty; jedna tabulka = jeden soubor, existující se nepřepíše."""
    out = []
    if files:
        os.makedirs(folder, exist_ok=True)
        for name, body in files:
            path = safeio.unique_path(os.path.join(folder, name))
            safeio.atomic_write_bytes(path, body.encode("utf-8-sig"))
            out.append(path)
    return out


_CV: bool | None = None


def has_cv() -> bool:
    """Jsou v této sestavě OpenCV a numpy? Bez nich vestavěné (nouzové) OCR čte dál, jen fotku bere jako sken –
    list na ní nehledá a nerovná – a nemaže pomlčkové výplně. Přesné čtení fotek dělá OCR-boy (rozhodnutí 1a).
    PDFBOY_BEZ_OPENCV=1 se chová, jako by chyběly (zkouška sestavení bez nich)."""
    global _CV
    if os.environ.get("PDFBOY_BEZ_OPENCV"):
        return False
    if _CV is None:
        import importlib.util
        _CV = all(importlib.util.find_spec(m) is not None for m in ("cv2", "numpy"))
    return _CV
