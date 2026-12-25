"""Převod do Wordu a Excelu: slova stránky → odstavce a tabulky v pořadí čtení, kontroly zdravým rozumem.

Slova jsou objekty s x0, y0, x1, y1 (body stránky), text, uncertain (OCR) a volitelně bold, size (PDF s textem).
Řádky, sloupce textu a tabulky bez linek bere z ocr_layout; tady se z řádků skládají odstavce (žádný Enter
na konci každého řádku), tabulky se ověří (nesmyslná tabulka je text) a čísla v nich se přepočítají."""
from __future__ import annotations

import re
from statistics import median

from . import ocr_layout as L
from .conv_model import Cell, Para, Run, Table, clean, number

TOTAL = re.compile(r"^(celkem|součet|suma|total|k úhradě|k výplatě|celkem k úhradě|mezisoučet)\b", re.I)
BULLET = re.compile(r"^([•▪◦·●■–—*-]|\d{1,2}[.)]|[a-zA-Z][)])$")
MAX_TABLES = 8                   # víc tabulek na stránce = podezřelé (Ondřej: „30 tabulek na jedné stránce, asi je něco špatně“)
# příznaky slova z vestavěného OCR → věta pro kontrolu (OCR-boy dává věty sám)
WHY = {"nestabilní": "dvě čtení se lišila", "neshoda": "dvě čtení se neshodla", "podezřelé": "neobvyklý tvar slova",
       "opraveno": "program slovo sám opravil", "mimo slovník": "slovo není ve slovníku",
       "bez diakritiky": "možná chybí háček nebo čárka"}
SUM_WHY = "přepočet tabulky nesedí"


def _unsure(w) -> bool:
    return bool(getattr(w, "uncertain", False))


def _bold(w) -> bool:
    return bool(getattr(w, "bold", False))


def _why(w) -> str:
    """Proč je slovo ke kontrole, lidsky: OCR-boy dává věty (`why`), vestavěné OCR příznaky (`flags`)."""
    why = getattr(w, "why", None)
    if isinstance(why, str):
        return why
    if why:
        return "; ".join(str(x) for x in why)
    return "; ".join(WHY.get(f, f) for f in sorted(set(getattr(w, "flags", None) or ()) - {"číslo", "tabulka"}))


def _alt(w) -> str:
    a = clean(getattr(w, "alt", "") or "")
    return a if a and a != clean(w.text) else ""


def _runs(words: list) -> list:
    """Slova → běhy textu oddělené mezerou. Jistá slova se stejnou tučností splynou; každé nejisté slovo je vlastní běh
    (při kontrole se potvrzuje a opravuje po jednom a nese jiné čtení, důvod a místo na stránce)."""
    out: list[Run] = []
    for w in words:
        t = clean(w.text)
        if not t:
            continue
        u, b = _unsure(w), _bold(w)
        sep = " " if out else ""
        if u:
            if sep and out[-1].unsure:
                out.append(Run(" ", False, b))                     # mezera mezi dvěma nejistými slovy k žádnému nepatří
            elif sep:
                out[-1].text += " "
            out.append(Run(t, True, b, alt=_alt(w), why=_why(w), box=getattr(w, "pbox", None)))
        elif out and not out[-1].unsure and out[-1].bold == b:
            out[-1].text += sep + t
        else:
            out.append(Run(sep + t, False, b))
    return out


def _height(words: list) -> float:
    hs = [getattr(w, "size", 0) or (w.y1 - w.y0) for w in words]
    return median(hs) if hs else 10.0


