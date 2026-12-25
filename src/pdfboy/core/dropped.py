"""Vyřazené strany (smazané, vyměněné, nevytažené) nesmí v uloženém souboru zůstat ani skrytě (D-107).

MuPDF při skládání vyřadí stranu jen ze seznamu stran. Když na ni vede odkaz odjinud, úklid při ukládání ji v souboru nechá celou, i s
textem a poznámkami. Nejčastěji ji drží strom značek, který do PDF kvůli přístupnosti zapisuje Word: výtah jedné strany pak skrytě nesl
celý dokument. Dál ji drží navazující akce odkazu, akce strany, odpověď na poznámku nebo pole vloženého formuláře. Objekty vyřazených
stran a jejich poznámek se proto vyprázdní a ze stromu značek zmizí jejich prvky i s náhradním textem. Hledá se v celém souboru, takže
se uložením vyčistí i soubor, ze kterého strany mazala starší verze.

Pracuje se přímo s objekty MuPDF (`ll_`): velké dokumenty mají desetitisíce značek a rozdělení na strany to dělá pro každou část znovu.
Ukazatele z `ll_pdf_dict_gets` a `ll_pdf_array_get` jsou jen vypůjčené, platí do změny slovníku nebo seznamu, ze kterého jsou."""
from __future__ import annotations

import pymupdf

from . import catalog

mu = pymupdf.mupdf
get, number, name = mu.ll_pdf_dict_gets, mu.ll_pdf_to_num, mu.ll_pdf_to_name
SPOKEN = ("ActualText", "Alt", "E")                                # náhradní text značky: stejný obsah podruhé, pro předčítání
LIVE, EMPTY, GONE = 1, 0, -1                                       # co značka drží: obsah strany v dokumentu / nic / jen vyřazené strany


def _pdf(doc):
    return pymupdf._as_pdf_document(doc).m_internal


def _items(o) -> list:
    """Položky seznamu; samotná hodnota místo seznamu je seznam o jedné položce."""
    if mu.ll_pdf_is_array(o):
        return [mu.ll_pdf_array_get(o, n) for n in range(mu.ll_pdf_array_len(o))]
    return [o] if o else []


def listed(doc, nodes: bool = False) -> set[int]:
    """Objekty seznamu stran, i ty, které MuPDF v poškozeném souboru (chybný počet) mezi strany nepočítá. `nodes` = i s uzly seznamu."""
    todo, seen, inner = [get(get(mu.ll_pdf_trailer(_pdf(doc)), "Root"), "Pages")], set(), set()
    while todo:
        node = todo.pop()
        x = number(node)
        if x not in seen:
            seen.add(x)
            kids = _items(get(node, "Kids"))
            todo += kids
            if kids:
                inner.add(x)
    return seen if nodes else seen - inner


def _objects(pdf, xrefs):
    """(číslo, objekt) postupně, bez děr v číslování; objekt platí jen do dalšího kroku."""
    for x in xrefs:
        if mu.ll_pdf_object_exists(pdf, x):
            o = mu.ll_pdf_new_indirect(pdf, x, 0)
            yield x, o
            mu.ll_pdf_drop_obj(o)


def _notes(pdf, pages: set[int]) -> set[int]:
    return {number(a) for _x, page in _objects(pdf, pages) for a in _items(get(page, "Annots"))} - {0}


def clean(doc, before: set[int] = frozenset()) -> int:
    """Vyprázdní strany, které v dokumentu nejsou; `before` = strany (`listed`) před skládáním. Vrací, kolik jich bylo."""
    pdf, live = _pdf(doc), listed(doc, nodes=True)
    pages = before - live
    if pages:
        catalog.drop_xfa(doc)                                      # druhá kopie hodnot formuláře Adobe, i těch ze smazané strany
    if doc.xref_get_key(doc.pdf_catalog(), "Names/Templates")[0] == "null":        # předlohy, které si formulář přidává sám, jsou skryté schválně
        pages |= {x for x, o in _objects(pdf, range(1, doc.xref_length())) if name(get(o, "Type")) == "Page" and x not in live}
    if not pages:
        return 0
    notes = _notes(pdf, pages) - _notes(pdf, live)
    if notes and not before and doc.is_form_pdf:                   # po skládání už pole srovnal catalog.put_back
        catalog.prune_form(doc)
    gone = pages | notes
    keys = {mu.ll_pdf_to_int(k) for _x, o in _objects(pdf, gone) for k in (get(o, "StructParents"), get(o, "StructParent")) if k}
    gone |= _prune(pdf, pages, keys)
    for x in gone:
        mu.ll_pdf_delete_object(pdf, x)
    return len(pages)


