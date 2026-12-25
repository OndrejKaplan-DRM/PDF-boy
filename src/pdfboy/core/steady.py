"""Úpravy se v poškozeném souboru nesmí ztratit (D-124).

MuPDF čte objekty souboru, až když je potřebuje. Když narazí na vadný, složí si celý soubor znovu z původních bytů a zahodí všechno, co
se od otevření v paměti změnilo: poznámky, opravy textu i značky začernění. Všechny objekty potřebuje poprvé až zápis. Soubor proto
vypadal v pořádku, uložení ohlásilo úspěch a úpravy v něm nebyly. Před první změnou se tedy načte všechno: soubor se složí, dokud není
o co přijít, a podruhé už to MuPDF nezkouší. Zápis pro jistotu hlídá, jestli k tomu přece jen nedošlo, a pak skončí chybou."""
from __future__ import annotations

from contextlib import contextmanager

import pymupdf

mu = pymupdf.mupdf


class Reverted(OSError):
    """Soubor je poškozený tak, že by se v něm úpravy ztratily."""


def load_all(doc) -> bool:
    """Načte všechny objekty dokumentu, ve kterém ještě nic změněného není. Vrací, jestli se kvůli tomu teď složil znovu. Opakované
    volání nic nestojí; první zabere asi 2 ms na tisíc objektů."""
    if not doc.is_pdf or doc.is_repaired:
        return False
    top = doc.xref_length()
    try:
        mu.ll_pdf_check_document(pymupdf._as_pdf_document(doc).m_internal)
    except Exception as e:
        raise Reverted("Soubor je poškozený a nejde v něm nic změnit.") from e
    if not doc.is_repaired:
        return False
    while doc.xref_length() < top:                                 # na chybějící objekt může něco odkazovat, jeho číslo nesmí dostat nová poznámka
        doc.get_new_xref()
    return True


def _pages(doc) -> list[int]:
    return [doc.page_xref(i) for i in range(doc.page_count)]


def ready(doc) -> None:
    """Zavolat před první změnou dokumentu, který už je na obrazovce. Strany načtené dřív patří po složení ke starému souboru a změna
    v nich by se ztratila, proto se zahodí. Kdyby měl složený soubor jiné strany, než jaké člověk vidí, úprava neproběhne."""
    if doc.is_repaired:
        return
    before = _pages(doc)
    if load_all(doc):
        doc._reset_page_refs()
        if _pages(doc) != before:
            raise Reverted("Soubor je poškozený a po opravě by měl jiné strany, než jaké vidíš. Vyžádej si ho prosím znovu.")


@contextmanager
def watched(doc):
    """Co se v dokumentu uvnitř změní, to v něm i zůstane; jinak chyba."""
    was = doc.is_repaired
    yield
    if doc.is_repaired and not was:
        raise Reverted("Soubor je poškozený a úpravy se do něj nepodařilo zapsat.")


def tobytes(doc, **options) -> bytes:
    """Document.tobytes, po kterém je jisté, že v zápisu jsou i úpravy."""
    with watched(doc):
        return doc.tobytes(**options)


def save(doc, path: str, **options) -> None:
    """Document.save, po kterém je jisté, že v zápisu jsou i úpravy."""
    with watched(doc):
        doc.save(path, **options)
