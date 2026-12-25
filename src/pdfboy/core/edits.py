"""Úpravy stran: vodoznak, číslování a záhlaví, ořez, razítka, kreslení, přesun poznámek.

Všechno jde přes snap.edit, takže každá úprava je jeden krok zpět. Souřadnice obdélníků a bodů, které dostane z okna, jsou
v souřadnicích strany bez otočení (to_page); co se na stranu píše, stojí rovně tak, jak je strana vidět (D-072)."""
from __future__ import annotations

import re
import time

import pymupdf

from . import catalog, comments, dropped, goals, look, paper, snap

STAMPS = {"SCHVÁLENO": (0.05, 0.5, 0.15), "ZAPLACENO": (0.05, 0.5, 0.15), "KOPIE": (0.1, 0.3, 0.7), "VZOR": (0.1, 0.3, 0.7),
          "KONCEPT": (0.45, 0.45, 0.45), "DŮVĚRNÉ": (0.8, 0.1, 0.1), "NEPLATNÉ": (0.8, 0.1, 0.1), "OVĚŘENO": (0.05, 0.5, 0.15)}
PLACES = {"nahoře vlevo": (0, 0), "nahoře uprostřed": (0, 1), "nahoře vpravo": (0, 2),
          "dole vlevo": (1, 0), "dole uprostřed": (1, 1), "dole vpravo": (1, 2)}


# ---------- text na každou stranu: vodoznak, číslování, záhlaví a pata ----------
def _overlay(vdoc, label: str, rows: list[int], draw, under: bool = False) -> int:
    """Na každou stranu přidá vrstvu; draw(list, šířka, výška, kolikátá ze všech) kreslí na list, jak je strana vidět."""
    rows = list(rows)
    if not rows:
        return 0
    order = {r: k for k, r in enumerate(rows)}
    with snap.edit(vdoc, label, rows) as ed:
        layer = pymupdf.open()
        try:
            todo = []
            for r, _page in ed.rows():
                w, h = vdoc.page_size(r)
                draw(layer.new_page(width=w, height=h), w, h, order[r])
                todo.append(r)
            for n, (r, page) in enumerate(ed.rows()):
                box = (pymupdf.Rect(0, 0, *vdoc.page_size(r)) * ~vdoc.to_view(r)).normalize()
                rot = page.rotation
                page.set_rotation(0)                               # show_pdf_page počítá v neotočené straně
                page.show_pdf_page(box, layer, n, rotate=vdoc.turn(r), overlay=not under, keep_proportion=False)
                page.set_rotation(rot)
        finally:
            layer.close()
    return len(todo)


def watermark(vdoc, rows, text: str, *, size: float = 0, angle: float = 45, opacity: float = 0.18, color=(0.5, 0.5, 0.5),
              under: bool = False) -> int:
    """Vodoznak přes střed strany; velikost 0 = přes asi tři čtvrtiny úhlopříčky."""
    lines = text.split("\n")
    font = pymupdf.Font("hebo")

    def draw(page, w, h, _k):
        longest = max(font.text_length(ln, 100) for ln in lines) or 1
        slope = pymupdf.Point(1, 0) * pymupdf.Matrix(angle)
        room = min(0.9 * w / max(abs(slope.x), 1e-6), 0.9 * h / max(abs(slope.y), 1e-6), 0.72 * (w * w + h * h) ** 0.5)
        pt = size or min(100 * room / longest, 160)                # nápis se musí vejít na strany i vodorovně
        mid = pymupdf.Point(w / 2, h / 2)
        tw = pymupdf.TextWriter(page.rect, opacity=opacity, color=color)
        for n, ln in enumerate(lines):
            y = mid.y + pt * 0.35 + (n - (len(lines) - 1) / 2) * pt * 1.15
            tw.append((mid.x - font.text_length(ln, pt) / 2, y), ln, font=font, fontsize=pt)
        tw.write_text(page, morph=(mid, pymupdf.Matrix(angle)))
    return _overlay(vdoc, "Vodoznak", rows, draw, under)


