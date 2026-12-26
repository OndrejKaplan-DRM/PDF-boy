"""Oprava textu, který v PDF už je: přepíše řádek písmem dokumentu, ne podobným (D-073).

Vložená písma bývají ořezaná na použité znaky a nemají tabulku znaků, takže je jiné programy umí jen zobrazit. Tady se
znaky dohledají v převodní tabulce (ToUnicode) a na stranu se zapíšou týmiž kódy, jaké používá zbytek dokumentu. Teprve
když písmeno v písmu opravdu není, použije se podobné písmo a uživatel se to dozví předem."""
from __future__ import annotations

import difflib
from statistics import median

import pymupdf

from . import atop, catalog, leading, onscan, owners, reflow, shift, snap
from .dropped import SPOKEN
from .faces import Faces, model


FLAGS = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES


def _level(d) -> pymupdf.Matrix:
    """Otočení, po kterém řádek se směrem d běží zleva doprava."""
    return pymupdf.Matrix(d[0], -d[1], d[1], d[0], 0, 0)


def _touches(line: pymupdf.Rect, pick: pymupdf.Rect) -> bool:
    """Zasahuje výběr do řádku? Soused nad a pod ním, kterého se jen dotýká, se nepočítá."""
    return (min(line.y1, pick.y1) - max(line.y0, pick.y0) > 0.4 * min(line.height, pick.height)
            and min(line.x1, pick.x1) - max(line.x0, pick.x0) > 0.5)


def lines(page) -> list[dict]:
    """Všechny řádky strany: text, slova, směr, blok a rámeček ve směru řádku. Kusy téhož řádku jsou spojené."""
    out, blocks = [], page.get_text("rawdict", flags=FLAGS)["blocks"]
    _exact(page, blocks)
    for block in blocks:
        for ln in block.get("lines", ()):
            level = _level(ln["dir"])
            skew = min(map(abs, ln["dir"])) > 0.02
            words = _split(ln, level, skew)
            if words:
                box = _bounds(ln, level) if skew else (pymupdf.Rect(ln["bbox"]) * level).normalize()
                out.append({"words": words, "dir": ln["dir"], "block": block["number"], "box": box, "skew": skew})
    _mend_lines(page, out)
    for ln in out:
        ln["text"] = " ".join(w["text"] for w in ln["words"])
    return out


def _exact(page, blocks: list) -> None:
    """Opraví, co se při čtení písmen ztrácí; poznat to jde z jejich rámečků, dokud je PyMuPDF neupraví.
    Velikost: u zúženého textu ji MuPDF počítá z plochy písmene, a vychází proto menší. Opravená slova by byla nižší než jejich
    okolí a řádek s nimi by se nepoznal jako část odstavce (D-132).
    Slitky (ﬁ, ﬀ, v Calibri i ti): jeden obrys, který strana hlásí jako víc písmen; ta další mají nulovou šířku a místo až za obrysem,
    a při posunutí slova by se napsala přes jeho pokračování. Patří proto k prvnímu (D-134)."""
    pymupdf.TOOLS.unset_quad_corrections(True)
    try:
        bare = page.get_text("rawdict", flags=FLAGS)["blocks"]
    finally:
        pymupdf.TOOLS.unset_quad_corrections(False)
    for block, twin in zip(blocks, bare):
        for ln, same in zip(block.get("lines", ()), twin.get("lines", ())):
            if min(map(abs, ln["dir"])) > 0.02:
                continue
            level = _level(ln["dir"])
            for s, t in zip(ln["spans"], same["spans"]):
                tall = (pymupdf.Rect(t["bbox"]) * level).normalize().height / max(1e-6, s["ascender"] - s["descender"])
                if 0.01 < abs(tall / s["size"] - 1) < 0.6:
                    s["size"] = round(tall, 3)
                whole: list[dict] = []
                for c, real in zip(s["chars"], t["chars"]):
                    c["raw"] = [(c["c"], pymupdf.Point(c["origin"]))]
                    if whole and c["c"].isalpha() and whole[-1]["c"][-1:].isalpha() and (pymupdf.Rect(real["bbox"]) * level).normalize().width < 1e-3:
                        whole[-1]["c"] += c["c"]
                        whole[-1]["raw"] += c["raw"]
                    else:
                        whole.append(c)
                s["chars"] = whole


