"""Hledání textu: v dokumentu (s obdélníky nálezů) a napříč soubory ve složce.

Hledá se v proudu znaků složeném ze slov strany, ne po slovech: tak se najde i slovo rozdělené na konci řádku, slitky (ﬁ),
prostrkaný nadpis (S M L O U V A), háček uložený zvlášť a číslo psané s mezerou i bez ní (1 250,50 = 1250,50)."""
from __future__ import annotations

import math
import os
import unicodedata
from functools import lru_cache

import pymupdf

from . import textfix
from .flow import touching

LOOSE = set("ˇ´¨˚˘¸˝")              # háčky a čárky uložené jako samostatný znak
SOFT = "\u00ad"
HYPHENS = ("-", "\u2010", SOFT)
SAME_AS = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
                         "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u00a0": " ",
                         **dict.fromkeys("\u200b\u200c\u200d\u2060\ufeff")})   # znaky bez šířky se nehledají


def fold(s: str, accents: bool = True, case: bool = False) -> str:
    """Normalizace pro porovnání: bez diakritiky (accents=True) a bez rozdílu velikosti; slitky, tvrdé mezery a různé
    druhy pomlček a uvozovek se berou jako jejich běžná podoba."""
    s = s.translate(SAME_AS)
    if accents:
        s = "".join(c for c in unicodedata.normalize("NFKD", s) if unicodedata.category(c) != "Mn" and c not in LOOSE)
    else:
        s = unicodedata.normalize("NFKC", s)
    return s if case else s.casefold()


_letter = lru_cache(maxsize=8192)(fold)                             # proud se skládá po znacích, různých jich na straně bývá pár desítek


def _glued(left: str, right: str) -> bool:
    """Patří kusy čísla nebo data k sobě, i když je mezi nimi mezera? 1 250 · 12. 3. 2026 · 1 250,50"""
    return bool(left) and bool(right) and right[0].isdigit() and (left[-1].isdigit() or (left[-1] in ".," and left[:-1][-1:].isdigit()))


def stream(words: list, accents: bool = True, case: bool = False, hyphens: bool = False) -> tuple[str, list[tuple[int, int, int]]]:
    """Slova strany → (proud znaků, pro každý znak (číslo slova, místo znaku v něm, počet znaků slova)).
    hyphens=True ponechá spojovník na konci řádku (hledá se „Rakousko-Uhersko“)."""
    out: list[str] = []
    where: list[tuple[int, int, int]] = []
    prev = ""
    n = len(words)
    single = [len(w[4]) == 1 and w[4].isalpha() for w in words]
    for k, w in enumerate(words):
        text = w[4]
        same_line = k > 0 and (w[5], w[6]) == (words[k - 1][5], words[k - 1][6])
        if k:
            spaced = same_line and single[k] and single[k - 1] and ((k > 1 and single[k - 2]) or (k + 1 < n and single[k + 1]))
            broken = not same_line and len(prev) > 1 and prev[-1] in HYPHENS and text[:1].isalpha()
            if broken and not hyphens or prev[-1:] == SOFT:
                while out and where[-1][0] == k - 1 and out[-1] in ("-", SOFT):
                    out.pop()
                    where.pop()
            if not (spaced or broken or (same_line and (_glued(prev, text) or touching(words[k - 1], w)))):
                out.append(" ")
                where.append((k, 0, 0))
        for i, ch in enumerate(text):
            for c in _letter(ch, accents, case):
                if c == " " and _glued(text[:i], text[i + 1:]):    # úzká mezera v čísle: MuPDF na ní slovo nerozdělí
                    continue
                if c != SOFT or i == len(text) - 1:
                    out.append(c)
                    where.append((k, i, len(text)))
        prev = text
    return "".join(out), where


def _key(needle: str, accents: bool, case: bool) -> str:
    """Hledaný text ve stejné podobě, v jaké je proud."""
    parts = needle.split()
    out = ""
    for k, p in enumerate(parts):
        out += p if not k or _glued(parts[k - 1], p) else " " + p
    return fold(out, accents, case).strip()


def matches(words: list, needle: str, *, case: bool = False, whole: bool = False, accents: bool = False,
            number: bool = False) -> list[tuple[int, int, int, int]]:
    """Nálezy ve slovech: (první slovo, první znak v něm, poslední slovo, poslední znak v něm). whole: jen celá slova; number: celé
    číslo, písmena se ho dotýkat smí (IČ12345678)."""
    key = _key(needle, accents, case)
    if not key or not words:
        return []
    out, seen, more = [], set(), str.isdigit if number else str.isalnum
    whole = whole or number
    for hyphens in ((False, True) if "-" in key else (False,)):
        text, where = stream(words, accents, case, hyphens)
        at = text.find(key)
        while at >= 0:
            end = at + len(key) - 1
            if not whole or not (more(text[at - 1:at]) or more(text[end + 1:end + 2])):
                a, b = where[at], where[end]
                if (a[0], a[1]) not in seen:
                    seen.add((a[0], a[1]))
                    out.append((a[0], a[1], b[0], b[1]))
            at = text.find(key, at + 1 if whole else end + 1)
    return sorted(out)


def _parts(ch: str) -> bool:
    """Dělí MuPDF na tomhle znaku slova? Na úzkých mezerách (bývají v číslech) ne, ty patří do slova."""
    return ch <= " " or ch == "\u00a0" or "\u202a" <= ch <= "\u202e"


