"""Fotky dokumentů pro OCR (D-040): obrázek vložený do PDF i s otočením, poznání fotky, nalezení listu a narovnání
perspektivy. Na obyčejné skeny se nesahá. numpy a OpenCV se načítají až tady, jen v procesu OCR, nikdy v okně.

Ověřeno na šesti skutečných dokumentech (2026-12-08, deník): fotky mobilem na stole přečtené po narovnání
listu o 8–10 bodů lépe; list přesahující záběr se bez úpravy hran zkosil (F1 35 %)."""
from __future__ import annotations

import math

import pymupdf
from PIL import Image

PAPER_V, PAPER_S = 170, 40       # papír: světlý (V) a bez barvy (S), HSV 0–255
PHOTO_BELOW = 0.6                # fotka: méně než 60 % okraje obrazu je papír (stůl, stín, ruka)


def page_canvas(page: pymupdf.Page):
    """Stránka tvořená jedním velkým obrázkem (sken, fotka) → (obraz RGB, DPI, obraz→stránka) v původním rozlišení
    obrázku, i když je vložený pootočený (Acrobat vkládá fotku na šířku otočenou o 90°, ručně i o 93°). Vykreslením
    stránky by se fotka ořízla a přibyly by bílé klíny, které vypadají jako papír. None = jiná stránka."""
    if page.rotation:
        return None
    infos = [i for i in page.get_image_info(xrefs=True) if i.get("xref")]
    if len(infos) != 1:
        return None
    info = infos[0]
    bbox = pymupdf.Rect(info["bbox"])
    if abs(bbox & page.rect) < 0.5 * abs(page.rect):
        return None
    a, b, c, d, e, f = info["transform"]
    if abs(b) < 1e-6 and abs(c) < 1e-6 and a > 0 and d > 0:
        return None                                                  # obyčejně vložený sken: stávající cesta
    try:
        pix = pymupdf.Pixmap(page.parent, info["xref"])              # bez EXIF: matice umístění počítá s pixely, jak jsou v PDF
        if pix.alpha or pix.n != 3:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    except Exception:
        return None
    raw = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    w, h = raw.size
    z = math.sqrt(w * h / max(1.0, bbox.width * bbox.height))       # obrazové body na bod stránky (zachová rozlišení)
    size = (max(1, round(bbox.width * z)), max(1, round(bbox.height * z)))
    # matice: jednotkový čtverec s osou y dolů → stránka; obraz plátna = (stránka − bbox.začátek)·z. Pillow chce zpětné zobrazení.
    m = [[a / w * z, c / h * z, (e - bbox.x0) * z], [b / w * z, d / h * z, (f - bbox.y0) * z]]
    det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    if abs(det) < 1e-12:
        return None
    ia, ib, ic, id_ = m[1][1] / det, -m[0][1] / det, -m[1][0] / det, m[0][0] / det
    inv = (ia, ib, -(ia * m[0][2] + ib * m[1][2]), ic, id_, -(ic * m[0][2] + id_ * m[1][2]))
    canvas = raw.transform(size, Image.Transform.AFFINE, inv, Image.Resampling.BICUBIC)
    edge = raw.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))   # rohy mimo fotku: průměrná barva, ne bílá (nebyla by to „papír“)
    mask = Image.new("L", raw.size, 255).transform(size, Image.Transform.AFFINE, inv, Image.Resampling.NEAREST)
    canvas = Image.composite(canvas, Image.new("RGB", size, edge), mask)

    def to_page(x: float, y: float) -> tuple[float, float]:
        return bbox.x0 + x / z, bbox.y0 + y / z
    return canvas, 72 * z, to_page


