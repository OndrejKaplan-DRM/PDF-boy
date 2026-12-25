"""Poznámky do dokumentu: zvýraznění, psací stroj, komentář, obrázek (podpis, razítko), začernění.

Každá úprava jde vrátit krokem zpět (core/snap.py). Zapisuje se do zdrojového dokumentu v paměti;
na disk se dostane až uložením. Začernění se jen označí – obsah se nevratně
odstraní při sestavení ukládané kopie (finalize_redactions)."""
from __future__ import annotations

import random

import pymupdf

from . import look, snap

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


def image(vdoc, row: int, rect, path: str) -> snap.PageEdit:
    """Obrázek (podpis, razítko) jako razítková poznámka – jde přesunout, smazat i vrátit. Stojí rovně tak, jak je strana vidět."""
    pix = pymupdf.Pixmap(path)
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
        cv.picture(int(doc.xref_get_key(old, "Resources/XObject/I")[1].split()[0]))
        look.set_look(doc, a.xref, cv.form(turn))
        return a
    return _add(vdoc, row, "Vložení obrázku", make)


def redact_mark(vdoc, row: int, rects: list) -> snap.PageEdit | None:
    """Označí oblasti k začernění (zatím jen značka; obsah se odstraní při uložení)."""
    boxes = [pymupdf.Rect(r) for r in rects]
    with snap.edit(vdoc, "Označení k začernění", [row], content=False) as ed:
        for page in ed.pages():
            for b in boxes:
                page.add_redact_annot(b.quad, fill=(0, 0, 0), cross_out=False).update()
        ed.redact = len(boxes)
    return ed.result


def finalize_redactions(doc: pymupdf.Document) -> int:
    """Nevratně odstraní obsah pod značkami začernění a ověří, že pod nimi nezbyl žádný text.
    Vrací počet začerněných oblastí; při neúspěšném ověření vyhodí chybu (soubor se pak neuloží)."""
    total = 0
    for page in doc:
        rects = [a.rect for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        if not rects:
            continue
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        for r in rects:
            inner = pymupdf.Rect(r.x0 + 1, r.y0 + 1, r.x1 - 1, r.y1 - 1)
            for w in page.get_text("words", clip=inner):
                wr = pymupdf.Rect(w[:4])
                if abs(wr & inner) > 0.5 * abs(wr):
                    raise RuntimeError(f"Začernění na straně {page.number + 1} se nepodařilo ověřit: pod značkou zůstal text „{w[4]}“.")
        total += len(rects)
    return total


def list_annots(vdoc, limit_pages: int = 3000) -> list[dict]:
    """Seznam poznámek dokumentu pro boční panel."""
    out = []
    for row in range(min(vdoc.page_count, limit_pages)):
        try:
            page = vdoc.load(row)
            for a in page.annots():
                if a.type[0] in (pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_WIDGET, pymupdf.PDF_ANNOT_POPUP):
                    continue
                out.append({"row": row, "xref": a.xref, "type": a.type[1], "text": (a.info or {}).get("content", ""),
                            "rect": pymupdf.Rect(a.rect)})
        except Exception:
            continue
    return out


def annot_at(vdoc, row: int, point) -> dict | None:
    page = vdoc.load(row)
    hit = None
    for a in page.annots():
        if a.type[0] in (pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_WIDGET, pymupdf.PDF_ANNOT_POPUP):
            continue
        if pymupdf.Point(point) in a.rect:
            hit = {"row": row, "xref": a.xref, "type": a.type[1], "text": (a.info or {}).get("content", "")}
    return hit


def delete_annot(vdoc, row: int, xref: int) -> bool:
    """Smaže poznámku; jde vrátit krokem zpět, i když byla v souboru už před otevřením."""
    with snap.edit(vdoc, "Smazání poznámky", [row], content=False) as ed:
        for page in ed.pages():
            for a in page.annots():
                if a.xref == xref:
                    ed.redact = -1 if a.type[0] == pymupdf.PDF_ANNOT_REDACT and vdoc.redact_pending else 0
                    page.delete_annot(a)
                    break
    return ed.result is not None


# ---------- formuláře ----------
TEXT_FIELDS = (pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.PDF_WIDGET_TYPE_COMBOBOX)


def form_fields(vdoc) -> list[dict]:
    out = []
    for row in range(vdoc.page_count):
        try:
            for w in vdoc.load(row).widgets():
                if w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE or w.field_type == pymupdf.PDF_WIDGET_TYPE_BUTTON:
                    continue
                out.append({"row": row, "xref": w.xref, "name": w.field_name or "", "type": w.field_type_string,
                            "value": w.field_value, "choices": list(w.choice_values or []) if w.choice_values else [],
                            "label": w.field_label or ""})
        except Exception:
            continue
    return out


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
                if w.field_value != new:
                    w.field_value = new
                    w.update()
                    if w.field_type in TEXT_FIELDS and isinstance(new, str) and look.needs_own(new):
                        look.set_look(page.parent, w.xref, look.text_field(page.parent, w, new))
                    changed += 1
    return changed
