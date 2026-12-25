"""Začerněný údaj tam, kde ho na straně nikdo neuvidí (D-116).

Dvojí místa. Text strany, který se nekreslí: za ořezem, mimo papír, ve vypnuté vrstvě. A údaje mimo obsah stran: popis obrázku pro
čtečky, skrytá nebo výchozí hodnota pole, nabídka jmen, adresa za tlačítkem, údaje podpisu, název vrstvy. Těch zná formát desítky a na
každé zapomenuté by se přišlo až v odeslaném souboru, proto se nevyjmenovávají: projdou se všechny texty všech objektů, ke kterým se
z dokumentu dá dojít. Co má v hlášení vlastní řádek (vlastnosti, záložky, komentáře, odkazy), se při hledání přeskočí.

Pracuje se přímo s objekty MuPDF (`ll_`), stejně jako v dropped.py; vypůjčené ukazatele platí, dokud se nezmění slovník, ze kterého jsou."""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from typing import NamedTuple

import pymupdf

from . import catalog, leading, search, textfix
from .docinfo import OWN_PIECE
from .dropped import SPOKEN, _items, _objects, _pdf

mu = pymupdf.mupdf
get, number, name = mu.ll_pdf_dict_gets, mu.ll_pdf_to_num, mu.ll_pdf_to_name
SPEECH, FIELD, SIGNED, LEAD, FILE, NOTE, OTHER = ("popis pro čtečky", "pole formuláře", "údaje podpisu", "adresa nebo skript za tlačítkem či záložkou",
                                                  "jméno přílohy", "poznámka", "jiné údaje mimo stránky")
KINDS = {"StructTreeRoot": SPEECH, "AcroForm": FIELD, "Perms": SIGNED, "DSS": SIGNED, "OpenAction": LEAD, "A": LEAD, "AA": LEAD, "PA": LEAD,
         "JavaScript": LEAD, "Outlines": LEAD, "EmbeddedFiles": FILE, "AF": FILE, "Dests": "název cíle odkazu", "Metadata": "vlastnosti obrázku",
         "OCProperties": "název vrstvy", "PageLabels": "označení stran"}       # klíč, za kterým místo leží → jak se mu řekne
CLOSED = {"Font", "DR", "ColorSpace", "Shading", "Pattern", "ExtGState", "Function", "ParentTree", "EF", "PieceInfo", "CRLs", "CRL"}
LABELS = {"TM", "NM", "D", "Dest", "Names", "Limits", "Fields", "ID", "Headers"}         # klíče, pod kterými bývá jméno části, viz Text.label
HIDDEN = 2 | 32                                                    # příznaky poznámky: skrytá, nezobrazovat
SPARE = "skryto-"
EVERYWHERE = dict(flags=pymupdf.TEXTFLAGS_WORDS & ~pymupdf.TEXT_MEDIABOX_CLIP, clip=pymupdf.INFINITE_RECT())      # i za ořezem a mimo papír


class Text(NamedTuple):
    """Jeden text: leží ve slovníku nebo seznamu `at` pod `key`; `way` jsou klíče k němu od věci, ke které patří (`owner`)."""
    at: object
    key: str | int
    text: str
    kind: str
    owner: object
    way: tuple[str, ...]

    @property
    def label(self) -> bool:
        """Jméno, podle kterého se části dokumentu hledají navzájem: cíl odkazu, pole, příloha."""
        return self.way[-1] in LABELS or self.way == ("T",) and self.kind == FIELD or self.way[-1] in ("F", "UF") and self.kind == FILE

    @property
    def login(self) -> bool:
        """Může být jméno v textu slepené a malými písmeny (Smlouva_novak, jnovak)? V běžné větě ne, tam by to byla obyčejná slova."""
        return (self.label or self.kind in (LEAD, FILE)) and len(self.text.split()) == 1


Ask = Callable[[str, bool], bool]                                  # je v textu údaj? (text, smí být malými písmeny)


# ---------- údaje mimo obsah stran ----------
def _owner(o, kind: str) -> str | None:
    """Je slovník samostatná věc (pole, poznámka, značka, podpis, příloha, záložka)? Vrací, jak se jí řekne."""
    if get(o, "S") and mu.ll_pdf_is_dict(get(o, "P")):
        return SPEECH
    sub, of = name(get(o, "Subtype")), name(get(o, "Type"))
    if of == "Sig" or get(o, "ByteRange"):
        return SIGNED
    if sub == "Widget" or get(o, "FT"):
        return FIELD
    if sub and get(o, "Rect"):
        return LEAD if sub == "Link" else NOTE
    if of in ("Filespec", "F") or get(o, "EF"):
        return kind if kind == LEAD else FILE
    return LEAD if get(o, "Title") and get(o, "Parent") else OTHER if of == "Page" else None


