"""Dva dokumenty vedle sebe: společný posun, výměna polovin, rozdíly textu a co se stane se záložkami (D-093)."""
import os
import shutil

import pymupdf
import pytest
import uihelp
from pdfboy.ui import beside, dialogs, menus, ops_view
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from uihelp import settle, wait

PER_PAGE = 40


def lines(n, first=0):
    return [f"radek {k} ma text {k * 7919 % 9973} a konci cislem {k * 104729 % 99991}" for k in range(first, first + n)]


def book(path, rows, per_page=PER_PAGE) -> str:
    with pymupdf.open() as d:
        for at in range(0, len(rows), per_page):
            page = d.new_page()
            for k, text in enumerate(rows[at:at + per_page]):
                page.insert_text((60, 60 + 18 * k), text, fontsize=11)
        d.save(str(path))
    return str(path)


def y_of(view, page, text) -> float:
    """Jak vysoko v okně (v pixelech od jeho horního okraje) je řádek s textem."""
    r = view.vdoc.load(page).search_for(text)[0]
    return view.page_rect_on_screen(page, r).y()


@pytest.fixture()
def two(win, app, tmp_path):
    """Okno se dvěma stejně dlouhými dokumenty: vlevo (vpředu) „a“, za ním „b“."""
    win.open_path(book(tmp_path / "b.pdf", lines(240, 1000)))
    win.open_path(book(tmp_path / "a.pdf", lines(240)))
    settle(win, app)
    return win


def pair(win):
    return os.path.basename(win.tab().path), os.path.basename(win.beside.tab.path)


def test_second_document_opens_beside_and_both_scroll_together(two, app):
    win, a = two, two.tab()
    win.cmd.run("view.beside")
    settle(win, app)
    pane = win.beside
    assert pair(win) == ("a.pdf", "b.pdf") and not pane.isHidden() and win.cmd["view.beside"].isChecked()
    assert a.view.mapTo(win.split, QPoint(0, 0)).y() == pane.view.mapTo(win.split, QPoint(0, 0)).y()      # strany začínají stejně vysoko
    assert abs(a.view.width() - pane.view.width()) <= 8
    a.view.goto(3, 0.3)
    assert pane.view.location() == pytest.approx(a.view.location(), abs=0.01) and pane.page.text() == "4 / 6"
    pane.view.goto(1, 0.5)                                         # posun vpravo vede levou polovinu
    assert a.view.location() == pytest.approx((1, 0.5), abs=0.01)
    pane.b_sync.click()
    a.view.goto(4)
    assert pane.view.location() == pytest.approx((1, 0.5), abs=0.01)
    pane.view.goto(2)
    pane.b_sync.click()                                            # zapnutí nic neposune, srovná se podle toho, jak to stojí
    assert (a.view.current, pane.view.current) == (4, 2)
    a.view.goto(3, 0.25)
    assert pane.view.location() == pytest.approx((1, 0.25), abs=0.01)
    a.view.goto(0)                                                 # na okraji se pravá zastaví a rozestup zůstane
    a.view.goto(4, 0.5)
    assert pane.view.location() == pytest.approx((2, 0.5), abs=0.01)


def test_zoom_and_layout_go_to_both_halves(two, app):
    win, a = two, two.tab()
    pane = beside.show(win)
    settle(win, app)
    a.view.set_zoom(1.5)
    assert pane.view.zoom == 1.5 and pane.view.fit is None
    pane.view.set_fit("page")
    assert a.view.fit == "page"
    win.cmd.run("view.facing")
    assert pane.view.mode == a.view.mode == "facing"
    win.cmd.run("view.facing")
    pane.set_sync(False)
    a.view.set_zoom(2.0)
    assert pane.view.fit == "page"
    pane.view.setFocus()
    win.cmd.run("view.fit_width")                                  # příkaz patří polovině, ve které je klávesnice
    assert pane.view.fit == "width" and a.view.zoom == 2.0
    win.cmd.run("go.last")
    assert pane.view.current == 5 and a.view.current == 0