def running_text(vdoc, rows, text: str, place: str = "dole uprostřed", *, size: float = 10, margin: float = 28, start: int = 1,
                 digits: int = 0, color=(0, 0, 0), label: str = "Číslování stran") -> int:
    """Číslo strany, záhlaví nebo pata. V textu platí {n} číslo, {N} poslední číslo, {datum} dnešní datum, {soubor} jméno."""
    rows = list(rows)
    font = pymupdf.Font("helv")
    bottom, col = PLACES[place]
    last = start + len(rows) - 1
    name = vdoc.name

    def draw(page, w, h, k):
        s = (text.replace("{n}", str(start + k).zfill(digits)).replace("{N}", str(last).zfill(digits))
             .replace("{datum}", time.strftime("%d. %m. %Y")).replace("{soubor}", name))
        tw = pymupdf.TextWriter(page.rect, color=color)
        length = font.text_length(s, size)
        x = {0: margin, 1: (w - length) / 2, 2: w - margin - length}[col]
        tw.append((x, h - margin if bottom else margin + size * 0.75), s, font=font, fontsize=size)
        tw.write_text(page)
    return _overlay(vdoc, label, rows, draw)


# ---------- ořez ----------
def crop(vdoc, rows, row: int, rect) -> int:
    """Ořízne strany na obdélník nakreslený na straně `row` (stejná místa na všech stranách, počítáno tak, jak jsou vidět).
    Obsah za okrajem v souboru zůstává, jen není vidět; krok zpět nebo „Zrušit ořez“ ho vrátí."""
    w0, h0 = vdoc.page_size(row)
    seen = (pymupdf.Rect(rect) * vdoc.to_view(row)).normalize() & pymupdf.Rect(0, 0, w0, h0)
    if seen.is_empty or seen.width < 20 or seen.height < 20:
        raise ValueError("Obdélník ořezu je moc malý.")
    n = 0
    with snap.edit(vdoc, "Ořez stran", rows, content=False) as ed, goals.cropping(vdoc, ed):
        for r, page in ed.rows():
            w, h = vdoc.page_size(r)
            box = pymupdf.Rect(seen.x0 / w0 * w, seen.y0 / h0 * h, seen.x1 / w0 * w, seen.y1 / h0 * h)
            part = (box * ~vdoc.to_view(r)).normalize()
            old = page.cropbox
            part *= pymupdf.Matrix(1 / paper.unit(page), 1 / paper.unit(page))      # ořez se zapisuje v jednotkách strany
            page.set_cropbox(pymupdf.Rect(part.x0 + old.x0, part.y0 + old.y0, part.x1 + old.x0, part.y1 + old.y0))
            n += 1
    return n


def uncrop(vdoc, rows) -> int:
    """Vrátí celé strany (zruší ořez, i ten, který v souboru už byl)."""
    n = 0
    with snap.edit(vdoc, "Zrušení ořezu", rows, content=False) as ed, goals.cropping(vdoc, ed):
        for page in ed.pages():
            if page.cropbox != page.mediabox:
                catalog.unset(page.parent, page.xref, "CropBox")
                n += 1
    return n


