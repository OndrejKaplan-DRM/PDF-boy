"""Stejná velikost stran: obsah se zmenší nebo zvětší na nový list a nic se neořízne.

Strana se nepřevádí na obraz, jen se před její obsah zapíše zmenšení, takže text jde dál hledat, opravit i začernit. Poznámky,
odkazy a pole formuláře se přepočítají spolu s ním. Vzorky ve výplních mají měřítko vlastní a počítají ho od rohu listu, ne od zápisu
obsahu; strana proto dostane jejich upravené kopie. Co bylo za okrajem oříznuté strany, zůstane schované."""
from __future__ import annotations

import re
from collections import Counter

import pymupdf

from . import catalog, docinfo, goals, snap

SIZES = {"A4": (595.276, 841.89), "A3": (841.89, 1190.551), "A5": (419.528, 595.276), "Letter": (612.0, 792.0)}
SAME = 0.5          # rozdíl v bodech, který už za jinou velikost nepovažovat


def overview(vdoc, most: int = 4) -> str:
    """Jaké velikosti dokument má: „12× 210 × 297 mm (A4 na výšku), 1× 148 × 210 mm (A5 na výšku)“."""
    found = Counter(docinfo.format_name(*vdoc.page_size(r)) for r in range(vdoc.page_count)).most_common()
    rest = sum(n for _name, n in found[most:])
    return ", ".join(f"{n}× {name}" for name, n in found[:most]) + (f" a {rest}× jiné" if rest else "")


def unify(vdoc, rows, size, grow: bool = True) -> int:
    """Dá stranám velikost listu `size` (body); strana na šířku zůstane na šířku. grow=False: obsah menších stran se nezvětší,
    zůstane ve skutečné velikosti uprostřed listu. Vrátí, kolik stran se změnilo."""
    lo, hi = sorted(size)
    goal = {}
    for r in rows:
        w, h = vdoc.page_size(r)
        to = (hi, lo) if w > h else (lo, hi)
        if max(abs(w - to[0]), abs(h - to[1])) > SAME:
            goal[r] = to
    if not goal:
        return 0
    with snap.edit(vdoc, "Velikost stran", list(goal)) as ed:
        shift, moved = {}, {}                                                  # čísla objektů platí jen ve svém souboru
        for r, page in ed.rows():
            to, own = goal[r], moved.setdefault(vdoc.pages[r].src, set())
            shift[vdoc.pages[r][:2]] = _fit(page, to[::-1] if vdoc.pages[r].rot in (90, 270) else to, grow, own)
        goals.follow(vdoc, ed, shift)
    return len(shift)


def _fit(page, to, grow: bool, moved: set) -> goals.Shift:
    """Posadí stranu na list `to` (rozměr tak, jak ji ukazuje otočení uložené v souboru)."""
    doc, box = page.parent, page.rect
    k = min(to[0] / box.width, to[1] / box.height)
    if not grow:
        k = min(k, 1.0)
    before = goals.place(page)
    seen = (box * before).normalize()
    page.wrap_contents()                                                       # obsah po sobě nesmí nechat posun
    w, h = to[::-1] if page.rotation % 180 else to
    catalog.unset(doc, page.xref, "BleedBox", "TrimBox", "ArtBox", "UserUnit", "Thumb")
    for key in ("MediaBox", "CropBox"):
        doc.xref_set_key(page.xref, key, f"[0 0 {w:.3f} {h:.3f}]")
    after = goals.place(page)
    m = ~before * pymupdf.Matrix(k, 0, 0, k, (to[0] - k * box.width) / 2, (to[1] - k * box.height) / 2) * after
    put = pymupdf.TOOLS._insert_contents
    put(page, (f"q {m.a:.6f} 0 0 {m.d:.6f} {m.e:.4f} {m.f:.4f} cm "
               f"{seen.x0:.3f} {seen.y0:.3f} {seen.width:.3f} {seen.height:.3f} re W n\n").encode(), 0)
    put(page, b"\nQ\n", 1)
    _patterns(doc, page.xref, m)
    _annots(page, m, moved)
    return goals.Shift(before, after, m, seen, pymupdf.Rect(0, 0, w, h))


