"""Poznámky do dokumentu: zvýraznění, psací stroj, komentář, obrázek (podpis, razítko), začernění.

Každá úprava jde vrátit krokem zpět (core/snap.py). Zapisuje se do zdrojového dokumentu v paměti;
na disk se dostane až uložením. Začernění se jen označí – obsah se nevratně
odstraní při sestavení ukládané kopie (core/redact.py)."""
from __future__ import annotations

import random

import pymupdf

from . import catalog, comments, look, snap
from .source import known_to_mupdf

COLORS = {"žlutá": (1, 0.92, 0.23), "zelená": (0.55, 0.93, 0.55), "růžová": (1, 0.6, 0.8), "modrá": (0.55, 0.8, 1)}
KINDS = {"highlight": "Zvýraznění", "underline": "Podtržení", "strikeout": "Přeškrtnutí"}


def _add(vdoc, row: int, label: str, make) -> snap.PageEdit:
    """Přidá na stranu poznámku, kterou vyrobí make(page); vrací provedenou úpravu (s číslem objektu poznámky)."""
    with snap.edit(vdoc, label, [row], content=False) as ed:
        for page in ed.pages():
            annot = make(page)
            xref = annot.xref
    ed.result.xref = xref
    return ed.result


def _upright(page, rects: list, fallback: int) -> list[pymupdf.Matrix]:
    """Pro každý obdélník textu matice, po které jeho řádek běží zleva doprava (text na straně může stát i svisle nebo
    vzhůru nohama: otočený sken, popisek na boku). Bez textu platí otočení strany."""
    found: list[tuple[pymupdf.Rect, int]] = []
    try:
        for block in page.get_text("dict", flags=0)["blocks"]:
            for ln in block.get("lines", ()):
                dx, dy = ln["dir"]
                found.append((pymupdf.Rect(ln["bbox"]), (0 if dx > 0 else 180) if abs(dx) >= abs(dy) else (90 if dy < 0 else 270)))
    except Exception:
        pass
    out = []
    for r in rects:
        turn = max(((abs(box & r), t) for box, t in found if not (box & r).is_empty), default=(0, fallback))[1]
        out.append(pymupdf.Matrix(1, 1).prerotate(turn))
    return out


def _marker(page, rects: list, color, frames: list):
    """Zvýraznění jako od skutečné fixy: tah po každém řádku se zaoblenými konci, lehce nakřivo, nestejně dlouhý
    a pokaždé jinak sytý. Nepravidelnost se odvozuje z polohy, takže krok zpět a znovu dá stejný tah.
    `frames` narovnají řádek (viz _upright), takže tah vede podél textu i na otočené straně."""
    pairs = [((pymupdf.Rect(r) * m).normalize(), ~m) for r, m in zip(rects, frames)]
    pairs = [(r, back) for r, back in pairs if r.width > 1]
    rects = [r for r, _b in pairs]
    rnd = random.Random(int(sum(r.x0 * 7 + r.y0 * 13 for r in rects)))
    strokes = []
    for r, back in pairs:
        h, y = r.height, (r.y0 + r.y1) / 2
        n = max(2, int(r.width / 60))
        tilt = rnd.uniform(-0.04, 0.04) * h
        line = [(r.x0 + 0.25 * h + (r.width - 0.5 * h) * k / n + (rnd.uniform(-1.5, 1.5) if 0 < k < n else rnd.uniform(-2.5, 2.5)),
                         y + tilt * (2 * k / n - 1) + rnd.uniform(-0.05, 0.05) * h) for k in range(n + 1)]
        strokes.append([tuple(pymupdf.Point(pt) * back) for pt in line])
    a = page.add_ink_annot(strokes)
    a.set_border(width=sum(r.height for r in rects) / len(rects) * rnd.uniform(0.80, 0.92))
    a.set_colors(stroke=color)
    a.set_opacity(rnd.uniform(0.42, 0.58))
    a.set_blendmode(pymupdf.PDF_BM_Multiply)
    a.set_info(subject="Zvýraznění")
    return a


def markup(vdoc, row: int, rects: list, kind: str = "highlight", color=COLORS["žlutá"], content: str = "",
           style: str = "rovné") -> snap.PageEdit:
    """Zvýraznění / podtržení / přeškrtnutí obdélníků textu (souřadnice stránky), volitelně s komentářem.
    style: „fixa“ (tah jako od zvýrazňovače) nebo „rovné“ (běžné zvýraznění PDF)."""
    def make(page):
        frames = _upright(page, rects, vdoc.turn(row))
        quads = [(pymupdf.Rect(r) * m).normalize().quad * ~m for r, m in zip(rects, frames)]      # rohy podle směru textu
        if kind == "highlight" and style == "fixa" and rects:
            a = _marker(page, rects, color, frames)
        else:
            fn = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
                  "strikeout": page.add_strikeout_annot}[kind]
            a = fn(quads)
            if kind == "highlight":
                a.set_colors(stroke=color)
        if content:
            a.set_info(content=content)
        a.update()
        return a
    return _add(vdoc, row, KINDS[kind], make)


