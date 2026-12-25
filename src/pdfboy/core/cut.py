"""Kresba, do které pruh začernění jen zasahuje: co leží vedle něj, se nakreslí znovu (D-095).

MuPDF umí kresbu jen nechat, nebo smazat celou. Kde pruh zakrývá víc rohů (buňky barevné tabulky, sloupce grafu, políčka formuláře),
smaže začernění všechno, čeho se dotkne, a s tím by zmizel i barevný řádek vedle pruhu a na něm bílé písmo. Vodorovné a svislé čáry,
obdélníky a zaoblené rámečky se proto vrátí bez části pod pruhem. Ostatní křivky a šikmé čáry (podpis, písmena, vlna grafu) se
nevracejí, z jejich kusu by šlo něco vyčíst. Vrácené kresby leží vespod, v původním pořadí; když by strana s nimi vypadala hůř než
bez nich, nechají se být."""
from __future__ import annotations

import pymupdf

from . import paper

FLAT = 0.05         # odchylka v bodech, do které je čára ještě vodorovná nebo svislá
MANY = 12           # tolik překrývajících se obdélníků v jedné kresbě se ještě skládá (rámečky z obdélníku v obdélníku)


def drawings(page) -> list[tuple]:
    """Viditelné kresby neotočené strany jako (kresba, výřez, ve kterém je vidět)."""
    turned, out, clips = page.rotation, [], []
    page.set_rotation(0)
    try:
        for path in page.get_drawings(extended=True):
            level = path["level"]
            del clips[level:]
            clips += [clips[-1] if clips else None] * (level - len(clips))
            if path["type"] in ("clip", "group"):
                clips.append(path.get("scissor") or (clips[-1] if clips else None))
            else:
                out.append((path, clips[-1] if clips else None))
    finally:
        page.set_rotation(turned)
    return out


# ---------- co z kresby zmizelo ----------
def _points(it) -> list:
    return [it[1].tl, it[1].br] if it[0] == "re" else [*it[1]] if it[0] == "qu" else list(it[1:])


def _less(path, rest) -> list | None:
    """Části kresby, které v `rest` chybí (MuPDF maže po částech); None = `rest` z ní nezbyl."""
    if path["type"] != rest["type"] or path.get("fill") != rest.get("fill") or path.get("color") != rest.get("color"):
        return None
    out, k, left = [], 0, rest["items"]
    for it in path["items"]:
        if k < len(left) and it[0] == left[k][0] and all(abs(p - q) < 0.1 for p, q in zip(_points(it), _points(left[k]))):
            k += 1
        else:
            out.append(it)
    return out if k == len(left) else None


def lost(before: list, after: list) -> tuple[list, list]:
    """(kresby nebo jejich části, které zmizely; vnitřky rámečků, kterým zmizel jen obrys a zůstala by z nich plná plocha).
    Pořadí ostatních se mazáním nemění; když se přesto nenajdou, nevrací se nic."""
    gone, solid, k = [], [], 0
    for path, clip in before:
        less = _less(path, after[k][0]) if k < len(after) else None
        if less is None:
            gone.append((path, clip))
            continue
        k += 1
        if less:
            gone.append(({**path, "items": less}, clip))
            if "f" in path["type"]:
                boxes = [_around(g) for g in _groups(less)]
                solid += [b for b in (_around(g) for g in _groups(after[k - 1][0]["items"])) if any(abs(a & b) > 0 for a in boxes)]
    return (gone, solid) if k == len(after) else ([], [])


def spots(boxes, shapes) -> list:
    """Do každého obdélníku jedna ploška, na které leží co nejméně jiných kreseb: smaže ho, a co možná nic kolem."""
    out = []
    for b in boxes:
        tries = [pymupdf.Point(b.x0 + b.width * u, b.y0 + b.height * v) for u in (0.02, 0.5, 0.98) for v in (0.02, 0.5, 0.98)]
        p = min(tries, key=lambda t: sum(t in path["rect"] for path, _clip in shapes))
        out.append(pymupdf.Rect(p.x - 0.05, p.y - 0.05, p.x + 0.05, p.y + 0.05))
    return out