# ---------- odstavce ----------
def paragraphs(lines: list[list], x0: float, x1: float, body: float) -> list[tuple[float, Para]]:
    """Řádky jednoho sloupce shora dolů → odstavce. Nový odstavec: mezera nad řádkem, krátký řádek s tečkou na konci,
    odrážka, jiná velikost písma nebo odsazení prvního řádku. Rozdělené slovo na konci řádku se spojí."""
    width = max(1.0, x1 - x0)
    out: list[tuple[float, Para]] = []
    cur: list[list] = []

    def flush():
        if not cur:
            return
        words: list = []
        for k, ln in enumerate(cur):
            if k and words:
                last, first = words[-1], ln[0]
                if last.text.endswith("-") and len(last.text) > 2 and first.text[:1].islower():
                    words[-1] = _joined(last, first, last.text[:-1] + first.text)        # do-\nhoda → dohoda
                    ln = ln[1:]
                elif last.text.endswith("-") and first.text.startswith("-") and len(first.text) > 1:
                    words[-1] = _joined(last, first, last.text + first.text[1:])         # Rakousko-\n-Uhersko
                    ln = ln[1:]
            words.extend(ln)
        size = _height([w for ln in cur for w in ln])
        kind = "p"
        first_text = cur[0][0].text if cur[0] else ""
        if len(cur) == 1 and size >= 1.6 * body:
            kind = "h1"
        elif len(cur) <= 2 and (size >= 1.25 * body or (all(_bold(w) for w in words) and len(words) <= 10
                                                         and not words[-1].text.endswith((".", ",")))):
            kind = "h2"
        elif BULLET.match(first_text):
            kind = "li"
        lx0 = min(w.x0 for w in cur[0])
        lx1 = max(w.x1 for w in cur[0])
        align = "left"
        if len(cur) <= 3 and lx0 - x0 > 0.12 * width and abs((lx0 + lx1) / 2 - (x0 + x1) / 2) < 0.06 * width:
            align = "center"
        elif len(cur) <= 2 and lx0 - x0 > 0.45 * width and x1 - lx1 < 0.04 * width:
            align = "right"
        allw = [w for ln in cur for w in ln]
        box = (min(w.x0 for w in allw), min(w.y0 for w in allw), max(w.x1 for w in allw), max(w.y1 for w in allw))
        out.append((min(w.y0 for w in cur[0]), Para(_runs(words), kind, align, box)))
        cur.clear()

    tops = [min(w.y0 for w in ln) for ln in lines if ln]
    bots = [max(w.y1 for w in ln) for ln in lines if ln]
    gaps = [t - b for t, b in zip(tops[1:], bots[:-1]) if t - b > -2]
    base = max(0.0, median(gaps)) if len(gaps) >= 3 else 0.0       # běžná mezera mezi řádky odstavce
    prev = None
    for ln in lines:
        if not ln:
            continue
        top, h = min(w.y0 for w in ln), _height(ln)
        new = prev is None
        if prev is not None:
            ptop, pbot = min(w.y0 for w in prev), max(w.y1 for w in prev)
            ph = _height(prev)
            gap = top - pbot
            right = max(w.x1 for w in prev)
            short_end = (right < x1 - 0.15 * width and prev[-1].text.endswith((".", ":", "!", "?", ";"))) or \
                (right < x0 + 0.7 * width and ln[0].text[:1].isupper())   # krátký řádek bez tečky a velké písmeno = nadpis
            indent = min(w.x0 for w in ln) - x0 > 1.5 * h and min(w.x0 for w in prev) - x0 < 0.5 * h
            sized = all(getattr(w, "size", 0) for w in ln + prev)     # PDF s textem: skutečná velikost písma
            # OCR: výška rámečků slov kolísá s háčky a dotahy (7,7 × 10,8 bodu v jednom odstavci) → jen výrazný nadpis
            resized = (abs(h - ph) > 0.15 * min(h, ph)) if sized else (len(ln) >= 2 and len(prev) >= 2 and max(h, ph) > 1.6 * min(h, ph))
            new = (gap > base + 0.45 * max(h, ph) or short_end or indent or BULLET.match(ln[0].text) is not None
                   or resized or top - ptop > 2.6 * max(h, ph))
        if new:
            flush()
        cur.append(ln)
        prev = ln
    flush()
    return out


class _W:
    pass


