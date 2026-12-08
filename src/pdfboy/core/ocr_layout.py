"""Rozvržení rozpoznaných slov: řádky, sloupce textu, tabulky (linkované i bez linek) a pořadí čtení."""
from __future__ import annotations

from statistics import median


def lines_of(words: list) -> list[list]:
    """Slova → řádky shora dolů, v řádku zleva doprava."""
    out: list[list] = []
    mids: list[float] = []
    if not words:
        return out
    hgt = median(w.y1 - w.y0 for w in words) or 1.0
    for w in sorted(words, key=lambda w: (w.y0 + w.y1) / 2):
        mid = (w.y0 + w.y1) / 2
        if out and abs(mid - mids[-1]) < 0.6 * hgt:
            out[-1].append(w)
            mids[-1] += (mid - mids[-1]) / len(out[-1])
        else:
            out.append([w])
            mids.append(mid)
    for line in out:
        line.sort(key=lambda w: w.x0)
    return out


def segments(line: list, wide: float = 1.6) -> list[list]:
    """Řádek → úseky oddělené širokou mezerou (širší než wide × výška písma)."""
    hgt = median(w.y1 - w.y0 for w in line) or 1.0
    out = [[line[0]]]
    for w in line[1:]:
        if w.x0 - out[-1][-1].x1 > wide * hgt:
            out.append([w])
        else:
            out[-1].append(w)
    return out


def _join(ws: list) -> str:
    return " ".join(w.text for w in ws)


