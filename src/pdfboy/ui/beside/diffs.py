"""Rozdíly textu dvou dokumentů v okně: slova stran se čtou mezi událostmi okna, pak se porovnají, vyznačí a vypíší do seznamu.

Které z obou je starší, program neví, proto se mluví o tom, co je vlevo a co vpravo."""
from __future__ import annotations

import time

import pymupdf
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QToolButton, QVBoxLayout, QWidget

from ...core import textdiff, textfix
from .. import glyphs, theme
from ..ops import plural

SLICE = 0.012            # kolik sekund smí čtení textu vzít najednou, aby okno zůstalo živé
SHOWN = 2000             # víc řádků seznam neukazuje (dva úplně jiné dokumenty)
ALIKE = 0.1              # menší díl společných slov = nejsou to dvě verze téhož
SOFT, STRONG = 75, 150   # průhlednost podbarvení: běžný a právě vybraný rozdíl
KINDS = {"vypuštěno": ("jen vlevo", "only_left"), "přidáno": ("jen vpravo", "only_right"), "změněno": ("jinak", "differs"),
         "přesunuto": ("jinde", "moved")}


def _tint(kind: str, alpha: int = 255) -> QColor:
    col = QColor(theme.c[KINDS[kind][1]])
    col.setAlpha(alpha)
    return col


def _short(text: str, room: int) -> str:
    return text if len(text) <= room else f"{text[:room * 2 // 3].rstrip()} … {text[-room // 4:].lstrip()}"


def _count(n: int, one: str, few: str, many: str) -> str:
    return f"{n} {one if n == 1 else few if 2 <= n <= 4 else many}"


