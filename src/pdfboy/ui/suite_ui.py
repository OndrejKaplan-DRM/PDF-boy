"""„Otevřít v…“: aktuální dokument (nebo stranu jako obrázek) předá jinému nástroji sady Boy (rozhodnutí 2a).

Nabídka se skládá až při rozbalení z toho, co leží ve společné složce vedle PDF-boy (`core/suite.py`): nic se
neinstaluje, nic se nečte při startu okna. Sourozenec dostane soubor z disku; PDF-boy mu ho neposílá jinak než jako
cestu na příkazové řádce (smlouva sady: docs/SADA_BOY.md)."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QMenu

from ..core import tools
from . import dialogs

PAGE_DPI = 200                    # strana jako obrázek pro úpravu: čitelná i po zvětšení, A4 ≈ 1654 × 2339 bodů obrazu
EMPTY = "(vedle PDF-boy není žádný další nástroj sady Boy)"


def _suite():
    from ..core import suite     # až při použití: start okna nástroje sady nehledá
    return suite


def offers(win) -> list[dict]:
    """Co nabídnout pro aktuální záložku: [{text, tip, run}] v pořadí nástrojů ve složce. Bez dokumentu nic."""
    tab = win.tab()
    if tab is None:
        return []
    suite = _suite()
    out = []
    whole = suite.offers(tab.path or "dokument.pdf")
    for tool, action in whole:
        out.append({"text": tool.label(action), "tip": f"{tool.name} {tool.version}".strip() + f" – {tool.folder}",
                    "run": lambda t=tool, a=action: open_in(win, t, a)})
    taken = {t.id for t, _a in whole}
    for tool, action in suite.offers("strana.png"):               # nástroj jen na obrázky (Paint-Boy): dostane stranu
        if tool.id in taken:
            continue
        taken.add(tool.id)
        out.append({"text": f"{tool.name} – tuto stranu jako obrázek",
                    "tip": f"{tool.name} {tool.version}".strip() + f" – {tool.folder}",
                    "run": lambda t=tool, a=action: page_as_image(win, t, a)})
    return out


def fill(win, menu: QMenu) -> None:
    """Naplní nabídku při rozbalení. Staré položky se smažou i se svými akcemi (nabídka se staví pokaždé znovu)."""
    menu.clear()
    items = offers(win)
    for it in items:
        act = menu.addAction(it["text"], it["run"])
        act.setToolTip(it["tip"])
        act.setStatusTip(it["tip"])
    if not items:
        if not win.tab():
            text = "(nejdřív otevřete dokument)"
        elif any(not t.problem for t in _suite().tools()):         # sourozenec tu je, ale tenhle soubor v okně neotvírá
            text = "(nástroje sady Boy vedle PDF-boy tento soubor neotvírají)"
        else:
            text = EMPTY
        menu.addAction(text).setEnabled(False)
    menu.addSeparator()
    menu.addAction("Kde se nástroje hledají…", lambda: where(win))
    menu.setToolTipsVisible(True)


def popup(win) -> None:
    """Příkaz „Otevřít v jiném nástroji…“ (paleta, klávesa): tatáž nabídka u kurzoru."""
    menu = QMenu(win)
    fill(win, menu)
    menu.exec(QCursor.pos())
    menu.deleteLater()


def _saved_file(win, tab, tool) -> str | None:
    """Soubor, který sourozenec dostane. Rozdělaný dokument se nepředává potichu ve staré podobě."""
    if not tab.path:
        dialogs.info(win, "Otevřít v…", f"Dokument ještě není uložený.\n\nNejdřív ho uložte (Uložit kopii, F2), "
                                        f"pak ho {tool.name} otevře.")
        return None
    if not os.path.isfile(tab.path):
        dialogs.error(win, "Otevřít v…", f"Soubor už na disku není:\n{tab.path}")
        return None
    if tab.vdoc.dirty and not dialogs.confirm(
            win, "Otevřít v…", f"Dokument má neuložené změny.\n\n{tool.name} otevře soubor tak, jak je uložený na disku "
                               f"– bez těchto změn. Pokračovat?", yes="Otevřít uloženou verzi", no="Zpět"):
        return None
    return tab.path


def _launch(win, tool, action, files: list[str]) -> bool:
    try:
        _suite().launch(tool, action, files)
    except OSError as e:
        dialogs.error(win, "Otevřít v…", f"{tool.name} se nepodařilo spustit.\n\n{e}")
        return False
    return True


def open_in(win, tool, action) -> bool:
    tab = win.tab()
    if tab is None:
        return False
    path = _saved_file(win, tab, tool)
    if path is None or not _launch(win, tool, action, [path]):
        return False
    win.statusBar().showMessage(f"{os.path.basename(path)} → {tool.name}", 6000)
    return True


def page_as_image(win, tool, action) -> str | None:
    """Aktuální strana jako PNG vedle dokumentu (u neuloženého do dočasné složky) a rovnou do nástroje na obrázky.
    Originál PDF se nemění; obrázek je nový soubor a jeho jméno říká, odkud je."""
    tab = win.tab()
    if tab is None:
        return None
    i = tab.view.current
    if tab.path:
        folder, base = os.path.dirname(tab.path), os.path.splitext(os.path.basename(tab.path))[0]
    else:
        folder, base = tempfile.mkdtemp(prefix="pdfboy-strana-"), "dokument"
    try:
        files = tools.export_images(tab.vdoc, [i], folder, f"{base}_strana", "png", PAGE_DPI)
    except OSError as e:                                           # složka jen pro čtení (CD, síť): obrázek do dočasné
        folder = tempfile.mkdtemp(prefix="pdfboy-strana-")
        try:
            files = tools.export_images(tab.vdoc, [i], folder, f"{base}_strana", "png", PAGE_DPI)
        except OSError:
            dialogs.error(win, "Otevřít v…", f"Stranu se nepodařilo uložit jako obrázek.\n\n{e}")
            return None
    if not files or not _launch(win, tool, action, files[:1]):
        return None
    win.statusBar().showMessage(f"Strana {i + 1} uložena jako {files[0]} a otevřena v {tool.name}", 10000)
    return files[0]


def where(win) -> None:
    dialogs.info(win, "Sada Boy", _suite().report())
