"""Co patří celému dokumentu, a ne jednotlivým stranám: přílohy, formulář, vrstvy, popisky stran, vlastnosti zobrazení.

Skládání stran v MuPDF (Document.select) si z kořene dokumentu nechá jen strany, záložky a vrstvy. Tady se zbytek před
skládáním schová a potom vrátí; z formuláře se vynechají pole, jejichž strany v dokumentu už nejsou (D-069)."""
from __future__ import annotations

import hashlib
import re

import pymupdf

mu = pymupdf.mupdf
REF = re.compile(r"(\d+) \d+ R\b")
# Klíče kořene, které nemluví o konkrétních stranách. Strom struktury (StructTreeRoot) hlídá MuPDF samo a OpenAction se
# vynechává schválně: odkazují na strany a obsah smazané strany by kvůli nim zůstal v souboru.
KEEP = ("AcroForm", "Metadata", "Lang", "ViewerPreferences", "PageMode", "PageLayout", "OutputIntents", "Extensions",
        "Version", "Collection", "AF", "URI")
NAMES = ("EmbeddedFiles", "JavaScript")


def _root(doc):
    return mu.pdf_dict_get(mu.pdf_trailer(pymupdf._as_pdf_document(doc)), mu.pdf_new_name("Root"))


def take(doc, whole: bool = True) -> dict:
    """Hodnoty kořene, které skládání stran zahodí (rovnou objekty MuPDF, ať se texty nepřevádějí tam a zpátky).
    Výtah stran (whole=False) si bere jen formulář: bez seznamu polí by se vyplněná pole při vložení výtahu jinam ztratila."""
    root = _root(doc)
    got = {k: mu.pdf_dict_get(root, mu.pdf_new_name(k)) for k in (KEEP if whole else ("AcroForm",))}
    if not whole:
        return {"root": {k: v for k, v in got.items() if v.m_internal}, "names": {}}
    names = mu.pdf_dict_get(root, mu.pdf_new_name("Names"))
    sub = {k: mu.pdf_dict_get(names, mu.pdf_new_name(k)) for k in NAMES} if names.m_internal else {}
    return {"root": {k: v for k, v in got.items() if v.m_internal}, "names": {k: v for k, v in sub.items() if v.m_internal}}


def put_back(doc, kept: dict, labels: list[dict]) -> None:
    root = _root(doc)
    for k, v in kept["root"].items():
        mu.pdf_dict_put(root, mu.pdf_new_name(k), v)
    if kept["names"]:
        names = mu.pdf_dict_get(root, mu.pdf_new_name("Names"))
        if not names.m_internal:
            names = mu.pdf_new_dict(pymupdf._as_pdf_document(doc), 2)
            mu.pdf_dict_put(root, mu.pdf_new_name("Names"), names)
        for k, v in kept["names"].items():
            mu.pdf_dict_put(names, mu.pdf_new_name(k), v)
    if "AcroForm" in kept["root"]:
        prune_form(doc)
    if labels:
        doc.set_page_labels(labels)


# ---------- formulář ----------
def existing(doc, text: str) -> list[int]:
    """Odkazy v zápisu objektu, jen na objekty, které v dokumentu jsou. Poškozený soubor odkazuje i na čísla, která v něm chybí,
    a dotaz na takové číslo by uložení zastavil chybou „bad xref“."""
    top = doc.xref_length()
    return [x for x in map(int, REF.findall(text)) if 0 < x < top]


def refs(doc, xref: int, key: str) -> list[int]:
    """Odkazy v seznamu pod klíčem, i když je seznam samostatný objekt."""
    kind, val = doc.xref_get_key(xref, key)
    if kind == "xref":
        val = doc.xref_object(at[0], compressed=1) if (at := existing(doc, val)) else ""
        kind = "array" if val.lstrip().startswith("[") else ""
    return existing(doc, val) if kind == "array" else []


