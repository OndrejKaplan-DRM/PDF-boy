"""Výstupy OCR přes OCR-boy: prohledávatelná kopie (neviditelná textová vrstva po řádcích, D-045), text, tabulky
do CSV, semafor spolehlivosti a místa ke kontrole. Rozhraní a tvar zprávy jsou stejné jako u vestavěného OCR
(core/ocr_out.run), takže okno, příkazová řádka i testy výsledku nepoznají rozdíl – jen ve zprávě je
`"motory": ["ocr-boy"]` a oddíl `"ocrboy"`. Bez Pillow, numpy a OpenCV.

Semafor dává OCR-boy (smlouva 1: `semafor` stránky); PDF-boy ho jen zpřísní o to, co sám vidí (skoro prázdná strana,
razítka a rukopis, které se nečtou, kontrola, která nesedí). Jak semafor sedí se skutečnou chybovostí, měří
`tests/ocr_bench.py --motor ocrboy` (docs/OCR_MERENI_OCRBOY.md)."""
from __future__ import annotations

import math
import os
import shutil
import tempfile
import time

import pymupdf

from . import docinfo, ocrboy, paper, steady
from . import ocrboy_geo as geo
from . import ocrboy_page as bpage
from .ocr_common import GRADES, RED_UNCERTAIN, csv_body, save_copy, strip_text, write_csv, write_text

RED_LINES = 0.30                 # nad tolik řádků s nesedícím počtem znaků je stránka červená (pravidlo OCR-boy)
PHASE_GAP = 0.05                 # s: nejvýš jedno hlášení o přečteném řádku za tuto dobu (okno se nezahlcuje)


# ---------- semafor a zpráva ----------
def grade(bp: bpage.Page) -> tuple[str, str, dict]:
    """Semafor stránky: (barva, proč, čísla pro přehled). Základ je semafor OCR-boy; červená a zelená se ověřují počty."""
    words = bp.words
    n = len(words)
    unsure = [w for w in words if w.uncertain]
    nums = [w for w in words if w.number]
    hand = sum(1 for w in words if w.hand)
    bad_lines = [ln for ln in bp.lines if any(f in bpage.LINE_FLAGS for f in ln.flags)]
    failed = [c for c in bp.checks if not c["ok"]]
    st = {"slov": n, "nejistych": len(unsure), "cisel": len(nums), "nejistych_cisel": sum(1 for w in nums if w.uncertain),
          "razitek": bp.stamps, "rukopis": hand, "radku": len(bp.lines), "radku_ke_kontrole": len(bad_lines),
          "kontrol": len(bp.checks), "kontrol_nesedi": len(failed), "semafor_ocrboy": bp.semafor}
    if bp.source == "vrstva":
        return "žlutá", "stránka má vlastní text, OCR-boy ji nečetl z obrazu", st
    if n < 5:
        return "červená", "na stránce se nepodařilo přečíst skoro nic", st
    share = len(unsure) / n
    if share > RED_UNCERTAIN:
        return "červená", f"nejistých slov je {share:.0%}", st
    if bp.lines and len(bad_lines) / len(bp.lines) > RED_LINES:
        return "červená", f"u {len(bad_lines)} z {len(bp.lines)} řádků nesedí počet znaků s obrazem", st
    if bp.semafor == "červená":
        return "červená", "OCR-boy stránce nevěří", st
    clean = not unsure and not bad_lines and not bp.flags and not bp.stamps and not failed
    if clean and bp.semafor in ("zelená", ""):
        return "zelená", "oba motory se shodly, počty znaků sedí s obrazem", st
    why = []
    if st["nejistych_cisel"]:
        why.append(f"čísel ke kontrole: {st['nejistych_cisel']}")
    if len(unsure) - st["nejistych_cisel"]:
        why.append(f"slov ke kontrole: {len(unsure) - st['nejistych_cisel']}")
    if hand:
        why.append(f"z toho možná rukopis: {hand}")
    if bad_lines:
        why.append(f"řádků s nesedícím počtem znaků: {len(bad_lines)}")
    if failed:
        why.append(f"kontrol, které nesedí: {len(failed)}")
    if bp.stamps:
        why.append(f"razítka nebo podpisy: {bp.stamps}")
    why += bp.flags
    return "žlutá", ", ".join(why) or "OCR-boy doporučuje stránku zkontrolovat", st


