"""Obsluha příkazů: soubory, stránkové operace, schránka, nastavení. Každá funkce bere hlavní okno."""
from __future__ import annotations

import os
import subprocess
import sys

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QInputDialog, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from .. import APP_NAME, __version__, paths
from ..config import SCHEMA
from ..core import docinfo, ranges, safeio, search as csearch, tools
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
    if not dialogs.confirm(win, "Přepsat originál",
                           f"Opravdu přepsat původní soubor?\n\n{tab.path}\n\n" +
                           ("Předtím udělám zálohu vedle něj (.bak)." if bak else "Záloha je v nastavení vypnutá!"),
                           "Přepsat originál", "Storno", danger=True):
        return False
    if bak:
        try:
            safeio.backup(tab.path)
        except OSError as e:
            dialogs.error(win, "Zálohu nejde vytvořit", f"{e}\n\nOriginál nepřepisuji.")
            return False
    return _write(win, tab, tab.path)


def merge_new(win, files: list[str] | None = None):
    if files is None:
        files, _ = QFileDialog.getOpenFileNames(win, "Sloučit soubory (pořadí pak upravíš v organizéru)",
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


# ---------- stránkové operace ----------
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


def rotate(win, deg: int):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if rows:
        tab.vdoc.rotate(rows, deg)
        tab.refresh(rows if tab.organizer() else None)


def delete_pages(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if not rows:
        return
    try:
        n = tab.vdoc.delete(rows)
    except ValueError as e:
        _msg(win, str(e))
        return
    tab.refresh([min(rows[0], tab.vdoc.page_count - 1)])
    _msg(win, f"Smazáno: {plural(n)} (Ctrl+Z vrátí). Na disku se nic nezměnilo, dokud neuložíš.")


def duplicate(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if rows:
        tab.refresh(tab.vdoc.duplicate(rows))


def reverse(win):
    tab = win.tab()
    if not tab:
        return
    rows = tab.target_rows()
    tab.vdoc.reverse(rows if len(rows) > 1 else None)
    tab.refresh()


def undo(win, direction: int):
    tab = win.tab()
    if not tab:
        return
    label = tab.vdoc.undo() if direction > 0 else tab.vdoc.redo()
    if label:
        tab.refresh()
        tab.view.viewport().update()
        _msg(win, ("Vráceno: " if direction > 0 else "Znovu: ") + label, 3000)


def extract(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if not rows:
        return
    folder, base = _base(tab)
    default = safeio.unique_path(os.path.join(folder, f"{base} (strany {ranges.fmt(rows)}).pdf"))
    ans = dialogs.ask(win, "Vytáhnout strany", [
        {"key": "rows", "label": "Strany", "kind": "str", "default": ranges.fmt(rows), "tip": "např. 1-3, 5, 8-"},
        {"key": "path", "label": "Uložit do", "kind": "save", "default": default},
        {"key": "remove", "label": "", "kind": "bool", "text": "odebrat tyto strany z dokumentu", "default": False},
        {"key": "open", "label": "", "kind": "bool", "text": "otevřít nový soubor", "default": False}], ok_text="Vytáhnout")
    if not ans or not ans["path"]:
        return
    try:
        idx = ranges.parse(ans["rows"], tab.vdoc.page_count)
        tab.vdoc.save_as(ans["path"], idx) if idx == sorted(set(idx)) else _save_ordered(tab.vdoc, ans["path"], idx)
    except Exception as e:
        dialogs.error(win, "Vytažení se nepodařilo", str(e))
        return
    if ans["remove"]:
        try:
            tab.vdoc.delete(idx)
            tab.refresh()
        except ValueError as e:
            _msg(win, str(e))
    _msg(win, f"Vytaženo {len(idx)} stran → {ans['path']}", 8000)
    if ans["open"]:
        win.open_path(ans["path"])


def _save_ordered(vdoc, path: str, idx: list[int]):
    """Uloží strany v zadaném (i přeházeném nebo opakovaném) pořadí."""
    tmp = VDoc()
    tmp.sources = vdoc.sources
    tmp.pages = [vdoc.pages[i] for i in idx]
    tmp.save_as(path)


def replace_page(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if len(rows) != 1:
        _msg(win, "Vyber právě jednu stranu, kterou chceš vyměnit.")
        return
    folder, _b = _base(tab)
    path, _ = QFileDialog.getOpenFileName(win, f"Vyměnit stranu {rows[0] + 1} za…", folder, INSERT_FILTER)
    if not path:
        return
    page = 0
    try:
        probe = pymupdf.open(path)
        count = probe.page_count if not probe.needs_pass else 1
        probe.close()
    except Exception:
        count = 1
    if count > 1:
        n, ok = QInputDialog.getInt(win, "Která strana", f"Soubor má {count} stran. Použít stranu:", 1, 1, count)
        if not ok:
            return
        page = n - 1
    try:
        tab.vdoc.replace(rows[0], path, page)
    except Exception as e:
        dialogs.error(win, "Výměna se nepodařila", str(e))
        return
    tab.refresh(rows)
    _msg(win, f"Strana {rows[0] + 1} vyměněna (Ctrl+Z vrátí).")


def split(win):
    tab = win.tab()
    if not tab:
        return
    folder, base = _base(tab)
    ans = dialogs.ask(win, "Rozdělit dokument", [
        {"key": "mode", "label": "Jak", "kind": "choice", "default": "each",
         "choices": [("each", "po N stranách"), ("ranges", "podle rozsahů (části odděl středníkem)"),
                     ("bookmarks", "podle záložek první úrovně")]},
        {"key": "value", "label": "N nebo rozsahy", "kind": "str", "default": "1", "tip": "např. 5   nebo   1-3; 4-10; 11-"},
        {"key": "folder", "label": "Do složky", "kind": "folder", "default": os.path.join(folder, base + " – části")}],
        ok_text="Rozdělit")
    if not ans:
        return
    prog = dialogs.Progress(win, "Rozděluji…")
    try:
        groups = tools.split_groups(tab.vdoc, ans["mode"], ans["value"])
        files = tools.split_to_folder(tab.vdoc, groups, ans["folder"], base, prog.step)
    except Exception as e:
        prog.close()
        dialogs.error(win, "Rozdělení se nepodařilo", str(e))
        return
    prog.close()
    _msg(win, f"Vzniklo {len(files)} souborů ve složce {ans['folder']}", 10000)
    return files


# ---------- export ----------
def export_images(win):
    tab = win.tab()
    if not tab:
        return
    folder, base = _base(tab)
    rows = tab.target_rows()
    ans = dialogs.ask(win, "Strany jako obrázky", [
        {"key": "rows", "label": "Strany", "kind": "str", "default": ranges.fmt(rows) if len(rows) > 1 else "vše"},
        {"key": "fmt", "label": "Formát", "kind": "choice", "default": "png", "choices": [("png", "PNG (bezztrátový)"), ("jpg", "JPEG (menší)")]},
        {"key": "dpi", "label": "Rozlišení", "kind": "int", "default": 150, "min": 36, "max": 1200, "suffix": "DPI"},
        {"key": "gray", "label": "", "kind": "bool", "text": "ve stupních šedi", "default": False},
        {"key": "folder", "label": "Do složky", "kind": "folder", "default": os.path.join(folder, base + " – obrázky")}],
        ok_text="Exportovat")
    if not ans:
        return
    prog = dialogs.Progress(win, "Exportuji obrázky…")
    try:
        idx = ranges.parse(ans["rows"], tab.vdoc.page_count)
        files = tools.export_images(tab.vdoc, idx, ans["folder"], base, ans["fmt"], ans["dpi"], gray=ans["gray"], progress=prog.step)
    except Exception as e:
        prog.close()
        dialogs.error(win, "Export se nepodařil", str(e))
        return
    prog.close()
    _msg(win, f"Uloženo {len(files)} obrázků do {ans['folder']}", 10000)
    return files


def export_text(win):
    tab = win.tab()
    if not tab:
        return
    folder, base = _base(tab)
    path, _ = QFileDialog.getSaveFileName(win, "Text do souboru", os.path.join(folder, base + ".txt"), "Text (*.txt)")
    if path:
        n = tools.export_text(tab.vdoc, range(tab.vdoc.page_count), path)
        _msg(win, f"Uloženo {n} znaků textu → {path}" if n > 50 else "Dokument nemá textovou vrstvu (sken) – soubor je skoro prázdný.", 8000)


# ---------- schránka, info, drobnosti ----------
def copy(win):
    tab = win.tab()
    if not tab or tab.organizer():
        return
    text = tab.view.selected_text()
    if text:
        QGuiApplication.clipboard().setText(text)
        _msg(win, f"Zkopírováno {len(text)} znaků.", 2500)


def select_all(win):
    tab = win.tab()
    if tab:
        tab.grid.selectAll() if tab.organizer() else tab.view.select_all()


def copy_page_image(win):
    tab = win.tab()
    rows = tab.target_rows() if tab else []
    if rows:
        img = tab.view.render_clip(rows[0], dpi=150)
        if img is not None:
            QGuiApplication.clipboard().setImage(img)
            _msg(win, f"Strana {rows[0] + 1} zkopírována jako obrázek ({img.width()} × {img.height()} px).")


def show_info(win):
    tab = win.tab()
    if not tab or not tab.vdoc.main:
        return
    src = tab.vdoc.main
    dlg = dialogs.InfoDialog(win, f"Info – {tab.vdoc.name}", docinfo.collect(src.doc, src.path),
                             deep_fn=lambda: docinfo.collect(src.doc, src.path, deep=True))
    dlg.exec()


def reveal(win):
    tab = win.tab()
    if not tab or not tab.path:
        return
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(tab.path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(tab.path)))


def copy_path(win):
    tab = win.tab()
    if tab and tab.path:
        QGuiApplication.clipboard().setText(os.path.normpath(tab.path))
        _msg(win, "Cesta zkopírována.", 2500)


def goto_page(win):
    tab = win.tab()
    if not tab:
        return
    n, ok = QInputDialog.getInt(win, "Na stranu", f"Strana (1–{tab.vdoc.page_count}):", tab.view.current + 1, 1, tab.vdoc.page_count)
    if ok:
        tab.set_organizer(False)
        tab.view.goto(n - 1)


def set_facing(win, on: bool):
    tab = win.tab()
    if tab:
        tab.view.set_mode("facing" if on else "single")
    win.cfg.set("view.mode", "facing" if on else "single")


def set_colors(win, mode: str):
    win.renderer.set_mode(mode)
    win.cfg.set("view.colors", mode)
    for t in win.all_tabs():
        t.grid_model.reset()
        t.side_model.reset()
        t.view.viewport().update()


def set_organizer(win, on: bool):
    tab = win.tab()
    if tab:
        tab.set_organizer(on)
        win.update_ui()


def toggle_bar(win, key: str, widget):
    vis = not widget.isVisible()
    widget.setVisible(vis)
    win.cfg.set(key, vis)


def follow_link(win, tab, i: int, link: dict):
    kind = link.get("kind")
    if kind == pymupdf.LINK_GOTO and "page" in link:
        row = tab.vdoc.find_ref(tab.vdoc.pages[i].src, link["page"])
        if row < 0:
            _msg(win, "Cílová strana odkazu v dokumentu není.")
            return
        to = link.get("to")
        h = tab.vdoc.page_size(row)[1]
        tab.view.goto(row, max(0.0, min(0.95, (to.y / h) if to is not None and h else 0.0)))
    elif kind == pymupdf.LINK_URI and link.get("uri"):
        win.open_external(link["uri"])
    else:
        _msg(win, f"Odkaz mimo dokument: {link.get('file') or link.get('uri') or link.get('name') or ''}")


def tool_event(win, tab, kind: str, i: int, data):
    from . import tools_ui
    tools_ui.tool_event(win, tab, kind, i, data)


# ---------- hledání ve složce ----------
def find_in_folder(win, needle: str | None = None, folder: str | None = None, recursive: bool = False):
    tab = win.tab()
    if needle is None:
        start = os.path.dirname(tab.path) if tab and tab.path else win.cfg.state.get("last_dir", "")
        ans = dialogs.ask(win, "Hledat ve všech PDF ve složce", [
            {"key": "needle", "label": "Hledat", "kind": "str", "default": win.findbar.edit.text()},
            {"key": "folder", "label": "Složka", "kind": "folder", "default": start},
            {"key": "rec", "label": "", "kind": "bool", "text": "včetně podsložek", "default": False}], ok_text="Hledat")
        if not ans or not ans["needle"].strip() or not ans["folder"]:
            return
        needle, folder, recursive = ans["needle"], ans["folder"], ans["rec"]
    files = csearch.list_pdfs(folder, recursive)
    win.results.clear(f"Hledám „{needle}“ v {len(files)} souborech…")
    win.side.setCurrentWidget(win.results)
    win.dock.show()
    prog = dialogs.Progress(win, "Hledám ve složce…", len(files))
    total = found_files = skipped = 0
    for k, path in enumerate(files):
        if not prog.step(k, len(files), os.path.basename(path)):
            break
        hits = csearch.search_file(path, needle)
        if hits is None:
            skipped += 1
            continue
        if hits:
            found_files += 1
        for page, snip in hits:
            total += 1
            win.results.add(f"{os.path.basename(path)} · str. {page + 1}: {snip}", (path, page), path)
    prog.close()
    win.results.head.setText(f"„{needle}“: {total} stran s nálezem v {found_files} souborech z {len(files)}"
                             + (f" ({skipped} přeskočeno – heslo nebo vada)" if skipped else ""))
    return total


# ---------- nastavení a nápověda ----------
def settings(win):
    labels = {"width": "na šířku", "page": "celá strana", "none": "neměnit", "single": "jedna strana", "facing": "dvě vedle sebe",
              "normal": "běžné", "sepia": "sépie", "dark": "tmavé", "classic": "klasický (XP)", "system": "systémový", "fusion": "Fusion"}
    fields = []
    for key, (default, label, rule) in SCHEMA.items():
        cur = win.cfg.get(key)
        if isinstance(default, bool):
            fields.append({"key": key, "label": "", "kind": "bool", "text": label, "default": cur})
        elif isinstance(default, int):
            fields.append({"key": key, "label": label, "kind": "int", "default": cur, "min": rule[0], "max": rule[1]})
        elif isinstance(rule, list):
            fields.append({"key": key, "label": label, "kind": "choice", "default": cur, "choices": [(r, labels.get(r, r)) for r in rule]})
        else:
            fields.append({"key": key, "label": label, "kind": "str", "default": cur})
    ans = dialogs.ask(win, "Nastavení", fields, f"Ukládá se do: {win.cfg.folder}\nVzhled a velikost písma se projeví po novém spuštění.")
    if ans is None:
        return
    for k, v in ans.items():
        win.cfg.set(k, v, save=False)
    win.cfg.save()
    win.renderer.cache_bytes = win.cfg.get("view.cache_mb") * 1024 * 1024
    set_colors(win, win.cfg.get("view.colors"))
    win.toolbar.setVisible(win.cfg.get("ui.toolbar"))
    win.fkeys.setVisible(win.cfg.get("ui.fkeys"))
    win.dock.setVisible(win.cfg.get("ui.sidebar"))


def edit_keys(win):
    dlg = QDialog(win)
    dlg.setWindowTitle("Klávesové zkratky")
    dlg.resize(620, 640)
    table = QTableWidget(len(win.cmd.actions), 2)
    table.setHorizontalHeaderLabels(["Příkaz", "Zkratky (víc odděl čárkou a mezerou)"])
    ids = list(win.cmd.actions)
    for r, cid in enumerate(ids):
        name = QTableWidgetItem((win.cmd.groups.get(cid) or "") + ": " + win.cmd[cid].text().replace("&", ""))
        name.setFlags(Qt.ItemFlag.ItemIsEnabled)
        table.setItem(r, 0, name)
        table.setItem(r, 1, QTableWidgetItem(", ".join(s.toString() for s in win.cmd[cid].shortcuts())))
    table.resizeColumnToContents(0)
    table.horizontalHeader().setStretchLastSection(True)
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.RestoreDefaults)
    box.accepted.connect(dlg.accept)
    box.rejected.connect(dlg.reject)
    box.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
        lambda: [table.item(r, 1).setText(", ".join(win.cmd.defaults[cid])) for r, cid in enumerate(ids)])
    lay = QVBoxLayout(dlg)
    lay.addWidget(table)
    lay.addWidget(box)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return
    over = {}
    for r, cid in enumerate(ids):
        ks = [k.strip() for k in table.item(r, 1).text().split(", ") if k.strip()]
        if ks != win.cmd.defaults[cid]:
            over[cid] = ks
    win.cfg.state["keys"] = over
    win.cfg.save_state()
    win.cmd.apply_keys(over)


def keys_text(win) -> str:
    lines, last = [], None
    for cid, act in win.cmd.actions.items():
        keys = win.cmd.keys_of(cid)
        if not keys:
            continue
        group = win.cmd.groups.get(cid, "")
        if group != last:
            lines.append(f"\n{group}")
            last = group
        lines.append(f"  {keys:<28} {act.text().replace('&', '')}")
    lines.append("\nV dokumentu\n  šipky, PgUp/PgDn, mezerník    rolování; Home/End první/poslední strana\n"
                 "  Ctrl+kolečko                  zoom v místě kurzoru\n  tažení po textu               výběr textu; tažení mimo text posouvá\n"
                 "  Ctrl+tažení                   výřez oblasti do schránky jako obrázek\n  dvojklik                      výběr slova")
    lines.append("\nV organizéru (F4)\n  tažení miniatur               přesun stran;  Del smaže;  R otočí\n"
                 "  přetažení souboru z Průzkumníka   vloží PDF nebo obrázek na místo puštění")
    return "\n".join(lines).strip()


def show_keys(win):
    dlg = dialogs.InfoDialog(win, "Klávesové zkratky", [("Zkratky", [])])
    dlg.tree.setHeaderLabels(["Zkratka", "Příkaz"])
    sections, cur = [], None
    for cid, act in win.cmd.actions.items():
        keys = win.cmd.keys_of(cid)
        if keys:
            group = win.cmd.groups.get(cid, "")
            if cur is None or cur[0] != group:
                cur = (group, [])
                sections.append(cur)
            cur[1].append((keys, act.text().replace("&", "")))
    sections.append(("Myš a ostatní", [("Ctrl+kolečko", "zoom v místě kurzoru"), ("tažení po textu", "výběr textu"),
                                       ("tažení mimo text", "posun stránky"), ("Ctrl+tažení", "výřez oblasti do schránky jako obrázek"),
                                       ("dvojklik", "výběr slova"), ("tažení miniatur", "přesun stran v organizéru"),
                                       ("Del v organizéru", "smazat vybrané strany")]))
    dlg.fill(sections)
    dlg.exec()


def about(win):
    from PySide6 import __version__ as qt_ver
    dialogs.info(win, "O aplikaci",
                 f"{APP_NAME} {__version__}\nPřenosná čtečka a nástroje pro PDF. Jen pro vlastní použití.\n\n"
                 f"Nastavení: {win.cfg.folder}\nSložka aplikace: {paths.app_dir()}\n\n"
                 f"Knihovny: PyMuPDF {pymupdf.__version__} (MuPDF {pymupdf.mupdf_version}, licence AGPL-3.0), "
                 f"Qt for Python {qt_ver} (LGPL-3.0)\nZdrojový kód: github.com/OndrejKaplan-DRM/PDF-boy (AGPL-3.0)\n\n"
                 "Aplikace nepoužívá síť: nic neodesílá, nic nestahuje.")