def unset(doc, xref: int, *keys: str) -> None:
    """Smaže klíče objektu, i vnořené („AcroForm/XFA“). `xref_set_key(…, "null")` by je nechal zapsané prázdné a na prázdném
    rozměru strany nebo seznamu některé jiné programy spadnou."""
    mu = pymupdf.mupdf
    top = mu.pdf_new_indirect(pymupdf._as_pdf_document(doc), xref, 0)
    for key in keys:
        path, _, last = key.rpartition("/")
        at = mu.pdf_dict_getp(top, path) if path else top
        if mu.pdf_is_dict(at):
            mu.pdf_dict_dels(at, last)


def array(xrefs: list[int]) -> str:
    return "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]"


def inherited(doc, xref: int, key: str) -> str:
    """Vlastnost pole; co nemá samo, má po skupině (Parent)."""
    for _ in range(20):
        kind, val = doc.xref_get_key(xref, key)
        if kind != "null":
            return val
        kind, val = doc.xref_get_key(xref, "Parent")
        if kind != "xref":
            break
        xref = int(val.split()[0])
    return "null"


def above(doc, xref: int) -> list[int]:
    """Pole nad polem (více políček jednoho pole má hodnotu společnou), od nejbližšího."""
    out: list[int] = []
    while len(out) < 20 and (kind := doc.xref_get_key(xref, "Parent"))[0] == "xref":
        out.append(xref := int(kind[1].split()[0]))
    return out


def unsigned(doc, xref: int) -> bool:
    """Prázdné pole pro elektronický podpis."""
    return inherited(doc, xref, "FT") == "/Sig" and inherited(doc, xref, "V") == "null"


def _xfa(doc) -> tuple[int, str] | None:
    """Kde jsou data formuláře Adobe XFA (objekt, klíč), nebo None."""
    kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    if kind not in ("xref", "dict"):
        return None
    at, key = (int(val.split()[0]), "XFA") if kind == "xref" else (doc.pdf_catalog(), "AcroForm/XFA")
    return (at, key) if doc.xref_get_key(at, key)[0] != "null" else None


def drop_xfa(doc) -> None:
    """Formulář z Adobe LiveCycle má hodnoty ještě podruhé (XFA) a Acrobat věří jim: po vyplnění by ukázal ty staré. Platit
    mají pole na stranách, tak se druhá kopie zahodí. S ní i pokyn, ať si Acrobat strany vykreslí z XFA sám."""
    found = _xfa(doc)
    if found:
        unset(doc, *found)
        unset(doc, doc.pdf_catalog(), "NeedsRendering")


def reader_only(doc) -> bool:
    """Formulář Adobe XFA, který umí ukázat jen Adobe Reader: strana v souboru je náhradní („Please wait…“) a žádné pole na ní
    není. Má-li formulář vedle XFA i obyčejná pole na stranách, jde číst i vyplnit jako každý jiný."""
    return bool(doc.is_pdf and _xfa(doc) and not has_widgets(doc, range(min(doc.page_count, 50))))


def unsign(doc) -> int:
    """Podepsaná pole změní na obyčejný obrázek (razítko): ve výtahu a ve sloučeném souboru už podpis platit nemůže a Acrobat by
    hlásil neplatný podpis, jako by s dokumentem někdo hýbal. Vzhled podpisu na straně zůstane. Vrací jejich počet."""
    n = 0
    for i in range(doc.page_count):
        for x in _widgets(doc, i):
            if inherited(doc, x, "FT") != "/Sig" or inherited(doc, x, "V") == "null":
                continue
            kind, up = doc.xref_get_key(x, "Parent")
            unset(doc, x, "FT", "V", "T", "Ff", "Parent", "MK", "DA", "Lock", "SV", "TU", "TM", "DV", "AA", "Kids")
            doc.xref_set_key(x, "Subtype", "/Stamp")
            if kind == "xref":
                up = int(up.split()[0])
                doc.xref_set_key(up, "Kids", array([k for k in refs(doc, up, "Kids") if k != x]))
            n += 1
    if n:
        kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
        at, prefix = (int(val.split()[0]), "") if kind == "xref" else (doc.pdf_catalog(), "AcroForm/")
        if kind in ("xref", "dict"):
            left = [f for f in refs(doc, at, prefix + "Fields") if doc.xref_get_key(f, "Subtype")[1] != "/Stamp"
                    and not (inherited(doc, f, "FT") == "/Sig" and doc.xref_get_key(f, "V")[0] != "null")]
            doc.xref_set_key(at, prefix + "Fields", array(left))
            unset(doc, at, prefix + "SigFlags")
    return n