def notes_of(bp: bpage.Page) -> list[str]:
    """Co se se stránkou při čtení dělo – jen to, co uživateli něco říká (zvětšení ne)."""
    out = [s for s in bp.steps if not s.startswith("zvětšeno")]
    out += bp.flags
    if bp.stamps:
        out.append(f"barevná razítka nebo podpisy: {bp.stamps} (nečtou se; v kopii zůstávají jako obraz)")
    ok = [c for c in bp.checks if c["ok"]]
    if ok:
        out.append("kontroly bez čtení písmen sedí: " + ", ".join(sorted({c["druh"] for c in ok})))
    for c in bp.checks:
        if not c["ok"]:
            out.append(f"kontrola nesedí: {c['druh']} {c['text']}".strip())
    return out + list(bp.notes)


def page_report(bp: bpage.Page) -> dict:
    g, why, st = grade(bp)
    check = [{"text": w.text, "jinak": w.alt, "proc": list(w.why) or ["nejisté"], "cislo": w.number, "rect": w.rect}
             for w in bp.words if w.uncertain]
    for ln in bp.lines:
        for f in ln.flags:
            if f in bpage.LINE_FLAGS:
                text = ln.text if len(ln.text) <= 70 else ln.text[:67] + "…"
                check.append({"text": text, "jinak": "", "proc": [bpage.LINE_FLAGS[f]], "cislo": any(w.number for w in ln.words),
                              "rect": ln.rect})
    return {"strana": bp.index + 1, "semafor": g, "proc": why, "pocty": st, "poznamky": notes_of(bp),
            "tabulek": len(bp.tables), "kontrola": check, "motory": ["ocr-boy"], "presna_poloha": bp.exact}


# ---------- textová vrstva ----------
def add_layer(page: pymupdf.Page, bp: bpage.Page, font: pymupdf.Font | None = None) -> int:
    """Neviditelný text přesně nad obrazem slov; obraz stránky se nemění. Vrací počet zapsaných slov.
    Řádek má jedno účaří, jeden směr a jednu velikost písma (D-045); šířku slova dorovná vodorovné měřítko 0,3–3×.
    Slova jsou v bodech zobrazené stránky (tak je dává OCR-boy); u stránky s /Rotate se převádějí zpět do neotočené."""
    if bp.source == "vrstva":                                       # stránka text má, OCR-boy nic nečetl: nic nepřidávat
        return 0
    font = font or pymupdf.Font("helv")
    back = page.derotation_matrix                                   # TextWriter píše v souřadnicích neotočené stránky
    slip = paper.slip(page)
    n = 0
    for ln in bp.lines:
        if not 2.0 <= ln.size <= 400.0:
            continue
        b0, b1 = pymupdf.Point(ln.base[0], ln.base[1]) * back, pymupdf.Point(ln.base[2], ln.base[3]) * back
        length = math.hypot(b1.x - b0.x, b1.y - b0.y)
        dx, dy = ((b1.x - b0.x) / length, (b1.y - b0.y) / length) if length > 0.5 else (1.0, 0.0)
        for w in ln.words:
            corners = [pymupdf.Point(w.quad[k], w.quad[k + 1]) * back for k in (0, 2, 4, 6)]
            ts = [(c.x - b0.x) * dx + (c.y - b0.y) * dy for c in corners]                      # průmět rohů slova na účaří
            t0, t1 = min(ts), max(ts)
            natural = font.text_length(w.text, fontsize=ln.size)
            if natural <= 0 or t1 - t0 <= 0:
                continue
            sx = min(3.0, max(0.3, (t1 - t0) / natural))
            org = pymupdf.Point(b0.x + dx * t0, b0.y + dy * t0) + slip
            tw = pymupdf.TextWriter(page.rect)
            tw.append(org, w.text, font=font, fontsize=ln.size)
            tw.write_text(page, render_mode=3, morph=(org, pymupdf.Matrix(dx * sx, -dy * sx, dy, dx, 0, 0)))   # y nahoru
            n += 1
    return n


