"""Místa v PDF, kde jméno na straně nikdo neuvidí: pole, popisy pro čtečky, podpis, vrstva, ořez… Stavebnice pro testy začernění.
Všechna jména jsou vymyšlená."""
import unicodedata
from urllib.parse import unquote

import pymupdf

from pdfboy.core import annots, leftover, search
from pdfboy.core.vdoc import VDoc

NAME = pymupdf.get_pdf_str("Jan Pihovatý")
MAIL = "/S/URI/URI(mailto:jan.pihovaty@example.cz)"
BOLD = dict(fontname="hebo", encoding=pymupdf.TEXT_ENCODING_LATIN)


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", unquote(text)) if unicodedata.category(c) != "Mn").casefold()


def obj(d, text: str) -> int:
    x = d.get_new_xref()
    d.update_object(x, text)
    return x


def root(d, key: str, value: str) -> None:
    d.xref_set_key(d.pdf_catalog(), key, value)


def note(d, text: str, row: int = 1) -> int:
    x = obj(d, text)
    d.xref_set_key(d[row].xref, "Annots", f"[{x} 0 R]")
    return x


def field(d, text: str, row: int = 1, name: str = "pole1", rect: str = "72 600 300 620") -> int:
    x = note(d, f"<</Type/Annot/Subtype/Widget/FT/Tx/T({name})/Rect[{rect}]/P {d[row].xref} 0 R{text}>>", row)
    old = d.xref_get_key(d.pdf_catalog(), "AcroForm/Fields")[1].strip("[]") if d.is_form_pdf else ""
    font = obj(d, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    root(d, "AcroForm", f"<</Fields[{old} {x} 0 R]/DA(/Helv 10 Tf 0 g)/DR<</Font<</Helv {font} 0 R>>>>>>")
    return x


def tag(d, text: str, row: int = 1) -> None:
    top = d.get_new_xref()
    x = obj(d, f"<</Type/StructElem/S/Figure/P {top} 0 R/Pg {d[row].xref} 0 R/K 0{text}>>")
    d.update_object(top, f"<</Type/StructTreeRoot/K[{x} 0 R]>>")
    root(d, "StructTreeRoot", f"{top} 0 R")


def bookmark(d, text: str) -> None:
    top = d.get_new_xref()
    x = obj(d, f"<</Title(Kapitola)/Parent {top} 0 R{text}>>")
    d.update_object(top, f"<</Type/Outlines/First {x} 0 R/Last {x} 0 R/Count 1>>")
    root(d, "Outlines", f"{top} 0 R")


def photo(d) -> None:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20))
    pix.clear_with(200)
    x = d[1].insert_image(pymupdf.Rect(100, 200, 200, 300), pixmap=pix)
    d.xref_set_key(x, "Metadata", f"{stream(d, 'Foto: Jan Pihovatý', '<</Type/Metadata/Subtype/XML>>')} 0 R")


def stream(d, text: str, head: str = "<<>>") -> int:
    x = obj(d, head)
    d.update_stream(x, text.encode("utf-8"))
    return x


def signature(d) -> None:
    """Podpis, jak ho dělají skutečné programy: jméno je i v certifikátu a na údaje podpisu vede cesta také mimo pole."""
    cert = b"0\x82\x01\x0c\x0eJan Pihovat\xc3\xbd1\x0b\x00\xff" + bytes(40)
    sig = obj(d, f"<</Type/Sig/Filter/Adobe.PPKLite/ByteRange[0 1 2 3]/Contents<{cert.hex()}>/Name{NAME}>>")
    field(d, f"/FT/Sig/V {sig} 0 R")
    root(d, "Perms", f"<</DocMDP {sig} 0 R>>")
    root(d, "DSS", f"<</Certs[{stream(d, 'Jan Pihovatý')} 0 R]>>")


