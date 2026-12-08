"""Předúprava obrazu pro OCR (jen Pillow): vyrovnání světla a barvy papíru, sklon, barevný inkoust razítek,
čáry linkovaných tabulek. Nic tu nečte text."""
from __future__ import annotations

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

RUN = 60                         # délka jednoho dílku čáry v bodech obrazu (5 mm při 300 DPI)
BOX = Image.Resampling.BOX


def otsu(img: Image.Image) -> int:
    hist = img.histogram()[:256]
    total = sum(hist)
    s_all = sum(i * h for i, h in enumerate(hist))
    best, thr, w0, s0 = -1.0, 128, 0, 0
    for t in range(256):
        w0 += hist[t]
        if w0 == 0 or w0 == total:
            continue
        s0 += t * hist[t]
        var = w0 * (total - w0) * (s0 / w0 - (s_all - s0) / (total - w0)) ** 2
        if var > best:
            best, thr = var, t
    return thr


def bilevel(gray: Image.Image) -> bool:
    """Čistě černobílý obraz (fax, kopie)?"""
    hist = gray.histogram()
    return hist[0] + hist[255] > 0.98 * sum(hist)


def normalize(rgb: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Vyrovná nerovnoměrné světlo a barvu papíru zvlášť v každé barvě: papír → bílá, inkoust si drží odstín
    (i vybledlé razítko na zažloutlém papíře zůstane barevné). Vrací (barevný obraz, šedý obraz pro čtení)."""
    small = rgb.reduce(8) if min(rgb.size) >= 64 else rgb
    bg = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(5)).resize(rgb.size, Image.Resampling.BILINEAR)
    diff = ImageChops.subtract(bg, rgb)                            # kolik světla inkoust ubral, po barvách
    r, g, b = diff.split()
    hist = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()
    need, acc, top = sum(hist) * 0.01, 0, 255
    for v in range(255, 0, -1):                                    # nejtmavší 1 % bodů → černá
        acc += hist[v]
        if acc >= need:
            top = v
            break
    k = 255.0 / max(top, 24)
    lut = [255 - min(255, int(v * k)) for v in range(256)]
    out = Image.merge("RGB", [c.point(lut) for c in (r, g, b)])
    return out, out.convert("L")


def _sharpness(ink: Image.Image, a: float) -> float:
    h = ink.size[1]
    prof = ink.rotate(a, resample=Image.Resampling.BILINEAR, fillcolor=0).resize((1, h), BOX).tobytes()
    return float(sum((prof[i + 1] - prof[i]) ** 2 for i in range(h - 1)))


def skew_angle(gray: Image.Image, limit: float = 20.0) -> tuple[float, float]:
    """(sklon ve stupních, ostrost řádků). Hledá úhel, při kterém jsou řádky v součtech po řádcích nejostřejší:
    nejdřív hrubě po 1°, pak jemně po 0,2°. Kladný úhel = obraz je potřeba otočit proti směru hodin."""
    k = max(1, min(gray.size) // 500)
    small = gray.reduce(k) if k > 1 else gray
    thr = otsu(small)
    ink = small.point(lambda v: 255 if v <= thr else 0)
    s, coarse = max((_sharpness(ink, float(a)), float(a)) for a in range(int(-limit), int(limit) + 1))
    s, fine = max((_sharpness(ink, coarse + d / 5), coarse + d / 5) for d in range(-5, 6))
    return (0.0 if abs(fine) < 0.3 else round(fine, 1)), s


def color_mask(rgb: Image.Image) -> Image.Image:
    """Maska barevného inkoustu (razítka, podpisy propiskou) ve vyrovnaném obraze: barevnost (rozdíl nejsilnější
    a nejslabší složky) nad 90, ne šedá ani černá. Sytost z HSV nestačí: u tmavého textu s barevným nádechem ze skenovací
    aplikace vychází vysoká (0, 10, 60 → sytost 100 %) a text se četl jako razítko (notářský zápis: 12 „razítek“,
    73 slov mimo text, slova F1 82 → 97 % po opravě)."""
    r, g, b = rgb.split()
    hi = ImageChops.lighter(ImageChops.lighter(r, g), b)
    lo = ImageChops.darker(ImageChops.darker(r, g), b)
    chroma = ImageChops.subtract(hi, lo)
    return ImageChops.multiply(chroma.point(lambda x: 255 if x > 90 else 0), hi.point(lambda x: 255 if x > 60 else 0))


def ink_mask(rgb: Image.Image) -> Image.Image:
    """Body barevného inkoustu pro čtení a vymazání uvnitř nalezeného razítka: sytost z HSV (zachytí i bledé
    a rozmazané tahy razítka na 150 DPI nebo na vybledlém papíře). Místo razítek se hledá přísnější color_mask."""
    _h, s, v = rgb.convert("HSV").split()
    return ImageChops.multiply(s.point(lambda x: 255 if x > 90 else 0), v.point(lambda x: 255 if x > 50 else 0))


def blobs(mask: Image.Image, cell: int = 24, min_cells: int = 6) -> list[tuple[int, int, int, int]]:
    """Ohraničující obdélníky souvislých skvrn masky (hrubá mřížka, vyplňování po sousedech)."""
    w, h = mask.size
    gw, gh = max(1, w // cell), max(1, h // cell)
    on = [v > 12 for v in mask.resize((gw, gh), BOX).tobytes()]
    seen = [False] * (gw * gh)
    out = []
    for start in range(gw * gh):
        if not on[start] or seen[start]:
            continue
        stack, cells = [start], []
        seen[start] = True
        while stack:
            c = stack.pop()
            cells.append(c)
            cx, cy = c % gw, c // gw
            for nx in range(max(0, cx - 2), min(gw, cx + 3)):       # sousedé i přes jednu mezeru (písmena razítka)
                for ny in range(max(0, cy - 2), min(gh, cy + 3)):
                    n = ny * gw + nx
                    if on[n] and not seen[n]:
                        seen[n] = True
                        stack.append(n)
        if len(cells) >= min_cells:
            xs, ys = [c % gw for c in cells], [c // gw for c in cells]
            out.append((max(0, min(xs) * cell - cell), max(0, min(ys) * cell - cell),
                        min(w, (max(xs) + 2) * cell), min(h, (max(ys) + 2) * cell)))
    return out


def _groups(hits: list[int], gap: int = 3) -> list[tuple[int, int]]:
    out = []
    for v in hits:
        if out and v - out[-1][1] <= gap:
            out[-1] = (out[-1][0], v)
        else:
            out.append((v, v))
    return out


def _lines(data: bytes, n_major: int, n_cells: int, cell_of, min_cells: int) -> list[tuple[int, int, int]]:
    """Čáry v jednom směru: (poloha napříč, první dílek, poslední dílek). Čára = aspoň min_cells sousedních
    dílků skoro úplně tmavých a tenká (do 12 bodů); řádek textu má mezi slovy mezery, takže souvislý není."""
    hits = [p for p in range(n_major) if sum(1 for c in range(n_cells) if data[cell_of(p, c)] > 215) >= min_cells]
    out = []
    for p0, p1 in _groups(hits):
        if p1 - p0 > 12:
            continue
        cells = [c for c in range(n_cells) if any(data[cell_of(p, c)] > 215 for p in range(p0, p1 + 1))]
        best = max(_groups(cells, 1), key=lambda g: g[1] - g[0])
        if best[1] - best[0] + 1 >= min_cells:
            out.append(((p0 + p1) // 2, best[0], best[1]))
    return out


def table_grids(gray: Image.Image) -> list[tuple[list[int], list[int]]]:
    """Linkované tabulky v narovnaném šedém obraze → [(y vodorovných čar, x svislých čar)]. Mřížka = aspoň 3 vodorovné
    čáry stejné šířky a aspoň 2 svislé čáry přes celou její výšku."""
    ink = gray.point(lambda v: 255 if v < 128 else 0)
    w, h = ink.size
    gw, gh = max(1, w // RUN), max(1, h // RUN)
    hr = ink.resize((gw, h), BOX).tobytes()
    vr = ink.resize((w, gh), BOX).tobytes()
    hl = [(y, a * w // gw, (b + 1) * w // gw) for y, a, b in _lines(hr, h, gw, lambda p, c: p * gw + c, 4)]
    vl = [(x, a * h // gh, (b + 1) * h // gh) for x, a, b in _lines(vr, w, gh, lambda p, c: c * w + p, 2)]
    out, cur = [], []
    for line in hl + [None]:
        if line and (not cur or (line[0] - cur[-1][0] < RUN * 7 and abs(line[1] - cur[0][1]) < RUN and abs(line[2] - cur[0][2]) < RUN)):
            cur.append(line)
            continue
        if len(cur) >= 3:
            top, bot, left, right = cur[0][0], cur[-1][0], cur[0][1], cur[0][2]
            xs = [x for x, a, b in vl if left - RUN <= x <= right + RUN and min(b, bot) - max(a, top) >= 0.8 * (bot - top)]
            if len(xs) >= 2:
                out.append(([c[0] for c in cur], xs))
        cur = [line] if line else []
    return out


def erase_rules(gray: Image.Image) -> list[tuple[int, int, int]]:
    """Vymaže z obrazu všechny dlouhé rovné čáry (linky tabulek, podtržení, okraje papíru na fotce), i když
    netvoří úplnou mřížku. Tesseract jinak linkovanou oblast považuje za obrázek a text v ní vynechá.
    Vrací svislé čáry [(x, y0, y1)] – jejich zbytky se čtou jako uvozovky a závorky a je potřeba je odklidit."""
    vert = []
    ink = gray.point(lambda v: 255 if v < 128 else 0)
    w, h = ink.size
    gw, gh = max(1, w // RUN), max(1, h // RUN)
    hr = ink.resize((gw, h), BOX).tobytes()
    vr = ink.resize((w, gh), BOX).tobytes()
    d = ImageDraw.Draw(gray)
    cw, ch = w / gw, h / gh
    for y in range(h):
        row = hr[y * gw:(y + 1) * gw]
        if max(row) > 215:
            for a, b in _groups([c for c in range(gw) if row[c] > 215], 1):
                if b > a:
                    d.rectangle((a * cw - RUN, y - 3, (b + 1) * cw + RUN, y + 3), fill=255)
    for x in range(w):
        col = vr[x::w]
        if max(col) > 215:
            for a, b in _groups([c for c in range(gh) if col[c] > 215], 1):
                if b > a:
                    d.rectangle((x - 3, a * ch - RUN, x + 3, (b + 1) * ch + RUN), fill=255)
                    vert.append((x, int(a * ch) - RUN, int((b + 1) * ch) + RUN))
    return vert


def unread_share(gray: Image.Image, boxes: list) -> float:
    """Podíl plochy, která vypadá jako text (souvislý blok drobného inkoustu), ale žádné přečtené slovo v ní neleží.
    Jednotlivé čáry, okraje papíru a plné černé plochy se nepočítají."""
    cell = 32
    gw, gh = max(1, gray.width // cell), max(1, gray.height // cell)
    ink = gray.point(lambda v: 255 if v < 128 else 0).resize((gw, gh), BOX)
    text = ink.point(lambda v: 255 if 10 <= v <= 115 else 0)       # 4–45 % plochy dílku je tmavých
    cov = Image.new("L", (gw, gh), 0)
    d = ImageDraw.Draw(cov)
    for x0, y0, x1, y1 in boxes:
        d.rectangle((int(x0) // cell, int(y0) // cell, int(x1) // cell, int(y1) // cell), fill=255)
    unread = ImageChops.multiply(text, ImageOps.invert(cov))
    core = unread.filter(ImageFilter.BoxBlur(1)).point(lambda v: 255 if v >= 170 else 0).histogram()[255]
    return core / max(1, core + cov.histogram()[255])


def quarter(img: Image.Image, q: int) -> Image.Image:
    turn = {90: Image.Transpose.ROTATE_90, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_270}
    return img if q == 0 else img.transpose(turn[q])


def ink_box(gray: Image.Image) -> tuple[int, int, int, int]:
    """Obdélník, ve kterém je na stránce něco tmavého (hrubě), nebo celá stránka."""
    small = gray.reduce(8) if min(gray.size) >= 64 else gray
    box = small.point(lambda v: 255 if v < 128 else 0).getbbox()
    k = gray.width / small.width
    return (int(box[0] * k), int(box[1] * k), int(box[2] * k), int(box[3] * k)) if box else (0, 0, *gray.size)