def _widgets(doc, i: int) -> list[int]:
    return [x for x, kind, _n in doc.page_annot_xrefs(i) if kind == pymupdf.PDF_ANNOT_WIDGET]


def has_widgets(doc, rows) -> bool:
    return any(_widgets(doc, i) for i in rows)


def _list_fields(doc) -> bool:
    """Doplní dokumentu seznam polí, když ho nemá, a přitom na stranách pole jsou (výtah z formuláře do verze 0.14.0,
    některé cizí programy). Bez seznamu by insert_pdf pole mlčky vynechal."""
    tops: dict[int, None] = {}
    for i in range(doc.page_count):
        for x in _widgets(doc, i):
            for _ in range(20):
                kind, up = doc.xref_get_key(x, "Parent")
                if kind != "xref":
                    break
                x = int(up.split()[0])
            tops[x] = None
    if not tops:
        return False
    cat = doc.pdf_catalog()
    kind, val = doc.xref_get_key(cat, "AcroForm")
    if kind == "null":
        form = doc.get_new_xref()
        doc.update_object(form, "<<>>")
        doc.xref_set_key(cat, "AcroForm", f"{form} 0 R")
        kind, val = "xref", f"{form} 0 R"
    form, prefix = (int(val.split()[0]), "") if kind == "xref" else (cat, "AcroForm/")
    doc.xref_set_key(form, prefix + "Fields", array(list(tops)))
    return True


def mend_form(doc) -> None:
    """Srovná odkazy mezi stranami a poli: každé políčko ví, na které straně leží (P), a skupina o něm ví (Kids). Vkládání
    stran v PyMuPDF údaj P maže a skládání stran v MuPDF pak políčka bez něj ze skupin vyhodí; přepínače vložené nebo
    zdvojené strany by přestaly být jedna otázka a soubor by už nešlo vložit do jiného."""
    if not doc.is_form_pdf and not _list_fields(doc):
        return
    root, name = _root(doc), mu.pdf_new_name("AcroForm")
    form = mu.pdf_dict_get(root, name)
    if not mu.pdf_is_indirect(form):                               # vlastní objekt: jen u něj jde seznam po vložení vrátit
        mu.pdf_dict_put(root, name, mu.pdf_add_object(pymupdf._as_pdf_document(doc), form))
    for i in range(doc.page_count):
        at = doc.page_xref(i)
        for x in refs(doc, at, "Annots"):
            if doc.xref_get_key(x, "Subtype")[1] != "/Widget":
                continue
            if doc.xref_get_key(x, "P")[1] != f"{at} 0 R":
                doc.xref_set_key(x, "P", f"{at} 0 R")
            kind, up = doc.xref_get_key(x, "Parent")
            if kind == "xref":
                kids = refs(doc, int(up.split()[0]), "Kids")
                if x not in kids:
                    doc.xref_set_key(int(up.split()[0]), "Kids", array([*kids, x]))


def insert_pages(out, doc, a: int, b: int, final: int) -> None:
    """insert_pdf, po kterém má zdroj zpátky svůj seznam polí. PyMuPDF ho při vkládání do dokumentu bez formuláře vymaže
    přímo ve zdroji, takže by další vložený kus i každé další uložení byly tiše bez polí."""
    kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    form = int(val.split()[0]) if kind == "xref" else 0
    saved = {k: doc.xref_get_key(form, k) for k in ("Fields", "CO")} if form else {}
    start = out.page_count
    try:
        out.insert_pdf(doc, from_page=a, to_page=b, final=final, links=False)      # odkazy doplní links.carry
    finally:
        for k, (kind, val) in saved.items():
            doc.xref_set_key(form, k, val) if kind != "null" else unset(doc, form, k)
    for i in range(a, b + 1):
        _bring_replies(out, start + i - a, doc, i)


