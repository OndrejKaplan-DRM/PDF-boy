"""Záložky (osnova): co z nich platí po úpravě stran a jak se zapíšou do uloženého souboru (D-103).

MuPDF při skládání stran vezme se záložkou na smazanou stranu i všechno, co je v osnově pod ní: po smazání titulní strany tak
mizely záložky celých kapitol. A `set_toc` z PyMuPDF zapomíná cíle uložené jménem, jak je píše LaTeX. Osnova se proto po složení
stran staví znovu z původních objektů, mění se jen vazby mezi nimi. Záložka na stranu, která v dokumentu není, zmizí; když pod ní
něco zbylo, vede na první stranu z toho. Vyměněná strana (sken podepsané) záložky té původní převezme. Osnova, kterou uživatel
upravil (outline_edit.py), je ve `VDoc.marks` a platí místo té ze souborů."""
from __future__ import annotations

import os
import re
from typing import Iterator, NamedTuple

import pymupdf

from . import paper
from .source import COPY

mu = pymupdf.mupdf
REF, NUMBER = re.compile(r"\[\s*(\d+) \d+ R\b"), re.compile(r"\[\s*(\d+)\s*[/\]]")      # cíl: odkaz na stranu, nebo její číslo


class Mark(NamedTuple):
    level: int                                                     # 1 = první úroveň
    title: str
    page: tuple[int, int] | None                                   # (zdroj, strana v něm); None = web, jiný soubor nebo nikam
    at: tuple[float, float] | None = None                          # místo na straně, jak je vidět ve zdroji; None = začátek
    own: tuple[int, int] = (-1, 0)                                 # (zdroj, číslo objektu záložky v něm); 0 = žádný nemá
    shut: bool = False                                             # sbalená
    web: str | None = None
    moved: bool = False                                            # cíl zapsaný v původním objektu už neplatí


# ---------- čtení ----------
def _text(raw: str | None) -> str:
    """Název i s rozbitými znaky jako platný text: půlka znaku by jinak zastavila uložení."""
    return (raw or "").encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _items(doc) -> Iterator[tuple[int, pymupdf.Outline]]:
    """(úroveň, záložka) v pořadí, jak jdou v osnově za sebou."""
    doc.init_doc()
    todo = [(1, doc.outline)]
    while todo:
        level, item = todo.pop()
        if item is not None and item.this.m_internal:
            yield level, item
            todo += [(level, item.next), (level + 1, item.down)]


def _objects(doc) -> list[tuple[int, int]]:
    """(úroveň, číslo objektu) záložek ve stejném pořadí; poškozená osnova (kruh) se přečte, kam to jde."""
    def ref(x: int, key: str) -> int:
        kind, val = doc.xref_get_key(x, key)
        x = int(val.split()[0]) if kind == "xref" else 0
        return x if x < doc.xref_length() else 0                   # odkaz za konec poškozeného souboru
    top = ref(doc.pdf_catalog(), "Outlines")
    out, seen, todo = [], {0}, [(1, ref(top, "First") if top else 0)]
    while todo:
        level, x = todo.pop()
        if x not in seen:
            seen.add(x)
            out.append((level, x))
            todo += [(level, ref(x, "Next")), (level + 1, ref(x, "First"))]
    return out


def _bare(doc, s: int, own: list[tuple[int, int]]) -> list[Mark]:
    """Záložky přímo z objektů, když osnovu nepřečte MuPDF (kruh, chybějící vazby, jediný cíl mimo dokument)."""
    rows, out = {doc.page_xref(n): n for n in range(doc.page_count)}, []
    names = {k: d.get("page", -1) for k, d in doc.resolve_names().items()}
    for level, x in own:
        page = -1
        for key in ("Dest", "A/D") if doc.xref_get_key(x, "A/S")[1] == "/GoTo" else ("Dest",):
            kind, val = doc.xref_get_key(x, key)
            if kind in ("string", "name"):
                page = names.get(val.lstrip("/"), page)
            elif kind in ("array", "xref"):
                val = doc.xref_object(int(val.split()[0]), compressed=1) if kind == "xref" else val
                ref, at = REF.match(val), NUMBER.match(val)
                page = rows.get(int(ref[1]), page) if ref else int(at[1]) if at else page
        known = 0 <= page < doc.page_count
        out.append(Mark(level, _text(doc.xref_get_key(x, "Title")[1]), (s, page) if known else None, own=(s, x), shut=True))
    return out


def read(vdoc, s: int) -> list[Mark]:
    """Záložky jednoho zdroje, jak jsou v souboru."""
    doc, out = vdoc.sources[s].doc, []
    for level, item in _items(doc):
        raw = item.this.m_internal
        web, page, x, y = _text(item.uri) if item.is_external else None, raw.page.page, raw.x, raw.y
        known = page >= 0 and not web
        at = (x if x == x else 0.0, y if y == y else 0.0) if known and (x == x or y == y) else None        # NaN = neuvedeno
        shut = not raw.is_open and item.down is not None
        out.append(Mark(level, _text(item.title), (s, page) if known else None, at, (s, 0), shut, web))
    own = _objects(doc)
    if own and not out:
        return _bare(doc, s, own)
    return [m._replace(own=(s, x)) for m, (_level, x) in zip(out, own)] if len(own) == len(out) else out   # jinak se zapíše celá nově


