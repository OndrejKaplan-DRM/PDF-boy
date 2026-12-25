"""Úpravy osnovy: přidat, přejmenovat, přesunout, smazat a nově zamířit záložku (D-104).

Upravuje se seznam, který je vidět v panelu (`outline.shown`), a `k` je vždycky pořadí záložky v něm. Výsledek se uloží do
`VDoc.marks` a od té chvíle platí místo záložek ze souborů. Každá úprava je krok zpět jako každý jiný. Záložka, která v souboru
už byla, si nechá svůj objekt, a s ním barvu, tučné písmo i cíl uložený jménem."""
from __future__ import annotations

import pymupdf

from . import outline, snap
from .outline import Mark

LONGEST = 200                                                      # znaků v názvu; delší odstavec omylem označený jako nadpis se zkrátí


class Edit:
    """Krok historie: osnova před úpravou a po ní."""

    def __init__(self, label: str, before: tuple | None, after: tuple):
        self.label, self.before, self.after, self.uid = label, before, after, next(snap._uid)

    def apply(self, vdoc) -> None:
        vdoc.marks = self.after

    def revert(self, vdoc) -> None:
        vdoc.marks = self.before


def _put(vdoc, label: str, marks: list[Mark]) -> None:
    known = frozenset(p.src for p in vdoc.pages) | (vdoc.marks[1] if vdoc.marks else frozenset())
    edit = Edit(label, vdoc.marks, (tuple(marks), known))
    edit.apply(vdoc)
    vdoc.push_edit(edit)


def _now(vdoc) -> list[Mark]:
    return [m for m, _row in outline.shown(vdoc)]


def _end(marks: list[Mark], k: int) -> int:
    """Kde končí to, co je pod záložkou `k`."""
    return next((j for j in range(k + 1, len(marks)) if marks[j].level <= marks[k].level), len(marks))


def neat(title: str) -> str:
    """Název na jeden řádek; příliš dlouhý se zkrátí na celé slovo."""
    title = " ".join(title.split())
    return title if len(title) <= LONGEST else title[:LONGEST].rsplit(" ", 1)[0] + "…"


def _spot(vdoc, row: int, point) -> tuple[tuple[int, int], tuple[float, float]]:
    """(strana, místo na ní) pro cíl záložky: levý okraj strany, jak je teď vidět, ve výšce bodu `point` (neotočené souřadnice)."""
    view = vdoc.to_view(row)
    y = max(0.0, (pymupdf.Point(point) * view).y)
    p = pymupdf.Point(0, y) * ~view * vdoc.load(row).rotation_matrix
    return tuple(vdoc.pages[row][:2]), (round(p.x, 1), round(p.y, 1))


def height(vdoc, m: Mark, row: int) -> float:
    """Jak daleko od horního okraje strany, jak je teď vidět, záložka vede (0 = nahoře, 1 = dole)."""
    if m.at is None or row < 0:
        return 0.0
    p = pymupdf.Point(m.at) * ~vdoc.load(row).rotation_matrix * vdoc.to_view(row)
    return min(max(p.y / (vdoc.page_size(row)[1] or 1), 0.0), 1.0)


# ---------- úpravy ----------
def add(vdoc, title: str, row: int, point, under: int = -1) -> int:
    """Nová záložka na místo `point` strany `row`: zařadí se za tu, která vede nejblíž před něj, na stejnou úroveň. S `under` přibude
    mezi podřízené dané záložky. Vrací její pořadí."""
    page, spot = _spot(vdoc, row, point)
    new, listed = Mark(1, neat(title) or f"Strana {row + 1}", page, spot), outline.shown(vdoc)
    marks, here = [m for m, _r in listed], (row, height(vdoc, new, row))
    way = [(r, height(vdoc, m, r) if r == row else 0.0) for m, r in listed]
    kids = marks[under].level + 1 if under >= 0 else 0
    rows = range(under + 1, _end(marks, under) if kids else len(marks))
    last = max((k for k in rows if (0, 0.0) <= way[k] <= here and (not kids or marks[k].level == kids)),
               key=lambda k: (way[k], k), default=under)
    at = _end(marks, last) if kids and last > under else last + 1
    level = kids or max(marks[last].level if last >= 0 else 1, marks[at].level if at < len(marks) else 1)      # druhé: pod předchozí už něco je
    marks.insert(at, new._replace(level=level))
    _put(vdoc, "Nová záložka", marks)
    return at


