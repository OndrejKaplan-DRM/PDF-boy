"""Příkazy OCR pro příkazovou řádku. Stejný příkaz si na pozadí pouští i okno (s --json), takže se rozpoznávání
a Pillow do okna vůbec nenačítají a start aplikace se nezpomalí."""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

import pymupdf

from .core import ranges, safeio


def add_parsers(sub) -> None:
    p = sub.add_parser("ocr", help="rozpozná text ve skenech: prohledávatelná kopie, text, tabulky")
    p.add_argument("pdf")
    p.add_argument("--strany", default="vše")
    p.add_argument("--pdf", dest="out_pdf", help="kam uložit prohledávatelnou kopii (výchozí: vedle originálu s příponou „ocr“)")
    p.add_argument("--bez-pdf", action="store_true", help="prohledávatelnou kopii nevytvářet")
    p.add_argument("--text", help="uložit rozpoznaný text do souboru")
    p.add_argument("--tabulky", help="složka pro tabulky ve formátu CSV")
    p.add_argument("--model", help="model pro kontrolu a převod do Wordu a Excelu (okno „Převod – pracovní kopie“; jen s OCR-boy)")
    p.add_argument("--rychle", action="store_true", help="jen jedno čtení (bez kontrolního; méně označených nejistot)")
    p.add_argument("--nahradit", action="store_true", help="rozbitou textovou vrstvu skenu nahradit novým rozpoznáním")
    p.add_argument("--jazyk", help="např. ces+eng (výchozí)")
    p.add_argument("--motory", help="vestavěné OCR: tess, win nebo tess,win (výchozí: vše, co je k dispozici)")
    p.add_argument("--motor", choices=["auto", "ocrboy", "vlastni"], default=None,
                   help="kdo čte: auto = OCR-boy, když je vedle PDF-boy (jinak nouzově vestavěné OCR); ocrboy = jen OCR-boy; "
                        "vlastni = jen vestavěné OCR")
    p.add_argument("--profil", choices=["rychly", "plny"], default="rychly",
                   help="profil OCR-boy: rychly (výchozí) nebo plny (asi 2× déle, přesnější)")
    p.add_argument("--heslo")
    p.add_argument("--json", action="store_true", help="průběh a výsledek jako řádky JSON (pro okno aplikace)")
    p = sub.add_parser("ocr-zkouska", help="zkouška OCR na vlastním dokumentu, který text má: kolik by přečetlo správně")
    p.add_argument("pdf")
    p.add_argument("--stran", type=int, default=5, help="kolik stran zkusit (výchozí 5)")
    p.add_argument("--dpi", type=int, default=200, help="rozlišení napodobeného skenu (výchozí 200)")
    p.add_argument("--heslo")
    p = sub.add_parser("ocr-stav", help="co je pro OCR k dispozici (jazyky, motory)")
    p = sub.add_parser("prevod", help="převod skenu, fotky nebo PDF do Wordu (.docx) a Excelu (.xlsx, jen tabulky)")
    p.add_argument("vstup", help="PDF nebo obrázek (JPG, PNG, TIFF…)")
    p.add_argument("--docx", help="kam uložit .docx (výchozí: vedle originálu, „název (převod).docx“)")
    p.add_argument("--xlsx", help="kam uložit .xlsx s tabulkami (výchozí: vedle originálu)")
    p.add_argument("--bez-docx", action="store_true")
    p.add_argument("--bez-xlsx", action="store_true")
    p.add_argument("--model", help="model dokumentu jako JSON (pro okno „Převod – pracovní kopie“)")
    p.add_argument("--strany", default="vše")
    p.add_argument("--rychle", action="store_true", help="OCR jen jedním čtením (méně označených nejistot)")
    p.add_argument("--jazyk")
    p.add_argument("--motor", choices=["auto", "ocrboy", "vlastni"], default=None,
                   help="kdo čte skeny a fotky: auto = OCR-boy, když je vedle PDF-boy (jinak nouzově vestavěné OCR)")
    p.add_argument("--profil", choices=["rychly", "plny"], default="rychly", help="profil OCR-boy")
    p.add_argument("--heslo")
    p.add_argument("--json", action="store_true", help="průběh a výsledek jako řádky JSON (pro okno aplikace)")


