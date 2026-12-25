"""Poškozený seznam stran se srovná hned po otevření (D-117).

Strany jsou v PDF zapsané jako strom s počty. Po přerušeném kopírování a ve výstupu některých programů v něm strana chybí, počet nesedí
nebo se větev vrací sama do sebe. MuPDF takový soubor buď neotevře, nebo ho otevře a pak nejde uložit, a když je počet menší než
skutečnost, strany navíc mlčky vynechá. Odkazy nikam se proto vyhodí a počty se spočítají znovu. Když strom nevede k žádné straně,
vezmou se strany v pořadí, v jakém jsou v souboru zapsané. Soubor na disku se nemění."""
from __future__ import annotations

import pymupdf

from . import steady

mu = pymupdf.mupdf
get, number, name = mu.ll_pdf_dict_gets, mu.ll_pdf_to_num, mu.ll_pdf_to_name


def _top(doc):
    """Kořen stromu stran."""
    return get(get(mu.ll_pdf_trailer(pymupdf._as_pdf_document(doc).m_internal), "Root"), "Pages")


def _walk(doc, fix: bool) -> tuple[int, int, bool]:
    """Projde strom: (kolik stran v něm je, kolik odkazů vede nikam, byl v pořádku?). S `fix` ho rovnou srovná."""
    top = _top(doc)
    if not mu.ll_pdf_is_dict(top):
        return 0, 0, False
    lost, sound, budget = 0, True, 3 * doc.xref_length() + 1000    # víc stran než trojnásobek objektů nedává smysl, jen by se točilo
    way: list[list] = [[top, 0, 0]]                                # rozdělané větve: [větev, pořadí v ní, kolik stran už má]
    while True:
        node, start, total = way[-1]
        kids = get(node, "Kids")
        n, size, kid = start, mu.ll_pdf_array_len(kids) if kids else 0, None
        try:
            while n < size and name(get(kid := mu.ll_pdf_array_get(kids, n), "Type")) == "Page":
                n += 1
        except Exception:                                          # objekt strany nejde přečíst
            kid = None
        if (budget := budget - 1 - n + start) < 0:
            return total, lost, True
        way[-1][1:] = n, (total := total + n - start)
        if n < size:
            branch = mu.ll_pdf_is_dict(kid) and (mu.ll_pdf_is_array(get(kid, "Kids")) or name(get(kid, "Type")) == "Pages")
            if branch and not ((x := number(kid)) and any(number(step[0]) == x for step in way)):
                way.append([kid, 0, 0])
            elif mu.ll_pdf_is_dict(kid) and not branch:
                way[-1][1:] = n + 1, total + 1
            else:
                lost, sound = lost + (not branch), False
                way[-1][1] = _leave_out(kids, n, fix)
            continue
        if mu.ll_pdf_to_int(get(node, "Count")) != total:
            sound = False
            if fix:
                mu.ll_pdf_dict_puts_drop(node, "Count", mu.ll_pdf_new_int(total))
        way.pop()
        if not way:
            return total, lost, sound
        if total:
            way[-1][1:] = way[-1][1] + 1, way[-1][2] + total
        else:                                                      # větev bez stran
            sound = False
            way[-1][1] = _leave_out(get(way[-1][0], "Kids"), way[-1][1], fix)


def _leave_out(kids, n: int, fix: bool) -> int:
    """Vyhodí položku ze seznamu; vrací, kde se pokračuje."""
    if fix:
        mu.ll_pdf_array_delete(kids, n)
    return n if fix else n + 1


def _is_page(doc, x: int) -> bool:
    try:
        return doc.xref_get_key(x, "Type")[1] == "/Page"
    except Exception:
        return False


def _gather(doc) -> int:
    """Strom nevede nikam: strany se vezmou v pořadí, v jakém jsou v souboru. Vrací, kolik jich je."""
    pages = [x for x in range(1, doc.xref_length()) if _is_page(doc, x)]
    if pages:
        top = doc.get_new_xref()
        doc.update_object(top, f"<</Type/Pages/Count {len(pages)}/Kids[{' '.join(f'{x} 0 R' for x in pages)}]>>")
        for x in pages:
            doc.xref_set_key(x, "Parent", f"{top} 0 R")
        doc.xref_set_key(doc.pdf_catalog(), "Pages", f"{top} 0 R")
    return len(pages)


def mend(doc) -> int | None:
    """Srovná strom stran v otevřeném dokumentu. Vrací None, když byl v pořádku, jinak počet stran, které v souboru chybí (0 = jen
    špatné počty). Po opravě je potřeba dokument zapsat a otevřít znovu (`rewritten`), MuPDF si počty pamatuje."""
    try:
        total, lost, sound = _walk(doc, False)
        if lost and total + lost < (said := mu.ll_pdf_to_int(get(_top(doc), "Count"))) <= doc.xref_length():
            lost = said - total                                    # chybí celá větev, ne jedna strana
    except Exception:
        total, lost, sound = 0, 0, False                           # nejde přečíst ani kořen stromu
    if sound and total:
        return None
    if steady.load_all(doc):                                       # soubor se právě složil znovu, strom může být jiný
        return mend(doc)
    if total:
        _walk(doc, True)
    elif not _gather(doc):
        return None                                                # nejsou v něm žádné strany, s tím se nedá nic dělat
    return lost


def readable(doc) -> bool:
    """Zbyla v srovnaném souboru aspoň jedna strana, na které něco je? Z useknutého souboru umí zůstat jen prázdné listy."""
    for i in range(doc.page_count):
        try:
            if doc.xref_get_key(doc.page_xref(i), "Contents")[0] == "null" or any(map(doc.xref_is_stream, doc[i].get_contents())):
                return True                                        # strana, která žádný obsah mít nemá, je v pořádku
        except Exception:
            continue
    return False


def rewritten(doc, encryption: int) -> bytes:
    """Srovnaný dokument jako nový soubor. Nečitelné objekty, na které už nic neodkazuje, se nezapíšou (jinak by zápis skončil chybou)."""
    return steady.tobytes(doc, garbage=1, encryption=encryption)