# ---------- tvary, které se dají rozdělit ----------
def _groups(items) -> list[list]:
    """Navazující čáry a oblouky k sobě, obdélníky každý zvlášť."""
    out = []
    for it in items:
        if out and it[0] in "lc" and out[-1][-1][0] in "lc" and abs(out[-1][-1][-1] - it[1]) < 0.01:
            out[-1].append(it)
        else:
            out.append([it])
    return out


def _around(group) -> pymupdf.Rect:
    pts = [p for it in group for p in _points(it)]
    return pymupdf.Rect(min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts))


def rounded(items, b) -> bool:
    """Rámeček se zaoblenými rohy (políčka daňových tiskopisů): čtyři oblouky v rozích obdélníku `b` a mezi nimi strany."""
    kinds = [it[0] for it in items]
    if kinds.count("c") != 4 or not 2 <= kinds.count("l") <= 4 or len(kinds) > 8:
        return False

    def side(p):
        return min(abs(p.x - b.x0), abs(p.x - b.x1)) < 0.5, min(abs(p.y - b.y0), abs(p.y - b.y1)) < 0.5
    for it in items:
        (ax, ay), (bx, by) = side(it[1]), side(it[-1])
        if not (ax or ay) or not (bx or by) or (it[0] == "l" and not (ax and bx or ay and by)):
            return False                                     # konec mimo obvod nebo úhlopříčka
    return True


def _shape(group) -> tuple | None:
    """("re", obdélník, směr), ("o", zaoblený obdélník, jeho části) nebo ("l", čáry); None = tvar, který se nevrací."""
    first, box = group[0], _around(group)
    if first[0] == "re":
        return "re", pymupdf.Rect(first[1]), first[2] if len(first) > 2 else 1
    if first[0] == "qu":
        pts = [first[1].ul, first[1].ur, first[1].lr, first[1].ll]
    elif any(it[0] == "c" for it in group):
        return ("o", box, group) if rounded(group, box) else None
    elif any(min(abs(it[1].x - it[2].x), abs(it[1].y - it[2].y)) > FLAT for it in group):
        return None
    else:
        pts = [it[1] for it in group] + ([group[-1][2]] if abs(group[-1][2] - first[1]) > FLAT else [])
    corners = [(abs(p.x - box.x0) < FLAT, abs(p.y - box.y0) < FLAT) for p in pts]
    if len(pts) == 4 and len(set(corners)) == 4 and all(min(abs(p.x - q.x), abs(p.y - q.y)) < FLAT for p, q in zip(pts, pts[1:])):
        turn = sum(p.x * q.y - q.x * p.y for p, q in zip(pts, [*pts[1:], pts[0]]))
        return "re", box, 1 if turn < 0 else -1
    return ("l", box, group) if first[0] == "l" else None


# ---------- kusy vedle pruhů ----------
def _rects(rect, bars) -> list:
    """Obdélník bez částí pod pruhy."""
    out = [rect]
    for r in bars:
        left = []
        for b in out:
            y0, y1 = max(b.y0, r.y0), min(b.y1, r.y1)
            if y0 >= y1 or max(b.x0, r.x0) >= min(b.x1, r.x1):
                left.append(b)
                continue
            left += [pymupdf.Rect(*p) for p in ((b.x0, b.y0, b.x1, y0), (b.x0, y1, b.x1, b.y1), (b.x0, y0, r.x0, y1), (r.x1, y0, b.x1, y1))
                     if p[0] < p[2] and p[1] < p[3]]
        out = left
    return out


def _spans(p, q, half, bars) -> list[tuple]:
    """Kusy vodorovné nebo svislé čáry vedle pruhů; konce jsou ve směru od p k q."""
    flat = abs(p.y - q.y) <= abs(p.x - q.x)
    at, a, b = (p.y, p.x, q.x) if flat else (p.x, p.y, q.y)
    out = [(min(a, b), max(a, b))]
    for r in bars:
        lo, hi, near, far = (r.x0, r.x1, r.y0, r.y1) if flat else (r.y0, r.y1, r.x0, r.x1)
        if at + half > near and at - half < far:
            out = [(s, min(e, lo)) for s, e in out if s < lo] + [(max(s, hi), e) for s, e in out if e > hi]
    out = sorted(out) if a <= b else [(e, s) for s, e in sorted(out, reverse=True)]
    return [((s, at), (e, at)) if flat else ((at, s), (at, e)) for s, e in out]


