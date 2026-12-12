"""Zkušební skeny se známou polohou každého slova a napodobená sada Boy pro testy (bez skutečných dokumentů).

`scan(path, variant)` vyrobí PDF se stránkou-obrázkem a vrátí pravdu: kde na stránce PDF leží každé slovo
(čtyřúhelník ve směru čtení). Varianty mění obraz tak, jak to dělá skener, uživatel nebo mobil:
    cisty | sklon3 | sklon-7 | otoceny90 | otoceny180 | otoceny270 | posunuty | foto
Z pravdy jde udělat stránka smlouvy 1 pro napodobeninu OCR-boy (`contract_page`) a ověřit, že textová vrstva kopie
leží na slovech (`layer_errors`). Potřebuje Pillow a numpy (jen testy)."""
from __future__ import annotations

import io
import json
import math
import os
import stat
import sys

import numpy as np
import pymupdf
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DPI = 200
SIZE = 11.0
TEXT = ["Zkušební stránka pro sadu Boy", "Příliš žluťoučký kůň úpěl ďábelské ódy a pak ještě jednou.",
        "Faktura číslo 2026-0042 na částku 12 345,60 Kč je splatná 31. 12. 2026.",
        "Druhý odstavec má jiná slova: jablko, hruška, švestka, meruňka.",
        "Poslední řádek stránky končí tečkou."]
VARIANTS = ("cisty", "sklon3", "sklon-7", "otoceny90", "otoceny180", "otoceny270", "posunuty", "foto")
TURN = {"otoceny90": 90, "otoceny180": 180, "otoceny270": 270}       # o kolik je obraz otočený proti směru hodin
OCR_TURN = {"otoceny90": 270, "otoceny180": 180, "otoceny270": 90}   # o kolik ho OCR-boy otočí zpět (pole „otoceni“)


def text_page(lines=TEXT, seed: int = 0) -> tuple[pymupdf.Document, list]:
    """Textová stránka A4 a její slova po řádcích: [[(text, (x0, y0, x1, y1)), …], …]."""
    doc = pymupdf.open()
    page = doc.new_page()
    y = 80.0 + 7 * seed
    for k, t in enumerate(lines):                                  # htmlbox: vestavěné písmo s českou diakritikou (helv ji nemá)
        css = f"body{{font-family:sans-serif;font-size:{SIZE if k else SIZE + 3}pt;margin:0}} p{{margin:0}}"
        page.insert_htmlbox(pymupdf.Rect(60, y, 560, y + 30), f"<p>{t if not seed else f'{t} [{seed}]'}</p>", css=css, scale_low=1)
        y += 34
    rows: dict = {}
    for x0, y0, x1, y1, word, block, line, _n in page.get_text("words"):
        rows.setdefault((block, line), []).append((word, (x0, y0, x1, y1)))
    return doc, [rows[k] for k in sorted(rows)]


def _homography(src: list, dst: list) -> np.ndarray:
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return np.append(np.linalg.solve(np.array(a, float), np.array(b, float)), 1.0).reshape(3, 3)


def _apply(h: np.ndarray, x: float, y: float) -> tuple[float, float]:
    v = h @ np.array([x, y, 1.0])
    return float(v[0] / v[2]), float(v[1] / v[2])


