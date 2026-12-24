"""Obsluha příkazů nad soubory: uložit, sloučit, vložit. Každá funkce bere hlavní okno.
Strany dokumentu: ops_pages.py; schránka, zobrazení a hledání ve složce: ops_view.py; víc záložek naráz: ops_tabs.py."""
from __future__ import annotations

import os

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog

from ..core import safeio
from ..core.vdoc import IMAGE_EXT, NeedsPassword, VDoc, WrongPassword
from . import dialogs

INSERT_FILTER = ("PDF a obrázky (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;PDF (*.pdf);;Vše (*)")


def _msg(win, text: str, ms: int = 6000):
    win.statusBar().showMessage(text, ms)


def _base(tab) -> tuple[str, str]:
    """(složka, jméno bez přípony) aktuálního dokumentu; u nového dokumentu poslední použitá složka."""
    if tab.path:
        return os.path.dirname(tab.path), os.path.splitext(os.path.basename(tab.path))[0]
    src = tab.vdoc.main
    folder = os.path.dirname(src.path) if src else tab.win.cfg.state.get("last_dir", os.path.expanduser("~"))
    return folder, "sloučeno"


# ---------- ukládání ----------
def _sign_ok(win, tab) -> bool:
    if tab.vdoc.dirty and tab.vdoc.has_signatures():
        return dialogs.confirm(win, "Podepsaný dokument",
                               "Dokument obsahuje elektronický podpis.\n\nV uložené upravené verzi už podpis nebude platný "
                               "(každá změna obsahu ho zneplatní). Originál na disku zůstane beze změny, pokud ho nepřepíšeš.\n\nPokračovat?",
                               "Uložit bez platného podpisu", "Storno", danger=True)
    return True


def plural(n: int, one: str = "strana", few: str = "strany", many: str = "stran") -> str:
    return f"{n} {one if n == 1 else few if 2 <= n <= 4 else many}"


def _redact_ok(win, tab) -> bool:
    n = tab.vdoc.redact_pending
    if n <= 0:
        return True
    return dialogs.confirm(win, "Začernění",
                           f"V ukládaném souboru bude nevratně začerněno oblastí: {n}.\nObsah pod nimi (text i obraz) se odstraní "
                           "a po uložení ověřím, že tam žádný text nezbyl.\n\nPokračovat?", "Začernit a uložit", "Storno", danger=True)


def _write(win, tab, path: str) -> bool:
    vdoc = tab.vdoc
    if not _redact_ok(win, tab):
        return False
    n = vdoc.page_count
    locked = any(os.path.abspath(s.path) == os.path.abspath(path) and s.data is None and s.kind == "pdf" for s in vdoc.sources)
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        if locked:                                   # cíl je náš vlastní otevřený (zamčený) soubor
            tmp = safeio.unique_path(path + ".nove.pdf")
            vdoc.save_as(tmp)
            for s in vdoc.sources:
                s.doc.close()
            os.replace(tmp, path)
        else:
            vdoc.save_as(path)
        check = pymupdf.open(path)                   # kontrola: uložený soubor jde otevřít a má všechny strany
        ok = True
        if check.needs_pass:
            pw = vdoc.saved_password()
            ok = bool(pw is not None and check.authenticate(pw))
        if ok and check.page_count != n:
            check.close()
            raise OSError("uložený soubor nemá očekávaný počet stran")
        check.close()
    except Exception as e:
        QGuiApplication.restoreOverrideCursor()
        dialogs.error(win, "Uložení se nepodařilo", f"{path}\n\n{e}\n\nOriginál zůstal beze změny.")
        return False
    QGuiApplication.restoreOverrideCursor()
    win.reload_tab(tab, path)
    _msg(win, f"Uloženo: {path} ({safeio.human_size(os.path.getsize(path))})", 8000)
    return True


def save_copy(win, path: str | None = None) -> bool:
    tab = win.tab()
    if not tab or not _sign_ok(win, tab):
        return False
    if path is None:
        folder, base = _base(tab)
        default = safeio.copy_name(os.path.join(folder, base + ".pdf"), win.cfg.get("save.suffix")) if tab.path \
            else safeio.unique_path(os.path.join(folder, base + ".pdf"))
        path, _ = QFileDialog.getSaveFileName(win, "Uložit kopii", default, "PDF (*.pdf)")
        if not path:
            return False
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    path = os.path.abspath(path)
    if tab.path and path == os.path.abspath(tab.path):
        return save_over(win, asked=False)
    return _write(win, tab, path)


