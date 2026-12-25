"""Okno na půl obrazovky T460 (768 bodů z 1536): jde zúžit, hledání a příkazy zůstanou vidět a nic nezešedne.

Ve Windows běží testy bez písem a každý znak je široký jako vysoký, proto je tam „půlka“ širší; skutečných 768 bodů tam ověřuje
zkouška sestavené aplikace v opravdovém okně (selftest, krok „půl obrazovky“). Místně to napodobí `packaging/testy.py --bez-pisem`."""
import pytest
import uihelp
from PySide6.QtWidgets import QApplication, QPushButton, QToolButton

FULL = 1536


def half() -> int:
    fm = QApplication.fontMetrics()
    return 768 if fm.horizontalAdvance("i") < fm.horizontalAdvance("W") else 1100


@pytest.fixture(params=["modern", "classic"])
def any_win(app, pdfs, monkeypatch, tmp_path, request):
    with uihelp.window(monkeypatch, tmp_path, size=(FULL, 793), ui_style=request.param) as w:
        yield w
    uihelp.default_look(tmp_path)


@pytest.fixture()
def win(app, pdfs, monkeypatch, tmp_path):
    with uihelp.window(monkeypatch, tmp_path, size=(FULL, 793), ui_style="modern") as w:
        w.open_path(pdfs["text"])
        uihelp.settle(w, app)
        yield w
    uihelp.default_look(tmp_path)


def _to(win, app, width):
    win.resize(width, 793)
    uihelp.pump(app, 5)


def _fits(win, app) -> bool:
    _to(win, app, FULL)
    _to(win, app, half())
    return win.width() == half()


def test_every_state_of_the_window_fits(any_win, app, pdfs):
    """Úvodní strana, hledání, organizér, karty bočního panelu, dva dokumenty vedle sebe, Průzkumník: nic nedrží okno širší."""
    from pdfboy.ui import beside
    win, bad = any_win, []

    def look(name):
        uihelp.pump(app, 3)
        if not _fits(win, app):
            bad.append((name, win.width()))
    look("úvod")
    win.open_path(pdfs["text"])
    uihelp.settle(win, app)
    look("čtení")
    win.find_open()
    look("hledání")
    win.findbar.close_bar()
    win.cmd.run("view.organizer")
    look("organizér")
    win.cmd.run("view.organizer")
    win.dock.show()
    for i in range(win.side.count()):
        win.side.setCurrentIndex(i)
        look(f"karta {i}")
    win.dock.hide()
    beside.show(win, pdfs["druhy"])
    look("vedle sebe")
    win.cmd.run("view.beside")
    win.cmd.run("file.explorer")
    look("průzkumník")
    assert not bad


def test_find_options_move_to_a_menu(win, app):
    """V úzkém okně jsou volby hledání pod tlačítkem; platí dál a tlačítko ukáže, že je některá zapnutá."""
    win.find_open()
    bar = win.findbar
    assert bar.c_whole.isVisible() and not bar.b_opts.isVisible()
    _to(win, app, half())
    assert not bar.c_whole.isVisible() and bar.b_opts.isVisible() and bar.edit.width() >= 150
    act = next(a for a in bar.b_opts.menu().actions() if a.text() == bar.c_whole.text())
    act.trigger()
    assert bar.c_whole.isChecked() and bar.opts()["whole"] and bar.b_opts.text() == "Volby •"
    _to(win, app, FULL)
    bar.c_whole.setChecked(False)
    assert not act.isChecked() and bar.b_opts.text() == "Volby" and bar.c_whole.isVisible()


def test_status_gives_way_to_a_message(win, app):
    """Údaje dole ustupují od nejméně důležitých; delší zpráva programu se vejde, číslo strany zůstane."""
    lab = win.lbl
    assert all(lab[k].isVisible() for k in ("page", "zoom", "size", "ver"))
    _to(win, app, half())
    win.statusBar().showMessage("x" * 40)
    uihelp.pump(app, 2)
    assert lab["page"].isVisible() and not lab["ver"].isVisible()
    win.statusBar().showMessage("x" * 400)
    uihelp.pump(app, 2)
    assert [k for k, v in lab.items() if v.isVisible()] == ["page"]
    win.statusBar().clearMessage()
    _to(win, app, FULL)
    assert all(lab[k].isVisible() for k in ("page", "zoom", "size", "ver")) and not lab["flags"].isVisible()


def test_keys_do_not_push_back(win, app):
    """Nejmenší šířka řádku kláves se nemění podle toho, jak moc jsou popisky zrovna zkrácené."""
    before = sum(b.minimumSizeHint().width() for b in _keys(win))
    _to(win, app, half())
    assert abs(sum(b.minimumSizeHint().width() for b in _keys(win)) - before) <= len(_keys(win))      # zaokrouhlení


def _shown(win, cid) -> bool:
    b = win.toolbar.widgetForAction(win.cmd[cid])
    return b is not None and b.isVisible()


def _keys(win) -> list[QPushButton]:
    return [b for b in win.fkeys.findChildren(QPushButton) if b.objectName() == "fkey"]


def test_half_of_the_screen(win, app):
    _to(win, app, half())
    assert win.width() == half()
    assert win.palette_btn.isVisible() and _shown(win, "edit.find")
    for cid in ("file.open", "file.save_over", "file.print", "view.organizer", "tool.read"):
        assert _shown(win, cid) and win.toolbar.widgetForAction(win.cmd[cid]).toolTip()     # ikona bez popisku má nápovědu
    for b in _keys(win):
        assert b.isVisible() and (b.text() == b.full or b.toolTip() == b.full)
        assert b.fontMetrics().horizontalAdvance(b.text()) <= b.width()


def _look(win) -> list:
    out = [b.text() for b in _keys(win)] + [win.palette_btn.text()]
    for a in win.toolbar.actions():
        w = win.toolbar.widgetForAction(a)
        out.append((a.objectName(), a.isVisible(), w.width(), w.toolButtonStyle() if isinstance(w, QToolButton) else None))
    return out


def test_wide_again_brings_everything_back(win, app):
    before = _look(win)
    for width in (1400, 1100, 900, half(), 1000, FULL):
        _to(win, app, width)
    assert _look(win) == before


@pytest.mark.parametrize("width", [1400, 1100, 950, 768])
def test_gaps_between_groups_stay_thin(win, app, width):
    _to(win, app, width)
    for a in win.toolbar.actions():
        if a.isSeparator() and win.toolbar.widgetForAction(a).isVisible():
            assert win.toolbar.widgetForAction(a).width() <= 20


def test_search_stays_when_the_menu_button_joins_the_bar(win, app):
    """Bez řádku nabídek přibude na lištu ☰; lišta se musí přeměřit, jinak by hledání zmizelo pod šipkou."""
    need = win.fitter.need[False]
    _to(win, app, need[2] + 4)                                     # tak akorát na druhý stupeň
    assert win.fitter.level == 2
    win.cmd.run("view.menubar")
    uihelp.pump(app, 5)
    assert win.menu_btn.isVisible() and _shown(win, "edit.find") and win.fitter.level > 2


def test_zoom_by_keys_and_menu_still_works_in_a_narrow_window(win, app):
    _to(win, app, half())
    before = win.tab().view.zoom
    win.cmd["view.zoom_in"].trigger()
    assert win.tab().view.zoom > before and win.cmd["view.zoom_in"].isVisible()
    assert "%" in win.zoom_box.currentText()
