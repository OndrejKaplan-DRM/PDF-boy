"""Měření převodu do Wordu a Excelu na vymyšlených dokumentech se známou pravdou (tests/ocr_cases.py).

    python tests/conv_bench.py [--poskozeni čistý,foto] [--out docs/PREVOD_MERENI.md] [--libreoffice]

Pro každý případ: kolik odstavců pravdy je v .docx celých v jednom odstavci (ne rozsekaných Enterem), kolik tabulek
má správný tvar (řádky × sloupce) a kolik buněk přesně sedí, kolik čísel z tabulek je v .xlsx uložených jako číslo
se správnou hodnotou, a zda .docx i .xlsx otevře python-docx/openpyxl (s --libreoffice i LibreOffice)."""
from __future__ import annotations

import argparse
import io
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from difflib import SequenceMatcher

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFAULT = "zdroj s textem,čistý sken,150 DPI,foto na stole,vybledlé,kopie kopie"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).replace(" ", " ").replace("–", "-").replace("—", "-")
    return " ".join(s.split())


def paragraphs_ok(truth, doc) -> tuple[int, int]:
    """(celých odstavců, odstavců pravdy). Odstavec pravdy je celý, když ho jeden odstavec výstupu obsahuje
    s podobností ≥ 0,9 (chyby čtení jsou jinde – tady jde o rozsekání a slévání)."""
    from pdfboy.core.conv_model import Para
    rows = {norm(" ".join(r)) for _ruled, rows in truth.tables for r in rows}
    want = [norm(t) for t in truth.lines if norm(t) not in rows and len(t.split()) >= 4]
    got = [norm(b.text) for p in doc.pages for b in p.blocks if isinstance(b, Para)]
    ok = 0
    for w in want:
        best = max((SequenceMatcher(None, w, g).ratio() * min(1.0, len(g) / max(1, len(w))) for g in got), default=0)
        ok += best >= 0.9
    return ok, len(want)


def tables_ok(truth, doc) -> tuple[int, int, int, int]:
    """(tabulek se správným tvarem, tabulek pravdy, buněk přesně, buněk pravdy)."""
    got = doc.tables()
    shape = cells = total = 0
    for _ruled, rows in truth.tables:
        want = [[norm(c) for c in r] for r in rows]
        total += sum(len(r) for r in want)
        best, best_hit = None, -1
        for t in got:
            hit = sum(1 for i, r in enumerate(want) if i < len(t.rows) for j, c in enumerate(r)
                      if j < len(t.rows[i]) and norm(t.rows[i][j].text) == c)
            if hit > best_hit:
                best, best_hit = t, hit
        if best is None:
            continue
        shape += len(best.rows) == len(want) and best.ncols == max(len(r) for r in want)
        cells += best_hit
    return shape, len(truth.tables), cells, total


def xlsx_numbers(truth, xlsx: bytes) -> tuple[int, int]:
    """(čísel z tabulek pravdy, která jsou v .xlsx jako číslo se správnou hodnotou, čísel v pravdě)."""
    import openpyxl
    from pdfboy.core.conv_model import number
    want = [number(c) for _r, rows in truth.tables for r in rows for c in r]
    want = [v for v in want if v is not None]
    if not want:
        return 0, 0
    wb = openpyxl.load_workbook(io.BytesIO(xlsx))
    have = [c.value for ws in wb.worksheets for row in ws.iter_rows() for c in row if isinstance(c.value, (int, float))]
    ok = 0
    pool = list(have)
    for v in want:
        hit = next((h for h in pool if abs(h - v) < 1e-6), None)
        if hit is not None:
            pool.remove(hit)
            ok += 1
    return ok, len(want)


def opens(docx: bytes, xlsx: bytes, libre: bool) -> bool:
    import docx as pydocx
    import openpyxl
    pydocx.Document(io.BytesIO(docx))
    if xlsx:
        openpyxl.load_workbook(io.BytesIO(xlsx))
    if libre:
        with tempfile.TemporaryDirectory() as d:
            for name, data in (("a.docx", docx), ("b.xlsx", xlsx)):
                if not data:
                    continue
                p = os.path.join(d, name)
                open(p, "wb").write(data)
                r = subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", d, p], capture_output=True, timeout=120)
                if r.returncode or not os.path.exists(p.rsplit(".", 1)[0] + ".pdf"):
                    return False
    return True