def column_gap(lines: list[list]) -> float | None:
    """Svislá mezera mezi dvěma sloupci souvislého textu (x), nebo None. Tabulku bez linek za sloupce nepovažuje:
    sloupce textu mají na obou stranách dlouhé řádky."""
    if len(lines) < 6:
        return None
    x0 = min(w.x0 for ln in lines for w in ln)
    x1 = max(w.x1 for ln in lines for w in ln)
    step, n = 2.0, int((x1 - x0) / 2.0) + 1
    cover = [0] * n
    segs = [segments(ln) for ln in lines]
    for sg in segs:
        for s in sg:
            for b in range(int((s[0].x0 - x0) / step), min(n, int((s[-1].x1 - x0) / step) + 1)):
                cover[b] += 1
    limit = max(2, len(lines) // 8)                                # nadpis a patička smějí jít přes oba sloupce
    best, run = None, None
    for b in range(int(n * 0.25), int(n * 0.75)):
        if cover[b] <= limit:
            run = (run[0], b) if run else (b, b)
            if best is None or run[1] - run[0] > best[1] - best[0]:
                best = run
        else:
            run = None
    if not best or (best[1] - best[0]) * step < 8:
        return None
    g = x0 + (best[0] + best[1]) / 2 * step
    left = [len([w for w in ln if w.x1 < g]) for ln in lines if not _crosses(ln, g)]
    right = [len([w for w in ln if w.x0 > g]) for ln in lines if not _crosses(ln, g)]
    left, right = [c for c in left if c], [c for c in right if c]
    if len(left) < 4 or len(right) < 4 or sum(left) / len(left) < 3.5 or sum(right) / len(right) < 3.5:
        return None
    return g


def _crosses(line: list, g: float) -> bool:
    return any(s[0].x0 < g < s[-1].x1 for s in segments(line))


def _valleys(rows: list[list], hgt: float) -> list[float]:
    """Hranice sloupců: svislé pruhy bez jediného slova přes všechny řádky bloku, které jsou aspoň v polovině
    řádků širokou mezerou mezi dvěma slovy (jinak by se dělilo i „Referenční | mez“ v záhlaví)."""
    spans = sorted((w.x0, w.x1) for r in rows for w in r)
    cands, end = [], spans[0][1]
    for a, b in spans[1:]:
        if a - end >= 0.25 * hgt:
            cands.append((end + a) / 2)
        end = max(end, b)
    out = []
    for x in cands:
        wide = 0
        for r in rows:
            left = [w.x1 for w in r if w.x1 <= x]
            right = [w.x0 for w in r if w.x0 >= x]
            if left and right and min(right) - max(left) >= 1.2 * hgt:
                wide += 1
        if wide * 2 >= len(rows):
            out.append(x)
    return out


def loose_tables(lines: list[list]) -> list[tuple[int, int, list[float]]]:
    """Tabulky bez linek: aspoň 3 po sobě jdoucí řádky rozdělené širokými mezerami, které mají společné
    svislé pruhy bez textu. Vrací [(první řádek, poslední řádek, x hranic sloupců)]."""
    tab = [len(segments(ln)) >= 2 for ln in lines]
    out, i = [], 0
    while i < len(lines):
        if not tab[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(lines) and tab[j + 1]:
            j += 1
        rows = lines[i:j + 1]
        if len(rows) >= 3:
            bounds = _valleys(rows, median(w.y1 - w.y0 for r in rows for w in r) or 1.0)
            if bounds and sum(len(r) for r in rows) / ((len(bounds) + 1) * len(rows)) <= 3.0:
                out.append((i, j, bounds))
        i = j + 1
    return out


def near_grids(lines: list[list], grids: list[dict]) -> set[int]:
    """Řádky těsně nad, pod a vedle linkované tabulky: bývá to její část s vybledlými linkami (záhlaví, poslední řádky).
    Ty nechat na připojení k linkované tabulce (conv_layout._merge_faded), ne na formulář: laboratorní list s vybledlými
    linkami se jinak rozpadl na formulář a dva osamělé řádky (buňky 77 → 55 %)."""
    if not grids or not lines:
        return set()
    hgt = median(w.y1 - w.y0 for ln in lines for w in ln) or 1.0
    out = set()
    for k, ln in enumerate(lines):
        y0, y1 = min(w.y0 for w in ln), max(w.y1 for w in ln)
        x0, x1 = min(w.x0 for w in ln), max(w.x1 for w in ln)
        for g in grids:
            ys, xs = g["ys"], g["xs"]
            if y1 > ys[0] - 4 * hgt and y0 < ys[-1] + 4 * hgt and min(x1, xs[-1]) - max(x0, xs[0]) > 0.5 * (x1 - x0):
                out.add(k)
                break
    return out


def faded_rows(lines: list[list], grid: dict) -> tuple[list[int], list[int]]:
    """Řádky těsně nad a pod linkovanou tabulkou, jejíž linky tam vybledly (záhlaví, první nebo poslední řádky): navazují
    na ni (mezera do 2 výšek písma), leží v její šířce a mají aspoň dva úseky, každý v jednom sloupci mřížky. Věta přes
    celou šířku je jeden úsek přes hranice sloupců, ta zůstane textem. Měření: bezpatkový laboratorní list na zažloutlém
    papíře měl záhlaví a první řádek jako slova po odstavcích (buňky 14/85)."""
    ys, xs = grid["ys"], grid["xs"]
    if not lines or len(xs) < 3:
        return [], []
    hgt = median(w.y1 - w.y0 for ln in lines for w in ln) or 1.0
    inner = xs[1:-1]

    def fits(ln: list) -> bool:
        if min(w.x0 for w in ln) < xs[0] - hgt or max(w.x1 for w in ln) > xs[-1] + hgt:
            return False
        sg = segments(ln)
        cols = set()
        for part in sg:
            a, b = min(w.x0 for w in part), max(w.x1 for w in part)
            if any(a < x < b for x in inner):
                return False
            cols.add(sum(1 for x in inner if (a + b) / 2 >= x))
        return len(sg) >= 2 and len(cols) >= 2

    order = sorted(range(len(lines)), key=lambda k: min(w.y0 for w in lines[k]))
    above, edge = [], ys[0]
    for k in reversed([k for k in order if max(w.y1 for w in lines[k]) <= ys[0] + 0.3 * hgt]):
        if edge - max(w.y1 for w in lines[k]) > 2.0 * hgt or not fits(lines[k]):
            break
        above.append(k)
        edge = min(w.y0 for w in lines[k])
    below, edge = [], ys[-1]
    for k in [k for k in order if min(w.y0 for w in lines[k]) >= ys[-1] - 0.3 * hgt]:
        if min(w.y0 for w in lines[k]) - edge > 2.0 * hgt or not fits(lines[k]):
            break
        below.append(k)
        edge = max(w.y1 for w in lines[k])
    return above[::-1], below


def form_tables(lines: list[list], wide: float = 1.6, skip: set[int] | None = None) -> list[tuple[int, int, list[float]]]:
    """Formulář nebo tabulka bez linek (výplatní páska, výpis, faktura): aspoň 3 po sobě jdoucí řádky z krátkých úseků
    oddělených širokou mezerou – 3 a víc úseků, nebo 2 s číslem a mezerou přes 3 výšky písma. Sloupce = svislé pruhy,
    do kterých nezasahuje skoro nic (pár řádků s přesahujícím popiskem smí). Souvislý text (víc než 4 slova na úsek
    v průměru) formulář není. Postup převzatý z OCR-boy (`core/layout.py` → unruled_tables), skutečné výplatní pásky:
    dvojice popisek → hodnota ve Wordu 23 z 37 → viz docs/SYNC_OCR.md. Oddíly oddělené větší mezerou (přes 0,8 výšky
    písma) jsou samostatné tabulky se společnou skupinou. Vrací [(první řádek, poslední, hranice x, skupina)]."""
    if len(lines) < 3:
        return []
    hgt = median(w.y1 - w.y0 for ln in lines for w in ln) or 1.0
    segs = [segments(ln, wide) for ln in lines]

    def cand(k: int) -> bool:
        sg = segs[k]
        if skip and k in skip:
            return False
        if sum(len(s) for s in sg) / len(sg) > 4.0:
            return False
        if len(sg) >= 3:
            return True
        return len(sg) == 2 and any(ch.isdigit() for w in lines[k] for ch in w.text) and sg[1][0].x0 - sg[0][-1].x1 > 3 * hgt

    def near(k: int) -> bool:
        return min(w.y0 for w in lines[k]) - max(w.y1 for w in lines[k - 1]) < 2.5 * hgt

    out, i, n = [], 0, len(lines)
    while i < n:
        j = i
        while j < n and (j == i or near(j)) and cand(j):
            j += 1
        if j - i >= 3:
            bounds0 = _free_columns(lines[i:j], hgt)

            def fits(k: int) -> bool:                              # sousední řádek téže tabulky: slovo v každém sloupci, nic přes hranice
                edges = [-1e9] + bounds0 + [1e9]
                full = all(any(edges[c] < (w.x0 + w.x1) / 2 < edges[c + 1] for w in lines[k]) for c in range(len(edges) - 1))
                return full and sum(len(s) for s in segs[k]) / len(segs[k]) <= 6.0 and \
                    not any(w.x0 < b < w.x1 for w in lines[k] for b in bounds0)
            while bounds0 and i > 0 and near(i) and fits(i - 1) and not (skip and i - 1 in skip) \
                    and not any(i - 1 <= b for _a, b, _bd, _g in out):
                i -= 1                                             # potvrzení: „Jméno: Marie“ nemá číslo, ale patří k tabulce
            while bounds0 and j < n and near(j) and fits(j) and not (skip and j in skip):
                j += 1
            group = len(out)
            gaps = [min(w.y0 for w in lines[k]) - max(w.y1 for w in lines[k - 1]) for k in range(i + 1, j)]
            pos = sorted(g for g in gaps if g > 0)
            split_at = max(0.8 * hgt, 1.8 * pos[len(pos) // 2]) if pos else 0.8 * hgt   # řídká tabulka se nedělí
            parts, a = [], i                                       # oddíly formuláře (rámečky výplatní pásky) mají
            for k in range(i + 1, j + 1):                          # mezi sebou větší mezeru a každý jiné sloupce
                if k == j or min(w.y0 for w in lines[k]) - max(w.y1 for w in lines[k - 1]) > split_at:
                    parts.append((a, k))
                    a = k
            for a, b in parts:
                bounds = _free_columns(lines[a:b], hgt) if b - a >= 2 else []
                if bounds:
                    out.append((a, b - 1, bounds, group))
            i = j
        else:
            i += 1
    return out


def _free_columns(rows: list[list], hgt: float) -> list[float]:
    """Středy svislých pruhů širokých aspoň 0,9 výšky písma, do kterých zasahuje méně než šestina řádků.
    Počítá se přesně z okrajů slov, ne po dílcích: mezera 13 bodů mezi hodnotou a dalším popiskem se po dílcích
    po 3 bodech zmenšila pod mez a sloupec zmizel."""
    spans = []                                                     # sjednocené úseky slov každého řádku
    for r in rows:
        cur = None
        for w in sorted(r, key=lambda w: w.x0):
            if cur and w.x0 <= cur[1]:
                cur[1] = max(cur[1], w.x1)
            else:
                if cur:
                    spans.append(tuple(cur))
                cur = [w.x0, w.x1]
        if cur:
            spans.append(tuple(cur))
    ev = sorted([(a, 1) for a, _b in spans] + [(b, -1) for _a, b in spans])
    need = max(1, len(rows) // 6)
    x_start = ev[0][0]
    x_end = max(b for _a, b in spans)
    out, cover, start = [], 0, None
    for x, d in ev:
        before = cover
        cover += d
        if before >= need > cover and x < x_end:                  # pruh se vyprázdnil
            start = x
        elif before < need <= cover and start is not None:         # pruh skončil
            if x - start >= 0.9 * hgt and start > x_start:
                out.append((start + x) / 2)
            start = None
    return out


def loose_tables_in(lines: list[list], chunk: list[int]) -> list[tuple[int, int, list[float]]]:
    """loose_tables zvlášť v každém úseku mezi formuláři (chunk[k] = úsek řádku k): řádky nad a pod formulářem
    netvoří jednu tabulku (výplatní páska: „Pojistné zaměstnav…“ se slepilo s patičkou o 200 bodů níž)."""
    out, a = [], 0
    for k in range(1, len(lines) + 1):
        if k == len(lines) or chunk[k] != chunk[a]:
            out += [(x + a, y + a, b) for x, y, b in loose_tables(lines[a:k])]
            a = k
    return out


def _grid_cells(words: list, ys: list[float], xs: list[float]) -> list[list[str]]:
    rows = [[[] for _ in range(len(xs) - 1)] for _ in range(len(ys) - 1)]
    for w in words:
        cx, cy = (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2
        r = next((i for i in range(len(ys) - 1) if ys[i] <= cy < ys[i + 1]), None)
        c = next((i for i in range(len(xs) - 1) if xs[i] <= cx < xs[i + 1]), None)
        if r is not None and c is not None:
            rows[r][c].append(w)
    return [[" ".join(_join(ln) for ln in lines_of(cell)) for cell in row] for row in rows]


def _split_row(line: list, bounds: list[float]) -> list[str]:
    cells = [[] for _ in range(len(bounds) + 1)]
    for w in line:
        cells[sum(1 for b in bounds if (w.x0 + w.x1) / 2 > b)].append(w)
    return [_join(c) for c in cells]


def blocks(res) -> list[tuple]:
    """Stránka v pořadí čtení: [("text", řádek textu) | ("tabulka", [[buňky]], linkovaná?)], razítka nakonec."""
    main = [w for w in res.words if w.kind == "text"]
    items: list[tuple[float, tuple]] = []
    used: set[int] = set()
    grids = []
    for t in res.tables:                                           # linkované tabulky
        ys, xs = t["ys"], t["xs"]
        inside = [w for w in main if xs[0] <= (w.x0 + w.x1) / 2 <= xs[-1] and ys[0] <= (w.y0 + w.y1) / 2 <= ys[-1]]
        for w in inside:
            w.flags.add("tabulka")
            used.add(id(w))
        grids.append((t, _grid_cells(inside, ys, xs)))
    lines = lines_of([w for w in main if id(w) not in used])
    faded: set[int] = set()
    for t, rows in grids:                                          # řádky s vybledlými linkami nad a pod mřížkou
        above, below = faded_rows([ln for k, ln in enumerate(lines) if k not in faded], t)
        rest = [k for k in range(len(lines)) if k not in faded]
        above, below = [rest[k] for k in above], [rest[k] for k in below]
        for k in above + below:
            for w in lines[k]:
                w.flags.add("tabulka")
        cut = t["xs"][1:-1]
        rows = [_split_row(lines[k], cut) for k in above] + rows + [_split_row(lines[k], cut) for k in below]
        y = min([t["ys"][0]] + [min(w.y0 for w in lines[k]) for k in above])
        items.append((y, ("tabulka", rows, True)))
        faded.update(above + below)
    lines = [ln for k, ln in enumerate(lines) if k not in faded]
    taken: set[int] = set()
    for a, b, bounds, _g in form_tables(lines, skip=near_grids(lines, res.tables)):   # formuláře dřív než sloupce textu
        for r in lines[a:b + 1]:
            for w in r:
                w.flags.add("tabulka")
        items.append((min(w.y0 for w in lines[a]), ("tabulka", [_split_row(r, bounds) for r in lines[a:b + 1]], False)))
        taken.update(range(a, b + 1))
    chunk = [sum(1 for t in taken if t < k and t + 1 not in taken) for k in range(len(lines))]
    chunk = [c for k, c in enumerate(chunk) if k not in taken]
    lines = [ln for k, ln in enumerate(lines) if k not in taken]
    gap = column_gap(lines)
    if gap is None:
        loose = loose_tables_in(lines, chunk)
        skip = {}
        for a, b, bounds in loose:
            for k in range(a, b + 1):
                skip[k] = (a, bounds)
        for k, ln in enumerate(lines):
            y = min(w.y0 for w in ln)
            if k in skip:
                a, bounds = skip[k]
                if k == a:
                    end = max(i for i in skip if skip[i][0] == a)
                    for r in lines[a:end + 1]:
                        for w in r:
                            w.flags.add("tabulka")
                    items.append((y, ("tabulka", [_split_row(r, bounds) for r in lines[a:end + 1]], False)))
            else:
                items.append((y, ("text", _join(ln))))
    else:                                                          # dva sloupce textu: levý, pak pravý
        left, right, start = [], [], None

        def flush():
            nonlocal left, right, start
            for part in (left, right):
                for i, ln in enumerate(part):
                    items.append((start + len(items) * 1e-6, ("text", _join(ln))))
            left, right, start = [], [], None

        for ln in lines:
            y = min(w.y0 for w in ln)
            if _crosses(ln, gap):
                flush()
                items.append((y, ("text", _join(ln))))
                continue
            start = y if start is None else start
            a, b = [w for w in ln if w.x1 < gap], [w for w in ln if w.x0 > gap]
            if a:
                left.append(a)
            if b:
                right.append(b)
        flush()
    items.sort(key=lambda it: it[0])
    out = [it[1] for it in items]
    stamps = [w for w in res.words if w.kind == "razítko"]
    if stamps:
        out.append(("text", "[razítko] " + " ".join(_join(ln) for ln in lines_of(stamps))))
    return out


def page_text(res) -> str:
    out = []
    for b in blocks(res):
        if b[0] == "text":
            out.append(b[1])
        else:
            out.extend("\t".join(row) for row in b[1])
    return "\n".join(out)


def page_tables(res) -> list[list[list[str]]]:
    return [b[1] for b in blocks(res) if b[0] == "tabulka"]