def transform(img: Image.Image, variant: str):
    """Obraz stránky → (změněný obraz, funkce bod původního obrazu → bod změněného)."""
    w, h = img.size
    if variant in ("cisty", "posunuty"):
        return img, lambda x, y: (x, y)
    if variant.startswith("sklon"):
        deg = float(variant[5:])
        a = math.radians(deg)
        out = img.rotate(deg, expand=False, fillcolor="white", resample=Image.BICUBIC)   # proti směru hodin kolem středu
        cx, cy = w / 2, h / 2
        return out, lambda x, y: (cx + (x - cx) * math.cos(a) + (y - cy) * math.sin(a), cy - (x - cx) * math.sin(a) + (y - cy) * math.cos(a))
    if variant in TURN:
        deg = TURN[variant]
        out = img.transpose({90: Image.ROTATE_90, 180: Image.ROTATE_180, 270: Image.ROTATE_270}[deg])
        return out, {90: lambda x, y: (y, w - x), 180: lambda x, y: (w - x, h - y), 270: lambda x, y: (h - y, x)}[deg]
    if variant == "foto":                                          # list vyfocený šikmo na tmavém stole
        cw, ch = int(w * 1.16), int(h * 1.12)
        quad = [(0.10 * w, 0.07 * h), (1.04 * w, 0.04 * h), (1.10 * w, 1.05 * h), (0.05 * w, 1.07 * h)]
        hm = _homography([(0, 0), (w, 0), (w, h), (0, h)], quad)
        inv = np.linalg.inv(hm)
        coef = (inv / inv[2, 2]).ravel()[:8]                       # PIL chce zobrazení výstup → vstup
        out = Image.new("RGB", (cw, ch), (92, 70, 52))
        warped = img.convert("RGBA").transform((cw, ch), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC)
        out.paste(warped, (0, 0), warped)
        return out, lambda x, y: _apply(hm, x, y)
    raise ValueError(variant)


def scan(path: str, variant: str = "cisty", pages: int = 1, encrypt: str = "") -> dict:
    """Zapíše sken (stránka = jeden obrázek) a vrátí pravdu:
    {"strany": [{"otisk", "otoceni", "rozmer", "radky": [[{"text", "quad", "stred"}, …], …]}, …]} v bodech stránky PDF."""
    out, truth = pymupdf.open(), {"varianta": variant, "strany": []}
    for n in range(pages):
        doc, rows = text_page(seed=n)
        pix = doc[0].get_pixmap(dpi=DPI, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        img2, fwd = transform(img, variant)
        k = 72.0 / DPI
        if variant == "posunuty":                                  # obrázek menší než stránka a mimo roh (průchozí skener)
            pw, ph, ox, oy, k = 700.0, 900.0, 48.0, 22.0, 72.0 / DPI * 0.9
        else:
            pw, ph, ox, oy = img2.width * k, img2.height * k, 0.0, 0.0
        page = out.new_page(width=pw, height=ph)
        buf = io.BytesIO()
        img2.save(buf, "PNG")
        page.insert_image(pymupdf.Rect(ox, oy, ox + img2.width * k, oy + img2.height * k), stream=buf.getvalue())
        s = DPI / 72.0
        lines = []
        for row in rows:
            words = []
            for text, (x0, y0, x1, y1) in row:
                quad = []
                for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                    u, v = fwd(px * s, py * s)
                    quad += [round(ox + u * k, 2), round(oy + v * k, 2)]
                words.append({"text": text, "quad": quad, "stred": [sum(quad[0::2]) / 4, sum(quad[1::2]) / 4]})
            lines.append(words)
        digest = page.get_image_info(hashes=True)[0]["digest"].hex()
        truth["strany"].append({"otisk": digest, "otoceni": OCR_TURN.get(variant, 0), "rozmer": [pw, ph], "radky": lines})
        doc.close()
    if encrypt:
        out.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=encrypt, owner_pw=encrypt)
    else:
        out.save(path)
    out.close()
    return truth


def _env(quad: list) -> list:
    return [min(quad[0::2]), min(quad[1::2]), max(quad[0::2]), max(quad[1::2])]


def contract_page(tp: dict, unsure: tuple = (), hand: tuple = (), **extra) -> dict:
    """Stránka pravdy → stránka smlouvy 1, jak by ji zapsal OCR-boy (rámečky = osově rovnoběžné obaly)."""
    lines = []
    for row in tp["radky"]:
        words = []
        for w in row:
            state = "nejiste" if w["text"] in unsure else "rukou" if w["text"] in hand else "ok"
            d = {"text": w["text"], "box": [round(v, 2) for v in _env(w["quad"])], "stav": state, "jistota": 1.0}
            if state == "nejiste":
                d["proc"] = [f"„{w['text'][0]}“: motory {w['text'][0]} / X"]
            if state == "rukou":
                d["proc"] = ["rukopis?"]
            words.append(d)
        box = _env([v for w in words for v in (w["box"][0], w["box"][1], w["box"][2], w["box"][3])])
        lines.append({"box": box, "velikost": SIZE, "slova": words})
    flagged = any(w["stav"] != "ok" for ln in lines for w in ln["slova"])
    return dict({"otoceni": tp["otoceni"], "semafor": "zluta" if flagged else "zelena", "radky": lines}, **extra)


