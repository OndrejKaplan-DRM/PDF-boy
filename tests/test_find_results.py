"""Panel nálezů a lišta hledání: klik na nález funguje i po zavření lišty, přepnutí záložky neposune čtení a počty jsou česky."""
import re
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
from uihelp import pump, settle, wait

from pdfboy.ui import dialogs, ops_view, windows
from pdfboy.ui.ops import plural

HITS = (1, 6, 10)                                                  # řádky stran, na kterých je slovo „faktura“ (dole, mimo horní výřez)


@pytest.fixture()
def shelf(tmp_path):
    """Složka se třemi dokumenty po dvanácti stranách."""
    folder = tmp_path / "slozka"
    folder.mkdir()
    for name in "abc":
        with pymupdf.open() as doc:
            for k in range(12):
                doc.new_page().insert_text((72, 700), f"strana {k + 1}" + (" faktura" if k in HITS else ""))
            doc.save(folder / f"{name}.pdf")
    return folder


def look_for(win, app, text):
    win.find_open()
    win.findbar.edit.setText(text)
    win.find_start()
    settle(win, app)


def click(win, app, row):
    lst = win.results.list
    lst.itemClicked.emit(lst.item(row))
    settle(win, app)
    pump(app)


def in_sight(tab) -> bool:
    """Je zvýrazněný nález opravdu ve výřezu okna?"""
    i, k = tab.search.current
    return tab.view.viewport().rect().contains(tab.view.page_rect_on_screen(i, tab.search.hits(i)[k][0]))


def listed(win) -> list[int]:
    return [int(re.match(r"str\. (\d+)", win.results.list.item(k).text())[1]) for k in range(win.results.list.count())]


# ---------- klik na nález ----------
def test_result_click_works_after_the_bar_is_closed(win, app, shelf):
    tab = win.open_path(str(shelf / "a.pdf"))
    look_for(win, app, "faktura")
    win.findbar.close_bar()
    pump(app)
    assert not tab.search.needle and win.results.list.count() == 3, "zvýraznění zhasne, seznam zůstane"
    click(win, app, 2)
    assert tab.view.current == 10 and tab.search.current == (10, 0) and tab.search.needle == "faktura" and in_sight(tab)
    QApplication.sendEvent(tab.view, QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert not tab.search.needle and tab.view.current == 10, "Esc zhasne zvýraznění a zůstane na místě"


def test_result_click_returns_to_the_searched_document(win, app, shelf):
    a = win.open_path(str(shelf / "a.pdf"))
    look_for(win, app, "faktura")
    win.findbar.close_bar()
    b = win.open_path(str(shelf / "b.pdf"))
    click(win, app, 1)
    assert win.tab() is a and a.view.current == 6 and b.view.current == 0
    moved = windows.move_out(win, a)                               # nálezy zůstaly v panelu prvního okna
    pump(app)
    click(win, app, 2)
    assert moved.win is not win and moved.view.current == 10 and win.tab() is b and b.view.current == 0
    moved.win.close_tab(moved.win.tabs.indexOf(moved))
    pump(app)
    click(win, app, 0)
    assert win.tab() is b and b.view.current == 0 and "už je zavřený" in win.statusBar().currentMessage()


def test_results_are_listed_by_page_wherever_the_search_starts(win, app, shelf):
    tab = win.open_path(str(shelf / "a.pdf"))
    tab.view.goto(8)
    look_for(win, app, "faktura")
    assert tab.view.current == 10 and listed(win) == [2, 7, 11], "skočí na nejbližší další, seznam je po řadě stran"


def test_result_that_is_gone_says_so(win, app, shelf):
    tab = win.open_path(str(shelf / "a.pdf"))
    look_for(win, app, "faktura")
    tab.vdoc.delete([0])
    tab.refresh()
    click(win, app, 2)
    assert "Hledej znovu" in win.statusBar().currentMessage()


# ---------- přepínání záložek s otevřenou lištou ----------
def test_turning_tabs_does_not_move_the_reading_place(win, app, shelf):
    a, b = win.open_path(str(shelf / "a.pdf")), win.open_path(str(shelf / "b.pdf"))
    b.view.goto(4)
    win.tabs.setCurrentWidget(a)
    look_for(win, app, "faktura")
    assert a.view.current == 1, "napsaný text skočí na první nález"
    a.view.goto(3)
    win.tabs.setCurrentWidget(b)
    settle(win, app)
    assert b.view.current == 4 and win.findbar.info.text().startswith("3 nálezy") and win.results.list.count() == 3
    win.find_next(1)
    assert b.view.current == 6, "další nález se hledá od místa, kde se čte"
    win.tabs.setCurrentWidget(a)
    settle(win, app)
    assert a.view.current == 3
    win.findbar.close_bar()
    assert not a.search.needle and not b.search.needle, "zhasnou nálezy ve všech prohledaných dokumentech"


@pytest.mark.parametrize("bar", ["faktura", "strana", None], ids=["totéž v liště", "něco jiného v liště", "lišta zavřená"])
def test_folder_results_stay_and_open_the_page_clicked(win, app, shelf, bar):
    win.open_path(str(shelf / "a.pdf"))
    if bar:
        look_for(win, app, bar)
    assert ops_view.find_in_folder(win, "faktura", str(shelf)) == 9
    head = win.results.head.text()
    for row, name, page in ((4, "b.pdf", 6), (8, "c.pdf", 10), (0, "a.pdf", 1)):
        click(win, app, row)
        tab = win.tab()
        assert (tab.vdoc.name, tab.view.current, tab.search.current) == (name, page, (page, 0)) and in_sight(tab)
        assert tab.search.needle == "faktura" and (not bar or win.findbar.edit.text() == "faktura")
        wait(app, lambda: False, seconds=0.25)                     # hledání odložené po změně textu v liště (0,18 s)
        assert win.results.list.count() == 9 and win.results.head.text() == head, "ze seznamu se otevírá jeden soubor za druhým"
    if bar:
        look_for(win, app, "strana 1")                             # nové hledání v dokumentu seznam nahradí
        assert listed(win) == [1, 10, 11, 12]


# ---------- počty česky ----------
def test_counts_are_said_in_czech(win, app, shelf):
    win.open_path(str(shelf / "a.pdf"))
    for text, said in (("strana 5", "1 nález"), ("faktura", "3 nálezy"), ("strana", "12 nálezů")):
        look_for(win, app, text)
        assert win.findbar.info.text() == said and win.results.head.text() == f"„{text}“: {said}"
    assert [plural(n) for n in (0, 1, 2, 4, 5, 21)] == ["0 stran", "1 strana", "2 strany", "4 strany", "5 stran", "21 stran"]


def test_no_text_in_the_window_forgets_the_plural():
    """„1 nálezů“ nebo „2 stran“: počet před podstatným jménem v druhém pádě patří do ops.plural. „z 12 stran“ je v pořádku."""
    nouns = "stran|souborů|dokumentů|nálezů|kroků|řádků|znaků|obrázků|rozdílů|poznámek|záložek|příloh"
    wrong = re.compile(r"(?<!z )(?<!„Kopírovat )\{[^{}]*\} (" + nouns + r")\b")
    allowed = ("a další (", "… všech ", "jen {pages} stran", "if n > 50")  # tam je počet vždycky větší než čtyři
    ui = Path(dialogs.__file__).parent
    bad = [f"{p.name}:{k}" for p in sorted(ui.rglob("*.py")) for k, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
           if wrong.search(line) and not any(a in line for a in allowed)]
    assert not bad, bad