def text_export(results: dict) -> str:
    out = []
    for i in sorted(results):
        bp = results[i]
        g, why, _st = grade(bp)
        out.append(f"=== Strana {i + 1} – semafor: {g} ({GRADES[g]}{'; ' + why if why else ''}) ===")
        out.append(bp.text)
        unc = [w.text + (f" (jiné čtení: {w.alt})" if w.alt else "") for w in bp.words if w.uncertain]
        if unc:
            out.append("--- ke kontrole: " + " | ".join(unc))
        lines = [ln.text for ln in bp.lines if any(f in bpage.LINE_FLAGS for f in ln.flags)]
        if lines:                                                   # počet znaků řádku nesedí s obrazem: zkontrolovat celý
            out.append("--- řádky ke kontrole: " + " | ".join(lines))
        out.append("")
    return "\n".join(out)


def csv_tables(results: dict) -> list[tuple[str, str]]:
    out = []
    for i in sorted(results):
        for k, table in enumerate(results[i].tables, 1):
            out.append((f"strana-{i + 1:03d}-tabulka-{k}.csv", csv_body(table)))
    return out


# ---------- vstup pro OCR-boy a plocha zdroje na stránce ----------
def source_rect(page: pymupdf.Page, source: dict | None) -> tuple[tuple, bool]:
    """Plocha zobrazené stránky, kterou pokrývá obraz, ze kterého OCR-boy četl → ((x0, y0, x1, y1), jistě?).
    OCR-boy bere sken tvořený jedním obrázkem v původním rozlišení (obraz = rámeček obrázku), jinak stránku vykreslí
    ve 300 DPI (obraz = celá stránka). Který postup použil, se pozná z rozměru zdroje v události „puvodni“."""
    r = page.rect
    whole = (r.x0, r.y0, r.x1, r.y1)
    w, h = (float(source.get("w") or 0), float(source.get("h") or 0)) if source else (0.0, 0.0)
    if w <= 0 or h <= 0:
        return whole, False
    if abs(w - r.width * 300 / 72) <= 2.5 and abs(h - r.height * 300 / 72) <= 2.5:
        return whole, True
    boxes = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info(xrefs=True) if i.get("xref")]
    if len(boxes) == 1 and not page.rotation and boxes[0].width > 0 and boxes[0].height > 0:
        b = boxes[0]
        if abs((w / h) / (b.width / b.height) - 1) <= 0.03:
            return (b.x0, b.y0, b.x1, b.y1), True
    return whole, abs((w / h) / (r.width / r.height) - 1) <= 0.01


def _runs(pages: list[int]) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for p in pages:
        if out and p == out[-1][1] + 1:
            out[-1][1] = p
        else:
            out.append([p, p])
    return [(a, b) for a, b in out]


def prepare_input(doc: pymupdf.Document, pdf: str, todo: list[int], strip: set[int],
                  locked: bool = False) -> tuple[str, list[int], str | None]:
    """Soubor, který dostane OCR-boy → (cesta, čísla stran v něm, dočasná složka nebo None).
    Původní soubor jde předat přímo, jen když se otevírá bez hesla a z žádné čtené strany se neodstraňuje text;
    jinak dočasná kopie čtených stran bez hesla a bez staré textové vrstvy (OCR-boy heslo nepřijímá a stránku
    s viditelným textem by nečetl z obrazu). `locked` se zjišťuje před odemčením (po něm už `is_encrypted` neplatí
    a `needs_pass` se volat nesmí)."""
    if not locked and not strip:
        return pdf, list(todo), None
    tmp = tempfile.mkdtemp(prefix="pdfboy-ocrvstup-")
    part = pymupdf.open()
    for a, b in _runs(todo):
        part.insert_pdf(doc, from_page=a, to_page=b)
    for k, i in enumerate(todo):
        if i in strip:
            strip_text(part[k])
    path = os.path.join(tmp, "strany.pdf")
    part.save(path)
    part.close()
    return path, list(range(len(todo))), tmp