# ---------- razítka a kreslení ----------
def text_stamp(vdoc, row: int, point, text: str, sub: str = "", color=(0.8, 0.1, 0.1), size: float = 22) -> snap.PageEdit:
    """Razítko s rámečkem a textem (SCHVÁLENO…), volitelně s druhým řádkem (datum, jméno). Jde přesunout i smazat."""
    view, turn = vdoc.to_view(row), vdoc.turn(row)
    pw, ph = vdoc.page_size(row)
    small = size * 0.42
    w = max(look.width(text, size, "hebo"), look.width(sub, small)) + size * 1.1
    h = size * (1.65 if not sub else 2.25)
    at = pymupdf.Point(point) * view
    x, y = max(2.0, min(at.x - w / 2, pw - 2 - w)), max(2.0, min(at.y - h / 2, ph - 2 - h))
    box = pymupdf.Rect(x, y, x + w, y + h)

    def make(page):
        a = page.add_stamp_annot((box * ~view).normalize(), stamp=0)
        a.set_info(content=text + (f"\n{sub}" if sub else ""))
        a.update()
        cv = look.Canvas(page.parent, w, h)
        line = size * 0.11
        cv.rect((line, line, w - line, h - line), stroke=color, line=line)
        cv.rect((line * 2.4, line * 2.4, w - line * 2.4, h - line * 2.4), stroke=color, line=line * 0.35)
        cv.text((w - look.width(text, size, "hebo")) / 2, h - size * 1.18, text, size, color, "hebo")
        if sub:
            cv.text((w - look.width(sub, small)) / 2, size * 0.45, sub, small, color)
        look.set_look(page.parent, a.xref, cv.form(turn))
        page.parent.xref_set_key(a.xref, "Rect", _rect_pdf(page, (box * ~view).normalize()))
        return a
    from .annots import _add
    return _add(vdoc, row, "Razítko", make)


SHAPES = {"pero": "Kresba", "čára": "Čára", "šipka": "Šipka", "obdélník": "Obdélník", "elipsa": "Elipsa"}


def shape(vdoc, row: int, kind: str, points: list, color=(0.85, 0.1, 0.1), width: float = 2) -> snap.PageEdit:
    """Kresba na stranu: tah perem, čára, šipka, obdélník nebo elipsa (points = body tahu, u ostatních začátek a konec)."""
    pts = [pymupdf.Point(p) for p in points]

    def make(page):
        if kind == "pero":
            a = page.add_ink_annot([[tuple(p) for p in pts]])
        elif kind in ("čára", "šipka"):
            a = page.add_line_annot(pts[0], pts[-1])
            if kind == "šipka":
                a.set_line_ends(pymupdf.PDF_ANNOT_LE_NONE, pymupdf.PDF_ANNOT_LE_CLOSED_ARROW)
        else:
            box = pymupdf.Rect(pts[0], pts[-1]).normalize()
            a = page.add_rect_annot(box) if kind == "obdélník" else page.add_circle_annot(box)
        a.set_border(width=width / paper.unit(page))
        a.set_colors(stroke=color, fill=color if kind == "šipka" else None)
        a.update()
        return a
    from .annots import _add
    return _add(vdoc, row, SHAPES[kind], make)


# ---------- přesun a změna velikosti poznámek ----------
def _rect_pdf(page, r) -> str:
    """Obdélník v souřadnicích strany (nahoře vlevo) → zápis do PDF (dole vlevo)."""
    q = (pymupdf.Rect(r) * paper.to_pdf(page)).normalize()
    return f"[{q.x0:.3f} {q.y0:.3f} {q.x1:.3f} {q.y1:.3f}]"


def _floats(doc, xref: int, key: str) -> list[float]:
    kind, val = doc.xref_get_key(xref, key)
    return [float(x) for x in re.findall(r"-?\d*\.?\d+", val)] if kind == "array" else []


