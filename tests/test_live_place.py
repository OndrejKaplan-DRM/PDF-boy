"""Čtení skenu a převod ukazují, co zrovna čtou, a dokument přitom sám listuje. Po konci je člověk zase tam, kde četl, jeho vlastní
pohyb má přednost a do míst pro „Zpět v prohlížení“ se z ukázky nepíše nic. Zavření dokumentu uprostřed čtení nic neshodí."""
import pymupdf
import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from pdfboy.ui import job as jobs
from pdfboy.ui.ocr_live import LiveRead

from uihelp import pump


@pytest.fixture
def tab(app, win, tmp_path):
    with pymupdf.open() as d:
        for i in range(10):
            d.new_page().insert_text((72, 100), f"strana {i + 1}")
        d.save(tmp_path / "dlouhy.pdf")
    t = win.open_path(str(tmp_path / "dlouhy.pdf"))
    pump(app)
    t.view.goto(3, 0.4)
    pump(app)
    return t


def place(view):
    page, high = view.location()
    return page, round(high, 2)


@pytest.mark.parametrize("end", ["finish", "stop"])
def test_reading_leads_the_window_and_brings_the_reader_back(app, tab, end):
    v = tab.view
    home, history, at = place(v), list(v.history), v.hpos
    live = LiveRead(v)
    for i in range(10):
        live.start_page(i)
        assert i in v.visible_pages(), "je vidět strana, která se čte"
        live.words([[80, 90, 120, 105, 1]])
    getattr(live, end)()
    assert place(v) == home, "po konci je člověk tam, kde četl"
    assert (v.history, v.hpos) == (history, at), "ukázka čtení není skok, na který by se člověk vracel"
    live.stop()


def test_own_move_wins_over_the_show(app, tab):
    v = tab.view
    live = LiveRead(v)
    for i in range(6):
        live.start_page(i)
    v.goto(1, 0.3)                                                 # člověk si mezitím čte jinde
    mine = place(v)
    for i in range(6, 10):
        live.start_page(i)
        assert place(v) == mine
    live.finish()
    assert place(v) == mine


def test_small_scroll_on_the_page_being_read_counts_as_own_move(app, tab):
    v = tab.view
    live = LiveRead(v)
    live.start_page(5)
    v.verticalScrollBar().setValue(v.verticalScrollBar().value() + 60)
    mine = place(v)
    live.start_page(8)
    live.stop()
    assert place(v) == mine


def test_resizing_the_window_is_not_a_move_but_zooming_is(app, win, tab):
    v = tab.view
    home = place(v)[0]
    live = LiveRead(v)
    live.start_page(5)
    win.resize(win.width() - 180, win.height() - 90)
    pump(app)
    live.start_page(8)
    assert 8 in v.visible_pages()
    live.finish()
    assert place(v)[0] == home
    live.stop()
    live = LiveRead(v)
    live.start_page(5)
    v.set_zoom(v.zoom * 1.3)                                       # chce si čtenou stranu prohlédnout zblízka
    live.start_page(8)
    live.finish()
    assert place(v)[0] == 5
    live.stop()


class _Proc:
    """Pracovní proces, který už nic nepošle."""
    def readAllStandardOutput(self):
        return b""

    readAllStandardError = readAllStandardOutput


def test_document_closed_during_reading_does_not_swallow_the_result(app, win, tab):
    got = []
    job = {"what": "OCR", "tab": tab, "proc": _Proc(), "buf": b"", "err": b"", "report": {"strany": 3},
           "finish": lambda w, j, rep, err: got.append(rep), "page_text": lambda j, m: ""}
    win.ocr_job = job
    jobs.live_event(job, {"text": "strana", "strana": 6})
    assert job["live"].page == 5
    assert win.close_tab(force=True)
    pump(app)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    jobs.live_event(job, {"text": "strana", "strana": 7})
    jobs._done(win, job, 0)
    assert got == [{"strany": 3}] and win.ocr_job is None