def _boxes(words: list) -> list:
    return [[*w.rect, int(w.uncertain)] for w in words]


# ---------- celý běh ----------
def run(pdf: str, *, pages: list[int] | None = None, out_pdf: str = "", out_txt: str = "", out_csv: str = "",
        password: str = "", progress=None, replace: bool = False, profile: str = "rychly", tool=None, phase=None,
        out_model: str = "") -> dict:
    """Rozpozná stránky bez textu (a obrázky na stránkách s textem) přes OCR-boy a zapíše zvolené výstupy.
    Vstupní soubor se neotvírá pro zápis; výstupy se píší atomicky a nikdy nepřepisují existující soubor.
    phase(text, **údaje) hlásí kroky (okno: pruh průběhu a čtecí rámeček). Chyba OCR-boy → ocrboy.OcrBoyError."""
    tool = tool or ocrboy.locate()
    if tool is None:
        raise ocrboy.OcrBoyError("OCR-boy vedle PDF-boy není.")
    say = phase or (lambda *_a, **_k: None)
    doc = pymupdf.open(pdf)
    locked = bool(doc.is_encrypted)                                 # před odemčením: soubor chce heslo
    if locked and not doc.authenticate(password or ""):
        raise RuntimeError("Soubor je chráněný heslem.")
    steady.load_all(doc)
    scope = list(pages if pages is not None else range(doc.page_count))
    replaced = []
    if replace:                                                     # rozbitou vrstvu skenu nahradit novým čtením (D-039)
        for i in scope:
            q = docinfo.layer_quality(doc[i])
            if (q is not None and q >= docinfo.REPLACE_FROM) or docinfo.scanner_layer(doc[i]):
                strip_text(doc[i])
                replaced.append(i)
    kinds = {i: docinfo.page_kind(doc[i]) for i in scope}
    todo = [i for i in scope if kinds[i] in ("sken", "smíšená")]
    mixed = {i for i in todo if kinds[i] == "smíšená"}
    rep = {"soubor": pdf, "stran": doc.page_count, "motory": ["ocr-boy"], "jazyk": "ces", "strany": [], "vystupy": {},
           "ocrboy": {"profil": profile, "cesta": tool.cli, "verze": tool.version}}
    results: dict[int, bpage.Page] = {}
    if todo:
        src, numbers, tmp = prepare_input(doc, pdf, todo, mixed | set(replaced), locked)   # na disku stará vrstva ještě je
        seen = pymupdf.open(src) if tmp else doc                    # tentýž soubor, který čte OCR-boy: plocha zdroje na stránce
        try:
            _read(tool, src, numbers, todo, seen, doc, mixed, profile, results, rep, say, progress)
        finally:
            if tmp:
                seen.close()
                shutil.rmtree(tmp, ignore_errors=True)
    rep["preskoceno"] = doc.page_count - len(todo) if pages is None else len(pages) - len(todo)
    rep["nahrazeno"] = [i + 1 for i in replaced]
    if out_model and results:                                       # totéž čtení i pro kontrolu a převod do Wordu a Excelu
        say("skládám odstavce a tabulky pro Word a Excel")
        rep["vystupy"]["model"], rep["prevod"] = _conv_model(doc, pdf, scope, results, mixed, out_model, pages)
    if out_pdf and results:
        say("zapisuji prohledávatelnou kopii")
        font = pymupdf.Font("helv")
        turned = []
        for i, bp in results.items():
            add_layer(doc[i], bp, font)
            docinfo.mark_own(doc[i])
            if bp.turn:                                             # v kopii stranu otočit, ať se čte (vrstva se otočí s ní)
                doc[i].set_rotation((doc[i].rotation + 360 - bp.turn) % 360)
                turned.append(i + 1)
        rep["otoceno"] = turned
        rep["vystupy"]["pdf"] = save_copy(doc, out_pdf)
    if out_txt and results:
        rep["vystupy"]["txt"] = write_text(out_txt, text_export(results))
    if out_csv and results:
        files = write_csv(out_csv, csv_tables(results))
        if files:
            rep["vystupy"]["csv"] = files
    doc.close()
    return rep