def looks_like_photo(rgb: Image.Image) -> bool:
    """Fotka = okraj obrazu z velké části není papír (stůl, stín). Sken ze skeneru i z mobilní aplikace má okraj bílý."""
    small = rgb.resize((200, max(1, round(200 * rgb.height / rgb.width))), Image.Resampling.BOX).convert("HSV")
    w, h = small.size
    b = max(3, w // 25)
    px = small.load()
    edge = [(x, y) for y in range(h) for x in range(w) if x < b or y < b or x >= w - b or y >= h - b]
    paper = sum(1 for x, y in edge if px[x, y][2] > PAPER_V and px[x, y][1] < PAPER_S)
    return paper < PHOTO_BELOW * len(edge)


def _order(pts):
    import numpy as np
    pts = np.asarray(pts, np.float32).reshape(4, 2)
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], np.float32)


def _intersect(p, r, q, s):
    import numpy as np
    m = np.array([[r[0], -s[0]], [r[1], -s[1]]], np.float64)
    if abs(np.linalg.det(m)) < 1e-9:
        return p
    t = np.linalg.solve(m, (q - p).astype(np.float64))[0]
    return (p + t * r).astype(np.float32)


def fix_cut_edges(q, w: int, h: int, tol: float = 4.0):
    """Hrana listu ležící na okraji záběru není hranou listu (narovnáním by vzniklo zkosení): nahradí se rovnoběžkou
    s protější hranou, vedenou krajním bodem uříznuté hrany. Uříznuté obě protější hrany → None."""
    import numpy as np

    def on(p, side):
        return (p[0] < tol, p[1] < tol, p[0] > w - 1 - tol, p[1] > h - 1 - tol)[side]

    edges = [(0, 1), (1, 2), (2, 3), (3, 0)]                         # horní, pravá, dolní, levá
    cut = [any(on(q[i], s) and on(q[j], s) for s in range(4)) for i, j in edges]
    if (cut[0] and cut[2]) or (cut[1] and cut[3]):
        return None
    q = q.copy()
    for k, (i, j) in enumerate(edges):
        if not cut[k]:
            continue
        oi, oj = edges[(k + 2) % 4]
        direction = q[oi] - q[oj]
        normal = np.array([-direction[1], direction[0]], np.float32)
        p0 = max((q[i], q[j]), key=lambda p: abs(float(np.dot(p - q[oi], normal))))
        sa, sb = edges[(k + 3) % 4], edges[(k + 1) % 4]              # sousední hrany přes i a přes j
        q[i] = _intersect(p0, direction, q[sa[0]], q[sa[1]] - q[sa[0]])
        q[j] = _intersect(p0, direction, q[sb[1]], q[sb[0]] - q[sb[1]])
    return q


def _sane(q, w: int, h: int) -> bool:
    """Čtyřúhelník, který může být fotografovaný list: aspoň pětina záběru, vnitřní úhly 55–125°, konvexní."""
    import cv2
    import numpy as np
    if cv2.contourArea(q.astype(np.float32)) < 0.2 * w * h or not cv2.isContourConvex(q.astype(np.float32)):
        return False
    for i in range(4):
        a, b, c = q[i - 1], q[i], q[(i + 1) % 4]
        u, v = a - b, c - b
        cos = float(np.dot(u, v) / max(1e-6, np.linalg.norm(u) * np.linalg.norm(v)))
        if not -0.574 < cos < 0.574:                                # 55°–125°
            return False
    return True


def _sheet_by_edges(small):
    """List jako největší uzavřený čtyřúhelník z hran (Canny). Funguje i při nerovném světle, kdy je stín na papíře
    tmavší než stůl ve světle; selže, když list přesahuje záběr (obrys není uzavřený)."""
    import cv2
    import numpy as np
    g = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), (5, 5), 0)
    med = float(np.median(g))
    edges = cv2.Canny(g, int(max(10, 0.5 * med * 0.33)), int(min(255, 0.5 * med)))
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8))
    cnts, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    h, w = g.shape
    best = None
    for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:8]:
        peri = cv2.arcLength(c, True)
        for eps in (0.02, 0.03, 0.05):
            approx = cv2.approxPolyDP(c, eps * peri, True)
            if len(approx) == 4:
                q = _order(approx)
                inside = all(4 <= x <= w - 5 and 4 <= y <= h - 5 for x, y in q)   # roh na okraji fotky: obrys není celý
                if inside and _sane(q, w, h) and (best is None or cv2.contourArea(q) > cv2.contourArea(best)):
                    best = q
                break
    return best


