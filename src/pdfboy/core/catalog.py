"""Co patří celému dokumentu, a ne jednotlivým stranám: přílohy, formulář, vrstvy, popisky stran, vlastnosti zobrazení.

Skládání stran v MuPDF (Document.select) si z kořene dokumentu nechá jen strany, záložky a vrstvy. Tady se zbytek před
skládáním schová a potom vrátí; z formuláře se vynechají pole, jejichž strany v dokumentu už nejsou (D-069)."""
from __future__ import annotations

import re

import pymupdf

mu = pymupdf.mupdf
REF = re.compile(r"(\d+) \d+ R\b")
# Klíče kořene, které nemluví o konkrétních stranách. Strom struktury (StructTreeRoot) hlídá MuPDF samo a OpenAction se
# vynechává schválně: odkazují na strany a obsah smazané strany by kvůli nim zůstal v souboru.
KEEP = ("AcroForm", "Metadata", "Lang", "ViewerPreferences", "PageMode", "PageLayout", "OutputIntents", "Extensions",
        "Version", "Collection", "AF")
NAMES = ("EmbeddedFiles", "JavaScript")


def _root(doc):
    return mu.pdf_dict_get(mu.pdf_trailer(pymupdf._as_pdf_document(doc)), mu.pdf_new_name("Root"))


def take(doc) -> dict:
    """Hodnoty kořene, které skládání stran zahodí (rovnou objekty MuPDF, ať se texty nepřevádějí tam a zpátky)."""
    root = _root(doc)
    got = {k: mu.pdf_dict_get(root, mu.pdf_new_name(k)) for k in KEEP}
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
def _refs(doc, xref: int, key: str) -> list[int]:
    kind, val = doc.xref_get_key(xref, key)
    if kind == "xref":
        val = doc.xref_object(int(val.split()[0]), compressed=1)
        return [int(x) for x in REF.findall(val)] if val.lstrip().startswith("[") else []
    return [int(x) for x in REF.findall(val)] if kind == "array" else []


def _array(xrefs: list[int]) -> str:
    return "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]"


def mend_form(doc) -> None:
    """Srovná odkazy mezi stranami a poli: každé políčko ví, na které straně leží (P), a skupina o něm ví (Kids). Vkládání
    stran v PyMuPDF údaj P maže a skládání stran v MuPDF pak políčka bez něj ze skupin vyhodí; přepínače vložené nebo
    zdvojené strany by přestaly být jedna otázka a soubor by už nešlo vložit do jiného."""
    if not doc.is_form_pdf:
        return
    for i in range(doc.page_count):
        at = doc.page_xref(i)
        for x in _refs(doc, at, "Annots"):
            if doc.xref_get_key(x, "Subtype")[1] != "/Widget":
                continue
            if doc.xref_get_key(x, "P")[1] != f"{at} 0 R":
                doc.xref_set_key(x, "P", f"{at} 0 R")
            kind, up = doc.xref_get_key(x, "Parent")
            if kind == "xref":
                kids = _refs(doc, int(up.split()[0]), "Kids")
                if x not in kids:
                    doc.xref_set_key(int(up.split()[0]), "Kids", _array([*kids, x]))


def insert_pages(out, doc, a: int, b: int, final: int) -> None:
    """insert_pdf, po kterém má zdroj zpátky svůj seznam polí. PyMuPDF ho při vkládání do dokumentu bez formuláře vymaže
    přímo ve zdroji, takže by další vložený kus i každé další uložení byly tiše bez polí."""
    kind, val = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    form = int(val.split()[0]) if kind == "xref" else 0
    saved = {k: doc.xref_get_key(form, k) for k in ("Fields", "CO")} if form else {}
    try:
        out.insert_pdf(doc, from_page=a, to_page=b, final=final)
    finally:
        for k, (kind, val) in saved.items():
            doc.xref_set_key(form, k, val if kind != "null" else "null")


def prune_form(doc) -> None:
    """Z formuláře vyřadí pole, jejichž strany v dokumentu nejsou. Odkaz z pole na stranu by jinak nechal v souboru
    i obsah smazané strany."""
    cat = doc.pdf_catalog()
    kind, val = doc.xref_get_key(cat, "AcroForm")
    form, prefix = (int(val.split()[0]), "") if kind == "xref" else (cat, "AcroForm/")
    fields = _refs(doc, form, prefix + "Fields")
    if not fields:
        return
    live: set[int] = set()
    for i in range(doc.page_count):
        live.update(_refs(doc, doc.page_xref(i), "Annots"))

    def keep(x: int, depth: int = 0) -> bool:
        kids = _refs(doc, x, "Kids")
        if not kids or depth > 20:
            return x in live or doc.xref_get_key(x, "Subtype")[1] != "/Widget"
        good = [k for k in kids if keep(k, depth + 1)]
        if len(good) != len(kids):
            doc.xref_set_key(x, "Kids", _array(good))
        return bool(good)

    good = [f for f in fields if keep(f)]
    if len(good) != len(fields):
        doc.xref_set_key(form, prefix + "Fields", _array(good))
    order = _refs(doc, form, prefix + "CO")
    if order:
        doc.xref_set_key(form, prefix + "CO", _array([x for x in order if x in live]))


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


def copy_attachments(src, out) -> int:
    """Přílohy vloženého souboru přenese do výsledku (stejné jméno dostane pořadové číslo). Vrací jejich počet."""
    n = 0
    try:
        names = src.embfile_names()
    except Exception:
        return 0
    for name in names:
        try:
            info, data = src.embfile_info(name), src.embfile_get(name)
            have, new, k = set(out.embfile_names()), name, 2
            while new in have:
                new, k = f"{name} ({k})", k + 1
            out.embfile_add(new, data, filename=info.get("filename") or name, ufilename=info.get("ufilename") or None,
                            desc=info.get("description") or info.get("desc") or None)
            n += 1
        except Exception:
            continue
    return n