def test_copy_takes_the_text_of_the_half_with_the_keyboard(two, app):
    win = two
    pane = beside.show(win)
    settle(win, app)
    win.tab().view.sel = ((0, 0), (0, 2))
    pane.view.sel = ((0, 0), (0, 1))
    pane.view.setFocus()
    assert ops_view.active_view(win) is pane.view
    win.cmd.run("edit.copy")
    assert QGuiApplication.clipboard().text() == "radek 1000"
    win.tab().view.setFocus()
    win.cmd.run("edit.copy")
    assert QGuiApplication.clipboard().text() == "radek 0 ma"


def test_halves_swap_and_the_pair_stays_together(two, app):
    win, a = two, two.tab()
    pane = beside.show(win)
    b = pane.tab
    settle(win, app)
    pane.set_sync(False)
    a.view.goto(1, 0.5)
    pane.view.goto(4, 0.25)
    pane.b_swap.click()
    assert pair(win) == ("b.pdf", "a.pdf")
    assert b.view.location() == pytest.approx((4, 0.25), abs=0.01) and pane.view.location() == pytest.approx((1, 0.5), abs=0.01)
    win.tabs.setCurrentWidget(a)                                   # klik na záložku pravého dokumentu: totéž
    assert pair(win) == ("a.pdf", "b.pdf")
    pane.pick.setCurrentIndex(win.all_tabs().index(a))
    pane._picked(win.all_tabs().index(a))                          # týž dokument dvakrát: dvě místa jednoho souboru
    assert pair(win) == ("a.pdf", "a.pdf") and not pane.b_sync.isEnabled()
    a.view.goto(5)
    assert pane.view.current == 1


def test_differences_are_marked_listed_and_stepped_through(win, app, tmp_path):
    old = lines(200)
    new = old[:50] + ["tahle veta je tu navic"] + old[50:120] + [old[120].replace("text", "obsah")] + old[121:180] + old[182:]
    win.open_path(book(tmp_path / "nova.pdf", new, 36))
    a = win.open_path(book(tmp_path / "stara.pdf", old))
    win.cmd.run("tool.compare")
    pane = win.beside
    assert pane.b_diff.isChecked() and wait(app, lambda: not pane.foot.busy(), 20)
    settle(win, app)
    texts = [pane.foot.list.item(k).text() for k in range(pane.foot.list.count())]
    assert len(texts) == 3 and pane.foot.message.startswith("3 rozdíly: jen vlevo 1, jen vpravo 1, jinak 1")
    assert "jen vpravo: „tahle veta je tu navic“" in texts[0] and "jinak: „text“ → „obsah“" in texts[1] and "jen vlevo: „radek 180" in texts[2]
    assert a.view.marks and pane.view.marks
    win.cmd.run("go.next_diff")
    assert pane.foot.now == 0
    win.cmd.run("go.next_diff")
    settle(win, app)
    page_a, page_b = pane.foot.pages(pane.foot.changes[1])
    assert (page_a, page_b) == (4, 4)
    assert y_of(a.view, 3, "radek 120 ") == pytest.approx(y_of(pane.view, 3, "radek 120 "), abs=2)            # stejně vysoko v obou
    win.cmd.run("go.prev_diff")
    assert pane.foot.now == 0
    pane.foot.list.setCurrentRow(2)
    assert a.view.current == 4 and pane.foot.now == 2
    pane.foot.b_copy.click()
    rows = QGuiApplication.clipboard().text().split("\n")
    assert len(rows) == 4 and rows[2].split("\t") == ["4", "4", "jinak", "text", "obsah"]
    pane.b_diff.click()
    assert not a.view.marks and not pane.view.marks and pane.foot.isHidden() and not win.cmd["go.next_diff"].isEnabled()


