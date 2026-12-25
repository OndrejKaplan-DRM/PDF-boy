"""Náhodná práce s celým oknem: stovky náhodných příkazů v obou vzhledech a ve víc oknech, po každém kontrola, že drží pohromadě.

- Žádná výjimka, ani uvnitř události Qt, kde ji jinak nikdo neuvidí.
- Záložka patří právě jednomu oknu, soubor není otevřený dvakrát a přesun mezi okny na dokumentu nic nezmění.
- Pravá polovina okna ukazuje otevřený dokument a schovaná tlačítka lišty zůstávají v nabídkách.
- Odkazy, osnova a přílohy jsou po uložení stejné, jaké je ukazovalo okno.

Nalezená chyba vypíše semínko a poslední kroky. Delší běh před vydáním:
NAHODA=0:20 NAHODA_KROKU=1500 python -m pytest tests/test_random_window.py"""
import os
import random
import shutil
import sys
import traceback

import pymupdf
import pytest
import shiboken6
from PySide6.QtCore import QPoint

import uihelp
from pdfboy.core import annots, attach, comments, leftover, links, outline
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, attach_ui, dialogs, menus, mybar, ops_tabs, windows

FIRST, LAST = (int(x) for x in os.environ.get("NAHODA", "0:3").split(":"))
STEPS = int(os.environ.get("NAHODA_KROKU", "220"))
SIZES = ((768, 700), (900, 700), (1100, 760), (1400, 850))