def _texts(doc, live: set[int], skip: set[int] = frozenset(), only: tuple = (), go: Callable[[], bool] = lambda: True) -> Iterator[Text]:
    """Texty všech objektů, ke kterým se dá dojít, bez písem a barev. `live` = strany, které v dokumentu zůstanou, `skip` = objekty, do
    kterých se nejde, `only` = jen tyhle klíče dokumentu, `go` = občasný dotaz, jestli pokračovat (při něm okno žije: vykresluje se)."""
    root = get(mu.ll_pdf_trailer(_pdf(doc)), "Root")
    tops = [(get(root, k), KINDS.get(k, OTHER), root, (k,), root, k) for n in range(mu.ll_pdf_dict_len(root))
            if (k := name(mu.ll_pdf_dict_get_key(root, n))) not in CLOSED and k != "Metadata" and (not only or k in only)]
    seen, held, todo, steps = {number(root)}, [mu.ll_pdf_keep_obj(root)], [iter(tops)], 0
    try:                                                           # held = kudy se právě jde; bez podržení by ukazatele mohly zaniknout
        while todo:
            if (step := next(todo[-1], None)) is None:
                todo.pop()
                mu.ll_pdf_drop_obj(held.pop())
                continue
            if not (steps := steps + 1) % 500 and not go():
                return
            o, kind, owner, way, at, key = step
            if x := number(o):
                if x in seen or x in skip:
                    continue
                seen.add(x)
            if mu.ll_pdf_is_string(o):
                text = _certificate(doc, at) if kind == SIGNED and key == "Contents" else mu.ll_pdf_to_text_string(o)
                if text:
                    yield Text(at, key, text, kind, owner, way)
            elif mu.ll_pdf_is_array(o):
                held.append(mu.ll_pdf_keep_obj(o))
                todo.append(_inside_array(o, kind, owner, way))
            elif mu.ll_pdf_is_dict(o):
                if way[-1:] and (way[-1] in ("JS", "RC", "Metadata") or kind == SIGNED) and mu.ll_pdf_is_stream(o):
                    yield Text(at, key, (doc.xref_stream(x) or b"").decode("utf-8", "replace"), kind, owner, way)
                    continue
                if own := _owner(o, kind):
                    kind, owner, way = own, o, ()
                    if own == OTHER and x not in live:             # strana, která v dokumentu nezůstane
                        continue
                dead = own == SPEECH and get(o, "Pg") and number(get(o, "Pg")) not in live
                held.append(mu.ll_pdf_keep_obj(o))
                todo.append(_inside_dict(o, kind, owner, way, ("K",) if dead else ()))
    finally:
        for o in held:
            mu.ll_pdf_drop_obj(o)


def _inside_array(o, kind: str, owner, way: tuple) -> Iterator[tuple]:
    for n in range(mu.ll_pdf_array_len(o)):
        yield mu.ll_pdf_array_get(o, n), kind, owner, way, o, n


def _inside_dict(o, kind: str, owner, way: tuple, only: tuple) -> Iterator[tuple]:
    for n in range(mu.ll_pdf_dict_len(o)):
        k = name(mu.ll_pdf_dict_get_key(o, n))
        if k not in CLOSED and (not only or k in only):
            yield mu.ll_pdf_dict_get_val(o, n), kind if kind == SPEECH else KINDS.get(k, kind), owner, (*way, k), o, k


def _certificate(doc, sig) -> str:
    """Čitelný obsah podpisu: v certifikátu bývá jméno a e-mail toho, kdo podepsal."""
    said = re.search(r"/Contents\s*<([0-9A-Fa-f\s]+)>", doc.xref_object(number(sig)) if number(sig) else "")
    return bytes.fromhex(re.sub(r"\s", "", said[1])).rstrip(b"\0").decode("utf-8", "replace") if said else ""


