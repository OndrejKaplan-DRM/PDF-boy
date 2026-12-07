"""Porovnání dvou verzí dokumentu po stranách: rozdíl textu (vizuální rozdíl kreslí okno)."""
from __future__ import annotations

import difflib

import pymupdf


def page_texts(doc: pymupdf.Document) -> list[str]:
    return [" ".join(doc[i].get_text("text").split()) for i in range(doc.page_count)]


def compare_docs(a: pymupdf.Document, b: pymupdf.Document) -> dict:
    """Vrací {"pairs": [(strana_a | None, strana_b | None, stav, podobnost)], "summary": text}.
    stav: „stejné“, „změněno“, „jen ve staré“, „jen v nové“. Strany se párují podle textu, takže
    vložená nebo vyřazená strana neposune celé porovnání."""
    ta, tb = page_texts(a), page_texts(b)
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
        summary = f"Text obou dokumentů je shodný ({len(ta)} stran)."
    else:
        summary = f"Změněných stran: {changed}, jen ve staré verzi: {only_a}, jen v nové verzi: {only_b}."
    return {"pairs": pairs, "summary": summary}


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