# ---------- vzorky ----------
def _patterns(doc, xref: int, m) -> None:
    """Kopie vzorků strany v novém měřítku. Prostředky bývají společné pro víc stran, proto se nemění na místě."""
    at = xref
    for _ in range(20):                                                        # prostředky se smějí dědit z nadřazeného uzlu
        kind, val = doc.xref_get_key(at, "Resources")
        if kind != "null" or doc.xref_get_key(at, "Parent")[0] != "xref":
            break
        at = int(doc.xref_get_key(at, "Parent")[1].split()[0])
    home, path = (int(val.split()[0]), "") if kind == "xref" else (at, "Resources/")
    kind, val = doc.xref_get_key(home, path + "Pattern")
    if kind == "null":
        return
    if kind == "xref":
        val = doc.xref_object(int(val.split()[0]), compressed=True)
    made = []
    for name, x in re.findall(r"/([^\s/<>\[\]()]+)\s*(\d+) 0 R", val):
        copy = doc.get_new_xref()
        doc.update_object(copy, "<<>>")
        doc.xref_copy(int(x), copy)
        kind, old = doc.xref_get_key(copy, "Matrix")
        own = pymupdf.Matrix(*(float(v) for v in re.findall(r"[-+]?\d*\.?\d+", old))) if kind == "array" else pymupdf.Matrix(1, 1)
        doc.xref_set_key(copy, "Matrix", "[" + " ".join(f"{v:.6f}" for v in own * m) + "]")
        made.append(f"/{name} {copy} 0 R")
    if not made:
        return
    if home != xref:                                                           # společné nebo zděděné: strana dostane vlastní
        own = doc.get_new_xref()
        doc.update_object(own, doc.xref_object(home, compressed=True) if not path else doc.xref_get_key(home, "Resources")[1])
        doc.xref_set_key(xref, "Resources", f"{own} 0 R")
        home, path = own, ""
    doc.xref_set_key(home, path + "Pattern", f"<<{' '.join(made)}>>")


# ---------- poznámky, odkazy, pole ----------
FONT_SIZE = re.compile(r"(\d*\.?\d+)(\s+Tf\b)")


def _annots(page, m, moved: set) -> None:
    mu = pymupdf.mupdf
    items = page._pdf_page().obj().pdf_dict_gets("Annots")
    for i in range(items.pdf_array_len()):
        a = items.pdf_array_get(i)
        num = a.pdf_to_num()
        if not a.pdf_is_dict() or (num and num in moved):                      # tentýž objekt na dvou stranách se posune jednou
            continue
        moved.add(num)
        if a.pdf_dict_gets("Subtype").pdf_to_name() == "Text":                 # lísteček má všude stejnou velikost, jen se posune
            box = a.pdf_dict_gets("Rect").pdf_to_rect()
            p = pymupdf.Point(box.x0, box.y1) * m
            a.pdf_dict_put_rect(mu.PDF_ENUM_NAME_Rect, mu.FzRect(p.x, p.y - (box.y1 - box.y0), p.x + box.x1 - box.x0, p.y))
            continue
        for key in ("Rect", "QuadPoints", "L", "Vertices", "CL"):
            _points(a.pdf_dict_gets(key), m)
        ink = a.pdf_dict_gets("InkList")
        for j in range(ink.pdf_array_len()):
            _points(ink.pdf_array_get(j), m)
        _lengths(a.pdf_dict_gets("RD"), m.a)
        style, border = a.pdf_dict_gets("BS"), a.pdf_dict_gets("Border")
        if style.pdf_dict_gets("W").pdf_is_number():
            style.pdf_dict_puts("W", mu.pdf_new_real(style.pdf_dict_gets("W").pdf_to_real() * m.a))
        if border.pdf_array_get(2).pdf_is_number():
            border.pdf_array_put(2, mu.pdf_new_real(border.pdf_array_get(2).pdf_to_real() * m.a))
        look = a.pdf_dict_get_inheritable(mu.PDF_ENUM_NAME_DA)                 # písmo pole: až se přepíše, ať sedí k novému rámečku
        if look.pdf_is_string():
            text = FONT_SIZE.sub(lambda f: f"{float(f[1]) * m.a:.4g}{f[2]}", look.pdf_to_text_string())
            a.pdf_dict_puts("DA", mu.pdf_new_text_string(text))


def _points(arr, m) -> None:
    mu = pymupdf.mupdf
    for j in range(0, arr.pdf_array_len() - 1, 2):
        p = pymupdf.Point(arr.pdf_array_get_real(j), arr.pdf_array_get_real(j + 1)) * m
        arr.pdf_array_put(j, mu.pdf_new_real(p.x))
        arr.pdf_array_put(j + 1, mu.pdf_new_real(p.y))


def _lengths(arr, k: float) -> None:
    for j in range(arr.pdf_array_len()):
        arr.pdf_array_put(j, pymupdf.mupdf.pdf_new_real(arr.pdf_array_get_real(j) * k))
