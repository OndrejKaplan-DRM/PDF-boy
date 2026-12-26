"""Začernění: nevratně odstraní přesně to, co pruh zakrývá, a nic jiného (D-074).

1. Kresba: pozadí, rámeček a čára, které pruh jen protíná a nemají pod ním vlastní tvar, zůstanou. Písmo převedené na křivky,
   podpis nebo čárový kód z čar se odstraní vždy celé.
2. Text: rozhoduje viditelná část písmene, ne jeho rámeček, takže nezmizí písmena na sousedním řádku.
3. Psaný text, vyplněná pole, poznámky (i s textem a autorem) a odkazy pod pruhem se odstraní také.
4. Skryté kopie obsahu: náhradní text značkovaného PDF, hodnoty formuláře v datech XFA, uložený náhled strany a soukromá data
   programu, který PDF vyrobil.
Měří se na kopii strany se všemi vrstvami, i vypnutými nebo jen pro tisk. Než se pruh nakreslí, ověří se, že pod ním nezbylo žádné
písmeno, žádná celá kresba, pole ani poznámka. Co po částech odstranit nejde (výplň vzorkem), odstraní se nahrazením celé strany
jejím obrazem; když nepomůže ani to, soubor se neuloží (D-091)."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from contextlib import contextmanager

import pymupdf

from . import catalog, comments, cut, drawn, faces, ink, leading, paper, repack, unseen
from .dropped import SPOKEN

COVER = 0.15        # písmeno se odstraní, když pruh zakrývá aspoň tuhle část jeho viditelné plochy
UNKNOWN = "\ufffd"  # znak, ke kterému písmo nemá převod na text
SPARE = 0.5         # o kolik bodů smí začernění pootočeného obrázku přesáhnout pruh
CORNERS = 4         # kolik konců čar a rohů obdélníků smí pod pruhem být, aby šlo jen o rámeček nebo linku


def _glyph(ch, size, d):
    """(viditelná část písmene odhadnutá podle velikosti písma, malá ploška uvnitř něj). U šikmého textu je rámeček mnohem větší než
    písmeno, bere se střed."""
    b = pymupdf.Rect(ch["bbox"])
    ox, oy = ch["origin"]
    ux, uy = d[1], -d[0]                                     # směr „nahoru“ od účaří
    if abs(d[1]) < 0.01:
        y = sorted((oy + uy * 0.74 * size, oy - uy * 0.22 * size))
        t = sorted((oy + uy * 0.18 * size, oy + uy * 0.32 * size))
        m = 0.25 * b.width
        return pymupdf.Rect(b.x0, y[0], b.x1, y[1]), pymupdf.Rect(b.x0 + m, t[0], b.x1 - m, t[1])
    if abs(d[0]) < 0.01:
        x = sorted((ox + ux * 0.74 * size, ox - ux * 0.22 * size))
        t = sorted((ox + ux * 0.18 * size, ox + ux * 0.32 * size))
        m = 0.25 * b.height
        return pymupdf.Rect(x[0], b.y0, x[1], b.y1), pymupdf.Rect(t[0], b.y0 + m, t[1], b.y1 - m)
    cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
    a, c = 0.35 * size, 0.05 * size
    return pymupdf.Rect(cx - a, cy - a, cx + a, cy + a) & b, pymupdf.Rect(cx - c, cy - c, cx + c, cy + c)


@contextmanager
def _bare(page):
    """Kopie strany k měření: jen její vlastní obsah (bez poznámek a polí), zato se všemi vrstvami. Není otočená, takže text,
    kresby i výřezy obrazu jsou ve stejných souřadnicích jako pruhy."""
    copy = pymupdf.open()                                    # prázdný dokument nemá seznam vrstev, takže je vidět i vypnutá
    try:
        copy.insert_pdf(page.parent, from_page=page.number, to_page=page.number, links=False, annots=False, widgets=False)
        page = copy[0]
        page.set_rotation(0)
        yield page
    finally:
        copy.close()


def covered(page, bars) -> list[tuple]:
    """Písmena, která některý pruh zakrývá, jako (ploška uvnitř písmene, písmeno): podle viditelné části, a pro jistotu
    i podle půlky rámečku (písmo s chybnou velikostí). Mezery patří mezi ně, vadné písmo se za ně umí vydávat. Háčky a čárky
    píše Word v písmu Cambria jako znaky bez šířky, které se hlásí jako mezera, a po začernění by nad slovem zůstaly (D-095)."""
    out, inks = [], ink.Ink(page)
    for line in ink.lines(page):
        x0, y0, x1, y1 = line["bbox"]
        edge = max((s["size"] for s in line["spans"]), default=0)              # viditelná část písmene smí přesahovat řádek
        near = [r for r in bars if r.x0 < x1 + edge and r.x1 > x0 - edge and r.y0 < y1 + edge and r.y1 > y0 - edge]
        if not near:
            continue
        level = min(map(abs, line["dir"])) < 0.01
        taken = False
        for span in line["spans"]:
            for ch in span["chars"]:
                (x0, y0, x1, y1), (ox, oy), h = ch["bbox"], ch["origin"], span["size"]
                if not any(r.x0 < max(x1, ox) + h and r.x1 > min(x0, ox) - h and r.y0 < max(y1, oy) + h
                           and r.y1 > min(y0, oy) - h for r in near):          # písmena daleko od pruhu jen rychle přeskočit
                    continue
                box = pymupdf.Rect(x0, y0, x1, y1)
                if box.is_empty:                             # rozhoduje bod na účaří, u háčku i písmeno, ke kterému patří
                    p = pymupdf.Point(ch["origin"])
                    if any(p in r for r in near) or (taken and not ch["c"].strip()):
                        out.append((pymupdf.Rect(p.x - 0.2, p.y - 0.2, p.x + 0.2, p.y + 0.2), ch))
                    continue
                seen, core = _glyph(ch, span["size"], line["dir"])
                real = inks.of(ch) if level else None        # odhad počítá i místo pod účařím, kde většina písmen nic nemá
                seen = seen if real is None or min(real.width, real.height) < 0.2 else real
                taken = any((not seen.is_empty and abs(seen & r) > COVER * abs(seen)) or abs(box & r) > 0.5 * abs(box)
                            for r in near if box.intersects(r) or seen.intersects(r))
                if taken:
                    mid = pymupdf.Rect(box.x0 + 0.4 * box.width, box.y0 + 0.4 * box.height, box.x1 - 0.4 * box.width, box.y1 - 0.4 * box.height)
                    out.append((_spot(core if box.contains(core) else mid, box, near), ch))
    return out


def _spot(core, box, bars):
    """Ploška, kterou se písmeno smaže, jen z toho, co leží pod pruhem. Střed velkého šikmého písmene (vodoznak přes stranu) bývá
    mimo pruh na cizím textu a vzal by ho s sebou. MuPDF smaže písmeno, kterému se ploška dotkne vnitřku rámečku (bez desetiny
    na každé straně)."""
    best = max((core & r for r in bars), key=abs)
    if not best.is_empty:
        return best
    w, h = box.width, box.height
    part = max(((box + (0.12 * w, 0.12 * h, -0.12 * w, -0.12 * h)) & r for r in bars), key=abs)
    if part.is_empty:
        return core
    x, y, a, b = (part.x0 + part.x1) / 2, (part.y0 + part.y1) / 2, min(0.5, part.width / 4), min(0.5, part.height / 4)
    return pymupdf.Rect(x - a, y - b, x + a, y + b)


def _spelled(copy, trace) -> set[tuple]:
    """Písmena, která na straně nejsou, jen je při čtení dopsal rozpis slitku: ﬁ je v souboru jeden znak, čtení z něj udělá f se
    šířkou celého slitku a i postaví až za něj, na začátek dalšího písmene. O slitku rozhoduje jeho první písmeno."""
    real, more = set(), defaultdict(str)                     # skutečná písmena; místo slitku → písmena, která za ním přibudou
    for span in trace:
        for code, gid, (x, y), _box in span["chars"]:
            at = round(x, 1), round(y, 1)
            if gid < 0:                                      # písmo samo říká, že znak znamená víc písmen
                more[at] += chr(code)
            else:
                real.add((chr(code), *at))
                more[at] += faces.LIGATURES.get(chr(code), "")[1:]
    out = set()
    for line in ink.lines(copy):
        rest = ""
        for ch in (c for span in line["spans"] for c in span["chars"]):
            at = round(ch["origin"][0], 1), round(ch["origin"][1], 1)
            if rest.startswith(ch["c"]):
                rest = rest[1:]
                if (ch["c"], *at) not in real:
                    out.add((ch["c"], ch["origin"]))
            else:
                rest = more.get(at, "")
    return out


def _legible(copy, letters) -> list:
    """Písmena, ze kterých jde něco vyčíst: bez mezer (MuPDF si je i domýšlí; ta bez šířky ale bývá háček), bez písmen dopsaných
    rozpisem slitku a bez neznámých znaků, které v písmu nemají šířku ani obrys. To bývá mezera ořezaná z vloženého písma; MuPDF
    ji smazat neumí, ale nic neukazuje."""
    letters = [ch for ch in letters if ch["c"] not in " \u00a0" or pymupdf.Rect(ch["bbox"]).is_empty]
    if not letters:
        return letters
    trace = copy.get_texttrace()
    spelled = _spelled(copy, trace)
    letters = [ch for ch in letters if (ch["c"], ch["origin"]) not in spelled]
    if not any(ch["c"] == UNKNOWN for ch in letters):
        return letters
    flat = {(span["font"], gid, at) for span in trace if span["type"] != 3                     # 3 = neviditelné písmo, to nekreslí nikdy
            for code, gid, at, box in span["chars"] if code == ord(UNKNOWN) and pymupdf.Rect(box).is_empty}
    blank = {(font, gid): faces.draws_nothing(copy, font, gid) for font, gid in {f[:2] for f in flat}}

    def nothing(ch):
        x, y = ch["origin"]
        return ch["c"] == UNKNOWN and any(blank[font, gid] and abs(x - a) < 0.1 and abs(y - b) < 0.1 for font, gid, (a, b) in flat)
    return [ch for ch in letters if not nothing(ch)]


def _hides(paths, r):
    """Mají kresby, které pruh jen protíná, pod ním vlastní tvar, ze kterého by šlo něco vyčíst? (křivka, nebo víc konců čar
    a rohů dohromady: sloupce grafu, písmena z čar). Čára, která pruhem jen prochází, je vidět po obou stranách a nic neprozradí."""
    ends = 0
    for path in paths:
        if not path["rect"].intersects(r) or r.contains(path["rect"]):
            continue
        for it in [("re", path["rect"])] if cut.rounded(path["items"], path["rect"]) else path["items"]:
            if it[0] == "c":
                xs, ys = [p.x for p in it[1:5]], [p.y for p in it[1:5]]
                if min(xs) < r.x1 and max(xs) > r.x0 and min(ys) < r.y1 and max(ys) > r.y0:
                    return True
                continue
            if it[0] == "l":
                pts = it[1:3]
            else:                                            # obdélník nebo čtyřúhelník
                q = it[1].quad if it[0] == "re" else it[1]
                pts = (q.ul, q.ur, q.ll, q.lr)
            ends += sum(1 for p in pts if r.x0 < p.x < r.x1 and r.y0 < p.y < r.y1)
            if ends > CORNERS:
                return True
    return False


def _within(a, r, spare=0.0) -> bool:
    """Leží obdélník (i úplně plochý) celý v pruhu, a to s danou rezervou?"""
    return a.x0 - spare >= r.x0 and a.y0 - spare >= r.y0 and a.x1 + spare <= r.x1 and a.y1 + spare <= r.y1


def _strokes(paths, bars) -> list:
    """Místa čar, které leží celé pod pruhem, ale MuPDF je počítá širší (špičky rohů), takže by je tam nechal."""
    out = []
    for path in paths:
        wide = path.get("width") or 1
        if path["type"] != "f" and any(_within(path["rect"], r) for r in bars) and not any(_within(path["rect"], r, 11 * wide) for r in bars):
            out.append(path["rect"] + (-wide - 1, -wide - 1, wide + 1, wide + 1))
    return out


def over(a, bars):
    """Zasahuje obdélník pod některý pruh víc než o bod? (dotek na hraně se nepočítá)"""
    return any(min(a.x1, r.x1) - max(a.x0, r.x0) > 1 and min(a.y1, r.y1) - max(a.y0, r.y0) > 1 for r in bars)


TEXT_MARKS = (pymupdf.PDF_ANNOT_HIGHLIGHT, pymupdf.PDF_ANNOT_UNDERLINE, pymupdf.PDF_ANNOT_SQUIGGLY, pymupdf.PDF_ANNOT_STRIKE_OUT)


def _passes(p, q, r) -> bool:
    """Vede úsečka p–q obdélníkem r?"""
    start, end = 0.0, 1.0
    for a, b, lo, hi in ((p[0], q[0], r.x0, r.x1), (p[1], q[1], r.y0, r.y1)):
        if a == b:
            if not lo < a < hi:
                return False
            continue
        near, far = sorted(((lo - a) / (b - a), (hi - a) / (b - a)))
        start, end = max(start, near), min(end, far)
    return start < end


def _note_goes(a, bars, gone) -> bool:
    """Zmizí poznámka spolu s textem pod pruhem? Rámečky dvou sousedních řádků se o pár bodů překrývají vždycky, takže zvýrazněním
    a tahem fixy na vedlejším řádku pruh jen hne o okraj. Zvýraznění a podtržení mizí, když mizí písmeno, na kterém leží, nebo
    když pruh zakrývá aspoň třetinu výšky i šířky některého jeho řádku. Tah perem nebo fixou, když pod pruhem vede jeho osa.
    Ostatní poznámky, jakmile pod pruh zasahují víc než o bod."""
    if not over(a.rect, bars):
        return False
    pts = a.vertices or []
    if a.type[0] in TEXT_MARKS and len(pts) >= 4:
        for k in range(0, len(pts) - 3, 4):
            part = pymupdf.Quad(pts[k:k + 4]).rect
            if any(part.intersects(c) for c in gone):
                return True
            for r in bars:
                w, h = min(part.x1, r.x1) - max(part.x0, r.x0), min(part.y1, r.y1) - max(part.y0, r.y0)
                if w > max(1, min(part.width, r.width) / 3) and h > max(1, min(part.height, r.height) / 3):
                    return True
        return False
    if a.type[0] == pymupdf.PDF_ANNOT_INK and pts:
        return any(_passes(p, q, r) for line in pts for p, q in zip(line, line[1:] or line) for r in bars)
    return True


def _goes_too(page, bars, gone) -> tuple[list, list]:
    """Co zmizí spolu s písmeny pod pruhy (`gone`): (pole formuláře, poznámky)."""
    notes = [a for a in list(page.annots() or []) if a.type[0] != pymupdf.PDF_ANNOT_REDACT]
    goes = [a for a in notes if _note_goes(a, bars, gone)]
    # „Nahradit text“ z Acrobatu jsou dvě poznámky: přeškrtnutí přes text a stříška vedle něj, která nese nové znění
    heads = {a.irt_xref for a in goes if page.parent.xref_get_key(a.xref, "RT")[1] == "/Group"} - {a.xref for a in goes}
    return [w for w in list(page.widgets() or []) if over(w.rect, bars)], goes + [a for a in notes if a.xref in heads]


def goes(page) -> tuple[list, list]:
    """(pole formuláře, poznámky) strany, které uložení odstraní spolu s obsahem pod značkami začernění."""
    bars = [pymupdf.Rect(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
    if not bars:
        return [], []
    gone = []
    if any(over(a.rect, bars) for a in page.annots(types=TEXT_MARKS)):                  # jen tam rozhodují písmena
        with _bare(page) as copy:
            gone = [core for core, _ch in covered(copy, bars)]
    return _goes_too(page, bars, gone)


def losses(vdoc) -> tuple[int, int]:
    """Kolik polí formuláře a poznámek uložení se začerněním odstraní; dialog to řekne předem."""
    fields = notes = 0
    for row in range(vdoc.page_count):
        page = vdoc.load(row)                                # poznámky a pole platí, jen dokud žije strana
        w, a = goes(page)
        fields, notes = fields + len(w), notes + sum(not comments.is_state(n) for n in a)
    return fields, notes


_SPOKEN = re.compile(rb"/(?:ActualText|Alt|E)\s*(?:\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>)", re.S)


def _unspeak(doc, pages: set[int]) -> None:
    """Smaže náhradní texty začerněných stran: v proudu strany a ve stromu značek (i bez údaje o straně)."""
    for n in pages:
        for x in {*doc[n].get_contents(), *(o[0] for o in doc[n].get_xobjects())}:
            raw = doc.xref_stream(x) or b""
            new = _SPOKEN.sub(b"", raw) if b"BDC" in raw else raw
            if new != raw:
                doc.update_stream(x, new)
        kind, val = doc.xref_get_key(doc[n].xref, "Resources/Properties")
        for name in re.findall(r"/([^\s/<>\[\]()]+)", val) if kind == "dict" else ():
            for key in SPOKEN:
                at = f"Resources/Properties/{name}/{key}"
                if doc.xref_get_key(doc[n].xref, at)[0] == "string":
                    catalog.unset(doc, doc[n].xref, at)
    if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] == "null":
        return
    own = {f"{doc[n].xref} 0 R" for n in pages}
    for x in range(1, doc.xref_length()):
        try:
            doc.xref_get_key(x, "Type")
        except Exception:                                      # díra v číslování objektů (poškozený nebo dvakrát sloučený soubor)
            continue
        for key in SPOKEN:
            if doc.xref_get_key(x, key)[0] == "string":
                at = doc.xref_get_key(x, "Pg")
                if at[0] == "null" or at[1] in own:
                    catalog.unset(doc, x, key)


def _sweep(page, rects, **what) -> None:
    """Odstraní obsah pod ploškami. Všechny jsou v jedné značce začernění: PyMuPDF prochází při založení každé značky všechny
    dosavadní, takže po jedné trvalo začernění strany s 3 500 písmeny dvě minuty místo vteřiny (D-091)."""
    seen = page.rotation_matrix                              # plošky se zapisují v souřadnicích strany, jak je vidět
    mark = page.add_redact_annot(pymupdf.Rect(rects[0]).quad, fill=False, cross_out=False)
    for r in rects:                                          # i první: jakmile má značka plošky, její vlastní obdélník neplatí
        pymupdf.mupdf.pdf_add_annot_quad_point(mark.this, pymupdf.JM_quad_from_py(pymupdf.Rect(r).quad * seen))
    page.apply_redactions(**what)


def _drop(page, fields: list, notes: list) -> None:
    """Smaže pole a poznámky i s odpověďmi. Vyprázdní se i jejich objekty: vede na ně také strom značek (přístupné PDF) a pořadí
    výpočtů, takže by hodnota pole nebo text poznámky v souboru zůstaly."""
    doc = page.parent
    before, up = {x for x, _kind, _name in doc.page_annot_xrefs(page.number)}, comments.answers(page)
    tied = {*up, *up.values()}
    alone, rest = [a for a in notes if a.xref not in tied], [a.xref for a in notes if a.xref in tied]
    for w in fields:
        page.delete_widget(w)
    for a in alone:
        page.delete_annot(a)
    for x in comments.thread(up, rest):
        a = next((a for a in page.annots() if a.xref == x), None)
        if a is not None:                                    # přímou odpověď mohl MuPDF smazat už s poznámkou
            page.delete_annot(a)
    for x in before - {x for x, _kind, _name in doc.page_annot_xrefs(page.number)}:
        doc.update_object(x, "<<>>")


def _clear_notes(page, bars, gone) -> None:
    """Psaný text, pole formuláře, poznámky a odkazy pod pruhem."""
    _drop(page, *_goes_too(page, bars, gone))
    for ln in page.get_links():
        if over((pymupdf.Rect(ln["from"]) * page.derotation_matrix).normalize(), bars):       # odkazy jsou v otočené straně
            page.delete_link(ln)
    if any(_goes_too(page, bars, gone)):
        raise RuntimeError(f"Začernění na straně {page.number + 1} se nepodařilo ověřit: pod pruhem zbyla poznámka nebo pole.")


def _tidy(page) -> None:
    """Vyřadí z prostředků strany vzory, masky a obrázky, které už její obsah nepoužívá; jinak by v souboru zůstaly."""
    leading.mend(page)
    page.clean_contents()


def _slices(page, bars) -> list:
    """Pruhy rozřezané na kousky, když vedou přes pootočený obrázek (sken, který Acrobat narovnal); [] = žádný takový není. MuPDF maže
    z obrázku celý obdélník opsaný kolem plošky, pod dlouhým pruhem by tak zmizel i kus sousedních řádků (D-139)."""
    out = []
    turned = [(pymupdf.Rect(im["bbox"]), pymupdf.Matrix(im["transform"])) for im in page.get_image_info()]
    leans = [(box, max(min(abs(x), abs(y)) / (math.hypot(x, y) or 1) for x, y in ((m.a, m.b), (m.c, m.d)))) for box, m in turned]
    for r in map(pymupdf.Rect, bars):
        lean = max((k for box, k in leans if box.intersects(r)), default=0)
        n = [max(1.0, side * lean / SPARE) for side in (r.width, r.height)]
        less = max(1.0, math.sqrt(n[0] * n[1] / 900))            # hodně pootočené fotce stačí hrubší kousky
        nx, ny = (math.ceil(k / less) for k in n)
        w, h = r.width / nx, r.height / ny
        out += [pymupdf.Rect(r.x0 + i * w, r.y0 + j * h, r.x0 + (i + 1) * w, r.y0 + (j + 1) * h) for i in range(nx) for j in range(ny)]
    return out if len(out) > len(bars) else []


def _clear_drawings(page, bars, paths) -> None:
    """Obraz a kresba pod celým pruhem. Kde pruh protíná tvar, ze kterého by šlo něco vyčíst, mizí každá kresba, které se dotkne."""
    secret = [r for r in bars if _hides(paths, r)]
    plain = [r for r in bars if r not in secret]
    strokes = _strokes(paths, plain)
    pixels = pymupdf.PDF_REDACT_IMAGE_PIXELS
    if slices := _slices(page, bars):
        _sweep(page, slices, images=pixels, text=pymupdf.PDF_REDACT_TEXT_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        pixels = pymupdf.PDF_REDACT_IMAGE_NONE
    if plain:
        _sweep(page, plain, images=pixels, text=pymupdf.PDF_REDACT_TEXT_NONE,
               graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    if secret:
        shapes, look, touch = cut.drawings(page), cut.look(page, bars), secret
        for _turn in range(2):                               # podruhé jen kvůli vnitřkům rámečků, ze kterých zmizel obrys
            with leading.blunt_corners(page):                # jinak by zmizelo i to, co je od pruhu na deset tlouštěk čáry
                _sweep(page, touch, images=pixels if touch is secret else pymupdf.PDF_REDACT_IMAGE_NONE,
                       text=pymupdf.PDF_REDACT_TEXT_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
            gone, touch = cut.lost(shapes, cut.drawings(page))
            if not touch:
                break
            touch = cut.spots(touch, shapes)
        cut.put_back(page, gone, bars, look)
    if strokes:
        with leading.blunt_corners(page):
            _sweep(page, strokes, images=pymupdf.PDF_REDACT_IMAGE_NONE, text=pymupdf.PDF_REDACT_TEXT_NONE,
                   graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)


_GROUP = re.compile(r"/G (\d+) 0 R")                          # tvar průhlednosti; její slovník bývá zapsaný přímo ve stránce


def _masks(copy) -> int:
    """Kolik má strana průhledností (ExtGState, SMask), jejichž tvar dává obrázek nebo text. MuPDF do nich při začernění nesahá a
    v obrazu strany zbytek vidět být nemusí, proto stačí, že tam jsou."""
    doc = copy.parent                                        # kopie jediné strany, objektů je pár
    groups = {int(m) for x in range(1, doc.xref_length()) for m in _GROUP.findall(doc.xref_object(x, compressed=True))}
    return sum(doc.xref_get_key(g, "Subtype")[1] == "/Form" and (b"BI" in (doc.xref_stream(g) or b"")
               or any(doc.xref_get_key(g, f"Resources/{k}")[0] != "null" for k in ("XObject", "Font"))) for g in groups)


def _pattern_pictures(copy, bars) -> int:
    """Kolik obrázků ve výplni vzorkem je pod pruhy pořád vidět (ani do vzorků MuPDF nesahá)."""
    doc = copy.parent                                        # kopie jediné strany, objektů je pár
    if not any(doc.xref_get_key(x, "PatternType")[1] == "1" for x in range(1, doc.xref_length())):
        return 0
    n = 0
    for im in copy.get_image_info(xrefs=True):
        for r in bars if not im["xref"] else ():             # obrázek ze seznamu strany už je pod pruhem vymazaný
            part = (pymupdf.Rect(im["bbox"]) & r) + (0.5, 0.5, -0.5, -0.5)
            if part.width > 1 and part.height > 1:
                n += not copy.get_pixmap(clip=part, dpi=100).is_unicolor
    return n


def _left(page, bars) -> str:
    """Co pod pruhy ještě zbylo (prázdné = nic)."""
    with _bare(page) as copy:
        found = {"písmen": len(_legible(copy, [ch for _core, ch in covered(copy, bars)])),
                 "kreseb": sum(any(_within(p["rect"], r) for r in bars) for p in copy.get_drawings()),
                 "obrázků": _pattern_pictures(copy, bars), "masek": _masks(copy)}
    return ", ".join(f"{name}: {n}" for name, n in found.items() if n)


def _as_picture(page, bars) -> None:
    """Obsah strany nahradí jejím obrazem (300 DPI) s vymazanými místy pod pruhy."""
    turned, doc = page.rotation, page.parent
    page.set_rotation(0)                                     # insert_image na otočené straně s výřezem neumí mířit
    try:
        pix = page.get_pixmap(dpi=300, annots=False)
        for r in bars:
            pix.set_rect((r * pymupdf.Matrix(300 / 72, 300 / 72)).irect, (0, 0, 0))
        catalog.unset(doc, page.xref, "Contents")
        doc.xref_set_key(page.xref, "Resources", "<<>>")
        page.insert_image(page.rect, stream=pix.tobytes("jpg", jpg_quality=90))
    finally:
        page.set_rotation(turned)


def _verify(page, bars) -> bool:
    """Pod pruhem nesmí nic zbýt. Co zbylo, smaže podruhé a přísněji, zbytek odstraní převodem strany na obraz (vrací True)."""
    if not _left(page, bars):
        return False
    with _bare(page) as copy:                                # písmena nakreslená přes sebe se při čtení strany ukazují jen jednou
        letters = [core for core, _ch in covered(copy, bars)]
        shapes = [p["rect"] + (-0.5, -0.5, 0.5, 0.5) for p in copy.get_drawings() if any(_within(p["rect"], r) for r in bars)]
    if letters:
        _sweep(page, letters, images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
               text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    if shapes:                                               # jen v místě zbylé kresby, ať nezmizí rámečky a pozadí kolem pruhu
        _sweep(page, shapes, images=pymupdf.PDF_REDACT_IMAGE_NONE, text=pymupdf.PDF_REDACT_TEXT_NONE,
               graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
    _tidy(page)
    if not _left(page, bars):
        return False
    _as_picture(page, bars)
    if left := _left(page, bars):
        raise RuntimeError(f"Začernění na straně {page.number + 1} se nepodařilo ověřit: pod pruhem zbylo {left}.")
    return True


def _finalize_page(page) -> tuple[int, bool]:
    """Vrací (počet pruhů, převedla se strana na obraz)."""
    marks = list(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
    bars = [pymupdf.Rect(a.rect) for a in marks]
    if not bars:
        return 0, False
    _drop(page, [], marks)
    with _bare(page) as copy:
        letters, paths = [core for core, _ch in covered(copy, bars)], copy.get_drawings()
    _clear_notes(page, bars, letters)
    leading.mend(page)
    if letters:                                              # jen písmena, která pruh opravdu zakrývá
        _sweep(page, letters, images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
               text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        leading.mend(page)
    whole, extras = repack.pictures(page), drawn.Extras(page)
    _clear_drawings(page, bars, paths)
    _tidy(page)
    extras.put_back(page)                                    # napřed vrstva: bez ní by se skrytý obrázek objevil na straně
    repack.pack(page, whole, bars)
    # kopie obsahu mimo stranu: uložený náhled a soukromá data programu, který PDF vyrobil (Illustrator tam má celý originál)
    catalog.unset(page.parent, page.xref, "Thumb", "PieceInfo", "Metadata")
    picture = _verify(page, bars)
    paper.blacken(page, bars)
    return len(bars), picture


def finalize_redactions(doc: pymupdf.Document, pictures: list | None = None) -> int:
    """Nevratně odstraní obsah pod značkami začernění a ověří, že pod nimi nic nezbylo. Vrací počet začerněných oblastí, do
    `pictures` přidá čísla stran převedených na obraz; při neúspěšném ověření vyhodí chybu (soubor se pak neuloží)."""
    total, done = 0, set()
    for page in doc:
        n, picture = _finalize_page(page)
        if n:
            total += n
            done.add(page.number)
        if picture and pictures is not None:
            pictures.append(page.number)
    if done:
        _unspeak(doc, done)
        catalog.drop_xfa(doc)
        catalog.prune_form(doc)                              # hodnotu má i pole nad políčky, když je jich víc
        catalog.unset(doc, doc.pdf_catalog(), "PieceInfo")
        unseen.drop_private(doc)
    return total