LEAD = "adresa nebo skript za tlačítkem či záložkou"
PLACES = {
    "skrytá hodnota pole": ("pole formuláře", lambda d: field(d, f"/F 2/V{NAME}")),
    "výchozí hodnota pole": ("pole formuláře", lambda d: field(d, f"/DV{NAME}")),
    "nápověda pole": ("pole formuláře", lambda d: field(d, f"/TU{NAME}")),
    "nabídka jmen": ("pole formuláře", lambda d: field(d, f"/FT/Ch/Ff 131072/Opt[(Eva Dvorkova){NAME}]/V(Eva Dvorkova)")),
    "jméno pole": ("pole formuláře", lambda d: field(d, "", name="Podpis_Pihovaty")),
    "tlačítko": (LEAD, lambda d: field(d, "/FT/Btn/Ff 65536/A<</S/SubmitForm/F(mailto:jan.pihovaty@example.cz)>>")),
    "skript tlačítka": (LEAD, lambda d: field(d, f"/FT/Btn/Ff 65536/A<</S/JavaScript/JS {stream(d, 'var kdo = "Jan Pihovatý";')} 0 R>>")),
    "druhá akce odkazu": (LEAD, lambda d: note(d, f"<</Subtype/Link/Rect[72 700 200 720]/A<</S/URI/URI(https://example.cz)/Next<<{MAIL}>>>>>>")),
    "adresa záložky": (LEAD, lambda d: bookmark(d, f"/A<<{MAIL}>>")),
    "popis obrázku": ("popis pro čtečky", lambda d: tag(d, f"/Alt{NAME}")),
    "název značky": ("popis pro čtečky", lambda d: tag(d, f"/T{NAME}")),
    "podpis": ("údaje podpisu", signature),
    "vrstva": ("název vrstvy", lambda d: d.add_ocg("Podpis Pihovatý")),
    "fotografie": ("vlastnosti obrázku", photo),
    "příloha": ("jméno přílohy", lambda d: d.embfile_add("Smlouva_Pihovaty.txt", b"nic", desc="Pro: Jan Pihovaty")),
    "číslování": ("označení stran", lambda d: root(d, "PageLabels", f"<</Nums[0<</S/D/P{NAME}>>]>>")),
    "článek": ("jiné údaje mimo stránky", lambda d: root(d, "Threads", f"[<</I<</Title{NAME}>>>>]")),
    "formátovaný komentář": ("poznámka", lambda d: note(d, "<</Subtype/Square/Rect[100 100 200 200]/RC(<p>Jan Pihovaty</p>)>>"))}


def paper(path: str, make=None, second: str = "Druhá strana beze jmena.") -> str:
    d = pymupdf.open()
    for text in ("Smlouva: Jan Pihovatý", second, "Konec."):
        d.new_page().insert_text((72, 100), text, **BOLD)
    if make:
        make(d)
    d.save(path)
    d.close()
    return path


def opened(path: str) -> VDoc:
    """Dokument s pruhem přes jméno na první straně."""
    v = VDoc.open(path)
    annots.redact_many(v, {0: [r for boxes in search.find_on_page(v.load(0), "Jan Pihovatý", exact=True) for r in boxes]})
    return v


def saved(vdoc, path: str, everywhere: bool = True) -> pymupdf.Document:
    vdoc.redact_clean = leftover.secrets(vdoc) if everywhere else []
    vdoc.save_as(path)
    return pymupdf.open(path)


def left(d) -> bool:
    """Je jméno ještě kdekoli v souboru: v objektech, v proudech nebo na straně, i mimo její viditelnou část?"""
    said = [d.xref_object(x) + "".join(str(d.xref_get_key(x, k)[1]) for k in d.xref_get_keys(x)) for x in range(1, d.xref_length())]
    said += [d.xref_stream(x).decode("utf-8", "replace") for x in range(1, d.xref_length()) if d.xref_is_stream(x)]
    said += [p.get_text(clip=pymupdf.INFINITE_RECT()) for p in d]
    return any("pihovat" in fold(s) or b"Pihovat".hex() in s.lower() for s in said)


# ---------- text, který se nekreslí ----------
BEHIND = ("ořez", "mimo papír", "vrstva")


def behind(d, how: str) -> None:
    p = d[1]
    if how == "ořez":
        p.insert_text((72, 40), "Záhlaví: Jan Pihovatý", **BOLD)
        p.set_cropbox(pymupdf.Rect(0, 60, 595, 842))
    elif how == "mimo papír":
        p.insert_text((700, 300), "Jan Pihovatý", **BOLD)
    else:
        p.insert_text((72, 300), "Schválil Jan Pihovatý", oc=d.add_ocg("Interní", on=False), **BOLD)
