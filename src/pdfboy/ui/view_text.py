"""Text stránky v zobrazení: slova, odkazy a výběr textu (přimíchává se do PageView)."""
from __future__ import annotations

from collections import OrderedDict

import pymupdf

from ..core import flow, links, textfix


class TextMixin:
    """Používá stav PageView: vdoc, sel, _rects, current a signál selectionChanged."""

    def _init_text(self):
        self.sel = None                        # ((strana, slovo), (strana, slovo)) kotva a konec
        self._words: OrderedDict = OrderedDict()
        self._links: OrderedDict = OrderedDict()
        self.spot_addresses = True             # adresa napsaná v textu funguje jako odkaz (nastavení links.text)
        self.show_links = False                # orámovat odkazy (nástroj Odkaz)

    def words(self, i: int) -> list:
        ref = self.vdoc.pages[i]
        src = self.vdoc.sources[ref.src]
        key = (id(src.doc), src.ver, ref.index)
        w = self._words.get(key)
        if w is None:
            try:
                w = textfix.words(self.vdoc.load(i), sort=False)   # i u PDF se špatnou mapou znaků vyjde čeština
            except Exception:
                w = []
            self._words[key] = w
            while len(self._words) > 40:
                self._words.popitem(last=False)
        return w

    def links(self, i: int) -> list[links.Link]:
        """Odkazy na straně a za nimi webové adresy a e-maily, které jsou jen napsané v textu."""
        ref = self.vdoc.pages[i]
        src = self.vdoc.sources[ref.src]
        key = (id(src.doc), src.ver, ref.index)
        ln = self._links.get(key)
        if ln is None:
            try:
                ln = links.on_page(self.vdoc, i)
                if self.spot_addresses:
                    ln += links.written(self.words(i), ln)
            except Exception:
                ln = []
            self._links[key] = ln
            while len(self._links) > 40:
                self._links.popitem(last=False)
        return ln

    def forget_text(self):
        self._words.clear()
        self._links.clear()

    def _word_at(self, i: int, pt: pymupdf.Point, nearest: bool = False) -> int:
        best, bestd = -1, 1e18
        side = nearest and self.vdoc.turn(i) in (90, 270)           # na otočené straně běží řádky v souřadnicích strany svisle
        for k, w in enumerate(self.words(i)):
            if w[0] <= pt.x <= w[2] and w[1] <= pt.y <= w[3]:
                return k
            if nearest:
                dy = max(w[1] - pt.y, 0, pt.y - w[3])
                dx = max(w[0] - pt.x, 0, pt.x - w[2])
                dist = dx * 4 + dy if side else dy * 4 + dx
                if dist < bestd:
                    best, bestd = k, dist
        return best if nearest else -1

    def _link_at(self, i: int, pt: pymupdf.Point):
        return next((ln for ln in reversed(self.links(i)) if pt in ln.rect), None)      # pozdější odkaz leží navrchu

    def sel_range(self):
        if not self.sel:
            return None
        a, b = sorted(self.sel)
        return a, b

    def sel_rects(self, i: int) -> list[pymupdf.Rect]:
        """Obdélníky výběru na stránce, slité po řádcích."""
        rng = self.sel_range()
        if not rng or not (rng[0][0] <= i <= rng[1][0]):
            return []
        words = self.words(i)
        lo = rng[0][1] if i == rng[0][0] else 0
        hi = rng[1][1] if i == rng[1][0] else len(words) - 1
        out: list[pymupdf.Rect] = []
        last = None
        for w in words[lo:hi + 1]:
            key = (w[5], w[6])
            if key == last:
                out[-1] |= pymupdf.Rect(w[:4])
            else:
                out.append(pymupdf.Rect(w[:4]))
                last = key
        return out

    def selected_text(self, lines: bool = True, out: bool = False) -> str:
        """Označený text; lines=False spojí řádky do odstavců (kopírování do Wordu a mailu). out=True je pro schránku: co čeká na
        začernění, nejde z programu ven čitelné ani tudy (D-119)."""
        rng = self.sel_range()
        if not rng:
            return ""
        parts = []
        if veil := out and self.vdoc.redact_pending:
            from ..core import leftover
        for i in range(rng[0][0], rng[1][0] + 1):
            words = self.words(i)
            if veil:
                words = leftover.veiled(self.vdoc, i, words)
            lo = rng[0][1] if i == rng[0][0] else 0
            hi = rng[1][1] if i == rng[1][0] else len(words) - 1
            chosen = words[lo:hi + 1]
            if not lines and self.vdoc.turn(i) == 0:
                parts.append(flow.paragraphs(chosen) + "\n")
                continue
            last = None
            line: list[str] = []
            for w in chosen:
                key = (w[5], w[6])
                if last is not None and key != last:
                    parts.append(" ".join(line) + ("\n\n" if key[0] != last[0] else "\n"))
                    line = []
                line.append(w[4])
                last = key
            if line:
                parts.append(" ".join(line) + "\n")
        return "".join(parts).strip()

    def select_all(self):
        if not self._rects:
            return
        last = len(self._rects) - 1
        if len(self._rects) > 300:                       # u dlouhých dokumentů jen aktuální stránka
            last = first = self.current
        else:
            first = 0
        n = len(self.words(last))
        if n or first != last:
            self.sel = ((first, 0), (last, max(0, n - 1)))
            self.selectionChanged.emit()
            self.viewport().update()

    def clear_selection(self):
        if self.sel:
            self.sel = None
            self.selectionChanged.emit()
            self.viewport().update()
