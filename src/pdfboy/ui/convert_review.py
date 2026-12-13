"""Kontrola nejistých míst v okně „Převod – pracovní kopie“ (Ondřej 2026-12-12: „není žádná možnost do toho zasáhnout…
uživatel si to odkliká, buď ty změny přijme, nepřijme, nebo si to opraví… měj tam několik různých barev jako značek“).

Každé nejisté místo je v textu vlastní úsek se značkou (convert_doc.MARK) a barvou stavu: žlutě ke kontrole, zeleně
potvrzeno, modře opraveno. Pruh kontroly ukazuje výřez originálu, co program přečetl, jiné čtení a důvod; místo jde
potvrdit, nahradit jiným čtením, nebo prostě přepsat (přepsané místo zmodrá samo). Stavy se přenášejí do Wordu a Excelu."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..core.conv_model import CONFIRMED, FIXED
from . import theme
from .convert_doc import MARK, UNSURE, state_color, state_of

CROP_W, CROP_H = 420, 64
NAMES = {UNSURE: "ke kontrole", CONFIRMED: "potvrzeno", FIXED: "opraveno"}


class ReviewStrip(QFrame):
    """Pruh pod hlavičkou okna: výřez originálu u kontrolovaného místa, čtení, jiné čtení, důvod a tlačítka."""

    def __init__(self, owner):
        super().__init__()
        self.setObjectName("kontrola")
        self.setStyleSheet(f"QFrame#kontrola{{background:{theme.c['paper']};border-bottom:1px solid {theme.c['line']}}}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 5, 10, 5)
        lay.setSpacing(12)
        self.crop = QLabel()
        self.crop.setFixedSize(CROP_W, CROP_H)
        self.crop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.crop.setStyleSheet(f"background:{theme.c['desk']};border:1px solid {theme.c['line']}")
        self.crop.setToolTip("Výřez originálu u kontrolovaného místa")
        lay.addWidget(self.crop)
        mid = QVBoxLayout()
        mid.setSpacing(2)
        self.read = QLabel()
        self.read.setTextFormat(Qt.TextFormat.RichText)
        self.why = QLabel()
        self.why.setWordWrap(True)
        self.why.setStyleSheet(f"color:{theme.c['ink2']}")
        mid.addWidget(self.read)
        mid.addWidget(self.why)
        mid.addStretch(1)
        lay.addLayout(mid, 1)
        right = QVBoxLayout()
        right.setSpacing(3)
        row = QHBoxLayout()
        self.ok_btn = QPushButton("Je to správně")
        self.ok_btn.setToolTip("Potvrdit čtení a jít na další místo (Ctrl+Enter). Místo zůstane označené zeleně.")
        self.alt_btn = QPushButton("Použít jiné čtení")
        self.alt_btn.setToolTip("Nahradit jiným čtením a jít dál (Ctrl+J). Místo se označí modře jako opravené.")
        self.next_btn = QPushButton("Další")
        self.next_btn.setToolTip("Další místo ke kontrole (F3; předchozí Shift+F3)")
        self.ok_btn.clicked.connect(owner.confirm)
        self.alt_btn.clicked.connect(owner.use_alt)
        self.next_btn.clicked.connect(lambda: owner.next_unsure())
        for b in (self.ok_btn, self.alt_btn, self.next_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)               # psaní zůstává v textu
            row.addWidget(b)
        right.addLayout(row)
        self.count = QLabel()
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.count.setStyleSheet(f"color:{theme.c['ink2']}")
        right.addWidget(self.count)
        right.addStretch(1)
        lay.addLayout(right)


def chip(state: str) -> str:
    return f"<span style='background:{state_color(state).name()}'>&nbsp;{NAMES[state]}&nbsp;</span>"


class Review:
    """Část okna pracovní kopie, která se stará o značky. Čeká self.edit, self.doc, self.pdf, self.page_map, self.orig."""

    def _init_review(self) -> None:
        self._busy = False
        self._pending: set[int] = set()
        self.doc.contentsChange.connect(self._edited)

    # ---- čtení značek ----
    def _fragments(self, block):
        it = block.begin()
        while not it.atEnd():
            f = it.fragment()
            it += 1
            if f.isValid() and f.text().strip():
                yield f

    def marks_in_order(self) -> list[tuple[int, int, str, int | None]]:
        """Všechna označená místa dokumentu: (pozice, délka, stav, číslo značky), sousední úseky téže značky spojené."""
        out: list[list] = []
        b = self.doc.begin()
        while b.isValid():
            for f in self._fragments(b):
                st = state_of(f.charFormat())
                if not st:
                    continue
                k = f.charFormat().property(MARK)
                if out and out[-1][3] == k and k is not None and out[-1][0] + out[-1][1] == f.position():
                    out[-1][1] += f.length()
                else:
                    out.append([f.position(), f.length(), st, k])
            b = b.next()
        return [tuple(m) for m in out]

    def tally(self) -> dict:
        marks = self.marks_in_order()
        return {st: sum(1 for m in marks if m[2] == st) for st in (UNSURE, CONFIRMED, FIXED)}

    def _unsure_count(self) -> int:
        return self.tally()[UNSURE]

    def current_mark(self):
        """Označené místo pod kurzorem nebo ve výběru → (pozice, délka, stav, číslo) | None."""
        cur = self.edit.textCursor()
        a, b = cur.selectionStart(), cur.selectionEnd()
        for m in self.marks_in_order():
            if m[0] <= a and b <= m[0] + m[1]:
                return m
        return None

    # ---- pohyb ----
    def next_unsure(self, backward: bool = False) -> bool:
        marks = [m for m in self.marks_in_order() if m[2] == UNSURE]
        if not marks:
            self.statusBar().showMessage("Žádné žluté místo už nezbývá.", 5000)
            self._update_review()
            return False
        cur = self.edit.textCursor()
        if backward:
            cand = [m for m in marks if m[0] + m[1] <= cur.selectionStart()] or marks
            m = cand[-1]
        else:
            m = next((m for m in marks if m[0] >= cur.selectionEnd()), marks[0])
        self._select(m)
        return True

    def _select(self, m) -> None:
        cur = QTextCursor(self.doc)
        cur.setPosition(m[0])
        cur.setPosition(m[0] + m[1], QTextCursor.MoveMode.KeepAnchor)
        self.edit.setTextCursor(cur)
        self.edit.ensureCursorVisible()

    # ---- změny stavu ----
    def _set_state(self, m, state: str) -> None:
        """Přebarví místo podle stavu; značku (číslo) nechá, ať jde dohledat původní čtení."""
        self._busy = True
        try:
            cur = QTextCursor(self.doc)
            cur.setPosition(m[0])
            cur.setPosition(m[0] + m[1], QTextCursor.MoveMode.KeepAnchor)
            f = QTextCharFormat()
            f.setBackground(state_color(state))
            cur.mergeCharFormat(f)
        finally:
            self._busy = False

    def confirm(self) -> None:
        """„Je to správně“: žluté místo zezelená (zůstane dohledatelné) a kurzor jde na další."""
        m = self.current_mark()
        if m is None or m[2] != UNSURE:
            if not self.next_unsure():
                return
            m = self.current_mark()
            if m is None:
                return
            self._update_counts()
            return                                                  # nejdřív jen ukázat, co se potvrzuje
        self._set_state(m, CONFIRMED)
        self._update_counts()
        if not self.next_unsure():
            self._update_review()

    def use_alt(self) -> None:
        """Nahradí místo jiným čtením (druhý motor): zmodrá jako opravené, původní čtení si značka pamatuje."""
        m = self.current_mark()
        info = self.doc.marks.get(m[3]) if m else None
        if not m or not info or not info.get("alt"):
            self.statusBar().showMessage("U tohoto místa program jiné čtení nemá – opravte ho přepsáním.", 5000)
            return
        self._busy = True
        try:
            cur = QTextCursor(self.doc)
            cur.setPosition(m[0])
            cur.setPosition(m[0] + m[1], QTextCursor.MoveMode.KeepAnchor)
            f = cur.charFormat() if cur.charFormat().property(MARK) == m[3] else self._format_at(m[0])
            f.setBackground(state_color(FIXED))
            cur.insertText(info["alt"], f)
        finally:
            self._busy = False
        info["orig"] = info.get("orig") or info.get("text", "")
        self._update_counts()
        if not self.next_unsure():
            self._update_review()

    def _format_at(self, pos: int) -> QTextCharFormat:
        cur = QTextCursor(self.doc)
        cur.setPosition(pos + 1)
        return cur.charFormat()

    def _edited(self, pos: int, removed: int, added: int) -> None:
        """Uživatel psal nebo mazal: místo se značkou, kterého se to týká, se po návratu do smyčky událostí přebarví."""
        if self._busy or (not removed and not added):
            return
        if not self._pending:
            QTimer.singleShot(0, self._recolor)
        self._pending.add(pos)
        self._pending.add(pos + added)

    def _recolor(self) -> None:
        spots, self._pending = self._pending, set()
        changed = False
        for m in self.marks_in_order():
            if m[3] is None or not any(m[0] <= p <= m[0] + m[1] for p in spots):
                continue
            info = self.doc.marks.get(m[3])
            if info is None:
                continue
            cur = QTextCursor(self.doc)
            cur.setPosition(m[0])
            cur.setPosition(m[0] + m[1], QTextCursor.MoveMode.KeepAnchor)
            text = cur.selectedText()
            base = info.get("orig") or info.get("text", "")
            want = FIXED if text.strip() != base.strip() else (UNSURE if m[2] == FIXED else m[2])
            if want == m[2]:
                continue
            if want == FIXED:
                info["orig"] = base
            self._busy = True
            try:
                cur.joinPreviousEditBlock()                         # barva patří k úpravě: jedno Zpět vrátí obojí
                f = QTextCharFormat()
                f.setBackground(state_color(want))
                cur.mergeCharFormat(f)
                cur.endEditBlock()
            finally:
                self._busy = False
            changed = True
        if changed:
            self._update_counts()
        self._update_review()

    # ---- pruh kontroly ----
    def _crop(self, info: dict) -> QPixmap | None:
        box, page = info.get("box"), info.get("page", 0)
        if not box or self.pdf is None:
            return None
        src = self.page_map[page] if page < len(self.page_map) else page
        if src >= self.pdf.page_count:
            return None
        h = max(8.0, box[3] - box[1])
        want_w = h * 1.6 * CROP_W / CROP_H                          # okolí slova: asi 1,6 výšky řádku nahoru a dolů
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        half_w = max(want_w, (box[2] - box[0]) + 2 * h) / 2
        half_h = half_w * CROP_H / CROP_W
        clip = pymupdf.Rect(cx - half_w, cy - half_h, cx + half_w, cy + half_h) & self.pdf[src].rect
        if clip.is_empty:
            return None
        zoom = min(6.0, CROP_W / max(1.0, clip.width))
        pm = self.pdf[src].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
        img = QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format.Format_RGB888).copy()
        return QPixmap.fromImage(img).scaled(CROP_W, CROP_H, Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)

    def _update_review(self) -> None:
        from html import escape
        strip = getattr(self, "review", None)
        if strip is None:
            return
        n = self.tally()
        total = sum(n.values())
        m = self.current_mark()
        info = self.doc.marks.get(m[3], {}) if m and m[3] is not None else {}
        self.orig.focus = None
        if m is None:
            strip.crop.clear()
            strip.crop.setText("")
            if not total:
                strip.read.setText("V tomto převodu program žádné nejisté místo neoznačil.")
            elif n[UNSURE]:
                strip.read.setText(f"Ke kontrole zbývá <b>{n[UNSURE]}</b> míst. Tlačítko „Další“ (F3) skočí na první z nich.")
            else:
                strip.read.setText("<b>Všechna označená místa jsou zkontrolovaná.</b> Uložte výsledek: Uložit Word / Uložit Excel.")
            strip.why.setText("Nejisté místo je žluté. Klikněte do něj: ukáže se výřez originálu a jiné čtení." if n[UNSURE] else "")
            strip.ok_btn.setEnabled(False)
            strip.alt_btn.setEnabled(False)
            strip.next_btn.setEnabled(bool(n[UNSURE]))
        else:
            cur = QTextCursor(self.doc)
            cur.setPosition(m[0])
            cur.setPosition(m[0] + m[1], QTextCursor.MoveMode.KeepAnchor)
            text = cur.selectedText()
            pix = self._crop(info)
            if pix is not None:
                strip.crop.setPixmap(pix)
            else:
                strip.crop.clear()
                strip.crop.setText("výřez není k dispozici")
            parts = [f"{chip(m[2])}&nbsp; Přečteno: <b>„{escape(text)}“</b>"]
            if info.get("alt") and m[2] != FIXED:
                parts.append(f"jiné čtení: <b>„{escape(info['alt'])}“</b>")
            if m[2] == FIXED and info.get("orig"):
                parts.append(f"program přečetl: „{escape(info['orig'])}“")
            strip.read.setText(" &nbsp;·&nbsp; ".join(parts))
            if not n[UNSURE]:                                       # hotovo: říct, co dál, i když kurzor stojí na místě
                strip.why.setText("Všechna označená místa jsou zkontrolovaná. Uložte výsledek: Uložit Word / Uložit Excel.")
            else:
                strip.why.setText(("Proč: " + info["why"]) if info.get("why") else "")
            strip.ok_btn.setEnabled(m[2] == UNSURE)
            strip.alt_btn.setEnabled(bool(info.get("alt")) and m[2] != FIXED)
            strip.next_btn.setEnabled(bool(n[UNSURE]))
            if info.get("box") and info.get("page", 0) == self.cur_page:
                self.orig.focus = info["box"]
        self.orig.update()
        done = n[CONFIRMED] + n[FIXED]
        strip.count.setText(f"zkontrolováno {done} z {total} · zbývá {n[UNSURE]}" if total else "")
