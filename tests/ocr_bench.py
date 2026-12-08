"""Měření OCR na 120 zkušebních případech se známým textem (tests/ocr_cases.py).

    python tests/ocr_bench.py [--out docs/OCR_MERENI.md] [--json soubor] [--engines tess,win] [--limit N] [--jobs N] [--poskozeni foto]

Pro každý případ: kolik znaků, slov a čísel je přečteno správně, kolik řádků tabulek přesně sedí, jestli se přečetlo
razítko, kolik chyb program sám označil a kolik jich zůstalo „tichých“, a jaký semafor program ukázal."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STRIP = ".,;:()[]\"'„“"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).replace("–", "-").replace("—", "-").replace("μ", "µ")
    return " ".join(s.replace("\t", " ").split())


def levenshtein(a: str, b: str) -> int:
    try:
        from rapidfuzz.distance import Levenshtein
        return Levenshtein.distance(a, b)
    except ImportError:
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]


def tok(s: str) -> list[str]:
    return [t.strip(STRIP) for t in norm(s).split() if t.strip(STRIP)]


def is_num(t: str) -> bool:
    return any(c.isdigit() for c in t)


def measure(truth, res, layout, out_mod) -> dict:
    words = [w for w in res.words if w.kind == "text"]
    text = "\n".join(ln for ln in layout.page_text(res).split("\n") if not ln.startswith("[razítko]"))
    g, o = norm(truth.text()), norm(text)
    m = {"znaky": 100 * max(0.0, 1 - levenshtein(g, o) / max(1, len(g)))}
    tt, ot = tok(truth.text()), tok(text)
    sm = SequenceMatcher(None, tt, ot, autojunk=False)
    m["slova"] = 100 * sum(b.size for b in sm.get_matching_blocks()) / max(1, len(tt))
    tnum = Counter(t for t in tt if is_num(t))
    onum = Counter(t for t in ot if is_num(t))
    m["cisel"] = sum(tnum.values())
    m["cisla"] = 100 * sum((tnum & onum).values()) / max(1, m["cisel"])
    pool = Counter(tt) + Counter(tok(truth.stamp))                 # razítko na šedém skenu se čte s hlavním textem
    wrong = flagged = wnum = wnum_flag = 0
    silent = []
    for w in words:
        t = norm(w.text).strip(STRIP)
        if not t:
            continue
        if pool[t] > 0:
            pool[t] -= 1
            continue
        wrong += 1
        flagged += w.uncertain
        if is_num(t):
            wnum += 1
            wnum_flag += w.uncertain
            if not w.uncertain:
                silent.append(w.text)
    m.update(chyb=wrong, chyb_oznaceno=flagged, chyb_cisel=wnum, tiche_cisla=wnum - wnum_flag,
             vynechana_cisla=max(0, sum((tnum - onum).values()) - wnum),
             slov=len(words), nejistych=sum(w.uncertain for w in words),
             nejistych_cisel=sum(1 for w in words if w.uncertain and "číslo" in w.flags))
    rows_ok = rows_all = cells_ok = cells_all = 0
    got = layout.page_tables(res)
    got_rows = Counter(tuple(norm(c) for c in row if c.strip()) for t in got for row in t)
    got_cells = Counter(norm(c) for t in got for row in t for c in row if c.strip())
    for _ruled, rows in truth.tables:
        for row in rows:
            key = tuple(norm(c) for c in row if c.strip())
            rows_all += 1
            if got_rows[key] > 0:
                got_rows[key] -= 1
                rows_ok += 1
            for c in key:
                cells_all += 1
                if got_cells[c] > 0:
                    got_cells[c] -= 1
                    cells_ok += 1
    m["tab_radky"] = 100 * rows_ok / rows_all if rows_all else None
    m["tab_bunky"] = 100 * cells_ok / cells_all if cells_all else None
    if truth.stamp:
        st = Counter(tok(" ".join(w.text for w in res.words if w.kind == "razítko")))
        want = tok(truth.stamp)
        m["razitko"] = 100 * sum((Counter(want) & st).values()) / len(want)
        m["razitko_cislo"] = all(st[t] > 0 for t in want if re.fullmatch(r"\d{6,}", t))
    grade, why, stats = out_mod.grade(res)
    m.update(semafor=grade, proc=why, uhel=round(res.angle, 1), motory="+".join(res.engines), tiche_seznam=silent,
             neprecteno=round(res.unread, 3), razitek=res.stamps)
    return m


def run_group(args) -> list[dict]:
    """Jeden druh dokumentu × jedno písmo (všechna poškození) v jednom procesu – dokument se staví jen jednou."""
    first, count, engs, careful, only = args
    import ocr_cases
    from pdfboy.core import ocr, ocr_layout, ocr_out
    out = []
    for i, (name, kind, font, damage, truth, doc) in enumerate(ocr_cases.cases()):
        if not first <= i < first + count or (only and only not in damage):
            continue
        t = time.perf_counter()
        res = ocr.recognize_page(doc[0], careful=careful, engs=engs)
        m = measure(truth, res, ocr_layout, ocr_out)
        m.update(nazev=name, druh=kind, pismo=font, poskozeni=damage, cas=round(time.perf_counter() - t, 2))
        out.append(m)
        print(f"{i + 1:3d} {name[:60]:60s} znaky {m['znaky']:5.1f}  čísla {m['cisla']:5.1f}  {m['semafor']}", file=sys.stderr, flush=True)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--engines", default="tess")
    import ocr_cases
    per = len(ocr_cases.DAMAGE)
    total = per * len(ocr_cases.KINDS) * len(ocr_cases.FONTS)
    ap.add_argument("--limit", type=int, default=total)
    ap.add_argument("--poskozeni", default="", help="jen případy, jejichž poškození obsahuje tento text (např. „foto“)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--fast", action="store_true", help="jedno čtení (bez kontrolního)")
    a = ap.parse_args(argv)
    engs = tuple(a.engines.split(","))
    groups = [(i, min(per, a.limit - i), engs, not a.fast, a.poskozeni) for i in range(0, a.limit, per)]
    t = time.perf_counter()
    if a.jobs > 1 and len(groups) > 1:
        from multiprocessing import Pool
        with Pool(min(a.jobs, len(groups))) as pool:
            rows = [m for part in pool.map(run_group, groups) for m in part]
    else:
        rows = [m for g in groups for m in run_group(g)]
    meta = {"pripadu": len(rows), "motory": list(engs), "peclive": not a.fast, "cas_celkem": round(time.perf_counter() - t, 1)}
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"meta": meta, "rows": rows}, f, ensure_ascii=False, indent=1)
    import ocr_report
    text = ocr_report.render(rows, meta)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        print(ocr_report.summary(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
