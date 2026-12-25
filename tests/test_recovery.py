"""Záchrana neuložené práce po pádu programu (D-071)."""
import os
import subprocess
import sys
import textwrap

import pymupdf
import pytest

from pdfboy.config import Config
from pdfboy.core import annots, recovery, safeio
from pdfboy.core.vdoc import PageRef, VDoc
from pdfboy.ui import dialogs
from uihelp import copy_of, settle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _crash(session):
    """Jako když program spadne: zámek pustí systém, soubory zůstanou."""
    session._lock.close()
    session._lock = None


def _text(v):
    out = v.build()
    try:
        return [p.get_text().strip() for p in out]
    finally:
        out.close()


# ---------- jádro ----------
def test_snapshot_brings_back_pages_notes_and_redactions(tmp_path, pdfs):
    v = VDoc.open(pdfs["text"])
    v.insert_file(2, pdfs["druhy"])
    v.rotate([0], 90)
    v.move([1], 0)
    box = v.load(0).search_for("strana")[0] if v.load(0).search_for("strana") else pymupdf.Rect(60, 60, 200, 90)
    annots.typewriter(v, 0, pymupdf.Point(80, 300), "dopsaná řádka", 12)
    annots.redact_mark(v, 0, [box])
    s = recovery.Session(str(tmp_path))
    s.snapshot("a", v, 5.0)()
    _crash(s)
    notes = recovery.found(str(tmp_path))
    assert len(notes) == 1 and notes[0]["jmeno"] == os.path.basename(pdfs["text"])
    back, note = recovery.load(notes[0]["slozka"])
    assert back.pages == v.pages and back.dirty and back.redact_pending == v.redact_pending == 1
    assert note["cas_souboru"] == 5.0 and back.path == v.path
    assert _text(back) == _text(v)


def test_second_snapshot_writes_only_what_changed(tmp_path, pdfs):
    v = VDoc.open(pdfs["text"])
    v.rotate([0], 90)
    s = recovery.Session(str(tmp_path))
    s.snapshot("a", v, 0.0)()
    folder = os.path.join(s.folder, "a")
    first = os.path.join(folder, "zdroj-0-0.pdf")
    stamp = os.stat(first).st_mtime_ns
    assert not s.stale("a", v)
    v.rotate([1], 90)
    assert s.stale("a", v)
    s.snapshot("a", v, 0.0)()
    assert os.stat(first).st_mtime_ns == stamp                     # kopie souboru se podruhé nezapisuje
    annots.typewriter(v, 0, pymupdf.Point(80, 300), "nová", 12)
    s.snapshot("a", v, 0.0)()
    assert not os.path.exists(first) and len(os.listdir(folder)) == 2
    back, _n = recovery.load(folder)
    assert "nová" in " ".join(a.info["content"] for a in back.load(0).annots())
    s.close()
    assert not os.path.exists(s.folder)


def test_encrypted_document_stays_encrypted_in_the_snapshot(tmp_path, pdfs):
    v = VDoc.open(pdfs["locked"], "tajne") if "locked" in pdfs else None
    if v is None:
        src = str(tmp_path / "z.pdf")
        d = pymupdf.open(pdfs["text"])
        d.save(src, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="tajne", owner_pw="tajne")
        v = VDoc.open(src, "tajne")
    v.rotate([0], 90)
    annots.typewriter(v, 0, pymupdf.Point(80, 300), "nikdo nečte", 12)
    s = recovery.Session(str(tmp_path / "cfg"))
    s.snapshot("a", v, 0.0)()
    folder = os.path.join(s.folder, "a")
    pdf = next(f for f in os.listdir(folder) if f.endswith(".pdf"))
    assert pymupdf.open(os.path.join(folder, pdf)).needs_pass
    with pytest.raises(PermissionError):
        recovery.load(folder)
    tries = iter(["spatne", "tajne"])
    asked = []
    back, _n = recovery.load(folder, lambda name, wrong: asked.append(wrong) or next(tries))
    assert asked == [False, True] and back.pages[0].rot == 90
    s.close()


def test_running_window_is_left_alone_and_old_leftovers_are_swept(tmp_path, pdfs):
    v = VDoc.open(pdfs["text"])
    v.rotate([0], 90)
    s = recovery.Session(str(tmp_path))
    s.snapshot("a", v, 0.0)()
    assert recovery.found(str(tmp_path)) == [] and os.path.isdir(s.folder)      # okno běží
    _crash(s)
    assert len(recovery.found(str(tmp_path))) == 1
    note = os.path.join(s.folder, "a", recovery.NOTE)
    with open(note, encoding="utf-8") as f:
        text = f.read()
    import json
    d = json.loads(text)
    d["ulozeno"] -= (recovery.KEEP_DAYS + 1) * 86400
    with open(note, "w", encoding="utf-8") as f:
        json.dump(d, f)
    assert recovery.found(str(tmp_path)) == [] and not os.path.exists(s.folder)


# ---------- okno ----------
def _start(win):
    win._start_recovery()
    return win.keeper


def test_saved_or_closed_document_leaves_nothing_behind(app, win, work, pdfs):
    path = copy_of(pdfs, "text", work, "a.pdf")
    tab = win.open_path(path)
    settle(win, app)
    keeper = _start(win)
    assert keeper.tick(force=True) == 0 and not os.path.exists(keeper.session.folder)      # nic neuloženého = nic se nepíše
    tab.vdoc.rotate([0], 90)
    assert keeper.tick(force=True) == 1
    folder = os.path.join(keeper.session.folder, keeper.key(tab))
    assert os.path.isfile(os.path.join(folder, recovery.NOTE))
    assert keeper.tick(force=True) == 0                            # beze změny se podruhé nezapisuje
    tab.vdoc.undo()
    keeper.tick(force=True)
    assert not os.path.exists(folder)                              # vráceno zpátky = není co zachraňovat
    tab.vdoc.rotate([0], 90)
    keeper.tick(force=True)
    dialogs.confirm_hook = lambda *a: True
    win.cmd.run("file.save_over")
    assert not os.path.exists(folder) and not tab.vdoc.dirty


