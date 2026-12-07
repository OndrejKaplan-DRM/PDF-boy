"""Poznámky do dokumentu: zvýraznění, psací stroj, komentář, obrázek (podpis, razítko), začernění.

Každá úprava je objekt Edit s apply/revert, takže jde vrátit krokem zpět. Zapisuje se do zdrojového
dokumentu v paměti; na disk se dostane až uložením. Začernění se jen označí – obsah se nevratně
odstraní při sestavení ukládané kopie (finalize_redactions)."""
from __future__ import annotations

import random

import pymupdf

COLORS = {"žlutá": (1, 0.92, 0.23), "zelená": (0.55, 0.93, 0.55), "růžová": (1, 0.6, 0.8), "modrá": (0.55, 0.8, 1)}
KINDS = {"highlight": "Zvýraznění", "underline": "Podtržení", "strikeout": "Přeškrtnutí"}


class Edit:
    """Jedna vratná úprava poznámek na stránce zdroje."""

    def __init__(self, label: str, src: int, index: int, make):
        self.label, self.src, self.index, self._make = label, src, index, make
        self.xref = 0

    def apply(self, vdoc):
        source = vdoc.sources[self.src]
        annot = self._make(source.doc[self.index])
        self.xref = annot.xref
        _touch(source)

    def revert(self, vdoc):
        source = vdoc.sources[self.src]
        page = source.doc[self.index]
        for a in page.annots():
            if a.xref == self.xref:
                page.delete_annot(a)
                break
        _touch(source)


def _touch(source):
    source.modified = True
    source.ver = getattr(source, "ver", 0) + 1


def _do(vdoc, edit: Edit) -> Edit:
    edit.apply(vdoc)
    vdoc.push_edit(edit)
    return edit


def _marker(page, rects: list, color):
    """Zvýraznění jako od skutečné fixy: tah po každém řádku se zaoblenými konci, lehce nakřivo, nestejně dlouhý
    a pokaždé jinak sytý. Nepravidelnost se odvozuje z polohy, takže krok zpět a znovu dá stejný tah."""
    rects = [pymupdf.Rect(r) for r in rects if pymupdf.Rect(r).width > 1]
    rnd = random.Random(int(sum(r.x0 * 7 + r.y0 * 13 for r in rects)))
    strokes = []
    for r in rects:
        h, y = r.height, (r.y0 + r.y1) / 2
        n = max(2, int(r.width / 60))
        tilt = rnd.uniform(-0.04, 0.04) * h
        strokes.append([(r.x0 + 0.25 * h + (r.width - 0.5 * h) * k / n + (rnd.uniform(-1.5, 1.5) if 0 < k < n else rnd.uniform(-2.5, 2.5)),
                         y + tilt * (2 * k / n - 1) + rnd.uniform(-0.05, 0.05) * h) for k in range(n + 1)])
    a = page.add_ink_annot(strokes)
    a.set_border(width=sum(r.height for r in rects) / len(rects) * rnd.uniform(0.80, 0.92))
    a.set_colors(stroke=color)
    a.set_opacity(rnd.uniform(0.42, 0.58))
    a.set_blendmode(pymupdf.PDF_BM_Multiply)
    a.set_info(subject="Zvýraznění")
    return a


def markup(vdoc, row: int, rects: list, kind: str = "highlight", color=COLORS["žlutá"], content: str = "",
           style: str = "rovné") -> Edit:
    """Zvýraznění / podtržení / přeškrtnutí obdélníků textu (souřadnice stránky), volitelně s komentářem.
    style: „fixa“ (tah jako od zvýrazňovače) nebo „rovné“ (běžné zvýraznění PDF)."""
    ref = vdoc.pages[row]
    quads = [pymupdf.Rect(r).quad for r in rects]

    def make(page):
        if kind == "highlight" and style == "fixa" and rects:
            a = _marker(page, rects, color)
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
    return _do(vdoc, Edit(KINDS[kind], ref.src, ref.index, make))