def _joined(a, b, text: str):
    """Dvě slova jedním (slovo rozdělené na konci řádku); nejistota a tučnost se sečtou."""
    w = _W()
    w.text = text
    w.x0, w.y0, w.x1, w.y1 = a.x0, a.y0, a.x1, a.y1
    w.uncertain = _unsure(a) or _unsure(b)
    w.bold = _bold(a) and _bold(b)
    w.size = getattr(a, "size", 0)
    return w


# ---------- tabulky ----------
def _cell(words: list) -> Cell:
    words = [w for ln in L.lines_of(words) for w in ln] if words else []
    cell = Cell(clean(" ".join(w.text for w in words)), any(_unsure(w) for w in words), bool(words) and all(_bold(w) for w in words))
    doubt = [w for w in words if _unsure(w)]
    if doubt:                                                      # údaje pro kontrolu: jiné čtení celé buňky, důvody, místo
        if any(_alt(w) for w in doubt):
            cell.alt = clean(" ".join(_alt(w) or w.text for w in words))
        cell.why = "; ".join(dict.fromkeys(x for x in (_why(w) for w in doubt) if x))
        boxes = [w.pbox for w in doubt if getattr(w, "pbox", None)]
        if boxes:
            cell.box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    return cell


def _split_cells(line: list, xs: list[float]) -> list[Cell]:
    """Řádek bez linek do sloupců mřížky xs (podle středu slova)."""
    cells = [[] for _ in range(len(xs) - 1)]
    for w in line:
        cx = (w.x0 + w.x1) / 2
        cells[max(0, min(len(xs) - 2, sum(1 for x in xs[1:-1] if cx >= x)))].append(w)
    return [_cell(c) for c in cells]