def _told(t: Text, shown: set[int], dark: set[int]) -> bool:
    """Má tenhle text v hlášení vlastní řádek, nebo zmizí sám? `shown` = pole, o kterých už se ví, `dark` = začerněné strany."""
    sub = name(get(t.owner, "Subtype"))
    if sub == "Widget" or get(t.owner, "FT"):
        return number(t.owner) in shown and t.way[0] in ("V", "RV", "MK")
    if sub == "Link":
        return t.way in (("Contents",), ("A", "URI"), ("A", "F"), ("A", "F", "F"), ("A", "F", "UF"))
    if get(t.owner, "Rect"):
        unseen = sub == "FreeText" and mu.ll_pdf_to_int(get(t.owner, "F")) & HIDDEN
        return t.way in (("T",), ("Subj",)) or t.way == ("Contents",) and not unseen
    if t.kind == SPEECH and t.way[-1] in SPOKEN:                   # náhradní text začerněné strany maže redact._unspeak vždy
        return not get(t.owner, "Pg") or number(get(t.owner, "Pg")) in dark
    return t.way == ("Title",) and bool(get(t.owner, "Parent"))


def find(doc, live: set[int], hit: Ask, shown: set[int], gone: set[int], dark: set[int], whole: bool = True,
         go: Callable[[], bool] = lambda: True) -> list[str]:
    """Ve kterých skrytých údajích je text, na který odpoví `hit`. `gone` = poznámky a pole, které zmizí s pruhem; `whole` = z dokumentu
    se bere všechno, jinak jen strany s formulářem."""
    return list(dict.fromkeys(t.kind for t in _texts(doc, live, gone, () if whole else ("Pages", "AcroForm"), go)
                              if not _told(t, shown, dark) and hit(t.text, t.login)))


def clean(doc, hit: Ask, blocked: Callable[[str, bool], str]) -> None:
    """V sestaveném dokumentu nahradí údaj ve všech objektech. Jména, podle kterých se části hledají navzájem (cíl odkazu, pole), dostanou
    všude stejné náhradní, adresy se vyprázdní, vlastnosti obrázku a formátovaná kopie poznámky zmizí celé."""
    live = {doc.page_xref(n) for n in range(doc.page_count)}
    texts = list(_texts(doc, live))
    if any(t.kind == SIGNED and hit(t.text, False) for t in texts):
        _drop_signatures(doc)
        texts = list(_texts(doc, live))
    first = 1 + max((int(t.text[len(SPARE):].split(".")[0]) for t in texts if re.fullmatch(SPARE + r"\d+(\.\w+)?", t.text)), default=0)
    names: dict[str, str] = {}
    trees, off = set(), []
    for t in (t for t in texts if hit(t.text, t.login)):
        last = t.way[-1]
        if last in ("RC", "Metadata"):
            off.append((t.at, last))
            continue
        if t.label:
            new = names.setdefault(t.text, f"{SPARE}{first + len(names)}{os.path.splitext(t.text)[1] if t.kind == FILE else ''}")
            trees |= {t.way[:2]} if last in ("Names", "Limits") else set()
        else:
            new = "" if last in ("URI", "Base", "F", "UF") else blocked(t.text, t.login)
        put = mu.ll_pdf_array_put_drop if isinstance(t.key, int) else mu.ll_pdf_dict_puts_drop
        put(t.at, t.key, mu.ll_pdf_new_text_string(new))
        if get(t.owner, "Rect") and mu.ll_pdf_to_int(get(t.owner, "F")) & HIDDEN:
            off.append((t.owner, "AP"))                            # vzhled skrytého pole nese tentýž text
    for at, key in off:                                            # až nakonec: ukazatele do smazaného by neplatily
        mu.ll_pdf_dict_dels(at, key)
    for a, b in trees:
        _sort_names(_pdf(doc), get(get(get(mu.ll_pdf_trailer(_pdf(doc)), "Root"), a), b))


def _drop_signatures(doc) -> None:
    """Po začernění podpis stejně neplatí. Zůstane po něm obrázek na straně, údaje a certifikáty ne."""
    catalog.unsign(doc)
    for x in [x for x, o in _objects(_pdf(doc), range(1, doc.xref_length())) if get(o, "ByteRange")]:
        doc.update_object(x, "<<>>")
    catalog.unset(doc, doc.pdf_catalog(), "Perms", "DSS")


