"""Kopírování poznámek: komentář, razítko, podpis, kresba, text nebo značka začernění na jinou stranu i do jiného souboru.

Zkopírovaná poznámka je samostatné PDF o jedné straně, velké a otočené tak, jak byla strana vidět; poznámka na něm leží na svém
místě. Přenáší se jen to, co je vyjmenované tady: odkaz na stranu, na odpověď nebo na strom značek by do druhého souboru přinesl
i obsah prvního. Odpovědi, stav „hotovo“ a jméno autora zůstávají u originálu, protože kopii vložil někdo jiný jinam."""
from __future__ import annotations

import math
import weakref

import pymupdf

from . import catalog, comments, owners, paper, snap, steady

mu = pymupdf.mupdf
KINDS = ("Text", "FreeText", "Stamp", "Ink", "Line", "Square", "Circle", "Polygon", "PolyLine", "Redact")     # zvýraznění patří k textu pod sebou
KEYS = ("Type", "Subtype", "Rect", "Contents", "RC", "F", "C", "IC", "CA", "ca", "BM", "Subj", "DA", "DS", "Q", "IT", "Name", "Rotate",
        "Border", "BS", "BE", "RD", "L", "LE", "LL", "LLE", "LLO", "Cap", "CP", "CO", "CL", "Vertices", "QuadPoints", "InkList", "Measure",
        "OverlayText", "Repeat", "RO")
STREAM = {"/Form": ("Type", "Subtype", "FormType", "BBox", "Matrix", "Resources", "Group", "Length", "Filter", "DecodeParms"),
          "/Image": ("Type", "Subtype", "Width", "Height", "ColorSpace", "BitsPerComponent", "Intent", "ImageMask", "Mask", "SMask", "SMaskInData",
                     "Matte", "Decode", "Interpolate", "Length", "Filter", "DecodeParms")}
FREE = ~(pymupdf.PDF_ANNOT_IS_READ_ONLY | pymupdf.PDF_ANNOT_IS_LOCKED | pymupdf.PDF_ANNOT_IS_LOCKED_CONTENTS)
AS_IS = ("Text", "FreeText")                                       # ikona a text se na menší stranu nezmenšují
STEP = 12                                                          # o kolik bodů vedle, když na místě už stejná leží


def _pdf(doc):
    return pymupdf._as_pdf_document(doc)


def _numbers(doc, xref: int, key: str) -> list[float]:
    arr = mu.pdf_dict_gets(mu.pdf_new_indirect(_pdf(doc), xref, 0), key)
    return [mu.pdf_to_real(mu.pdf_array_get(arr, k)) for k in range(mu.pdf_array_len(arr))] if mu.pdf_is_array(arr) else []


def _put(doc, xref: int, key: str, nums) -> None:
    doc.xref_set_key(xref, key, "[" + " ".join(f"{v:.4f}".rstrip("0").rstrip(".") for v in nums) + "]")


def _int(doc, xref: int, key: str) -> int:
    kind, val = doc.xref_get_key(xref, key)
    return int(val) if kind == "int" else 0


def _look(doc, xref: int) -> int:
    """Číslo objektu se vzhledem poznámky, 0 = žádný nemá."""
    kind, val = doc.xref_get_key(xref, "AP/N")
    return int(val.split()[0]) if kind == "xref" else 0


