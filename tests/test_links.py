"""Odkazy: kam vedou, přidání, změna, odebrání, adresy v textu a klikání v okně (core/links.py, ui/link_ui.py, D-106)."""
import os

import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pdfboy.core import links
from pdfboy.core.vdoc import VDoc
from uihelp import settle

TEXT = ["Smlouva o dílo", "Více na www.priklad.cz/cenik, dotazy na info@priklad.cz.", "Viz strana 3."]


def _file(path, pages=4) -> str:
    d = pymupdf.open()
    for n in range(pages):
        p = d.new_page()
        for k, line in enumerate(TEXT if n == 0 else [f"Strana {n + 1}"]):
            p.insert_text((72, 100 + 40 * k), line, fontname="helv")
    d.save(path)
    return str(path)


def _saved(v, work) -> list[list[dict]]:
    out = str(work / "ven.pdf")
    v.save_as(out)
    with pymupdf.open(out) as d:
        return [p.get_links() for p in d]


# ---------- co člověk napíše ----------
@pytest.mark.parametrize("text,want", [
    ("www.priklad.cz", ("https://www.priklad.cz", -1)), ("https://priklad.cz/a?b=1", ("https://priklad.cz/a?b=1", -1)),
    ("priklad.cz/cenik", ("https://priklad.cz/cenik", -1)), ("info@priklad.cz", ("mailto:info@priklad.cz", -1)),
    ("mailto:info@priklad.cz", ("mailto:info@priklad.cz", -1)), ("3", ("", 2)), ("strana 3", ("", 2)), (" str. 12 ", ("", 11)),
    ("https://příklad.cz/ceník", ("https://xn--pklad-zsa96e.cz/cen%C3%ADk", -1))])
def test_target_written_by_a_person(text, want):
    assert links.parse(text, 12) == want


@pytest.mark.parametrize("text", ["", "0", "13", "ahoj", "strana", "file:///C:/x.exe", "javascript:alert(1)", "C:\\x.pdf"])
def test_nonsense_target_is_refused(text):
    with pytest.raises(ValueError):
        links.parse(text, 12)


# ---------- přidat, změnit, odebrat ----------
def test_add_change_remove_and_undo(work):
    v = VDoc.open(_file(work / "a.pdf"))
    box = pymupdf.Rect(72, 88, 160, 104)
    links.add(v, {0: [box]}, ("https://www.priklad.cz", -1))
    links.add(v, {0: [box + (0, 40, 0, 40)]}, ("", 2))
    web, page = links.on_page(v, 0)
    assert web.web == "https://www.priklad.cz" and web.rect.contains(pymupdf.Point(100, 96)) and abs(web.rect - box) < 0.1
    assert links.landing(v, page) == (2, 0.0)
    got = _saved(v, work)[0]
    assert [g.get("uri") or g["page"] for g in got] == ["https://www.priklad.cz", 2]
    links.change(v, 0, web.n, ("", 3))
    assert links.landing(v, links.on_page(v, 0)[0])[0] == 3 and [g["page"] for g in _saved(v, work)[0]] == [3, 2]
    links.remove(v, {0: [web.n]})
    assert len(links.on_page(v, 0)) == 1 and [g["page"] for g in _saved(v, work)[0]] == [2]
    for _ in range(4):
        v.undo()
    assert not links.on_page(v, 0) and _saved(v, work)[0] == []


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_link_on_a_turned_page_sits_where_it_was_drawn(work, rot):
    d = pymupdf.open(_file(work / "a.pdf"))
    for p in d:
        p.set_cropbox(pymupdf.Rect(20, 30, 560, 800))
        p.set_rotation(rot)
    d.save(work / "b.pdf")
    v = VDoc.open(str(work / "b.pdf"))
    box = pymupdf.Rect(60, 60, 140, 80)
    links.add(v, {0: [box]}, ("", 2))
    assert abs(links.on_page(v, 0)[0].rect - box) < 0.1
    got = _saved(v, work)[0][0]
    with pymupdf.open(work / "ven.pdf") as d:
        assert abs((got["from"] * d[0].derotation_matrix).normalize() - box) < 0.1


