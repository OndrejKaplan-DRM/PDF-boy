"""Úklid obrazu před čtením, který potřebuje numpy a OpenCV (jen v procesu OCR, D-040): výška písma a pomlčkové výplně.

Pomlčková výplň („Za druhé: -------------“) chrání notářské zápisy, smlouvy a úřední listiny před dopsáním. Tesseract
ji čte jako „mmm“, „eeen“, „———“ a smetí se pak dostane do textu i do Wordu (skutečný notářský zápis: slova F1 70 %).
Řada aspoň pěti krátkých vodorovných čárek ve výšce středu písma se proto před čtením vymaže."""
from __future__ import annotations

from PIL import Image

MIN_RUN = 5                      # tolik čárek za sebou už je výplň, ne pomlčka v textu („3 - 5“, „– “)


def char_height(gray: Image.Image) -> float | None:
    """Medián výšky znaků v bodech obrazu (spojité tahy 4–200 bodů, ne čáry). Málo znaků → None.
    Nízké široké tahy (čárky výplně, pomlčky) se nepočítají: na notářském zápisu jich bylo 2 196 proti ~2 000 písmen
    a medián vyšel 8 bodů místo ~22."""
    import cv2
    import numpy as np
    g = np.asarray(gray)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    _n, _l, stats, _c = cv2.connectedComponentsWithStats(bw, 8)
    st = [(ww, hh) for _x, _y, ww, hh, area in stats[1:] if 4 <= hh <= 200 and 2 <= ww <= 3 * hh and area >= 8]
    if len(st) <= 30:
        return None
    q75 = float(np.percentile([hh for _w, hh in st], 75))
    hs = [hh for ww, hh in st if not (ww >= 1.8 * hh and hh < 0.5 * q75)]
    return float(np.median(hs)) if len(hs) > 30 else None


def dash_runs(gray: Image.Image, ch: float | None = None) -> list[tuple[int, int, int, int]]:
    """Obdélníky pomlčkových výplní [(x0, y0, x1, y1)] v bodech obrazu."""
    import cv2
    import numpy as np
    g = np.asarray(gray)
    if ch is None:
        ch = char_height(gray)
        if ch is None:
            return []
    _t, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    _n, _l, stats, _c = cv2.connectedComponentsWithStats(bw, 8)
    cand = [(int(x), int(y), int(w), int(h)) for x, y, w, h, _a in stats[1:]
            if h <= max(2.0, 0.34 * ch) and 0.22 * ch <= w <= 2.6 * ch and w >= 1.8 * h]
    cand.sort(key=lambda c: (c[1] + c[3] / 2, c[0]))
    rows: list[list] = []
    for c in cand:                                                  # do řádků podle středu výšky
        yc = c[1] + c[3] / 2
        for r in rows[-4:]:
            if abs(r[-1][1] + r[-1][3] / 2 - yc) <= 0.3 * ch:
                r.append(c)
                break
        else:
            rows.append([c])
    out = []
    for r in rows:
        r.sort(key=lambda c: c[0])
        run = [r[0]]
        for c in r[1:] + [None]:
            if c is not None and c[0] - (run[-1][0] + run[-1][2]) <= 1.6 * ch and 0.4 <= c[2] / run[-1][2] <= 2.5:
                run.append(c)
                continue
            if len(run) >= MIN_RUN:
                out.append((run[0][0], min(k[1] for k in run), run[-1][0] + run[-1][2], max(k[1] + k[3] for k in run)))
            run = [c] if c is not None else []
    return out


def erase_dash_runs(gray: Image.Image, ch: float | None = None) -> int:
    """Vymaže pomlčkové výplně (na místě). Vrací počet výplní."""
    from PIL import ImageDraw
    runs = dash_runs(gray, ch)
    d = ImageDraw.Draw(gray)
    for x0, y0, x1, y1 in runs:
        d.rectangle((x0 - 1, y0 - 2, x1 + 1, y1 + 2), fill=255)
    return len(runs)