def _move(doc, xref: int, m: pymupdf.Matrix) -> None:
    """Posune, otočí nebo zmenší poznámku maticí `m` (souřadnice v PDF před → po), i s kresbou a vzhledem."""
    k = math.hypot(m.a, m.b)
    turn = pymupdf.Matrix(round(m.a / k), round(m.b / k), round(m.c / k), round(m.d / k), 0, 0)

    def points(vals):
        pts = [pymupdf.Point(x, y) * m for x, y in zip(vals[::2], vals[1::2])]
        return [v for p in pts for v in (p.x, p.y)]
    old = pymupdf.Rect(_numbers(doc, xref, "Rect")).normalize()
    new = (old * m).normalize()
    if _int(doc, xref, "F") & pymupdf.PDF_ANNOT_IS_NO_ROTATE:
        at = pymupdf.Point(old.x0, old.y1) * m                     # ikona komentáře stojí vždy rovně a drží se levého horního rohu
        new, turn = pymupdf.Rect(at.x, at.y - old.height, at.x + old.width, at.y), pymupdf.Matrix(1, 1)
    for key in ("L", "CL", "Vertices", "QuadPoints"):
        if vals := _numbers(doc, xref, key):
            _put(doc, xref, key, points(vals))
    if vals := _numbers(doc, xref, "RD"):                          # o kolik je tvar menší než obdélník: vlevo, nahoře, vpravo, dole
        inner = (pymupdf.Rect(old.x0 + vals[0], old.y0 + vals[3], old.x1 - vals[2], old.y1 - vals[1]) * m).normalize()
        _put(doc, xref, "RD", (inner.x0 - new.x0, new.y1 - inner.y1, new.x1 - inner.x1, inner.y0 - new.y0))
    ink = mu.pdf_dict_gets(mu.pdf_new_indirect(_pdf(doc), xref, 0), "InkList")
    for n in range(mu.pdf_array_len(ink) if mu.pdf_is_array(ink) else 0):
        stroke = mu.pdf_array_get(ink, n)
        for j, v in enumerate(points([mu.pdf_to_real(mu.pdf_array_get(stroke, j)) for j in range(mu.pdf_array_len(stroke))])):
            mu.pdf_array_put(stroke, j, mu.pdf_new_real(v))
    _put(doc, xref, "Rect", new)
    angle = round(math.degrees(math.atan2(turn.b, turn.a))) % 360
    if angle and (doc.xref_get_key(xref, "Rotate")[0] == "int" or doc.xref_get_key(xref, "Subtype")[1] == "/FreeText"):
        doc.xref_set_key(xref, "Rotate", str((_int(doc, xref, "Rotate") + angle) % 360))
    if angle and (look := _look(doc, xref)):
        _put(doc, look, "Matrix", pymupdf.Matrix(*(_numbers(doc, look, "Matrix") or (1, 0, 0, 1, 0, 0))) * turn)


def take(vdoc, row: int, xref: int) -> Clip | None:
    """Zkopíruje poznámku ze strany. None = tahle se nepřenáší (zvýraznění textu, příloha, pole, odkaz)."""
    page = vdoc.load(row)
    if next((a.type[1] for a in comments.shown(page) if a.xref == xref), None) not in KINDS:
        return None
    src, out = _pdf(page.parent), pymupdf.open()
    w, h = vdoc.page_size(row)
    sheet = out.new_page(width=w, height=h)
    old, body = mu.pdf_new_indirect(src, xref, 0), mu.pdf_new_dict(src, len(KEYS) + 1)
    for key in KEYS:
        val = mu.pdf_dict_gets(old, key)
        if not mu.pdf_is_null(val):
            mu.pdf_dict_puts(body, key, val)
    look = mu.pdf_dict_getp(old, "AP/N")
    if mu.pdf_is_dict(look) and not mu.pdf_is_stream(look):        # vzhled pro víc stavů: ten, který platí
        look = mu.pdf_dict_get(look, mu.pdf_dict_gets(old, "AS"))
    if mu.pdf_is_stream(look):
        shell = mu.pdf_new_dict(src, 1)
        mu.pdf_dict_puts(shell, "N", look)
        mu.pdf_dict_puts(body, "AP", shell)
    new = mu.pdf_to_num(mu.pdf_add_object(_pdf(out), mu.pdf_graft_object(_pdf(out), body)))
    out.xref_set_key(sheet.xref, "Annots", f"[{new} 0 R]")
    if flags := _int(out, new, "F"):
        out.xref_set_key(new, "F", str(flags & FREE))
    for x in range(1, out.xref_length()):                          # soukromá data programu a údaje fotky zůstanou doma
        if keep := STREAM.get(out.xref_get_key(x, "Subtype")[1]) if out.xref_is_stream(x) else None:
            catalog.unset(out, x, *(k for k in out.xref_get_keys(x) if k not in keep))
    _move(out, new, ~paper.to_pdf(page) * vdoc.to_view(row) * paper.to_pdf(sheet))
    clip = Clip(steady.tobytes(out, garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE))
    out.close()
    return clip