def _mend_lines(page, pieces: list[dict]) -> None:
    """Spojí kusy, které na straně tvoří jeden řádek, i když jsou v obsahu daleko od sebe: slova přepsaná dřívější opravou stojí až za
    ostatním textem a řádek by se při další opravě otevřel jen zčásti (D-132). K sobě patří kusy na stejném účaří s mezerou jako mezi
    slovy, když mezi nimi nevede čára (buňky tabulky)."""
    rows: dict[tuple, list] = {}
    for n, p in enumerate(pieces):
        if not p["skew"]:
            level = _level(p["dir"])
            row = reflow.Row(p["words"], p["dir"], level)
            rows.setdefault((round(p["dir"][0], 3), round(p["dir"][1], 3)), []).append((row, n))
    gone, drawn = set(), {}
    for d, same in rows.items():
        same.sort(key=lambda x: x[0].y)
        k = 0
        while k < len(same):
            group = [same[k]]
            while (k := k + 1) < len(same) and same[k][0].y - group[-1][0].y <= 0.06 * group[-1][0].size:
                group.append(same[k])
            group.sort(key=lambda x: x[0].x0)
            a, home = group[0]
            for b, n in group[1:]:
                gap, wide = b.x0 - a.x1, max([0.5 * a.size, 0.5 * b.size, *(1.35 * g for g in a.gaps + b.gaps)])
                if -0.1 * a.size < gap <= min(wide, 1.2 * a.size) and not _divided(drawn.setdefault(d, []), page, a, b):
                    if gap < 0.06 * a.size:
                        a.words[-1]["tight"] = True                # slovo ve dvou kusech
                    first, other = sorted((home, n))
                    pieces[first] = {**pieces[home], "words": a.words + b.words, "box": pieces[home]["box"] | pieces[n]["box"]}
                    gone.add(other)
                    a, home = reflow.Row(a.words + b.words, a.dir, a.level), first
                else:
                    a, home = b, n
    pieces[:] = [p for n, p in enumerate(pieces) if n not in gone]


def _divided(drawn: list, page, a, b) -> bool:
    """Vede mezi kusy řádku svislá čára? `drawn` = kresba strany ve směru řádku, zjistí se až při první otázce."""
    if not drawn:
        drawn += [[r for r in reflow.drawn(page, a.level) if r.width < 4 and r.height > 0.6 * a.size]]
    return any(a.x1 - 2 < (r.x0 + r.x1) / 2 < b.x0 + 2 and r.y0 < a.y and r.y1 > a.y - 0.4 * a.size for r in drawn[0])


def text_at(vdoc, row: int, rects: list, whole: bool = False) -> dict | None:
    """Řádky pod výběrem připravené k opravě (celé, i s kusy v jiném písmu). None = text tu není. S `whole` jsou řádky, které patří
    k odstavci, spojené do celého odstavce bez zalomení."""
    page = vdoc.load(row)
    every = lines(page)
    picked = _downwards([ln for ln in every if _hit(ln, rects)])
    if not picked:
        return None
    parts = reflow.blocks(page, every, picked, _level) if whole else picked
    letters = [_letters(p) for p in parts]
    area = pymupdf.Rect(pymupdf.EMPTY_RECT())
    for words in letters:
        for word in words:
            for box, back in word:
                area |= (box * back).normalize()
    return {"row": row, "blocks": parts, "text": "\n".join(map(_said, parts)),
            "at": _where(letters, rects), "area": area, "whole": any(not isinstance(p, dict) for p in parts)}


def _downwards(picked: list[dict]) -> list[dict]:
    """Řádky jednoho sloupce shora dolů; celý přepsaný řádek stojí v obsahu strany až na konci."""
    if len(picked) < 2 or any(ln["skew"] or ln["dir"] != picked[0]["dir"] for ln in picked):
        return picked
    down = sorted(picked, key=lambda ln: ln["box"].y1)
    return down if all(min(a["box"].x1, b["box"].x1) > max(a["box"].x0, b["box"].x0) for a, b in zip(down, down[1:])) else picked


