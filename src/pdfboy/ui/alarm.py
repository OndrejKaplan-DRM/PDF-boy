"""Chyba, kterou nikdo nezachytil, se ukáže (D-125).

Výjimka v obsluze tlačítka, nabídky nebo myši skončí v sys.excepthook. Okenní program ji nemá kam vypsat, takže příkaz mlčky nic
neudělal a nebylo poznat proč. Tady se z ní stane dialog. Čeká na volnou chvíli, protože uprostřed kreslení ani zavírání se okno
otevřít nesmí, a stejná chyba se ukáže jen jednou za čas: kreslení by ji hlásilo padesátkrát za vteřinu."""
from __future__ import annotations

import sys
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

AGAIN = 30.0                                                       # po kolika vteřinách smí tatáž chyba znovu na obrazovku
UNEXPECTED = "\n\nTohle program nečekal a poslední krok se možná neprovedl celý. Zkontroluj ho, vrátit jde přes Ctrl+Z."
show_hook = None                                                   # testy: fn(text, podrobnosti) místo dialogu


def plain(e: BaseException) -> bool:
    """Má chyba celou větu pro člověka? Naše ji mají, hlášky knihoven tečkou nekončí."""
    text = str(e).strip()
    return bool(text) and (type(e).__module__.partition(".")[0] == "pdfboy" or text[0].isupper() and text[-1] in ".!?")


def words(e: BaseException) -> str:
    """Co o chybě říct. U cizí zůstane i její jméno, podle něj se dá hledat příčina."""
    return str(e).strip() if plain(e) else f"{type(e).__name__}: {e}"


class Alarm:
    def __init__(self):
        self.last: dict[str, float] = {}
        self.waiting: list[tuple[str, str]] = []
        self.busy = False

    def __call__(self, kind, e, tb):
        sys.__excepthook__(kind, e, tb)                            # při vývoji do konzole
        app, text, now = QApplication.instance(), words(e), time.monotonic()
        if app is None or not isinstance(e, Exception) or len(self.waiting) > 2 or now - self.last.get(text, -AGAIN) < AGAIN:
            return
        from traceback import format_exception
        self.last[text] = now
        self.waiting.append((text + ("" if plain(e) else UNEXPECTED), "".join(format_exception(kind, e, tb))))
        QTimer.singleShot(0, app, self.show)

    def show(self):
        if self.busy:
            return
        self.busy = True
        try:
            while self.waiting:
                (show_hook or dialog)(*self.waiting.pop(0))
        finally:
            self.busy = False


def dialog(text: str, details: str):
    app = QApplication.instance()
    box = QMessageBox(QMessageBox.Icon.Critical, "Něco se nepovedlo", text, QMessageBox.StandardButton.Ok,
                      app.activeModalWidget() or app.activeWindow())
    copy = box.addButton("Zkopírovat podrobnosti", QMessageBox.ButtonRole.ActionRole)
    box.exec()
    if box.clickedButton() is copy:
        app.clipboard().setText(details)


def install():
    sys.excepthook = Alarm()
