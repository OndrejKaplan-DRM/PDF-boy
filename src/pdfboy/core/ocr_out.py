"""Výstupy OCR: semafor spolehlivosti, prohledávatelná kopie (neviditelná textová vrstva nad nezměněným
obrazem stránky), text, tabulky do CSV a seznam míst ke kontrole. Meze semaforu jsou nastavené podle měření
na 100 zkušebních případech (docs/OCR_MERENI.md)."""
from __future__ import annotations

import csv
import io
import os

import pymupdf

from . import docinfo, ocr, ocr_layout, safeio

GREEN_UNCERTAIN = 0.04           # nejvýš tolik nejistých slov pro zelenou
RED_UNCERTAIN = 0.15             # nad tolik nejistých slov je stránka červená
RED_WORDLIKE = 0.60              # pod tolik „slovům podobných“ slov je stránka červená
YELLOW_UNREAD = 0.015            # nad tolik nepřečtené „textové“ plochy už ne zelená
RED_UNREAD = 0.30                # nad tolik je stránka červená
MARK = docinfo.OWN_MARK          # klíčové slovo v kopii po OCR: vrstva je naše (docinfo.own_layer)
GRADES = {"zelená": "text je spolehlivý ke čtení a hledání; čísla ověřte namátkou",
          "žlutá": "zkontrolujte označená místa, hlavně čísla",
          "červená": "na rozpoznaný text nespoléhejte; důležité údaje opište z obrazu"}


def grade(res) -> tuple[str, str, dict]:
    """Semafor stránky: (barva, proč, čísla pro přehled). Počítá jen z toho, co program o svém čtení ví:
    kolik slov přečetl při kontrolním čtení jinak, kolik má podezřelý tvar a kolik vypadá jako slova."""
    words = [w for w in res.words if w.kind == "text"]
    n = len(words)
    alpha = [w.text for w in words if not any(c.isdigit() for c in w.text) and len(w.text.strip(".,;:()")) > 1]
    nums = [w for w in words if "číslo" in w.flags]
    st = {"slov": n, "nejistych": sum(w.uncertain for w in words), "cisel": len(nums),
          "nejistych_cisel": sum(w.uncertain for w in nums), "razitek": res.stamps,
          "slovum_podobnych": round(ocr.plausibility(alpha) / len(alpha), 3) if alpha else 0.0}
    share = st["nejistych"] / n if n else 1.0
    if n < 5 and any(nt.startswith("stránka už text má") for nt in res.notes):
        return "žlutá", "stránka už má vlastní text (nečetl se znovu); v obrázcích navíc nic k přečtení", st
    if n < 5:
        return "červená", "na stránce se nepodařilo přečíst skoro nic", st
    st["neprecteno"] = round(res.unread, 3)
    if res.unread > RED_UNREAD:
        return "červená", f"velká část stránky ({res.unread:.0%}) se nepřečetla", st
    if share > RED_UNCERTAIN or st["slovum_podobnych"] < RED_WORDLIKE:
        return "červená", f"nejistých slov je {share:.0%}", st
    if share <= GREEN_UNCERTAIN and st["nejistych_cisel"] == 0 and not res.stamps and res.unread <= YELLOW_UNREAD:
        return "zelená", "kontrolní čtení se shodlo, čísla mají běžný tvar", st
    why = []
    if st["nejistych_cisel"]:
        why.append(f"čísel ke kontrole: {st['nejistych_cisel']}")
    if st["nejistych"] - st["nejistych_cisel"]:
        why.append(f"slov ke kontrole: {st['nejistych'] - st['nejistych_cisel']}")
    if res.stamps:
        why.append(f"razítka: {res.stamps}")
    if res.unread > YELLOW_UNREAD:
        why.append(f"nepřečtená část stránky: {res.unread:.0%}")
    return "žlutá", ", ".join(why), st


def _affine(res) -> tuple:
    """Zobrazení narovnaný rámec → zobrazená stránka: (a, b, c, d, e, f), x' = a·x + c·y + e.
    TextWriter bere souřadnice zobrazené stránky (otočení stránky /Rotate si řeší sám)."""
    o, px, py = res.to_page(0, 0), res.to_page(100, 0), res.to_page(0, 100)
    return ((px[0] - o[0]) / 100, (px[1] - o[1]) / 100, (py[0] - o[0]) / 100, (py[1] - o[1]) / 100, o[0], o[1])


def _local_affine(res, x: float, y: float) -> tuple:
    """Lineární přiblížení zobrazení v okolí bodu (x, y) – u narovnané fotky (perspektiva) má každé slovo vlastní."""
    o, px, py = res.to_page(x, y), res.to_page(x + 10, y), res.to_page(x, y + 10)
    a, b, c, d = (px[0] - o[0]) / 10, (px[1] - o[1]) / 10, (py[0] - o[0]) / 10, (py[1] - o[1]) / 10
    return a, b, c, d, o[0] - a * x - c * y, o[1] - b * x - d * y