def _bring_replies(out, to: int, doc, page: int) -> None:
    """Doplní na vloženou stranu poznámky, které insert_pdf mlčky vynechá: odpovědi na komentáře a jejich stavy, seskupené značky
    („Nahradit text“ z Acrobatu je stříška a k ní přivázané přeškrtnutí) a poznámky zapsané přímo v seznamu strany, bez vlastního
    objektu (D-100)."""
    there = pymupdf._as_pdf_document(out)
    old = mu.pdf_dict_gets(mu.pdf_lookup_page_obj(pymupdf._as_pdf_document(doc), page), "Annots")
    new = mu.pdf_dict_gets(mu.pdf_lookup_page_obj(there, to), "Annots")
    notes = [mu.pdf_array_get(old, n) for n in range(mu.pdf_array_len(old))]
    notes = [o for o in notes if mu.pdf_is_dict(o) and mu.pdf_to_name(mu.pdf_dict_gets(o, "Subtype")) not in ("Link", "Popup", "Widget")]

    def up(o) -> int:
        return mu.pdf_to_num(mu.pdf_dict_gets(o, "IRT"))

    def copy(o):
        bare = mu.pdf_copy_dict(o)
        for key in ("IRT", "P", "Popup"):                            # odkazy ven z poznámky by s sebou vzaly celou stranu
            mu.pdf_dict_dels(bare, key)
        return mu.pdf_add_object(there, mu.pdf_graft_object(there, bare))

    mine: dict[int, object] = {}                                     # objekt ve zdroji → tatáž poznámka na vložené straně
    for n, o in enumerate(o for o in notes if not mu.pdf_dict_gets(o, "IRT").m_internal):
        if not mu.pdf_to_num(o):
            mu.pdf_array_put(new, n, copy(o))
        mine[mu.pdf_to_num(o)] = mu.pdf_array_get(new, n)
    rest = [o for o in notes if mu.pdf_dict_gets(o, "IRT").m_internal]
    while rest:
        ready = [o for o in rest if up(o) in mine] or rest           # na co se odpovídá, na straně není: zůstane aspoň sama
        for o in ready:
            note = copy(o)
            if up(o) in mine:
                mu.pdf_dict_puts(note, "IRT", mine[up(o)])
            mu.pdf_array_push(new, note)
            mine[mu.pdf_to_num(o)] = note
        rest = [o for o in rest if not any(o is r for r in ready)]


def prune_form(doc) -> None:
    """Z formuláře vyřadí pole, jejichž strany v dokumentu nejsou. Odkaz z pole na stranu by jinak nechal v souboru
    i obsah smazané strany."""
    cat = doc.pdf_catalog()
    kind, val = doc.xref_get_key(cat, "AcroForm")
    form, prefix = (int(val.split()[0]), "") if kind == "xref" else (cat, "AcroForm/")
    fields, order = refs(doc, form, prefix + "Fields"), refs(doc, form, prefix + "CO")
    if not fields and not order:
        return
    live: set[int] = set()
    for i in range(doc.page_count):
        live.update(refs(doc, doc.page_xref(i), "Annots"))

    def keep(x: int, depth: int = 0) -> bool:
        kids = refs(doc, x, "Kids")
        if not kids or depth > 20:                                 # prázdný seznam: políčka byla a jsou smazaná
            return x in live or (doc.xref_get_key(x, "Subtype")[1] != "/Widget" and doc.xref_get_key(x, "Kids")[0] != "array")
        good = [k for k in kids if keep(k, depth + 1)]
        if len(good) != len(kids):
            doc.xref_set_key(x, "Kids", array(good))
        return bool(good)

    good = [f for f in fields if keep(f)]
    if len(good) != len(fields):
        doc.xref_set_key(form, prefix + "Fields", array(good))
    if order:                                                      # pole s více políčky v seznamech stran samo není
        doc.xref_set_key(form, prefix + "CO", array([x for x in order if x in live or refs(doc, x, "Kids")]))


