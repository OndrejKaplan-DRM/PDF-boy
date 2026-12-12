"""Kam na stránce PDF patří bod, který OCR-boy hlásí v souřadnicích své upravené stránky.

OCR-boy 0.6.x (model bez `"smlouva"`) dává rámečky v obrazových bodech stránky **po předúpravě**: fotka → narovnaný
list (perspektiva), zvětšení, otočení o 90/180/270°, narovnání prohnutých řádků, narovnání sklonu (plátno se zvětší).
Zpětné zobrazení se tu skládá z toho, co model a průběh říkají (`prep.kroky`, rozměr upravené stránky, událost
`puvodni` s rozměrem zdroje a rohy listu), a ověřuje se poměrem stran; co ověřit nejde, je označeno `exact = False`
(„poloha textu je přibližná“). Narovnání prohnutých řádků je nelineární a z modelu ho zpět složit nejde.

Se smlouvou 1 (`docs/SYNC_OCR.md`) dává OCR-boy slovům rovnou čtyřúhelník v bodech stránky a tento modul není potřeba.
Čistá matematika bez knihoven: jde zkoušet bez OCR-boy i bez PDF."""
from __future__ import annotations

import math
import re

SKEW = re.compile(r"sklon\s+([+\-−]?\d+(?:[.,]\d+)?)\s*°\s*narovnán")
TURN = re.compile(r"^otočeno o (90|180|270)\s*°")
DEWARP = re.compile(r"^řádky narovnány")
SHEET = re.compile(r"^fotka: list narovnán")