# ---------- co platí ve složeném dokumentu ----------
def places(refs: list) -> dict[tuple[int, int], int]:
    """(zdroj, strana v něm) → kde v dokumentu je; u strany, která je v něm víckrát, první místo."""
    first: dict[tuple[int, int], int] = {}
    for n, r in enumerate(refs):
        first.setdefault((r.src, r.index), n)
    return first


def alive(vdoc, page: tuple[int, int] | None, first: dict) -> tuple[int, int] | None:
    """Strana, na kterou se dostane, kdo chtěl na `page`: ona sama, nebo ta, která ji v dokumentu nahradila (i několikrát po
    sobě). None = v dokumentu není. Kopie a originál na sebe ukazují navzájem, proto strop."""
    for _ in range(50):
        if page is None or page in first:
            return page
        page = vdoc.instead.get(page)
    return None


def _alive(vdoc, marks: list[Mark], first: dict) -> list[Mark]:
    """Jen záložky, které v dokumentu mají kam vést (nebo nikdy nevedly na stranu)."""
    out: list[Mark] = []                                           # od konce, takže out[-1] je nejbližší další platná záložka
    for m in reversed(marks):
        page = alive(vdoc, m.page, first)
        if page != m.page:
            if page is None:
                if not out or out[-1].level <= m.level:
                    continue
                for below in reversed(out):                        # povede na první stranu z toho, co pod ní zbylo
                    if below.level <= m.level or page is not None:
                        break
                    page = below.page
            m = m._replace(page=page, at=None, moved=True)
        out.append(m)
    return out[::-1]


def base_of(vdoc, refs: list, whole: bool = True) -> int:
    """Zdroj, jehož kopie je základem složeného dokumentu."""
    return 0 if whole and not vdoc.sources[0].synthetic else refs[0].src


def compose(vdoc, refs: list, base: int) -> list[Mark]:
    """Osnova dokumentu složeného ze stran `refs`. Sloučený dokument má na první úrovni jména souborů; do otevřeného (nebo do
    sloučeného, ve kterém zbyl jediný soubor) přibude záložka jen za vložený soubor s víc stranami a vlastní záložky zůstanou, jak byly."""
    first = places(refs)
    used = {r.src for r in refs if vdoc.sources[r.src].kind != COPY}
    main = base if vdoc.opened else min(used) if len(used) == 1 else None
    if vdoc.marks is not None:                                     # upravená osnova; soubory vložené až po úpravě se do ní přidají
        marks, known = _alive(vdoc, list(vdoc.marks[0]), first), vdoc.marks[1]
    else:
        marks, known = _alive(vdoc, read(vdoc, main), first) if main is not None else [], {main}
    added = []
    for s in used - known:
        pages = [n for (src, _i), n in first.items() if src == s]
        if vdoc.opened and len(pages) < 2:
            continue
        at = min(pages)
        name = _text(os.path.splitext(os.path.basename(vdoc.sources[s].path))[0])
        head = Mark(1, name, (refs[at].src, refs[at].index), shut=True)
        added.append((at, [head] + [m._replace(level=m.level + 1) for m in _alive(vdoc, read(vdoc, s), first)]))
    for at, block in sorted(added, key=lambda a: a[0]):            # za poslední vlastní záložku, která vede před něj
        k = max((k + 1 for k, m in enumerate(marks) if m.level == 1 and first.get(m.page, at) < at), default=0)
        while 0 < k < len(marks) and marks[k].level > 1:
            k += 1
        marks[k:k] = block
    return marks


def shown(vdoc) -> list[tuple[Mark, int]]:
    """Osnova, jaká bude v uloženém souboru: [(záložka, kde v dokumentu je její strana, nebo -1)]."""
    refs = vdoc.pages
    if not refs:
        return []
    first = places(refs)
    return [(m, first.get(m.page, -1)) for m in compose(vdoc, refs, base_of(vdoc, refs))]