def _emit(a):
    """Funkce, která hlásí kroky práce oknu průběžně (jedna řádka JSON na krok); bez --json nic nehlásí."""
    if not getattr(a, "json", False):
        return None
    return lambda text, **d: print(json.dumps({"udalost": "faze", "text": text, **d}, ensure_ascii=False), flush=True)


def pick_engine(want: str | None):
    """Kdo bude číst → („ocrboy“, nástroj) nebo („vlastni“, None). auto: OCR-boy, když je vedle PDF-boy (rozhodnutí 1a).
    Výchozí volbu jde změnit proměnnou PDFBOY_OCR_MOTOR (okno ji nastavuje z nastavení `ocr.engine`)."""
    from .core import ocrboy
    want = want or os.environ.get("PDFBOY_OCR_MOTOR") or "auto"
    if want == "vlastni":
        return "vlastni", None
    tool = ocrboy.locate()
    if tool is None:
        if want == "ocrboy":
            raise ocrboy.OcrBoyError("OCR-boy vedle PDF-boy není (rozbal ho do společné složky sady, viz Nápověda → O aplikaci).")
        return "vlastni", None
    return "ocrboy", tool


def run(a) -> int:
    if os.environ.get("PDFBOY_OCR_SKUPINA") and hasattr(os, "setpgrp"):
        try:                                                       # pouští okno: vlastní skupina procesů, ať „Zrušit“ ukončí
            os.setpgrp()                                           # i OCR-boy, který si tento proces spustí
        except OSError:
            pass
    if a.cmd == "prevod":
        return convert_cmd(a)
    if a.cmd == "ocr-stav":
        print(json.dumps(status(), ensure_ascii=False))
        return 0
    a.heslo = a.heslo or os.environ.get("PDFBOY_HESLO", "")       # okno předává heslo prostředím, ne příkazovou řádkou
    if a.cmd == "ocr-zkouska":
        from .core import ocr
        if not ocr.languages():
            print("Chybí jazyková data pro OCR (složka ocr/tessdata vedle aplikace).", file=sys.stderr)
            return 3
        return trial(a)
    from .core import ocrboy
    try:
        engine, tool = pick_engine(a.motor)
    except ocrboy.OcrBoyError as e:
        print(str(e), file=sys.stderr)
        return 3
    image_tmp = None
    if not a.pdf.lower().endswith(".pdf") and not _is_pdf(a.pdf):
        # Obrázek (fotka, sken) není PDF: převést na PDF o jedné straně a číst to. Výstupy se jmenují podle obrázku
        # a leží vedle něj; originál se nemění. (0.8.0: „Žádná strana k rozpoznání“, i když na obrázku text byl.)
        import tempfile
        from .core import convert
        a.out_pdf = a.out_pdf or (None if a.bez_pdf else safeio.copy_name(os.path.splitext(a.pdf)[0] + ".pdf", "ocr"))
        image_tmp = tempfile.mkdtemp(prefix="pdfboy-obrazek-")
        made = os.path.join(image_tmp, os.path.splitext(os.path.basename(a.pdf))[0] + ".pdf")
        convert.open_input(a.pdf).save(made)
        a.pdf = made
    try:
        return _ocr(a, engine, tool)
    finally:
        if image_tmp:
            import shutil
            shutil.rmtree(image_tmp, ignore_errors=True)


def _is_pdf(path: str) -> bool:
    with pymupdf.open(path) as d:
        return bool(d.is_pdf)