def typewriter(vdoc, row: int, point, text: str, fontsize: float = 11, color=(0, 0, 0)) -> Edit:
    """Text psaný přímo na stránku (vyplnění formuláře, který není formulář)."""
    ref = vdoc.pages[row]
    lines = text.split("\n")
    width = max(pymupdf.get_text_length(ln, "helv", fontsize) for ln in lines) * 1.12 + 8
    height = len(lines) * fontsize * 1.35 + 6
    rect = pymupdf.Rect(point.x, point.y - fontsize, point.x + width, point.y - fontsize + height)

    def make(page):
        r = rect & page.rect if not (rect & page.rect).is_empty else rect
        a = page.add_freetext_annot(r, text, fontsize=fontsize, fontname="helv", text_color=color, rotate=page.rotation)
        a.update()
        return a
    return _do(vdoc, Edit("Text na stránku", ref.src, ref.index, make))


def note(vdoc, row: int, point, text: str) -> Edit:
    ref = vdoc.pages[row]

    def make(page):
        a = page.add_text_annot(pymupdf.Point(point), text, icon="Comment")
        a.update()
        return a
    return _do(vdoc, Edit("Komentář", ref.src, ref.index, make))


def image(vdoc, row: int, rect, path: str) -> Edit:
    """Obrázek (podpis, razítko) jako razítková poznámka – jde přesunout, smazat i vrátit."""
    ref = vdoc.pages[row]
    pix = pymupdf.Pixmap(path)
    box = pymupdf.Rect(rect)
    if box.width > 0 and box.height > 0 and pix.width and pix.height:          # zachovat poměr stran obrázku
        k = min(box.width / pix.width, box.height / pix.height)
        cx, cy = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
        box = pymupdf.Rect(cx - pix.width * k / 2, cy - pix.height * k / 2, cx + pix.width * k / 2, cy + pix.height * k / 2)

    def make(page):
        a = page.add_stamp_annot(box, stamp=pix)
        a.update()
        return a
    return _do(vdoc, Edit("Vložení obrázku", ref.src, ref.index, make))


def redact_mark(vdoc, row: int, rects: list) -> Edit:
    """Označí oblasti k začernění (zatím jen značka; obsah se odstraní při uložení)."""
    ref = vdoc.pages[row]
    boxes = [pymupdf.Rect(r) for r in rects]

    def make(page):
        first = None
        for b in boxes:
            a = page.add_redact_annot(b.quad, fill=(0, 0, 0), cross_out=False)
            a.update()
            first = first or a
        return first

    class RedactEdit(Edit):
        def apply(self, vd):
            source = vd.sources[self.src]
            page = source.doc[self.index]
            before = {a.xref for a in page.annots()}
            self._make(page)
            self.xrefs = [a.xref for a in page.annots() if a.xref not in before]
            _touch(source)
            vd.redact_pending += len(self.xrefs)

        def revert(self, vd):
            source = vd.sources[self.src]
            page = source.doc[self.index]
            for a in list(page.annots()):
                if a.xref in self.xrefs:
                    page.delete_annot(a)
            _touch(source)
            vd.redact_pending -= len(self.xrefs)
    return _do(vdoc, RedactEdit("Označení k začernění", ref.src, ref.index, make))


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
    ref = vdoc.pages[row]
    source = vdoc.sources[ref.src]
    page = source.doc[ref.index]
    for a in page.annots():
        if a.xref == xref:
            if a.type[0] == pymupdf.PDF_ANNOT_REDACT:
                vdoc.redact_pending = max(0, vdoc.redact_pending - 1)
            page.delete_annot(a)
            _touch(source)
            return True
    return False


# ---------- formuláře ----------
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
    """values: {(řádek, xref): hodnota}. Vrací počet změněných polí."""
    changed = 0
    for row in sorted({k[0] for k in values}):
        ref = vdoc.pages[row]
        source = vdoc.sources[ref.src]
        page = source.doc[ref.index]
        for w in page.widgets():
            key = (row, w.xref)
            if key not in values:
                continue
            new = values[key]
            if w.field_type == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
                new = bool(new) if not isinstance(new, str) else new.strip().lower() in ("1", "ano", "true", "yes", "x")
            if w.field_value != new:
                w.field_value = new
                w.update()
                changed += 1
                _touch(source)
    return changed