# ---------- popisky stran ----------
def labels(doc) -> list[tuple]:
    """Popisek každé strany jako (předpona, styl, číslo); prázdný seznam, když dokument popisky nemá."""
    try:
        rules = sorted(doc.get_page_labels(), key=lambda r: r["startpage"])
    except Exception:
        return []
    out: list[tuple] = []
    for i in range(doc.page_count if rules else 0):
        rule = next((r for r in reversed(rules) if r["startpage"] <= i), None)
        out.append(("", "D", i + 1) if rule is None else
                   (rule.get("prefix", ""), rule.get("style", ""), int(rule.get("firstpagenum") or 1) + i - rule["startpage"]))
    return out


def label_rules(per_page: list) -> list[dict]:
    """Popisky po stranách → co nejmíň pravidel. Strana bez popisku (z cizího souboru) dostane své pořadí."""
    out: list[dict] = []
    prev = None
    for i, lab in enumerate(per_page):
        prefix, style, num = lab if lab is not None else ("", "D", i + 1)
        if prev is None or (prefix, style) != prev[:2] or num != prev[2] + 1:
            out.append({"startpage": i, "prefix": prefix, "style": style, "firstpagenum": max(1, num)})
        prev = (prefix, style, num)
    return out


# ---------- vrstvy a přílohy vložených souborů ----------
def layers(doc) -> dict[str, bool]:
    """Vrstvy dokumentu: {jméno: je vidět}."""
    try:
        return {v.get("name", ""): bool(v.get("on")) for v in doc.get_ocgs().values()}
    except Exception:
        return {}


def adopt_layers(doc, since: int, states: dict[str, bool]) -> None:
    """Vrstvy, které přišly se vloženými stranami (objekty od čísla `since`), zapíše do dokumentu; skryté zůstanou skryté."""
    new = [x for x in range(since, doc.xref_length()) if doc.xref_get_key(x, "Type")[1] == "/OCG"]
    if not new:
        return
    cat = doc.pdf_catalog()
    if doc.xref_get_key(cat, "OCProperties")[0] == "null":
        doc.xref_set_key(cat, "OCProperties", "<</OCGs[]/D<</ON[]/OFF[]/Order[]>>>>")
    kind, val = doc.xref_get_key(cat, "OCProperties")
    at, prefix = (int(val.split()[0]), "") if kind == "xref" else (cat, "OCProperties/")
    off = [x for x in new if not states.get(doc.xref_get_key(x, "Name")[1], True)]
    for key, more in (("OCGs", new), ("D/Order", new), ("D/OFF", off)):
        if not more:
            continue
        kind, val = doc.xref_get_key(at, prefix + key)
        old = val.strip()[1:-1] if kind == "array" else ""
        doc.xref_set_key(at, prefix + key, "[" + old + " " + " ".join(f"{x} 0 R" for x in more) + "]")


# ---------- stejné obrázky ----------
def _digest(doc, xref: int, depth: int = 4) -> str:
    """Otisk objektu i s tím, na co odkazuje (barevný profil, maska); hlouběji než `depth` se bere jen číslo odkazu."""
    text = doc.xref_object(xref, compressed=1)
    if depth:
        text = REF.sub(lambda m: _digest(doc, int(m[1]), depth - 1), text)
    raw = doc.xref_stream_raw(xref) if doc.xref_is_stream(xref) else b""
    return hashlib.sha1(text.encode("utf-8", "replace") + b"|" + (raw or b"")).hexdigest()


def share_pictures(doc) -> None:
    """Stejné obrázky (zdvojené strany, hlavičky sloučených souborů) odkážou na tytéž barvy a masky, takže je úklid při uložení
    pozná jako jeden a soubor nenaroste. MuPDF porovnává odkazy podle čísla, ne podle obsahu."""
    alike: dict[tuple, list[int]] = {}
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_is_image(x):
                alike.setdefault(tuple(doc.xref_get_key(x, k)[1] for k in ("Width", "Height", "Length")), []).append(x)
        except Exception:                                          # díra v číslování objektů
            continue
    for same in alike.values():
        first: dict[str, int] = {}
        for x in same if len(same) > 1 else ():
            at = first.setdefault(_digest(doc, x), x)
            for key in doc.xref_get_keys(x) if at != x else ():
                kind, val = doc.xref_get_key(at, key)
                if kind == "xref":
                    doc.xref_set_key(x, key, val)