def _prune(pdf, pages: set[int], keys: set[int]) -> set[int]:
    """Ze stromu značek vyřadí ty, které popisovaly jen vyřazené strany, a vrátí jejich objekty. Značce, která pokračuje na straně
    v dokumentu (odstavec přes dvě strany, celá kapitola), zůstane jen její živá část, bez náhradního textu za celek."""
    root = get(mu.ll_pdf_trailer(pdf), "Root")
    top = get(root, "StructTreeRoot")
    if not mu.ll_pdf_is_dict(top):
        return set()
    marks, owns, rows, at = [top], [], [], {number(top): 0}
    for mark in marks:                                             # seznam přitom roste: podřízené značky jsou vždy až za nadřazenou
        own, row = number(get(mark, "Pg")), []
        for item in _items(get(mark, "K")):
            x = number(item)
            if x and get(item, "S"):
                if x not in at:                                    # podruhé jen v poškozeném souboru
                    at[x] = len(marks)
                    marks.append(item)
                    row.append((item, at[x], None))
            else:                                                  # kus obsahu strany nebo poznámka
                page = number(get(item, "Pg")) or own
                row.append((item, 0, EMPTY if not page else GONE if page in pages else LIVE))
        owns.append(own)
        rows.append(row)
    xrefs, holds, partly = list(at), [EMPTY] * len(marks), [False] * len(marks)
    for n in reversed(range(len(marks))):
        have = {holds[k] if k else h for _item, k, h in rows[n]}
        partly[n] = GONE in have or any(partly[k] for _item, k, _h in rows[n])
        lost = owns[n] in pages
        holds[n] = LIVE if LIVE in have else GONE if GONE in have or lost else LIVE if owns[n] else EMPTY
        if holds[n] == GONE and n:
            continue
        if GONE in have:
            rest = mu.ll_pdf_new_array(pdf, len(rows[n]))
            for item, k, h in rows[n]:
                if (holds[k] if k else h) != GONE:
                    mu.ll_pdf_array_push(rest, item)
            mu.ll_pdf_dict_puts_drop(marks[n], "K", rest)
        for key in (*(SPOKEN if partly[n] else ()), *(("Pg",) if lost else ())):
            mu.ll_pdf_dict_dels(marks[n], key)
    if holds[0] == GONE:
        mu.ll_pdf_dict_dels(root, "StructTreeRoot")
    else:
        _prune_parents(pdf, top, keys)
    return {x for x, h in zip(xrefs, holds) if h == GONE}


def _prune_parents(pdf, top, keys: set[int]) -> None:
    """Seznam „která značka patří ke kterému místu strany“ bez vyřazených stran."""
    pairs, todo, seen = [], [get(top, "ParentTree")], set()
    while todo:
        node = todo.pop()
        if number(node) and number(node) in seen:
            continue
        seen.add(number(node))
        nums = _items(get(node, "Nums"))
        pairs += zip(map(mu.ll_pdf_to_int, nums[::2]), nums[1::2])
        todo += _items(get(node, "Kids"))
    if not any(k in keys for k, _v in pairs):
        return
    left = sorted((p for p in pairs if p[0] not in keys), key=lambda p: p[0])
    nums, tree = mu.ll_pdf_new_array(pdf, 2 * len(left)), mu.ll_pdf_new_dict(pdf, 1)
    for k, v in left:
        mu.ll_pdf_array_push_int(nums, k)
        mu.ll_pdf_array_push(nums, v)
    mu.ll_pdf_dict_puts_drop(tree, "Nums", nums)
    mu.ll_pdf_dict_puts_drop(top, "ParentTree", tree)