def _ocr(a, engine, tool) -> int:
    from .core import ocrboy
    doc = pymupdf.open(a.pdf)
    count = doc.page_count if not doc.is_encrypted or doc.authenticate(a.heslo or "") else 0
    doc.close()
    pages = None if a.strany == "vše" else ranges.parse(a.strany, count)
    out_pdf = "" if a.bez_pdf else (a.out_pdf or safeio.copy_name(a.pdf, "ocr"))
    emit = _emit(a)

    def progress(done, total, page):
        if a.json:
            print(json.dumps({"udalost": "strana", "hotovo": done, "z": total, "strana": page["strana"], "semafor": page["semafor"]},
                             ensure_ascii=False), flush=True)
        else:
            print(f"strana {page['strana']}: {page['semafor']} ({page['proc']})", flush=True)

    rep, fallback = None, ""
    if engine == "ocrboy":
        from .core import ocrboy_out
        try:
            rep = ocrboy_out.run(a.pdf, pages=pages, out_pdf=out_pdf, out_txt=a.text or "", out_csv=a.tabulky or "",
                                 replace=a.nahradit, password=a.heslo or "", progress=progress, profile=a.profil, tool=tool,
                                 phase=emit, out_model=a.model or "")
        except ocrboy.OcrBoyError as e:
            if a.motor == "ocrboy":                               # výslovně jen OCR-boy: nenahrazovat potichu
                print(str(e), file=sys.stderr)
                return 1
            fallback = str(e)
            if emit:
                emit(f"OCR-boy selhal – čtu nouzově vestavěným OCR ({fallback[:120]})")
    if rep is None:
        from .core import ocr, ocr_out
        if not ocr.languages():
            print((fallback + "\n" if fallback else "") +
                  "OCR-boy vedle PDF-boy není a chybí i jazyková data vestavěného OCR (složka ocr/tessdata vedle aplikace).",
                  file=sys.stderr)
            return 3
        if emit:
            ocr.PHASE = emit
        rep = ocr_out.run(a.pdf, pages=pages, out_pdf=out_pdf, out_txt=a.text or "", out_csv=a.tabulky or "", lang=a.jazyk,
                          careful=not a.rychle, replace=a.nahradit, engs=tuple(a.motory.split(",")) if a.motory else None,
                          password=a.heslo or "", progress=progress)
        rep["nouzove"] = fallback or ("vyžádáno vestavěné OCR" if a.motor == "vlastni" or os.environ.get("PDFBOY_OCR_MOTOR") == "vlastni"
                                     else "OCR-boy vedle PDF-boy není")
    if a.json:
        print(json.dumps({"udalost": "konec", "zprava": rep}, ensure_ascii=False), flush=True)
    else:
        print(summary(rep))
    return 0