def typewriter(vdoc, row: int, point, text: str, fontsize: float = 11, color=(0, 0, 0)) -> snap.PageEdit:
    """Text psaný přímo na stránku (vyplnění formuláře, který není formulář). Stojí rovně tak, jak je strana vidět,
    a vejde se na ni: u pravého okraje se zalomí, u dolního posune nahoru."""
    view, turn = vdoc.to_view(row), vdoc.turn(row)
    pw, ph = vdoc.page_size(row)
    at = pymupdf.Point(point) * view                               # místo kliknutí je účaří prvního řádku
    lines = text.split("\n")
    if at.x + look.box_for(lines, fontsize)[0] > pw - 2:           # nevejde se na šířku: zalomit, případně začít víc vlevo
        room = max(pw - 2 - at.x, min(160.0, pw - 8))
        lines = look.wrap(text, fontsize, room - 4)
    w, h = look.box_for(lines, fontsize)
    x = max(2.0, min(at.x - 2, pw - 2 - w))
    y = max(2.0, min(at.y - fontsize * 1.05 - 2, ph - 2 - h))
    return _add(vdoc, row, "Text na stránku",
                lambda page: _text_box(page, (x, y, x + w, y + h), lines, text, fontsize, color, view, turn))


def _text_box(page, box, lines: list[str], text: str, size: float, color, view: pymupdf.Matrix, turn: int):
    """Textová poznámka s vlastním vzhledem; `box` je v souřadnicích zobrazené strany."""
    shown = pymupdf.Rect(box)
    a = page.add_freetext_annot((shown * ~view).normalize(), text, fontsize=size, fontname="helv", text_color=color, rotate=turn)
    a.set_info(content=text)
    a.update()
    cv = look.Canvas(page.parent, shown.width, shown.height)
    look.paragraph(cv, lines, size, color)
    look.set_look(page.parent, a.xref, cv.form(turn))
    return a


def note(vdoc, row: int, point, text: str) -> snap.PageEdit:

    def make(page):
        a = page.add_text_annot(pymupdf.Point(point), text, icon="Comment")
        a.update()
        return a
    return _add(vdoc, row, "Komentář", make)


PHOTO = 2400                                                       # nejdelší strana fotky podpisu nebo razítka v bodech obrazu


def _picture(path: str, clear: bool) -> pymupdf.Pixmap:
    """Obrázek otočený tak, jak ho ukáže prohlížeč fotek (mobil ukládá fotku na výšku jen s poznámkou „otoč mě“). S clear se
    papír dotáhne na bílou i přes stín, jinak by po vynásobení se stranou zůstal kolem podpisu šedý obdélník."""
    from PIL import Image, ImageFilter, ImageOps                   # až při vkládání, start programu je nepotřebuje
    with Image.open(path) as im:
        turned = im.getexif().get(0x0112, 1) not in (0, 1)
        seen_through = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        if seen_through or not (turned or clear):
            try:
                return pymupdf.Pixmap(path)
            except Exception:                                      # WebP a další, které MuPDF nezná
                return pymupdf.Pixmap(known_to_mupdf(path))
        im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((PHOTO, PHOTO))                                   # dvanáct milionů bodů by z podpisu udělalo desítky MB
    if clear:
        import numpy as np
        small = im.resize((max(1, min(96, im.width)), max(1, min(96, im.height))), Image.Resampling.BOX)
        paper = small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5)).resize(im.size, Image.Resampling.BICUBIC)
        level = np.asarray(im, np.float32) * 255 / np.maximum(np.asarray(paper, np.float32) * 0.9, 1)
        im = Image.fromarray(np.minimum(level, 255).astype(np.uint8))
    return pymupdf.Pixmap(pymupdf.csRGB, im.width, im.height, im.tobytes(), False)


