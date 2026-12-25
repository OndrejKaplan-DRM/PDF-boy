"""Odkazy a záložky vedou i po změně velikosti strany na totéž místo (D-135).

Kam odkaz nebo záložka vede, je zapsané souřadnicemi na cílové straně. „Sjednotit velikost stran“ její obsah zmenší nebo zvětší, ale
zapsaný cíl zůstával a vedl jinam: po zvětšení z A4 na A3 skočil i odkaz na začátek strany do její třetiny (do 0.19.5). Cíl bývá přímo
v odkazu, tlačítku nebo záložce, pod jménem v seznamu míst, v odkazu na stranu jiného zdroje (links.PIN) a v pokynu, kde se má dokument
otevřít. Posune se všude, kde je zapsaný, a v téže úpravě jako strana, takže ho vrátí i krok zpět."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, NamedTuple

import pymupdf

from . import links, outline, paper

mu = pymupdf.mupdf
get = mu.pdf_dict_gets
AXES = {"XYZ": "xy", "FitH": "y", "FitBH": "y", "FitV": "x", "FitBV": "x", "FitR": "xyxy"}       # co znamenají čísla za druhem cíle
EDGE = 1.0                                                         # do bodu od kraje strany míří cíl na kraj


class Shift(NamedTuple):
    """Kam se na straně posunul obsah. Bez `m` zůstal, kde byl, a změnil se jen výřez."""
    before: pymupdf.Matrix                                         # strana, jak je vidět ve zdroji → zápis do PDF
    after: pymupdf.Matrix                                          # totéž po úpravě
    m: pymupdf.Matrix | None = None                                # zápis do PDF před úpravou → po ní
    old: pymupdf.Rect | None = None                                # viditelná část strany v zápisu PDF
    new: pymupdf.Rect | None = None

    def along(self, axis: str, v: float) -> float:
        """Souřadnice po úpravě. Kraj strany zůstane krajem: odkaz na začátek strany vede na začátek listu, ne až k obsahu."""
        if self.m is None:
            return v
        k = axis == "y"
        if v <= self.old[k] + EDGE:
            return self.new[k]
        if v >= self.old[k + 2] - EDGE:
            return self.new[k + 2]
        return v * (self.m.d if k else self.m.a) + (self.m.f if k else self.m.e)


def place(page) -> pymupdf.Matrix:
    """Strana, jak je vidět ve zdroji → zápis do PDF."""
    return pymupdf.Matrix(page.derotation_matrix) * paper.to_pdf(page)


# ---------- kde všude je cíl zapsaný ----------
def _inside(o) -> Iterator:
    """Cíle v odkazu, tlačítku nebo záložce `o`, jak jsou zapsané: pole, jméno nebo nic."""
    yield get(o, "Dest")
    more = get(o, "AA")
    for act in [get(o, "A"), get(o, "PA")] + [mu.pdf_dict_get_val(more, k) for k in range(mu.pdf_dict_len(more))]:
        if mu.pdf_to_name(get(act, "S")) == "GoTo":
            yield get(act, "D")


def _written(doc, pdf) -> Iterator[tuple]:
    """(zapsaný cíl, je to soukromý klíč?) z celého souboru."""
    for i in range(doc.page_count):
        notes = get(mu.pdf_new_indirect(pdf, doc.page_xref(i), 0), "Annots")
        for k in range(mu.pdf_array_len(notes)):
            o = mu.pdf_array_get(notes, k)
            pin = get(o, links.PIN)
            if pin.m_internal:
                yield pin, True
            else:
                yield from ((to, False) for to in _inside(o))
    for _level, x in outline._objects(doc):
        yield from ((to, False) for to in _inside(mu.pdf_new_indirect(pdf, x, 0)))
    root = links._root(pdf)
    for names in (mu.pdf_load_name_tree(pdf, mu.pdf_new_name("Dests")), get(root, "Dests")):
        for k in range(mu.pdf_dict_len(names)):
            to = mu.pdf_dict_get_val(names, k)
            yield get(to, "D") if mu.pdf_is_dict(to) else to, False
    start = get(root, "OpenAction")
    yield get(start, "D") if mu.pdf_is_dict(start) else start, False


def _find(vdoc, s: int, doc, shift) -> list[tuple]:
    """[(pole s cílem, kde v něm začíná místo na straně, posun)] ve zdroji `s`; každé pole jednou, bývá společné."""
    pdf, out = links._pdf(doc), {}
    page = {doc.page_xref(i): i for i in range(doc.page_count)}
    for to, private in _written(doc, pdf):
        if not mu.pdf_is_array(to):                                # jméno: jeho cíl je v seznamu míst
            continue
        first = mu.pdf_array_get(to, 0)
        if private:
            mine = mu.pdf_to_text_string(first) == vdoc.uid
            aim, at = (mu.pdf_to_int(mu.pdf_array_get(to, 1)), mu.pdf_to_int(mu.pdf_array_get(to, 2))) if mine else None, 3
        else:
            aim, at = (s, mu.pdf_to_int(first) if mu.pdf_is_int(first) else page.get(mu.pdf_to_num(first), -1)), 1
        if move := shift(aim):
            to = mu.pdf_resolve_indirect(to)
            out[to.m_internal_value()] = (to, at, move)
    return list(out.values())


# ---------- posun ----------
def follow(vdoc, ed, moved: dict[tuple[int, int], Shift]) -> None:
    """Všechno, co vede na strany `moved` {(zdroj, strana v něm): posun}, povede dál na totéž místo. Součást úpravy `ed`."""
    here, known = outline.places(vdoc.pages), {None: None}

    def shift(page):
        if page not in known:                                      # smazaný originál zastupuje kopie a odkazy na něj vedou na ni
            now = outline.alive(vdoc, page, here)
            known[page] = moved.get(now) if now and links._same_sheet(vdoc, page, now) else None
        return known[page]

    homes = {s for s, _i in moved} | {page[0] for page in vdoc.instead if shift(page)}
    for s in sorted(homes | {k for k, source in enumerate(vdoc.sources) if source.pinned}):
        found = _find(vdoc, s, ed.source(s), shift)
        ed.also(s, {mu.pdf_obj_parent_num(to) for to, _at, _move in found})
        for to, at, move in found:
            for k, axis in enumerate(AXES.get(mu.pdf_to_name(mu.pdf_array_get(to, at)), ""), at + 1):
                v = mu.pdf_array_get(to, k)
                if mu.pdf_is_number(v):                            # „null“ = nechat, jak to v okně je
                    mu.pdf_array_put(to, k, mu.pdf_new_real(move.along(axis, mu.pdf_to_real(v))))
    follow_marks(vdoc, ed, moved)


def follow_marks(vdoc, ed, moved: dict[tuple[int, int], Shift]) -> None:
    """Totéž pro osnovu, kterou člověk upravil: ta si místo pamatuje tak, jak je na straně vidět, takže ho změní i ořez."""
    if not vdoc.marks:
        return
    marks = []
    for m in vdoc.marks[0]:
        if m.at is not None and (move := moved.get(m.page)):
            p = pymupdf.Point(m.at) * move.before
            p = pymupdf.Point(move.along("x", p.x), move.along("y", p.y)) * ~move.after
            m = m._replace(at=(round(p.x, 2), round(p.y, 2)))
        marks.append(m)
    if tuple(marks) != vdoc.marks[0]:
        ed.marks = (tuple(marks), vdoc.marks[1])


@contextmanager
def cropping(vdoc, ed):
    """Uvnitř se mění výřez stran úpravy `ed`. Obsah zůstává, kde byl, takže odkazů a záložek ze souboru se to netýká."""
    before = [place(page) for page in ed.pages()] if vdoc.marks else []
    yield
    follow_marks(vdoc, ed, {(s, i): Shift(was, place(page)) for (_r, s, i), page, was in zip(ed.refs, ed.pages(), before)})