def find_sheet(rgb: Image.Image):
    """List papíru na fotce: nejdřív uzavřený obrys z hran, jinak největší světlá plocha bez barvy (i když přesahuje
    záběr). Vrátí 4 rohy (levý horní, pravý horní, pravý dolní, levý dolní) v bodech obrazu, nebo None."""
    import cv2
    import numpy as np
    img = np.asarray(rgb)
    k = 1000 / max(img.shape[:2])
    small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    q = _sheet_by_edges(small)
    if q is not None:
        return q / k
    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    v = cv2.GaussianBlur(hsv[:, :, 2], (7, 7), 0)
    _, bright = cv2.threshold(v, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.bitwise_and(bright, (hsv[:, :, 1] < 60).astype(np.uint8) * 255)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if not 0.15 < cv2.contourArea(c) / (small.shape[0] * small.shape[1]) < 0.995:
        return None
    h, w = small.shape[:2]
    only = np.zeros_like(mask)
    cv2.drawContours(only, [c], -1, 255, -1)
    q = _sheet_by_lines(only)
    if q is not None:
        return q / k
    hull = cv2.convexHull(c)
    for eps in (0.01, 0.02, 0.03, 0.05, 0.08):
        poly = _drop_frame_edges(cv2.approxPolyDP(hull, eps * cv2.arcLength(hull, True), True).reshape(-1, 2).astype(np.float32), w, h)
        if len(poly) == 4:
            q = fix_cut_edges(_order(poly), w, h)
            return q / k if q is not None and _sane(q, w, h) else None
    return None


def _sheet_by_lines(mask):
    """Hrany listu jako čtyři přímky proložené obrysem světlé plochy; body obrysu na okraji fotky se nepočítají
    (list tam pokračuje mimo záběr). Chybějící hrana = rovnoběžka s protější, vedená krajním bodem plochy."""
    import cv2
    import numpy as np
    h, w = mask.shape
    edge = cv2.morphologyEx(mask, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    edge[:6, :], edge[-6:, :], edge[:, :6], edge[:, -6:] = 0, 0, 0, 0
    segs = cv2.HoughLinesP(edge, 1, np.pi / 360, threshold=30, minLineLength=int(0.06 * min(w, h)), maxLineGap=25)
    if segs is None:
        return None
    groups = {"top": [], "bottom": [], "left": [], "right": []}
    for x1, y1, x2, y2 in segs.reshape(-1, 4).astype(np.float32):
        ln = float(np.hypot(x2 - x1, y2 - y1))
        if abs(x2 - x1) >= abs(y2 - y1):
            groups["top" if (y1 + y2) / 2 < h / 2 else "bottom"].append((x1, y1, x2, y2, ln))
        else:
            groups["left" if (x1 + x2) / 2 < w / 2 else "right"].append((x1, y1, x2, y2, ln))
    lines = {}
    for name, g in groups.items():
        if not g:
            continue
        outer = min if name in ("top", "left") else max            # vnější hrana listu, ne čára uvnitř (stín, ohyb)
        pos = [((s[1] + s[3]) / 2 if name in ("top", "bottom") else (s[0] + s[2]) / 2) for s in g]
        edge_pos = outer(pos)
        near = [s for s, p in zip(g, pos) if abs(p - edge_pos) < 0.04 * min(w, h)]
        pts = np.array([[s[0], s[1]] for s in near] + [[s[2], s[3]] for s in near], np.float32)
        vx, vy, x0, y0 = cv2.fitLine(pts, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        lines[name] = (np.array([x0, y0], np.float32), np.array([vx, vy], np.float32))
    ys, xs = np.nonzero(mask)
    for name, opp in (("top", "bottom"), ("bottom", "top"), ("left", "right"), ("right", "left")):
        if name in lines or opp not in lines:
            continue
        d = lines[opp][1]
        normal = np.array([-d[1], d[0]], np.float32)
        proj = (xs - lines[opp][0][0]) * normal[0] + (ys - lines[opp][0][1]) * normal[1]
        i = int(np.argmax(np.abs(proj)))
        lines[name] = (np.array([xs[i], ys[i]], np.float32), d)
    if len(lines) < 4:
        return None
    corners = [_intersect(lines[a][0], lines[a][1], lines[b][0], lines[b][1])
               for a, b in (("top", "left"), ("top", "right"), ("bottom", "right"), ("bottom", "left"))]
    q = np.array(corners, np.float32)
    return q if _sane(q, w, h) else None


def _drop_frame_edges(poly, w: int, h: int, tol: float = 4.0):
    """Mnohoúhelník listu, který přesahuje záběr, má hranu po okraji fotky (dva sousední vrcholy na téže straně
    obrazu). Ta hranou listu není: oba vrcholy se nahradí průsečíkem sousedních hran listu (roh mimo záběr)."""
    def side(p):
        return {i for i, on in enumerate((p[0] < tol, p[1] < tol, p[0] > w - 1 - tol, p[1] > h - 1 - tol)) if on}

    pts = [p for p in poly]
    changed = True
    while changed and len(pts) > 4:
        changed = False
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            if side(a) & side(b):
                prev, nxt = pts[i - 1], pts[(i + 2) % n]
                corner = _intersect(a, a - prev, b, b - nxt)
                pts = [p for j, p in enumerate(pts) if j not in (i, (i + 1) % n)]
                pts.insert(i if i < len(pts) + 1 else len(pts), corner)
                changed = True
                break
    return pts


def char_height(gray: Image.Image) -> float | None:
    """Medián výšky znaků v bodech obrazu (podle něj se odhadne rozlišení fotky, rozměr listu neznáme)."""
    import cv2
    import numpy as np
    g = np.asarray(gray)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    _n, _l, stats, _c = cv2.connectedComponentsWithStats(bw, 8)
    hs = [hh for _x, _y, ww, hh, area in stats[1:] if 4 <= hh <= 200 and 2 <= ww <= 3 * hh and area >= 8]
    return float(np.median(hs)) if len(hs) > 30 else None


def straighten(rgb: Image.Image):
    """Fotka listu → (narovnaný list, DPI odhadnuté z písma, narovnaný bod → bod fotky). Není to fotka nebo list
    nejde najít → None (čte se jako dosud)."""
    if not looks_like_photo(rgb):
        return None
    import cv2
    import numpy as np
    quad = find_sheet(rgb)
    if quad is None:
        return None
    tl, tr, br, bl = quad
    w = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    h = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    if w < 200 or h < 200:
        return None
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
    m = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    flat = cv2.warpPerspective(np.asarray(rgb), m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    cut = max(2, round(0.008 * min(w, h)))                      # proužek stolu podél hrany listu pryč (jinak „razítka“)
    flat = flat[cut:h - cut, cut:w - cut]
    m = np.array([[1, 0, -cut], [0, 1, -cut], [0, 0, 1]], np.float64) @ m
    out = Image.fromarray(np.ascontiguousarray(flat))
    ch = char_height(out.convert("L"))
    dpi = 300 * ch / 28 if ch else 72 * max(w, h) / 842            # bez písma: list A4
    inv = np.linalg.inv(m)

    def back(x: float, y: float) -> tuple[float, float]:
        v = inv @ np.array([x, y, 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])
    return out, max(60.0, min(600.0, dpi)), back