def image(vdoc, row: int, rect, path: str, clear: bool = False) -> snap.PageEdit:
    """Obrázek (podpis, razítko) jako razítková poznámka – jde přesunout, smazat i vrátit. Stojí rovně tak, jak je strana vidět.
    clear: bílý papír obrázku je průhledný (barvy se násobí se stranou jako u fixy), text pod podpisem zůstane vidět."""
    pix = _picture(path, clear)
    view, turn = vdoc.to_view(row), vdoc.turn(row)
    box = (pymupdf.Rect(rect) * view).normalize()
    if box.width > 0 and box.height > 0 and pix.width and pix.height:          # zachovat poměr stran obrázku
        k = min(box.width / pix.width, box.height / pix.height)
        cx, cy = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
        box = pymupdf.Rect(cx - pix.width * k / 2, cy - pix.height * k / 2, cx + pix.width * k / 2, cy + pix.height * k / 2)

    def make(page):
        a = page.add_stamp_annot((box * ~view).normalize(), stamp=pix)
        a.set_info(content="")
        a.update()
        a.set_rect((box * ~view).normalize())                      # razítko si PyMuPDF zmenší podle neotočeného obrázku
        doc = page.parent
        old = int(doc.xref_get_key(a.xref, "AP/N")[1].split()[0])
        cv = look.Canvas(doc, box.width, box.height)
        cv.picture(int(doc.xref_get_key(old, "Resources/XObject/I")[1].split()[0]), clear=clear)
        look.set_look(doc, a.xref, cv.form(turn, group=clear))
        return a
    return _add(vdoc, row, "Vložení obrázku", make)


def redact_mark(vdoc, row: int, rects: list) -> snap.PageEdit | None:
    """Označí oblasti k začernění (zatím jen značka; obsah se odstraní při uložení)."""
    return redact_many(vdoc, {row: rects})


def redact_many(vdoc, marks: dict[int, list]) -> snap.PageEdit | None:
    """Totéž na víc stranách najednou (jeden krok zpět); marks = {řádek: [obdélníky]}."""
    with snap.edit(vdoc, "Označení k začernění", sorted(marks), content=False) as ed:
        for row, page in ed.rows():
            for b in marks[row]:
                page.add_redact_annot(pymupdf.Rect(b).quad, fill=(0, 0, 0), cross_out=False).update()
        ed.redact = sum(len(v) for v in marks.values())
    return ed.result


def list_annots(vdoc, limit_pages: int = 3000) -> list[dict]:
    """Seznam poznámek dokumentu pro boční panel; odpovědi hned pod svým komentářem (to = jeho číslo)."""
    out = []
    for row in range(min(vdoc.page_count, limit_pages)):
        try:
            page = vdoc.load(row)
            if not (notes := [_facts(row, a) for a in comments.shown(page)]):
                continue
            up, said = comments.replies(page), comments.states(page)
        except Exception:
            continue
        under: dict[int, list] = {}
        for n in notes:
            state = said.get(n["xref"], {})
            n.update(to=up.get(n["xref"], 0), done=comments.done(state), verdict=comments.verdict(state))
            under.setdefault(n["to"], []).append(n)
        here = {n["xref"] for n in notes}
        for n in notes:
            if n["to"] not in here:                                # odpověď, jejíž komentář na straně není, stojí sama
                out += [n, *under.get(n["xref"], ())]
    return out


def _facts(row: int, a) -> dict:
    info = a.info or {}
    return {"row": row, "xref": a.xref, "type": a.type[1], "text": info.get("content", "").replace("\r", "\n"), "who": info.get("title", ""),
            "rect": pymupdf.Rect(a.rect)}


def annot(vdoc, row: int, xref: int) -> dict | None:
    """Jedna poznámka podle čísla objektu."""
    page = vdoc.load(row)                                          # drží stranu, bez ní poznámky neplatí
    return next((_facts(row, a) for a in comments.shown(page) if a.xref == xref), None)


def is_done(vdoc, row: int, xref: int) -> bool:
    page = vdoc.load(row)
    return comments.done(comments.states(page).get(xref, {}))


def annot_at(vdoc, row: int, point) -> dict | None:
    """Poznámka pod kurzorem, ta nahoře; odpověď leží na témž místě jako komentář a přednost má on."""
    page = vdoc.load(row)
    hits = [_facts(row, a) for a in comments.shown(page) if pymupdf.Point(point) in a.rect]
    if not hits:
        return None
    up, said = comments.replies(page), comments.states(page)
    hit = next((h for h in reversed(hits) if h["xref"] not in up), hits[-1])
    return {**hit, "done": comments.done(said.get(hit["xref"], {}))}