class Clip:
    """Zkopírovaná poznámka; vložit ji jde kolikrát kdo chce, i když se dokument, ze kterého je, mezitím zavře."""

    def __init__(self, data: bytes):
        self.doc = pymupdf.open("pdf", data)
        self.sheet = self.doc[0]
        self.known = weakref.WeakKeyDictionary()                   # otevřený soubor → (jeho dokument, vzor poznámky v něm)
        a = next(self.sheet.annots())
        self.xref, self.kind, self.rect = a.xref, a.type[1], pymupdf.Rect(a.rect)
        if not _look(self.doc, a.xref):                            # razítko uložené jen jménem („Schváleno“) si vzhled dokreslí
            a.update()

    def seat(self, source) -> int:
        """Nová poznámka v otevřeném souboru. Na každé straně má vlastní objekt i vlastní vzhled (D-108), obrázky a písma uvnitř jsou
        v něm jednou, ať se vloží kolikrát chce."""
        doc = source.doc
        have, first = self.known.get(source, (None, 0))
        if have is not doc:
            first = mu.pdf_to_num(mu.pdf_graft_object(_pdf(doc), mu.pdf_new_indirect(_pdf(self.doc), self.xref, 0)))
            self.known[source] = doc, first
        note, old = doc.get_new_xref(), _look(doc, first)
        doc.update_object(note, doc.xref_object(first, compressed=1, ascii=1))
        if old:
            look = doc.get_new_xref()
            doc.update_object(look, doc.xref_object(old, compressed=1, ascii=1))
            catalog.unset(doc, look, "Filter", "DecodeParms")
            doc.update_stream(look, doc.xref_stream(old), compress=1)
            doc.xref_set_key(note, "AP/N", f"{look} 0 R")
        return note


def _spot(vdoc, row: int, page, clip: Clip, at) -> pymupdf.Rect:
    """Kam poznámku posadit (jak je strana vidět): totéž místo jako na předloze, nebo středem na bod `at`."""
    view, (w, h) = vdoc.to_view(row), vdoc.page_size(row)
    r, sheet = clip.rect, clip.sheet.rect
    k = 1 if clip.kind in AS_IS else min(1, (w - 8) / max(1, r.width), (h - 8) / max(1, r.height))
    bw, bh = r.width * k, r.height * k
    mid = pymupdf.Point(at) * view if at is not None else pymupdf.Point((r.x0 + r.x1) / 2 / sheet.width * w, (r.y0 + r.y1) / 2 / sheet.height * h)
    x, y = mid.x - bw / 2, mid.y - bh / 2
    if at is not None or abs(w - sheet.width) > 1 or abs(h - sheet.height) > 1:    # stejně velká strana: přesně totéž místo, i přes okraj
        x, y = max(0, min(x, w - bw)), max(0, min(y, h - bh))
    taken = [(pymupdf.Rect(a.rect) * view).normalize() for a in comments.shown(page) if a.type[1] == clip.kind]
    for _ in range(40):
        if not any(abs(t.x0 - x) < 2 and abs(t.y0 - y) < 2 and abs(t.width - bw) < 2 for t in taken):
            break
        x, y = min(x + STEP, max(0, w - bw)), min(y + STEP, max(0, h - bh))
    return pymupdf.Rect(x, y, x + bw, y + bh)


def put(vdoc, rows, clip: Clip, at=None) -> dict[int, int]:
    """Vloží poznámku na strany `rows` jedním krokem, který jde vrátit: na totéž místo, kde byla na své straně, nebo středem na
    bod `at` (souřadnice strany). Kde už stejná leží, posune se kousek vedle, ať je vidět, že jsou dvě. Vrací {strana: poznámka}."""
    new, now = {}, pymupdf.get_pdf_str(pymupdf.get_pdf_now())
    with snap.edit(vdoc, "Vložení poznámky", rows, content=False) as ed:
        for row, page in ed.rows():
            source, to = vdoc.sources[vdoc.pages[row].src], _spot(vdoc, row, page, clip, at)
            k, x, doc = to.width / clip.rect.width if clip.rect.width else 1, clip.seat(source), source.doc
            holder = mu.pdf_new_indirect(_pdf(doc), page.xref, 0)
            if not mu.pdf_is_array(items := mu.pdf_dict_gets(holder, "Annots")):
                items = mu.pdf_new_array(_pdf(doc), 1)
                mu.pdf_dict_puts(holder, "Annots", items)
            mu.pdf_array_push(items, mu.pdf_new_indirect(_pdf(doc), x, 0))
            m = pymupdf.Matrix(1, 0, 0, 1, -clip.rect.x0, -clip.rect.y0) * pymupdf.Matrix(k, k) * pymupdf.Matrix(1, 0, 0, 1, to.x0, to.y0)
            _move(doc, x, ~paper.to_pdf(clip.sheet) * m * ~vdoc.to_view(row) * paper.to_pdf(page))
            doc.xref_set_key(x, "P", f"{page.xref} 0 R")
            doc.xref_set_key(x, "M", now)
            doc.xref_set_key(x, "CreationDate", now)
            if clip.kind == "Redact":
                doc.xref_set_key(x, "NM", f"({owners.BLACK}-{x})")
            new[row] = x
    return new