def cases(only: list[str]):
    import ocr_cases
    seen = set()
    for name, kind, font, damage, truth, doc in ocr_cases.cases():
        key = (kind, font)
        if "zdroj s textem" in only and key not in seen:          # původní PDF s textem (bez OCR)
            seen.add(key)
            src = ocr_cases.KINDS[kind](ocr_cases.FONTS[font]).doc
            yield f"{kind} / {font} / zdroj s textem", kind, "zdroj s textem", truth, src
        if any(o in damage for o in only if o != "zdroj s textem"):
            yield name, kind, damage, truth, doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--poskozeni", default=DEFAULT)
    ap.add_argument("--out", default="")
    ap.add_argument("--libreoffice", action="store_true")
    a = ap.parse_args(argv)
    from pdfboy.core import conv_docx, conv_xlsx, convert
    only = [x.strip() for x in a.poskozeni.split(",") if x.strip()]
    rows = []
    with tempfile.TemporaryDirectory() as d:
        for name, kind, damage, truth, src in cases(only):
            path = os.path.join(d, "vstup.pdf")
            src.save(path)
            t = time.perf_counter()
            doc = convert.convert(path)
            dx, xx = conv_docx.to_bytes(doc), conv_xlsx.to_bytes(doc) if doc.tables() else b""
            p_ok, p_n = paragraphs_ok(truth, doc)
            s_ok, s_n, c_ok, c_n = tables_ok(truth, doc)
            n_ok, n_n = xlsx_numbers(truth, xx) if xx else (0, sum(1 for _r, rs in truth.tables for r in rs for c in r if re.search(r"\d", c)))
            rows.append(dict(nazev=name, druh=kind, poskozeni=damage, odst=(p_ok, p_n), tab=(s_ok, s_n), bunky=(c_ok, c_n),
                             cisla=(n_ok, n_n), otevre=opens(dx, xx, a.libreoffice), varovani=len(doc.warnings()),
                             cas=round(time.perf_counter() - t, 1)))
            r = rows[-1]
            print(f"{name[:58]:58s} odst {p_ok}/{p_n} tab {s_ok}/{s_n} buňky {c_ok}/{c_n} čísla {n_ok}/{n_n} "
                  f"{'ok' if r['otevre'] else 'NEOTEVŘE'} {r['cas']} s", file=sys.stderr, flush=True)
    text = render(rows, a.libreoffice)
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    print(text)
    return 0


def _pct(pairs) -> str:
    a, b = sum(p[0] for p in pairs), sum(p[1] for p in pairs)
    return f"{100 * a / b:.1f} ({a}/{b})".replace(".", ",") if b else "—"


def render(rows: list[dict], libre: bool) -> str:
    out = ["# Měření převodu do Wordu a Excelu", "",
           "GENERATED by tests/conv_bench.py. Vymyšlené dokumenty se známou pravdou (tests/ocr_cases.py).", "",
           "| Poškození | Případů | Odstavce celé % | Tabulky se správným tvarem % | Buňky přesně % | Čísla v Excelu jako číslo % | Otevře Word/Excel"
           + (" + LibreOffice" if libre else "") + " | s/stranu |", "|---|---|---|---|---|---|---|---|"]
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(r["poskozeni"], []).append(r)
    for name, g in list(groups.items()) + [("všechny", rows)]:
        out.append(f"| {name} | {len(g)} | {_pct([r['odst'] for r in g])} | {_pct([r['tab'] for r in g])} | {_pct([r['bunky'] for r in g])} | "
                   f"{_pct([r['cisla'] for r in g])} | {sum(r['otevre'] for r in g)}/{len(g)} | {sum(r['cas'] for r in g) / len(g):.1f} |".replace(".", ",", 1))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.exit(main())