def square_to_quad(q: list) -> tuple:
    """Projektivní zobrazení jednotkového čtverce na čtyřúhelník q = [levý horní, pravý horní, pravý dolní, levý dolní]
    (Heckbert 1989). Vrací (a, b, c, d, e, f, g, h): X = (a·u + b·v + c) / (g·u + h·v + 1), Y obdobně s d, e, f."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = [(float(p[0]), float(p[1])) for p in q]
    sx, sy = x0 - x1 + x2 - x3, y0 - y1 + y2 - y3
    dx1, dx2, dy1, dy2 = x1 - x2, x3 - x2, y1 - y2, y3 - y2
    den = dx1 * dy2 - dx2 * dy1
    if abs(sx) < 1e-9 and abs(sy) < 1e-9 or abs(den) < 1e-12:      # rovnoběžník: stačí afinní zobrazení
        return (x1 - x0, x3 - x0, x0, y1 - y0, y3 - y0, y0, 0.0, 0.0)
    g = (sx * dy2 - dx2 * sy) / den
    h = (dx1 * sy - sx * dy1) / den
    return (x1 - x0 + g * x1, x3 - x0 + h * x3, x0, y1 - y0 + g * y1, y3 - y0 + h * y3, y0, g, h)


def steps_of(prep: dict) -> dict:
    """Kroky předúpravy vyčtené z `prep.kroky`: {"turn": 0|90|180|270, "skew": úhel nebo 0.0, "dewarp": bool, "sheet": bool}."""
    out = {"turn": 0, "skew": 0.0, "dewarp": False, "sheet": bool(prep.get("fotka"))}
    for s in prep.get("kroky") or []:
        if not isinstance(s, str):
            continue
        m = TURN.match(s)
        if m:
            out["turn"] = int(m.group(1))
        m = SKEW.search(s)
        if m:
            out["skew"] = float(m.group(1).replace(",", ".").replace("−", "-"))
        if DEWARP.match(s):
            out["dewarp"] = True
        if SHEET.match(s):
            out["sheet"] = True
    return out


class Mapper:
    """Bod upravené stránky OCR-boy (obrazové body) → bod zobrazené stránky PDF (body 1/72").

    width, height  rozměr upravené stránky z modelu
    prep           `page.prep` z modelu (kroky předúpravy)
    rect           (x0, y0, x1, y1): plocha zobrazené stránky, kterou pokrývá zdrojový obraz (celá stránka u vykreslení,
                   rámeček obrázku u skenu převzatého v původním rozlišení)
    source         událost `puvodni`: {"w", "h", "rohy"} – rozměr zdrojového obrazu a rohy nalezeného listu (fotka)"""

    def __init__(self, width: float, height: float, prep: dict, rect: tuple, source: dict | None = None):
        self.W, self.H = float(width), float(height)
        self.rect = tuple(float(v) for v in rect)
        self.exact, self.notes = True, []
        st = steps_of(prep or {})
        self.turn, self.dewarp = st["turn"], st["dewarp"]
        a = math.radians(st["skew"])
        self.cos, self.sin = math.cos(a), math.sin(a)
        w1, h1 = self.W, self.H                                     # rozměr před narovnáním sklonu
        if st["skew"]:
            c, s = abs(self.cos), abs(self.sin)
            den = c * c - s * s
            if den > 0.5:
                w1, h1 = (self.W * c - self.H * s) / den, (self.H * c - self.W * s) / den
            else:
                self._approx("sklon mimo očekávaný rozsah")
        self.w1, self.h1 = w1, h1
        self.ws, self.hs = (h1, w1) if self.turn in (90, 270) else (w1, h1)   # rozměr před otočením o čtvrtotáčky
        src = source or {}
        self.w0, self.h0 = float(src.get("w") or 0), float(src.get("h") or 0)
        quad = src.get("rohy")
        self.homo = None
        if st["sheet"]:
            if quad and len(quad) == 4 and self.w0 > 0 and self.h0 > 0:
                self.homo = square_to_quad(quad)
            else:
                self._approx("fotka: rohy listu nejsou v průběhu")
        elif self.w0 > 0 and self.h0 > 0 and min(self.ws, self.hs) > 0:
            got, want = self.ws / self.hs, self.w0 / self.h0
            if abs(got / want - 1) > 0.02:                          # poměr stran po odečtení kroků nesedí se zdrojem
                if abs((self.hs / self.ws) / want - 1) <= 0.02 and not self.turn:
                    osd = (prep or {}).get("osd") or [0]
                    self.turn = int(osd[0]) if osd and osd[0] in (90, 180, 270) else 90
                    self.ws, self.hs = self.hs, self.ws
                    self._approx("otočení stránky odhadnuto z poměru stran")
                else:
                    self._approx("rozměr upravené stránky neodpovídá zdroji")
        if self.dewarp:
            self._approx("list byl prohnutý a řádky se rovnaly")
        if min(self.ws, self.hs) <= 0:
            self.ws, self.hs = max(1.0, self.W), max(1.0, self.H)
            self._approx("neplatný rozměr stránky")

    def _approx(self, why: str) -> None:
        self.exact = False
        self.notes.append(why)

    def unit(self, x: float, y: float) -> tuple[float, float]:
        """Bod upravené stránky → poloha v narovnaném listu před zvětšením a otočením, v podílech šířky a výšky (0–1)."""
        dx, dy = x - self.W / 2, y - self.H / 2                      # zpět sklon (cv2.getRotationMatrix2D, plátno zvětšené)
        x, y = self.cos * dx - self.sin * dy + self.w1 / 2, self.sin * dx + self.cos * dy + self.h1 / 2
        if self.turn == 90:                                          # zpět np.rot90(k=1): x' = y, y' = šířka − x
            x, y = self.ws - y, x
        elif self.turn == 180:
            x, y = self.ws - x, self.hs - y
        elif self.turn == 270:                                       # zpět np.rot90(k=3): x' = výška − y, y' = x
            x, y = y, self.hs - x
        return x / self.ws, y / self.hs

    def __call__(self, x: float, y: float) -> tuple[float, float]:
        u, v = self.unit(x, y)
        x0, y0, x1, y1 = self.rect
        if self.homo is not None:
            a, b, c, d, e, f, g, h = self.homo
            den = g * u + h * v + 1.0
            if abs(den) < 1e-9:
                den = 1e-9
            sx, sy = (a * u + b * v + c) / den, (d * u + e * v + f) / den
            return x0 + sx / self.w0 * (x1 - x0), y0 + sy / self.h0 * (y1 - y0)
        return x0 + u * (x1 - x0), y0 + v * (y1 - y0)

    def quad(self, box) -> tuple:
        """Rámeček [x0, y0, x1, y1] upravené stránky → čtyřúhelník na stránce (levý horní, pravý horní, pravý dolní,
        levý dolní ve směru čtení) jako osm čísel."""
        x0, y0, x1, y1 = box
        out: list = []
        for px, py in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            out += self(px, py)
        return tuple(round(v, 2) for v in out)

    def segment(self, x0: float, y: float, x1: float) -> tuple:
        """Vodorovná úsečka upravené stránky (účaří řádku) → úsečka na stránce."""
        a, b = self(x0, y), self(x1, y)
        return (round(a[0], 2), round(a[1], 2), round(b[0], 2), round(b[1], 2))


def bbox(quad) -> list:
    """Osově rovnoběžný obal čtyřúhelníku (osm čísel) – pro skok na místo, výřez obrazu a čtecí rámeček."""
    xs, ys = quad[0::2], quad[1::2]
    return [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