def test_scrolling_follows_the_text_not_the_page_number(win, app, tmp_path):
    """Vpravo jsou navíc tři strany textu: čtu-li vlevo řádek 150, musí být vpravo ve stejné výšce také řádek 150."""
    old = lines(240)
    win.open_path(book(tmp_path / "nova.pdf", old[:60] + lines(120, 5000) + old[60:]))
    a = win.open_path(book(tmp_path / "stara.pdf", old))
    pane = beside.show(win, diffs=True)
    assert wait(app, lambda: not pane.foot.busy(), 20)
    settle(win, app)
    a.view.show_rect(3, a.vdoc.load(3).search_for("radek 150 ")[0])
    a.view.verticalScrollBar().setValue(a.view.verticalScrollBar().value() + round(y_of(a.view, 3, "radek 150 ") - pane.line()))
    assert y_of(a.view, 3, "radek 150 ") == pytest.approx(pane.line(), abs=2)
    assert y_of(pane.view, 6, "radek 150 ") == pytest.approx(pane.line(), abs=3)
    bar = pane.view.verticalScrollBar()
    bar.setValue(bar.value() + 200)                                # a zpátky: posun vpravo vede levou
    assert y_of(a.view, 3, "radek 155 ") == pytest.approx(y_of(pane.view, 6, "radek 155 "), abs=3)


def test_differences_follow_unsaved_edits(win, app, tmp_path):
    win.open_path(book(tmp_path / "b.pdf", lines(80)))
    a = win.open_path(book(tmp_path / "a.pdf", lines(80)))
    pane = beside.show(win, diffs=True)
    assert wait(app, lambda: not pane.foot.busy(), 20) and pane.count() == 0
    assert pane.foot.message.startswith("Text obou dokumentů je stejný. Obrázky, podpisy a čáry porovnané nejsou")
    a.vdoc.delete([1])
    a.refresh()
    assert not a.view.marks and pane._again.isActive()
    pane._again.setInterval(0)
    pane._again.start()
    assert wait(app, lambda: pane.count() == 1 and not pane.foot.busy(), 20)
    assert pane.foot.changes[0].kind == "přidáno" and "radek 40 " in pane.foot.changes[0].new_text
    win.cmd.run("edit.undo")
    assert wait(app, lambda: pane.count() == 0 and not pane.foot.busy() and not pane._again.isActive(), 20)


def test_page_deleted_while_the_text_is_being_read(win, app, tmp_path):
    win.open_path(book(tmp_path / "b.pdf", lines(400)))
    a = win.open_path(book(tmp_path / "a.pdf", lines(400)))
    pane = beside.show(win, diffs=True)
    pane.foot._tick()
    a.vdoc.delete([9, 3])                                          # strany, které teprve přijdou na řadu
    a.refresh()
    assert wait(app, lambda: not pane.foot.busy() and not pane._again.isActive(), 20) and pane.count() == 2
    assert [c.kind for c in pane.foot.changes] == ["přidáno", "přidáno"]


def test_next_difference_right_after_pages_were_deleted(win, app, tmp_path):
    """Než se rozdíly po smazání stran spočítají znovu, ukazují staré na strany, které už nejsou; Alt+↓ na tom nesmí spadnout."""
    rows = lines(200)
    win.open_path(book(tmp_path / "b.pdf", rows[:170] + ["tohle je navic"] + rows[170:]))
    win.open_path(book(tmp_path / "a.pdf", rows))
    beside.show(win, diffs=True)
    assert wait(app, lambda: win.beside.count() > 0)
    win.tab().vdoc.delete([1, 2, 3, 4])
    win.tab().refresh()
    for cid in ("go.next_diff", "go.prev_diff", "go.next_diff"):
        win.beside.step(1 if "next" in cid else -1)                # přímo: výjimka ve slotu by v testu nebyla vidět
    assert wait(app, lambda: not win.beside.foot.busy() and win.beside.foot._revs[0] == win.tab().vdoc.rev)
    assert win.beside.count() > 0


def test_scans_and_unrelated_documents_are_named_as_such(win, app, pdfs, tmp_path):
    a = win.open_path(book(tmp_path / "a.pdf", lines(80)))
    pane = beside.show(win, pdfs["sken"], diffs=True)
    assert win.tab() is a and pane.tab.path == os.path.abspath(pdfs["sken"])                                 # vlevo zůstalo, co tam bylo
    assert wait(app, lambda: not pane.foot.busy(), 20)
    assert pane.foot.message.startswith("Vpravo není text, nejspíš je to sken.")
    pane.open_file(book(tmp_path / "c.pdf", ["uplne jiny obsah bez shody"] * 60))
    assert pane.b_diff.isChecked() and wait(app, lambda: not pane.foot.busy(), 20)
    assert "Společných je jen 0 % slov" in pane.foot.message and not pane.align.old