def rename(vdoc, k: int, title: str) -> bool:
    marks, title = _now(vdoc), neat(title)
    if not title or marks[k].title == title:
        return False
    marks[k] = marks[k]._replace(title=title)
    _put(vdoc, "Přejmenování záložky", marks)
    return True


def aim(vdoc, k: int, row: int, point) -> None:
    """Záložka povede na jiné místo."""
    marks, (page, at) = _now(vdoc), _spot(vdoc, row, point)
    marks[k] = marks[k]._replace(page=page, at=at, web=None, moved=True)
    _put(vdoc, "Nový cíl záložky", marks)


def remove(vdoc, k: int) -> int:
    """Smaže záložku i s tím, co je pod ní. Vrací, kolik jich zmizelo."""
    marks = _now(vdoc)
    n = _end(marks, k) - k
    del marks[k:k + n]
    _put(vdoc, "Smazání záložky" if n == 1 else "Smazání záložek", marks)
    return n


def move(vdoc, k: int, at: int, level: int) -> int:
    """Přesune záložku i s tím, co je pod ní, před pořadí `at` na úroveň `level`. Vrací nové pořadí; −1 = nejde to nebo by se nic nezměnilo."""
    marks = _now(vdoc)
    end, deeper = _end(marks, k), level - marks[k].level
    if k < at < end or k <= at <= end and not deeper:
        return -1
    block = [m._replace(level=m.level + deeper) for m in marks[k:end]]
    del marks[k:end]
    at -= end - k if at >= end else 0
    if not 1 <= level <= (marks[at - 1].level + 1 if at else 1) or at < len(marks) and marks[at].level > level:
        return -1                                                  # úroveň by nenavazovala, nebo by si záložka vzala cizí podřízené
    marks[at:at] = block
    _put(vdoc, "Přesun záložky", marks)
    return at


def beside(vdoc, k: int, where: str) -> tuple[int, int]:
    """(pořadí, úroveň) pro `move`, když má záložka přijít nad záložku `k` („over“), za ni i s tím, co je pod ní („under“), pod ni na
    začátek („first“) nebo na konec („into“). Mimo záložky (k = −1) přijde na konec osnovy."""
    marks = _now(vdoc)
    if k < 0:
        return len(marks), 1
    return (k if where == "over" else k + 1 if where == "first" else _end(marks, k)), marks[k].level + (where in ("first", "into"))


def step(vdoc, k: int, way: str) -> int:
    """Posune záložku o krok: „up“ a „down“ mezi sousedy, „in“ pod předchozí, „out“ o úroveň výš. Vrací nové pořadí, nebo −1."""
    marks = _now(vdoc)
    level, end = marks[k].level, _end(marks, k)
    before = next((j for j in range(k - 1, -1, -1) if marks[j].level <= level), -1)
    if way == "out":                                               # hned za dosavadní nadřazenou
        above = next((j for j in range(k - 1, -1, -1) if marks[j].level < level), -1)
        return move(vdoc, k, _end(marks, above), level - 1) if above >= 0 else -1
    if way == "down":
        return move(vdoc, k, _end(marks, end), level) if end < len(marks) and marks[end].level == level else -1
    if before < 0 or marks[before].level < level:                  # žádný předchozí soused
        return -1
    return move(vdoc, k, before, level) if way == "up" else move(vdoc, k, k, level + 1)


# ---------- záchrana po pádu ----------
def packed(marks: tuple | None) -> list | None:
    return None if marks is None else [marks[0], sorted(marks[1])]


def unpacked(saved: list | None) -> tuple | None:
    """Osnova z otisku; JSON místo n-tic vrací seznamy."""
    if saved is None:
        return None
    return tuple(Mark(*(tuple(v) if isinstance(v, list) else v for v in m)) for m in saved[0]), frozenset(saved[1])
