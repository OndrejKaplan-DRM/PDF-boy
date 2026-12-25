"""Jedna záložka = jeden dokument: zobrazení, organizér stránek, stav hledání."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QStackedLayout, QWidget

from .pagegrid import PageGrid, PageModel
from .panels import SearchState
from .view import PageView

SIDE_THUMB = 110


class DocTab(QWidget):
    def __init__(self, win, vdoc):
        super().__init__()
        self.win = win
        self.vdoc = vdoc
        self.mtime = vdoc.main.mtime if vdoc.main else 0.0
        self.told_mtime = 0.0                    # o které cizí verzi na disku už okno řeklo
        self.seen = 0.0                          # kdy byla záložka naposled vpředu
        self.tool_name: str | None = None        # zapnutý nástroj poznámek (psací stroj, začernění…)
        self.image_path = ""
        self.view = PageView(win.renderer)
        self.grid = PageGrid(win.cfg.get("ui.thumb_size"), big=True)
        self.grid_model = PageModel(vdoc, win.renderer, win.cfg.get("ui.thumb_size"))
        self.side_model = PageModel(vdoc, win.renderer, SIDE_THUMB)
        self.grid.setModel(self.grid_model)
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.grid)
        self.search = SearchState(vdoc)
        self.view.search = self.search
        self.view.mode = win.cfg.get("view.mode")
        fit = win.cfg.get("view.fit")
        self.view.fit = None if fit == "none" else fit
        self.view.set_doc(vdoc)

    # ---------- stav ----------
    @property
    def path(self) -> str | None:
        return self.vdoc.path

    def title(self) -> str:
        return ("* " if self.vdoc.dirty else "") + self.vdoc.name

    def organizer(self) -> bool:
        return self.stack.currentWidget() is self.grid

    def set_organizer(self, on: bool):
        if on == self.organizer():
            return
        if on:
            self.stack.setCurrentWidget(self.grid)
            self.grid.select_rows([self.view.current])
            self.grid.setFocus()
        else:
            cur = self.grid.currentIndex()
            self.stack.setCurrentWidget(self.view)
            if cur.isValid():
                self.view.goto(cur.row(), record=False)
            self.view.setFocus()

    def target_rows(self) -> list[int]:
        """Strany, kterých se týká stránková operace: výběr v mřížce, jinak aktuální strana."""
        if self.organizer():
            rows = self.grid.selected_rows()
            if not rows and self.grid.currentIndex().isValid():
                rows = [self.grid.currentIndex().row()]
            return rows
        side = self.win.side_grid
        if side.model() is self.side_model:
            rows = side.selected_rows()
            if len(rows) > 1 or (rows and side.hasFocus()):
                return rows
        return [self.view.current] if self.vdoc.page_count else []

    def refresh(self, select: list[int] | None = None):
        """Po změně seznamu stran: obnoví mřížky, rozvržení a výběr."""
        cur = self.view.current
        self.grid_model.reset()
        self.side_model.reset()
        self.view.forget_text()
        self.view.clear_selection()
        self.view.relayout()
        if select is not None:
            rows = [r for r in select if 0 <= r < self.vdoc.page_count]
            if self.organizer():
                self.grid.select_rows(rows)
            elif rows:
                self.view.goto(rows[0], record=False)
        elif not self.organizer():
            self.view.goto(min(cur, max(0, self.vdoc.page_count - 1)), record=False)
        self.win.doc_changed(self)

    def state(self) -> dict:
        page, fy = self.view.location()
        return {"page": page, "fy": round(fy, 4), "zoom": round(self.view.zoom, 4),
                "fit": self.view.fit or "none", "mode": self.view.mode}

    def apply_state(self, st: dict):
        if not st:
            return
        self.view.mode = st.get("mode", self.view.mode)
        fit = st.get("fit", "width")
        if fit == "none":
            self.view.fit = None
            self.view.zoom = float(st.get("zoom", 1.0))
        else:
            self.view.fit = fit
        self.view.relayout(keep=False)
        self.view.goto(int(st.get("page", 0)), float(st.get("fy", 0.0)), record=False)

    def changed_on_disk(self) -> bool:
        """Soubor na disku už není ten, který je v okně (přepsal ho jiný program). Platí, dokud se nenačte nebo neuloží."""
        try:
            return bool(self.path) and os.path.getmtime(self.path) != self.mtime
        except OSError:
            return False

    def saved(self, path: str):
        """Dokument je uložený v `path`: záložka jede dál i s historií kroků, jen už nemá co ukládat."""
        st = os.stat(path)
        self.vdoc.path, self.mtime = path, st.st_mtime
        if self.vdoc.main:
            self.vdoc.main.size = st.st_size
        self.vdoc.mark_clean()

    def dispose(self, close: bool = True):
        """Uklidí zobrazení a zavře dokument; bez `close` dokument zůstane otevřený, protože odchází do jiného okna."""
        self.win.tell_beside("tab_gone", self)
        self.win.renderer.drop_owner(self.view)
        self.grid_model.detach()
        self.side_model.detach()
        for s in self.vdoc.sources:
            self.win.renderer.forget(s)
        if close:
            self.vdoc.close()