def _letters(block) -> list[list[tuple]]:
    """Ke každému písmenu textu bloku jeho místo: slova → [(obdélník ve směru řádku, otočení zpět na stranu)]."""
    one = isinstance(block, dict)
    level, out = _level(block["dir"] if one else block.rows[0].dir), []
    for pieces in [[[w]] for w in block["words"]] if one else [[c.words for c in u] for u in block.units]:
        word: list[tuple] = []
        for k, piece in enumerate(pieces):
            if k:
                word.pop()                                         # rozdělovník na konci řádku v textu odstavce není
            for w in piece:
                marks = [(len(c), (p * level).x) for c, p in w["chars"] if not c.isspace()] + [(0, w["x1"])]
                for (n, a), (_n, b) in zip(marks, marks[1:]):      # slitek písmen má jeden obrys, dělí se rovným dílem
                    step = max(0.0, b - a) / n
                    word += [(pymupdf.Rect(a + step * i, w["y0"], a + step * (i + 1), w["y1"]), ~level) for i in range(n)]
        out.append(word)
    return out


def _where(letters: list, rects: list) -> tuple[int, int]:
    """Která písmena textu leží ve výběru (od, do). U kliknutí je to místo mezi písmeny, kam se kliklo (od = do)."""
    inside, near, n = [], (1e9, 0), 0
    for block in letters:
        for word in block:
            for box, back in word:
                for r in rects:
                    r = (pymupdf.Rect(r) * ~back).normalize()
                    if min(box.y1, r.y1) - max(box.y0, r.y0) > 0.4 * min(box.height, r.height):
                        mid, x = (box.x0 + box.x1) / 2, (r.x0 + r.x1) / 2
                        if r.x0 <= mid <= r.x1:
                            inside.append(n)
                        near = min(near, (abs(x - mid), n + (x > mid)))
                n += 1
            n += 1                                                 # mezera, nebo konec řádku
    click = all(max(pymupdf.Rect(r).width, pymupdf.Rect(r).height) < 4 for r in rects)
    return (near[1], near[1]) if click or not inside else (inside[0], inside[-1] + 1)


def _hit(ln: dict, rects: list) -> bool:
    level = _level(ln["dir"])
    if ln["skew"]:                                                 # šikmý nápis: jen když výběr leží středem na něm
        return any(ln["box"].contains(((pymupdf.Rect(r).tl + pymupdf.Rect(r).br) / 2) * level) for r in rects)
    return any(_touches(ln["box"], (pymupdf.Rect(r) * level).normalize()) for r in rects)


def _bounds(ln: dict, level) -> pymupdf.Rect:
    """Obrys šikmého řádku v jeho vlastním směru (obal rovnoběžný se stranou je mnohem větší než nápis)."""
    out = pymupdf.Rect(pymupdf.EMPTY_RECT())
    for s in ln["spans"]:
        for c in s["chars"]:
            at = pymupdf.Point(c["origin"]) * level
            out |= pymupdf.Rect(at.x, at.y - s["size"], at.x + 0.6 * s["size"], at.y + 0.25 * s["size"])
    return out


def _split(ln: dict, level, skew: bool) -> list[dict]:
    """Řádek → slova; kusy bez mezery mezi sebou (rozseknuté „společ nosti“) jsou jedno slovo. x0, x1 = místo na řádku, wide = šířky znaků
    (u šikmého řádku se z rámečků poznat nedají)."""
    words: list[dict] = []
    open_word = False
    blank: list = []                                               # mezery od posledního písmene
    for s in ln["spans"]:
        for c in s["chars"]:
            box, at = (pymupdf.Rect(c["bbox"]) * level).normalize(), pymupdf.Point(c["origin"])
            if c["c"].isspace():
                open_word = False
                blank.append((c["c"], at, box.width))
                continue
            glued = bool(words) and words[-1]["style"]["font"] == s["font"] and abs(words[-1]["style"]["size"] - s["size"]) < 0.1 \
                and -0.05 * box.height <= box.x0 - words[-1]["x1"] <= 0.04 * box.height
            if open_word and words[-1]["style"] is not s and not glued:
                open_word = False                                  # slovo přechází do jiného písma: dva kusy bez mezery
                words[-1]["tight"] = True
            if not open_word and not glued:
                words.append({"text": "", "style": s, "origin": at, "x0": box.x0, "x1": box.x1, "y0": box.y0, "y1": box.y1,
                              "chars": [], "raw": [], "wide": [], "tight": False})
            w = words[-1]
            if not open_word and glued:                            # „mezera“ uvnitř slova bývá háček kreslený zvlášť
                w["chars"] += [b[:2] for b in blank]
                w["raw"] += [b[:2] for b in blank]
                w["wide"] += [b[2] for b in blank if not skew]
            open_word, blank = True, []
            w["text"] += c["c"]
            w["chars"].append((c["c"], at))
            w["wide"] += [] if skew else [box.width]
            w["raw"] += c.get("raw") or [(c["c"], at)]
            w["x1"], w["y0"], w["y1"] = max(w["x1"], box.x1), min(w["y0"], box.y0), max(w["y1"], box.y1)
    return words