# ---------- zápis ----------
def _aim(out, x: int, m: Mark, n: int, rot: int) -> None:
    """Záložka `x` povede na stranu `n`, kterou dokument ještě otočí o `rot`."""
    page = out[n]
    to_pdf = paper.to_pdf(page)
    if m.at is None:                                               # roh, který bude po otočení vlevo nahoře
        r = (page.rect * page.derotation_matrix).normalize()
        p = (r.tl, r.bl, r.br, r.tr)[(page.rotation + rot) // 90 % 4] * to_pdf
    else:
        p = pymupdf.Point(m.at) * page.derotation_matrix * to_pdf
    mark = mu.pdf_new_indirect(pymupdf._as_pdf_document(out), x, 0)
    mu.pdf_dict_del(mark, mu.pdf_new_name("A"))                    # ne „null“: na tom jiné programy skončí chybou (pypdf)
    out.xref_set_key(x, "Dest", f"[{page.xref} 0 R/XYZ {p.x:.2f} {p.y:.2f} null]")


def _tie(pdf, top, nodes: list[tuple[int, Mark]]) -> None:
    """Sváže objekty záložek do stromu podle úrovní; `top` je kořen osnovy."""
    kids, path = {-1: []}, []
    for k, (_x, m) in enumerate(nodes):
        while path and nodes[path[-1]][1].level >= m.level:
            path.pop()
        kids.setdefault(path[-1] if path else -1, []).append(k)
        path.append(k)
    key = {k: mu.pdf_new_name(k) for k in ("Parent", "Prev", "Next", "First", "Last", "Count")}
    link = [mu.pdf_new_indirect(pdf, x, 0) for x, _m in nodes]
    rows = [1] * len(nodes)                                        # kolik řádků osnovy záložka zabere i s tím, co je pod ní vidět
    for k in reversed(range(-1, len(nodes))):
        obj, below = link[k] if k >= 0 else top, kids.get(k, [])
        for name in key.values():
            mu.pdf_dict_del(obj, name)
        if below:
            shut, inner = k >= 0 and nodes[k][1].shut, sum(rows[c] for c in below)
            mu.pdf_dict_put(obj, key["First"], link[below[0]])
            mu.pdf_dict_put(obj, key["Last"], link[below[-1]])
            mu.pdf_dict_put_int(obj, key["Count"], -inner if shut else inner)
            if k >= 0 and not shut:
                rows[k] += inner
    for k, below in kids.items():
        for a, c in enumerate(below):
            mu.pdf_dict_put(link[c], key["Parent"], link[k] if k >= 0 else top)
            if a:
                mu.pdf_dict_put(link[c], key["Prev"], link[below[a - 1]])
                mu.pdf_dict_put(link[below[a - 1]], key["Next"], link[c])


def take_off(out: pymupdf.Document) -> None:
    """Odebere osnovu před skládáním stran: MuPDF by ji ořezal po svém a na poškozené by skončil chybou. Vrátí ji `write`."""
    root = mu.pdf_dict_get(mu.pdf_trailer(pymupdf._as_pdf_document(out)), mu.pdf_new_name("Root"))
    mu.pdf_dict_del(root, mu.pdf_new_name("Outlines"))


def write(vdoc, out: pymupdf.Document, refs: list, base: int) -> None:
    """Zapíše osnovu do složeného dokumentu `out` (strany už jsou ve výsledném pořadí)."""
    marks, src, first = compose(vdoc, refs, base), vdoc.sources[base].doc, places(refs)
    take_off(out)
    if not marks:
        return
    pdf, top = pymupdf._as_pdf_document(out), out.get_new_xref()
    out.update_object(top, "<</Type/Outlines>>")
    out.xref_set_key(out.pdf_catalog(), "Outlines", f"{top} 0 R")
    used, nodes = set(), []
    for m in marks:
        s, x = m.own
        same = s == base and x > 0 and x not in used
        if not same:
            x = out.get_new_xref()
        used.add(x)
        out.update_object(x, src.xref_object(x, compressed=1, ascii=1) if same else "<<>>")
        if not same or vdoc.marks is not None and m.title and _text(out.xref_get_key(x, "Title")[1]) != m.title:
            out.xref_set_key(x, "Title", pymupdf.get_pdf_str(m.title))
        if m.web and not same:
            out.xref_set_key(x, "A", f"<</S/URI/URI{pymupdf.get_pdf_str(m.web)}>>")
        for key, at in (("Dest", "Dest"), ("A", "A/D")) if same else ():
            kind, val = out.xref_get_key(x, at) if key == "Dest" or out.xref_get_key(x, "A/S")[1] == "/GoTo" else ("", "")
            if kind == "array" and NUMBER.match(val) or kind and m.moved and m.page is None:
                mu.pdf_dict_dels(mu.pdf_new_indirect(pdf, x, 0), key)                # číslo strany po úpravě neplatí, smazaná strana taky ne
        nodes.append((x, m))
    _tie(pdf, mu.pdf_new_indirect(pdf, top, 0), nodes)
    where = [item.page for _level, item in _items(out)] or [-1] * len(nodes)       # prázdné = MuPDF osnovu nepřečte
    for (x, m), page in zip(nodes, where):                         # cíl má každá záložka po přečtení takový, jaký má být
        if m.page is not None and (m.moved or page != first[m.page]):
            _aim(out, x, m, first[m.page], refs[first[m.page]].rot)
    out.init_doc()