def _thread(page, xref: int) -> list[int]:
    """Poznámka a za ní všechno, co na ni odpovídá, i odpovědi na odpovědi. Kdyby jediná zbyla, držela by v souboru i smazaný text."""
    up, out = {a.xref: page.parent.xref_get_key(a.xref, "IRT")[1] for a in page.annots()}, [xref]
    for x in out:                                                  # seznam přitom roste
        out += [y for y, to in up.items() if to == f"{x} 0 R" and y not in out]
    return out


def delete_annot(vdoc, row: int, xref: int) -> bool:
    """Smaže poznámku i s odpověďmi; jde vrátit krokem zpět, i když byla v souboru už před otevřením."""
    with snap.edit(vdoc, "Smazání poznámky", [row], content=False) as ed:
        for page in ed.pages():
            for x in reversed(_thread(page, xref)):
                for a in page.annots():
                    if a.xref == x:
                        ed.redact = -1 if a.type[0] == pymupdf.PDF_ANNOT_REDACT and vdoc.redact_pending else 0
                        page.delete_annot(a)
                        break
    return ed.result is not None


# ---------- formuláře ----------
TEXT_FIELDS = (pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX)


def _choices(w) -> list[tuple[str, str]]:
    """Možnosti výběru jako (co se ukládá, co se ukazuje); formuláře ukládají třeba „CZ“ a ukazují „Česko“."""
    return [(c, c) if isinstance(c, str) else (c[0], c[1]) for c in w.choice_values or ()]


def _shown(w):
    """Hodnota pole tak, jak ji člověk vidí."""
    return next((show for keep, show in _choices(w) if keep == w.field_value), w.field_value)


def _keep_code(doc, w, code: str) -> None:
    """Do hodnoty výběru zapíše kód možnosti; na straně zůstane napsaný její text."""
    x = w.xref
    for _ in range(20):
        kind, up = doc.xref_get_key(x, "Parent")
        if doc.xref_get_key(x, "V")[0] != "null" or kind != "xref":
            break
        x = int(up.split()[0])
    doc.xref_set_key(x, "V", pymupdf.get_pdf_str(code))


def form_fields(vdoc) -> list[dict]:
    out = []
    for row in range(vdoc.page_count):
        try:
            for w in vdoc.load(row).widgets():
                if w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE or w.field_type == pymupdf.PDF_WIDGET_TYPE_BUTTON:
                    continue
                out.append({"row": row, "src": vdoc.pages[row].src, "xref": w.xref, "name": w.field_name or "", "type": w.field_type_string,
                            "value": _shown(w), "choices": [show for _keep, show in _choices(w)],
                            "label": w.field_label or "", "rect": pymupdf.Rect(w.rect)})
        except Exception:
            continue
    return out


def _name_state(doc: pymupdf.Document, w) -> None:
    """PyMuPDF zapíše hodnotu skupiny přepínačů jako text („(Choice2)“); podle normy je to jméno stavu („/Choice2“)
    a program, který normu bere vážně, by jinak ukázal skupinu nevyplněnou."""
    kind, ref = doc.xref_get_key(w.xref, "Parent")
    state = w.on_state()
    if kind == "xref" and isinstance(state, str) and state:
        doc.xref_set_key(int(ref.split()[0]), "V", "/" + state)


def radio_groups(vdoc, fields: list[dict]) -> list[dict]:
    """Přepínače téhož jména jako jedna otázka: [{"name", "row", "value": xref zapnutého | None, "choices": [(xref, popisek)],
    "rows": {xref: řádek}}]. Popisek je text vedle kolečka na straně; ve jménech stavů bývá jen „Choice1“.
    Jen v rámci jednoho souboru: dva exempláře téhož formuláře mají stejná jména i čísla polí, a přesto jsou to dvě otázky."""
    out: dict[tuple, dict] = {}
    for f in fields:
        if f["type"] != "RadioButton":
            continue
        g = out.setdefault((f["src"], f["name"]), {"name": f["name"], "row": f["row"], "value": None, "choices": [], "label": f["label"], "rows": {}})
        if f["xref"] in g["rows"]:
            continue                                               # tatáž strana je v dokumentu dvakrát, pole je jen jedno
        g["rows"][f["xref"]] = f["row"]
        g["choices"].append((f["xref"], _beside(vdoc, f["row"], f["rect"]) or f"volba {len(g['choices']) + 1}"))
        if f["value"] not in (False, "Off", "", None):
            g["value"] = f["xref"]
    return list(out.values())