def save_over(win, asked: bool = False) -> bool:
    tab = win.tab()
    if not tab:
        return False
    if not tab.path or not tab.path.lower().endswith(".pdf"):
        return save_copy(win)
    if not _sign_ok(win, tab):
        return False
    bak = win.cfg.get("files.backup")
    done = win.__dict__.setdefault("saved_over", set())       # soubory přepsané v této relaci: záloha originálu už existuje
    again = os.path.abspath(tab.path) in done
    if not asked and not again and not dialogs.confirm(
            win, "Uložit do původního souboru",
            f"Uložit změny do souboru?\n\n{tab.path}\n\n" +
            (f"Původní verzi nejdřív schovám vedle něj jako {os.path.basename(safeio.backup_name(tab.path))}." if bak
             else "Záloha je v nastavení vypnutá!"),
            "Uložit", "Storno", danger=not bak):
        return False
    if bak and not again:
        try:
            safeio.backup(tab.path)
        except OSError as e:
            dialogs.error(win, "Zálohu nejde vytvořit", f"{e}\n\nOriginál nepřepisuji.")
            return False
    ok = _write(win, tab, tab.path)
    if ok:
        done.add(os.path.abspath(tab.path))                     # další Ctrl+S už se neptá ani nezálohuje znovu (D-037)
    return ok


def merge_new(win, files: list[str] | None = None):
    if files is None:
        files, _ = QFileDialog.getOpenFileNames(win, "Vyber soubory ke sloučení (Ctrl+klik = víc souborů); "
                                                "uložíš je až potom – Uložit kopii (F2)",
                                                win.cfg.state.get("last_dir", ""), INSERT_FILTER)
    if not files:
        return None
    v = VDoc()
    for p in files:
        _insert_one(win, v, v.page_count, p, False)
    if v.page_count == 0:
        v.close()
        return None
    v._undo.clear()
    tab = win.add_tab(v)
    tab.set_organizer(True)
    win.update_ui()
    _msg(win, f"Sloučeno {len(files)} souborů, {v.page_count} stran. Pořadí uprav tažením, pak Uložit kopii (F2).", 10000)
    return tab


def _insert_one(win, vdoc, at: int, path: str, fit_a4: bool) -> list[int]:
    pw, wrong = None, False
    while True:
        try:
            return vdoc.insert_file(at, path, pw, fit_a4)
        except (NeedsPassword, WrongPassword) as e:
            wrong = isinstance(e, WrongPassword)
            pw = win.password_hook(path, wrong) if win.password_hook else win._ask_password(path, wrong)
            if pw is None:
                return []
        except Exception as e:
            dialogs.error(win, "Soubor nejde vložit", f"{path}\n\n{e}")
            return []


def insert_files(win, files: list[str] | None = None, at: int | None = None, fit_a4: bool | None = None):
    tab = win.tab()
    if not tab:
        return merge_new(win, files)
    if files is None:
        folder, _b = _base(tab)
        files, _ = QFileDialog.getOpenFileNames(win, "Vložit soubory", folder, INSERT_FILTER)
    if not files:
        return None
    if at is None:
        rows = tab.target_rows()
        at = (max(rows) + 1) if rows else tab.vdoc.page_count
    has_img = any(os.path.splitext(f)[1].lower().lstrip(".") in IMAGE_EXT for f in files)
    if has_img and fit_a4 is None:
        ans = dialogs.ask(win, "Vložit obrázky", [{"key": "a4", "label": "Velikost stránky", "kind": "choice", "default": False,
                                                   "choices": [(False, "podle obrázku"), (True, "A4, obrázek vepsaný s okrajem")]}])
        if ans is None:
            return None
        fit_a4 = ans["a4"]
    new: list[int] = []
    for p in files:
        rows = _insert_one(win, tab.vdoc, at, p, bool(fit_a4))
        new += rows
        at += len(rows)
    if new:
        tab.refresh(new)
        _msg(win, f"Vloženo: {plural(len(new))} (Ctrl+Z vrátí).")
    return new
