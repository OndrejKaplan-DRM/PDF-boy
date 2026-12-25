"""Přílohy uvnitř PDF, třeba ISDOC u faktury: seznam, obsah, přidání a odebrání (D-105).

Strom jmen se čte přímo, i rozvětvený (Kids). PyMuPDF v rozvětveném nevidí nic, takže by se takové přílohy při slučování tiše ztratily."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import pymupdf

from . import catalog, snap

mu = pymupdf.mupdf
RUNS = set("""exe com scr bat cmd ps1 vbs vbe js jse wsf wsh hta msi msp msc jar lnk url reg cpl dll pif scf inf appref-ms application gadget
iso img vhd vhdx chm docm xlsm pptm dotm xltm xlam ppam""".split())   # tyhle přípony umí něco spustit


@dataclass(frozen=True)
class Item:
    src: int                                                       # zdroj v dokumentu
    key: str                                                       # jméno ve stromu jmen („“ u připnuté na stranu)
    name: str                                                      # jméno souboru
    note: str                                                      # popis
    size: int
    data: int                                                      # objekt s obsahem
    row: int = -1                                                  # strana, na které je připnutá; -1 = patří celému dokumentu
    annot: int = 0

    @property
    def runs(self) -> bool:
        """Umí soubor po otevření něco spustit?"""
        return os.path.splitext(self.name)[1].lower().lstrip(".") in RUNS


def _n(name: str):
    return mu.pdf_new_name(name)


def _text(obj, *keys: str) -> str:
    return next((t for k in keys if (t := mu.pdf_dict_get_text_string(obj, _n(k)))), "")


def tree(doc) -> list[tuple[str, object]]:
    """Přílohy celého dokumentu jako (jméno ve stromu, popis souboru), ať je strom postavený jakkoli."""
    if not doc.is_pdf:
        return []
    found = mu.pdf_load_name_tree(pymupdf._as_pdf_document(doc), _n("EmbeddedFiles"))
    if not found.m_internal:
        return []
    return [(mu.pdf_to_name(mu.pdf_dict_get_key(found, i)), mu.pdf_dict_get_val(found, i)) for i in range(mu.pdf_dict_len(found))]


def clean_name(name: str, spare: str = "příloha") -> str:
    """Jméno souboru, které jde bezpečně zapsat: bez cesty, bez znaků, které Windows neumí, a bez vyhrazených jmen."""
    name = re.sub(r'[\x00-\x1f<>:"|?*\u200e\u200f\u202a-\u202e\u2066-\u2069]', "_", re.split(r"[\\/]", name)[-1]).strip(" .")
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name, re.I):
        name = "_" + name
    base, ext = os.path.splitext(name)
    return (base[:120] + ext[:20]) or spare


def _item(doc, src: int, key: str, spec, row: int = -1, annot: int = 0) -> Item | None:
    files = mu.pdf_dict_get(spec, _n("EF"))
    data = next((o for k in ("UF", "F", "Unix", "DOS", "Mac") if files.m_internal and (o := mu.pdf_dict_get(files, _n(k))).m_internal), None)
    if data is None or not mu.pdf_is_stream(data):
        return None                                                # odkaz na soubor mimo PDF, žádná příloha v něm není
    xref = mu.pdf_to_num(data)
    size = mu.pdf_to_int(mu.pdf_dict_getp(data, "Params/Size")) or len(doc.xref_stream(xref) or b"")
    return Item(src, key, clean_name(_text(spec, "UF", "F") or key), _text(spec, "Desc"), size, xref, row, annot)


def _sources(vdoc) -> list[int]:
    return sorted({p.src for p in vdoc.pages} | {0})


def items(vdoc) -> list[Item]:
    """Všechny přílohy: nejdřív ty, které patří dokumentu, potom připnuté na stranách."""
    out = []
    for s in _sources(vdoc):
        doc = vdoc.sources[s].doc
        out += [i for key, spec in tree(doc) if (i := _item(doc, s, key, spec))]
    for row, p in enumerate(vdoc.pages):
        doc = vdoc.sources[p.src].doc
        for xref, kind, _name in doc.page_annot_xrefs(p.index):
            if kind == pymupdf.PDF_ANNOT_FILE_ATTACHMENT:
                spec = mu.pdf_dict_get(mu.pdf_load_object(pymupdf._as_pdf_document(doc), xref), _n("FS"))
                if item := _item(doc, p.src, "", spec, row, xref) if mu.pdf_is_dict(spec) else None:
                    out.append(item)
    return out


def count(vdoc) -> int:
    """Kolik souborů patří celému dokumentu, i s těmi, které přijdou se stranami z jiných souborů (rychlé, stran se neptá)."""
    return sum(len(tree(vdoc.sources[s].doc)) for s in _sources(vdoc))


def portfolio(doc) -> bool:
    """Je to jen obal na soubory („PDF portfolio“)? Na jeho straně bývá jen zpráva, ať si člověk pořídí Acrobat."""
    return doc.is_pdf and doc.xref_get_key(doc.pdf_catalog(), "Collection")[0] != "null" and bool(tree(doc))


def read(vdoc, item: Item) -> bytes:
    return vdoc.sources[item.src].doc.xref_stream(item.data) or b""


# ---------- změny ----------
def _place(doc, key: str, inner: str = "") -> tuple[int, str]:
    """Kde v souboru leží hodnota z kořene dokumentu: (objekt, klíč v něm)."""
    kind, val = doc.xref_get_key(doc.pdf_catalog(), key)
    return (int(val.split()[0]), inner) if kind == "xref" else (doc.pdf_catalog(), f"{key}/{inner}".rstrip("/"))


def _changing(doc):
    """Objekty, které se se seznamem příloh mění: kořen, seznam a přílohy spojené s dokumentem (AF, u elektronických faktur)."""
    return lambda: {doc.pdf_catalog(), _place(doc, "Names")[0], _place(doc, "AF")[0]}


def _string(text: str) -> tuple[bytes, str]:
    """(klíč k řazení, zápis v PDF): strom jmen musí být seřazený podle bajtů."""
    raw = text.encode("ascii") if text.isascii() else b"\xfe\xff" + text.encode("utf-16-be")
    return raw, f"<{raw.hex().upper()}>"


def _write(doc, entries: list[tuple[str, int]]) -> None:
    """Zapíše celý strom znovu, naplocho a seřazený: [(jméno, objekt s popisem souboru)]."""
    at, key = _place(doc, "Names", "EmbeddedFiles")
    rows = sorted((*_string(name), xref) for name, xref in entries)
    if rows:
        doc.xref_set_key(at, key, "<</Names[" + " ".join(f"{text} {xref} 0 R" for _raw, text, xref in rows) + "]>>")
    else:
        catalog.unset(doc, at, key)


def _entries(doc) -> list[tuple[str, int]]:
    pdf = pymupdf._as_pdf_document(doc)
    return [(key, mu.pdf_to_num(spec) or mu.pdf_to_num(mu.pdf_add_object(pdf, spec))) for key, spec in tree(doc)]


def _embed(doc, name: str, data: bytes, note: str = "", when: str = "") -> int:
    """Uloží obsah do PDF a vrátí objekt s popisem souboru."""
    now = when or pymupdf.get_pdf_now()
    x = doc.get_new_xref()
    doc.update_object(x, f"<</Type/EmbeddedFile/Params<</Size {len(data)}/ModDate({now})>>>>")
    doc.update_stream(x, data, compress=1)
    spec = doc.get_new_xref()
    text = _string(name)[1]
    doc.update_object(spec, f"<</Type/Filespec/F{text}/UF{text}/EF<</F {x} 0 R/UF {x} 0 R>>" + (f"/Desc{_string(note)[1]}" if note else "") + ">>")
    return spec


def _free(name: str, used: set[str]) -> str:
    base, ext = os.path.splitext(name)
    new, k = name, 2
    while new in used:
        new, k = f"{base} ({k}){ext}", k + 1
    return new


def _home(vdoc) -> int:
    """Zdroj, ze kterého se při uložení skládá výsledek."""
    return vdoc.pages[0].src if vdoc.sources[0].synthetic else 0


def add(vdoc, name: str, data: bytes, note: str = "") -> str:
    """Přiloží soubor k dokumentu (jeden krok zpět). Vrací jméno, pod kterým v něm je; stejné jméno dostane číslo."""
    src = _home(vdoc)
    doc = vdoc.sources[src].doc
    with snap.edit_objects(vdoc, "Přidání přílohy", src, _changing(doc)):
        have = _entries(doc)
        name = _free(clean_name(name), {k for k, _x in have} | {i.name for i in items(vdoc)})
        _write(doc, [*have, (name, _embed(doc, name, data, note))])
    return name


def remove(vdoc, item: Item) -> bool:
    """Odebere přílohu (jeden krok zpět); při uložení zmizí i její obsah."""
    if item.row >= 0:
        from .annots import delete_annot                           # až tady: přílohy se načítají už při startu (skládání dokumentu)
        return delete_annot(vdoc, item.row, item.annot)
    doc = vdoc.sources[item.src].doc
    with snap.edit_objects(vdoc, "Odebrání přílohy", item.src, _changing(doc)) as ed:
        have = _entries(doc)
        _write(doc, [(k, x) for k, x in have if k != item.key])
        _unlink(doc, {x for k, x in have if k == item.key})
    return ed.result is not None


def _unlink(doc, gone: set[int]) -> None:
    """Faktura mívá přílohu zapsanou ještě jednou jako spojenou s dokumentem (AF); obsah by kvůli tomu v souboru zůstal."""
    linked = catalog.refs(doc, doc.pdf_catalog(), "AF")
    left = [x for x in linked if x not in gone]
    if left != linked:
        at, key = _place(doc, "AF")
        if key and not left:
            catalog.unset(doc, at, key)
        elif key:
            doc.xref_set_key(at, key, catalog.array(left))
        else:
            doc.update_object(at, catalog.array(left))


def copy(src, out) -> int:
    """Přílohy vloženého souboru přenese do výsledku (stejné jméno dostane pořadové číslo). Vrací jejich počet."""
    files = [(key, spec, item) for key, spec in tree(src) if (item := _item(src, 0, key, spec))]
    if not files:
        return 0
    have = _entries(out)
    for _key, spec, item in files:
        name = _free(item.name, {k for k, _x in have})
        when = _text(mu.pdf_dict_getp(spec, "EF/F/Params") if mu.pdf_dict_getp(spec, "EF/F/Params").m_internal else spec, "ModDate")
        have.append((name, _embed(out, name, src.xref_stream(item.data) or b"", item.note, when if when.isascii() else "")))
    _write(out, have)
    return len(files)
