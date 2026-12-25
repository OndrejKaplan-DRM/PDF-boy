"""Stránka přečtená OCR-boy → řádky a slova v bodech stránky PDF, text a tabulky. Bez knihoven mimo standardní.

Dva vstupy, jeden výstup (`Page`):
  * **smlouva 1** (OCR-boy 0.7.0+, `MODEL.json` → `pdf.strany[]`, popis v OCR `docs/SMLOUVA.md`): rámečky slov už jsou
    v bodech stránky, ale jako osově rovnoběžné obaly. Směr řádku a účaří se z nich dopočítá (`_fit_line`).
  * **OCR-boy 0.6.x** (model bez smlouvy): rámečky v obrazových bodech upravené stránky, zpět je vrací `ocrboy_geo.Mapper`."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import ocrboy_geo as geo

NUM = re.compile(r"\d")
AB = re.compile(r"^„(.+?)“: motory (.+?) / (.+?)(?: – rozhodl důkaz)?$")
SEMAFOR = {"zelena": "zelená", "zluta": "žlutá", "cervena": "červená"}
MARK_ROLES = ("stamp", "signature")
LINE_FLAGS = {"chybi": "v řádku je v obraze víc znaků, než se přečetlo", "navic": "v řádku se přečetlo víc znaků, než je v obraze",
              "jen_a": "řádek četl jen jeden motor", "jen_b": "řádek četl jen jeden motor"}
# čtecí směr a směr „dolů“ na stránce podle toho, o kolik OCR-boy stránku otočil (np.rot90 proti směru hodin)
BASIS = {0: ((1.0, 0.0), (0.0, 1.0)), 90: ((0.0, 1.0), (-1.0, 0.0)), 180: ((-1.0, 0.0), (0.0, -1.0)), 270: ((0.0, -1.0), (1.0, 0.0))}
MAX_SLOPE = math.tan(math.radians(20))
LEAST = 4.0                      # menší písmo než 4 body na skenu nikdo nepřečte: velikost je spočítaná ze sražených obalů
FLAT = 0.4                       # slovo s písmenem nebo číslicí nižší než tahle část řádku má sražený obal (malá písmena bez dotahů: 0,5)
CAP = 0.72                       # výška slova s velkým nebo vysokým písmenem / velikost písma (Helvetica, Arial, Times ±0,04)


@dataclass
class Word:
    text: str
    quad: tuple                                  # levý horní, pravý horní, pravý dolní, levý dolní ve směru čtení (8 čísel, body)
    uncertain: bool = False
    alt: str = ""                                # jak slovo četl druhý motor, když se lišil
    why: list = field(default_factory=list)      # proč je ke kontrole
    hand: bool = False                           # nejspíš rukopis (OCR-boy ho nečte spolehlivě)
    bold: bool = False                           # tučné písmo (převod do Wordu: nadpisy, záhlaví tabulek)

    @property
    def number(self) -> bool:
        return bool(NUM.search(self.text))

    @property
    def rect(self) -> list:
        return geo.bbox(self.quad)


@dataclass
class Line:
    words: list
    base: tuple                                  # účaří (x0, y0, x1, y1) v bodech stránky, ve směru čtení
    size: float                                  # velikost písma v bodech stránky
    flags: list = field(default_factory=list)    # chybi | navic | jen_a | jen_b (počet znaků proti obrazu)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def rect(self) -> list:
        qs = [v for w in self.words for v in w.quad]
        return geo.bbox(qs) if qs else [0, 0, 0, 0]


@dataclass
class Page:
    index: int                                   # strana dokumentu od nuly
    lines: list = field(default_factory=list)
    text: str = ""                               # text po řádcích zdroje v pořadí čtení; tabulky jako řady s tabulátory
    tables: list = field(default_factory=list)   # [[[buňka, …], …], …]
    semafor: str = ""                            # zelená | žlutá | červená podle OCR-boy („“ = neuvedl)
    source: str = "ocr"                          # ocr = čteno z obrazu; vrstva = stránka měla vlastní text, OCR-boy ji nečetl
    turn: int = 0                                # o kolik stupňů (90/180/270 proti směru hodin) OCR-boy stránku otočil
    stamps: int = 0                              # razítka a podpisy (nečtou se)
    flags: list = field(default_factory=list)    # věty o stránce („nepřečtený inkoust: 3 místa“)
    steps: list = field(default_factory=list)    # co udělala předúprava (lidsky)
    checks: list = field(default_factory=list)   # kontroly bez čtení písmen: {"druh", "ok", "text"}
    exact: bool = True                           # False = poloha textu na stránce je jen přibližná
    notes: list = field(default_factory=list)
    cells: list = field(default_factory=list)    # tabulky s polohou: [{"radku", "sloupcu", "linky", "bunky": [(r, c, rs, cs, box)]}]
    marks: list = field(default_factory=list)    # razítka a podpisy: [(druh, box)] v bodech stránky

    @property
    def words(self) -> list:
        return [w for ln in self.lines for w in ln.words]


# ---------- velikosti písma ----------
STANDARD = (6, 7, 8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36, 48, 60, 72)
SIZE_TOL = 0.12                  # řádky, jejichž velikost se liší do 12 %, mají totéž písmo (stejně jako vestavěné OCR, D-045)


def unify_sizes(pages: list) -> list[float]:
    """Velikosti písma řádků celého dokumentu sjednotí do několika tříd a vrátí je (vzestupně).

    Ondřej 2026-12-12: „vrací se různé velikosti textu… lidi používají jenom několik málo typů fontu a řádkování (10, 12),
    tohle předvídej.“ OCR-boy měří velikost každého řádku zvlášť (10,3 / 10,8 / 9,7…), text zkopírovaný z kopie do Wordu
    pak měl na každém řádku jinou velikost. Třída = velikosti do 12 % od nejmenší z nich; její hodnota je medián vážený
    počtem znaků, přitažený k běžné velikosti písma (do 6 %), jinak na půl bodu. Drobná třída těsně vedle velké (šum
    měření, ne nadpis) splyne s ní."""
    items = sorted(((ln.size, sum(len(w.text) for w in ln.words) or 1, ln) for p in pages for ln in p.lines if ln.size > 0),
                   key=lambda t: t[0])
    if not items:
        return []
    classes: list[list] = []
    for it in items:
        if classes and it[0] <= classes[-1][0][0] * (1 + SIZE_TOL):
            classes[-1].append(it)
        else:
            classes.append([it])

    def weight(cl) -> int:
        return sum(n for _s, n, _ln in cl)

    def value(cl) -> float:
        half, acc = weight(cl) / 2, 0
        for s_, n, _ln in cl:
            acc += n
            if acc >= half:
                break
        near = min(STANDARD, key=lambda v: abs(v - s_))
        return float(near) if abs(near - s_) <= 0.06 * s_ else round(s_ * 2) / 2

    total = weight(items)
    k = 0
    while k < len(classes) and len(classes) > 1:                    # šum měření: malá třída hned vedle velké
        cl, w = classes[k], weight(classes[k])
        near = [j for j in (k - 1, k + 1) if 0 <= j < len(classes)
                and weight(classes[j]) >= 10 * w and abs(value(classes[j]) - value(cl)) <= 0.15 * value(classes[j])]
        if w < 0.03 * total and near:
            j = max(near, key=lambda j: weight(classes[j]))
            classes[j] = sorted(classes[j] + cl, key=lambda t: t[0])
            del classes[k]
            k = 0
            continue
        k += 1
    out = []
    for cl in classes:
        v = value(cl)
        for _s, _n, ln in cl:
            ln.size = v
        if v not in out:
            out.append(v)
    return sorted(out)


# ---------- společné ----------
def _median(vals: list) -> float:
    s = sorted(vals)
    return s[len(s) // 2] if s else 0.0


def _quantile(vals: list, q: float) -> float:
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, int(q * len(s))))] if s else 0.0


def alt_from_why(text: str, why: list) -> str:
    """Jiné čtení slova složené ze stop „„f“: motory f / ť“ (pořadí stop = pořadí znaků). Když stopy na slovo nesednou,
    vrací „“ – nic se nehádá."""
    out, pos, changed = list(text), 0, False
    for s in why:
        m = AB.match(s) if isinstance(s, str) else None
        if not m:
            continue
        c, a, b = m.group(1), m.group(2), m.group(3)
        other = (b if a == c else a).replace("∅", "")
        at = text.find(c, pos)
        if at < 0:
            return ""
        out[at] = other
        pos = at + len(c)
        changed = changed or other != c
    return "".join(out) if changed else ""


# ---------- smlouva 1 ----------
def _uv(box, ex, ey) -> tuple[float, float, float, float]:
    """Obal slova v osách čtení: (u0, v0, u1, v1), u roste ve směru čtení, v směrem dolů od účaří."""
    x0, y0, x1, y1 = box
    us = [x * ex[0] + y * ex[1] for x, y in ((x0, y0), (x1, y1))]
    vs = [x * ey[0] + y * ey[1] for x, y in ((x0, y0), (x1, y1))]
    return min(us), min(vs), max(us), max(vs)


def _slope(boxes: list) -> float | None:
    """Sklon řádku (dv/du) z těžišť obalů slov metodou nejmenších čtverců; None, když je řádek krátký."""
    if len(boxes) < 2:
        return None
    cs = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boxes]
    h = _median([b[3] - b[1] for b in boxes]) or 1.0
    if max(c[0] for c in cs) - min(c[0] for c in cs) < 6 * h:
        return None
    mu, mv = sum(c[0] for c in cs) / len(cs), sum(c[1] for c in cs) / len(cs)
    den = sum((c[0] - mu) ** 2 for c in cs)
    if den <= 0:
        return None
    return max(-MAX_SLOPE, min(MAX_SLOPE, sum((c[0] - mu) * (c[1] - mv) for c in cs) / den))


def _mend(words: list, boxes: list, line, slope: float, usual: float) -> tuple[list, bool]:
    """OCR-boy občas srazí obal slova k lince tabulky: číslo je vysoké dva body a leží o půl řádku vedle, ve Wordu by padlo do
    sousedního řádku. Obal celého řádku bývá v pořádku, takže se slovo vrátí na jeho střed s výškou podle velikosti písma,
    která je na straně obvyklá. Vrací (obaly, jestli se něco opravilo)."""
    a = math.atan(slope)
    c, s = math.cos(a), abs(math.sin(a))
    k = c * c - s * s
    full = ((line[3] - line[1]) * c - (line[2] - line[0]) * s) / k if k > 0.5 else 0.0
    out, mended = [], False
    for text, b in zip(words, boxes):
        if full > 0 and any(ch.isalnum() for ch in text) and \
                ((b[3] - b[1]) * c - (b[2] - b[0]) * s) / k < FLAT * min(full, usual or full):
            v = (line[1] + line[3]) / 2 + slope * ((b[0] + b[2]) - (line[0] + line[2])) / 2
            h = (min(full, CAP * usual or full) + (b[2] - b[0]) * s) / c / 2     # obal šikmého slova je vyšší než slovo
            b, mended = (b[0], v - h, b[2], v + h), True
        out.append(b)
    return out, mended


def _fit_line(words: list, boxes: list, slope: float, ex, ey, stated: float) -> tuple[list, tuple, float]:
    """Obaly slov řádku (osy čtení) + sklon → čtyřúhelníky slov, účaří a velikost písma v bodech stránky.
    Obal slova na šikmém řádku je větší než slovo: rozměr se z něj vrací zpět (W = w·cos + h·sin, H = h·cos + w·sin)."""
    a = math.atan(slope)
    c, s = math.cos(a), math.sin(a)
    ca, sa = abs(c), abs(s)
    den = ca * ca - sa * sa
    d, n = (c, s), (-s, c)                                         # směr čtení a kolmice dolů v osách (u, v)

    def page(u, v):
        return (round(u * ex[0] + v * ey[0], 2), round(u * ex[1] + v * ey[1], 2))

    quads, bottoms, heights, spans = [], [], [], []
    for b in boxes:
        bw, bh = b[2] - b[0], b[3] - b[1]
        w, h = ((bw * ca - bh * sa) / den, (bh * ca - bw * sa) / den) if den > 0.5 else (bw, bh)
        if w <= 0 or h <= 0:
            w, h = bw, bh
        cu, cv = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        hw, hh = w / 2, h / 2
        pts = [(cu - hw * d[0] - hh * n[0], cv - hw * d[1] - hh * n[1]), (cu + hw * d[0] - hh * n[0], cv + hw * d[1] - hh * n[1]),
               (cu + hw * d[0] + hh * n[0], cv + hw * d[1] + hh * n[1]), (cu - hw * d[0] + hh * n[0], cv - hw * d[1] + hh * n[1])]
        quads.append(tuple(v for p in pts for v in page(*p)))
        along, across = cu * d[0] + cv * d[1], cu * n[0] + cv * n[1]
        bottoms.append(across + hh)
        heights.append(h)
        spans.append((along - hw, along + hw))
    solid = [k for k, w in enumerate(words) if len(w) >= 2] or list(range(len(words)))
    base_t = _quantile([bottoms[k] for k in solid], 0.25)           # slova s dolním dotahem (g, j, p, y) mají spodek níž
    s0, s1 = min(sp[0] for sp in spans), max(sp[1] for sp in spans)
    p0, p1 = page(s0 * d[0] + base_t * n[0], s0 * d[1] + base_t * n[1]), page(s1 * d[0] + base_t * n[0], s1 * d[1] + base_t * n[1])
    size = _median([heights[k] for k in solid]) / CAP
    if stated > 0 and 0.7 <= size / stated <= 1.45:                # typografická třída OCR-boy sedí s obrazem: je stálejší
        size = stated
    return quads, (*p0, *p1), round(size, 2)


def page_from_contract(index: int, s: dict) -> Page:
    """Jedna položka `pdf.strany[]` → Page. Neznámá pole se přeskakují (OCR-boy je smí přidávat)."""
    turn = int(s.get("otoceni") or 0)
    turn = turn if turn in BASIS else 0
    ex, ey = BASIS[turn]
    page = Page(index, semafor=SEMAFOR.get(str(s.get("semafor") or ""), ""), turn=turn,
                source="vrstva" if s.get("zdroj") == "vrstva" else "ocr",
                stamps=sum(1 for m in s.get("znacky") or [] if m.get("druh") in MARK_ROLES),
                steps=[k for k in s.get("kroky") or [] if isinstance(k, str)],
                checks=[{"druh": str(c.get("druh") or ""), "ok": bool(c.get("ok")), "text": str(c.get("text") or "")}
                        for c in s.get("kontroly") or [] if isinstance(c, dict)])
    raw = []
    for ln in s.get("radky") or []:
        ws = [w for w in ln.get("slova") or [] if str(w.get("text") or "").strip() and len(w.get("box") or ()) == 4]
        if ws:
            raw.append((ln, ws, [_uv(w["box"], ex, ey) for w in ws]))
    slopes = [sl for sl in (_slope(b) for _ln, _ws, b in raw) if sl is not None]
    common = _median(slopes) if slopes else 0.0                    # krátký řádek převezme sklon stránky
    sizes = [float(ln.get("velikost") or 0) for ln, _ws, _b in raw]
    usual = _median([v for v in sizes if v >= LEAST]) if max(sizes, default=0) >= LEAST else 0.0
    for ln, ws, boxes in raw:
        sl = _slope(boxes)
        sl, stated, texts = common if sl is None else sl, float(ln.get("velikost") or 0), [str(w["text"]) for w in ws]
        if len(ln.get("box") or ()) == 4:
            boxes, mended = _mend(texts, boxes, _uv(ln["box"], ex, ey), sl, usual)
            stated = usual if mended else stated
        quads, base, size = _fit_line(texts, boxes, sl, ex, ey, stated)
        words = []
        for w, q in zip(ws, quads):
            state, why = str(w.get("stav") or "ok"), [str(x) for x in w.get("proc") or []]
            hand = state == "rukou"
            text = str(w["text"])
            words.append(Word(text, q, state in ("nejiste", "rukou"), alt_from_why(text, why),
                              (["možná rukopis – ověřit z obrazu"] if hand else []) + [x for x in why if x != "rukopis?"], hand,
                              bool(w.get("tucne"))))
        page.lines.append(Line(words, base, size, [f for f in ln.get("priznaky") or [] if isinstance(f, str)]))
    page.tables = [g for g in (_contract_grid(t) for t in s.get("tabulky") or []) if g]
    page.text = _contract_text(s, page.tables)
    page.cells = [c for c in (_contract_cells(t) for t in s.get("tabulky") or []) if c]
    page.marks = [(str(m.get("druh")), tuple(float(v) for v in m["box"])) for m in s.get("znacky") or []
                  if m.get("druh") in MARK_ROLES and len(m.get("box") or ()) == 4]
    return page


def _contract_cells(t: dict) -> dict | None:
    """Tabulka ze smlouvy i s polohou buněk (pro převod do Wordu a Excelu: mřížka, do které se rozdělí slova)."""
    try:
        rows, cols = int(t.get("radku") or 0), int(t.get("sloupcu") or 0)
        own = [c for c in t.get("bunky") or [] if len(c.get("box") or ()) == 4]
        cells = [(int(c["r"]), int(c["c"]), int(c.get("rs") or 1), int(c.get("cs") or 1), tuple(float(v) for v in c["box"])) for c in own]
    except (KeyError, TypeError, ValueError):
        return None
    if rows < 1 or cols < 1 or not cells:
        return None
    return {"radku": rows, "sloupcu": cols, "linky": bool(t.get("linky")), "bunky": cells,
            "texty": [" ".join(str(c.get("text") or "").split()) for c in own]}


def _contract_grid(t: dict) -> list[list[str]]:
    rows, cols = int(t.get("radku") or 0), int(t.get("sloupcu") or 0)
    cells = [c for c in t.get("bunky") or [] if isinstance(c, dict)]
    rows = max([rows] + [int(c.get("r", 0)) + 1 for c in cells])
    cols = max([cols] + [int(c.get("c", 0)) + 1 for c in cells])
    grid = [[""] * cols for _ in range(rows)]
    for c in cells:
        r, k = int(c.get("r", 0)), int(c.get("c", 0))
        if 0 <= r < rows and 0 <= k < cols:
            grid[r][k] = " ".join(str(c.get("text") or "").split())
    return [r for r in grid if any(r)]


def _inside(box, outer) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return outer[0] - 1 <= cx <= outer[2] + 1 and outer[1] - 1 <= cy <= outer[3] + 1


def _contract_text(s: dict, grids: list) -> str:
    """Řádky v pořadí čtení; kde začíná tabulka, vypíše se celá jako řady s tabulátory (její řádky už zvlášť ne)."""
    tables = [t for t in s.get("tabulky") or [] if len(t.get("box") or ()) == 4 and _contract_grid(t)]
    done, out = set(), []
    for ln in s.get("radky") or []:
        text = " ".join(str(w.get("text") or "") for w in ln.get("slova") or []).strip()
        if not text or len(ln.get("box") or ()) != 4:
            continue
        k = next((k for k, t in enumerate(tables) if _inside(ln["box"], t["box"])), None)
        if k is None:
            out.append(text)
        elif k not in done:
            done.add(k)
            out += ["\t".join(r) for r in _contract_grid(tables[k])]
    for k, t in enumerate(tables):                                 # tabulka bez jediného řádku v „radky“ (nemělo by nastat)
        if k not in done:
            out += ["\t".join(r) for r in _contract_grid(t)]
    return "\n".join(out)


# ---------- OCR-boy 0.6.x (model bez smlouvy) ----------
def _legacy_alt(word: dict) -> str:
    out, differs = [], False
    for ch in word.get("chars") or []:
        c, ab = ch.get("c", ""), ch.get("ab") or ""
        other = c
        if "|" in ab:
            a, b = ab.split("|", 1)
            other = (b if a == c else a).replace("∅", "")
        other = (ch.get("drop") or "") + other
        differs = differs or other != c
        out.append(other)
    return "".join(out) if differs else ""


def _legacy_state(word: dict) -> tuple[bool, list]:
    states = {ch.get("state") for ch in word.get("chars") or []}
    why = []
    if "unsure" in states:
        why.append("motory se neshodly")
    if "one" in states:
        why.append("četl jen jeden motor")
    note = word.get("note") or ""
    if "✗" in note:
        why.append("kontrola nesedí: " + note.replace("✗", "").strip())
    return bool(states & {"unsure", "one"}) or "✗" in note, why


def page_from_legacy(index: int, model: dict, rect: tuple, source: dict | None = None) -> Page:
    """Stránka modelu OCR-boy 0.6.x → Page; polohu dopočítá ocrboy_geo.Mapper z kroků předúpravy."""
    prep = model.get("prep") or {}
    steps = geo.steps_of(prep)
    mapper = geo.Mapper(model.get("width") or 1, model.get("height") or 1, prep, rect, source)
    stats = model.get("stats") or {}
    page = Page(index, semafor=SEMAFOR.get(str(stats.get("semafor") or ""), ""), turn=steps["turn"],
                source="vrstva" if prep.get("zdroj") == "vrstva" else "ocr",
                stamps=sum(1 for m in model.get("marks") or [] if m.get("role") in MARK_ROLES),
                flags=[f for f in model.get("flags") or [] if isinstance(f, str)],
                steps=[k for k in prep.get("kroky") or [] if isinstance(k, str)], exact=mapper.exact)
    if not mapper.exact:
        page.notes.append("poloha textu v kopii je přibližná (" + "; ".join(mapper.notes) + ")")
    dpi = float(model.get("dpi") or 300.0)
    for ln in model.get("lines") or []:
        words = []
        for w in ln.get("words") or []:
            text = str(w.get("text") or "")
            if text.strip():
                unsure, why = _legacy_state(w)
                words.append(Word(text, mapper.quad(w["box"]), unsure, _legacy_alt(w) if unsure else "", why))
        if not words:
            continue
        x0, y0, x1, y1 = ln["box"]
        base = mapper.segment(x0, ln.get("base") or (y1 - 0.2 * (y1 - y0)), x1)
        px = (ln.get("xh") or 0) / 0.48 or (ln.get("size") or 0) * dpi / 72 or 0.75 * (y1 - y0)
        size = px * math.hypot(base[2] - base[0], base[3] - base[1]) / max(1e-6, x1 - x0)
        page.lines.append(Line(words, base, round(size, 2), list(ln.get("flags") or [])))
    page.tables = [g for g in (_legacy_grid(b) for b in model.get("blocks") or [] if b.get("kind") == "table") if g]
    page.text = _legacy_text(model)
    return page


def _line_text(ln: dict) -> str:
    return " ".join(str(w.get("text") or "") for w in ln.get("words") or []).strip()


def _form_grid(block: dict) -> list[list[str]]:
    """Tabulka bez linek (formulář) jako řady a sloupce podle polohy – stejné pravidlo jako OCR-boy `export/form.py`."""
    lines = [ln for c in block.get("cells") or [] for ln in c.get("lines") or [] if ln.get("words")]
    if not lines:
        return []

    def base(ln):
        return ln.get("base") or ln["box"][3]

    def anchor_x(ln):
        return ln["box"][2] if ln.get("anchor") == "r" else ln["box"][0]

    lines.sort(key=lambda ln: (base(ln), ln["box"][0]))
    xh = _median([ln.get("xh") or 0.42 * (ln["box"][3] - ln["box"][1]) for ln in lines]) or 10.0
    rows: list[list[dict]] = []
    for ln in lines:
        if rows and base(ln) - sum(base(x) for x in rows[-1]) / len(rows[-1]) <= 0.9 * xh:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    xs = sorted(anchor_x(ln) for ln in lines)
    cols = [[xs[0]]]
    for x in xs[1:]:
        (cols[-1].append(x) if x - cols[-1][-1] <= 1.5 * xh else cols.append([x]))
    centers = [_median(c) for c in cols]
    out = []
    for r in rows:
        r.sort(key=lambda ln: ln["box"][0])
        cells: list[list[str]] = [[] for _ in centers]
        last = -1
        for ln in r:
            k = min(range(len(centers)), key=lambda i: abs(anchor_x(ln) - centers[i]))
            k = min(max(k, last + 1) if k <= last else k, len(centers) - 1)
            cells[k].append(_line_text(ln))
            last = k
        while cells and not cells[-1]:
            cells.pop()
        out.append([" ".join(c) for c in cells])
    return out


def _legacy_grid(block: dict) -> list[list[str]]:
    if not block.get("ruled"):
        return _form_grid(block)
    rows, cols = int(block.get("rows") or 0), int(block.get("cols") or 0)
    grid = [[""] * cols for _ in range(rows)]
    for c in block.get("cells") or []:
        if 0 <= c.get("r", -1) < rows and 0 <= c.get("c", -1) < cols:
            grid[c["r"]][c["c"]] = " ".join(t for t in (_line_text(ln) for ln in c.get("lines") or []) if t)
    return grid


def _legacy_text(model: dict) -> str:
    out = []
    for b in model.get("blocks") or []:
        if b.get("kind") == "table":
            out += ["\t".join(r) for r in _legacy_grid(b)]
        elif b.get("kind") in ("para", "heading"):
            out += [t for t in (_line_text(ln) for ln in b.get("lines") or []) if t]
    return "\n".join(out)
