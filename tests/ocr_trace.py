"""Názorná ukázka, jak PDF-boy čte sken: stopa skutečného čtení (ocr.TRACE) → jedna stránka HTML s přehrávačem.

    python tests/ocr_trace.py VÝSTUP.html [--pdf SKEN.pdf] [--strana 1]

Bez --pdf si vyrobí vymyšlený sken (notářský text s pomlčkovými výplněmi, tabulka s linkami, modré razítko, sklon a šum),
takže výstup neobsahuje žádná skutečná data. Polohy, pořadí čtení, neshody a výsledky jsou skutečné; čas je přehrávání
(motor uvnitř MuPDF časy jednotlivých slov nevydává)."""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
sys.path.insert(0, HERE)

W = 720                                                            # šířka obrázků v přehrávači


def demo_pdf(path: str) -> None:
    import numpy as np
    import ocr_cases
    s = ocr_cases.Sheet("serif", 11)
    s.para("Notářský zápis – ukázka (vymyšlený text)", pt=16, bold=True)
    s.para("Za druhé: " + "-" * 70)
    s.para("Jako jediný společník společnosti Modrá louka s.r.o. nahrazuji dosavadní znění společenské smlouvy jejím "
           "novým úplným zněním: " + "-" * 30)
    s.para("Článek I: Firma a sídlo společnosti " + "-" * 50, bold=True)
    s.para("Sídlem společnosti je město Zlaté Hory, Lipová 12, PSČ 793 76. " + "-" * 34)
    s.para("Článek II: Vklady a podíly " + "-" * 58, bold=True)
    s.table([["Společník", "Vklad", "Splaceno", "Podíl"], ["Jana Vzorová", "200 000 Kč", "100 %", "základní"],
             ["Petr Ukázka", "50 000 Kč", "50 %", "základní"]], [150, 110, 90, 110], True)
    s.para("V Zlatých Horách dne 30. 7. 2025. Ověřující osoba: Mgr. Jan Vymyšlený, notář. " + "-" * 20)
    s.stamp(["NOTÁŘ – VZOR", "Zlaté Hory", "č. 149/2025"], (380, 520), -8)
    rng = np.random.default_rng(5)                                  # horší sken: 160 DPI, sklon, šum, JPEG → je co kontrolovat
    img = ocr_cases._jpeg(ocr_cases._noise(ocr_cases._rot(ocr_cases._render(s.doc, 160), 2.5), 10, rng), 40)
    ocr_cases.scan_pdf(img, 160).save(path)


