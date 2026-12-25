"""Porovnání dvou verzí dokumentu po stranách: rozdíl textu (vizuální rozdíl kreslí okno)."""
from __future__ import annotations

import difflib

import pymupdf


def page_texts(doc: pymupdf.Document) -> list[str]:
    return [" ".join(doc[i].get_text("text").split()) for i in range(doc.page_count)]


LOOK = 60            # šířka zmenšeného obrázku strany bez textu
SAME = 1.5           # průměrný rozdíl odstínu (0–255), do kterého je to táž strana (jiná komprese téhož skenu)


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
        summary = f"{'Dokumenty jsou shodné' if scans else 'Text obou dokumentů je shodný'} ({len(ta)} stran)."
    else:
        summary = f"Změněných stran: {changed}, jen ve staré verzi: {only_a}, jen v nové verzi: {only_b}."
    if scans:
        summary += f" Stran bez textu (skenů): {scans}, ty jsou porovnané jen podle vzhledu; drobná změna v nich uniknout může."
    return {"pairs": pairs, "summary": summary}


def _name_scans(a: pymupdf.Document, ta: list[str], b: pymupdf.Document, tb: list[str]) -> int:
    """Strany bez textu dostanou místo textu jméno podle vzhledu (zmenšený obrázek), takže stejný sken je stejná strana
    a dva různé skeny nevyjdou jako shodné. Vrací, kolik stran bez textu v obou dokumentech je."""
    known: list[tuple[tuple[int, int], bytes]] = []
    n = 0
    for doc, texts in ((a, ta), (b, tb)):
        for i, t in enumerate(texts):
            if t:
                continue
            n += 1
            page = doc[i]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(LOOK / max(1, page.rect.width), LOOK / max(1, page.rect.width)),
                                  colorspace=pymupdf.csGRAY)
            size, data = (pix.width, pix.height), bytes(pix.samples)
            for k, (size0, data0) in enumerate(known):
                if size0 == size and sum(abs(x - y) for x, y in zip(data, data0)) <= SAME * len(data):
                    break
            else:
                k = len(known)
                known.append((size, data))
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