def test_closing_and_reloading_tabs(two, app, tmp_path):
    win, a = two, two.tab()
    pane = beside.show(win)
    b = pane.tab
    settle(win, app)
    a.view.goto(2, 0.4)
    book(tmp_path / "nova_b.pdf", lines(280, 1000))
    shutil.copyfile(tmp_path / "nova_b.pdf", b.path)               # pravý soubor přepsal jiný program
    new = win.reload_tab(b)
    assert pane.tab is new and win.tab() is a and pane.view.vdoc is new.vdoc and new.vdoc.page_count == 7
    assert pane.view.location() == pytest.approx((2, 0.4), abs=0.01)
    again = win.reload_tab(a)                                      # a teď levý
    assert win.tab() is again and pane.left is again and pane.tab is new
    settle(win, app)
    again.view.goto(4)
    assert pane.view.current == 4
    win.show_explorer(str(tmp_path))                               # Průzkumník má celé okno, dvojice se pak vrátí
    assert pane.isHidden() and pane.tab is new
    win.tabs.setCurrentWidget(again)
    assert not pane.isHidden() and pair(win) == ("a.pdf", "b.pdf")
    win.close_tab(win.tabs.indexOf(new))
    settle(win, app)
    assert pane.isHidden() and pane.tab is None and pane.view.vdoc is None and win.tab() is again
    assert not win.cmd["view.beside"].isChecked()
    win.open_path(str(tmp_path / "nova_b.pdf"))
    beside.show(win)
    win.close_tab()                                                # zavře se levý dokument dvojice
    settle(win, app)
    assert pane.isHidden() and win.tab() is again and win.renderer._want.keys() <= {again.view}


def test_side_panel_makes_room_and_comes_back(two, app):
    win = two
    win.dock.show()
    assert win.cfg.get("ui.sidebar") is True
    pane = beside.show(win)
    assert win.dock.isHidden() and win.cfg.get("ui.sidebar") is True                                        # schování není volba uživatele
    pane.shut()
    assert not win.dock.isHidden()
    win.dock.hide()
    beside.show(win)
    pane.shut()
    assert win.dock.isHidden()                                     # co zavřel uživatel, zůstane zavřené
    assert not pane.view.marks and win.tab().view.marks is None


def test_command_can_be_used_again_and_again(win, app, tmp_path):
    """S jedním otevřeným dokumentem se zeptá na druhý; zrušený dotaz nenechá v nabídce zaškrtnuto."""
    a = win.open_path(book(tmp_path / "a.pdf", lines(80)))
    files = [book(tmp_path / f"d{k}.pdf", lines(40 * (k + 1), 100 * k)) for k in range(3)]
    dialogs.path_hook = lambda title, default: ""
    win.cmd.run("view.beside")
    assert win.beside is None and not win.cmd["view.beside"].isChecked()
    for path in files:
        dialogs.path_hook = lambda title, default, p=path: p
        win.cmd.run("view.beside")
        settle(win, app)
        assert win.tab() is a and win.beside.tab.path == path and win.cmd["view.beside"].isChecked()
        assert win.beside.pick.currentText() == os.path.basename(path) and win.beside.pick.count() == 4
        win.close_tab(win.tabs.indexOf(win.beside.tab))
        assert win.beside.tab is None and not win.cmd["view.beside"].isChecked()
    win.beside.shut()                                              # zavření zavřeného nevadí