def convert_cmd(a) -> int:
    """Převod do Wordu a Excelu (D-041). Originál se nemění, existující soubor se nepřepíše. Skeny a fotky čte OCR-boy,
    když je vedle PDF-boy (rozhodnutí 1a), jinak nouzově vestavěné OCR."""
    from .core import convert, ocrboy
    convert.PHASE = _emit(a)
    try:
        _engine, tool = pick_engine(a.motor)
    except ocrboy.OcrBoyError as e:
        print(str(e), file=sys.stderr)
        return 3
    a.heslo = a.heslo or os.environ.get("PDFBOY_HESLO", "")
    src = convert.open_input(a.vstup)
    count = src.page_count if not src.is_encrypted or src.authenticate(a.heslo or "") else 0
    src.close()
    pages = None if a.strany == "vše" else ranges.parse(a.strany, count)
    docx, xlsx = convert.default_outputs(a.vstup)

    def progress(done, total, page):
        if a.json:
            print(json.dumps({"udalost": "strana", "hotovo": done, "z": total, "zdroj": page.source, "varovani": page.warnings},
                             ensure_ascii=False), flush=True)
        else:
            print(f"strana {done}/{total}: {'text z PDF' if page.source == 'text' else 'OCR'}"
                  + (f" – {len(page.warnings)} upozornění" if page.warnings else ""), flush=True)

    rep = convert.run(a.vstup, out_docx="" if a.bez_docx else (a.docx or docx), out_xlsx="" if a.bez_xlsx else (a.xlsx or xlsx),
                      out_model=a.model or "", pages=pages, lang=a.jazyk, careful=not a.rychle, progress=progress,
                      password=a.heslo or "", tool=tool, profile=a.profil)
    if rep.get("nouzove") and (a.motor == "vlastni" or os.environ.get("PDFBOY_OCR_MOTOR") == "vlastni"):
        rep["nouzove"] = "vyžádáno vestavěné OCR"
    if a.json:
        print(json.dumps({"udalost": "konec", "zprava": rep}, ensure_ascii=False), flush=True)
    else:
        print(f"Stran {rep['stran']}, odstavců {rep['odstavcu']}, tabulek {rep['tabulek']}, obrázků {rep['obrazku']}; "
              f"nejistých slov {rep['nejistych_slov']}, nejistých buněk {rep['nejistych_bunek']} (ve Wordu i Excelu žlutě).")
        if rep.get("ocrboy"):
            print(f"Skeny a fotky četl OCR-boy {rep['ocrboy'].get('verze', '')} ({rep['ocrboy'].get('profil', '')} profil).")
        elif rep.get("nouzove"):
            print(f"Skeny a fotky četlo nouzově vestavěné OCR ({rep['nouzove']}).")
        for k, v in rep["vystupy"].items():
            print(f"{k}: {v}")
        for w in rep["varovani"]:
            print("pozor: " + w)
    return 0


def status() -> dict:
    """Co je pro OCR k dispozici: OCR-boy (kde je a jakou má verzi) a nouzové vestavěné OCR (jazyky, motory)."""
    from .core import ocrboy
    tool = ocrboy.locate()
    boy = {"nalezen": tool is not None}
    if tool is not None:
        st = ocrboy.status(tool)
        boy.update(cesta=tool.cli, verze=st.get("verze", ""), tesseract=st.get("tesseract", ""), chyba=st.get("chyba", ""))
    out = {"ocrboy": boy, "jazyky": [], "motory": [], "vychozi": "", "windows": []}
    try:
        from .core import ocr
    except ImportError as e:                                       # sestavení bez Pillow: vestavěné OCR není
        out["chyba"] = f"vestavěné OCR není k dispozici: {e}"
        return out
    out.update(jazyky=ocr.languages(), motory=ocr.engines(), vychozi=ocr.default_lang())
    if os.name == "nt":
        from .core import ocr_win
        out["windows"] = ocr_win.languages()
    return out


def summary(rep: dict) -> str:
    pages = rep["strany"]
    if not pages:
        return "Žádná strana k rozpoznání (dokument už text má, nebo je prázdný)."
    cnt = Counter(p["semafor"] for p in pages)
    who = reader(rep)
    out = [f"Rozpoznáno stran: {len(pages)} (zelená {cnt['zelená']}, žlutá {cnt['žlutá']}, červená {cnt['červená']}); "
           f"přeskočeno {rep.get('preskoceno', 0)}; četl: {who}."]
    for kind, val in rep["vystupy"].items():
        out.append(f"{kind}: {val if isinstance(val, str) else str(len(val)) + ' souborů'}")
    check = [(p["strana"], c) for p in pages for c in p["kontrola"]]
    if check:
        out.append(f"Ke kontrole: {len(check)} míst, z toho čísel {sum(1 for _s, c in check if c['cislo'])}.")
        out += [f"  str. {s}: {c['text']}" + (f"  (jiné čtení: {c['jinak']})" if c["jinak"] else "") for s, c in check[:40]]
    return "\n".join(out)