def replace_text(vdoc, found: dict, new: str) -> dict:
    """Přepíše řádky nalezené přes text_at. Mění se jen změněná slova; slova za nimi se posunou, slova před nimi zůstanou
    netknutá. Starý text se ze strany opravdu odstraní; obrázky a čáry pod ním zůstanou.
    Vrací {"pozn": co má uživatel vědět, "zmena": změnilo se něco}."""
    row, old = found["row"], found["blocks"]
    fresh = [" ".join(ln.split()) for ln in new.replace("\r\n", "\n").split("\n")]
    notes: list[str] = []
    with snap.edit(vdoc, "Oprava textu", [row]) as ed:
        for page in ed.pages():
            faces = Faces(page)
            others = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
            sheet = (page.rect * page.derotation_matrix).normalize()
            jobs, every, lower = [], lines(page), None
            if any(isinstance(b, reflow.Paragraph) for b in old):
                parts = list(zip(old, reflow.share([_said(b) for b in old], fresh)))
                if lower := _room(page, [p for p in parts if p[1] != [_said(p[0])]], faces, every, notes):
                    every = lines(page)
                for b, texts in parts:
                    if isinstance(b, dict):
                        jobs += _line_jobs([b], texts or [""], faces, others, sheet, notes)
                    else:
                        d = b.rows[0].dir
                        jobs.append((d, *b.repair(texts, faces, (sheet * _level(d)).normalize(), reflow.floor(page, b, every), notes)))
            else:
                jobs = _line_jobs(old, fresh, faces, others, sheet, notes)
            if onscan.unprinted(page, [(d, w) for d, gone, _put, _track in jobs for w in gone]):
                raise onscan.InPicture()
            _fits(jobs, every, sheet)
            leading.mend(page)
            _remove(page, [(d, w) for d, gone, _put, _track in jobs for w in gone])
            behind = onscan.Backdrop(page, [(d, at, run.length(size), size, color) for d, _gone, put, _track in jobs for run, at, size, color in put])
            for d, _gone, put, _track in jobs:
                for run, at, size, color in put:
                    run.put(page, at, size, color, d)
            if not behind.shows(page):
                raise ValueError("Nové znění by nebylo celé vidět: sahá za barevnou plochu, na které text stojí, a splynulo by s pozadím. "
                                 "Nic se nezměnilo. Zkrať ho, nebo jeho část připiš jinam psacím strojem (T).")
            atop.follow(page, [track for *_job, track in [*jobs, (lower,)] if track], notes)
    return {"pozn": " ".join(dict.fromkeys(notes)), "zmena": ed.result is not None}


def _said(block) -> str:
    return block["text"] if isinstance(block, dict) else block.text


def _room(page, changed: list[tuple], faces: Faces, every: list[dict], notes: list) -> atop.Track | None:
    """Odstavec, který opravou naroste, si udělá místo: co leží pod ním, se posune níž, jako to dělá Word. Volné místo pod odstavcem se
    využije až na poslední řádek, ať se nepřilepí k dalšímu. None = nic se neposunulo."""
    if len(changed) != 1 or isinstance(changed[0][0], dict):
        return None
    par, texts = changed[0]
    more = par.grows(texts, faces)
    need = more * par.step - max(0.0, reflow.floor(page, par, every) - par.rows[-1].foot() - par.step)
    if more <= 0 or need < 1:
        return None
    leading.mend(page)
    lower = shift.make_room(page, par, need, every)
    if lower:
        notes.append("Text pod odstavcem se posunul níž.")
    return lower


