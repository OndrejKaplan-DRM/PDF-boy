"""Oprava textu z PDF se špatnou mapou znaků. Starší česká PDF (PageMaker, QuarkXPress + Distiller) mají v písmu
tabulku ToUnicode sestavenou podle cizí kódové stránky: na obrazovce je „Myčka“, ale kopírováním, hledáním
i exportem vyjde „MyËka“ (bajty Windows-1250 vyložené jako MacRoman). Stejně to dopadne v Acrobatu i v prohlížeči.
Tady se takové písmo pozná podle statistiky znaků a text se převede zpět. Písmo se správnou mapou se nemění."""
from __future__ import annotations

import re

from . import flow, look  # noqa: F401 – look při načtení opraví v PyMuPDF text strany s polem pro podpis

PAIRS = (("mac_roman", "cp1250"), ("cp1252", "cp1250"), ("latin-1", "iso8859-2"), ("mac_roman", "mac_latin2"))
CZ = set("áéíóúýěščřžůťďňÁÉÍÓÚÝĚŠČŘŽŮŤĎŇ")
STRONG = set("ěčřůťďňĚČŘŮŤĎŇ")              # ve špatně vyloženém textu se neobjeví v žádné z variant
MARKS = set("•°„“”‚‘’–—…§©®×÷±µ€«»‰™ ·")
SAMPLE_PAGES = 8


def convert(s: str, a: str, b: str) -> str:
    """Převede text vyložený kódováním a zpět na bajty a přečte je kódováním b; co převést nejde, nechá."""
    try:
        return s.encode(a).decode(b)
    except UnicodeError:
        out = []
        for ch in s:
            try:
                out.append(ch.encode(a).decode(b))
            except UnicodeError:
                out.append(ch)
        return "".join(out)


def detect(sample: str) -> tuple[str, str] | None:
    """(z, do) kódování, kterým se vzorek opraví na češtinu, nebo None, když je v pořádku či to není poznat."""
    hi = [c for c in sample if ord(c) > 127]
    if len(hi) < 6 or sum(c in STRONG for c in hi) > 0.05 * len(hi):
        return None
    best, best_score = None, 0.0
    for a, b in PAIRS:
        fixed = convert(sample, a, b)
        hi2 = [c for c in fixed if ord(c) > 127]
        good = sum(c in CZ for c in hi2)
        junk = len(hi2) - good - sum(c in MARKS for c in hi2)
        words = fixed.split()
        odd = sum(1 for w in words if any(x.islower() and y.isupper() for x, y in zip(w, w[1:])))
        if (good >= 0.75 * len(hi) and sum(c in STRONG for c in hi2) >= 0.2 * len(hi2) and junk <= 0.03 * len(hi2)
                and odd <= 0.03 * len(words) and good - 3 * junk > best_score):
            best, best_score = (a, b), good - 3 * junk
    return best


class Fixer:
    """Pro jeden dokument: které písmo má špatnou mapu znaků a čím ji opravit."""

    def __init__(self, doc):
        self.fonts: dict[str, tuple | None] = {}
        samples: dict[str, list] = {}
        n = doc.page_count
        picks = sorted(set(list(range(min(n, SAMPLE_PAGES // 2))) + [n * k // (SAMPLE_PAGES // 2 + 1) for k in range(1, SAMPLE_PAGES // 2 + 1)]))
        for i in picks:
            if 0 <= i < n:
                self._collect(doc[i], samples)
        for font, parts in samples.items():
            self.fonts[font] = detect(" ".join(parts))
        self.broken = any(self.fonts.values())
        pairs = {p for p in self.fonts.values() if p}
        plain = [f for f, p in self.fonts.items() if p is None and any(ord(c) > 127 for part in samples[f] for c in part)]
        self.uniform = pairs.pop() if len(pairs) == 1 and not plain else None   # celý dokument jedním převodem

    @staticmethod
    def _collect(page, samples: dict) -> list:
        spans = []
        try:
            blocks = page.get_text("dict")["blocks"]
        except Exception:
            return spans
        for block in blocks:
            for line in block.get("lines", ()):
                for sp in line.get("spans", ()):
                    samples.setdefault(sp["font"], []).append(sp["text"])
                    spans.append((sp["bbox"], sp["font"]))
        return spans

    def _pair_at(self, page):
        """Funkce (x, y) → převod pro písmo, které na tom místě stránky leží."""
        samples: dict[str, list] = {}
        spans = self._collect(page, samples)
        for font, parts in samples.items():                        # písmo, které ve vzorku nebylo
            if font not in self.fonts:
                self.fonts[font] = detect(" ".join(parts))
        flagged = [(bb, self.fonts[f]) for bb, f in spans if self.fonts.get(f)]

        def at(x, y):
            for (x0, y0, x1, y1), pair in flagged:
                if x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1:
                    return pair
            return None
        return at

    def words(self, page, **kw) -> list:
        ws = page.get_text("words", **kw)
        if not self.broken:
            return ws
        if self.uniform:
            return [(*w[:4], convert(w[4], *self.uniform), *w[5:]) for w in ws]
        at = self._pair_at(page)
        out = []
        for w in ws:
            pair = at((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
            out.append((*w[:4], convert(w[4], *pair), *w[5:]) if pair else w)
        return out

    def text(self, page) -> str:
        if not self.broken:
            return page.get_text("text")
        if self.uniform:
            return re.sub(r"\S+", lambda m: convert(m.group(), *self.uniform), page.get_text("text"))
        lines: dict[tuple, list] = {}
        for w in self.words(page):
            lines.setdefault((w[5], w[6]), []).append(w[4])
        return "\n".join(" ".join(ws) for ws in lines.values()) + "\n"


def fixer(doc) -> Fixer:
    fx = getattr(doc, "_pdfboy_textfix", None)
    if fx is None:
        fx = Fixer(doc)
        try:
            doc._pdfboy_textfix = fx
        except AttributeError:
            pass
    return fx


def words(page, **kw) -> list:
    """Jako page.get_text("words"), ale s opraveným textem a se slovy zapsanými dodatečně na jejich místě v řádku."""
    ws = fixer(page.parent).words(page, **kw)
    return ws if kw.get("sort") else flow.in_order(ws, page.rotation_matrix if page.rotation else None)


def text(page) -> str:
    """Jako page.get_text("text"), ale s opraveným textem."""
    return fixer(page.parent).text(page)


def broken(doc) -> bool:
    return fixer(doc).broken
