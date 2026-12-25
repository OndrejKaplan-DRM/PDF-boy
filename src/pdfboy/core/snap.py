"""Vratné úpravy obsahu PDF: otisk objektů stránky před změnou a po ní.

Krok zpět vrátí přesně ty objekty, které úprava změnila (obsah strany, poznámky, pole formuláře, rozměry), ať je udělalo
MuPDF jakkoli. Díky tomu jde vrátit i oprava textu, ořez nebo vyplněné pole, ne jen přidaná poznámka (D-068).

    with snap.edit(vdoc, "Vodoznak", rows) as ed:
        for page in ed.pages():
            …jakákoli změna stránky…
"""
from __future__ import annotations

import itertools
from contextlib import contextmanager

import pymupdf

from . import catalog, owners, steady
from .catalog import existing

mu = pymupdf.mupdf
_uid = itertools.count(1)


def _obj(doc, xref: int) -> str:
    return doc.xref_object(xref, compressed=1, ascii=1)


def _key_refs(doc, xref: int, key: str) -> list[int]:
    """Odkazy v hodnotě klíče; když je hodnota sama odkaz na pole nebo slovník, i odkazy v něm."""
    kind, val = doc.xref_get_key(xref, key)
    if kind == "null":
        return []
    out = existing(doc, val)
    if kind == "xref" and out and not doc.xref_is_stream(out[0]):
        out += existing(doc, _obj(doc, out[0]))
    return out


def _annot_closure(doc, page_xref: int) -> set[int]:
    """Poznámky a pole stránky se vším, co se při jejich změně mění: vzhled, okénko komentáře, nadřazené pole."""
    kind, val = doc.xref_get_key(page_xref, "Annots")
    if kind == "null":
        return set()
    out: set[int] = set()
    items = existing(doc, val)
    if kind == "xref" and items:                                   # pole poznámek je samostatný objekt
        out.add(items[0])
        items = existing(doc, _obj(doc, items[0]))
    for x in items:
        if x in out:
            continue
        out.add(x)
        out.update(_key_refs(doc, x, "AP"))
        for part in ("AP/N", "AP/D", "AP/R"):
            out.update(_key_refs(doc, x, part))
        out.update(_key_refs(doc, x, "Popup")[:1])
        up = _key_refs(doc, x, "Parent")[:1]
        for _ in range(8):                                         # řetěz nadřazených polí (skupina přepínačů)
            if not up or up[0] in out:
                break
            out.add(up[0])
            up = _key_refs(doc, up[0], "Parent")[:1]
    return out


def _spoken(doc, page_xref: int) -> set[int]:
    """Prvky struktury dokumentu, které k textu strany drží náhradní znění pro čtečky a kopírování. Když se z textu maže, MuPDF je mění."""
    kind, n = doc.xref_get_key(page_xref, "StructParents")
    if kind != "int":
        return set()
    tree = mu.pdf_dict_getp(mu.pdf_trailer(pymupdf._as_pdf_document(doc)), "Root/StructTreeRoot/ParentTree")
    row = mu.pdf_lookup_number(tree, int(n))
    items = [mu.pdf_array_get(row, k) for k in range(mu.pdf_array_len(row))]
    return {mu.pdf_to_num(o) for o in items if any(mu.pdf_dict_gets(o, key).m_internal for key in ("ActualText", "Alt", "E"))} - {0}