def _fits(jobs: list[tuple], every: list[dict], sheet) -> None:
    """Nové znění se nesmí vytisknout přes text, který na straně zůstává, ani za její okraj: dva texty přes sebe nejde přečíst. `every` =
    řádky strany před opravou. Co se překrývalo už předtím, nevadí."""
    for d, _gone, put, _track in jobs:
        level = _level(d)

        def core(at, wide: float, size: float) -> tuple:           # pruh malých písmen; přesahy a mezery kolem slova se nepočítají
            p = pymupdf.Point(at) * level
            return p.x + 0.1 * size, p.y - 0.45 * size, p.x + max(wide - 0.1 * size, 0.15 * size), p.y - 0.05 * size

        def of(w: dict) -> tuple:
            return core(w["origin"], w["x1"] - w["x0"], w["style"]["size"])

        def hit(a: tuple, b: tuple) -> bool:
            return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
        leaving = [of(w) for way, gone, _put, _track in jobs if way == d for w in gone]
        stay = [(of(w), w["text"]) for ln in every if ln["dir"] == d for w in ln["words"]]
        stay = [(box, text) for box, text in stay if not any(hit(box, was) for was in leaving)]
        edge = max([(sheet * level).normalize().x1, *(box[2] for box in leaving)])
        for run, at, size, _color in put:
            box = core(at, run.length(size), size)
            over = next((text for other, text in stay if hit(box, other)), None)
            if over or box[2] > edge + 1:
                raise ValueError(f"Nové znění je delší než volné místo a {f'překrylo by text „{over}“' if over else 'přesáhlo by okraj strany'}. "
                                 "Nic se nezměnilo. Zkrať ho, nebo jeho část připiš jinam psacím strojem (T).")


def _line_jobs(old: list[dict], fresh: list[str], faces: Faces, others: list, sheet, notes: list) -> list[tuple]:
    """Rozvrhne opravu řádek po řádku: [(směr, slova ke smazání, slova k zápisu, kde slova stála a kde budou)]. Řádky navíc přijdou
    pod poslední."""
    jobs = []
    for k, ln in enumerate(old):
        text = fresh[k] if k < len(fresh) else ""
        if text != ln["text"]:
            jobs.append((ln["dir"], *_layout(ln, text.split(), faces, others, sheet, notes)))
    for extra in range(len(old), len(fresh)):
        if fresh[extra]:
            jobs.append((old[-1]["dir"], [], _below(old[-1], fresh[extra], extra - len(old) + 1, faces, notes), None))
    return jobs


