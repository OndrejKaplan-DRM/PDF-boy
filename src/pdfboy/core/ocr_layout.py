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
    for t in res.tables:                                           # linkované tabulky
        ys, xs = t["ys"], t["xs"]
        inside = [w for w in main if xs[0] <= (w.x0 + w.x1) / 2 <= xs[-1] and ys[0] <= (w.y0 + w.y1) / 2 <= ys[-1]]
        for w in inside:
            w.flags.add("tabulka")
            used.add(id(w))
        items.append((ys[0], ("tabulka", _grid_cells(inside, ys, xs), True)))
    lines = lines_of([w for w in main if id(w) not in used])
    gap = column_gap(lines)
    if gap is None:
        loose = loose_tables(lines)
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