def line_metrics(words: list) -> list[tuple[float, float]]:
    """Ke každému slovu (velikost písma, účaří) jeho řádku. Slova jednoho řádku mají společné účaří a velikost,
    velikosti na stránce se sjednotí do několika tříd (rozdíl do 12 % = táž velikost): běžný dokument má málo
    velikostí písma a výběr textu pak nekolísá slovo od slova (Ondřej 2026-12-10)."""
    if not words:
        return []
    hs = sorted(w.y1 - w.y0 for w in words)
    med = max(1.0, hs[len(hs) // 2])
    order = sorted(range(len(words)), key=lambda i: (words[i].y0 + words[i].y1) / 2)
    lines, cur, mid = [], [], 0.0
    for i in order:
        c = (words[i].y0 + words[i].y1) / 2
        if cur and c - mid > 0.45 * med:
            lines.append(cur)
            cur = []
        cur.append(i)
        mids = sorted((words[j].y0 + words[j].y1) / 2 for j in cur)
        mid = mids[len(mids) // 2]
    lines.append(cur)
    sizes, bases = [], []
    for ln in lines:
        body = [i for i in ln if len(words[i].text.strip(".,;:()")) >= 2] or ln
        h = sorted(words[i].y1 - words[i].y0 for i in body)
        b = sorted(words[i].y1 - 0.18 * (words[i].y1 - words[i].y0) for i in body)
        sizes.append(0.95 * h[len(h) // 2])
        bases.append(b[len(b) // 2])
    classes: list[list[float]] = []
    for v in sorted(sizes):
        if classes and v <= classes[-1][0] * 1.12:
            classes[-1].append(v)
        else:
            classes.append([v])
    snap = {}
    for cl in classes:
        for v in cl:
            snap[v] = cl[len(cl) // 2]
    out: list[tuple[float, float]] = [(0.0, 0.0)] * len(words)
    for ln, v, base in zip(lines, sizes, bases):
        for i in ln:
            out[i] = (snap[v], base)
    return out


def add_layer(page: pymupdf.Page, res, font: pymupdf.Font | None = None) -> int:
    """Přidá na stránku neviditelný text přesně pod/nad obraz slov. Obraz stránky se nemění. Vrací počet slov.
    Velikost písma a účaří jsou společné pro řádek (line_metrics), šířku slova dorovná vodorovné měřítko."""
    font = font or pymupdf.Font("helv")
    metrics = line_metrics(res.words)
    photo = getattr(res, "unwarp", None) is not None              # fotka: zobrazení není afinní, každé slovo vlastní
    aff = None if photo else _affine(res)
    n = 0
    for w, (size, base) in zip(res.words, metrics):
        length = font.text_length(w.text, fontsize=size) if size > 0 else 0
        if length <= 0 or w.x1 <= w.x0:
            continue
        a, b, c, d, e, f = _local_affine(res, (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2) if photo else aff
        sx = min(3.0, max(0.3, (w.x1 - w.x0) / length))
        org = pymupdf.Point(a * w.x0 + c * base + e, b * w.x0 + d * base + f)   # počátek slova na zobrazené stránce
        tw = pymupdf.TextWriter(page.rect)
        tw.append(org, w.text, font=font, fontsize=size)
        tw.write_text(page, render_mode=3, morph=(org, pymupdf.Matrix(a * sx, -b * sx, -c, d, 0, 0)))   # y nahoru
        n += 1
    return n


def upright_turn(res) -> int:
    """O kolik čtvrtotáček (90, 180, 270 proti směru hodin) OCR stránku otočilo, aby se dala číst; 0 = neotáčelo."""
    for t in res.turns:
        if t[0] in (90.0, 180.0, 270.0):
            return int(t[0])
    return 0


def word_rect(res, w) -> list[float]:
    """Obdélník slova v souřadnicích zobrazené stránky (pro skok na místo a výřez obrazu)."""
    return ocr.word_box(res, w)


def page_report(index: int, res) -> dict:
    g, why, st = grade(res)
    check = [{"text": w.text, "jinak": w.alt, "proc": sorted(w.flags - {"číslo", "tabulka"}) or [w.kind],
              "cislo": "číslo" in w.flags, "rect": word_rect(res, w)} for w in res.words if w.uncertain]
    return {"strana": index + 1, "semafor": g, "proc": why, "pocty": st, "poznamky": res.notes,
            "tabulek": len(ocr_layout.page_tables(res)), "kontrola": check, "motory": list(res.engines)}


def text_export(results: dict) -> str:
    out = []
    for i in sorted(results):
        res = results[i]
        g, why, _st = grade(res)
        out.append(f"=== Strana {i + 1} – semafor: {g} ({GRADES[g]}{'; ' + why if why else ''}) ===")
        out.append(ocr_layout.page_text(res))
        unc = [w.text + (f" (jiné čtení: {w.alt})" if w.alt else "") for w in res.words if w.uncertain]
        if unc:
            out.append("--- ke kontrole: " + " | ".join(unc))
        out.append("")
    return "\n".join(out)


def csv_tables(results: dict) -> list[tuple[str, str]]:
    """[(název souboru, obsah)] – středník jako oddělovač (český Excel), jedna tabulka = jeden soubor."""
    out = []
    for i in sorted(results):
        for k, table in enumerate(ocr_layout.page_tables(results[i]), 1):
            buf = io.StringIO()
            csv.writer(buf, delimiter=";", lineterminator="\r\n").writerows(table)
            out.append((f"strana-{i + 1:03d}-tabulka-{k}.csv", buf.getvalue()))
    return out


def strip_text(page: pymupdf.Page):
    """Odstraní ze stránky textovou vrstvu; obraz skenu, kresby a poznámky zůstanou."""
    page.add_redact_annot(page.rect)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)


def run(pdf: str, *, pages: list[int] | None = None, out_pdf: str = "", out_txt: str = "", out_csv: str = "",
        lang: str | None = None, careful: bool = True, engs: tuple | None = None, password: str = "",
        progress=None, replace: bool = False) -> dict:
    """Rozpozná stránky bez textu (a obrázky na stránkách s textem) a zapíše zvolené výstupy.
    Vstupní soubor se neotvírá pro zápis; výstupy se píší atomicky a nikdy nepřepisují existující soubor."""
    doc = pymupdf.open(pdf)
    if doc.is_encrypted and not doc.authenticate(password or ""):
        raise RuntimeError("Soubor je chráněný heslem.")
    engs = tuple(engs or ocr.engines())
    scope = list(pages if pages is not None else range(doc.page_count))
    replaced = []
    if replace:                                                     # rozbitou vrstvu skenu nahradit vlastním OCR (D-039)
        for i in scope:
            q = docinfo.layer_quality(doc[i])
            if (q is not None and q >= docinfo.REPLACE_FROM) or docinfo.scanner_layer(doc[i]):
                strip_text(doc[i])
                replaced.append(i)
    todo = [i for i in scope if ocr.page_kind(doc[i]) in ("sken", "smíšená")]
    results, rep = {}, {"soubor": pdf, "stran": doc.page_count, "motory": list(engs), "jazyk": lang or ocr.default_lang(),
                        "strany": [], "vystupy": {}}
    for k, i in enumerate(todo):
        ocr.phase("strana", strana=i + 1, poradi=k + 1, z=len(todo))
        res = ocr.recognize_page(doc[i], lang=lang, careful=careful, engs=engs)
        results[i] = res
        rep["strany"].append(page_report(i, res))
        if progress:
            progress(k + 1, len(todo), rep["strany"][-1])
    rep["preskoceno"] = doc.page_count - len(todo) if pages is None else len(pages) - len(todo)
    rep["nahrazeno"] = [i + 1 for i in replaced]
    if out_pdf and results:
        ocr.phase("zapisuji prohledávatelnou kopii")
        font = pymupdf.Font("helv")
        turned = []
        for i, res in results.items():
            add_layer(doc[i], res, font)
            docinfo.mark_own(doc[i])
            q = upright_turn(res)
            if q:                                                  # v kopii stranu otočit, ať se čte (vrstva se otočí s ní)
                doc[i].set_rotation((doc[i].rotation + 360 - q) % 360)
                turned.append(i + 1)
        rep["otoceno"] = turned
        meta = dict(doc.metadata or {})
        keys = (meta.get("keywords") or "").strip()
        if MARK not in keys:
            meta["keywords"] = (keys + "; " if keys else "") + MARK
        doc.set_metadata(meta)
        out_pdf = safeio.unique_path(out_pdf)
        safeio.atomic_write(out_pdf, lambda tmp: doc.save(tmp, garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE if not doc.is_encrypted else pymupdf.PDF_ENCRYPT_KEEP))
        rep["vystupy"]["pdf"] = out_pdf
    if out_txt and results:
        out_txt = safeio.unique_path(out_txt)
        safeio.atomic_write_bytes(out_txt, text_export(results).encode("utf-8-sig"))
        rep["vystupy"]["txt"] = out_txt
    if out_csv and results:
        files = csv_tables(results)
        if files:
            os.makedirs(out_csv, exist_ok=True)
            rep["vystupy"]["csv"] = []
            for name, body in files:
                path = safeio.unique_path(os.path.join(out_csv, name))
                safeio.atomic_write_bytes(path, body.encode("utf-8-sig"))
                rep["vystupy"]["csv"].append(path)
    doc.close()
    return rep