def _remove(page, words: list[tuple]) -> None:
    """Odstraní ze strany slova [(směr, slovo)] a ověří, že zmizela právě ona. Maže se co nejužším pruhem v půli výšky písma:
    MuPDF bere každé písmeno, jehož obdélníku se pruh dotkne, i když patří jinému řádku. Širší pruh jen na to, co zbylo."""
    doc, before, ours = page.parent, _glyphs(page), [c for _d, w in words for c in w["raw"]]
    said = {x: doc.xref_object(x) for x in snap.spoken(doc, page.xref)}
    with owners.aside(page) as bars:
        if bars:
            _not_marked(page, bars, ours)
        for cut in (0.46, 0.3):
            there = _glyphs(page)
            rest = [(d, w) for d, w in words if any(_take(there.get(c, []), at) for c, at in w["raw"])]
            if not rest:
                break
            for d, w in rest:
                h = w["y1"] - w["y0"]
                strip = pymupdf.Rect(w["x0"] + 0.1, w["y0"] + h * cut, w["x1"] - 0.1, w["y1"] - h * cut)
                if strip.width > 0:
                    page.add_redact_annot((strip * ~_level(d)).normalize(), fill=False, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            for x in [x for x, was in said.items() if doc.xref_object(x) != was]:
                catalog.unset(doc, x, *SPOKEN)                     # znění pro čtečky už neplatí a místo textu strany by se četlo dál
    _only_ours_gone(before, _glyphs(page), ours)


class Disturbed(ValueError):
    """Oprava by na straně změnila i něco, na co nikdo nesáhl."""


class Marked(ValueError):
    """Oprava by odsunula slovo zpod značky, která ho má začernit."""


def _not_marked(page, bars: list, ours: list) -> None:
    """Slovo označené k začernění musí zůstat pod svou značkou, jinak by se uložilo čitelné."""
    from .redact import covered
    spots: dict[str, list] = {}
    for _core, ch in covered(page, bars):
        spots.setdefault(ch["c"], []).append(ch["origin"])
    if any(_take(spots.get(c, []), at) for c, at in ours):
        raise Marked("Na tomhle řádku je slovo označené k začernění a oprava by ho zpod značky posunula. Nejdřív dokument ulož, tím se "
                     "slovo začerní, nebo značku smaž.")


def _glyphs(page) -> dict[str, list]:
    """Kde na straně stojí která písmena: znak → [(x, y)]."""
    out: dict[str, list] = {}
    for block in page.get_text("rawdict", flags=FLAGS)["blocks"]:
        for ln in block.get("lines", ()):
            for s in ln["spans"]:
                for c in s["chars"]:
                    if not c["c"].isspace():
                        out.setdefault(c["c"], []).append(c["origin"])
    return out


def _take(have: list, at) -> bool:
    """Odebere ze seznamu písmeno, které stojí na místě at. Vrací, jestli tam bylo."""
    k = next((k for k, p in enumerate(have) if abs(p[0] - at[0]) < 0.3 and abs(p[1] - at[1]) < 0.3), None)
    if k is not None:
        have.pop(k)
    return k is not None


def _only_ours_gone(before: dict, after: dict, ours: list) -> None:
    """Ze strany směla zmizet jen písmena opravovaných slov (`ours`: znak, místo); všechna ostatní musí stát, kde stála."""
    left = {c: list(spots) for c, spots in after.items()}
    lost = [(c, p) for c, spots in before.items() for p in spots if not _take(left.setdefault(c, []), p)]
    mine: dict[str, list] = {}
    for c, p in ours:
        mine.setdefault(c, []).append(p)
    if any(not _take(mine.get(c, []), p) for c, p in lost) or any(left.values()):
        raise Disturbed("Oprava by na straně změnila i jiný text (třeba nápis, který vede přes tenhle řádek). Nic jsem nezměnila; "
                        "pomůže Začernit oblast a správné znění připsat psacím strojem (T).")


def _below(ln: dict, text: str, down: int, faces: Faces, notes: list) -> list:
    """Řádek navíc pod řádkem ln, stejným písmem."""
    first, (dx, dy) = ln["words"][0], ln["dir"]
    style = first["style"]
    step = style["size"] * 1.2 * down
    at = pymupdf.Point(first["origin"].x - dy * step, first["origin"].y + dx * step)
    out, x = [], 0.0
    for part in text.split():
        run, label = faces.pick(first, part)
        faces.tell(notes, style, part, label)
        run.spaced = True
        out.append((run, pymupdf.Point(at.x + dx * x, at.y + dy * x), style["size"], pymupdf.sRGB_to_pdf(style["color"])))
        x += run.length(style["size"]) + 0.28 * style["size"]
    return out


def _layout(ln: dict, fresh: list[str], faces: Faces, others: list, sheet, notes: list) -> tuple[list, list, atop.Track]:
    """Rozvrhne změněný řádek. Vrací (slova ke smazání, [(slovo, bod, velikost, barva)], kde slova stála a kde budou)."""
    old, level = ln["words"], _level(ln["dir"])
    base, back = median((w["origin"] * level).y for w in old), ~level
    track = atop.Track(level)
    track.old = [(w, base) for w in old]
    parts: list[list] = []                                         # [původní slovo | None, vzor písma a účaří, slovo k zápisu | None, šířka, místo kterých slov]
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, [w["text"] for w in old], fresh, autojunk=False).get_opcodes():
        if op == "equal":
            parts += [[w, w, None, w["x1"] - w["x0"], [w]] for w in old[a0:a1]]
            continue
        for k in range(b1 - b0):
            near = old[min(a0 + k, a1 - 1)] if a1 > a0 else model(old, a0)
            run, label = faces.pick(near, fresh[b0 + k])
            faces.tell(notes, near["style"], fresh[b0 + k], label)
            parts.append([None, near, run, run.length(near["style"]["size"]), old[slice(*reflow.heirs(a0, a1, b1 - b0, k))]])
    same = 0
    while same < min(len(parts), len(old)) and parts[same][0] is old[same]:
        same += 1
    track.new = [_still(w, base) for w in old[:same]]
    if same == len(parts):                                         # jen se ubíralo na konci
        return old[same:], [], track
    gaps = [b["x0"] - a["x1"] for a, b in zip(old, old[1:]) if not a["tight"]]
    usual = sorted(gaps)[len(gaps) // 2] if gaps else 0.28 * old[0]["style"]["size"]
    start = old[same]["x0"] if same < len(old) else old[-1]["x1"] + usual

    behind = same
    while behind < len(parts) and parts[behind][0] is None:
        behind += 1
    rest, after = [p[0] for p in parts[behind:]], []
    if 0 < len(rest) < len(old) and all(p is w for p, w in zip(rest, old[-len(rest):])) and not old[-len(rest) - 1]["tight"]:
        room = rest[0]["x0"] - start - sum(p[3] for p in parts[same:behind]) - usual * (behind - same - 1)
        if behind > same and 0.5 * usual <= room <= 1.7 * usual:   # vejde se na místo starého: zbytek řádku se nehne
            parts, old, after = parts[:behind], old[:-len(rest)], [_still(w, base) for w in rest]

    def gap(k: int) -> float:
        a, b = parts[k - 1][0], parts[k][0]
        if a is not None and b is not None and any(p is a and q is b for p, q in zip(old, old[1:])):
            return b["x0"] - a["x1"]
        return usual
    space = [gap(k) for k in range(same + 1, len(parts))]
    width = sum(p[3] for p in parts[same:])
    end, height = old[-1]["x1"], old[0]["y1"] - old[0]["y0"]
    right = max((sheet * level).normalize().x1 - 8, end)
    mid = (old[-1]["y0"] + old[-1]["y1"]) / 2
    for w in others:
        w = (w * level).normalize()
        if w.x0 >= end - 0.5 and w.y0 < mid < w.y1:
            right = max(min(right, w.x0 - 0.2 * height), end)
    total = width + sum(space)
    if start + total > end:                                        # řádek roste: nejdřív se zkusí vejít do rámečku nebo plochy, kde stojí
        whole = (sheet * level).normalize().width
        frames = [b.x1 for b in reflow.drawn(faces.page, level) if b.x0 <= old[0]["x0"] and end <= b.x1 and b.y0 < mid < b.y1
                  and b.height > 0.7 * height and b.width < 0.95 * whole]
        right = max(min([right, *(x - 0.2 * height for x in frames)]), end)
    k = 1.0
    if space and sum(space) > 0:
        if abs(start + total - end) < 0.04 * (end - old[0]["x0"]):  # skoro stejně dlouhý: pravý okraj nechat, kde byl
            fit = (end - start - width) / sum(space)
            space = [g * fit for g in space] if 0.6 < fit < 1.6 else space
        elif start + total > right:                                # nevejde se: napřed stáhnout mezery, pak zmenšit písmo
            fit = max(0.6, (right - start - width) / sum(space))
            space = [g * fit for g in space]
    total = width + sum(space)
    if start + total > right:
        k = max(0.85, (right - start) / total) if right > start else 0.85
        if k < 0.985:                                              # méně než procento a půl nikdo nepozná
            notes.append(f"Aby se řádek vešel, je písmo od opraveného místa dál o {round(100 - 100 * k)} % menší.")
    put, gone, x = [], [w for w in old[same:] if not any(p[0] is w for p in parts)], start
    for n, (word, near, run, wide, of) in enumerate(parts[same:]):
        if n:
            x += space[n - 1] * k
        track.new.append(atop.Spot(of, x, x + wide * k, base, k))
        if word is not None and abs(x - word["x0"]) < 0.05 and k == 1:
            x += wide                                              # stojí, kde stál: nesahat na něj
            continue
        if word is not None:
            run, label = faces.again(word)
            faces.tell(notes, near["style"], "", label)
            gone.append(word)
        run.spaced = word is None or not word["tight"]
        y = base + ((near["origin"] * level).y - base) * k         # horní a dolní index zůstanou nad řádkem a pod ním
        put.append((run, pymupdf.Point(x, y) * back, near["style"]["size"] * k, pymupdf.sRGB_to_pdf(near["style"]["color"])))
        x += wide * k
    track.new += after
    return gone, put, track


def _still(w: dict, base: float) -> atop.Spot:
    return atop.Spot([w], w["x0"], w["x1"], base)
