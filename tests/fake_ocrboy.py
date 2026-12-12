"""Napodobenina `OCRboy-cli` pro testy PDF-boy. Má stejnou příkazovou řádku, stejné události na stdout a zapisuje
MODEL.json podle smlouvy 1 (repo OCR, docs/SMLOUVA.md) – jen nic nečte: slova bere z „pravdy“, kterou připraví test.

    OCRboy-cli prevod SOUBOR --proces MODEL.json --profil rychly [--strany 1-3,7]
    OCRboy-cli stav

Proměnné prostředí:
    FAKE_OCRBOY_PRAVDA   soubor JSON {otisk obrázku stránky: stránka smlouvy} („*“ = pro každou stránku)
    FAKE_OCRBOY_REZIM    smlouva (výchozí) | stary (OCR-boy 0.6.x bez smlouvy) | smlouva9 | bezpdf | chyba | pad |
                         zasek | pomalu | bezmodelu
    FAKE_OCRBOY_ZAZNAM   soubor, kam se připíše příkazová řádka (test ověří, co PDF-boy zavolal)

Skutečný OCR-boy tím testy nenahrazují – ten zkouší `tests/test_ocrboy_real.py`, když je k dispozici."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time

VERSION = "9.9.9-napodobenina"


def say(krok: str, strana: int = 0, **kw) -> None:
    print(json.dumps(dict(krok=krok, t=round(time.perf_counter(), 3), strana=strana, **kw), ensure_ascii=False), flush=True)


def page_numbers(spec: str | None, count: int) -> list[int]:
    if not spec:
        return list(range(count))
    out = []
    for part in spec.split(","):
        a, _sep, b = part.partition("-")
        out += list(range(int(a) - 1, int(b or a)))
    return [p for p in out if 0 <= p < count]


def truth_for(page, truth: dict) -> dict:
    infos = [i for i in page.get_image_info(hashes=True) if i.get("digest")]
    key = infos[0]["digest"].hex() if infos else "bez-obrazku"
    return truth.get(key) or truth.get("*") or {"radky": []}


def source_of(page) -> tuple[int, int, tuple]:
    """Zdrojový obraz stránky, jak ho bere OCR-boy: jediný obrázek v původním rozlišení, jinak vykreslení ve 300 DPI."""
    infos = [i for i in page.get_image_info(xrefs=True) if i.get("xref")]
    if len(infos) == 1 and not page.rotation and not page.get_text("text").strip():
        b = infos[0]["bbox"]
        return infos[0]["width"], infos[0]["height"], tuple(b)
    r = page.rect
    return round(r.width * 300 / 72), round(r.height * 300 / 72), (r.x0, r.y0, r.x1, r.y1)


def to_px(box, w: int, h: int, rect) -> list:
    sx, sy = w / (rect[2] - rect[0]), h / (rect[3] - rect[1])
    return [round((box[0] - rect[0]) * sx, 1), round((box[1] - rect[1]) * sy, 1), round((box[2] - rect[0]) * sx, 1),
            round((box[3] - rect[1]) * sy, 1)]


DESCENT = 0.299 / (1.075 + 0.299)    # podíl dolního dotahu na výšce rámečku písma zkušební stránky (Nimbus Sans)


def legacy_page(index: int, t: dict, w: int, h: int, rect) -> dict:
    """Stránka modelu OCR-boy 0.6.x: rámečky v bodech (upravené) stránky, znaky se stavy, bloky s řádky."""
    lines = []
    for ln in t.get("radky") or []:
        words = []
        for wd in ln["slova"]:
            box = to_px(wd["box"], w, h, rect)
            state = "unsure" if wd.get("stav") == "nejiste" else "ok"
            chars = [{"c": c, "box": box, "state": state, "alts": [], **({"ab": f"{c}|x"} if state == "unsure" and k == 0 else {})}
                     for k, c in enumerate(wd["text"])]
            words.append({"text": wd["text"], "box": box, "chars": chars, "conf": 1.0, "bold": False, "italic": False})
        box = [min(x["box"][0] for x in words), min(x["box"][1] for x in words), max(x["box"][2] for x in words),
               max(x["box"][3] for x in words)]
        size_px = float(ln.get("velikost") or 11) * h / (rect[3] - rect[1])
        base = box[3] - DESCENT * (box[3] - box[1])                # pravda dává rámečky písma (s dotahy): účaří leží nad spodkem
        lines.append({"box": box, "words": words, "flags": list(ln.get("priznaky") or []), "ink": 0, "size": float(ln.get("velikost") or 11),
                      "base": base, "xh": round(0.48 * size_px, 2)})
    blocks = [{"kind": "para", "box": [0, 0, w, h], "lines": lines, "cells": [], "rows": 0, "cols": 0, "ruled": False,
               "align": "left", "role": ""}] if lines else []
    unsure = sum(1 for ln in lines for x in ln["words"] if any(c["state"] != "ok" for c in x["chars"]))
    return {"index": index, "width": w, "height": h, "dpi": round(72 * h / (rect[3] - rect[1]), 2), "blocks": blocks, "lines": lines,
            "flags": [], "prep": {"kroky": []}, "times": {}, "marks": [],
            "stats": {"semafor": "zluta" if unsure else "zelena", "slov_ke_kontrole": unsure}}


def process(a) -> int:
    import pymupdf
    mode = os.environ.get("FAKE_OCRBOY_REZIM", "smlouva")
    truth = {}
    if os.environ.get("FAKE_OCRBOY_PRAVDA"):
        with open(os.environ["FAKE_OCRBOY_PRAVDA"], encoding="utf-8") as f:
            truth = json.load(f)
    folder = os.path.dirname(os.path.abspath(a.proces))
    if os.environ.get("FAKE_OCRBOY_PID"):                          # testy zrušení: kdo běží a kde má pracovní složku
        with open(os.environ["FAKE_OCRBOY_PID"], "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "slozka": folder, "tmp": tempfile.gettempdir()}, f)
    say("motory")
    if mode == "zasek":
        time.sleep(3600)
    doc = pymupdf.open(a.soubor)
    if doc.needs_pass:
        say("chyba", zprava="PDF je zamčené heslem")
        return 1
    numbers = page_numbers(a.strany, doc.page_count)
    say("nacteno", stran=len(numbers), soubor=os.path.basename(a.soubor), velikost=os.path.getsize(a.soubor))
    if mode == "chyba":
        say("chyba", zprava="napodobená chyba čtení")
        return 1
    legacy, pages = [], []
    for k, i in enumerate(numbers, 1):
        page = doc[i]
        t = truth_for(page, truth)
        w, h, rect = source_of(page)
        say("strana", k, stran=len(numbers))
        say("puvodni", k, w=w, h=h, rohy=None, meritko=1.0, obraz=os.path.join(folder, f"puvodni_{k}.jpg"))
        say("upraveno", k, w=w, h=h, kroky=[], sklon=0.0, obraz=os.path.join(folder, f"nahled_{k}.jpg"))
        if mode == "pad" and k == 1:
            print("Traceback (most recent call last):\n  napodobený pád motoru", file=sys.stderr, flush=True)
            return 3
        lines = t.get("radky") or []
        say("radky", k, boxy=[to_px(ln.get("box") or ln["slova"][0]["box"], w, h, rect) for ln in lines])
        for n, ln in enumerate(lines):
            if mode == "pomalu":
                time.sleep(0.4)
            say("hlas", k, i=n, slova=[[wd["text"], to_px(wd["box"], w, h, rect), wd.get("stav") == "nejiste"] for wd in ln["slova"]])
        lp = legacy_page(i, t, w, h, rect)
        if mode != "stary":
            lp["prep"]["geom"] = []                                # 0.7.0+: kroky geometrie pro smlouvu
            lp["prep"]["body"] = {"x0": rect[0], "y0": rect[1], "w": page.rect.width, "h": page.rect.height, "dpi": lp["dpi"]}
        legacy.append(lp)
        part = os.path.join(folder, f"strana_{k}.json")
        with open(part, "w", encoding="utf-8") as f:
            json.dump({"source": a.soubor, "pages": [lp], "engines": {"A": "napodobenina", "profil": a.profil}, "schema": 1}, f)
        with open(os.path.join(folder, f"strana_{k}.png"), "wb") as f:   # OCR-boy vedle modelu ukládá obrazy stran
            f.write(b"\x89PNG" + b"0" * 4096)
        pages.append(dict({"strana": i + 1, "rozmer": [round(page.rect.width, 2), round(page.rect.height, 2)], "zdroj": "ocr",
                           "otoceni": 0, "semafor": lp["stats"]["semafor"], "radky": [], "bloky": [], "tabulky": [], "znacky": [],
                           "kontroly": [], "kroky": []}, **t))
        unsure = sum(1 for ln in lines for wd in ln["slova"] if wd.get("stav") in ("nejiste", "rukou"))
        say("strana_hotova", k, stran=len(numbers), model=part, obraz=os.path.join(folder, f"strana_{k}.png"), cas=0.01,
            ke_kontrole=unsure)
    if mode == "bezmodelu":
        say("hotovo", stran=len(pages))
        return 0
    root = {"source": a.soubor, "pages": legacy, "engines": {"A": "napodobenina", "profil": a.profil}, "schema": 1}
    if mode != "stary":
        root["smlouva"] = 9 if mode == "smlouva9" else 1
        if mode != "bezpdf":
            root["pdf"] = {"nastroj": "OCR-boy", "verze": VERSION, "profil": a.profil,
                           "jednotky": "body stránky PDF (1/72 palce), počátek vlevo nahoře", "strany": pages}
    with open(a.proces + ".part", "w", encoding="utf-8") as f:
        json.dump(root, f, ensure_ascii=False)
    os.replace(a.proces + ".part", a.proces)
    say("hotovo", stran=len(pages))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    log = os.environ.get("FAKE_OCRBOY_ZAZNAM")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(argv, ensure_ascii=False) + "\n")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="OCRboy-cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prevod")
    p.add_argument("soubor")
    p.add_argument("--proces")
    p.add_argument("--profil", default="plny")
    p.add_argument("--strany")
    sub.add_parser("stav")
    a = ap.parse_args(argv)
    if a.cmd == "stav":
        print(json.dumps({"verze": VERSION, "tesseract": "napodobenina"}))
        return 0
    return process(a)


if __name__ == "__main__":
    raise SystemExit(main())