def _sum(shapes, even_odd) -> list | None:
    """Plocha výplně z víc obdélníků; obdélník v obdélníku bývá rámeček a vnitřek zůstává prázdný. None = moc složité."""
    boxes = [(s[1], s[2]) for s in shapes]
    if not any(abs(a & b) > 0 for i, (a, _d) in enumerate(boxes) for b, _e in boxes[i + 1:i + 1 + MANY]):
        return [(s[1], []) if s[0] == "re" else (s[1], [it for it in s[2] if it[0] == "c"]) for s in shapes]
    if len(boxes) > MANY or any(s[0] != "re" for s in shapes):
        return None
    xs, ys = (sorted({v for a, _d in boxes for v in (a[k], a[k + 2])}) for k in (0, 1))
    out = []
    for y0, y1 in zip(ys, ys[1:]):
        for x0, x1 in zip(xs, xs[1:]):
            turns = [d for a, d in boxes if a.x0 <= x0 and a.x1 >= x1 and a.y0 <= y0 and a.y1 >= y1]
            if (len(turns) % 2 if even_odd else sum(turns)):
                out.append((pymupdf.Rect(x0, y0, x1, y1), []))
    return out


def _free(it, half, seen, bars) -> bool:
    """Leží oblouk celý vedle pruhů a ve viditelném výřezu?"""
    box = _around([it]) + (-half, -half, half, half)
    return not any(box.intersects(r) for r in bars) and (seen is None or box in seen + (-half, -half, half, half))


def _curve(it, back, inner=None) -> str:
    """Oblouk; s `inner` jako plná výseč mezi obloukem a vnitřním rohem."""
    a, b, c, d = (p * back for p in it[1:5])
    bow = f"{b.x:.3f} {b.y:.3f} {c.x:.3f} {c.y:.3f} {d.x:.3f} {d.y:.3f} c"
    if inner is None:
        return f"{a.x:.3f} {a.y:.3f} m {bow}"
    i = inner * back
    return f"{i.x:.3f} {i.y:.3f} m {a.x:.3f} {a.y:.3f} l {bow} h"


def _fill(shapes, path, seen, bars, back) -> list | None:
    area = _sum(shapes, path.get("even_odd"))
    if area is None:
        return None
    out = []
    for box, bows in area:
        corners = [_around([it]) for it in bows]
        for b in _rects(box & seen if seen else box, [*corners, *bars]):
            if b.width > 0 and b.height > 0:
                b = (b * back).normalize()
                out.append(f"{b.x0:.3f} {b.y0:.3f} {b.width:.3f} {b.height:.3f} re")
        for it, c in zip(bows, corners):
            if _free(it, 0, seen, bars):
                far = pymupdf.Point(c.x1 if abs(c.x0 - box.x0) < abs(c.x1 - box.x1) else c.x0, c.y1 if abs(c.y0 - box.y0) < abs(c.y1 - box.y1) else c.y0)
                out.append(_curve(it, back, far))
    return out


