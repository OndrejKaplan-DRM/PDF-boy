"""Záchrana práce v okně: průběžné otisky v klidových chvílích a nabídka po pádu (nemodální pruh nahoře; D-071)."""
from __future__ import annotations

import os
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton

from ..core import recovery
from . import dialogs, windows

TICK_MS = 5000
MIN_GAP_S = 15.0                   # nejčastěji po čtvrt minutě; pomalé dokumenty podle toho, jak dlouho otisk trvá


class Keeper(QObject):
    """Hlídá neuložené dokumenty všech oken a jednou za čas uloží jejich otisk. Nejčastěji to stojí pár milisekund: kopie
    souboru se zapisuje jednou a mimo okno, potom už jen pořadí stran a změněné části. Patří programu, ne oknu, ve kterém vznikl."""

    def __init__(self, win):
        super().__init__(QApplication.instance())
        self.cfg, self.shared = win.cfg, win.shared
        self.session = recovery.Session(win.cfg.folder)
        self.next: dict[str, float] = {}
        self.thread: threading.Thread | None = None
        self.last_ms = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    @staticmethod
    def key(tab) -> str:
        """Podle dokumentu, ne podle záložky: při přesunu do jiného okna zůstává otisk platný."""
        return f"dokument-{id(tab.vdoc):x}"

    def busy(self) -> bool:
        return bool(QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton or QApplication.activeModalWidget()
                    or (self.thread and self.thread.is_alive()))

    def tick(self, force: bool = False) -> int:
        """Uloží otisky dokumentů, které se od minule změnily. Vrací jejich počet."""
        if not self.shared.windows or not force and (self.busy() or not self.cfg.get("files.recovery")):
            return 0
        jobs, now, win = [], time.monotonic(), self.shared.windows[0]
        tabs = {self.key(t): t for t in windows.tabs(win)}
        for key in [k for k in self.session.docs if k not in tabs or not tabs[k].vdoc.dirty]:
            self.session.drop(key)                                 # uloženo, vráceno zpátky nebo zavřeno
            self.next.pop(key, None)
        for key, tab in tabs.items():
            if not tab.vdoc.dirty or not self.session.stale(key, tab.vdoc) or (not force and now < self.next.get(key, 0)):
                continue
            t0 = time.perf_counter()
            try:
                jobs.append((key, self.session.snapshot(key, tab.vdoc, tab.mtime)))
            except Exception:
                self.next[key] = now + 60                          # otisk je záchranná síť: chyba nesmí rušit práci
                continue
            took = time.perf_counter() - t0
            self.last_ms = took * 1000
            self.next[key] = now + max(MIN_GAP_S, 40 * took)
        if jobs:
            self._write(jobs, force)
        if windows.remember(win):                                  # po pádu se otevře to, co bylo otevřené teď
            self.cfg.save_state()
        return len(jobs)

    def _write(self, jobs: list, wait: bool) -> None:
        def run():
            for key, job in jobs:
                try:
                    job()
                except OSError:                                    # plný nebo odpojený disk, soubor drží antivirus: příště se zkusí znovu
                    self.session.unwritten(key)
        self.thread = threading.Thread(target=run, name="obnova", daemon=True)
        self.thread.start()
        if wait:
            self.thread.join()

    def forget(self, tab) -> None:
        """Záložka je uložená nebo zavřená."""
        self._wait()
        self.session.drop(self.key(tab))

    def _wait(self) -> None:
        if self.thread and self.thread.is_alive():
            self.thread.join(10)

    def close(self) -> None:
        self.timer.stop()
        self._wait()
        self.session.close()


