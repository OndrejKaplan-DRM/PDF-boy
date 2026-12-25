"""Druhý čtenář: uložený soubor projde pypdf, tedy jiný program než MuPDF, který ho vyrobil.

MuPDF ukáže jen to, k čemu vede cesta. Smazané strany a komentáře v souboru přesto zůstávaly (0.16.0 a 0.16.1) a vlastní testy je
neviděly, protože četly týmž čtenářem. Tady se čte každý objekt, který v souboru leží, i když na něj nic neukazuje."""
from __future__ import annotations

import logging
import re

import pypdf
from pypdf.generic import ByteStringObject, IndirectObject, StreamObject, TextStringObject

logging.getLogger("pypdf").setLevel(logging.CRITICAL)
HEX = re.compile(rb"<([0-9A-Fa-f\s]{4,})>")


def reader(path: str, password: str | None = None) -> pypdf.PdfReader:
    r = pypdf.PdfReader(path)
    if r.is_encrypted:
        assert r.decrypt(password or ""), "druhý čtenář soubor heslem neotevřel"
    return r


def objects(r: pypdf.PdfReader) -> list:
    """Všechny objekty souboru, i ty, na které nic neukazuje."""
    known = {(n, g) for g, rows in r.xref.items() for n in rows if n} | {(n, 0) for n in r.xref_objStm}
    return [r.get_object(IndirectObject(n, g, r)) for n, g in sorted(known)]


def _bytes(data: bytes) -> list[str]:
    """Bajty jako text: tak, jak jsou, i s řetězci zapsanými šestnáctkově (písmo je zapisuje po jednom nebo dvou bajtech)."""
    raw = [data] + [bytes.fromhex(h.decode("ascii")) for m in HEX.findall(data) for h in [re.sub(rb"\s", b"", m)] if len(h) % 2 == 0]
    return [b.decode(code, "replace") for b in raw for code in ("latin-1", "utf-8", "utf-16-be")]


def _said(o, out: list[str]) -> None:
    if isinstance(o, StreamObject):
        try:
            data = o.get_data()
        except Exception:                                          # obraz v podobě, kterou druhý čtenář neumí rozbalit
            data = o._data
        data = data if isinstance(data, bytes) else str(data).encode("latin-1", "replace")
        out += [data.decode("latin-1")] if o.get("/Subtype") == "/Image" else _bytes(data)
    if isinstance(o, dict):
        for k, v in o.items():
            out.append(str(k))
            _said(v, out)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _said(v, out)
    elif isinstance(o, (ByteStringObject, bytes)):
        out += _bytes(bytes(o))
    elif isinstance(o, (TextStringObject, str)):
        out.append(str(o))


def everything(path: str, password: str | None = None) -> str:
    """Všechen text, který v souboru leží: obsah proudů, řetězce i jména, z objektů dosažitelných i zapomenutých."""
    r, out = reader(path, password), []
    for o in objects(r):
        _said(o, out)
        if isinstance(o, dict) and o.get("/Type") == "/Page":      # strana mimo strom stran: text poskládaný podle jejího písma
            page = pypdf.PageObject(r)
            page.update(o)
            out.append(page.extract_text() or "")
    _said(r.trailer, out)
    return "\n".join(out)


def pages(path: str, password: str | None = None) -> list[dict]:
    """Co druhý čtenář vidí na každé straně: text, komentáře, adresy odkazů, hodnoty polí a kolik míst čeká na začernění."""
    out = []
    for page in reader(path, password).pages:
        notes = [a.get_object() for a in page.get("/Annots", [])]
        kinds = {k: [a for a in notes if a.get("/Subtype") == k] for k in ("/Link", "/Widget")}
        out.append({"text": page.extract_text() or "", "otočení": page.rotation % 360,
                    "odkazy": sorted(str(a["/A"].get("/URI", "")) for a in kinds["/Link"] if "/A" in a),
                    "pole": sorted(str(a.get("/V", "")) for a in kinds["/Widget"] if a.get("/FT") != "/Sig"),
                    "značky": sum(a.get("/Subtype") == "/Redact" for a in notes),
                    "komentáře": sorted(str(a.get("/Contents", "")) for a in notes
                                        if a.get("/Subtype") not in ("/Link", "/Widget", "/Popup", "/Redact"))})
    return out
