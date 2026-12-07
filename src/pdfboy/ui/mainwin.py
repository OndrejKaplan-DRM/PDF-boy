"""Hlavní okno: záložky dokumentů, boční panel, nabídky, stavový řádek, relace."""
from __future__ import annotations

import base64
import os
import time

from PySide6.QtCore import QByteArray, QFileSystemWatcher, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIntValidator
from PySide6.QtWidgets import (QComboBox, QDockWidget, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QPushButton, QSizePolicy, QStackedWidget,
                               QTabWidget, QToolBar, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..core import docinfo, safeio
from ..core.vdoc import NeedsPassword, VDoc, WrongPassword
from . import annot_ui, dialogs, menus, ops
from .commands import Commands, Palette
from .doctab import SIDE_THUMB, DocTab
from .pagegrid import PageGrid
from .panels import FindBar, FolderPanel, OutlinePanel, ResultsPanel
from .render import Renderer

OPEN_FILTER = ("Dokumenty (*.pdf *.xps *.epub *.cbz *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;"
               "PDF (*.pdf);;Obrázky (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;Vše (*)")


class MainWindow(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.t_start = time.perf_counter()
        self.renderer = Renderer(cfg.get("view.cache_mb"))
        self.renderer.set_mode(cfg.get("view.colors"))
        self.cmd = Commands(self)
        self._find_job = None
        self._closing = False
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(1180, 820)
        self._build_central()
        self._build_side()
        self._build_status()
        menus.register(self)
        menus.build_menus(self)
        self._build_toolbar()
        self._build_fkeys()
        self.cmd.apply_keys(cfg.state.get("keys", {}))
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._file_changed)
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(400)
        self._reload_timer.timeout.connect(self._reload_changed)
        self._find_timer = QTimer(self)
        self._find_timer.setInterval(0)
        self._find_timer.timeout.connect(self._find_tick)
        self._restore_window()
        self.update_ui()

    # ---------- stavba okna ----------
    def _build_central(self):
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.pages = QStackedWidget()
        self.welcome = QListWidget()
        self.welcome.itemActivated.connect(lambda it: self.open_path(it.data(Qt.ItemDataRole.UserRole)))
        self.welcome.itemClicked.connect(lambda it: it.data(Qt.ItemDataRole.UserRole) and self.open_path(it.data(Qt.ItemDataRole.UserRole)))
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.pages.addWidget(self.welcome)
        self.pages.addWidget(self.tabs)
        lay.addWidget(self.pages, 1)
        self.findbar = FindBar()
        self.findbar.hide()
        self.findbar.changed.connect(self.find_start)
        self.findbar.next.connect(self.find_next)
        self.findbar.closed.connect(self._find_closed)
        lay.addWidget(self.findbar)
        self.setCentralWidget(central)

    def _build_side(self):
        self.dock = QDockWidget("Panel", self)
        self.dock.setObjectName("panel")
        self.dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.side = QTabWidget()
        self.side.setDocumentMode(True)
        self.side_grid = PageGrid(SIDE_THUMB, big=False)
        self.outline = OutlinePanel()
        self.results = ResultsPanel()
        self.folder = FolderPanel(self.cfg)
        self.side.setUsesScrollButtons(False)
        self.side.addTab(self.side_grid, "Strany")
        self.side.addTab(self.outline, "Osnova")
        self.side.addTab(self.results, "Nálezy")
        self.side.addTab(self.folder, "Složka")
        self.annot_panel = annot_ui.AnnotPanel(self)
        self.side.addTab(self.annot_panel, "Pozn.")
        for i, tip in enumerate(("Miniatury stran (tažením přesouváš)", "Záložky (osnova) dokumentu", "Výsledky hledání",
                                 "PDF ve složce a oblíbené složky", "Poznámky v dokumentu")):
            self.side.setTabToolTip(i, tip)
        self.side.currentChanged.connect(lambda _i: self.side.currentWidget() is self.annot_panel and self.annot_panel.refill(self.tab()))
        self.dock.setWidget(self.side)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock)
        self.dock.setVisible(self.cfg.get("ui.sidebar"))
        self.side_grid.currentRowChanged.connect(self._side_row)
        self.side_grid.activatedRow.connect(self._side_row)
        self.side_grid.rowsMoved.connect(lambda rows: self.tab() and self.tab().refresh(rows))
        self.side_grid.filesDropped.connect(lambda paths, at: ops.insert_files(self, paths, at))
        self.side_grid.deleteRequested.connect(lambda: ops.delete_pages(self))
        self.side_grid.menuRequested.connect(lambda pos: menus.page_menu(self).exec(pos))
        self.outline.jump.connect(lambda row: self.tab() and (self.tab().set_organizer(False), self.tab().view.goto(row)))
        self.results.jump.connect(self._result_jump)
        self.folder.openFile.connect(lambda p: self.open_path(p))
        self.dock.visibilityChanged.connect(lambda v: None if self._closing else self.cfg.set("ui.sidebar", bool(v)))

    def _build_status(self):
        sb = self.statusBar()
        self.lbl = {k: QLabel("") for k in ("page", "zoom", "size", "fsize", "ver", "flags")}
        for k in ("flags", "ver", "fsize", "size", "zoom", "page"):
            sb.addPermanentWidget(self.lbl[k])

    def _build_toolbar(self):
        tb = QToolBar("Nástroje", self)
        tb.setObjectName("nastroje")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        for cid in ("file.open", "file.save_copy", None, "go.prev", "go.next"):
            tb.addSeparator() if cid is None else tb.addAction(self.cmd[cid])
        self.page_edit = QLineEdit()
        self.page_edit.setFixedWidth(52)
        self.page_edit.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.page_edit.setValidator(QIntValidator(1, 999999, self))
        self.page_edit.returnPressed.connect(self._page_entered)
        self.page_total = QLabel(" / 0 ")
        tb.addWidget(self.page_edit)
        tb.addWidget(self.page_total)
        tb.addSeparator()
        tb.addAction(self.cmd["view.zoom_out"])
        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        self.zoom_box.setFixedWidth(82)
        for z in (25, 50, 75, 100, 125, 150, 200, 300, 400, 800):
            self.zoom_box.addItem(f"{z} %", z)
        self.zoom_box.lineEdit().returnPressed.connect(self._zoom_entered)
        self.zoom_box.activated.connect(lambda _i: self._zoom_entered())
        tb.addWidget(self.zoom_box)
        for cid in ("view.zoom_in", "view.fit_width", "view.fit_page", None, "view.organizer", "edit.find",
                    None, "page.rot_r", "page.delete", "page.insert", "page.extract", None, "tool.palette"):
            tb.addSeparator() if cid is None else tb.addAction(self.cmd[cid])
        self.addToolBar(tb)
        self.toolbar = tb
        tb.setVisible(self.cfg.get("ui.toolbar"))

    def _build_fkeys(self):
        self.fkeys = QToolBar("Funkční klávesy", self)
        self.fkeys.setObjectName("fkeys")
        self.fkeys.setMovable(False)
        holder = QWidget()
        lay = QHBoxLayout(holder)
        lay.setContentsMargins(2, 1, 2, 1)
        lay.setSpacing(2)
        for key, cid, label in menus.FKEYS:
            b = QPushButton(f"{key} {label}")
            b.setObjectName("fkey")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, c=cid: self.cmd.run(c))
            lay.addWidget(b, 1)
        holder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.fkeys.addWidget(holder)
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, self.fkeys)
        self.fkeys.setVisible(self.cfg.get("ui.fkeys"))

    # ---------- záložky dokumentů ----------
    def tab(self) -> DocTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, DocTab) else None

    def all_tabs(self) -> list[DocTab]:
        return [self.tabs.widget(i) for i in range(self.tabs.count())]

    def _ask_password(self, path: str, wrong: bool = False) -> str | None:
        text, ok = QInputDialog.getText(self, "Heslo", ("Heslo neplatí. " if wrong else "") +
                                        f"Soubor „{os.path.basename(path)}“ je zaheslovaný.\nHeslo:",
                                        QLineEdit.EchoMode.Password)
        return text if ok else None

    def load_vdoc(self, path: str, password: str | None = None):
        """Otevře soubor; na heslo se zeptá. Vrací VDoc nebo None (storno / chyba už oznámena)."""
        wrong = False
        while True:
            try:
                return VDoc.open(path, password)
            except NeedsPassword:
                password = self.password_hook(path, wrong) if self.password_hook else self._ask_password(path, wrong)
            except WrongPassword:
                wrong = True
                password = self.password_hook(path, wrong) if self.password_hook else self._ask_password(path, wrong)
            except Exception as e:
                dialogs.error(self, "Soubor nejde otevřít", f"{path}\n\n{e}")
                return None
            if password is None:
                return None

    password_hook = None        # testy: funkce (cesta, špatné) → heslo | None

    def open_path(self, path: str, page: int | None = None) -> DocTab | None:
        path = os.path.abspath(path)
        for t in self.all_tabs():
            if t.path == path:
                self.tabs.setCurrentWidget(t)
                if page is not None:
                    t.view.goto(page)
                return t
        if not os.path.isfile(path):
            self.statusBar().showMessage(f"Soubor neexistuje: {path}", 6000)
            return None
        vdoc = self.load_vdoc(path)
        if vdoc is None:
            return None
        if vdoc.page_count == 0:
            dialogs.error(self, "Prázdný dokument", f"{path}\n\nDokument nemá žádnou stránku.")
            vdoc.close()
            return None
        tab = self.add_tab(vdoc)
        st = dict(self.cfg.file_state(path))
        if page is not None:
            st.update(page=page, fy=0.0)
        tab.apply_state(st)
        self.cfg.add_recent(path)
        self.watcher.addPath(path)
        if vdoc.main and vdoc.main.doc.is_repaired:
            self.statusBar().showMessage("Soubor byl poškozený, podařilo se ho načíst v opraveném stavu.", 8000)
        self.update_ui()
        return tab

    def add_tab(self, vdoc) -> DocTab:
        tab = DocTab(self, vdoc)
        tab.view.pageChanged.connect(lambda _i, t=tab: self._page_changed(t))
        tab.view.zoomChanged.connect(self.update_status)
        tab.view.statusText.connect(lambda s: self.statusBar().showMessage(s, 4000) if s else self.statusBar().clearMessage())
        tab.view.linkActivated.connect(lambda i, ln, t=tab: ops.follow_link(self, t, i, ln))
        tab.view.menuRequested.connect(lambda pos: menus.view_menu(self).exec(pos))
        tab.view.toolEvent.connect(lambda kind, i, data, t=tab: ops.tool_event(self, t, kind, i, data))
        tab.grid.activatedRow.connect(lambda row, t=tab: (t.set_organizer(False), t.view.goto(row), self.update_ui()))
        tab.grid.rowsMoved.connect(lambda rows, t=tab: t.refresh(rows))
        tab.grid.filesDropped.connect(lambda paths, at: ops.insert_files(self, paths, at))
        tab.grid.deleteRequested.connect(lambda: ops.delete_pages(self))
        tab.grid.menuRequested.connect(lambda pos: menus.page_menu(self).exec(pos))
        idx = self.tabs.addTab(tab, tab.title())
        self.tabs.setTabToolTip(idx, vdoc.path or "")
        self.pages.setCurrentWidget(self.tabs)
        self.tabs.setCurrentWidget(tab)
        tab.view.setFocus()
        return tab

    def close_tab(self, index: int | None = None, force: bool = False) -> bool:
        index = self.tabs.currentIndex() if index is None or index is False else index
        tab = self.tabs.widget(index)
        if tab is None:
            return True
        if tab.vdoc.dirty and not force:
            self.tabs.setCurrentWidget(tab)
            if not dialogs.confirm(self, "Neuložené změny", f"„{tab.vdoc.name}“ má neuložené změny.\nZavřít bez uložení?",
                                   "Zavřít bez uložení", "Zpět k dokumentu", danger=True):
                return False
        self._remember(tab)
        if tab.path:
            self.watcher.removePath(tab.path)
        self.tabs.removeTab(index)
        tab.dispose()
        tab.deleteLater()
        if self.tabs.count() == 0:
            self._fill_welcome()
            self.pages.setCurrentWidget(self.welcome)
        self.update_ui()
        return True

    def _remember(self, tab: DocTab):
        if tab.path:
            self.cfg.set_file_state(tab.path, tab.state())

    def _tab_changed(self, _index: int):
        tab = self.tab()
        self._find_stop()
        self.side_grid.setModel(tab.side_model if tab else None)
        self.outline.fill(tab.vdoc if tab else None)
        if tab:
            self.side_grid.show_row(tab.view.current)
            if tab.path:
                self.folder.set_folder(os.path.dirname(tab.path), tab.path)
            if self.findbar.isVisible():
                self.find_start()
        if self.side.currentWidget() is self.annot_panel:
            self.annot_panel.refill(tab)
        self.update_ui()

    def doc_changed(self, tab: DocTab):
        """Volá DocTab.refresh po každé změně stran."""
        if tab is self.tab():
            self.outline.fill(tab.vdoc)
        self.update_ui()

    def _page_changed(self, tab: DocTab):
        if tab is self.tab():
            self.side_grid.show_row(tab.view.current)
            self.update_status()

    def _side_row(self, row: int):
        tab = self.tab()
        if tab and not tab.organizer() and row != tab.view.current and self.side_grid.hasFocus():
            tab.view.goto(row)

    # ---------- stavový řádek a titulek ----------
    def update_ui(self):
        tab = self.tab()
        self.cmd.set_doc_state(tab is not None)
        for i, t in enumerate(self.all_tabs()):
            if self.tabs.tabText(i) != t.title():
                self.tabs.setTabText(i, t.title())
        self.setWindowTitle(f"{tab.title()} – {APP_NAME}" if tab else APP_NAME)
        if tab:
            u, r = tab.vdoc.can_undo(), tab.vdoc.can_redo()
            self.cmd["edit.undo"].setEnabled(bool(u))
            self.cmd["edit.redo"].setEnabled(bool(r))
            self.cmd["edit.undo"].setText(f"Zpět: {u}" if u else "Zpět")
            self.cmd["edit.redo"].setText(f"Znovu: {r}" if r else "Znovu")
            self.cmd["view.organizer"].blockSignals(True)
            self.cmd["view.organizer"].setChecked(tab.organizer())
            self.cmd["view.organizer"].blockSignals(False)
            self.cmd["view.facing"].blockSignals(True)
            self.cmd["view.facing"].setChecked(tab.view.mode == "facing")
            self.cmd["view.facing"].blockSignals(False)
        self.update_status()

    def update_status(self):
        tab = self.tab()
        if not tab:
            for lab in self.lbl.values():
                lab.setText("")
            self.page_edit.setText("")
            self.page_total.setText(" / 0 ")
            return
        v, vd = tab.view, tab.vdoc
        n = vd.page_count
        cur = v.current
        self.lbl["page"].setText(f"Strana {cur + 1} / {n}")
        self.lbl["zoom"].setText(f"{v.zoom * 100:.0f} %" + ({"width": " (šířka)", "page": " (strana)"}.get(v.fit or "", "")))
        if n:
            self.lbl["size"].setText(docinfo.format_name(*vd.page_size(cur)))
        src = vd.main
        self.lbl["fsize"].setText(safeio.human_size(src.size) if src and src.size else "")
        fmt = (src.doc.metadata or {}).get("format", "") if src else ""
        self.lbl["ver"].setText(fmt)
        flags = []
        if vd.dirty:
            flags.append("ZMĚNĚNO")
        if vd.has_signatures():
            flags.append("podepsáno")
        if src and src.encrypted:
            flags.append("šifrováno")
        if src and src.data is None and src.kind == "pdf":
            flags.append("zamčeno na disku")
        if len({p.src for p in vd.pages}) > 1:
            flags.append("sloučeno")
        if vd.redact_pending:
            flags.append(f"k začernění: {vd.redact_pending}")
        self.lbl["flags"].setText(" · ".join(flags))
        self.lbl["flags"].setVisible(bool(flags))
        if not self.page_edit.hasFocus():
            self.page_edit.setText(str(cur + 1))
        self.page_total.setText(f" / {n} ")
        if not self.zoom_box.lineEdit().hasFocus():
            self.zoom_box.setEditText(f"{v.zoom * 100:.0f} %")

    def _page_entered(self):
        tab = self.tab()
        if tab and self.page_edit.text().isdigit():
            tab.set_organizer(False)
            tab.view.goto(int(self.page_edit.text()) - 1)
            tab.view.setFocus()

    def _zoom_entered(self):
        tab = self.tab()
        txt = self.zoom_box.currentText().replace("%", "").replace(",", ".").strip()
        try:
            z = float(txt) / 100
        except ValueError:
            return
        if tab:
            tab.view.set_zoom(z)
            tab.view.setFocus()

    # ---------- uvítací stránka ----------
    def _fill_welcome(self):
        self.welcome.clear()
        head = QListWidgetItem(f"{APP_NAME} {__version__} — přetáhni sem PDF, nebo stiskni Ctrl+O.  Příkazy: F10.")
        head.setFlags(Qt.ItemFlag.NoItemFlags)
        self.welcome.addItem(head)
        rec = [p for p in self.cfg.state.get("recent", []) if os.path.isfile(p)]
        if rec:
            sep = QListWidgetItem("Naposledy otevřené:")
            sep.setFlags(Qt.ItemFlag.NoItemFlags)
            self.welcome.addItem(sep)
        for p in rec[:25]:
            it = QListWidgetItem(f"   {os.path.basename(p)}     —  {os.path.dirname(p)}")
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.welcome.addItem(it)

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
        if not tab:
            return
        needle = self.findbar.edit.text()
        tab.search.set(needle, **self.findbar.opts())
        self.results.clear(f"Hledám „{needle}“…" if needle.strip() else "")
        tab.view.viewport().update()
        self._find_stop()
        if not needle.strip():
            self.findbar.info.setText("")
            return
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
                    text = tab.vdoc.load(i).get_text("text")
                except Exception:
                    text = ""
                from ..core.search import snippet
                self.results.add(f"str. {i + 1} ({len(hits)}×): {snippet(text, tab.search.needle, 40, tab.search.opts['accents'])}", (i, 0))
                if job["first"]:
                    job["first"] = False
                    self._show_hit(tab, (i, 0))
        done = job["pos"] >= len(order)
        self.findbar.info.setText(f"{job['total']} nálezů" + ("" if done else f" … (prohledáno {job['pos']} z {len(order)} stran)"))
        if done:
            self.results.head.setText(f"„{tab.search.needle}“: {job['total']} nálezů")
            if job["total"] == 0:
                self.findbar.info.setText("Nenalezeno")
            self._find_stop()

    def _find_stop(self):
        self._find_timer.stop()
        self._find_job = None

    def _show_hit(self, tab: DocTab, hit: tuple[int, int]):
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

    # ---------- soubory ----------
    def open_dialog(self):
        tab = self.tab()
        start = os.path.dirname(tab.path) if tab and tab.path else self.cfg.state.get("last_dir", "")
        paths, _ = QFileDialog.getOpenFileNames(self, "Otevřít", start, OPEN_FILTER)
        for p in paths:
            self.open_path(p)
        if paths:
            self.cfg.state["last_dir"] = os.path.dirname(paths[0])

    def open_neighbour(self, step: int):
        tab = self.tab()
        if not tab or not tab.path:
            return
        nxt = self.folder.neighbour(tab.path, step)
        if not nxt:
            self.statusBar().showMessage("Ve složce není další PDF.", 3000)
            return
        if not tab.vdoc.dirty:
            idx = self.tabs.currentIndex()
            new = self.open_path(nxt)
            if new is not None and new is not tab:
                self.close_tab(self.tabs.indexOf(tab), force=True)
                self.tabs.tabBar().moveTab(self.tabs.indexOf(new), idx)
                self.tabs.setCurrentWidget(new)
        else:
            self.open_path(nxt)

    def reload_tab(self, tab: DocTab, path: str | None = None) -> DocTab | None:
        """Znovu načte dokument z disku (po uložení nebo po změně souboru) a zachová místo čtení."""
        path = path or tab.path
        st = tab.state()
        idx = self.tabs.indexOf(tab)
        was_org = tab.organizer()
        if tab.path:
            self.watcher.removePath(tab.path)
        pw = tab.vdoc.saved_password()
        try:
            vdoc = VDoc.open(path, pw)
        except (NeedsPassword, WrongPassword):
            vdoc = self.load_vdoc(path)
        except Exception as e:
            dialogs.error(self, "Soubor nejde načíst", f"{path}\n\n{e}")
            vdoc = None
        if vdoc is None:
            return None
        self.tabs.removeTab(idx)
        tab.dispose()
        tab.deleteLater()
        new = self.add_tab(vdoc)
        self.tabs.tabBar().moveTab(self.tabs.indexOf(new), idx)
        self.tabs.setCurrentWidget(new)
        new.apply_state(st)
        new.set_organizer(was_org)
        self.watcher.addPath(path)
        self.cfg.add_recent(path)
        self.update_ui()
        return new

    def _file_changed(self, path: str):
        self._reload_timer.start()

    def _reload_changed(self):
        for tab in self.all_tabs():
            if not tab.path or not tab.changed_on_disk():
                continue
            if not os.path.isfile(tab.path):
                continue
            if tab.vdoc.dirty or not self.cfg.get("files.autoreload"):
                tab.mtime = os.path.getmtime(tab.path)
                self.statusBar().showMessage(f"Soubor „{tab.vdoc.name}“ se na disku změnil (máš neuložené změny, nenačítám).", 8000)
            else:
                self.reload_tab(tab)
                self.statusBar().showMessage("Soubor se na disku změnil – načten znovu.", 5000)

    # ---------- okno, relace, puštění souborů ----------
    def show_palette(self):
        pal = Palette(self.cmd, self)
        geo = self.geometry()
        pal.move(geo.x() + (geo.width() - pal.width()) // 2, geo.y() + 80)
        if pal.exec() and pal.chosen:
            QTimer.singleShot(0, lambda c=pal.chosen: self.cmd.run(c))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        for p in paths:
            self.open_path(p)
        e.acceptProposedAction()

    def _restore_window(self):
        st = self.cfg.state
        try:
            if st.get("geometry"):
                self.restoreGeometry(QByteArray(base64.b64decode(st["geometry"])))
            if st.get("dock"):
                self.restoreState(QByteArray(base64.b64decode(st["dock"])))
        except Exception:
            pass
        self.dock.setVisible(self.cfg.get("ui.sidebar"))
        self.toolbar.setVisible(self.cfg.get("ui.toolbar"))
        self.fkeys.setVisible(self.cfg.get("ui.fkeys"))
        self._fill_welcome()

    def restore_session(self):
        for p in self.cfg.state.get("session", []):
            if os.path.isfile(p):
                self.open_path(p)

    def save_session(self):
        for t in self.all_tabs():
            self._remember(t)
        self.cfg.state["session"] = [t.path for t in self.all_tabs() if t.path]
        self.cfg.state["geometry"] = base64.b64encode(bytes(self.saveGeometry())).decode()
        self.cfg.state["dock"] = base64.b64encode(bytes(self.saveState())).decode()
        self.cfg.save_state()

    def closeEvent(self, e):
        dirty = [t for t in self.all_tabs() if t.vdoc.dirty]
        if dirty and not dialogs.confirm(self, "Neuložené změny",
                                         "Neuložené změny mají: " + ", ".join(t.vdoc.name for t in dirty) +
                                         "\nUkončit bez uložení?", "Ukončit bez uložení", "Zpět", danger=True):
            e.ignore()
            return
        self._closing = True
        self.save_session()
        for t in self.all_tabs():
            t.dispose()
        e.accept()

    def open_external(self, url: str):
        if self.cfg.get("links.confirm") and not dialogs.confirm(self, "Otevřít odkaz", f"Otevřít ve výchozím prohlížeči?\n\n{url}"):
            return
        QDesktopServices.openUrl(QUrl(url))

    def handle_message(self, paths: list[str]):
        """Zpráva od druhé spuštěné instance: otevři soubory tady a vystup do popředí."""
        for p in paths:
            self.open_path(p)
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.raise_()
        self.activateWindow()
