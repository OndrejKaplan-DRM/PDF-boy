"""Hledání textu: v dokumentu (s obdélníky nálezů) a napříč soubory ve složce."""
from __future__ import annotations

import os
import unicodedata

import pymupdf

from . import textfix


def fold(s: str, accents: bool = True, case: bool = False) -> str:
    """Normalizace pro porovnání: bez diakritiky (accents=True) a bez rozdílu velikosti."""
    if accents:
        s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return s if case else s.casefold()


def find_on_page(page: pymupdf.Page, needle: str, *, case: bool = False, whole: bool = False,
                 accents: bool = False) -> list[list[pymupdf.Rect]]:
    """Nálezy na stránce; každý nález je seznam obdélníků (nález může přetéct přes řádek).
    Bez voleb se použije přesné hledání MuPDF; s volbami hledání po slovech."""
    needle = needle.strip()
    if not needle:
        return []
    if not (case or whole or accents) and not textfix.broken(page.parent):   # špatná mapa znaků: hledat v opraveném textu
        quads = page.search_for(needle, quads=True)
        hits: list[list[pymupdf.Rect]] = []
        for q in quads:                     # sousední kousky na navazujících řádcích patří k jednomu nálezu
            hits.append([q.rect])
        return hits
    words = textfix.words(page)             # x0,y0,x1,y1,slovo,blok,řádek,pořadí
    target = [fold(t, accents, case) for t in needle.split()]
    if not target:
        return []
    folded = [fold(w[4], accents, case) for w in words]
    hits = []
    n = len(target)
    for i in range(len(words) - n + 1):
        ok = True
        for k in range(n):
            w = folded[i + k]
            t = target[k]
            if whole:
                good = w.strip(".,;:!?()[]„“\"'") == t
            elif n == 1:
                good = t in w
            elif k == 0:
                good = w.endswith(t)
            elif k == n - 1:
                good = w.startswith(t)
            else:
                good = w == t
            if not good:
                ok = False
                break
        if ok:
            hits.append([pymupdf.Rect(words[i + k][:4]) for k in range(n)])
    return hits


def snippet(page_text: str, needle: str, width: int = 60, accents: bool = True) -> str:
    """Kousek textu kolem prvního výskytu (pro seznam výsledků)."""
    flat = " ".join(page_text.split())
    pos = fold(flat, accents).find(fold(needle, accents))
    if pos < 0:
        return flat[:width * 2]
    a = max(0, pos - width)
    b = min(len(flat), pos + len(needle) + width)
    return ("…" if a else "") + flat[a:b] + ("…" if b < len(flat) else "")


def list_pdfs(folder: str, recursive: bool = False) -> list[str]:
    out = []
    if recursive:
        for root, _dirs, files in os.walk(folder):
            out += [os.path.join(root, f) for f in files if f.lower().endswith(".pdf")]
    else:
        try:
            out = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".pdf")]
        except OSError:
            out = []
    return sorted(out, key=lambda p: p.lower())


def search_file(path: str, needle: str, *, accents: bool = True, max_hits: int = 200):
    """Vrací [(strana, úryvek)] pro jeden soubor; zaheslované a poškozené soubory přeskočí (vrátí None)."""
    try:
        doc = pymupdf.open(path)
    except Exception:
        return None
    try:
        if doc.needs_pass:
            return None
        key = fold(needle, accents)
        hits = []
        for i in range(doc.page_count):
            text = textfix.text(doc[i])
            if key in fold(" ".join(text.split()), accents):
                hits.append((i, snippet(text, needle, accents=accents)))
                if len(hits) >= max_hits:
                    break
        return hits
    finally:
        doc.close()