def _stroke(shapes, path, seen, bars, back) -> list[tuple]:
    """Čáry jako (zápis, konec čáry, o kolik je posunuté čárkování)."""
    half, out = (path.get("width") or 0) / 2, []
    butt = max(path.get("lineCap") or (0,))
    for kind, box, more in shapes:
        cap, bows = butt, []
        if kind == "re":
            cap = 2                                          # rohy obdélníku drží konce čar natažené o půl tloušťky
            lines = [(box.tl, box.tr), (box.tr, box.br), (box.br, box.bl), (box.bl, box.tl)]
        else:
            lines, bows = [(it[1], it[2]) for it in more if it[0] == "l"], [it for it in more if it[0] == "c"]
            if path.get("closePath") and abs(more[-1][-1] - more[0][1]) > FLAT:
                lines.append((more[-1][-1], more[0][1]))
        for p, q in lines:
            for s, e in _spans(p, q, half, bars):
                if seen:
                    if min(s[0], e[0]) > seen.x1 or max(s[0], e[0]) < seen.x0 or min(s[1], e[1]) > seen.y1 or max(s[1], e[1]) < seen.y0:
                        continue
                    s, e = ((min(max(x, seen.x0), seen.x1), min(max(y, seen.y0), seen.y1)) for x, y in (s, e))
                a, b = pymupdf.Point(s) * back, pymupdf.Point(e) * back
                out.append((f"{a.x:.3f} {a.y:.3f} m {b.x:.3f} {b.y:.3f} l", cap, abs(pymupdf.Point(s) - p)))
        out += [(_curve(it, back), cap, 0) for it in bows if _free(it, half, seen, bars)]
    return out


def _ops(page, path, clip, bars, back) -> str:
    """Kresba bez částí pod pruhy jako zápis do PDF; prázdné, když ji vrátit nejde nebo z ní nic nezbylo."""
    shapes = [_shape(g) for g in _groups(path["items"])]
    fill, stroke = "f" in path["type"], "s" in path["type"]
    if None in shapes or path.get("layer") or (fill and any(s[0] == "l" for s in shapes)):     # vrstvy se zapínají, obrys z čar plochu nemá
        return ""
    seen, scale, out = pymupdf.Rect(clip) if clip else None, abs(back.a), []
    if fill:
        parts = _fill(shapes, path, seen, bars, back)
        if parts is None:
            return ""
        if parts:
            out += ["{:.4f} {:.4f} {:.4f} rg".format(*path["fill"]), *parts, "f"]
    if stroke and (parts := _stroke(shapes, path, seen, bars, back)):
        dash, phase = (path.get("dashes") or "[] 0").rsplit("]", 1)
        out.append("{:.4f} {:.4f} {:.4f} RG".format(*path["color"]) + f" {(path.get('width') or 0) * scale:.4f} w")
        for cap in sorted({p[1] for p in parts}):
            mine = [(part, shift) for part, c, shift in parts if c == cap]
            if dash.strip("[ "):
                out += [f"{int(cap)} J {dash}] {(float(phase or 0) + shift) * scale:.3f} d {part} S" for part, shift in mine]
            else:
                out += [f"{int(cap)} J [] 0 d", *(part for part, _shift in mine), "S"]
    if not out:
        return ""
    solid = (path.get("stroke_opacity") or 1, path.get("fill_opacity") or 1)
    if min(solid) < 1:
        out.insert(0, f"/{page._set_opacity(CA=solid[0], ca=solid[1])} gs")
    return "q " + " ".join(out) + " Q"


# ---------- vrácení ----------
def look(page, bars):
    """Malý obraz strany s pruhy na porovnání."""
    from PIL import Image, ImageDraw
    pix = page.get_pixmap(dpi=72, colorspace=pymupdf.csRGB, alpha=False, annots=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    draw = ImageDraw.Draw(img)
    for r in bars:
        b = (r * page.rotation_matrix).normalize() + (-2, -2, 2, 2)
        draw.rectangle((b.x0, b.y0, b.x1, b.y1), fill="black")
    return img


def _apart(a, b) -> int:
    from PIL import ImageChops
    return sum(ImageChops.difference(a, b).convert("L").histogram()[12:])


def put_back(page, gone: list, bars, before) -> bool:
    """Vrátí na stranu kusy zmizelých kreseb vedle pruhů. `before` = look() před mazáním."""
    back = paper.to_pdf(page)
    ops = [x for path, clip in gone if (x := _ops(page, path, clip, bars, back))]
    if not ops:
        return False
    doc, was, bare = page.parent, page.parent.xref_get_key(page.xref, "Contents")[1], look(page, bars)
    paper.add_below(page, "\n".join(ops))
    if _apart(before, look(page, bars)) < _apart(before, bare):
        return True
    doc.xref_set_key(page.xref, "Contents", was)
    return False