def _letters(page: pymupdf.Page) -> dict[int, list]:
    """Rámečky písmen slov strany s pořadím čtení, roztříděné po bodech výšky (ať se u slova neprochází celá strana)."""
    rows: dict[int, list] = {}
    n = 0
    for block in page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_WORDS)["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                for ch in span["chars"]:
                    if not _parts(ch["c"]):
                        b, n = ch["bbox"], n + 1
                        rows.setdefault(math.floor((b[1] + b[3]) / 2), []).append((n, b))
    return rows


def _own(letters: dict, w) -> list:
    """Rámečky písmen slova v pořadí čtení; prázdné = písmena na straně slovu neodpovídají (slitek, opravený text)."""
    x0, y0, x1, y1 = w[0] - 0.1, w[1] - 0.1, w[2] + 0.1, w[3] + 0.1
    got = [(n, b) for y in range(math.floor(y0), math.floor(y1) + 1) for n, b in letters.get(y, ())
           if x0 <= (b[0] + b[2]) / 2 <= x1 and y0 <= (b[1] + b[3]) / 2 <= y1]
    return [b for _n, b in sorted(got)] if len(got) == len(w[4]) else []


def letters(page: pymupdf.Page, words: list, near: list) -> list[list]:
    """Ke každému slovu rámečky jeho písmen (viz _own), když do něj zasahuje některý z obdélníků `near`; k ostatním nic."""
    hit = [any(r.x0 < w[2] and r.x1 > w[0] and r.y0 < w[3] and r.y1 > w[1] for r in near) for w in words]
    every = _letters(page) if any(hit) else {}
    return [_own(every, w) if h else [] for w, h in zip(words, hit)]


def _boxes(words: list, hit: tuple[int, int, int, int], letters: dict | None = None) -> list[pymupdf.Rect]:
    """Obdélníky nálezu, za každý řádek jeden. Část vodorovného slova se odměří podle počtu znaků; s `letters` přesně podle
    písmen v pořadí čtení (i na otočené straně), a kde to nejde, vezme se celé slovo, aby pod začerněním nezbylo písmeno."""
    first, c0, last, c1 = hit
    out: list[pymupdf.Rect] = []
    line = None
    for k in range(first, last + 1):
        w = words[k]
        r, n = pymupdf.Rect(w[:4]), max(1, len(w[4]))
        a, b = c0 if k == first else 0, c1 if k == last else n - 1
        if letters is not None:
            own = _own(letters, w)[a:b + 1] if a or b < n - 1 else []
            if own:
                r = pymupdf.Rect(min(q[0] for q in own), min(q[1] for q in own), max(q[2] for q in own), max(q[3] for q in own))
        elif r.width >= r.height * 0.8 and n > 1:
            step = r.width / n
            r = pymupdf.Rect(r.x0 + a * step, r.y0, r.x0 + (b + 1) * step if k == last else r.x1, r.y1)
        if (w[5], w[6]) == line:
            out[-1] |= r
        else:
            out.append(r)
            line = (w[5], w[6])
    return out


def find_on_page(page: pymupdf.Page, needle: str, *, case: bool = False, whole: bool = False,
                 accents: bool = False, exact: bool = False) -> list[list[pymupdf.Rect]]:
    """Nálezy na stránce; každý nález je seznam obdélníků (nález může přetéct přes řádek, pořád je to jeden nález).
    exact: okraje podle skutečných písmen (pomalejší, pro začernění). Otočená strana je potřebuje vždy: text na ní běží
    v jejích souřadnicích svisle nebo pozpátku a počet znaků by ukázal na opačný konec slova."""
    words = textfix.words(page, sort=False)                        # x0,y0,x1,y1,slovo,blok,řádek,pořadí
    return places(page, words, matches(words, needle, case=case, whole=whole, accents=accents), exact)


def places(page: pymupdf.Page, words: list, hits: list[tuple[int, int, int, int]], exact: bool = True) -> list[list[pymupdf.Rect]]:
    """Kde na straně leží nálezy ve slovech (`matches`): pro každý seznam obdélníků."""
    letters = _letters(page) if hits and (exact or page.rotation) else None
    return [_boxes(words, h, letters) for h in hits]


def snippet(page_text: str, needle: str, width: int = 60, accents: bool = True) -> str:
    """Kousek textu kolem prvního výskytu (pro seznam výsledků)."""
    words = [(0, 0, 0, 0, w, 0, n, 0) for n, ln in enumerate(page_text.splitlines()) for w in ln.split()]
    flat = " ".join(w[4] for w in words)
    hits = matches(words, needle, accents=accents) or matches(words, needle, accents=True)
    if not hits:
        return flat[:width * 2]
    first, _c0, last, _c1 = hits[0]
    pos = sum(len(w[4]) + 1 for w in words[:first])
    end = sum(len(w[4]) + 1 for w in words[:last + 1]) - 1
    a, b = max(0, pos - width), min(len(flat), end + width)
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
        hits = []
        for i in range(doc.page_count):
            page = doc[i]
            if matches(textfix.words(page, sort=False), needle, accents=accents):
                hits.append((i, snippet(textfix.text(page), needle, accents=accents)))
                if len(hits) >= max_hits:
                    break
        return hits
    finally:
        doc.close()