class Differences(QWidget):
    ready = Signal()             # je porovnáno (nebo se ukázalo, že porovnat nejde)
    chosen = Signal(int)         # vybraný rozdíl

    def __init__(self, look, copied):
        super().__init__()
        self.changes: list[textdiff.Change] = []
        self.align = textdiff.Aligned()
        self.now = -1                                              # vybraný rozdíl
        self.message = ""
        self._copied = copied
        self._docs: tuple = ()
        self._revs: tuple = ()
        self._sides: tuple = ()
        self._todo: list[tuple[int, int]] = []
        self._pages = 1
        self._words: dict = {}                                     # (dokument, verze, strana, otočení) → slova; po úpravě se čte jen znovu změněné
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._tick)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.b_prev = self._button("", "Předchozí rozdíl (Alt+↑)", lambda: self.step(-1), "up")
        self.b_next = self._button("", "Další rozdíl (Alt+↓)", lambda: self.step(1), "down")
        self.b_copy = self._button("Kopírovat seznam", "Seznam rozdílů do schránky; vložit jde i do Excelu", self.copy_list)
        self.b_look = self._button("Porovnat vzhled…", "Porovná strany i podle vzhledu: obrázky, podpisy, čáry a skeny", look)
        self.list = QListWidget()
        self.list.setObjectName("rozdily")
        self.list.setUniformItemSizes(True)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)      # celý text je v nápovědě řádku
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.currentRowChanged.connect(self._picked)
        self.list.itemClicked.connect(lambda _it: self._picked(self.list.currentRow()))
        top = QWidget()
        top.setObjectName("vedle_pata")
        row = QHBoxLayout(top)
        row.setContentsMargins(10, 3, 6, 3)
        row.setSpacing(4)
        row.addWidget(self.label, 1)
        for b in (self.b_prev, self.b_next, self.b_copy, self.b_look):
            row.addWidget(b)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(top)
        lay.addWidget(self.list, 1)

    def _button(self, text: str, tip: str, fn, icon: str = "") -> QToolButton:
        b = QToolButton()
        if icon:
            b.setIcon(glyphs.icon(icon))
            b.setIconSize(QSize(16, 16))
        b.setText(text)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _c=False: fn())
        return b

    # ---------- čtení a porovnání ----------
    def start(self, left, right):
        """Porovná dokumenty (VDoc) ve stavu, v jakém jsou teď, i s neuloženými úpravami."""
        self.stop()
        self._docs, self._revs = (left, right), (left.rev, right.rev)
        self._sides = (textdiff.Side(), textdiff.Side())
        self._todo = [(k, i) for k, vd in enumerate(self._docs) for i in range(vd.page_count)][::-1]
        self._pages = max(1, len(self._todo))
        self._say("Čtu text obou dokumentů…")
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self._docs, self._sides, self._todo = (), (), []
        self.changes, self.align, self.now = [], textdiff.Aligned(), -1
        self._fill()

    def forget(self):
        """Některý dokument se zavírá: zapomenout i jeho slova."""
        self.stop()
        self._words.clear()

    def busy(self) -> bool:
        return self._timer.isActive()

    def _read(self, vdoc, i: int) -> list:
        """Slova strany v souřadnicích, jak je strana vidět."""
        ref = vdoc.pages[i]
        src = vdoc.sources[ref.src]
        key = (id(src.doc), src.ver, ref.index, vdoc.turn(i))
        got = self._words.get(key)
        if got is None:
            m = vdoc.to_view(i)
            try:
                got = textfix.words(vdoc.load(i), sort=False)
            except Exception:                                      # vadná strana nesmí zastavit porovnání ostatních
                got = []
            if vdoc.turn(i):
                got = [(*(pymupdf.Rect(w[:4]) * m).normalize(), *w[4:]) for w in got]
            self._words[key] = got
        return got

    def _tick(self):
        if self._revs != tuple(vd.rev for vd in self._docs):       # úprava uprostřed čtení: třeba už některá strana není
            self.start(*self._docs)
            return
        end = time.perf_counter() + SLICE
        while self._todo:
            k, i = self._todo.pop()
            self._sides[k].add(self._read(self._docs[k], i), self._docs[k].page_size(i)[1])
            if time.perf_counter() > end:
                self._say(f"Čtu text obou dokumentů… {100 - 100 * len(self._todo) // self._pages} %")
                return
        self._timer.stop()
        old, new = (side.finish() for side in self._sides)
        result = textdiff.compare(old, new)
        self.changes = result.changes
        if result.common >= ALIKE:
            self.align = textdiff.Aligned(result.pairs, old.heights, new.heights)
        self._fill()
        self._say(self._summary(result, *([sum(not p for p in side.pages) for side in (old, new)]), not old.empty(), not new.empty()))
        self._sides = ()
        self.ready.emit()

    def _summary(self, result, blank_left: int, blank_right: int, text_left: bool, text_right: bool) -> str:
        if not text_left or not text_right:
            where = "V žádném z dokumentů" if not text_left and not text_right else "Vlevo" if not text_left else "Vpravo"
            return (f"{where} není text, nejspíš je to sken. Napřed ho přečti (Nástroje → Přečíst sken), nebo porovnej vzhled stran.")
        if not self.changes:
            text = "Text obou dokumentů je stejný. Obrázky, podpisy a čáry porovnané nejsou, na ty je „Porovnat vzhled“."
        else:
            n = {k: sum(c.kind == k for c in self.changes) for k in KINDS}
            text = f"{_count(len(self.changes), 'rozdíl', 'rozdíly', 'rozdílů')}: " + ", ".join(
                f"{KINDS[k][0]} {n[k]}" for k in KINDS if n[k]) + "."
            if result.common < ALIKE:
                text += f" Společných je jen {100 * result.common:.0f} % slov, nejspíš to nejsou dvě verze téhož dokumentu."
        if blank_left or blank_right:
            text += f" Strany bez textu (skeny): vlevo {blank_left}, vpravo {blank_right}; ty porovnané nejsou."
        return text

    def _say(self, text: str):
        self.message = text
        self.label.setText(text)

    # ---------- seznam ----------
    def _fill(self):
        self.list.blockSignals(True)
        self.list.clear()
        icons = {}
        for kind in KINDS:
            pm = QPixmap(10, 10)
            pm.fill(_tint(kind))
            icons[kind] = QIcon(pm)
            icons[kind].addPixmap(pm, QIcon.Mode.Selected)
        for ch in self.changes[:SHOWN]:
            it = QListWidgetItem(icons[ch.kind], self.line(ch))
            texts = (ch.old_text, ch.new_text) if ch.kind == "změněno" else (ch.old_text or ch.new_text,)
            it.setToolTip("\n→\n".join(_short(t, 900) for t in texts))
            self.list.addItem(it)
        if len(self.changes) > SHOWN:
            self.list.addItem(f"… a ještě {plural(len(self.changes) - SHOWN, 'rozdíl', 'rozdíly', 'rozdílů')} (všechny jsou v „Kopírovat seznam“)")
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)
        for b in (self.b_prev, self.b_next, self.b_copy):
            b.setEnabled(bool(self.changes))

    @staticmethod
    def pages(ch) -> tuple[int, int]:
        """Strany (od 1), na kterých rozdíl začíná vlevo a vpravo."""
        return tuple((spots[0][0] if spots else at[0]) + 1 for spots, at in ((ch.old, ch.at[0]), (ch.new, ch.at[1])))

    def line(self, ch) -> str:
        a, b = self.pages(ch)
        where = "záhlaví, zápatí" if ch.running else f"s. {a}" if a == b else f"s. {a} | {b}"
        what = f"„{_short(ch.old_text, 60)}“ → „{_short(ch.new_text, 60)}“" if ch.kind == "změněno" else \
            f"„{_short(ch.old_text or ch.new_text, 120)}“"
        return f"{where}   {KINDS[ch.kind][0]}: {what}"

    def copy_list(self):
        rows = ["strana vlevo\tstrana vpravo\trozdíl\ttext vlevo\ttext vpravo"]
        for ch in self.changes:
            a, b = self.pages(ch)
            texts = "\t".join(self._leaving(*side) for side in zip(self._docs, (ch.old, ch.new), (ch.old_text, ch.new_text)))
            rows.append(f"{a}\t{b}\t{KINDS[ch.kind][0]}{' (záhlaví nebo zápatí)' if ch.running else ''}\t{texts}")
        QGuiApplication.clipboard().setText("\n".join(rows))
        self._copied(f"Seznam rozdílů je ve schránce ({len(self.changes)}).")

    @staticmethod
    def _leaving(vdoc, spots: list, text: str) -> str:
        """Text rozdílu do schránky; co čeká na začernění, nejde z programu ven čitelné ani v seznamu (D-119)."""
        if not vdoc.redact_pending:
            return text
        from ...core import leftover
        dark = any((r * vdoc.to_view(i)).normalize().intersects(box) for i, box in spots for r in leftover.waiting(vdoc, i))
        return "█████" if dark else text

    def _picked(self, row: int):
        if 0 <= row < len(self.changes):
            self.now = row
            self.chosen.emit(row)

    def step(self, n: int, start: int | None = None):
        """Další (n = 1) nebo předchozí (−1) rozdíl; z posledního zpátky na první. start = odkud, když ještě žádný vybraný není."""
        if not self.changes:
            return
        k = (self.now + n if self.now >= 0 or start is None else start) % len(self.changes)
        if k < min(SHOWN, len(self.changes)):
            self.list.setCurrentRow(k)
        if self.now != k:
            self.now = k
            self.chosen.emit(k)

    # ---------- vyznačení na stranách ----------
    def marks(self) -> tuple[dict, dict]:
        """Barevná místa vlevo a vpravo po stranách. Kde text není, je u okraje strany čárka na místě, kam by patřil."""
        out: tuple[dict, dict] = ({}, {})
        for k, ch in enumerate(self.changes):
            soft = _tint(ch.kind, STRONG if k == self.now else SOFT)
            for side, spots in enumerate((ch.old, ch.new)):
                for page, box in spots:
                    out[side].setdefault(page, []).append((box, soft))
                if not spots:
                    page, y = ch.at[side]
                    out[side].setdefault(page, []).append(((0, y - 1, 16 if k != self.now else 30, y + 1), _tint(ch.kind)))
        return out
