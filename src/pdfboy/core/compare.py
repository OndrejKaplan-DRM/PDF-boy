"""Porovnání dvou verzí dokumentu po stranách: rozdíl textu (vizuální rozdíl kreslí okno)."""
from __future__ import annotations

import difflib
import hashlib
import re

import pymupdf


def page_texts(doc: pymupdf.Document) -> list[str]:
    return [" ".join(doc[i].get_text("text").split()) for i in range(doc.page_count)]


LOOK = 60            # šířka zmenšeného obrázku strany bez textu, podle kterého se hledá, co k čemu patří
SAME = 1.5           # průměrný rozdíl odstínu (0–255), do kterého to může být táž strana
FINE, STEP = 600, 70 # podrobné porovnání: šířka obrázku a rozdíl odstínu, jaký jiná komprese téhož skenu neudělá


def compare_docs(a: pymupdf.Document, b: pymupdf.Document) -> dict:
    """Vrací {"pairs": [(strana_a | None, strana_b | None, stav, podobnost)], "summary": text}.
    stav: „stejné“, „změněno“, „jen ve staré“, „jen v nové“. Strany se párují podle textu, takže
    vložená nebo vyřazená strana neposune celé porovnání."""
    ta, tb = page_texts(a), page_texts(b)
    scans = _name_scans(a, ta, b, tb)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    pairs: list[tuple] = []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op == "equal":
            pairs += [(a0 + k, b0 + k, "stejné", 1.0) for k in range(a1 - a0)]
        else:
            n = min(a1 - a0, b1 - b0)
            for k in range(n):
                ratio = difflib.SequenceMatcher(None, ta[a0 + k].split(), tb[b0 + k].split(), autojunk=False).ratio()
                pairs.append((a0 + k, b0 + k, "změněno", ratio))
            pairs += [(a0 + k, None, "jen ve staré", 0.0) for k in range(n, a1 - a0)]
            pairs += [(None, b0 + k, "jen v nové", 0.0) for k in range(n, b1 - b0)]
    changed = sum(1 for p in pairs if p[2] == "změněno")
    only_a = sum(1 for p in pairs if p[2] == "jen ve staré")
    only_b = sum(1 for p in pairs if p[2] == "jen v nové")
    if not (changed or only_a or only_b):
        summary = f"{'Dokumenty jsou shodné' if scans else 'Text obou dokumentů je shodný'} (počet stran: {len(ta)})."
    else:
        summary = f"Změněných stran: {changed}, jen ve staré verzi: {only_a}, jen v nové verzi: {only_b}."
    if scans:
        summary += f" Stran bez textu (skenů): {scans}, ty jsou porovnané jen podle vzhledu: táž strana naskenovaná znovu vyjde jako změněná a tečka nebo čárka uniknout může."
    return {"pairs": pairs, "summary": summary}


def _made_of(page) -> bytes:
    """Otisk toho, z čeho je strana složená (obsah a obrázky). Stejný otisk = stejná strana, bez kreslení. Strana
    s poznámkami nebo poli otisk nemá, ty vypadají pokaždé jinak."""
    if next(page.annots(), None) or next(page.widgets(), None):
        return b""
    doc, h = page.parent, hashlib.blake2b(repr((tuple(page.rect), page.rotation)).encode(), digest_size=16)
    h.update(page.read_contents())
    for x in sorted({im[0] for im in page.get_images(full=True)} | {form[0] for form in page.get_xobjects()}):
        h.update(re.sub(r"\d+ 0 R", "R", doc.xref_object(x, compressed=1)).encode())
        h.update(doc.xref_stream_raw(x))
    return h.digest()


def _gray(page, width: int) -> tuple[int, int, bytes]:
    k = width / max(1, page.rect.width)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(k, k), colorspace=pymupdf.csGRAY)
    return pix.width, pix.height, bytes(pix.samples)


def _same_scan(a, b) -> bool:
    """Je to týž sken, jen třeba jinak uložený? Jediná změněná číslice stačí, aby nebyl: hledá se místo, kde se odstín
    výrazně liší aspoň u tří sousedních bodů."""
    (w, h, x), (w2, h2, y) = _gray(a, FINE), _gray(b, FINE)
    if (w, h) != (w2, h2):
        return False
    if x == y:
        return True
    bad = {i for i, (p, q) in enumerate(zip(x, y)) if p - q > STEP or q - p > STEP}
    return not any(sum(j in bad for j in (i - 1, i + 1, i - w, i + w)) > 1 for i in bad)


def _name_scans(a: pymupdf.Document, ta: list[str], b: pymupdf.Document, tb: list[str]) -> int:
    """Strany bez textu dostanou místo textu jméno podle vzhledu, takže stejný sken je stejná strana a dva různé skeny
    nevyjdou jako shodné. Podrobně se porovnávají jen dvojice, které si jsou podobné už zmenšené. Vrací, kolik stran
    bez textu v obou dokumentech je."""
    known: list[tuple[int, int, bytes, object]] = []
    exact: dict[bytes, int] = {}
    n = 0
    for doc, texts in ((a, ta), (b, tb)):
        for i, t in enumerate(texts):
            if t:
                continue
            n += 1
            page = doc[i]
            made = _made_of(page)
            if made and made in exact:
                texts[i] = f"\0sken-{exact[made]}"
                continue
            w, h, data = _gray(page, LOOK)
            for k, (w0, h0, data0, page0) in enumerate(known):
                if (w0, h0) == (w, h) and sum(abs(x - y) for x, y in zip(data, data0)) <= SAME * len(data) and _same_scan(page0, page):
                    break
            else:
                k = len(known)
                known.append((w, h, data, page))
            exact[made] = k
            texts[i] = f"\0sken-{k}"
    return n


def word_diff(old: str, new: str) -> list[tuple[str, str]]:
    """Rozdíl dvou textů po slovech: [("=", text) | ("-", vypuštěno) | ("+", přidáno)]."""
    wa, wb = old.split(), new.split()
    out: list[tuple[str, str]] = []
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(("=", " ".join(wa[a0:a1])))
        else:
            if a1 > a0:
                out.append(("-", " ".join(wa[a0:a1])))
            if b1 > b0:
                out.append(("+", " ".join(wb[b0:b1])))
    return out