@pytest.mark.parametrize("which", ["zdroj", "popis", ""])
def test_snapshot_that_failed_once_is_written_again_in_full(app, win, work, pdfs, monkeypatch, which):
    """Na disku chvíli nebylo místo nebo soubor držel antivirus. Další pokus musí zapsat všechno, i kopii dokumentu, na které otisk stojí."""
    win._start_recovery()
    tab = win.open_path(copy_of(pdfs, "text", work))
    pages = tab.vdoc.page_count
    tab.vdoc.delete([0])
    real = safeio.atomic_write_bytes

    def full(path, data):
        if os.path.basename(path).startswith(which):
            raise OSError(28, "na disku není místo")
        real(path, data)
    with monkeypatch.context() as m:
        m.setattr(safeio, "atomic_write_bytes", full)
        assert win.keeper.tick(force=True) == 1
    assert win.keeper.tick(force=True) == 1, "zkusí to znovu, i když se v dokumentu nic nezměnilo"
    folder = os.path.join(win.keeper.session.folder, win.keeper.key(tab))
    assert recovery.load(folder)[0].page_count == pages - 1 and win.keeper.tick(force=True) == 0
    old = os.path.join(folder, "zdroj-0-9.pdf")                    # stará verze, kterou nejde smazat, otisk nezneplatní
    open(old, "w").close()
    tab.vdoc.rotate([0], 90)
    with monkeypatch.context() as m:
        m.setattr(os, "remove", lambda path: (_ for _ in ()).throw(PermissionError(13, "drží ho antivirus")))
        assert win.keeper.tick(force=True) == 1
    assert win.keeper.tick(force=True) == 0 and recovery.load(folder)[0].pages[0].rot == 90


def test_crash_and_restore_in_a_new_window(app, tmp_path, work, pdfs):
    from pdfboy.ui.mainwin import MainWindow
    path = copy_of(pdfs, "text", work, "smlouva.pdf")
    before = open(path, "rb").read()
    code = textwrap.dedent(f"""
        import os, sys
        sys.path[:0] = [{os.path.join(ROOT, 'src')!r}]
        from PySide6.QtWidgets import QApplication
        import pymupdf
        app = QApplication([])
        from pdfboy.config import Config
        from pdfboy.core import annots
        from pdfboy.ui.mainwin import MainWindow
        w = MainWindow(Config({str(tmp_path / 'cfg')!r}))
        w.show()
        t = w.open_path({path!r})
        t.vdoc.rotate([1], 90)
        annots.typewriter(t.vdoc, 0, pymupdf.Point(80, 300), "rozepsaná věta", 12)
        w._start_recovery()
        assert w.keeper.tick(force=True) == 1
        os._exit(9)
    """)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert p.returncode == 9, p.stderr
    w = MainWindow(Config(str(tmp_path / "cfg")))
    w.show()
    try:
        assert w.cfg.state["session"] == [path]                    # seznam otevřených souborů přežil taky
        w.open_path(path)
        settle(w, app)
        w._start_recovery()
        bar = w.recovery_bar
        assert bar is not None and "smlouva.pdf" in bar.label.text()
        bar.restore_btn.click()
        settle(w, app)
        tabs = w.all_tabs()
        assert len(tabs) == 1 and tabs[0].vdoc.dirty and tabs[0].path == path      # nahradil nezměněnou záložku
        assert tabs[0].vdoc.pages[1] == PageRef(0, 1, 90)
        assert "rozepsaná věta" in " ".join(a.info["content"] for a in tabs[0].vdoc.load(0).annots())
        assert open(path, "rb").read() == before                   # do souboru se nic nezapsalo
        dialogs.confirm_hook = lambda *a: True
        w.cmd.run("file.save_over")
        assert not tabs[0].vdoc.dirty and pymupdf.open(path)[1].rotation == 90
        assert recovery.found(str(tmp_path / "cfg")) == []
    finally:
        dialogs.confirm_hook = None
        for t in w.all_tabs():
            t.vdoc.mark_clean()
        w.close()
    left = os.path.join(str(tmp_path / "cfg"), "obnova")
    assert not os.path.isdir(left) or os.listdir(left) == []


def test_offer_can_wait_or_be_thrown_away(app, tmp_path, pdfs):
    from pdfboy.ui.mainwin import MainWindow
    cfg = str(tmp_path / "cfg")
    v = VDoc.open(pdfs["text"])
    v.rotate([0], 90)
    s = recovery.Session(cfg)
    s.snapshot("a", v, 0.0)()
    _crash(s)
    w = MainWindow(Config(cfg))
    w.show()
    try:
        w._start_recovery()
        w.recovery_bar.later_btn.click()
        assert len(recovery.found(cfg)) == 1                       # „teď ne“ nic nesmaže
        w.recovery_bar.show()
        dialogs.confirm_hook = lambda *a: False
        w.recovery_bar.drop_btn.click()
        assert len(recovery.found(cfg)) == 1
        dialogs.confirm_hook = lambda *a: True
        w.recovery_bar.drop_btn.click()
        assert recovery.found(cfg) == [] and w.recovery_bar is None
    finally:
        dialogs.confirm_hook = None
        w.close()