def contents(v: VDoc) -> dict[str, list]:
    """Co má uložený soubor obsahovat. Odkaz pod pruhem zmizí schválně, proto se nepočítá."""
    go = []
    for i in range(v.page_count):
        bars = [a.rect for a in v.load(i).annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        for link in links.on_page(v, i):
            to = link.web or (links.landing(v, link) or [None])[0]
            if link.n >= 0 and to is not None and not any(pymupdf.Rect(link.rect).intersects(b) for b in bars):
                go.append(str((i, to)))
    return {"odkazy": sorted(go), "osnova": [(m.level, m.title, row) for m, row in outline.shown(v)],
            "přílohy": sorted((a.size, a.name.split(" (")[0].split(".")[0]) for a in attach.items(v))}


class Walk:
    """Jedno semínko: `win` je první okno, další si zakládá náhoda. Kroky jsou metody `do_…`, častější mají číslo v `OFTEN`."""
    OFTEN = {"open": 4, "close": 2, "save": 3, "undo": 3, "link": 2, "mark": 2, "move_out": 2, "move_other": 2, "drop": 2, "goto": 2, "copy": 2, "paste": 2}

    def __init__(self, seed: int, win, app, folder, files: list[str]):
        self.rnd, self.app, self.out, self.files = random.Random(seed), app, folder, files
        self.shared, self.w, self.n, self.log = win.shared, win, 0, []
        names = [m[3:] for m in dir(self) if m.startswith("do_")]
        self.bag = [m for m in names for _ in range(self.OFTEN.get(m, 1))]

    # ---------- pomůcky ----------
    @property
    def tab(self):
        return self.w.tab()

    def row(self) -> int:
        return self.rnd.randrange(self.tab.vdoc.page_count)

    def small(self) -> bool:
        return self.tab is not None and self.tab.vdoc.page_count < 60

    def spot(self, row: int) -> pymupdf.Rect:
        r, x, y = self.tab.vdoc.load(row).rect, self.rnd.random() * 0.6, self.rnd.random() * 0.8
        return pymupdf.Rect(r.x0 + r.width * x, r.y0 + r.height * y, r.x0 + r.width * (x + 0.3), r.y0 + r.height * (y + 0.05))

    def cmd(self, name: str) -> None:
        if self.w.cmd[name].isEnabled():
            self.w.cmd.run(name)

    def edited(self) -> None:
        annot_ui._after_edit(self.w, self.tab)

    def documents(self) -> list:
        return sorted((t.vdoc.name, t.vdoc.page_count, t.vdoc.dirty, len(t.vdoc._undo)) for w in self.shared.windows for t in w.all_tabs())

    def same_documents(self, fn) -> None:
        before = self.documents()
        fn()
        assert self.documents() == before, "přesun mezi okny změnil dokument"

    # ---------- soubory a okna ----------
    def do_open(self):
        if self.w.tabs.count() < 6:
            self.w.open_path(self.rnd.choice(self.files))

    def do_close(self):
        if self.w.tabs.count():
            self.w.close_tab(self.rnd.randrange(self.w.tabs.count()), force=True)

    def do_reload(self):
        saved = [t for t in self.w.all_tabs() if t.path]
        if saved:
            self.w.reload_tab(self.rnd.choice(saved))

    def do_switch(self):
        if self.w.all_tabs():
            self.w.tabs.setCurrentWidget(self.rnd.choice(self.w.all_tabs()))

    def do_explorer(self):
        self.w.show_explorer(self.out)

    def do_save(self):
        if self.small():
            v, path = self.tab.vdoc, os.path.join(self.out, f"ulozeno{self.n}.pdf")
            want = contents(v)
            v.save_as(path)
            u = VDoc.open(path)
            try:
                got = contents(u)
                assert u.page_count == v.page_count, "jiný počet stran po uložení"
            finally:
                u.close()
            for name, a in want.items():
                assert a == got[name], f"{name} po uložení: chybí {[x for x in a if x not in got[name]][:4]}, navíc {[x for x in got[name] if x not in a][:4]}"
            os.remove(path)

    def do_new_window(self):
        if len(self.shared.windows) < 4:
            self.cmd("view.new_window")

    def do_move_out(self):
        if len(self.shared.windows) < 5:
            self.same_documents(lambda: self.cmd("view.move_out"))

    def do_move_other(self):
        self.same_documents(lambda: self.cmd("view.move_other"))

    def do_drop(self):
        if self.tab and len(self.shared.windows) < 5:
            to = QPoint(self.rnd.randrange(800), self.rnd.randrange(800))
            self.same_documents(lambda: windows.drop(self.rnd.choice(self.w.all_tabs()), to))

    def do_close_window(self):
        if len(self.shared.windows) > 1:
            self.w.close()

    def do_quit_and_stay(self):
        """Konec programu, který člověk u neuloženého dokumentu zruší: všechna okna zůstanou."""
        if any(t.vdoc.dirty for w in self.shared.windows for t in w.all_tabs()):
            count, dialogs.save_hook = len(self.shared.windows), lambda *_a: "cancel"
            try:
                self.same_documents(lambda: windows.quit_all(self.w))
                assert len(self.shared.windows) == count and not self.shared.leaving, "zrušený konec zavřel okno"
            finally:
                dialogs.save_hook = lambda *_a: "discard"

    def do_tab_menu(self):
        if self.w.tabs.count():
            menus.tab_menu(self.w, self.rnd.randrange(self.w.tabs.count()))

    # ---------- pohled ----------
    def do_goto(self):
        if self.tab:
            self.tab.view.goto(self.row(), self.rnd.random())

    def do_zoom(self):
        if self.tab:
            self.tab.view.set_zoom(self.rnd.uniform(0.2, 2.5))

    def do_look(self):
        self.cmd(self.rnd.choice(("view.facing", "view.organizer", "view.colors_dark", "view.colors_sepia")))

    def do_resize(self):
        self.w.resize(*self.rnd.choice(SIZES))

    def do_panel(self):
        if getattr(self.w, "rail_panels", None):
            self.rnd.choice(list(self.w.rail_panels.values())).trigger()

    def do_find(self):
        if self.tab:
            self.w.find_open()
            self.w.findbar.edit.setText(self.rnd.choice(("a", "strana", "nic takového")))
            self.w.find_start()

    def do_beside(self):
        p = self.w.beside
        if not (p and p.tab):
            return self.cmd("view.beside")
        self.rnd.choice((p.swap, p.b_diff.click, p.b_sync.click, p.menu, p.shut, lambda: self.cmd("go.next_diff"), lambda: self.cmd("go.prev_diff"),
                         lambda: p.isHidden() or p._picked(self.rnd.randrange(len(self.w.all_tabs()))), lambda: p.view.goto(0, self.rnd.random())))()

    def do_toolbar(self):
        change = self.rnd.choice((lambda: mybar.show(self.w, self.rnd.choice(list(mybar.defaults(self.w))), False), lambda: mybar._hide(self.w, []),
                                  lambda: mybar.pin(self.w, self.rnd.choice(list(self.w.cmd.actions))),
                                  lambda: [mybar.unpin(self.w, c) for c in mybar.chosen(self.w)[:1]]))
        change()

    # ---------- strany ----------
    def do_undo(self):
        self.cmd("edit.undo")

    def do_redo(self):
        self.cmd("edit.redo")

    def do_pages(self):
        if self.small():
            v, row = self.tab.vdoc, self.row()
            todo = [lambda: v.rotate([row], 90), lambda: v.duplicate([row]), lambda: v.move([row], self.row()),
                    lambda: v.insert_file(row, self.rnd.choice(self.files))] + [lambda: v.delete([row])] * (v.page_count > 1)
            self.rnd.choice(todo)()
            self.tab.refresh()

    def do_same_size(self):
        if self.small():
            self.cmd("page.same_size")

    def do_copy(self):
        if self.small():
            ops_tabs.copy_pages(self.w)

    def do_paste(self):
        if not self.tab or self.small():
            ops_tabs.paste_pages(self.w)

    # ---------- co je na stranách ----------
    def do_comment(self):
        if self.tab:
            row = self.row()
            annots.note(self.tab.vdoc, row, self.spot(row).tl, f"Poznámka {self.n}")
            self.edited()

    def do_done(self):
        have = [a for a in annots.list_annots(self.tab.vdoc) if a["type"] != "Redact"] if self.tab else []
        if have:
            a = self.rnd.choice(have)
            comments.set_done(self.tab.vdoc, a["row"], a["xref"], not a.get("done"))
            self.edited()

    def do_bar(self):
        if self.tab:
            row = self.row()
            annots.redact_many(self.tab.vdoc, {row: [self.spot(row)]})
            self.edited()
            leftover.find(self.tab.vdoc)

    def do_link(self):
        if self.tab:
            row, to = self.row(), self.rnd.choice(((f"https://example.cz/{self.n}", -1), ("", self.row())))
            links.add(self.tab.vdoc, {row: [self.spot(row)]}, to)
            self.edited()

    def do_link_change(self):
        have = [(row, x) for row in range(min(6, self.tab.vdoc.page_count)) for x in links.on_page(self.tab.vdoc, row)] if self.tab else []
        if have:
            row, link = self.rnd.choice(have)
            change = self.rnd.choice(("jinam", "pryč", "následovat"))
            if change == "následovat":
                self.tab.view.linkActivated.emit(row, link)
            elif link.n >= 0:
                links.change(self.tab.vdoc, row, link.n, ("", self.row())) if change == "jinam" else links.remove(self.tab.vdoc, {row: [link.n]})
                self.edited()

    def do_mark(self):
        if self.tab:
            self.cmd("outline.add")
            self.w.outline.finish()

    def do_mark_change(self):
        items = self.w.outline.items() if self.tab else []
        if items:
            k = self.rnd.randrange(len(items))
            self.w.outline.pick(k)
            change = self.rnd.choice(("outline.rename", "outline.remove", "outline.aim", "posun", "jít"))
            if change == "posun":
                self.w.outline.step(self.rnd.choice(("up", "down", "in", "out")))
            elif change == "jít":
                self.w.outline._clicked(items[k])
            else:
                self.cmd(change)
                if editor := self.w.outline.editor():
                    editor.setText(f"Název {self.n}")
                self.w.outline.finish()

    def do_clip(self):
        if self.tab:
            have = attach.items(self.tab.vdoc)
            if have and self.rnd.random() < 0.3:
                attach.remove(self.tab.vdoc, self.rnd.choice(have))
            else:
                attach.add(self.tab.vdoc, self.rnd.choice(("a.txt", "b.pdf", "č ř.isdoc")), self.rnd.randbytes(40))
            self.edited()
            window = attach_ui.show(self.w)
            self.app.processEvents()
            window.close()

    # ---------- průchod ----------
    def step(self) -> None:
        self.n += 1
        self.w = self.rnd.choice(self.shared.windows)
        name = self.rnd.choice(self.bag)
        self.log.append(name)
        getattr(self, f"do_{name}")()
        for _ in range(self.rnd.choice((0, 1, 3, 8))):
            self.app.processEvents()
        self.check()

    def check(self) -> None:
        every = self.shared.windows
        paths = [t.path for w in every for t in w.all_tabs() if t.path]
        assert len(paths) == len(set(paths)), "soubor je otevřený dvakrát"
        assert every and all(shiboken6.isValid(w) and w.isVisible() for w in every), "zavřené okno zůstalo v seznamu"
        for w in every:
            assert all(t.win is w for t in w.all_tabs()), "záložka patří jinému oknu"
            assert not w.trouble, w.trouble
            assert w.cmd["view.move_other"].isEnabled() == (len(every) > 1 and w.tab() is not None), "příkaz Přesunout do jiného okna"
            gone, bar = set(mybar.hidden(w)), {a.objectName() for a in w.toolbar.actions() if a.isVisible()}
            assert not gone & bar, f"schované tlačítko je na liště: {gone & bar}"
            assert all(w.cmd[k].isVisible() for k in gone if k in w.cmd.actions), "schované tlačítko zmizelo i z nabídek"
            if p := w.beside:
                assert (p.tab is None) == (p.view.vdoc is None) and (p.tab is not None or p.isHidden()), "prázdná pravá polovina"
                if p.tab:
                    assert {p.tab, p.left} <= set(w.all_tabs()) and p.view.vdoc is p.tab.vdoc and w.tab() in (None, p.left), "dvojice dokumentů"
                    assert p.isHidden() == (w.tab() is None), "pravá polovina je vidět bez dokumentu vlevo"


@pytest.mark.parametrize("seed", range(FIRST, LAST))
def test_random_work_keeps_windows_together(app, pdfs, tmp_path, monkeypatch, seed):
    pymupdf.TOOLS.mupdf_display_errors(False)
    files = [shutil.copy(pdfs[k], str(tmp_path / f"{k}.pdf")) for k in ("text", "druhy", "ruzne", "sken", "formular", "velky")]
    errors: list[str] = []
    monkeypatch.setattr(sys, "excepthook", lambda *e: errors.append("".join(traceback.format_exception(*e))))
    win = uihelp.open_window(monkeypatch, tmp_path / "cfg", size=(1300, 760), ui_style=("modern", "classic")[seed % 2])
    walk = Walk(seed, win, app, str(tmp_path), files)
    dialogs.choice_hook, dialogs.save_hook = lambda *_a, **_k: None, lambda *_a: "discard"
    dialogs.path_hook = lambda *_a: walk.rnd.choice(files)
    dialogs.ask_hook = lambda _title, fields: {f["key"]: {"size": "A4", "grow": True}.get(f["key"], "vše") for f in fields}
    try:
        for _ in range(STEPS):
            walk.step()
            assert not errors, errors[0]
    except Exception as e:
        pytest.fail(f"semínko {seed}, krok {walk.n}: {type(e).__name__}: {e}\nposlední kroky: " + " | ".join(walk.log[-14:]),
                    pytrace=not isinstance(e, AssertionError))
    finally:
        uihelp.close(walk.shared.windows[0])                       # první okno mohl mezitím někdo zavřít