def test_link_to_a_page_of_another_file_works_after_merge(work):
    """Cíl v jiném zdroji drží soukromý klíč; v uloženém souboru je obyčejný odkaz."""
    v = VDoc.open(_file(work / "a.pdf"))
    v.insert_file(4, _file(work / "b.pdf", 2))
    links.add(v, {0: [pymupdf.Rect(72, 88, 160, 104)]}, ("", 5))
    assert links.landing(v, links.on_page(v, 0)[0]) == (5, 0.0)
    v.move([5], 1)
    assert links.landing(v, links.on_page(v, 0)[0]) == (1, 0.0)
    assert _saved(v, work)[0][0]["page"] == 1
    with open(work / "ven.pdf", "rb") as f:
        assert links.PIN.encode() not in f.read()


# ---------- adresy v textu ----------
def _words(*lines):
    out = []
    for n, line in enumerate(lines):
        x = 0
        for k, w in enumerate(line.split()):
            out.append((x, 20 * n, x + 6 * len(w), 20 * n + 12, w, 0, n, k))
            x += 6 * len(w) + 4
    return out


def test_addresses_in_text():
    def webs(*lines):
        return list(dict.fromkeys(ln.web for ln in links.written(_words(*lines))))
    assert webs("Více na www.priklad.cz/cenik, dotazy na info@priklad.cz.") == ["https://www.priklad.cz/cenik", "mailto:info@priklad.cz"]
    assert webs("(viz https://priklad.cz/a_(b))") == ["https://priklad.cz/a_(b)"]
    assert webs("https://priklad.cz/dlouha/", "cesta/2024.html dál") == ["https://priklad.cz/dlouha/cesta/2024.html"]
    assert webs("https://priklad.cz/", "Další odstavec") == ["https://priklad.cz/"]
    assert webs("verze 1.2.3, cena 12.50, soubor a.pdf, čl. 5.") == []
    w = _words("web www.priklad.cz")
    have = [links.Link(pymupdf.Rect(w[1][:4]), 0, web="https://jinam.cz")]
    assert links.written(w, have) == []                            # skutečný odkaz má přednost


# ---------- okno ----------
@pytest.fixture()
def lwin(app, work, win):
    from pdfboy.ui import dialogs
    win.open_path(_file(work / "a.pdf"))
    settle(win, app)
    win.opened = []
    win.open_external = lambda url: win.opened.append(url)
    said = []
    dialogs.ask_hook = lambda title, fields: said.append(title) or {"to": win.answer} if win.answer is not None else None
    win.answer, win.said = None, said
    return win


def _at(win, x, y, row=0) -> QPoint:
    """Bod strany → bod okna."""
    return win.tab().view.page_rect_on_screen(row, pymupdf.Rect(x, y, x + 1, y + 1)).topLeft()


def _drag(win, a, b):
    port = win.tab().view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=_at(win, *a))
    QTest.mouseMove(port, _at(win, *b))
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=_at(win, *b))


def _click(win, x, y):
    QTest.mouseClick(win.tab().view.viewport(), Qt.MouseButton.LeftButton, pos=_at(win, x, y))


def _menu(win, x, y) -> list[str]:
    from pdfboy.ui import menus
    win.tab().view.menu_pos = _at(win, x, y)
    m = menus.view_menu(win)
    return [a.text() for a in m.actions() if a.text()]


def test_window_follows_links_and_addresses(app, lwin):
    v, view = lwin.tab().vdoc, lwin.tab().view
    links.add(v, {0: [pymupdf.Rect(72, 88, 160, 104)]}, ("", 2))
    for _ in range(3):                                             # opakovaně, po každé z první strany
        view.goto(0)
        link = view._link_at(0, pymupdf.Point(100, 96))
        view.linkActivated.emit(0, link)
        assert view.current == 2
    hit = next(ln for ln in view.links(0) if ln.web == "mailto:info@priklad.cz")
    view.linkActivated.emit(0, hit)
    assert lwin.opened == ["mailto:info@priklad.cz"]


