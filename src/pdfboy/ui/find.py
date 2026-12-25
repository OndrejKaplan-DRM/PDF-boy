"""Hledání v dokumentu: průběžné prohledávání po částech, skoky mezi nálezy, seznam výsledků."""
from __future__ import annotations

import time
import weakref

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from ..core import textfix
from ..core.search import snippet
from . import ocr_ui, windows
from .ops import plural

HITS = ("nález", "nálezy", "nálezů")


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

    def find_start(self, turned: bool = False):
        """Hledá text z lišty v dokumentu, který je vpředu. `turned` = jen se přepnula záložka: místo, kde se v ní četlo, zůstane
        a zůstane i seznam z hledání ve složce, ze kterého člověk otevírá jeden soubor za druhým."""
        tab = self.tab()
        if not tab or not self.findbar.isVisible():
            return
        needle = self.findbar.edit.text()
        self.findbar.searched()
        listed = not (turned and isinstance(self.results.source, str) and self.results.list.count())
        tab.search.set(needle, **self.findbar.opts())
        if listed:
            self.results.clear(f"Hledám „{needle}“…" if needle.strip() else "", (weakref.ref(tab.vdoc), tab.path, needle, self.findbar.opts()))
        tab.view.viewport().update()
        self._find_stop()
        if not needle.strip():
            self.findbar.info.setText("")
            return
        ocr_ui.hint(self, "find")                                  # sken bez textu: hledání nic nenajde → nabídnout OCR
        n = tab.vdoc.page_count
        start = tab.view.current
        self._find_job = {"tab": tab, "order": [(start + k) % n for k in range(n)], "pos": 0, "total": 0, "first": not turned,
                          "listed": listed, "above": 0}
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
                if job["listed"]:
                    above = i < order[0]                           # hledá se od čtené strany dokola, seznam je ale po řadě stran
                    self.results.add(f"str. {i + 1} ({len(hits)}×): {snippet(text, tab.search.needle, 40, tab.search.opts['accents'])}", (i, 0),
                                     at=job["above"] if above else None)
                    job["above"] += above
                if job["first"]:
                    job["first"] = False
                    self._show_hit(tab, (i, 0))
        done = job["pos"] >= len(order)
        blank = len(tab.search.blank)
        scans = f" · {plural(blank)} bez textu (sken), tam hledat nejde" if done and blank else ""
        self.findbar.info.setText(plural(job["total"], *HITS) + scans + ("" if done else f" … (prohledáno {job['pos']} z {len(order)} stran)"))
        if done:
            if job["listed"]:
                self.results.head.setText(f"„{tab.search.needle}“: {plural(job['total'], *HITS)}")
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
        self._find_clear()
        if tab:
            tab.view.setFocus()

    def _find_clear(self):
        """Zhasne zvýrazněné nálezy ve všech dokumentech okna (hledat se mohlo ve více záložkách)."""
        for tab in self.all_tabs():
            if tab.search.needle:
                tab.search.set("")
                tab.view.viewport().update()

    def keyPressEvent(self, e):
        """Esc, který v dokumentu nic jiného nezrušil: zhasne nálezy zvýrazněné kliknutím v panelu, když je lišta hledání zavřená."""
        if e.key() == Qt.Key.Key_Escape and not self.findbar.isVisible():
            self._find_clear()
        super().keyPressEvent(e)

    def _result_jump(self, data):
        """Klik na nález v panelu ho ukáže, i když se lišta hledání mezitím zavřela nebo je dokument na jiné záložce či v jiném okně."""
        if not data:
            return
        hit, source = tuple(data), self.results.source
        if isinstance(source, str):                     # hledání ve složce: nález je (soubor, strana) a hledalo se bez voleb
            tab, needle, opts, hit = self.open_path(data[0], data[1]), source, {"case": False, "whole": False, "accents": True}, (data[1], 0)
            if tab is None:
                return
            if self.findbar.isVisible() and self.findbar.edit.text() != needle:
                self.findbar.searched(needle)           # v liště je to, co se v dokumentu zvýrazní
        else:
            doc, path, needle, opts = source            # po uložení se začerněním je z téhož souboru nový dokument, pozná se podle cesty
            every = windows.tabs(self)
            tab = next((t for t in every if t.vdoc is doc()), None) or next((t for t in every if path and t.path == path), None)
            if tab is None:
                self.statusBar().showMessage("Dokument, ve kterém se hledalo, už je zavřený.", 6000)
                return
            if tab is not tab.win.tab():
                tab.win.tabs.setCurrentWidget(tab)
            if tab.win is not self:
                windows.lift(tab.win)
        if tab.search.needle != needle.strip():
            tab.search.set(needle, **opts)
        tab.set_organizer(False)
        if not tab.search.hits(hit[0]):
            self.statusBar().showMessage("Nález už na té straně není, dokument se od hledání změnil. Hledej znovu (Ctrl+F).", 6000)
        self._show_hit(tab, hit)