def reader(rep: dict) -> str:
    """Kdo četl, jednou větou pro souhrn a okno výsledku: „OCR-boy 0.6.1, rychlý profil“ nebo „vestavěné OCR (nouzově: …)“."""
    boy = rep.get("ocrboy")
    if boy:
        from .core.ocrboy import PROFILES
        ver = f" {boy['verze']}" if boy.get("verze") else ""
        return f"OCR-boy{ver}, {PROFILES.get(boy.get('profil'), boy.get('profil'))} profil"
    why = rep.get("nouzove")
    return "vestavěné OCR (" + ", ".join(rep.get("motory", [])) + ")" + (f" – nouzově: {why}" if why else "")


def _tok(s: str) -> list[str]:
    s = unicodedata.normalize("NFC", s).replace("–", "-").replace("—", "-").replace("μ", "µ")
    return [t.strip(".,;:()[]\"'„“") for t in s.split() if t.strip(".,;:()[]\"'„“")]


def trial(a) -> int:
    """Stránky, které text mají, vykreslí jako sken, přečte je a porovná s pravým textem. Dokument nikam neposílá.
    Je-li k dispozici i OCR z Windows, zkusí každý motor zvlášť i oba dohromady – tím se dají porovnat na vlastních dokumentech."""
    from PIL import Image

    from .core import ocr, ocr_layout, ocr_out
    doc = pymupdf.open(a.pdf)
    if doc.is_encrypted and not doc.authenticate(a.heslo or ""):
        print("Soubor je chráněný heslem (--heslo).", file=sys.stderr)
        return 2
    pages = []
    for i in range(doc.page_count):
        truth = _tok(doc[i].get_text())
        if len(truth) >= 30:
            pix = doc[i].get_pixmap(dpi=a.dpi, alpha=False)
            pages.append((i + 1, truth, Image.frombytes("RGB", (pix.width, pix.height), pix.samples)))
        if len(pages) >= a.stran:
            break
    if not pages:
        print("Dokument nemá stránky s textem, na kterých by šlo OCR vyzkoušet.")
        return 0
    have = tuple(ocr.engines())
    configs = [("tess",), ("win",), ("tess", "win")] if "win" in have else [have]
    for engs in configs:
        rows = []
        for no, truth, img in pages:
            res = ocr.recognize_image(img, a.dpi, engs=engs)
            got = _tok(ocr_layout.page_text(res))
            tc, gc = Counter(truth), Counter(got)
            words = 100 * sum((tc & gc).values()) / len(truth)
            order = 100 * sum(b.size for b in SequenceMatcher(None, truth, got, autojunk=False).get_matching_blocks()) / len(truth)
            tn = Counter(t for t in truth if re.search(r"\d", t))
            nums = 100 * sum((tn & gc).values()) / max(1, sum(tn.values()))
            pool, silent = Counter(truth), 0
            for w in res.words:
                t = (_tok(w.text) or [""])[0]
                if pool[t] > 0:
                    pool[t] -= 1
                elif re.search(r"\d", t) and not w.uncertain:
                    silent += 1
            marked = 100 * sum(w.uncertain for w in res.words) / max(1, len(res.words))
            g = ocr_out.grade(res)[0]
            rows.append((words, nums, silent, marked))
            print(f"[{'+'.join(res.engines)}] strana {no}: slova {words:.1f} %, ve správném pořadí {order:.1f} %, čísla {nums:.1f} % z {sum(tn.values())}, "
                  f"neoznačené chyby čísel {silent}, ke kontrole označeno {marked:.1f} % slov, semafor {g}", flush=True)
        n = len(rows)
        print(f"[{'+'.join(engs)}] průměr z {n} stran při {a.dpi} DPI: slova {sum(r[0] for r in rows) / n:.1f} %, čísla {sum(r[1] for r in rows) / n:.1f} %, "
              f"neoznačené chyby čísel celkem {sum(r[2] for r in rows)}, ke kontrole označeno {sum(r[3] for r in rows) / n:.1f} % slov.", flush=True)
    print("Pozn.: stránka vykreslená z PDF je čistší než skutečný sken; ber to jako horní odhad.")
    return 0
