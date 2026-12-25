"""Text k vložení jinam: řádky tištěné strany spojené zpátky do odstavců (kopírování z PDF nemá mít Enter na každém řádku)."""
from __future__ import annotations

import bisect
import re

import pymupdf

HYPHENS = ("-", "\u2010", "\u00ad")
ITEM = re.compile(r"^(?:[•▪■●◦‣\-–—*]|\(?[0-9]{1,3}[.)]|\(?[a-zA-Z][.)]|[IVXLC]+[.)])$")      # odrážka nebo číslo položky


def touching(a, b) -> bool:
    """Jsou dvě „slova“ na řádku ve skutečnosti jedno? Některá PDF mají mezeru u každého písmene s háčkem („společ nosti“).
    Měřeno na výročních zprávách: rozseknuté slovo má mezeru −0,02 až 0,01 výšky řádku, skutečná mezera je od 0,10 výš."""
    h = a[3] - a[1]
    return h > 0 and abs(a[1] - b[1]) < 0.3 * h and -0.05 * h <= b[0] - a[2] <= 0.04 * h


def in_order(words: list, matrix=None) -> list:
    """Slova, která jsou v souboru zapsaná až za ostatními (oprava textu, dopsaný údaj), vrátí na místo v řádku, kam patří očima.
    Ostatní pořadí nemění. matrix = otočení strany; řádky se porovnávají tak, jak jsou vidět."""
    rows: list[dict] = []
    for w in words:
        if not rows or (w[5], w[6]) != rows[-1]["key"]:
            rows.append({"key": (w[5], w[6]), "words": []})
        box = w[:4] if matrix is None else tuple((pymupdf.Rect(w[:4]) * matrix).normalize())
        rows[-1]["words"].append((box, w))
    if len(rows) < 2:
        return words
    mids: list[tuple[float, int]] = []                             # (střed řádku, pořadí) podle výšky na straně
    out: list[dict] = []
    moved = False
    for r in rows:
        b = r["words"][0][0]
        mid, h = (b[1] + b[3]) / 2, b[3] - b[1]
        at = bisect.bisect_left(mids, (mid - 0.25 * h, -1))
        home = None
        while h > 0 and at < len(mids) and mids[at][0] <= mid + 0.25 * h and home is None:
            line = out[mids[at][1]]
            home = _fits(line["words"], r["words"], h) if line["key"][0] != r["key"][0] else None
            if home is not None:
                line["words"] = home
            at += 1
        if home is not None:
            moved = True
            continue
        bisect.insort(mids, (mid, len(out)))
        out.append(r)
    if not moved:
        return words
    return [(*w[:5], r["key"][0], r["key"][1], n) for r in out for n, (_b, w) in enumerate(r["words"])]


def _fits(line: list, new: list, h: float) -> list | None:
    """Vloží slova new do mezer řádku line (nebo těsně před něj či za něj); None = nepatří tam."""
    first, last = line[0][0], line[-1][0]
    if not 0.7 * h < last[3] - last[1] < 1.43 * h or new[0][0][0] > last[2] + 0.6 * h or new[-1][0][2] < first[0] - 0.6 * h:
        return None
    got, tol = list(line), 0.15 * h
    for item in new:
        b = item[0]
        k = sum((x[0][0] + x[0][2]) < (b[0] + b[2]) for x in got)
        left, right = got[k - 1][0] if k else None, got[k][0] if k < len(got) else None
        if (left and left[2] > b[0] + tol) or (right and right[0] < b[2] - tol):
            return None                                            # překrývá se: jiný text, ne pokračování řádku
        if min(b[0] - left[2] if left else 1e9, right[0] - b[2] if right else 1e9) > 0.6 * h and not (left and right):
            return None
        got.insert(k, item)
    return got


def lines_of(words: list) -> list[dict]:
    """Slova (x0, y0, x1, y1, text, blok, řádek, …) → řádky v pořadí čtení."""
    out: list[dict] = []
    key = last = None
    for w in words:
        if (w[5], w[6]) != key:
            key = (w[5], w[6])
            out.append({"block": w[5], "x0": w[0], "y0": w[1], "x1": w[2], "y1": w[3], "words": []})
        ln = out[-1]
        ln["x0"], ln["y0"] = min(ln["x0"], w[0]), min(ln["y0"], w[1])
        ln["x1"], ln["y1"] = max(ln["x1"], w[2]), max(ln["y1"], w[3])
        if ln["words"] and touching(last, w):
            ln["words"][-1] += w[4]
        else:
            ln["words"].append(w[4])
        last = w
    return out


def _right(lines: list[dict], k: int) -> tuple[float, bool]:
    """Pravý okraj sloupce, ve kterém řádek k leží, a jestli je doložený i jiným řádkem než jím samým."""
    ln = lines[k]
    h = ln["y1"] - ln["y0"]
    mates = [m for m in lines if m["block"] == ln["block"]]
    if len(mates) < 3:                                             # blok na každý řádek zvlášť: okolní řádky se stejným začátkem
        mates = [m for m in lines[max(0, k - 12):k + 13] if abs(m["x0"] - ln["x0"]) <= 4 * h]
    right = max(m["x1"] for m in mates)
    return right, sum(m["x1"] > right - 3 * h for m in mates) > 1


def _follows(a: dict, b: dict, right: float, sure: bool) -> bool:
    """Pokračuje řádek b větou z řádku a? Ano, když a končí u pravého okraje sloupce a b začíná hned pod ním."""
    h = max(1.0, a["y1"] - a["y0"])
    if b["y0"] < a["y0"] + 0.3 * h or b["y0"] - a["y1"] > 0.7 * h or abs((b["y1"] - b["y0"]) - h) > 0.35 * h:
        return False
    if ITEM.match(b["words"][0]) or b["x0"] > a["x0"] + 6 * h or b["x0"] < a["x0"] - 6 * h:
        return False
    first = b["words"][0]
    if not sure and not first[:1].islower() and a["words"][-1][-1:] not in HYPHENS:
        return False                                               # adresa nebo nadpis: jediný dlouhý řádek nic nedokazuje
    room = right - a["x1"]                                         # kolik místa na řádku a zbylo
    return room < len(first) * 0.62 * h * 0.8 + 0.5 * h            # další slovo by se tam už nevešlo


def paragraphs(words: list) -> str:
    """Text slov jako odstavce: řádky téhož odstavce mezerou, slovo rozdělené na konci řádku dohromady."""
    lines = lines_of(words)
    out = ""
    for k, ln in enumerate(lines):
        text = " ".join(ln["words"])
        if not k:
            out = text
            continue
        prev = lines[k - 1]
        if _follows(prev, ln, *_right(lines, k - 1)):
            if out.endswith(HYPHENS) and text[:1].islower():
                out = out[:-1] + text
            else:
                out += " " + text
        else:
            gap = ln["y0"] - prev["y1"]
            out += ("\n\n" if ln["block"] != prev["block"] and gap > 0.7 * (prev["y1"] - prev["y0"]) else "\n") + text
    return out