class PageState:
    """Otisk jedné stránky: {číslo objektu: (zápis objektu, proud dat nebo None)}."""

    def __init__(self, doc, index: int, content: bool = True):
        self.index = index
        self.objects: dict[int, tuple[str, bytes | None]] = {}
        xref = doc.page_xref(index)
        want = {xref} | _annot_closure(doc, xref)
        streams = set(want)
        if content:
            body = set(_key_refs(doc, xref, "Contents"))
            want |= body | _spoken(doc, xref)
            streams |= body
            res = _key_refs(doc, xref, "Resources")
            if doc.xref_get_key(xref, "Resources")[0] == "xref" and res:
                want.add(res[0])                                   # společné zdroje: písma a obrázky samy se nemění
                for sub in ("Font", "XObject", "ExtGState"):
                    kind, val = doc.xref_get_key(res[0], sub)
                    if kind == "xref":
                        want.update(existing(doc, val))
        top = doc.xref_length()
        for x in want:
            if 0 < x < top:
                data = doc.xref_stream(x) if x in streams and doc.xref_is_stream(x) else None
                self.objects[x] = (_obj(doc, x), data)

    def restore(self, doc, other: "PageState | None" = None) -> None:
        """Vrátí objekty do stavu otisku; s `other` jen ty, které se v něm liší."""
        for x, (text, data) in self.objects.items():
            if other is not None and other.objects.get(x) == (text, data):
                continue
            doc.update_object(x, text)
            if data is not None:
                catalog.unset(doc, x, "Filter", "DecodeParms")
                doc.update_stream(x, data, compress=1)


class Objects(PageState):
    """Otisk objektů, které nepatří žádné straně (kořen dokumentu, seznam příloh)."""

    def __init__(self, doc, xrefs):
        self.index = 0
        self.objects = {x: (_obj(doc, x), doc.xref_stream(x) if doc.xref_is_stream(x) else None) for x in xrefs}


class PageEdit:
    """Jedna vratná úprava (třeba i na stovce stran) v historii kroků dokumentu."""

    def __init__(self, label: str, items: list, marks: tuple | None = None):
        self.label = label
        self.items = items                 # [(zdroj, strana, otisk před, otisk po)]
        self.marks = marks                 # (upravená osnova před, po); None = nezměnila se
        self.uid = next(_uid)

    def _go(self, vdoc, new: bool):
        for src, index, before, after in self.items:
            source = vdoc.sources[src]
            a, b = (after, before) if new else (before, after)
            a.restore(source.doc, b)
        if self.marks:
            vdoc.marks = self.marks[new]
        touched(vdoc, self.items)

    def apply(self, vdoc):
        self._go(vdoc, True)

    def revert(self, vdoc):
        self._go(vdoc, False)


def touched(vdoc, items) -> None:
    """Obsah stran se změnil: zneplatnit vykreslené dlaždice, rozměry a vše, co se počítá na verzi dokumentu."""
    for src in {it[0] for it in items}:
        source = vdoc.sources[src]
        source.modified = True
        source.ver += 1
    for it in items:
        vdoc.forget_size(it[0], it[1])
    vdoc.bump()


class Editing:
    """Rozpracovaná úprava: pages() dává stránky k úpravě, každou právě jednou (strana může být v dokumentu víckrát)."""

    def __init__(self, vdoc, rows, content: bool):
        self.vdoc, self.content, self.marks = vdoc, content, vdoc.marks
        self.more: list[tuple[int, Objects]] = []                  # (zdroj, otisk) objektů mimo upravované strany
        self.refs: list[tuple[int, int, int]] = []                 # (řádek, zdroj, strana)
        seen = set()
        for r in rows:
            p = vdoc.pages[r]
            if (p.src, p.index) not in seen:
                seen.add((p.src, p.index))
                self.refs.append((r, p.src, p.index))
        for src in {p[1] for p in self.refs}:
            _ready(vdoc.sources[src])
        for _r, src, i in self.refs:
            owners.part(vdoc.sources[src], i)
        self.before = [PageState(vdoc.sources[s].doc, i, content) for _r, s, i in self.refs]
        if content:
            for _r, s, i in self.refs:
                _own_list(vdoc.sources[s].doc, vdoc.sources[s].doc.page_xref(i))

    def pages(self):
        for _r, s, i in self.refs:
            yield self.vdoc.sources[s].doc[i]

    def rows(self):
        """(řádek dokumentu, stránka) – když úprava potřebuje číslo strany nebo přidané otočení."""
        for r, s, i in self.refs:
            yield r, self.vdoc.sources[s].doc[i]

    def source(self, s: int):
        """Soubor zdroje `s` připravený ke změně, i když v něm žádná z upravovaných stran není."""
        _ready(self.vdoc.sources[s])
        return self.vdoc.sources[s].doc

    def also(self, s: int, xrefs) -> None:
        """Změní se i tyhle objekty, které žádné z upravovaných stran nepatří. Volá se, dokud jsou, jak byly."""
        known = {x for (_r, src, _i), was in zip(self.refs, self.before) if src == s for x in was.objects}
        if more := set(xrefs) - known:
            self.more.append((s, Objects(self.vdoc.sources[s].doc, more)))


