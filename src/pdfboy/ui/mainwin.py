"""Hlavní okno: život dokumentů v záložkách, soubory, relace. Stavbu okna dělá ui/chrome.py."""
from __future__ import annotations

import base64
import json
import os
import time
import traceback

from PySide6.QtCore import QByteArray, QEvent, QFileSystemWatcher, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLineEdit, QMainWindow

from .. import APP_NAME
from ..core.vdoc import NeedsPassword, VDoc, WrongPassword
from . import (chrome, dialogs, history_ui, job, link_ui, menus, mybar, ocr_ui, ops, ops_pages, ops_tabs, ops_view, theme, welcome,
               windows, xfa_ui)
from .commands import Commands, Palette
from .doctab import DocTab
from .find import FindMixin
from .pagegrid import MIME as PAGES_DRAG
from .render import Renderer

STATE_VERSION = {False: 0, True: 3}       # verze uloženého rozložení lišt: klasický vzhled, moderní vzhled
OPEN_FILTER = ("Dokumenty (*.pdf *.xps *.epub *.cbz *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;"
               "PDF (*.pdf);;Obrázky (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;Vše (*)")


class MainWindow(FindMixin, QMainWindow):
    keeper = property(lambda self: self.shared.keeper)             # záchrana neuložené práce, společná pro všechna okna
    page_clip = property(lambda self: self.shared.page_clip, lambda self, clip: setattr(self.shared, "page_clip", clip))

    def __init__(self, cfg, shared=None):
        super().__init__()
        self.cfg = cfg
        self.t_start = time.perf_counter()
        self.shared = shared or windows.Shared()                   # další okno téhož programu dostane, co mají okna společné
        self.extra = bool(self.shared.windows)                     # vytažené okno; hlavní je to první
        self.used = time.monotonic()                               # kdy s ním člověk naposled pracoval
        self.shared.windows.append(self)
        self.renderer = Renderer(cfg.get("view.cache_mb"))
        self.renderer.set_mode(cfg.get("view.colors"))
        self.cmd = Commands(self)
        self._find_job = None
        self._closing = False
        self.trouble: Exception | None = None                      # co se nepovedlo při zavírání
        self.recovery_bar = None                                   # nabídka zachráněné práce (ui/recovery_ui.py), až po startu
        self.beside = None                                         # druhý dokument vpravo (ui/beside), až při prvním použití
        self.dock_quiet = False                                    # panel se schoval kvůli místu, do nastavení to nepatří
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(1180, 820)
        chrome.build_central(self)
        chrome.build_side(self)
        chrome.build_status(self)
        menus.register(self)
        menus.build_menus(self)
        chrome.build_toolbar(self)
        chrome.build_fkeys(self)
        chrome.build_rails(self)
        self.cmd.apply_keys(cfg.state.get("keys", {}))
        mybar.attach(self)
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
        QTimer.singleShot(700, self._start_recovery)                # hned po prvním vykreslení: zbylo něco po pádu?
        QTimer.singleShot(5000, self._sweep_temp)                   # až dlouho po startu: úklid zapomenutých dočasných složek

    def _start_recovery(self):
        if self._closing or self.keeper is not None:
            return
        from . import recovery_ui
        self.shared.keeper = recovery_ui.Keeper(self)
        recovery_ui.offer(self)

    def _forget_recovery(self, tab):
        if self.keeper is not None:
            self.keeper.forget(tab)

    def _sweep_temp(self):
        from ..core import safeio
        if not self._closing and not self.extra:
            safeio.sweep_temp()

    # ---------- záložky dokumentů ----------
    def tab(self) -> DocTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, DocTab) else None

    def all_tabs(self) -> list[DocTab]:
        """Záložky s dokumenty (bez Průzkumníka)."""
        every = (self.tabs.widget(i) for i in range(self.tabs.count()))
        return [w for w in every if isinstance(w, DocTab)]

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
        here = os.path.normcase(path)                              # „c:\smlouvy“ a „C:\Smlouvy“ je ve Windows táž složka
        for t in windows.tabs(self):                               # i v jiném okně: dvě kopie téhož souboru by si práci přepisovaly
            if t.path and os.path.normcase(os.path.abspath(t.path)) == here:
                t.win.tabs.setCurrentWidget(t)
                if t.win is not self:
                    windows.lift(t.win)
                if page is not None:
                    t.view.goto(page)
                return t
        if not os.path.isfile(path):
            self.statusBar().showMessage(f"Soubor neexistuje: {path}", 6000)
            return None
        t0 = time.perf_counter()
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
        if vdoc.main and vdoc.main.damaged:
            self.statusBar().showMessage("Soubor byl poškozený, podařilo se ho načíst v opraveném stavu.", 8000)
        self.open_ms = round((time.perf_counter() - t0) * 1000)      # ukáže se ve stavovém řádku (chrome.show_times)
        # až po vykreslení (a bez odkazu na záložku): formulář jen pro Adobe Reader? rozbitý sken?
        QTimer.singleShot(400, lambda: self._closing or xfa_ui.hint(self) or ocr_ui.hint(self, "open"))
        chrome.show_times(self)
        self.update_ui()
        return tab

    def add_tab(self, vdoc) -> DocTab:
        tab = DocTab(self, vdoc)
        tab.view.spot_addresses = self.cfg.get("links.text")
        tab.view.pageChanged.connect(lambda _i, t=tab: self._page_changed(t))
        tab.view.zoomChanged.connect(self.update_status)
        tab.view.zoomChanged.connect(lambda v=tab.view: self.tell_beside("zoomed", v))
        for bar in (tab.view.verticalScrollBar(), tab.view.horizontalScrollBar()):
            bar.valueChanged.connect(lambda _n, v=tab.view: self.tell_beside("moved", v))
        tab.view.statusText.connect(lambda s: self.statusBar().showMessage(s, 4000) if s else self.statusBar().clearMessage())
        tab.view.linkActivated.connect(lambda i, ln, t=tab: self.guarded("Odkaz nejde otevřít", link_ui.follow, self, t, i, ln))
        tab.view.menuRequested.connect(lambda pos: menus.view_menu(self).exec(pos))
        tab.view.toolEvent.connect(lambda kind, i, data, t=tab: ops_view.tool_event(self, t, kind, i, data))
        tab.grid.activatedRow.connect(lambda row, t=tab: (t.set_organizer(False), t.view.goto(row), self.update_ui()))
        tab.grid.rowsMoved.connect(lambda rows, t=tab: t.refresh(rows))
        tab.grid.filesDropped.connect(lambda paths, at: ops.insert_files(self, paths, at))
        tab.grid.pagesDropped.connect(lambda info, at: self.guarded("Strany se nepodařilo vložit", ops_tabs.drop_pages, self, info, at))
        tab.grid.deleteRequested.connect(lambda: ops_pages.delete_pages(self))
        tab.grid.menuRequested.connect(lambda pos: menus.page_menu(self).exec(pos))
        idx = self.tabs.addTab(tab, tab.title())
        chrome.decorate_tab(self, tab, idx)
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
        if not isinstance(tab, DocTab):                            # Průzkumník: jen zavřít
            tab.shutdown()
            return self._drop_tab(index, tab)
        tab.view.close_field()                                     # rozepsané pole patří do dokumentu
        if tab.vdoc.dirty and not force:
            self.tabs.setCurrentWidget(tab)
            answer = dialogs.save_changes(self, [tab.vdoc.name])       # vždy nabídne uložit (D-037)
            if answer == "cancel" or (answer == "save" and not ops.save_over(self, asked=True)):
                return False
        self._forget_recovery(tab)
        self.release(tab, close=True)
        return True

    def release(self, tab: DocTab, close: bool = False):
        """Odebere záložku; bez `close` zůstane dokument otevřený, protože odchází do jiného okna (ui/windows.py)."""
        self._remember(tab)
        if tab.path:
            self.watcher.removePath(tab.path)
        getattr(self, "marked_tabs", set()).discard(tab)
        tab.dispose(close)
        self._drop_tab(self.tabs.indexOf(tab), tab)

    def close_others(self, keep) -> bool:
        """Zavře ostatní dokumenty; na neuložené se zeptá po jednom a zrušený dotaz zavírání ukončí."""
        for tab in self.all_tabs():
            if tab is not keep and not self.close_tab(self.tabs.indexOf(tab)):
                return False
        self.tabs.setCurrentWidget(keep)
        return True

    def _drop_tab(self, index: int, tab) -> bool:
        self.tabs.removeTab(index)
        tab.deleteLater()
        if self.tabs.count() == 0:
            self._fill_welcome()
            self.pages.setCurrentWidget(self.welcome_page)
            if self.extra:                                         # vytažené okno zmizí s poslední záložkou
                windows.close_empty(self)
        self.update_ui()
        return True

    def tell_beside(self, what: str, *args):
        """Druhá polovina okna (ui/beside) se dozví, co se stalo; dokud ji nikdo neotevřel, není komu."""
        if self.beside is not None:
            getattr(self.beside, what)(*args)

    def _remember(self, tab: DocTab):
        if tab.path:
            self.cfg.set_file_state(tab.path, tab.state())

    def _tab_changed(self, _index: int):
        tab = self.tab()
        self._find_stop()
        ocr_ui.tab_changed(self)
        self.side_grid.setModel(tab.side_model if tab else None)
        self.outline.fill(tab.vdoc if tab else None)
        if tab:
            tab.seen = time.monotonic()
            self.side_grid.show_row(tab.view.current)
            if tab.path:
                self.folder.set_folder(os.path.dirname(tab.path), tab.path)
            if self.findbar.isVisible():
                self.find_start(turned=True)
        if self.side.currentWidget() is self.annot_panel:
            self.annot_panel.refill(tab)
        self.tell_beside("tab_changed")
        self.update_ui()

    def doc_changed(self, tab: DocTab):
        """Volá DocTab.refresh po každé změně stran."""
        if tab is self.tab():
            self.outline.fill(tab.vdoc)
            if self.side.currentWidget() is self.annot_panel:      # i po kroku zpět
                self.annot_panel.refill(tab)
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
        marks = getattr(self, "marked_tabs", set())
        for t in self.all_tabs():
            i = self.tabs.indexOf(t)
            want = ("✓ " if t in marks else "") + t.title()          # ✓ = označená ke sloučení (Ctrl+klik)
            if self.tabs.tabText(i) != want:
                self.tabs.setTabText(i, want)
        self.setWindowTitle(f"{tab.title()} – {APP_NAME}" if tab else APP_NAME)
        history_ui.refresh(self, tab)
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
        self.cmd["view.move_out"].setEnabled(tab is not None and self.tabs.count() > 1)
        self.cmd["view.move_other"].setEnabled(tab is not None and len(self.shared.windows) > 1)
        for cid in ("go.next_diff", "go.prev_diff"):
            self.cmd[cid].setEnabled(self.beside is not None and self.beside.count() > 0)
        self.cmd["view.beside"].blockSignals(True)
        self.cmd["view.beside"].setChecked(self.beside is not None and self.beside.tab is not None)
        self.cmd["view.beside"].blockSignals(False)
        chrome.sync(self)
        self.update_status()
        self.tell_beside("refresh")

    def update_status(self):
        chrome.update_status(self)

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

    def _fill_welcome(self):
        welcome.fill(self)

    def sync_tools(self):
        chrome.sync(self)

    # ---------- soubory ----------
    def show_explorer(self, folder: str = ""):
        from . import explorer                                     # až při prvním použití: start okna ho neplatí
        return self.guarded("Průzkumník se nepodařilo otevřít", explorer.show, self, folder)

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
            if new is not None and new is not tab and new.win is self:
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
        front = self.tabs.currentWidget()                          # záložka na pozadí se načte, ale dopředu nevyskočí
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
        self.tell_beside("pause")
        self.tabs.removeTab(idx)
        tab.dispose()
        tab.deleteLater()
        new = self.add_tab(vdoc)
        self.tabs.tabBar().moveTab(self.tabs.indexOf(new), idx)
        self.tabs.setCurrentWidget(new if front is tab else front)
        new.apply_state(st)
        new.set_organizer(was_org)
        self.watcher.addPath(path)
        self.cfg.add_recent(path)
        self.tell_beside("resume", tab, new)
        self.update_ui()
        return new

    def tab_saved(self, tab: DocTab, path: str):
        """Po uložení: záložka zůstává (i s krokem zpět), jen patří k uloženému souboru."""
        if tab.path:
            self.watcher.removePath(tab.path)
        tab.saved(path)
        self._forget_recovery(tab)
        self.watcher.addPath(path)                                 # výměnou souboru sledování skončilo
        self.cfg.add_recent(path)
        self.tabs.setTabToolTip(self.tabs.indexOf(tab), path)
        if tab is self.tab():
            self.folder.set_folder(os.path.dirname(path), path)
        self.update_ui()

    def _file_changed(self, path: str):
        self._reload_timer.start()

    def _reload_changed(self):
        for tab in self.all_tabs():
            if not tab.path or not tab.changed_on_disk():
                continue
            if not os.path.isfile(tab.path):
                continue
            if tab.vdoc.dirty or not self.cfg.get("files.autoreload"):
                now = os.path.getmtime(tab.path)
                self.watcher.addPath(tab.path)
                if tab.told_mtime != now:                          # říct jednou; při uložení se okno zeptá, co s cizí verzí
                    tab.told_mtime = now
                    self.statusBar().showMessage(f"Soubor „{tab.vdoc.name}“ se na disku změnil. Máš v něm neuložené úpravy, "
                                                 "proto ho nenačítám; při uložení se zeptám.", 12000)
                    self.update_ui()
            else:
                name = tab.vdoc.name
                self.reload_tab(tab)
                self.statusBar().showMessage(f"Soubor „{name}“ se na disku změnil, načetla se nová verze.", 6000)

    # ---------- okno, relace, puštění souborů ----------
    def show_palette(self):
        pal = Palette(self.cmd, self)
        geo = self.geometry()
        field = getattr(self, "palette_btn", None)
        if field is not None and field.isVisible():            # moderní vzhled: paleta se rozbalí pod polem „Co chceš udělat?“
            corner = field.mapToGlobal(field.rect().bottomRight())
            pal.move(corner.x() - pal.width(), corner.y() + 4)
        else:
            pal.move(geo.x() + (geo.width() - pal.width()) // 2, geo.y() + 80)
        if pal.exec() and pal.chosen:
            QTimer.singleShot(0, lambda c=pal.chosen: self.cmd.run(c))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or (e.mimeData().hasFormat(PAGES_DRAG) and self.tab()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasFormat(PAGES_DRAG):                           # strany tažené z jiného dokumentu puštěné na stránku
            info = json.loads(bytes(md.data(PAGES_DRAG)).decode())
            e.setDropAction(Qt.DropAction.IgnoreAction)        # zdroj tažení nesmí strany odebrat
            e.accept()
            QTimer.singleShot(0, lambda: self.guarded("Strany se nepodařilo vložit", ops_tabs.drop_pages, self, info, None))
            return
        paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        if e.source() is not None and self.tab() is None:      # soubory z Průzkumníka puštěné zpátky na něj
            e.ignore()
            return
        e.acceptProposedAction()                               # dotaz až po návratu z události: Průzkumník Windows
        QTimer.singleShot(0, lambda: self.dropped(paths))      # jinak čeká na konec přetažení a nejde ovládat

    def dropped(self, paths):
        return self.guarded("Přetažené soubory se nepodařilo otevřít", ops_tabs.dropped, self, paths)

    def guarded(self, title: str, fn, *args):
        """Zavolá obsluhu ze slotu nebo časovače a chybu ukáže dialogem (výjimka ve slotu by nebyla vidět)."""
        try:
            return fn(*args)
        except Exception as ex:
            dialogs.error(self, title, f"{type(ex).__name__}: {ex}")

    def _restore_window(self):
        st = self.cfg.state
        self.placed = windows.set_geometry(self, st.get("geometry_2" if self.extra else "geometry"))
        try:
            if st.get("dock"):                                 # rozložení lišt se pamatuje zvlášť pro každý vzhled (číslo verze)
                self.restoreState(QByteArray(base64.b64decode(st["dock"])), STATE_VERSION[theme.modern()])
        except Exception:
            pass
        chrome.after_restore(self)
        self.dock.setVisible(self.cfg.get("ui.sidebar"))
        self.toolbar.setVisible(self.cfg.get("ui.toolbar"))
        self.fkeys.setVisible(self.cfg.get("ui.fkeys"))
        self.menuBar().setVisible(not theme.modern() or self.cfg.get("ui.menubar"))
        chrome.ensure_reachable(self)
        self._fill_welcome()
        if getattr(self.cfg, "migrated", False):
            self.statusBar().showMessage("Nabídky, horní lišta a F2–F10 jsou zase vidět. Schovat je jdou v Zobrazení; "
                                         "klasický vzhled je v Úpravy → Nastavení → Vzhled.", 15000)

    def restore_session(self):
        for p in self.cfg.state.get("session", []):
            if os.path.isfile(p):
                self.open_path(p)
        if self.cfg.state.get("windows"):                          # vytažená okna až potom, co je tohle vidět
            QTimer.singleShot(60, lambda: self._closing or windows.restore(self))

    def save_session(self):
        for t in self.all_tabs():
            self._remember(t)
        if not self.shared.leaving:
            windows.remember(self, without=self if len(self.shared.windows) > 1 else None)
        self.cfg.state["geometry_2" if self.extra else "geometry"] = windows.geometry(self)
        if not self.extra:
            self.cfg.state["dock"] = base64.b64encode(bytes(self.saveState(STATE_VERSION[theme.modern()]))).decode()
        self.cfg.save_state()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.used = time.monotonic()

    def closeEvent(self, e):
        if self._closing:
            return
        if not self.shared.leaving and not windows.may_close([self]):
            e.ignore()
            return
        self._closing = True
        last = len(self.shared.windows) == 1
        try:
            self._tidy_up(last)
        except Exception as x:                                     # okno se zavře i tak. Ven z události Qt chyba nesmí: PySide si po ní
            self.trouble = x                                       # nechá neplatnou obálku a ostatní okna by později spadla (D-113)
            traceback.print_exc()
        self.shared.windows.remove(self)
        if not last:
            windows.closed(self)
        e.accept()

    def _tidy_up(self, last: bool):
        """Okno se zavírá, neuložené je uložené nebo vědomě zahozené. Společné věci programu uklízí až poslední okno."""
        ocr_ui.close_result(self)                                  # okno výsledku OCR (uklidí nepoužitý model kontroly)
        if last and self.keeper is not None:
            self.keeper.close()
        if last:
            ops_tabs.forget_clip(self)
        job.close(self)                                            # běžící OCR nebo převod: ukončit i s potomky a uklidit
        self.save_session()
        self._find_stop()
        for i in range(self.tabs.count()):
            if not isinstance(self.tabs.widget(i), DocTab):
                self.tabs.widget(i).shutdown()                     # Průzkumník: ukončit proces náhledů
        self._reload_timer.stop()                                  # zavřené okno ještě chvíli žije: změny souborů na disku už nehlídá
        if watched := self.watcher.files():
            self.watcher.removePaths(watched)
        for t in self.all_tabs():
            self._forget_recovery(t)
            t.dispose()

    def open_external(self, url: str):
        if self.cfg.get("links.confirm") and not dialogs.confirm(self, "Otevřít odkaz", f"Otevřít ve výchozím prohlížeči?\n\n{url}"):
            return
        QDesktopServices.openUrl(QUrl(url))

    def handle_message(self, paths: list[str], merge: bool = False):
        """Zpráva od druhé spuštěné instance: otevři soubory tady (nebo je slouč do nového dokumentu) a vystup do popředí."""
        tab = None
        if merge and paths:
            ops.merge_new(self, paths)
        else:
            for p in paths:
                tab = self.open_path(p) or tab
        windows.lift(tab.win if tab else self)                     # soubor už mohl být otevřený v jiném okně