def write_truth(path: str, truth: dict, **kw) -> str:
    """Pravda pro napodobeninu OCR-boy: otisk obrázku stránky → stránka smlouvy."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump({tp["otisk"]: contract_page(tp, **kw) for tp in truth["strany"]}, f, ensure_ascii=False)
    return path


def layer_errors(copy_pdf: str, truth: dict, password: str = "") -> list[dict]:
    """Pro každou stránku: kolik slov pravdy má ve vrstvě kopie stejné slovo a jak daleko (body) je jeho střed.
    Pravda i `get_text` jsou v souřadnicích neotočené stránky (otočení /Rotate na ně nemá vliv)."""
    doc = pymupdf.open(copy_pdf)
    if doc.is_encrypted:
        doc.authenticate(password)
    out = []
    for i, tp in enumerate(truth["strany"]):
        page = doc[i]
        got = []                                                   # get_text vrací souřadnice neotočené stránky (jako pravda),
        for x0, y0, x1, y1, word, *_rest in page.get_text("words"):   # i když kopie stránku otočila, aby se četla
            got.append((word, (x0 + x1) / 2, (y0 + y1) / 2))
        dist, missing, total = [], 0, 0
        for row in tp["radky"]:
            for w in row:
                total += 1
                cands = [math.hypot(x - w["stred"][0], y - w["stred"][1]) for word, x, y in got if word == w["text"]]
                if cands:
                    dist.append(min(cands))
                else:
                    missing += 1
        dist.sort()
        out.append({"strana": i + 1, "slov": total, "chybi": missing, "ve_vrstve": len(got), "rotace": page.rotation,
                    "median": dist[len(dist) // 2] if dist else None, "max": dist[-1] if dist else None})
    doc.close()
    return out


# ---------- napodobená sada ----------
def make_exe(folder: str, name: str, script: str) -> str:
    """Spustitelný soubor `name` ve složce, který pustí pythonový skript (Windows: .cmd, jinde shell)."""
    os.makedirs(folder, exist_ok=True)
    if os.name == "nt":
        path = os.path.join(folder, name + ".cmd")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'@"{sys.executable}" "{script}" %*\r\n')
        return path
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def fake_ocrboy(folder: str, manifest: bool = True) -> str:
    """Složka s napodobeninou OCR-boy (příkazová řádka + nastroj.json jako 0.7.0) → cesta k OCRboy-cli."""
    cli = make_exe(folder, "OCRboy-cli", os.path.join(HERE, "fake_ocrboy.py"))
    make_exe(folder, "OCRboy", os.path.join(HERE, "fake_ocrboy.py"))
    if manifest:
        names = {"okno": os.path.basename(cli).replace("-cli", ""), "cli": os.path.basename(cli)}
        with open(os.path.join(folder, "nastroj.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "ocr-boy", "nazev": "OCR-boy", "verze": "9.9.9", "osa": "dobry", **names, "smlouva": 1,
                       "slovesa": [{"id": "precist", "popis": "Přečíst text do Wordu a Excelu", "pripony": [".pdf", ".png", ".jpg"],
                                    "okno": True, "argumenty": ["{soubor}"]},
                                   {"id": "prevod", "popis": "Převést na Word a Excel bez okna", "pripony": [".pdf"],
                                    "argumenty": ["prevod", "{soubor}", "--docx", "--xlsx"]},
                                   {"id": "model", "popis": "Model textu pro jiný nástroj", "pripony": [".pdf"],
                                    "argumenty": ["prevod", "{soubor}", "--proces", "{vystup}", "--profil", "rychly"]}]},
                      f, ensure_ascii=False)
    return cli