def _beside(vdoc, row: int, rect) -> str:
    """Text hned vpravo od políčka (jak je strana vidět), když tam žádný není, tak vlevo."""
    m, page = vdoc.to_view(row), vdoc.load(row)
    box = (pymupdf.Rect(rect) * m).normalize()
    line = sorted((((pymupdf.Rect(w[:4]) * m).normalize(), w[4]) for w in page.get_text("words")), key=lambda x: x[0].x0)
    line = [(r, t) for r, t in line if r.y0 < (box.y0 + box.y1) / 2 < r.y1]
    for words, step in ((line, 1), (line[::-1], -1)):
        got, edge = [], box.x1 if step > 0 else box.x0
        for r, t in words:
            gap = r.x0 - edge if step > 0 else edge - r.x1
            if gap < -1:
                continue
            if gap > (18 if not got else 7):
                break
            got.append(t)
            edge = r.x1 if step > 0 else r.x0
        if got:
            return " ".join(got[::step])
    return ""


def field(vdoc, row: int, xref: int) -> dict | None:
    """Jedno pole na straně, jak ho potřebuje vyplnění přímo na místě."""
    page = vdoc.load(row)
    for w in page.widgets() or ():
        if w.xref == xref:
            flags = w.field_flags or 0
            return {"xref": xref, "type": w.field_type_string, "value": _shown(w), "on": w.field_value not in (False, "Off", "", None),
                    "choices": [show for _keep, show in _choices(w)], "multiline": bool(flags & 4096),
                    "limit": max(0, w.text_maxlen or 0)}
    return None


def _clear(doc: pymupdf.Document, w) -> None:
    """Vymaže hodnotu pole. Prázdný text PyMuPDF při zápisu mlčky vynechá a v souboru by zůstala stará hodnota."""
    mu, annot = pymupdf.mupdf, w._annot.this
    mu.pdf_set_field_value(pymupdf._as_pdf_document(doc), mu.pdf_annot_obj(annot), "", 1)
    mu.pdf_dirty_annot(annot)
    mu.pdf_update_annot(annot)


def set_fields(vdoc, values: dict) -> int:
    """values: {(řádek, xref): hodnota}. Vrací počet změněných polí; celé vyplnění je jeden krok zpět."""
    changed = 0
    with snap.edit(vdoc, "Vyplnění formuláře", sorted({k[0] for k in values}), content=False) as ed:
        for row, page in ed.rows():
            for w in page.widgets():
                if (row, w.xref) not in values:
                    continue
                new = values[(row, w.xref)]
                if w.field_type == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
                    new = bool(new) if not isinstance(new, str) else new.strip().lower() in ("1", "ano", "true", "yes", "x")
                if w.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON and (not new or w.field_value not in (False, "Off", "", None)):
                    continue                                       # přepínač jde jen zapnout; ostatní ve skupině zhasnou samy
                if _shown(w) != new:
                    code = next((keep for keep, show in _choices(w) if show == new), new)
                    w.field_value = new
                    w.update()
                    if new == "":
                        _clear(page.parent, w)
                    if code != new:
                        _keep_code(page.parent, w, code)
                    if w.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON:
                        _name_state(page.parent, w)
                    if w.field_type in TEXT_FIELDS and isinstance(new, str) and look.needs_own(new):
                        look.set_look(page.parent, w.xref, look.text_field(page.parent, w, new))
                    changed += 1
            if changed:
                catalog.drop_xfa(page.parent)
    return changed


def _filled(doc, xref: int) -> bool:
    """Má pole nebo skupina, do které patří, zapsanou hodnotu?"""
    for _ in range(8):
        kind, val = doc.xref_get_key(xref, "V")
        if kind != "null":
            return val not in ("", "/Off")
        kind, up = doc.xref_get_key(xref, "Parent")
        if kind != "xref":
            return False
        xref = int(up.split()[0])
    return False


def draw_blank(doc) -> int:
    """Pole vyplněná jiným programem bez uloženého vzhledu (webové formuláře, skripty): hodnotu mají, ale jestli ji ukáže i cizí
    prohlížeč, záleží na něm. Dostanou stejný vzhled, jako kdyby je vyplnil PDF-boy. Vrací, kolik jich bylo."""
    if not doc.is_form_pdf:
        return 0
    drawn = 0
    for i in range(doc.page_count):
        blank = [x for x in catalog.refs(doc, doc.page_xref(i), "Annots") if doc.xref_get_key(x, "Subtype")[1] == "/Widget"
                 and doc.xref_get_key(x, "AP/N")[0] == "null" and _filled(doc, x)]
        if not blank:
            continue
        page = doc[i]
        for w in page.widgets():
            text = _shown(w) if w.xref in blank and w.field_type in TEXT_FIELDS else ""
            if text and isinstance(text, str):
                look.set_look(doc, w.xref, look.text_field(doc, w, text))
                drawn += 1
    return drawn
