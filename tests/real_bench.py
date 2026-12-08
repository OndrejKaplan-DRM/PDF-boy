"""Měření na skutečných dokumentech s ručně ověřenou pravdou (dokumenty i pravda jsou soukromé, do repa nepatří).

Použití:
  python tests/real_bench.py SLOŽKA [--spustit] [--show] [--jen d1,d5]

SLOŽKA obsahuje `dN.pdf` (nebo obrázek) a `dN.grid` s pravdou. S `--spustit` pustí PDF-boy (ocr + převod) do SLOŽKA/pdfboy/,
jinak čte výstupy, které tam už jsou: `dN.txt` (text z OCR), `dN (převod).docx`, `dN (převod).xlsx`. Stejně umí číst výstupy
jiného nástroje (`--vystupy SLOŽKA2`, např. OCR-boy), pokud mají stejná jména.

Formát pravdy `.grid` (UTF-8, jeden vizuální řádek dokumentu na řádek):
  `Hrubá mzda | 11 000 || Sociální zaměstnanec | 781`
  `||` odděluje skupiny vedle sebe (sloupce formuláře), `|` buňky ve skupině. Skupina se dvěma a více buňkami je dvojice
  popisek → hodnota (první buňka je popisek, ostatní hodnoty v pořadí). Řádek bez `|` je prostý text (odstavec, nadpis).
  Slovo, které je na snímku useknuté nebo nečitelné, do pravdy nepiš.

Co se počítá (výstup jen čísla, žádný obsah dokumentu, pokud nechceš `--show`):
  slova F1 a čísla (nezávisle na pořadí, normalizace jako ve skillu ocr-skeny), falešná čísla (v pravdě nejsou = tichá chyba),
  dvojice v textu (popisek a jeho hodnota na jednom řádku v pořadí), dvojice ve Wordu (řádek tabulky nebo odstavec),
  dvojice v Excelu (popisek a hodnota v jednom řádku listu, hodnota vpravo; čísla musí být uložená jako čísla).
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "src")


# ---------- normalizace (shodná s eval_ocr.py skillu ocr-skeny) ----------

def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s).replace(" ", " ").replace(" ", " ").replace("…", "...")
    s = "\n".join(l for l in s.splitlines() if not l.startswith(("===", "--- ke kontrole")))
    for _ in range(3):
        s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", s)
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"(?<=\d) (h\.|d\.|h|d)(?=\s|$)", r"\1", s)
    return s


def tokens(s: str) -> list[str]:
    out = []
    for t in norm_text(s).split():
        t = t.strip("|—_“”\"‘’'`[]{}")
        t = re.sub(r"\.{2,}$", "", t)
        if t and re.search(r"\w", t):
            out.append(t)
    return out


def is_num(t: str) -> bool:
    return bool(re.search(r"\d", t))


def as_number(s: str):
    """„11 000“, „11000“, „128,91“, „2 074 Kč“ → float; jinak None."""
    t = re.sub(r"\s*(Kč|CZK|EUR|€|%)$", "", norm_text(str(s)).strip()).replace(" ", "")
    if re.fullmatch(r"-?\d+(,\d+)?", t):
        return float(t.replace(",", "."))
    return None


# ---------- pravda ----------

def read_grid(path: str):
    text_lines, pairs = [], []
    for raw in open(path, encoding="utf-8-sig"):
        line = raw.rstrip("\n")
        if not line.strip():
            continue
        groups = [g.strip() for g in line.split("||")]
        flat = []
        for g in groups:
            cells = [c.strip() for c in g.split("|") if c.strip()]
            flat += cells
            if len(cells) >= 2:
                pairs.append((cells[0], cells[1:]))
        text_lines.append(" ".join(flat))
    return "\n".join(text_lines), pairs


# ---------- výstupy ----------

def docx_lines(path: str) -> list[list[str]]:
    import docx
    d = docx.Document(path)
    rows = []
    body = d.element.body
    for el in body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            t = "".join(x.text or "" for x in el.iter() if x.tag.endswith("}t"))
            if t.strip():
                rows.append([t])
        elif tag == "tbl":
            for tr in el.iter():
                if not tr.tag.endswith("}tr"):
                    continue
                cells = []
                for tc in tr:
                    if tc.tag.endswith("}tc"):
                        cells.append(" ".join("".join(x.text or "" for x in p.iter() if x.tag.endswith("}t"))
                                              for p in tc.iter() if p.tag.endswith("}p")).strip())
                rows.append(cells)
    return rows


def xlsx_rows(path: str) -> list[list]:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    rows = []
    for ws in wb.worksheets:
        for r in ws.iter_rows(values_only=True):
            if any(v not in (None, "") for v in r):
                rows.append(list(r))
    return rows


def _n(s) -> str:
    return " ".join(tokens(str(s)))


def pair_in_line(label: str, values: list[str], line: str) -> bool:
    L = _n(line)
    lab = _n(label)
    i = L.find(lab)
    if i < 0 or not lab:
        return False
    pos = i + len(lab)
    for v in values:
        vv = _n(v)
        j = L.find(vv, pos)
        if j < 0:
            return False
        pos = j + len(vv)
    return True


def pair_in_cells(label: str, values: list[str], row: list, need_numbers: bool) -> bool:
    lab = _n(label)
    cells = ["" if c is None else c for c in row]
    lnum = as_number(label)
    for k, c in enumerate(cells):
        if isinstance(c, (int, float)) and lnum is not None and abs(float(c) - lnum) < 1e-6:
            rest = cells[k + 1:]                                   # popisek je číslo (kód položky „440“) uložené jako číslo
        elif isinstance(c, str) and lab in _n(c):
            rest = [_n(c)[_n(c).find(lab) + len(lab):]] + cells[k + 1:]   # zbytek buňky s popiskem + buňky vpravo
        else:
            continue
        pos = 0
        ok = True
        for v in values:
            vnum = as_number(v)
            found = False
            while pos < len(rest):
                cell = rest[pos]
                pos += 1
                if cell in ("", None):
                    continue
                if vnum is not None and isinstance(cell, (int, float)) and abs(float(cell) - vnum) < 1e-6:
                    found = True
                    break
                if isinstance(cell, str) and _n(v) and _n(v) in _n(cell):
                    if need_numbers and vnum is not None and _n(cell) == _n(v):
                        found = False          # číslo uložené jako text: v Excelu se nedá počítat
                        break
                    found = True
                    break
            if not found:
                ok = False
                break
        if ok:
            return True
    return False


def score(grid: str, txt: str | None, docx_path: str | None, xlsx_path: str | None) -> dict:
    truth, pairs = read_grid(grid)
    r = {"pairs": len(pairs), "num_pairs": sum(1 for _, v in pairs if any(as_number(x) is not None for x in v))}
    if txt is not None:
        T, O = Counter(tokens(truth)), Counter(tokens(txt))
        hit = sum((T & O).values())
        tn = Counter({k: v for k, v in T.items() if is_num(k)})
        on = Counter({k: v for k, v in O.items() if is_num(k)})
        rec, prec = hit / max(1, sum(T.values())), hit / max(1, sum(O.values()))
        r.update(words=sum(T.values()), recall=rec, precision=prec, f1=2 * rec * prec / max(1e-9, rec + prec),
                 nums=sum(tn.values()), nums_found=sum((tn & on).values()), nums_false=sum((on - tn).values()),
                 missing=T - O, extra=O - T)
        lines = txt.splitlines()
        r["pairs_text"] = sum(1 for lab, v in pairs if any(pair_in_line(lab, v, l) for l in lines))
    if docx_path and os.path.exists(docx_path):
        rows = docx_lines(docx_path)
        r["pairs_docx"] = sum(1 for lab, v in pairs if any(pair_in_line(lab, v, " | ".join(row)) for row in rows))
        r["docx_tables_rows"] = sum(1 for row in rows if len(row) > 1)
    if xlsx_path and os.path.exists(xlsx_path):
        rows = xlsx_rows(xlsx_path)
        r["pairs_xlsx"] = sum(1 for lab, v in pairs if any(pair_in_cells(lab, v, row, True) for row in rows))
        r["xlsx_rows"] = len(rows)
    return r


def run_pdfboy(src: str, out: str) -> float:
    os.makedirs(out, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]
    dst = os.path.join(out, os.path.basename(src))
    if not os.path.exists(dst):
        import shutil
        shutil.copy(src, dst)
    env = dict(os.environ, PYTHONPATH=SRC)
    t = time.time()
    code = "import sys; from pdfboy.cli import main; sys.exit(main(sys.argv[1:]))"
    subprocess.run([sys.executable, "-c", code, "ocr", dst, "--nahradit", "--text", os.path.join(out, base + ".txt"),
                    "--bez-pdf"], env=env, capture_output=True)
    subprocess.run([sys.executable, "-c", code, "prevod", dst], env=env, capture_output=True)
    return time.time() - t


def run_inprocess(src: str, out: str, cache: str) -> float:
    """Totéž co run_pdfboy, ale v tomto procesu a s mezipamětí rozpoznávání (SLOŽKA/cache): při ladění rozvržení
    a převodu se OCR nepouští znovu. Mezipaměť smaž po každé změně v rozpoznávání (ocr*.py)."""
    import hashlib
    import pickle
    sys.path.insert(0, SRC)
    from pdfboy.core import convert, conv_docx, conv_xlsx, ocr, ocr_layout
    os.makedirs(out, exist_ok=True)
    os.makedirs(cache, exist_ok=True)
    real = getattr(ocr.recognize_page, "_real", ocr.recognize_page)

    def cached(page, **kw):
        imgs = page.get_images(full=True)
        h = hashlib.sha1(repr((page.rect, kw.get("careful", True))).encode())
        for im in imgs[:3]:
            h.update(page.parent.xref_stream_raw(im[0]) or b"")
        if not imgs:
            h.update(page.get_pixmap(dpi=50).samples)
        p = os.path.join(cache, h.hexdigest() + ".pkl")
        if os.path.exists(p):
            with open(p, "rb") as f:
                return pickle.load(f)
        res = real(page, **kw)
        keep = res.unwarp
        res.unwarp = None                      # funkce se do souboru uložit nedá; rozvržení ji nepotřebuje
        with open(p, "wb") as f:
            pickle.dump(res, f)
        res.unwarp = keep
        return res
    cached._real = real
    ocr.recognize_page = cached
    base = os.path.splitext(os.path.basename(src))[0]
    t = time.time()
    doc = convert.open_input(src)
    texts = []
    for pg in doc:
        if convert.needs_ocr(pg):
            work = pg
            if pg.get_text("words"):
                from pdfboy.core import ocr_out
                tmp = pymupdf_open()
                tmp.insert_pdf(doc, from_page=pg.number, to_page=pg.number)
                ocr_out.strip_text(tmp[0])
                work = tmp[0]
            texts.append(ocr_layout.page_text(cached(work)))
        else:
            texts.append(pg.get_text())
    with open(os.path.join(out, base + ".txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(texts))
    d = convert.convert(src)
    with open(os.path.join(out, base + " (převod).docx"), "wb") as f:
        f.write(conv_docx.to_bytes(d))
    xp = os.path.join(out, base + " (převod).xlsx")
    if os.path.exists(xp):
        os.remove(xp)
    if d.tables():
        with open(xp, "wb") as f:
            f.write(conv_xlsx.to_bytes(d))
    return time.time() - t


def pymupdf_open():
    import pymupdf
    return pymupdf.open()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("slozka")
    ap.add_argument("--spustit", action="store_true")
    ap.add_argument("--dev", action="store_true", help="v tomto procesu s mezipamětí OCR (SLOŽKA/cache); výstupy do SLOŽKA/dev")
    ap.add_argument("--vystupy", help="složka s výstupy (výchozí SLOŽKA/pdfboy)")
    ap.add_argument("--jen")
    ap.add_argument("--show", action="store_true", help="vypsat chybějící a navíc slova (obsah dokumentu! jen soukromě)")
    a = ap.parse_args(argv)
    out = a.vystupy or os.path.join(a.slozka, "dev" if a.dev else "pdfboy")
    grids = sorted(glob.glob(os.path.join(a.slozka, "*.grid")))
    if a.jen:
        keep = set(a.jen.split(","))
        grids = [g for g in grids if os.path.splitext(os.path.basename(g))[0] in keep]
    tot = Counter()
    print(f"{'dok':5} {'slov':>5} {'F1':>6} {'čísla':>9} {'fal.':>4} {'dvojic':>6} {'text':>5} {'Word':>5} {'Excel':>5} {'s':>5}")
    for g in grids:
        base = os.path.splitext(os.path.basename(g))[0]
        src = next((p for p in glob.glob(os.path.join(a.slozka, base + ".*")) if not p.endswith(".grid")), None)
        secs = 0.0
        if a.dev and src:
            secs = run_inprocess(src, out, os.path.join(a.slozka, "cache"))
        elif a.spustit and src:
            secs = run_pdfboy(src, out)
        txt_p = os.path.join(out, base + ".txt")
        txt = open(txt_p, encoding="utf-8-sig").read() if os.path.exists(txt_p) else None
        r = score(g, txt, os.path.join(out, base + " (převod).docx"), os.path.join(out, base + " (převod).xlsx"))
        f = lambda k: r.get(k, 0)
        print(f"{base:5} {f('words'):5} {f('f1'):6.1%} {f('nums_found'):4}/{f('nums'):<4} {f('nums_false'):4} "
              f"{f('pairs'):6} {f('pairs_text'):5} {f('pairs_docx'):5} {f('pairs_xlsx'):5} {secs:5.0f}")
        for k in ("words", "nums", "nums_found", "nums_false", "pairs", "pairs_text", "pairs_docx", "pairs_xlsx"):
            tot[k] += f(k)
        tot["hit"] += f("recall") * f("words")
        tot["ocr_words"] += sum(r["extra"].values()) + f("recall") * f("words") if "extra" in r else 0
        tot["secs"] += secs
        if a.show and "missing" in r:
            print("   chybí:", " ".join(sorted(r["missing"].elements())))
            print("   navíc:", " ".join(sorted(r["extra"].elements())))
    if grids:
        rec = tot["hit"] / max(1, tot["words"])
        prec = tot["hit"] / max(1, tot["ocr_words"])
        f1 = 2 * rec * prec / max(1e-9, rec + prec)
        p = tot["pairs"] or 1
        print(f"CELKEM slova F1 {f1:.1%} ({tot['words']}), čísla {tot['nums_found'] / max(1, tot['nums']):.1%} "
              f"({tot['nums']}), falešných čísel {tot['nums_false']}, dvojice: text {tot['pairs_text'] / p:.1%}, "
              f"Word {tot['pairs_docx'] / p:.1%}, Excel {tot['pairs_xlsx'] / p:.1%} (z {tot['pairs']}), {tot['secs']:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