def _conv_model(doc, pdf: str, scope: list[int], results: dict, mixed: set, out_model: str, pages) -> tuple[str, dict]:
    """Model pro okno „Převod – pracovní kopie“ z právě přečtených stran (bez druhého čtení): strany od OCR-boy přes
    conv_boy, strany s vlastním textem z textu PDF. Volat před zápisem textové vrstvy do `doc`."""
    from . import conv_boy, convert
    from .conv_model import Doc
    cdoc = Doc(title=os.path.splitext(os.path.basename(pdf))[0])
    for i in scope:
        if i in results and i not in mixed:
            cdoc.pages.append(conv_boy.page_from_boy(doc[i], results[i]))
        else:
            page = convert.text_page(doc[i])
            if i in mixed:
                page.warnings.append("text přečtený v obrázcích této strany je jen v kopii PDF, ne v převodu")
            cdoc.pages.append(page)
    convert._join_split_tables(cdoc)
    path = convert.write_model(cdoc, pdf, out_model, list(scope) if pages is not None else None)
    return path, convert.report(cdoc, {})


def _read(tool, src: str, numbers: list[int], todo: list[int], seen, doc, mixed: set, profile: str,
          results: dict, rep: dict, say, progress) -> None:
    """Běh OCR-boy: události → průběh pro okno; stránky ze smlouvy (`pdf.strany`) → slova v bodech stránky a zpráva."""
    sources: dict[int, dict] = {}
    live: dict[int, geo.Mapper] = {}
    counts: dict[int, int] = {}
    done, last = 0, 0.0

    def finish(i: int, bp: bpage.Page) -> None:
        if i in mixed:
            _keep_extra(bp, doc[i])
        results[i] = bp
        rep["strany"].append(page_report(bp))

    with ocrboy.Run(tool.cli, src, pages=numbers, profile=profile) as job:
        say("spouštím OCR-boy (načítá motory)")
        for ev in job:
            krok, k = ev["krok"], int(ev.get("strana") or 0)
            if not 1 <= k <= len(todo):
                if krok == "nacteno":
                    say(f"OCR-boy načetl stran: {ev.get('stran', len(todo))}")
                continue
            i = todo[k - 1]
            if krok == "strana":
                say("strana", strana=i + 1, poradi=k, z=len(todo))
            elif krok == "puvodni":
                if k in sources:                                   # rychlý profil čte stránku podruhé (nízká shoda: zkouší otočení)
                    say("strana", strana=i + 1, poradi=k, z=len(todo))
                    say("nízká shoda motorů: čtu stránku znovu a zkouším ji otočit")
                else:
                    say("hledám list a rovnám stránku")
                sources[k] = ev
            elif krok == "upraveno":
                rect, _sure = source_rect(seen[numbers[k - 1]], sources.get(k))
                live[k] = geo.Mapper(ev.get("w") or 1, ev.get("h") or 1, {"kroky": ev.get("kroky") or []}, rect, sources.get(k))
                counts[k] = 0
            elif krok == "radky":
                say(f"nalezeno řádků: {len(ev.get('boxy') or [])}; čtu dvěma motory")
            elif krok == "hlas" and k in live:
                counts[k] += 1
                now = time.monotonic()
                if now - last >= PHASE_GAP:                        # čtecí rámeček v okně; ukázka postupu nesmí čtení shodit
                    try:
                        boxes = [[*geo.bbox(live[k].quad(w[1])), int(bool(w[2]))] for w in ev.get("slova") or []]
                    except (TypeError, ValueError, IndexError, ZeroDivisionError):
                        boxes = []
                    if boxes:
                        last = now
                        say("řádek", boxy=boxes, cislo=counts[k])
            elif krok in ("kontroly", "rozvrzeni"):
                say("kontrolní součty a rozvržení stránky")
            elif krok == "strana_hotova":
                done += 1
                if "page" in ev:                                   # OCR-boy 0.6.x: stránka hned, poloha dopočítaná
                    rect, sure = source_rect(seen[numbers[k - 1]], sources.get(k))
                    bp = bpage.page_from_legacy(i, ev["page"], rect, sources.get(k))
                    if not sure and bp.exact:
                        bp.exact = False
                        bp.notes.append("poloha textu v kopii je přibližná (neznámý zdrojový obraz stránky)")
                    bp.notes.append("OCR-boy je starší než smlouva 1 – aktualizuj ho (přesnější poloha textu u fotek)")
                    finish(i, bp)
                    say("slova", boxy=_boxes(bp.words), hotovo=True)
                    if progress:
                        progress(done, len(todo), rep["strany"][-1])
                else:
                    n = int(ev.get("ke_kontrole") or 0)
                    if progress:
                        progress(done, len(todo), {"strana": i + 1, "semafor": "přečteno",
                                                   "proc": f"slov ke kontrole: {n}" if n else "bez označených slov"})
        if job.contract and job.pdf is not None:                   # smlouva 1: všechny stránky najednou z MODEL.json
            say("přebírám přečtený text od OCR-boy")
            where = {n: k for k, n in enumerate(numbers)}
            for s in job.pdf.get("strany") or []:
                k = where.get(int(s.get("strana") or 0) - 1)
                if k is None or todo[k] in results:
                    continue
                bp = bpage.page_from_contract(todo[k], s)
                if s.get("chyba"):                                 # OCR-boy 0.9+: jedna vadná strana nezastaví ostatní
                    bp.notes.append(f"stranu se nepodařilo přečíst ({s['chyba']})")
                size = s.get("rozmer") or []
                r = seen[numbers[k]].rect
                if len(size) == 2 and (abs(size[0] - r.width) > 2 or abs(size[1] - r.height) > 2):
                    bp.exact = False
                    bp.notes.append("poloha textu v kopii je přibližná (OCR-boy hlásí jiný rozměr stránky)")
                finish(todo[k], bp)
            rep["strany"].sort(key=lambda p: p["strana"])
        rep["ocrboy"].update(motory=job.engines or (job.pdf or {}).get("motory") or {}, smlouva=job.contract, sekund=job.seconds,
                             verze=(job.pdf or {}).get("verze") or rep["ocrboy"].get("verze") or "")
    missing = [i + 1 for i in todo if i not in results]
    if missing:
        raise ocrboy.OcrBoyError(f"OCR-boy nevrátil strany {missing[:10]}.")
    rep["ocrboy"]["velikosti"] = bpage.unify_sizes(list(results.values()))     # pár velikostí písma na dokument, ne řádek co velikost


def _keep_extra(bp: bpage.Page, page: pymupdf.Page) -> None:
    """Stránka, která už text má: nechat jen slova přečtená navíc v obrázcích (ne ta, která leží na existujícím textu)."""
    have = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
    for ln in bp.lines:
        keep = []
        for w in ln.words:
            x0, y0, x1, y1 = w.rect
            c = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
            if not any(r.contains(c) for r in have):
                keep.append(w)
        ln.words = keep
    bp.lines = [ln for ln in bp.lines if ln.words]
    bp.notes.append("stránka už text má; přečteno jen to, co je navíc v obrázcích")