def _img(pil, scale: float, kind="JPEG") -> str:
    im = pil.convert("RGB") if pil.mode not in ("RGB", "L") else pil
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))))
    buf = io.BytesIO()
    im.save(buf, kind, quality=72) if kind == "JPEG" else im.save(buf, kind)
    return f"data:image/{kind.lower()};base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def collect(pdf: str, page_no: int) -> dict:
    import pymupdf
    from PIL import Image, ImageChops
    from pdfboy.core import conv_layout, ocr, ocr_layout
    doc = pymupdf.open(pdf)
    page = doc[page_no]
    ocr.TRACE = []
    res = ocr.recognize_page(page)
    tr = ocr.TRACE
    ocr.TRACE = None
    last = max(i for i, (k, _d) in enumerate(tr) if k == "razitka")   # poslední čtení (otočení se mohlo zkoušet víckrát)
    first = max(i for i, (k, _d) in enumerate(tr[:last]) if k == "vstup") if any(k == "vstup" for k, _d in tr[:last]) else 0
    ev = {}
    for k, d in tr[first:]:
        ev.setdefault(k, d)
    out: dict = {"stages": [], "notes": res.notes}

    def stage(name, title, img, ref):
        s = W / ref
        out["stages"].append({"id": name, "title": title, "src": _img(img, s), "w": round(img.width * s), "h": round(img.height * s)})
        return s

    s0 = stage("vstup", "Sken, jak přišel", ev["vstup"]["img"], ev["vstup"]["img"].width)
    stage("svetlo", "Vyrovnané světlo a barva papíru", ev["svetlo"]["img"], ev["svetlo"]["img"].width)
    rz = ev["razitka"]
    sr = W / rz["img"].width
    mask = rz["mask"].convert("L")
    red = Image.new("RGB", mask.size, (214, 40, 40))
    over = Image.composite(red, rz["img"].convert("RGB"), mask)
    out["stages"].append({"id": "razitka", "title": "Barevný inkoust (razítka) se čte zvlášť", "src": _img(over, sr),
                          "w": round(over.width * sr), "h": round(over.height * sr)})
    out["stamp_boxes"] = [[v * sr for v in b] for b in rz["boxes"]]
    flat0 = ev["sklon"]["img"]
    sf = W / flat0.width
    out["angle"] = ev["sklon"]["angle"]
    stage("sklon", f"Narovnaný sklon ({ev['sklon']['angle']:+.1f}°)".replace(".", ","), flat0, flat0.width)
    ln = ev["linky"]
    diff = ImageChops.subtract(ln["img"], ln["before"]).point(lambda v: 255 if v > 60 else 0)
    redl = Image.composite(Image.new("RGB", diff.size, (214, 40, 40)), ln["before"].convert("RGB"), diff)
    out["stages"].append({"id": "linky", "title": "Linky tabulek pryč (červeně, co se maže)", "src": _img(redl, sf),
                          "w": round(redl.width * sf), "h": round(redl.height * sf)})
    stage("cisto", "Čistý obraz, který čte Tesseract", ev["cteni1"]["img"], flat0.width)
    out["fillers"] = [[v * sf for v in r] for r in ev.get("vyplne", {}).get("runs", [])]
    out["read1"] = [[t, x0 * sf, y0 * sf, x1 * sf, y1 * sf] for t, x0, y0, x1, y1 in ev["cteni1"]["words"]]
    out["read2"] = [[t, x0 * sf, y0 * sf, x1 * sf, y1 * sf] for t, x0, y0, x1, y1 in ev.get("cteni2", {}).get("words", [])]
    out["bad"] = {str(k): v for k, v in ev.get("neshody", {}).get("bad", {}).items()}
    out["engine2"] = "jiné měřítko (0,8×)" if "scale" in ev.get("cteni2", {}) and ev["cteni2"]["scale"] != 1.0 \
        else "druhý motor"
    out["stamp_words"] = [[t, x0 * sf, y0 * sf, x1 * sf, y1 * sf] for t, x0, y0, x1, y1 in ev.get("razitko_text", {}).get("words", [])]
    fin = ev["hotovo"]
    out["final"] = [[t, x0 * sf, y0 * sf, x1 * sf, y1 * sf, kind, bool(u), alt or ""] for t, x0, y0, x1, y1, kind, u, alt in fin["words"]]
    pt = fin["pt"]
    words = [w for w in res.words if w.kind == "text"]
    items, _w = conv_layout.page_blocks(words, res.tables, res.size[0])
    blocks = []
    for _y, b in items:
        box = getattr(b, "box", None)
        if not box:
            continue
        bx = [v / pt * sf for v in box]
        if type(b).__name__ == "Table":
            blocks.append({"t": "table", "box": bx, "rows": [[c.text for c in r] for r in b.rows]})
        else:
            blocks.append({"t": b.kind, "box": bx, "text": b.text})
    out["blocks"] = blocks
    out["text"] = ocr_layout.page_text(res)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--pdf")
    ap.add_argument("--strana", type=int, default=1)
    a = ap.parse_args(argv)
    pdf = a.pdf
    if not pdf:
        pdf = os.path.splitext(a.out)[0] + "_ukazka.pdf"
        demo_pdf(pdf)
    data = collect(pdf, a.strana - 1)
    tpl = open(os.path.join(HERE, "ocr_trace.html"), encoding="utf-8").read()
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(tpl.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False)))
    print("hotovo:", a.out, f"{os.path.getsize(a.out) // 1024} kB, slov {len(data['final'])}, bloků {len(data['blocks'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
