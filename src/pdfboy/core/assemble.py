"""Sestavení nového PDF ze seznamu stran (VDoc.build): základem je kopie hlavního souboru, cizí a zdvojené strany se připojí
na konec a jedním `select` se srovná pořadí (D-069, D-077, D-087)."""
from __future__ import annotations

import os

import pymupdf

from . import catalog
from .source import COPY, Source


def _blocks(rows: list[int], slack: int = 4) -> list[tuple[int, int]]:
    """Strany (vzestupně) → úseky, které se vloží vcelku. Menší mezery se vloží taky (a pak vynechají): odkazy mezi
    stranami jednoho úseku zůstanou funkční. Z dlouhého souboru, ze kterého je potřeba jen pár stran, se zbytek nevkládá."""
    if not rows:
        return []
    lo, hi = rows[0], rows[-1]
    if hi - lo + 1 <= slack * len(rows) + 20:
        return [(lo, hi)]
    out = [[lo, lo]]
    for r in rows[1:]:
        if r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return [(a, b) for a, b in out]


def clone(src: Source, locked: bool = True) -> pymupdf.Document:
    """Samostatná kopie zdroje, do které smíme zasahovat. Zaheslovaný zdroj se kopíruje i s heslem: uložení bez hesla totiž maže
    klíč přímo v otevřeném dokumentu a každý další záchranný otisk by byl nečitelný. Zůstanou tak i práva a heslo majitele (D-090).
    locked=False: kopie bez hesla (strany z cizího zaheslovaného souboru se řídí heslem dokumentu, do kterého přišly)."""
    if src.modified or (src.data is None and src.synthetic):
        keep = pymupdf.PDF_ENCRYPT_KEEP if src.encrypted else pymupdf.PDF_ENCRYPT_NONE
        doc = pymupdf.open("pdf", src.doc.tobytes(encryption=keep))
    else:
        doc = pymupdf.open(stream=src.data, filetype="pdf") if src.data is not None else pymupdf.open(src.path)
    if doc.needs_pass:
        doc.authenticate(src.password or "")
    if src.encrypted and not locked:
        whole, doc = doc, pymupdf.open("pdf", doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE))
        whole.close()
    return doc


def build(vdoc, refs: list, whole: bool) -> pymupdf.Document:
    """refs: [PageRef]; whole = celý dokument, jinak jen výtah stran (bez příloh a vlastností dokumentu)."""
    if not refs:
        raise ValueError("Dokument by neměl žádnou stránku.")
    base = 0 if whole and not vdoc.sources[0].synthetic else refs[0].src
    out = clone(vdoc.sources[base], base == 0)
    if not whole:
        catalog.unsign(out)
        catalog.drop_xfa(out)
    order, foreign = _gather(vdoc, out, base, refs)
    catalog.mend_form(out)
    moved = order != list(range(out.page_count))
    marks = labels(vdoc, refs) if whole and (moved or foreign) else []
    if moved:
        keep = catalog.take(out, whole)
        out.select(order)
        catalog.put_back(out, keep, marks)
    elif marks:                                                    # strany přidané jen na konec
        out.set_page_labels(marks)
    if foreign:
        _merge_toc(vdoc, out, refs, base)
        if whole:
            for s in sorted(foreign):
                catalog.copy_attachments(vdoc.sources[s].doc, out)
    vdoc.redact_pictures = []
    if vdoc.redact_pending > 0:                                    # před otočením: ikonka komentáře na otočené straně mění místo
        from .redact import finalize_redactions
        finalize_redactions(out, vdoc.redact_pictures)
    for n, r in enumerate(refs):
        if r.rot:
            pg = out[n]
            pg.set_rotation((pg.rotation + r.rot) % 360)
    if vdoc.meta_override is not None:
        out.set_metadata(vdoc.meta_override)
    if vdoc.strip_xmp:
        out.del_xml_metadata()
    if vdoc.redact_pending > 0 and vdoc.redact_clean:
        from . import leftover
        leftover.clean(out, vdoc.redact_clean)
    return out