def _sort_names(pdf, tree) -> None:
    """Seznam jmen znovu seřadí; programy v něm hledají půlením."""
    pairs, todo, seen = [], [tree], {0}
    while todo:
        node = todo.pop()
        if number(node) in seen - {0}:
            continue
        seen.add(number(node))
        row = _items(get(node, "Names"))
        pairs += zip(row[::2], row[1::2])
        todo += _items(get(node, "Kids"))
    flat = mu.ll_pdf_new_array(pdf, 2 * len(pairs))
    for pair in sorted(pairs, key=lambda p: mu.ll_pdf_to_text_string(p[0])):
        for o in pair:
            mu.ll_pdf_array_push(flat, o)
    for key in ("Kids", "Limits"):
        mu.ll_pdf_dict_dels(tree, key)
    mu.ll_pdf_dict_puts_drop(tree, "Names", flat)


def drop_private(doc) -> None:
    """Soukromá data programů, které PDF vyrobily (Illustrator v nich má celý původní dokument), ze všech stran; naše poznámka, že text je
    ze čtení skenu, zůstane."""
    for x, o in _objects(_pdf(doc), [doc.page_xref(n) for n in range(doc.page_count)]):
        piece = get(o, "PieceInfo")
        for key in [name(mu.ll_pdf_dict_get_key(piece, n)) for n in range(mu.ll_pdf_dict_len(piece))] if mu.ll_pdf_is_dict(piece) else ():
            if key != OWN_PIECE:
                mu.ll_pdf_dict_dels(piece, key)


# ---------- text strany, který se nekreslí ----------
def split(page, words: list) -> tuple[list, list]:
    """(slova na viditelné části strany, slova za ořezem a mimo papír)."""
    x0, y0, x1, y1 = pymupdf.Rect(page.rect * page.derotation_matrix).normalize()
    away = [w[2] <= x0 or w[0] >= x1 or w[3] <= y0 or w[1] >= y1 for w in words]
    return [w for w, a in zip(words, away) if not a], [w for w, a in zip(words, away) if a]


def behind(page, find_in: Callable[[list], list], layers: bool, words: list | None = None) -> list[pymupdf.Rect]:
    """Písmena údaje, která na straně vidět nejsou: za ořezem, mimo papír a s `layers` i ve vypnuté vrstvě. find_in(slova) vrátí nálezy
    jako `search.matches`; `words` = slova strany i s neviditelnými, když už jsou."""
    words = textfix.words(page, sort=False, **EVERYWHERE) if words is None else words
    away = split(page, words)[1]
    out = _spots(page, away, find_in) if away else []
    if layers:
        from .redact import _bare
        seen = {(w[4], round(w[0]), round(w[1])) for w in words}
        with _bare(page) as copy:
            more = [w for w in textfix.words(copy, sort=False, **EVERYWHERE) if (w[4], round(w[0]), round(w[1])) not in seen]
            out += _spots(copy, more, find_in)
    return out


def _spots(page, words: list, find_in: Callable[[list], list]) -> list[pymupdf.Rect]:
    """Středy písmen nálezů: podle nich je MuPDF smaže a sousedních se nedotkne."""
    boxes = [r for place in search.places(page, words, find_in(words)) for r in place]
    out = []
    for w, own in zip(words, search.letters(page, words, boxes) if boxes else ()):
        for q in map(pymupdf.Rect, own or [w[:4]]):
            mid = (q.tl + q.br) / 2
            if any(mid in b for b in boxes):
                part = (q.width / 8, q.height / 8) if own else (q.width / 2.2, q.height / 8)
                out.append(pymupdf.Rect(mid, mid) + (-part[0], -part[1], *part))
    return out


def has_hidden_layer(doc) -> bool:
    return not all(catalog.layers(doc).values())


def erase(page, find_in: Callable[[list], list], layers: bool) -> None:
    """Smaže údaj v textu, který na straně vidět není. Bez pruhu: na jeho místě může být vidět něco jiného, a to se změnit nesmí."""
    from .redact import _sweep
    if not (spots := behind(page, find_in, layers)):
        return
    before = sorted("".join(w[4] for w in page.get_text("words")))
    leading.mend(page)
    _sweep(page, spots, images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE, text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    leading.mend(page)
    if behind(page, find_in, layers) or sorted("".join(w[4] for w in page.get_text("words"))) != before:
        raise RuntimeError(f"Na straně {page.number + 1} je začerněný údaj ještě v textu, který není vidět, a nejde smazat, aniž by se změnil "
                           "viditelný. Ulož jen s označenými pruhy, nebo nejdřív zapni vrstvu či zruš ořez a začerni ho tam.")
