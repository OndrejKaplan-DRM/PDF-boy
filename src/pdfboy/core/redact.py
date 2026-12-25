"""Začernění: nevratně odstraní přesně to, co pruh zakrývá, a nic jiného (D-074).

1. Kresba: pozadí, rámeček a čára, které pruh jen protíná a nemají pod ním vlastní tvar, zůstanou. Písmo převedené na křivky,
   podpis nebo čárový kód z čar se odstraní vždy celé.
2. Text: rozhoduje viditelná část písmene, ne jeho rámeček, takže nezmizí písmena na sousedním řádku.
3. Psaný text, vyplněná pole, poznámky (i s textem a autorem) a odkazy pod pruhem se odstraní také.
4. Skryté kopie obsahu: náhradní text značkovaného PDF, uložený náhled strany a soukromá data programu, který PDF vyrobil.
Nakonec se ověří, že pod pruhem nezbylo žádné písmeno; když ano, soubor se neuloží."""
from __future__ import annotations

import re

import pymupdf

from . import leading

COVER = 0.15        # písmeno se odstraní, když pruh zakrývá aspoň tuhle část jeho viditelné plochy
CORNERS = 4         # kolik konců čar a rohů obdélníků smí pod pruhem být, aby šlo jen o rámeček nebo linku


def _glyph(ch, size, d):
    """(viditelná část písmene, malá ploška uvnitř něj). U šikmého textu je rámeček mnohem větší než písmeno, bere se střed."""
    b = pymupdf.Rect(ch["bbox"])
    ox, oy = ch["origin"]
    ux, uy = d[1], -d[0]                                     # směr „nahoru“ od účaří
    if abs(d[1]) < 0.01:
        y = sorted((oy + uy * 0.74 * size, oy - uy * 0.22 * size))
        t = sorted((oy + uy * 0.18 * size, oy + uy * 0.32 * size))
        m = 0.25 * b.width
        return pymupdf.Rect(b.x0, y[0], b.x1, y[1]), pymupdf.Rect(b.x0 + m, t[0], b.x1 - m, t[1])
    if abs(d[0]) < 0.01:
        x = sorted((ox + ux * 0.74 * size, ox - ux * 0.22 * size))
        t = sorted((ox + ux * 0.18 * size, ox + ux * 0.32 * size))
        m = 0.25 * b.height
        return pymupdf.Rect(x[0], b.y0, x[1], b.y1), pymupdf.Rect(t[0], b.y0 + m, t[1], b.y1 - m)
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    a, c = 0.35 * size, 0.05 * size
    return pymupdf.Rect(cx - a, cy - a, cx + a, cy + a) & b, pymupdf.Rect(cx - c, cy - c, cx + c, cy + c)


def _covered(page, bars, spaces=True):
    """Plošky uvnitř písmen, která některý pruh zakrývá: podle viditelné části, a pro jistotu i podle půlky rámečku
    (písmo s chybnou velikostí). Mezery se berou jen při mazání, vadné písmo se za ně umí vydávat; MuPDF si je i domýšlí."""
    out = []
    for block in page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                for ch in span["chars"]:
                    box = pymupdf.Rect(ch["bbox"])
                    if box.is_empty and ch["c"].strip():     # písmo bez rozměrů: rozhoduje bod na účaří
                        p = pymupdf.Point(ch["origin"])
                        if any(p in r for r in bars):
                            out.append(pymupdf.Rect(p.x - 0.5, p.y - 0.5, p.x + 0.5, p.y + 0.5))
                        continue
                    if box.is_empty or (not spaces and ch["c"] in " \u00a0"):
                        continue
                    ink, core = _glyph(ch, span["size"], line["dir"])
                    if any((not ink.is_empty and abs(ink & r) > COVER * abs(ink)) or abs(box & r) > 0.5 * abs(box)
                           for r in bars if box.intersects(r) or ink.intersects(r)):
                        mid = pymupdf.Rect(box.x0 + 0.4 * box.width, box.y0 + 0.4 * box.height, box.x1 - 0.4 * box.width, box.y1 - 0.4 * box.height)
                        out.append(core if box.contains(core) else mid)
    return out


def _hides(paths, r):
    """Mají kresby, které pruh jen protíná, pod ním vlastní tvar, ze kterého by šlo něco vyčíst? (křivka, nebo víc konců čar
    a rohů dohromady: sloupce grafu, písmena z čar). Čára, která pruhem jen prochází, je vidět po obou stranách a nic neprozradí."""
    ends = 0
    for path in paths:
        if not path["rect"].intersects(r) or r.contains(path["rect"]):
            continue
        for it in path["items"]:
            if it[0] == "c":
                xs, ys = [p.x for p in it[1:5]], [p.y for p in it[1:5]]
                if min(xs) < r.x1 and max(xs) > r.x0 and min(ys) < r.y1 and max(ys) > r.y0:
                    return True
                continue
            if it[0] == "l":
                pts = it[1:3]
            else:                                            # obdélník nebo čtyřúhelník
                q = it[1].quad if it[0] == "re" else it[1]
                pts = (q.ul, q.ur, q.ll, q.lr)
            ends += sum(1 for p in pts if r.x0 < p.x < r.x1 and r.y0 < p.y < r.y1)
            if ends > CORNERS:
                return True
    return False


