"""Kontrola právě zapsaného PDF, ještě než vystřídá původní soubor (D-068)."""
from __future__ import annotations

import os
import time

import pymupdf

INK_PAGES = 5            # kolik stran se po uložení porovná obrazem (první, poslední a něco mezi)
INK_SECONDS = 1.5        # déle porovnávání netrvá, u obřích skenů se zkontroluje méně stran


def ink(doc: pymupdf.Document, rows: list[int] | None = None) -> dict[int, float]:
    """Kolik „inkoustu“ je na vzorku stran: {strana: průměrná tmavost 0–255}. Slouží k poznání, že se při ukládání
    neztratil obsah stran (Acrobat uměl uložit prázdné strany)."""
    n = doc.page_count
    if rows is None:
        rows = sorted({0, n - 1, *(round(k * (n - 1) / (INK_PAGES - 1)) for k in range(INK_PAGES))}) if n else []
    out: dict[int, float] = {}
    end = time.perf_counter() + INK_SECONDS
    for i in rows:
        page = doc[i]
        k = 150 / max(page.rect.width, page.rect.height, 1)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(k, k), colorspace=pymupdf.csGRAY, alpha=False)
        data = pix.samples
        out[i] = 255 - sum(data) / max(1, len(data))
        if time.perf_counter() > end:
            break
    return out


def _reopen(path: str) -> pymupdf.Document:
    """Otevře zapsaný soubor. Výjimka z PyMuPDF drží soubor otevřený, dokud žije, a Windows otevřený soubor nesmažou (vedle
    originálu by zbyl dočasný soubor), proto se zahodí a vyhodí se vlastní."""
    try:
        return pymupdf.open(path, filetype="pdf")
    except Exception as e:                                         # noqa: BLE001 – ať je chyba jakákoli, soubor není v pořádku
        why = str(e).replace(path, os.path.basename(path))
    raise OSError(f"zapsaný soubor nejde znovu otevřít ({why})")


def verify_saved(path: str, pages: int, password: str | None, before: dict[int, float]) -> None:
    """Zkontroluje právě zapsaný soubor (ještě dočasný): jde otevřít, má všechny strany a na vzorku stran stejný obsah.
    Když něco nesedí, vyhodí výjimku a původní soubor se nevymění."""
    with _reopen(path) as doc:
        if doc.needs_pass and not (password and doc.authenticate(password)):
            raise OSError("uložený soubor nejde otevřít zadaným heslem")
        if doc.page_count != pages:
            raise OSError(f"uložený soubor má jiný počet stran: {doc.page_count} místo {pages}")
        for i, now in ink(doc, list(before)).items():
            if before[i] > 0.05 and now < before[i] * 0.6:
                raise OSError(f"na straně {i + 1} uloženého souboru chybí část obsahu")
