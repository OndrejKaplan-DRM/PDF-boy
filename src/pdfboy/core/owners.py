"""Každá poznámka patří jedné straně (D-108).

Vložené strany přinášejí poznámky bez údaje, ke které straně patří. Dvě stejná razítka na stejném místě jsou pak bajt po bajtu
shodná a úklid při uložení z nich udělá jeden objekt, na který ukazují obě strany. Posunout nebo začernit razítko na jedné straně by
potom změnilo i druhou. Proto při sestavení dostane každá poznámka číslo své strany (`mark`) a soubory, které už sdílené poznámky
mají (starší verze, jiné programy), se rozdělí před první úpravou strany (`part`)."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager

import pymupdf

from . import catalog, steady

mu = pymupdf.mupdf
get, number = mu.ll_pdf_dict_gets, mu.ll_pdf_to_num
LINKED = ("Popup", "Parent", "IRT")                                # okénko komentáře a odpověď patří ke kopii, ne k originálu
BLACK = "pdfboy-cerna"                                             # jméno vlastní značky začernění; podle něj se pozná od značky z jiného programu


def blacked(doc, pages) -> tuple[int, int]:
    """Kolik míst na stranách `pages` je označených k začernění: (tady, v jiném programu)."""
    names = [name or "" for i in pages for _x, kind, name in doc.page_annot_xrefs(i) if kind == pymupdf.PDF_ANNOT_REDACT]
    own = sum(name.startswith(BLACK) for name in names)
    return own, len(names) - own


@contextmanager
def aside(page):
    """Schová značky začernění, které na straně čekají, a vrátí jejich obdélníky; s nimi i odkazy. Každé apply_redactions totiž
    provede všechny značky, které najde, a při opravě textu se obrázky nemažou: ze značky přes podpis zbyla černá plocha a pod ní
    v souboru celý podpis (D-126). Odkaz nad mazaným textem zahodí, i když se text jen posouvá (D-131)."""
    bars = [pymupdf.Rect(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
    items = get(_page(page.parent, _pdf(page.parent), page.number), "Annots")
    waiting = []
    for n in range(mu.ll_pdf_array_len(items) if items else 0):
        o = mu.ll_pdf_array_get(items, n)
        if (kind := mu.ll_pdf_to_name(get(o, "Subtype"))) in ("Redact", "Link"):
            waiting.append((o, kind))
    for o, _kind in waiting:
        mu.ll_pdf_dict_puts(o, "Subtype", mu.ll_pdf_new_name("Square"))
    try:
        yield bars
    finally:
        for o, kind in waiting:
            mu.ll_pdf_dict_puts(o, "Subtype", mu.ll_pdf_new_name(kind))


def _pdf(doc):
    return pymupdf._as_pdf_document(doc).m_internal


def _page(doc, pdf, index: int):
    return mu.ll_pdf_new_indirect(pdf, doc.page_xref(index), 0)


def _notes(page) -> tuple[list[int], int]:
    """Čísla poznámek strany a číslo samotného seznamu (0 = je přímo ve straně). Poznámka zapsaná přímo v seznamu a odkaz na
    poznámku, která v souboru chybí, mají 0."""
    items = get(page, "Annots")
    if not mu.ll_pdf_is_array(items):
        return [], 0
    each = [mu.ll_pdf_array_get(items, n) for n in range(mu.ll_pdf_array_len(items))]
    return [number(o) if mu.ll_pdf_is_dict(o) else 0 for o in each], number(items)


def settle(doc) -> int:
    """Poznámky a pole zapsané přímo v seznamu strany dostanou vlastní objekt; odkazy ne, těm se nic nedokresluje. Volá se hned po
    otevření. Poznámku bez uloženého vzhledu si MuPDF při zobrazení dokreslí a číslo dočasného obrázku si k ní zapíše; u poznámky bez
    vlastního objektu tam zůstane i při uložení, a pod tím číslem pak bývá něco úplně jiného (D-115). PyMuPDF navíc takové poznámky
    neukazuje, takže nebyly ani v panelu Komentáře. Vrací, kolik jich bylo."""
    pdf, moved = _pdf(doc), 0
    for i in range(doc.page_count):
        items = get(mu.ll_pdf_lookup_page_obj(pdf, i), "Annots")
        for n in range(mu.ll_pdf_array_len(items) if items else 0):
            o = mu.ll_pdf_array_get(items, n)
            if number(o) or not mu.ll_pdf_is_dict(o) or mu.ll_pdf_to_name(get(o, "Subtype")) == "Link":
                continue
            if not moved and steady.load_all(doc):                 # první změna; soubor se právě složil znovu, seznam je jiný
                return settle(doc)
            own = mu.ll_pdf_add_object(pdf, o)
            mu.ll_pdf_array_put(items, n, own)
            mu.ll_pdf_drop_obj(own)
            moved += 1
    return moved


def _split(pdf, page, shared: set[int]) -> int:
    """Strana dostane vlastní seznam a vlastní kopie poznámek ze `shared`. Vrací, kolik kopií vzniklo."""
    notes, _own = _notes(page)
    items = mu.ll_pdf_deep_copy_obj(mu.ll_pdf_resolve_indirect(get(page, "Annots")))
    new: dict = {}
    for n, x in enumerate(notes):
        old = mu.ll_pdf_array_get(items, n)
        if x not in shared or mu.ll_pdf_to_name(get(old, "Subtype")) == "Widget":
            continue
        if x not in new:
            body = mu.ll_pdf_deep_copy_obj(mu.ll_pdf_resolve_indirect(old))
            mu.ll_pdf_dict_puts(body, "P", page)
            mu.ll_pdf_dict_dels(body, "StructParent")
            new[x] = mu.ll_pdf_add_object(pdf, body)
            mu.ll_pdf_drop_obj(body)
        mu.ll_pdf_array_put(items, n, new[x])
    for note in new.values():
        for key in LINKED:
            to = new.get(number(get(note, key)))
            if to:
                mu.ll_pdf_dict_puts(note, key, to)
    mu.ll_pdf_dict_puts(page, "Annots", items)
    for o in (items, *new.values()):
        mu.ll_pdf_drop_obj(o)
    return len(new)


def mark(doc) -> int:
    """Sestavený dokument: každé poznámce zapsat její stranu a společné rozdělit. Vrací, kolik kopií vzniklo."""
    pdf, parted = _pdf(doc), 0
    seen: set[int] = set()
    for i in range(doc.page_count):
        page = _page(doc, pdf, i)
        notes, _own = _notes(page)
        if seen.intersection(notes):
            parted += _split(pdf, page, seen)
        items, here = get(page, "Annots"), number(page)
        for n, x in enumerate(notes):
            if x and x not in seen and number(get(mu.ll_pdf_array_get(items, n), "P")) != here:
                mu.ll_pdf_dict_puts(mu.ll_pdf_array_get(items, n), "P", page)
        seen.update(x for x in notes if x)
        mu.ll_pdf_drop_obj(page)
    return parted


def _look(doc, xref: int) -> int:
    kind, val = doc.xref_get_key(xref, "AP/N")
    return int(val.split()[0]) if kind == "xref" else 0


def _own_look(doc, xref: int, look: int) -> None:
    """Poznámka dostane vlastní kopii vzhledu: při posunu nebo změně velikosti se přepisuje na místě."""
    new = doc.get_new_xref()
    doc.update_object(new, doc.xref_object(look, compressed=1, ascii=1))
    catalog.unset(doc, new, "Filter", "DecodeParms")               # obsah se zapisuje rozbalený
    doc.update_stream(new, doc.xref_stream(look) or b"", new=1, compress=1)
    doc.xref_set_key(xref, "AP/N", f"{new} 0 R")


def part(source, index: int) -> None:
    """Před první úpravou: poznámky společné více stranám rozdělit. Upravovaná strana si nechá původní (okno už zná jejich čísla),
    kopie dostanou ostatní. Vzhled poznámky společný s jinou dostane vlastní až strana, která se upravuje."""
    doc, have = source.doc, source.__dict__.get("_owned")
    pdf = _pdf(doc)
    if have is None:
        pages = {i: _page(doc, pdf, i) for i in range(doc.page_count)}
        lists = Counter(own for _n, own in map(_notes, pages.values()) if own)
        seen: set[int] = set()
        for i in sorted(pages, key=lambda n: n != index):
            notes, own = _notes(pages[i])
            if lists[own] > 1 or seen.intersection(notes):
                _split(pdf, pages[i], seen)
            seen.update(x for x in notes if x)
        every = {x for page in pages.values() for x in _notes(page)[0] if x}      # i s kopiemi, ty mají vzhled společný s původní
        for page in pages.values():
            mu.ll_pdf_drop_obj(page)
        looks = Counter(_look(doc, x) for x in every)
        have = source._owned = ({x for x, n in looks.items() if x and n > 1}, set())
    shared, done = have
    if shared and index not in done:
        done.add(index)
        page = _page(doc, pdf, index)
        for x in _notes(page)[0]:
            if x and (look := _look(doc, x)) in shared:
                _own_look(doc, x, look)
        mu.ll_pdf_drop_obj(page)