def _over(a, bars):
    """Zasahuje obdélník pod některý pruh víc než o bod? (dotek na hraně se nepočítá)"""
    return any(min(a.x1, r.x1) - max(a.x0, r.x0) > 1 and min(a.y1, r.y1) - max(a.y0, r.y0) > 1 for r in bars)


SPOKEN = ("ActualText", "Alt", "E")                          # náhradní text značkovaného PDF: stejný obsah podruhé, pro předčítání
_SPOKEN = re.compile(rb"/(?:ActualText|Alt|E)\s*(?:\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>)", re.S)


def _unspeak(doc, pages: set[int]) -> None:
    """Smaže náhradní texty začerněných stran: v proudu strany a ve stromu značek (i bez údaje o straně)."""
    for n in pages:
        for x in {*doc[n].get_contents(), *(o[0] for o in doc[n].get_xobjects())}:
            raw = doc.xref_stream(x) or b""
            new = _SPOKEN.sub(b"", raw) if b"BDC" in raw else raw
            if new != raw:
                doc.update_stream(x, new)
        kind, val = doc.xref_get_key(doc[n].xref, "Resources/Properties")
        for name in re.findall(r"/([^\s/<>\[\]()]+)", val) if kind == "dict" else ():
            for key in SPOKEN:
                at = f"Resources/Properties/{name}/{key}"
                if doc.xref_get_key(doc[n].xref, at)[0] == "string":
                    doc.xref_set_key(doc[n].xref, at, "null")
    if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] == "null":
        return
    own = {f"{doc[n].xref} 0 R" for n in pages}
    for x in range(1, doc.xref_length()):
        try:
            doc.xref_get_key(x, "Type")
        except Exception:                                      # díra v číslování objektů (poškozený nebo dvakrát sloučený soubor)
            continue
        for key in SPOKEN:
            if doc.xref_get_key(x, key)[0] == "string":
                at = doc.xref_get_key(x, "Pg")
                if at[0] == "null" or at[1] in own:
                    doc.xref_set_key(x, key, "null")


def finalize_redactions(doc: pymupdf.Document) -> int:
    """Nevratně odstraní obsah pod značkami začernění a ověří, že pod nimi nic nezbylo.
    Vrací počet začerněných oblastí; při neúspěšném ověření vyhodí chybu (soubor se pak neuloží)."""
    total, done = 0, set()
    for page in doc:
        marks = list(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        bars = [pymupdf.Rect(a.rect) for a in marks]
        if not bars:
            continue
        for a in marks:
            page.delete_annot(a)
        # 1) psaný text, pole formuláře, poznámky a odkazy pod pruhem
        for w in list(page.widgets() or []):
            if _over(w.rect, bars):
                page.delete_widget(w)
        for a in list(page.annots() or []):
            if _over(a.rect, bars):
                page.delete_annot(a)
        for ln in page.get_links():
            if _over((pymupdf.Rect(ln["from"]) * page.derotation_matrix).normalize(), bars):   # odkazy jsou v otočené straně
                page.delete_link(ln)
        # 2) text strany: jen písmena, která pruh opravdu zakrývá
        cores = _covered(page, bars)
        leading.mend(page)
        if cores:
            for c in cores:
                page.add_redact_annot(c.quad, fill=False, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        # 3) obraz a kresba pod celým pruhem, pak černá plocha
        leading.mend(page)
        paths = page.get_drawings()
        secret = any(_hides(paths, r) for r in bars)
        for r in bars:
            page.add_redact_annot(r.quad, fill=(0, 0, 0), cross_out=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, text=pymupdf.PDF_REDACT_TEXT_NONE,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED if secret
                              else pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
        # 4) kopie obsahu mimo stranu: uložený náhled a soukromá data programu, který PDF vyrobil (Illustrator tam má celý originál)
        for key in ("Thumb", "PieceInfo"):
            if doc.xref_get_key(page.xref, key)[0] != "null":
                doc.xref_set_key(page.xref, key, "null")
        # 5) kontrola
        left = _covered(page, bars, spaces=False)
        if left:
            raise RuntimeError(f"Začernění na straně {page.number + 1} se nepodařilo ověřit: pod pruhem zbylo písmen: {len(left)}.")
        total += len(bars)
        done.add(page.number)
    if done:
        _unspeak(doc, done)
        if doc.xref_get_key(doc.pdf_catalog(), "PieceInfo")[0] != "null":
            doc.xref_set_key(doc.pdf_catalog(), "PieceInfo", "null")
    return total
