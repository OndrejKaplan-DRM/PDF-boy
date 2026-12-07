"""Rozsahy stránek zapsané člověkem: „1-3, 5, 8-“ (čísla od 1) → seznam indexů od 0."""
from __future__ import annotations


def parse(text: str, count: int) -> list[int]:
    """Vrátí indexy stránek v pořadí, jak jsou zapsané. Podporuje „8-“, „-3“, „5-2“ (pozpátku),
    „vše“, „liché“, „sudé“, „poslední“."""
    text = (text or "").strip().lower()
    if not text or text in ("vše", "vse", "all", "*"):
        return list(range(count))
    out: list[int] = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if part in ("liché", "liche", "odd"):
            out += list(range(0, count, 2))
        elif part in ("sudé", "sude", "even"):
            out += list(range(1, count, 2))
        elif part in ("poslední", "posledni", "last"):
            out.append(count - 1)
        elif "-" in part:
            a, b = part.split("-", 1)
            lo = int(a) if a.strip() else 1
            hi = int(b) if b.strip() else count
            if not (1 <= lo <= count and 1 <= hi <= count):
                raise ValueError(f"Rozsah „{part}“ je mimo 1–{count}.")
            step = 1 if hi >= lo else -1
            out += [n - 1 for n in range(lo, hi + step, step)]
        else:
            n = int(part)
            if not 1 <= n <= count:
                raise ValueError(f"Stránka {n} je mimo 1–{count}.")
            out.append(n - 1)
    return out


def fmt(indices: list[int]) -> str:
    """Seznam indexů → čitelný zápis „1-3, 5“."""
    if not indices:
        return ""
    parts, start, prev = [], indices[0], indices[0]
    for i in indices[1:] + [None]:
        if i is not None and i == prev + 1:
            prev = i
            continue
        parts.append(f"{start + 1}" if start == prev else f"{start + 1}-{prev + 1}")
        if i is not None:
            start = prev = i
    return ", ".join(parts)