def test_window_does_not_run_programs_from_links(app, lwin, work, monkeypatch):
    from pdfboy.ui import link_ui
    asked = []
    monkeypatch.setattr(os.path, "isfile", lambda p, real=os.path.isfile: asked.append(p) or real(p))
    tab = lwin.tab()
    for web in ("file:///C:/Windows/System32/calc.exe", "ms-word:x", "javascript:x"):
        link_ui.follow(lwin, tab, 0, links.Link(pymupdf.Rect(), 0, web=web))
    for name in ("calc.exe", "\\\\server\\slozka\\a.pdf", "//server/a.pdf", "file://server/a.pdf", "neni.pdf"):
        link_ui.follow(lwin, tab, 0, links.Link(pymupdf.Rect(), 0, file=name, act="Launch"))
    assert lwin.opened == [] and lwin.tabs.count() == 1 and not any("server" in p for p in asked)
    _file(work / "vedle.pdf", 1)
    link_ui.follow(lwin, tab, 0, links.Link(pymupdf.Rect(), 0, file="vedle.pdf", act="GoToR"))
    assert lwin.tab().path == str(work / "vedle.pdf")


def test_window_draws_changes_and_removes_links_repeatedly(app, lwin):
    """Nástroj z nabídky: tažením odkaz vznikne, kliknutím na něj se změní; dvakrát po sobě, v jednom i dalším dokumentu."""
    for turn in range(2):
        tab, view = lwin.tab(), lwin.tab().view
        lwin.cmd["link.add"].trigger()
        assert tab.tool_name == "link" and view.show_links
        lwin.answer = "strana 3"
        _drag(lwin, (72, 300), (200, 330))
        assert links.landing(tab.vdoc, links.on_page(tab.vdoc, 0)[0]) == (2, 0.0)
        lwin.answer = "www.priklad.cz"
        _click(lwin, 100, 315)
        assert links.on_page(tab.vdoc, 0)[0].web == "https://www.priklad.cz"
        QTest.keyClick(view, Qt.Key.Key_Escape)
        assert tab.tool_name is None and not view.show_links
        _click(lwin, 100, 315)
        assert lwin.opened == ["https://www.priklad.cz"] * (turn + 1)
        assert "Odebrat odkaz" in _menu(lwin, 100, 315) and "Odebrat odkaz" not in _menu(lwin, 100, 500)
        view.menu_pos = _at(lwin, 100, 315)
        lwin.cmd["link.remove"].trigger()
        assert not links.on_page(tab.vdoc, 0)
        lwin.cmd["edit.undo"].trigger()
        assert len(links.on_page(tab.vdoc, 0)) == 1
        lwin.open_path(_file(os.path.join(os.path.dirname(tab.path), f"dalsi{turn}.pdf")))
        settle(lwin, app)


def test_window_makes_a_link_from_selected_text(app, lwin):
    tab = lwin.tab()
    for n, answer in enumerate(("2", None, "4")):                  # storno uprostřed nic nepřidá
        tab.view.sel = ((0, 0), (0, 2))
        lwin.answer = answer
        lwin.cmd["link.add"].trigger()
        assert len(links.on_page(tab.vdoc, 0)) == (1, 1, 2)[n]
    tab.view.sel = ((0, 0), (0, 2))
    assert "Přidat odkaz…" in _menu(lwin, 100, 96)


def test_window_links_from_text_and_remove_all(app, lwin):
    tab = lwin.tab()
    for _ in range(2):
        lwin.cmd["link.from_text"].trigger()
        assert sorted(ln.web for ln in links.on_page(tab.vdoc, 0)) == ["https://www.priklad.cz/cenik", "mailto:info@priklad.cz"]
        assert not [ln for ln in tab.view.links(0) if ln.n < 0]    # teď už jsou to skutečné odkazy
        lwin.cmd["link.from_text"].trigger()
        assert len(links.on_page(tab.vdoc, 0)) == 2
        lwin.cmd["link.remove_all"].trigger()
        assert not links.on_page(tab.vdoc, 0) and len([ln for ln in tab.view.links(0) if ln.n < 0]) == 2


def test_window_drag_over_a_link_selects_its_text(app, lwin):
    view = lwin.tab().view
    links.add(lwin.tab().vdoc, {0: [pymupdf.Rect(72, 88, 160, 104)]}, ("", 2))
    _drag(lwin, (75, 96), (150, 96))
    assert view.selected_text().startswith("Smlouva") and view.current == 0


def test_window_setting_turns_addresses_in_text_off(app, work, monkeypatch, tmp_path):
    from uihelp import window
    with window(monkeypatch, tmp_path, links_text=False) as w:
        w.open_path(_file(work / "a.pdf"))
        settle(w, app)
        assert w.tab().view.links(0) == []