def test_right_half_only_reads(win, app, pdfs, tmp_path):
    path = uihelp.copy_of(pdfs, "formular", tmp_path) if "formular" in pdfs else None
    if path is None:
        with pymupdf.open() as d:
            page = d.new_page()
            w = pymupdf.Widget()
            w.field_name, w.field_type, w.rect = "jmeno", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(80, 80, 300, 110)
            page.add_widget(w)
            path = str(tmp_path / "formular.pdf")
            d.save(path)
    win.open_path(path)
    win.open_path(book(tmp_path / "a.pdf", lines(40)))
    pane = beside.show(win)
    settle(win, app)
    i, field = next((i, f) for i in range(pane.vdoc.page_count) for f in pane.view.things(i)[1])
    pane.view.goto(i)
    spot = pane.view.on_screen(i, field["rect"]).center()
    said = []
    pane.view.statusText.connect(said.append)
    QTest.mouseClick(pane.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
    assert pane.view.field_edit is None and pane.tab.view.field_edit is None and not pane.tab.vdoc.dirty
    assert any("jen čte" in s for s in said)


def test_links_in_the_right_half(two, app, tmp_path):
    """Odkaz v pravé polovině: hýbe se tou polovinou, soubor se hledá vedle jejího dokumentu a příkazy okna se nespletou."""
    from pdfboy.core.links import Link
    win, told = two, []
    win.cmd.run("view.beside")
    settle(win, app)
    win.beside.sync = False
    win.statusBar().messageChanged.connect(told.append)
    view, front = win.beside.view, win.tab()

    def click(**what):
        view.linkActivated.emit(0, Link(pymupdf.Rect(), 0, **what))
        settle(win, app)

    for act, page in (("LastPage", 5), ("PrevPage", 4), ("FirstPage", 0), ("NextPage", 1)):
        click(act=act)
        assert (view.current, front.view.current) == (page, 0)
    click(page=(0, 3))
    assert (view.current, front.view.current) == (3, 0)
    click(act="Print")                                             # okno by tisklo levý dokument
    assert any("levou polovinu" in t for t in told)
    click(file="neni.pdf", act="GoToR")
    assert any("neni.pdf" in t for t in told)
    (tmp_path / "vedle").mkdir()                                   # vpravo dokument z jiné složky, než je ten vlevo
    side = book(tmp_path / "vedle" / "c.pdf", lines(240, 500))
    book(tmp_path / "vedle" / "jiny.pdf", lines(3))
    win.beside.open_file(side)
    settle(win, app)
    click(file="jiny.pdf", act="GoToR")
    assert os.path.join("vedle", "jiny.pdf") in " ".join(t.path for t in win.all_tabs())


def test_tab_menu(two, app, tmp_path):
    win, a = two, two.tab()
    c = win.open_path(book(tmp_path / "c.pdf", lines(40)))
    win.tabs.setCurrentWidget(a)

    def do(tab, text):
        next(x for x in menus.tab_menu(win, win.tabs.indexOf(tab)).actions() if x.text() == text).trigger()
    do(c, "Ukázat vedle dokumentu, který je vpředu")
    assert pair(win) == ("a.pdf", "c.pdf")
    do(a, "Kopírovat cestu k souboru")
    assert QGuiApplication.clipboard().text() == os.path.normpath(a.path)
    do(c, "Zavřít ostatní")
    assert win.all_tabs() == [c] and win.beside.tab is None and win.tab() is c
    assert not next(x for x in menus.tab_menu(win, 0).actions() if x.text() == "Zavřít ostatní").isEnabled()


def test_both_halves_get_their_tiles(two, app):
    """Přání dlaždic jsou pro každé zobrazení zvlášť: dřív by druhé přepsalo první a polovina okna by zůstala prázdná."""
    win = two
    pane = beside.show(win)
    win.renderer.clear()
    for v in (win.tab().view, pane.view):
        v.viewport().repaint()
    assert set(win.renderer._want) == {win.tab().view, pane.view}
    settle(win, app)
    for v in (win.tab().view, pane.view):
        ref = v.vdoc.pages[0]
        assert win.renderer.tile(v.vdoc.sources[ref.src], ref.index, ref.rot, v.scale(), 0, 0) is not None
    hidden = pane.tab.view
    win.renderer.want_tiles(pane.view, [("x",)])
    pane.shut()
    assert pane.view not in win.renderer._want and hidden not in win.renderer._want
