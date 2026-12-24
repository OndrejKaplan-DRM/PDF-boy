"""Průzkumník (3d): strom složek, náhledy z pracovního procesu, otevření, sloučení označených, záložka mezi dokumenty."""
import json
import os
import shutil
import subprocess
import sys

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pdfboy.ui import explorer, explorer_model, ops_tabs
from uihelp import marks, pump, settle, wait

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def folder(pdfs, tmp_path):
    """Dvě PDF, zaheslované, vadné, obrázek, textový soubor a podsložka s jedním PDF."""
    d = tmp_path / "Doklady žluté"
    (d / "Podsložka").mkdir(parents=True)
    shutil.copy(pdfs["text"], d / "sken 10.pdf")
    shutil.copy(pdfs["druhy"], d / "sken 2.pdf")
    shutil.copy(pdfs["druhy"], d / "Podsložka" / "uvnitř.pdf")
    doc = pymupdf.open(pdfs["druhy"])
    doc.save(d / "tajný.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    doc[0].get_pixmap(dpi=40).save(d / "foto.png")
    doc.close()
    (d / "vadný.pdf").write_bytes(b"tohle neni pdf")
    (d / "poznámka.txt").write_text("nic", encoding="utf-8")
    return str(d)


def names(ex):
    return [e.name for e in ex.model.rows]


def pick(ex, *want):
    ex.select([os.path.join(ex.folder, n) for n in want])


def test_folder_listing_filter_images_and_order(win, app, folder):
    ex = win.show_explorer(folder)
    assert names(ex) == ["Podsložka", "sken 2.pdf", "sken 10.pdf", "tajný.pdf", "vadný.pdf"]       # 2 před 10, bez txt a obrázku
    ex.filter.setText("zluty")
    assert names(ex) == [] and "Filtru" in ex.list.empty
    ex.filter.setText("TAJNY")                                     # bez háčků a na velikosti písmen nezáleží
    assert names(ex) == ["tajný.pdf"]
    ex.filter.clear()
    ex.images.setChecked(True)
    assert "foto.png" in names(ex) and win.cfg.state["explorer_images"] is True
    os.utime(os.path.join(folder, "sken 10.pdf"), (2e9, 2e9))
    ex.order.setCurrentIndex(1)
    ex._set_order(1)
    assert names(ex)[:2] == ["Podsložka", "sken 10.pdf"]


def test_thumbnails_come_from_worker_and_bad_file_does_not_stop_them(win, app, folder):
    ex = win.show_explorer(folder)
    paths = [e.path for e in ex.model.files()]
    assert wait(app, lambda: all(p in ex.thumbs.last for p in paths), 60)
    state = {os.path.basename(p): ex.thumbs.last[p] for p in paths}
    assert state["sken 10.pdf"].state == "ok" and state["sken 10.pdf"].pages == 12 and not state["sken 10.pdf"].pixmap.isNull()
    assert state["tajný.pdf"].state == "zamceno" and state["vadný.pdf"].state == "chyba"
    e = next(e for e in ex.model.rows if e.name == "sken 10.pdf")
    assert ex.model.detail(e).startswith("12 stran · ")
    ex.thumbs.proc.kill()                                          # pád procesu: další složka náhledy zase dostane
    assert wait(app, lambda: not ex.thumbs.running(), 10)
    ex.go(os.path.join(folder, "Podsložka"))
    inner = os.path.join(folder, "Podsložka", "uvnitř.pdf")
    assert wait(app, lambda: inner in ex.thumbs.last, 60) and ex.thumbs.last[inner].pages == 5
    proc = ex.thumbs.proc
    assert win.close_tab(win.tabs.indexOf(ex)) and proc.state() == proc.ProcessState.NotRunning


def test_stuck_file_is_skipped(app, monkeypatch, tmp_path):
    """Proces, který neodpovídá, se po limitu ukončí a soubor dostane značku; fronta jede dál."""
    code = "import sys, time\nfor line in sys.stdin: time.sleep(60)"
    monkeypatch.setattr(explorer_model, "worker_command", lambda args: (sys.executable, ["-c", code]))
    t = explorer_model.Thumbs()
    t._limit.setInterval(300)
    seen = []
    t.ready.connect(seen.append)
    for n in ("a", "b"):
        t.get(explorer_model.Entry(str(tmp_path / n), n, False, 1, 1.0), 100)
    assert wait(app, lambda: len(seen) == 2, 20) and not t.busy()
    assert {v.state for v in t.last.values()} == {"chyba"}
    t.close()


def test_navigation_up_double_click_and_missing_folder(win, app, folder):
    ex = win.show_explorer(folder)
    pick(ex, "Podsložka")
    QTest.keyClick(ex.list, Qt.Key.Key_Return)
    assert ex.folder.endswith("Podsložka") and names(ex) == ["uvnitř.pdf"]
    QTest.keyClick(ex.list, Qt.Key.Key_Backspace)
    assert ex.folder == folder and ex.selected(dirs=True) == [os.path.join(folder, "Podsložka")]     # vidím, odkud jdu
    assert not ex.go(os.path.join(folder, "neexistuje")) and ex.folder == folder and ex.path.text() == folder
    ex.path.setText(f'"{os.path.join(folder, "Podsložka")}"')      # vložená cesta i s uvozovkami
    ex.path.returnPressed.emit()
    assert ex.folder.endswith("Podsložka")
    ex.toggle_favorite()
    assert win.cfg.state["favorites"] == [ex.folder]


def test_tree_shows_current_folder_and_click_changes_it(win, app, folder):
    ex = win.show_explorer(folder)
    tree = ex.tree
    def seen():
        r = tree.visualRect(tree.currentIndex())
        return os.path.normpath(tree.fs.filePath(tree.currentIndex())) == folder and tree.viewport().rect().contains(r.center())
    assert wait(app, seen, 20)
    inner = os.path.join(folder, "Podsložka")
    assert wait(app, lambda: tree.fs.rowCount(tree.currentIndex()) == 1, 20)
    tree.setCurrentIndex(tree.fs.index(inner))                     # jako kliknutí ve stromu
    assert ex.folder == inner and names(ex) == ["uvnitř.pdf"]


def test_open_and_return_three_times(win, app, folder):
    """Opakované použití z hlavního okna: Průzkumník → dokument → Průzkumník; záložka je jen jedna a první."""
    for name, pages in (("sken 2.pdf", 5), ("sken 10.pdf", 12), ("sken 2.pdf", 5)):
        win.cmd.run("file.explorer")
        ex = explorer.find(win)
        ex.go(folder)
        assert win.tab() is None and win.tabs.indexOf(ex) == 0 and win.tabs.currentWidget() is ex
        assert not win.cmd["file.save_over"].isEnabled()           # příkazy dokumentu se skryté záložky netýkají
        pick(ex, name)
        ex.open_selected()
        settle(win, app)
        assert win.tab().vdoc.page_count == pages
        win.close_tab(win.tabs.indexOf(win.tab()))
    assert win.close_tab(0) and win.pages.currentWidget() is win.welcome_page
    win.cmd.run("file.explorer")                                   # po zavření znovu, ve složce, kde skončil
    assert explorer.find(win).folder == folder


def test_merge_selected_in_shown_order(win, app, folder):
    ex = win.show_explorer(folder)
    pick(ex, "sken 10.pdf")
    assert not ex.b_merge.isEnabled()
    pick(ex, "sken 10.pdf", "sken 2.pdf")
    assert ex.b_merge.isEnabled() and "(2)" in ex.b_merge.text()
    before = {n: open(os.path.join(folder, n), "rb").read() for n in ("sken 2.pdf", "sken 10.pdf")}
    ex.b_merge.click()
    tab = win.tab()
    assert tab.vdoc.page_count == 17 and tab.organizer() and tab.vdoc.dirty
    out = os.path.join(folder, "spolu.pdf")
    tab.vdoc.save_as(out)
    assert marks(out)[:5] == marks(os.path.join(folder, "sken 2.pdf"))
    assert all(open(os.path.join(folder, n), "rb").read() == b for n, b in before.items())
    win.tabs.setCurrentWidget(ex)
    assert wait(app, lambda: "spolu.pdf" in names(ex), 10)         # nový soubor se ve složce ukáže sám


def test_refresh_keeps_selection(win, app, folder):
    ex = win.show_explorer(folder)
    pick(ex, "sken 2.pdf", "sken 10.pdf")
    os.remove(os.path.join(folder, "vadný.pdf"))
    assert wait(app, lambda: "vadný.pdf" not in names(ex), 10)
    assert [os.path.basename(p) for p in ex.selected()] == ["sken 2.pdf", "sken 10.pdf"]


def test_dropped_folder_and_other_tabs_ignore_explorer(win, app, folder, pdfs):
    a = win.open_path(os.path.join(folder, "sken 2.pdf"))
    win.dropped([folder])
    ex = explorer.find(win)
    assert ex.folder == folder and ex.selected() == [a.path]       # je vidět, kde leží dokument, ze kterého jdu
    b = win.open_path(os.path.join(folder, "sken 10.pdf"))
    assert win.all_tabs() == [a, b]
    assert ops_tabs.mark_tab(win, 0, shift=False) == 0             # Průzkumník ke sloučení označit nejde
    ops_tabs.mark_tab(win, win.tabs.indexOf(a), shift=False)
    assert ops_tabs.merge_open(win).vdoc.page_count == 17
    win.tabs.setCurrentWidget(ex)
    win.save_session()
    assert win.cfg.state["session"] == [a.path, b.path]
    win.update_ui()
    assert win.tabs.tabText(0) == explorer.TITLE


def test_drag_carries_files_for_open_document(win, app, folder):
    ex = win.show_explorer(folder)
    idx = [ex.model.index(i) for i, e in enumerate(ex.model.rows) if e.name.startswith("sken")]
    md = ex.model.mimeData(idx)
    assert [os.path.basename(u.toLocalFile()) for u in md.urls()] == ["sken 2.pdf", "sken 10.pdf"]
    assert not ex.model.flags(ex.model.index(0)) & Qt.ItemFlag.ItemIsDragEnabled                       # složku táhnout nejde


def test_window_start_does_not_load_explorer():
    code = ("import sys; sys.path.insert(0, 'src')\nfrom PySide6.QtWidgets import QApplication\na = QApplication([])\n"
            "from pdfboy.config import Config\nfrom pdfboy.ui.mainwin import MainWindow\nw = MainWindow(Config())\n"
            "print([m for m in sys.modules if 'explorer' in m or m.endswith('thumbs')])")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "[]", r.stderr[-800:]


def test_worker_protocol(folder):
    jobs = [{"id": 1, "cesta": os.path.join(folder, "vadný.pdf"), "px": 80}, {"id": 2, "cesta": os.path.join(folder, "sken 2.pdf"), "px": 80}]
    r = subprocess.run([sys.executable, "spustit.py", "--cli", "nahledy"], cwd=ROOT, input="".join(json.dumps(j) + "\n" for j in jobs),
                       capture_output=True, text=True, timeout=60)
    a, b = (json.loads(ln) for ln in r.stdout.splitlines())
    assert a == {"id": 1, "stav": "chyba"} and b["id"] == 2 and b["stran"] == 5 and b["png"]


def test_two_lines_never_wider_than_cell(win, app):
    fm = win.fontMetrics()
    for name in ("krátké.pdf", "Smlouva o dodávce elektřiny a plynu na rok 2026 podepsaná.pdf", "x" * 90 + ".pdf"):
        assert all(fm.horizontalAdvance(part) <= 142 for part in explorer._two_lines(fm, name, 142))
    pump(app)