def _gather(vdoc, out: pymupdf.Document, base: int, refs: list) -> tuple[list[int], set[int]]:
    """Přidá na konec `out` strany, které v něm nejsou (cizí soubory a zdvojené strany). Vrací čísla stran v `out`
    v pořadí dokumentu a množinu cizích zdrojů. Souvislý kus cizího souboru se vkládá vcelku, ať v něm zůstanou odkazy."""
    order: list[int] = [-1] * len(refs)
    seen: set[tuple[int, int]] = set()
    extra: dict[int, list[tuple[int, int]]] = {}                   # zdroj → [(strana zdroje, místo v pořadí)]
    for n, r in enumerate(refs):
        if r.src == base and (r.src, r.index) not in seen:
            order[n] = r.index
        else:
            extra.setdefault(r.src, []).append((r.index, n))
        seen.add((r.src, r.index))
    for s, want in extra.items():
        doc, copy = vdoc.sources[s].doc, None
        if doc.is_form_pdf or catalog.has_widgets(doc, {i for i, _n in want}):
            doc = copy = clone(vdoc.sources[s])                    # insert_pdf zasahuje do polí ve zdroji, proto bere z kopie
            catalog.unsign(copy)
            catalog.mend_form(copy)
        first: dict[int, int] = {}                                 # první výskyt každé strany; další jsou zdvojené
        again: list[tuple[int, int]] = []
        for index, n in want:
            if index in first or s == base:
                again.append((index, n))
            else:
                first[index] = n
        blocks = _blocks(sorted(first)) + [(i, i) for i, _n in again]
        places = [{i: first[i] for i in range(a, b + 1) if i in first} for a, b in _blocks(sorted(first))] + [{i: n} for i, n in again]
        hidden = catalog.layers(doc)
        for k, ((a, b), at) in enumerate(zip(blocks, places)):
            start, top = out.page_count, out.xref_length()
            # zdvojená strana formuláře potřebuje vlastní políčka, ne odkaz na ta z první kopie (final=1 = nesdílet objekty)
            alone = k == len(blocks) - 1 or copy is not None and k >= len(blocks) - len(again) - 1
            catalog.insert_pages(out, doc, a, b, final=1 if alone else 0)
            if hidden:
                catalog.adopt_layers(out, top, hidden)
            for index, n in at.items():
                order[n] = start + index - a
        if copy is not None:
            copy.close()
    return order, set(extra) - {base}


def labels(vdoc, refs: list) -> list[dict]:
    """Popisky stran (i, ii, A-1…): každá strana si nechá svůj, protože bývá vytištěný i na ní."""
    rules = {s: catalog.labels(vdoc.sources[s].doc) for s in {r.src for r in refs}}
    if not any(rules.values()):
        return []
    return catalog.label_rules([rules[r.src][r.index] if rules[r.src] else None for r in refs])


def _merge_toc(vdoc, out: pymupdf.Document, refs: list, base: int) -> None:
    """Záložky po vložení cizích stran. Sloučený dokument má na první úrovni jména souborů; do otevřeného dokumentu
    přibude záložka jen za vložený soubor s víc stranami a jeho vlastní záložky zůstanou, jak byly."""
    first: dict[tuple[int, int], int] = {}
    for n, r in enumerate(refs):
        first.setdefault((r.src, r.index), n)
    groups = []                                                    # (od které strany, položky)
    for s in sorted({r.src for r in refs}):
        if (s == base and vdoc.opened) or vdoc.sources[s].kind == COPY:
            continue
        pages = [n for (src, _i), n in first.items() if src == s]
        if vdoc.opened and len(pages) < 2:
            continue
        src = vdoc.sources[s]
        items = [[1, os.path.splitext(os.path.basename(src.path))[0], min(pages) + 1]]
        try:
            own = src.doc.get_toc()
        except Exception:
            own = []
        items += [[lvl + 1, title, first[(s, page - 1)] + 1] for lvl, title, page in own if (s, page - 1) in first]
        groups.append((min(pages), items))
    if not groups:
        return
    if vdoc.opened:                                                # vlastní záložky po skupinách první úrovně, vložené mezi ně
        try:
            own = out.get_toc(False)                               # i s cílem a vzhledem záložky
        except Exception:
            own = []
        mine: list[tuple[int, list]] = []
        for item in own:
            if item[0] == 1 or not mine:
                mine.append((max(0, item[2] - 1), []))
            mine[-1][1].append(item)
        groups = sorted(mine + groups, key=lambda g: g[0])
    toc, prev = [], 0
    for _at, items in groups:
        for lvl, *rest in items:
            prev = max(1, min(lvl, prev + 1))                      # úrovně musí růst nejvýš o 1
            toc.append([prev, *rest])
    try:
        out.set_toc(toc)
    except Exception:
        pass
