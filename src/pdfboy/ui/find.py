"""Hledání v dokumentu: průběžné prohledávání po částech, skoky mezi nálezy, seznam výsledků."""
from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from ..core import textfix
from ..core.search import snippet
from . import ocr_ui


class FindMixin:
    """Přimíchává se do hlavního okna; používá findbar, results, tab(), _find_timer a _find_job."""

    # ---------- hledání ----------
    def find_open(self):
        tab = self.tab()
        if not tab:
            return
        tab.set_organizer(False)
        sel = tab.view.selected_text()
        self.findbar.open_bar(sel if sel and "\n" not in sel and len(sel) < 80 else "")
        if self.findbar.edit.text():
            self.find_start()

    def find_start(self):
        tab = self.tab()
        if not tab or not self.findbar.isVisible():
            return
        needle = self.findbar.edit.text()
        tab.search.set(needle, **self.findbar.opts())
        self.results.clear(f"Hledám „{needle}“…" if needle.strip() else "")
        tab.view.viewport().update()
        self._find_stop()
        if not needle.strip():
            self.findbar.info.setText("")
            return
        ocr_ui.hint(self, "find")                                  # sken bez textu: hledání nic nenajde → nabídnout OCR
        n = tab.vdoc.page_count
        start = tab.view.current
        self._find_job = {"tab": tab, "order": [(start + k) % n for k in range(n)], "pos": 0, "total": 0, "first": True}
        self._find_timer.start()

    def _find_tick(self):
        job = self._find_job
        if not job or job["tab"] is not self.tab():
            self._find_stop()
            return
        tab = job["tab"]
        t0 = time.perf_counter()
        order = job["order"]
        while job["pos"] < len(order) and time.perf_counter() - t0 < 0.03:
            i = order[job["pos"]]
            job["pos"] += 1
            hits = tab.search.hits(i) or []
            if hits:
                job["total"] += len(hits)
                try:
                    text = textfix.text(tab.vdoc.load(i))
                except Exception:
                    text = ""
                self.results.add(f"str. {i + 1} ({len(hits)}×): {snippet(text, tab.search.needle, 40, tab.search.opts['accents'])}", (i, 0))
                if job["first"]:
                    job["first"] = False
                    self._show_hit(tab, (i, 0))
        done = job["pos"] >= len(order)
        blank = len(tab.search.blank)
        scans = f" · {blank} stran je sken bez textu, v nich hledat nejde" if done and blank else ""
        self.findbar.info.setText(f"{job['total']} nálezů" + scans + ("" if done else f" … (prohledáno {job['pos']} z {len(order)} stran)"))
        if done:
            self.results.head.setText(f"„{tab.search.needle}“: {job['total']} nálezů")
            if job["total"] == 0:
                self.findbar.info.setText("Nenalezeno" + scans)
            self._find_stop()

    def _find_stop(self):
        self._find_timer.stop()
        self._find_job = None

    def _show_hit(self, tab, hit: tuple[int, int]):
        tab.search.current = hit
        rects = (tab.search.hits(hit[0]) or [[]])[hit[1]] if tab.search.hits(hit[0]) else []
        if rects:
            tab.view.show_rect(hit[0], rects[0])
        tab.view.viewport().update()

    def find_next(self, direction: int = 1):
        tab = self.tab()
        if not tab:
            return
        if not tab.search.needle:
            self.find_open()
            return
        tab.set_organizer(False)
        start = tab.search.current or (tab.view.current, -1 if direction > 0 else 10 ** 9)
        if tab.search.current is None and direction < 0:
            start = (tab.view.current, len(tab.search.hits(tab.view.current) or []))
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            hit = tab.search.step(start, direction)
        finally:
            QGuiApplication.restoreOverrideCursor()
        if hit:
            self._show_hit(tab, hit)
        else:
            self.statusBar().showMessage("Nenalezeno", 3000)

    def _find_closed(self):
        tab = self.tab()
        self._find_stop()
        if tab:
            tab.search.set("")
            tab.view.viewport().update()
            tab.view.setFocus()

    def _result_jump(self, data):
        tab = self.tab()
        if not data:
            return
        if isinstance(data[0], str):                    # (soubor, stránka) z hledání ve složce
            self.open_path(data[0], data[1])
        elif tab:
            tab.set_organizer(False)
            self._show_hit(tab, tuple(data))

