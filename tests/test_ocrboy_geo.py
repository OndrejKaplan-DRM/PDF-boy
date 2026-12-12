"""Zpětné zobrazení bodu upravené stránky OCR-boy na stránku PDF (core/ocrboy_geo.py) – čistá matematika.

Dopředné vzorce jsou tu zapsané nezávisle podle toho, co dělá předúprava OCR-boy (cv2.resize, np.rot90,
cv2.getRotationMatrix2D se zvětšeným plátnem, perspektiva čtyř rohů). Proti skutečnému kódu OCR-boy a OpenCV byly
ověřeny 2026-12-11 na 300 bodech: nejhorší odchylka 0,88 bodu obrazu, u perspektivy 1,78 (deník)."""
import math
import random

import pytest

from pdfboy.core import ocrboy_geo as geo


def forward(x, y, w0, h0, scale=1.0, turn=0, skew=0.0):
    """Bod zdroje → bod upravené stránky a její rozměr, krok za krokem jako prep.prepare + apply_skew."""
    x, y, w, h = x * scale, y * scale, round(w0 * scale), round(h0 * scale)
    if turn == 90:                                                 # np.rot90(k=1): x' = y, y' = šířka − x
        x, y, w, h = y, w - x, h, w
    elif turn == 180:
        x, y = w - x, h - y
    elif turn == 270:                                              # np.rot90(k=3): x' = výška − y, y' = x
        x, y, w, h = h - y, x, h, w
    if skew:
        a = math.radians(skew)
        c, s = math.cos(a), math.sin(a)
        nw, nh = int(h * abs(s) + w * abs(c)), int(h * abs(c) + w * abs(s))
        dx, dy = x - w / 2, y - h / 2
        x, y, w, h = c * dx + s * dy + nw / 2, -s * dx + c * dy + nh / 2, nw, nh
    return x, y, w, h


def steps(scale, turn, skew):
    out = []
    if turn:
        out.append(f"otočeno o {turn}°")
    if scale != 1.0:
        out.append(f"zvětšeno ×{scale:.2f}")
    if skew:
        out.append(f"sklon {skew:+.2f}° narovnán")
    return out


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("skew", [0.0, 0.7, -1.3, 3.0, -7.25, 9.5])
def test_scale_turn_and_skew_are_undone(turn, skew):
    rng = random.Random(turn * 100 + int(skew * 10))
    for w0, h0 in ((1653, 2339), (2339, 1653), (1000, 1000)):
        for scale in (1.0, 1.33, 0.75):
            pts = [(rng.uniform(0, w0), rng.uniform(0, h0)) for _ in range(12)]
            _x, _y, w, h = forward(0, 0, w0, h0, scale, turn, skew)
            # zdroj pokrývá na stránce plochu posunutou od rohu (sken vložený s okrajem)
            rect = (20.0, 30.0, 20.0 + w0 * 0.24, 30.0 + h0 * 0.24)
            m = geo.Mapper(w, h, {"kroky": steps(scale, turn, skew)}, rect, {"w": w0, "h": h0})
            assert m.exact, (m.notes, turn, skew, scale)
            for x, y in pts:
                ax, ay, _w, _h = forward(x, y, w0, h0, scale, turn, skew)
                px, py = m(ax, ay)
                assert math.hypot(px - (20 + x * 0.24), py - (30 + y * 0.24)) < 0.5, (turn, skew, scale, (x, y), (px, py))


def test_square_to_quad_maps_corners_and_handles_parallelogram():
    quad = [(120, 80), (1400, 130), (1460, 1900), (60, 1850)]
    h = geo.square_to_quad(quad)

    def at(u, v):
        a, b, c, d, e, f, g, hh = h
        den = g * u + hh * v + 1
        return (a * u + b * v + c) / den, (d * u + e * v + f) / den

    for (u, v), q in zip(((0, 0), (1, 0), (1, 1), (0, 1)), quad):
        assert math.hypot(at(u, v)[0] - q[0], at(u, v)[1] - q[1]) < 1e-6
    para = geo.square_to_quad([(0, 0), (10, 2), (13, 22), (3, 20)])
    assert para[6] == 0.0 and para[7] == 0.0                       # rovnoběžník je afinní


def test_photo_uses_sheet_corners_from_progress():
    w0, h0 = 3000, 4000
    quad = [[310.0, 220.0], [2700.0, 300.0], [2790.0, 3800.0], [240.0, 3720.0]]
    m = geo.Mapper(2400, 3500, {"kroky": ["fotka: list narovnán"], "fotka": True}, (0, 0, 600, 800),
                   {"w": w0, "h": h0, "rohy": quad})
    assert m.exact
    for (x, y), q in zip(((0, 0), (2400, 0), (2400, 3500), (0, 3500)), quad):
        px, py = m(x, y)
        assert math.hypot(px - q[0] * 0.2, py - q[1] * 0.2) < 0.01
    lost = geo.Mapper(2400, 3500, {"kroky": ["fotka: list narovnán"]}, (0, 0, 600, 800), {"w": w0, "h": h0})
    assert not lost.exact and "rohy" in lost.notes[0]             # bez rohů jen přibližně, a řekne to


def test_what_cannot_be_reconstructed_is_reported_not_guessed():
    # narovnání prohnutých řádků je nelineární: poloha je jen přibližná
    bent = geo.Mapper(1000, 1400, {"kroky": ["řádky narovnány (sklon se po stránce měnil o 1.2°)"]}, (0, 0, 500, 700),
                      {"w": 1000, "h": 1400})
    assert not bent.exact and "prohnutý" in bent.notes[0]
    # rozměr upravené stránky nesedí se zdrojem a kroky to nevysvětlují
    odd = geo.Mapper(1000, 900, {"kroky": []}, (0, 0, 500, 700), {"w": 1000, "h": 1400})
    assert not odd.exact
    # stránka otočená o čtvrtotáčku, krok v textu chybí: směr se vezme z OSD a označí se jako odhad
    turned = geo.Mapper(1400, 1000, {"kroky": [], "osd": [270, 9.0]}, (0, 0, 500, 700), {"w": 1000, "h": 1400})
    assert turned.turn == 270 and not turned.exact
    # vadné vstupy nesmí shodit ukázku průběhu
    assert geo.Mapper(0, 0, {}, (0, 0, 1, 1), None)(5, 5) is not None


def test_steps_are_parsed_from_ocrboy_wording():
    st = geo.steps_of({"kroky": ["fotka: list narovnán", "zvětšeno ×1.33", "otočeno o 180°", "sklon −2,50° narovnán",
                                 "řádky narovnány (sklon se po stránce měnil o 0.8°)"]})
    assert st == {"turn": 180, "skew": -2.5, "dewarp": True, "sheet": True}
    assert geo.steps_of({"kroky": ["sklon +0.40° ponechán (jen pro čtení)", "otočení o 90° zamítnuto zkouškou čtení"]}) == {
        "turn": 0, "skew": 0.0, "dewarp": False, "sheet": False}
    assert geo.bbox((10, 5, 30, 8, 28, 20, 8, 17)) == [8, 5, 30, 20]