def place_annot(vdoc, row: int, xref: int, rect) -> bool:
    """Posadí poznámku do nového obdélníku (posun, u razítek, obrázků a tvarů i změna velikosti)."""
    new = pymupdf.Rect(rect).normalize()
    with snap.edit(vdoc, "Přesun poznámky", [row], content=False) as ed:
        for page in ed.pages():
            doc = page.parent
            old = _floats(doc, xref, "Rect")
            if len(old) != 4 or new.width < 3 or new.height < 3:
                return False
            box = pymupdf.Rect(min(old[0], old[2]), min(old[1], old[3]), max(old[0], old[2]), max(old[1], old[3]))
            to = (new * paper.to_pdf(page)).normalize()
            kx, ky = to.width / max(0.01, box.width), to.height / max(0.01, box.height)

            def move(vals):
                return [to.x0 + (v - box.x0) * kx if k % 2 == 0 else to.y0 + (v - box.y0) * ky for k, v in enumerate(vals)]
            for key in ("L", "QuadPoints", "Vertices", "CL"):
                vals = _floats(doc, xref, key)
                if vals:
                    doc.xref_set_key(xref, key, "[" + " ".join(f"{v:.3f}" for v in move(vals)) + "]")
            kind, val = doc.xref_get_key(xref, "InkList")
            if kind == "array":
                strokes = [move([float(x) for x in re.findall(r"-?\d*\.?\d+", s)]) for s in re.findall(r"\[([^\[\]]*)\]", val)]
                doc.xref_set_key(xref, "InkList", "[" + "".join("[" + " ".join(f"{v:.3f}" for v in s) + "]" for s in strokes) + "]")
            doc.xref_set_key(xref, "Rect", f"[{to.x0:.3f} {to.y0:.3f} {to.x1:.3f} {to.y1:.3f}]")
            for x, root in comments.replies(page).items():         # odpovědi leží na témž místě a jdou s komentářem
                spot = _floats(doc, x, "Rect") if root == xref else []
                if len(spot) == 4:
                    dx, dy = to.x0 - box.x0, to.y0 - box.y0
                    doc.xref_set_key(x, "Rect", f"[{spot[0] + dx:.3f} {spot[1] + dy:.3f} {spot[2] + dx:.3f} {spot[3] + dy:.3f}]")
    return ed.result is not None


# ---------- napevno ----------
LOOSE = ("Text", "Popup", "FileAttachment", "Link")                # napevno by z nich byla jen ikona bez obsahu


def flatten(doc) -> tuple[int, int]:
    """Poznámky, razítka, podpis z obrázku a vyplněná pole udělá v hotovém dokumentu součástí strany. Lístky s komentářem,
    přílohy a odkazy zůstanou, jak jsou. Vrací (kolik prvků je napevno, kolik zůstalo lístků)."""
    mu = pymupdf.mupdf
    pdf = pymupdf._as_pdf_document(doc)
    name = mu.pdf_new_name

    def put(page, items: list) -> None:
        arr = mu.pdf_new_array(pdf, len(items) + 1)
        for o in items:
            mu.pdf_array_push(arr, o)
        mu.pdf_dict_put(page, name("Annots"), arr)

    done = notes = 0
    aside: dict[int, list] = {}
    for i in range(doc.page_count):
        page = mu.pdf_lookup_page_obj(pdf, i)
        have = mu.pdf_dict_get(page, name("Annots"))
        every = [mu.pdf_array_get(have, k) for k in range(mu.pdf_array_len(have))]
        if not every:
            continue
        kinds = [mu.pdf_to_name(mu.pdf_dict_get(o, name("Subtype"))) for o in every]
        states = {mu.pdf_to_num(o) for o in every if mu.pdf_dict_gets(o, "StateModel").m_internal}       # „Hotovo“ není lístek
        texts = {mu.pdf_to_num(o) for o, k in zip(every, kinds) if k == "Text"}
        # bublina a stav patří ke své poznámce: když je poznámka napevno, končí s ní
        owner = {mu.pdf_to_num(o): mu.pdf_to_num(mu.pdf_dict_get(o, name("Parent" if k == "Popup" else "IRT")))
                 for o, k in zip(every, kinds) if k == "Popup" or mu.pdf_to_num(o) in states}
        aside[i] = [o for o, k in zip(every, kinds) if k in LOOSE and (mu.pdf_to_num(o) not in owner or owner[mu.pdf_to_num(o)] in texts)]
        firm = [o for o, k in zip(every, kinds) if k not in LOOSE and not (k == "Widget" and catalog.unsigned(doc, mu.pdf_to_num(o)))]
        notes += len(texts - states)
        done += len(firm)
        put(page, firm)
    if done:
        doc.bake(annots=True, widgets=True)
    for i, loose in aside.items():
        put(mu.pdf_lookup_page_obj(pdf, i), loose)
    dropped.clean(doc)                                             # text poznámky, která je napevno, drží strom značek nebo odpověď na ni
    return done, notes