def grid_table(words: list, ys: list[float], xs: list[float], seats: dict | None = None, home: dict | None = None) -> Table:
    """Slova do mřížky podle středu. seats: slova, u kterých je buňka známá ({id(slova): (řádek, sloupec)}, čte OCR-boy);
    home: místo mřížky → začátek sloučené buňky, která ho zabírá."""
    rows = [[[] for _ in range(len(xs) - 1)] for _ in range(len(ys) - 1)]
    for w in words:
        at = seats.get(id(w)) if seats else None
        if at is None:
            cx, cy = (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2
            r = next((i for i in range(len(ys) - 1) if ys[i] <= cy < ys[i + 1]), None)
            c = next((i for i in range(len(xs) - 1) if xs[i] <= cx < xs[i + 1]), None)
            if r is None or c is None:
                continue
            at = home.get((r, c), (r, c)) if home else (r, c)
        rows[at[0]][at[1]].append(w)
    return Table([[_cell(c) for c in row] for row in rows], True)


def loose_table(lines: list[list], bounds: list[float]) -> Table:
    rows = []
    for ln in lines:
        cells = [[] for _ in range(len(bounds) + 1)]
        for w in ln:
            cells[sum(1 for b in bounds if (w.x0 + w.x1) / 2 > b)].append(w)
        rows.append([_cell(c) for c in cells])
    return Table(rows, False)


def sane(t: Table, blank: float = 0.6) -> str:
    """Prázdný řetězec = tabulka dává smysl; jinak důvod, proč je to spíš text. blank: kolik buněk smí být prázdných."""
    n = sum(len(r) for r in t.rows)
    if len(t.rows) < 2 or t.ncols < 2:
        return "jeden řádek nebo sloupec"
    empty = sum(1 for r in t.rows for c in r if not c.text) / max(1, n)
    if empty > blank:
        return f"{empty:.0%} buněk prázdných"
    words = [len(c.text.split()) for r in t.rows for c in r if c.text]
    if t.ncols == 2 and words and median(words) > 8:
        return "dva sloupce souvislého textu"
    return ""


def table_as_text(t: Table) -> list[Para]:
    return [Para([Run(" ".join(c.text for c in r if c.text), any(c.unsure for c in r))]) for r in t.rows if any(c.text for c in r)]


def _fmt(v: float) -> str:
    s = f"{v:,.2f}".replace(",", " ").replace(".", ",")
    return s[:-3] if s.endswith(",00") else s


def check_numbers(t: Table) -> list[str]:
    """Přepočítá tabulku: (1) vztah ve sloupcích řádku (a × b = c nebo a + b = c), platí-li pro většinu řádků;
    (2) řádek „Celkem/Součet“ proti součtu sloupce. Kde to nesedí, buňky označí jako nejisté a vrátí poznámky."""
    vals = [[number(c.text) for c in r] for r in t.rows]
    notes: list[str] = []
    nc = t.ncols
    for c in range(nc - 1, 1, -1):
        rows = [i for i, r in enumerate(vals) if c < len(r) and r[c] is not None]
        best = None
        for a in range(c):
            for b in range(a + 1, c):
                for op in ("×", "+"):
                    usable = [i for i in rows if vals[i][a] is not None and vals[i][b] is not None]
                    if len(usable) < 2:
                        continue
                    ok = [i for i in usable if _holds(op, vals[i][a], vals[i][b], vals[i][c])]
                    if len(ok) >= max(2, 0.6 * len(usable)) and (best is None or len(ok) > len(best[3])):
                        best = (op, a, b, ok, usable)
        if best:
            op, a, b, ok, usable = best
            for i in usable:
                if i in ok:
                    continue
                for j in (a, b, c):
                    _doubt(t.rows[i][j])
                want = vals[i][a] * vals[i][b] if op == "×" else vals[i][a] + vals[i][b]
                notes.append(f"řádek {i + 1}: {t.rows[i][a].text} {op} {t.rows[i][b].text} = {_fmt(want)}, v tabulce {t.rows[i][c].text}")
            break
    for i, r in enumerate(t.rows):
        if not r or not any(TOTAL.match(cell.text) for cell in r[:2]):
            continue
        for j in range(nc):
            if j >= len(vals[i]) or vals[i][j] is None:
                continue
            above = [vals[k][j] for k in range(i) if j < len(vals[k]) and vals[k][j] is not None]
            if len(above) < 2:
                continue
            s = sum(above)
            if abs(s - vals[i][j]) > max(0.011, 0.0005 * abs(s)):
                _doubt(t.rows[i][j])
                notes.append(f"řádek {i + 1} ({r[0].text or 'celkem'}), sloupec {j + 1}: součet nad ním je {_fmt(s)}, v tabulce {r[j].text}")
    t.notes.extend(notes)
    return notes


def _doubt(cell: Cell) -> None:
    cell.unsure = True
    if SUM_WHY not in cell.why:
        cell.why = "; ".join(x for x in (cell.why, SUM_WHY) if x)


def _holds(op: str, a: float, b: float, c: float) -> bool:
    want = a * b if op == "×" else a + b
    return abs(want - c) <= max(0.011, 0.0005 * abs(c))


# ---------- stránka ----------
def _merge_faded(tables: list, body: float) -> list:
    """Tabulka bez linek těsně nad nebo pod linkovanou, přes stejnou šířku: nejspíš část téže tabulky, jejíž linky
    vybledly (měření: laboratorní list 17 řádků se rozpadl na 5 + 12). Řádky se rozdělí podle sloupců linkované a přidají."""
    ruled = [t for t in tables if t[1].ruled]
    if not ruled:
        return tables
    out = list(tables)
    for loose in [t for t in tables if not t[1].ruled]:
        ly0, ly1 = min(w.y0 for w in loose[2]), max(w.y1 for w in loose[2])
        lx0, lx1 = min(w.x0 for w in loose[2]), max(w.x1 for w in loose[2])
        for r in ruled:
            ws = r[2]
            if not ws:
                continue
            ry0, ry1 = min(w.y0 for w in ws), max(w.y1 for w in ws)
            rx0, rx1 = min(w.x0 for w in ws), max(w.x1 for w in ws)
            overlap = min(lx1, rx1) - max(lx0, rx0)
            near = 0 <= ry0 - ly1 < 3 * body or 0 <= ly0 - ry1 < 3 * body or (ly0 < ry0 and ly1 > ry1)   # i přes ni (nad i pod)
            if not near or overlap < 0.8 * min(lx1 - lx0, rx1 - rx0):
                continue
            xs = r[3]
            above, below = [], []
            for ln in L.lines_of(loose[2]):
                cells = [[] for _ in range(len(xs) - 1)]
                for w in ln:
                    cx = (w.x0 + w.x1) / 2
                    k = max(0, min(len(xs) - 2, sum(1 for x in xs[1:-1] if cx >= x)))
                    cells[k].append(w)
                mid = sum((w.y0 + w.y1) / 2 for w in ln) / len(ln)
                (above if mid < ry0 else below).append([_cell(c) for c in cells])
            t = r[1]
            t.rows = above + t.rows + below
            out.remove(loose)
            break
    return out


def _side_by_side(lines: list[list], x0: float, x1: float, body: float) -> list:
    """Úseky aspoň dvou po sobě jdoucích řádků se společným svislým pruhem bez textu (odstavec vlevo, údaje vpravo),
    které nejsou tabulkou: každý blok zvlášť, levý před pravým. Jinak obyčejné odstavce."""
    out: list = []
    plain: list[list] = []
    i = 0

    def flush_plain():
        out.extend(((y, 0, y), p) for y, p in paragraphs(plain, x0, x1, body))
        plain.clear()

    while i < len(lines):
        j = i
        while j < len(lines) and len(L.segments(lines[j])) >= 2:
            j += 1
        if j - i >= 2:
            run = lines[i:j]
            bounds = L._valleys(run, median(w.y1 - w.y0 for r in run for w in r) or 1.0)
            if bounds:
                flush_plain()
                top = min(w.y0 for w in run[0])
                edges = [x0] + bounds + [x1]
                for c in range(len(edges) - 1):
                    part = [[w for w in ln if edges[c] <= (w.x0 + w.x1) / 2 < edges[c + 1]] for ln in run]
                    part = [p for p in part if p]
                    out.extend(((top, c, y), p) for y, p in paragraphs(part, edges[c], edges[c + 1], body))
                i = j
                continue
        plain.extend(lines[i:max(j, i + 1)])
        i = max(j, i + 1)
    flush_plain()
    return out


def page_blocks(words: list, grids: list, width: float) -> tuple[list, list[str]]:
    """Slova stránky → ([(y, Para | Table)], varování). grids: linkované tabulky [{"ys": [...], "xs": [...]}]."""
    items: list[tuple[float, object]] = []
    warnings: list[str] = []
    used: set[int] = set()
    tables: list[tuple[float, Table, list]] = []
    seated = {k for g in grids for k in g.get("seats") or ()}
    known_tables: set[int] = set()                                 # tabulky složené už při čtení: prázdná místa v nich nevadí
    for g in grids:
        ys, xs, known = g["ys"], g["xs"], g.get("seats") or {}
        inside = [w for w in words if id(w) in known or (id(w) not in seated and
                  xs[0] <= (w.x0 + w.x1) / 2 <= xs[-1] and ys[0] <= (w.y0 + w.y1) / 2 <= ys[-1])]
        gt = grid_table(inside, ys, xs, known, g.get("home"))
        gt.box = (xs[0], ys[0], xs[-1], ys[-1])
        if known:
            known_tables.add(id(gt))
        tables.append((ys[0], gt, inside, xs))
        used.update(id(w) for w in inside)
    rest = [w for w in words if id(w) not in used]
    lines = L.lines_of(rest)
    body = median([_height(ln) for ln in lines]) if lines else 10.0
    faded: set[int] = set()
    for k, (y, gt, inside, xs) in enumerate(list(tables)):         # řádky s vybledlými linkami nad a pod mřížkou
        free = [i for i in range(len(lines)) if i not in faded]
        above, below = L.faded_rows([lines[i] for i in free], grids[k])
        above, below = [free[i] for i in above], [free[i] for i in below]
        if not above and not below:
            continue
        gt.rows = [_split_cells(lines[i], xs) for i in above] + gt.rows + [_split_cells(lines[i], xs) for i in below]
        ws = inside + [w for i in above + below for w in lines[i]]
        gt.box = (min(xs[0], min(w.x0 for w in ws)), min(w.y0 for w in ws) if above else gt.box[1],
                  max(xs[-1], max(w.x1 for w in ws)), max(w.y1 for w in ws) if below else gt.box[3])
        tables[k] = (min([y] + [min(w.y0 for w in lines[i]) for i in above]), gt, ws, xs)
        faded.update(above + below)
    rest = [w for i, ln in enumerate(lines) if i not in faded for w in ln]
    lines = [ln for i, ln in enumerate(lines) if i not in faded]
    x0 = min((w.x0 for w in rest), default=0.0)
    x1 = max((w.x1 for w in rest), default=width)
    forms: set[int] = set()
    for a, b, bounds, group in L.form_tables(lines, skip=L.near_grids(lines, grids)):   # formuláře dřív než sloupce textu
        t = loose_table(lines[a:b + 1], bounds)
        t.group = f"form{group}"                                   # oddíly jednoho formuláře: v Excelu na jednom listu
        tables.append((min(w.y0 for w in lines[a]), t, [w for ln in lines[a:b + 1] for w in ln], None))
        forms.update(range(a, b + 1))
    chunk = [sum(1 for t in forms if t < k and t + 1 not in forms) for k in range(len(lines))]
    chunk = [c for k, c in enumerate(chunk) if k not in forms]
    lines = [ln for k, ln in enumerate(lines) if k not in forms]
    gap = L.column_gap(lines)
    if gap is None:
        loose = L.loose_tables_in(lines, chunk)
        taken: set[int] = set()
        for a, b, bounds in loose:
            tables.append((min(w.y0 for w in lines[a]), loose_table(lines[a:b + 1], bounds), [w for ln in lines[a:b + 1] for w in ln], None))
            taken.update(range(a, b + 1))
        run: list[list] = []
        for k, ln in enumerate(lines + [None]):
            if ln is None or k in taken:
                items.extend(_side_by_side(run, x0, x1, body))
                run = []
                continue
            run.append(ln)
    else:                                                          # sloupce textu: pás přes celou šířku, levý sloupec, pravý
        band_left: list = []
        band_right: list = []
        band_top = None
        for ln in lines + [None]:
            if ln is None or L._crosses(ln, gap):
                if band_top is not None:                           # pás dvou sloupců: celý levý, pak celý pravý
                    items.extend(((band_top, 0, y), p) for y, p in paragraphs(band_left, x0, gap, body))
                    items.extend(((band_top, 1, y), p) for y, p in paragraphs(band_right, gap, x1, body))
                band_left, band_right, band_top = [], [], None
                if ln is not None:
                    items.extend(((y, 0, y), p) for y, p in paragraphs([ln], x0, x1, body))
                continue
            band_top = min(w.y0 for w in ln) if band_top is None else band_top
            a, b = [w for w in ln if w.x1 < gap], [w for w in ln if w.x0 > gap]
            if a:
                band_left.append(a)
            if b:
                band_right.append(b)
    tables = _merge_faded(tables, body)
    good = 0
    for y, t, ws, _xs in tables:
        if ws and t.box is None:
            t.box = (min(w.x0 for w in ws), min(w.y0 for w in ws), max(w.x1 for w in ws), max(w.y1 for w in ws))
        why = sane(t, 0.95 if id(t) in known_tables else 0.6)
        if why:
            warnings.append(f"tabulka převedena na text ({why})")
            items.extend(((y, 0, y + k * 1e-3), p) for k, p in enumerate(table_as_text(t)))
        else:
            good += 1
            for n in check_numbers(t):
                warnings.append(f"tabulka: {n}")
            items.append(((y, 0, y), t))
    if good > MAX_TABLES:
        warnings.append(f"podezřele mnoho tabulek ({good}) – možná je to formulář nebo text s linkami")
    items.sort(key=lambda it: it[0])
    return [(k[0], b) for k, b in items], warnings