def _ready(source) -> None:
    """Před první úpravou zdroje. Když úprava neprojde, okno dál ukazuje soubor, jaký byl."""
    try:
        steady.ready(source.doc)
    except steady.Reverted:
        source.doc = source.again()
        owners.settle(source.doc)
        raise


def _own_list(doc, page_xref: int) -> None:
    """Seznam částí obsahu mívají stejné strany společný (tentýž objekt) a co se do něj přidá na jedné, přibude na všech.
    Upravovaná strana dostane vlastní; po kroku zpět platí zase ten původní."""
    kind, val = doc.xref_get_key(page_xref, "Contents")
    if kind == "xref" and (at := existing(doc, val)) and not doc.xref_is_stream(at[0]):
        doc.xref_set_key(page_xref, "Contents", _obj(doc, at[0]))


@contextmanager
def edit(vdoc, label: str, rows, content: bool = True):
    """Vratná úprava stran `rows`. Výjimka uvnitř vrátí všechno zpátky; beze změny se krok do historie nezapíše.
    content=False: mění se jen poznámky a pole (obsah strany se do otisku nebere, u map a výkresů bývá velký)."""
    ed = Editing(vdoc, rows, content)
    try:
        yield ed
    except BaseException:
        for (_r, s, i), before in zip(ed.refs, ed.before):
            before.restore(vdoc.sources[s].doc)
        for s, before in ed.more:
            before.restore(vdoc.sources[s].doc)
        touched(vdoc, [(s, i) for _r, s, i in ed.refs] + [(s, 0) for s, _before in ed.more])
        raise
    items = []
    for (_r, s, i), before in zip(ed.refs, ed.before):
        doc = vdoc.sources[s].doc
        after = PageState(doc, i, content)
        if after.objects != before.objects:
            for x in set(before.objects) - set(after.objects):     # objekt ze stránky vypadl (smazaná poznámka): přidat ho
                after.objects[x] = (_obj(doc, x), doc.xref_stream(x) if doc.xref_is_stream(x) else None)
            items.append((s, i, before, after))
    for s, before in ed.more:
        after = Objects(vdoc.sources[s].doc, before.objects)
        if after.objects != before.objects:
            items.append((s, 0, before, after))
    if not items:
        ed.result = None
        return
    marks = (vdoc.marks, ed.marks) if ed.marks != vdoc.marks else None
    vdoc.marks = ed.marks
    touched(vdoc, items)
    ed.result = PageEdit(label, items, marks)
    vdoc.push_edit(ed.result)


@contextmanager
def edit_objects(vdoc, label: str, src: int, which):
    """Vratná úprava něčeho, co patří celému dokumentu. which() vrací čísla objektů, které se mění; ptá se před úpravou i po ní."""
    _ready(vdoc.sources[src])
    ed, doc = Editing(vdoc, (), False), vdoc.sources[src].doc
    before = Objects(doc, which())
    try:
        yield ed
    except BaseException:
        before.restore(doc)
        touched(vdoc, [(src, 0)])
        raise
    after = Objects(doc, which() | set(before.objects))
    ed.result = None
    if after.objects != before.objects:
        items = [(src, 0, before, after)]
        touched(vdoc, items)
        ed.result = PageEdit(label, items)
        vdoc.push_edit(ed.result)