class RecoveryBar(QFrame):
    """Pruh „minule program skončil dřív, než se uložily změny“ s tlačítky Obnovit a Zahodit."""

    def __init__(self, win, notes: list[dict]):
        super().__init__()
        self.win, self.notes = win, notes
        self.setObjectName("recoverybar")
        self.setStyleSheet("#recoverybar { background: #e7f1ff; border-bottom: 1px solid #8fb4e3; } #recoverybar QLabel { color: #222; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 6, 4)
        names = ", ".join(f"{n['jmeno']} ({time.strftime('%d. %m. %H:%M', time.localtime(n['ulozeno']))})" for n in notes[:3])
        more = f" a další ({len(notes) - 3})" if len(notes) > 3 else ""
        self.label = QLabel(f"Program minule skončil dřív, než se uložily změny. Zachráněno: {names}{more}.")
        self.label.setWordWrap(True)
        self.restore_btn = QPushButton("Obnovit")
        self.restore_btn.setToolTip("Otevře zachráněné dokumenty s úpravami. Do souborů se nic nezapíše, dokud neuložíš.")
        self.drop_btn = QPushButton("Zahodit")
        self.later_btn = QPushButton("×")
        self.later_btn.setFixedWidth(24)
        self.later_btn.setToolTip("Teď ne. Nabídnu to zase při příštím spuštění.")
        lay.addWidget(self.label, 1)
        for b in (self.restore_btn, self.drop_btn, self.later_btn):
            lay.addWidget(b)
        self.restore_btn.clicked.connect(self.restore)
        self.drop_btn.clicked.connect(self.discard)
        self.later_btn.clicked.connect(self.hide)

    def restore(self) -> int:
        self.win.recovery_bar = None
        self.hide()
        n, bad = 0, []
        for note in self.notes:
            try:
                n += open_note(self.win, note) is not None
            except Exception as e:
                bad.append(f"• {note['jmeno']}: {e}")
        if n:
            self.win.statusBar().showMessage(f"Obnoveno dokumentů: {n}. Úpravy ještě nejsou uložené, ulož je Ctrl+S.", 15000)
        if bad:
            dialogs.error(self.win, "Některé dokumenty nejdou obnovit", "\n".join(bad) + "\n\nZachráněná data nechávám na disku.")
        self.deleteLater()
        return n

    def discard(self) -> None:
        if not dialogs.confirm(self.win, "Zahodit zachráněné změny", "Neuložené změny z minula se smažou a nepůjdou vrátit. "
                               "Souborů na disku se to netýká.", "Zahodit", "Zpět", danger=True):
            return
        for note in self.notes:
            recovery.discard(note["slozka"])
        self.win.recovery_bar = None
        self.hide()
        self.deleteLater()


def open_note(win, note: dict):
    """Otevře zachráněný dokument jako záložku s neuloženými změnami; nezměněnou záložku téhož souboru nahradí."""
    def ask(name, wrong):
        return win.password_hook(name, wrong) if win.password_hook else win._ask_password(name, wrong)
    vdoc, d = recovery.load(note["slozka"], ask)
    if vdoc.path:
        for t in windows.tabs(win):
            if t.path and os.path.normcase(t.path) == os.path.normcase(vdoc.path) and not t.vdoc.dirty:
                win = t.win
                win.close_tab(win.tabs.indexOf(t), force=True)
    tab = win.add_tab(vdoc)
    tab.mtime = d["cas_souboru"]                                   # cizí změna souboru od té doby se pozná při uložení
    if vdoc.path:
        win.watcher.addPath(vdoc.path)
    win.update_ui()
    win.keeper.tick(force=True)                                    # nový otisk pod touto relací, teprve pak smazat starý
    recovery.discard(note["slozka"])
    return tab


def offer(win) -> RecoveryBar | None:
    """Krátce po startu: zbylo něco po pádu? Nic nevyskakuje, jen se nahoře ukáže pruh."""
    if win._closing:
        return None
    notes = recovery.found(win.cfg.folder)
    if not notes:
        return None
    bar = win.recovery_bar = RecoveryBar(win, notes)
    win.centralWidget().layout().insertWidget(0, bar)
    bar.show()
    return bar
