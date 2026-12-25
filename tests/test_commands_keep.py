"""Co který příkaz smí změnit. Každý příkaz nabídek se spustí nad třemi rozečtenými dokumenty, na dotazy odpoví výchozí volbou a porovná
se, co se v oknech změnilo. Příkaz, který se na něco ptal, se pustí ještě jednou a dotaz zruší; pak se nesmí změnit nic.

Rozbor deníku 2026-12-25: čtvrtina chyb byl stav okna (místo čtení, cizí dokument, nastavení, rozepsaný text) a zkoušky jednotlivých
funkcí je neviděly, protože se dívaly jen na to, co funkce udělat má. Tahle se dívá na všechno ostatní, i u příkazů, které teprve
přibudou. Když spadne, je to buď chyba, nebo nový záměr: ten patří do tabulky MAY."""
import sys
import traceback
from fnmatch import fnmatch

import pymupdf
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtPrintSupport import QPrintDialog, QPrintPreviewDialog
from PySide6.QtWidgets import QColorDialog, QDialog, QFileDialog, QInputDialog, QMessageBox

import uihelp
from pdfboy.core import annots, snap, steady
from pdfboy.ui import annot_ui, dialogs, job, windows

GROUPS = ("file", "edit", "view", "go", "page", "tool", "outline", "annot", "redact", "link", "form", "sig", "help")
PANEL = "panel zvětšení ui.sidebar"
MAY = (                                                            # první vzor, který sedí, platí; „obsah“ znamená úpravu dokumentu vpředu
    ("file.explorer", "vpředu"), ("file.merge_open", "vpředu záložky"), ("file.save_copy", "vpředu záložky"), ("file.save_over", "neuložené"),
    ("file.close", "vpředu záložky"), ("file.quit", "konec"),
    ("edit.undo", "obsah"), ("edit.redo", "obsah"), ("edit.select_all", "výběr"), ("edit.find*", "hledání"), ("edit.fix_*", "nástroj"),
    ("view.facing", "zvětšení místo view.mode"), ("view.move_out", "vpředu záložky okna zvětšení"), ("view.new_window", "okna"),
    ("view.colors_*", "view.colors"), ("view.organizer", "organizér"), ("view.sidebar", PANEL), ("view.toolbar", "zvětšení ui.toolbar"),
    ("view.fkeys", "zvětšení ui.fkeys"), ("view.menubar", "zvětšení ui.menubar"), ("view.*", "zvětšení"),
    ("go.*_file", "vpředu záložky"), ("go.*_tab", "vpředu"), ("go.*", "místo"),
    ("page.*", "obsah místo nástroj"), ("tool.meta*", "obsah"), ("tool.compare*", "zvětšení"),
    ("outline.add", "obsah " + PANEL), ("outline.*", PANEL), ("annot.panel", PANEL),
    ("annot.*", "nástroj"), ("redact.area", "nástroj"), ("link.add", "nástroj"),
)


class Desk:
    """Okno se třemi dokumenty, vpředu je `a` s poznámkou. Dialogy nečekají: odpoví `yes`, nebo se zruší, a zapíšou se do `asked`."""

    def __init__(self, app, monkeypatch, tmp_path):
        self.app, self.patch, self.tmp, self.win = app, monkeypatch, tmp_path, None
        self.yes, self.asked, self.wrong, self.n = True, [], [], 0
        monkeypatch.setattr(sys, "excepthook", lambda kind, e, tb: self.wrong.append("".join(traceback.format_exception(kind, e, tb)[-3:])))
        self.escape = QTimer(interval=30)                          # nabídky pod myší háček nemají: zavřít je jako klávesou Esc
        self.escape.timeout.connect(self.press_escape)
        self.escape.start()
        for cls in (QDialog, QFileDialog, QMessageBox, QPrintDialog, QPrintPreviewDialog):
            monkeypatch.setattr(cls, "exec", lambda *a, **k: self.answer("okno", 0, 0))
        for name, none in (("getOpenFileName", ("", "")), ("getOpenFileNames", ([], "")), ("getSaveFileName", ("", "")), ("getExistingDirectory", "")):
            monkeypatch.setattr(QFileDialog, name, lambda *a, _none=none, **k: self.answer("soubor", _none, _none))
        monkeypatch.setattr(QInputDialog, "getInt", lambda *a, **k: self.answer("číslo", (1, False), (1, False)))
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: self.answer("text", ("", False), ("", False)))
        monkeypatch.setattr(QColorDialog, "getColor", lambda *a, **k: self.answer("barva", QColor(), QColor()))
        for name in ("error", "info"):
            monkeypatch.setattr(dialogs, name, lambda win, title, text="", *a, **k: self.answer(title, None, None))

    def press_escape(self):
        w = self.app.activePopupWidget() or self.app.activeModalWidget()
        if w is not None:
            self.asked.append(type(w).__name__)
            w.close()

    def answer(self, title, yes, no):
        self.asked.append(title)
        return yes if self.yes else no

    def hooks(self):
        dialogs.ask_hook = lambda t, fields: self.answer(t, {x["key"]: x.get("default") for x in fields if "key" in x}, None)
        dialogs.confirm_hook = lambda t, text: self.answer(t, True, False)
        dialogs.save_hook = lambda t, text: self.answer(t, "discard", "cancel")
        dialogs.choice_hook = lambda t, text, options: (self.answer(t, 0, None), False)
        dialogs.path_hook = lambda t, default="": self.answer(t, str(self.tmp / f"vystup{self.n}.pdf"), "")

    def fresh(self):
        self.close()
        self.n += 1
        folder = self.tmp / f"plocha{self.n}"
        folder.mkdir()
        for name in "abc":
            with pymupdf.open() as d:
                for i in range(9):
                    d.new_page().insert_text((72, 90), f"{name} strana {i + 1} faktura 1 250,50")
                d.set_toc([[1, "Začátek", 1], [1, "Konec", 8]])
                d.save(folder / f"{name}.pdf")
        self.win = uihelp.open_window(self.patch, folder / "cfg", size=(1300, 800), confirm=False)
        for name, row in (("b", 3), ("c", 5), ("a", 2)):
            self.win.open_path(str(folder / f"{name}.pdf")).view.goto(row, 0.2)
        annots.note(self.win.tab().vdoc, 2, pymupdf.Point(200, 200), "poznámka")
        annot_ui._after_edit(self.win, self.win.tab())
        self.hooks()
        uihelp.pump(self.app)

    def close(self):
        if self.win is not None:
            uihelp.reset_hooks()                                   # storno by okno nechalo otevřené
            uihelp.close(self.win)
            self.win.deleteLater()                                 # zavřená okna by každé další zpomalovala
            self.win = None
            uihelp.pump(self.app, 2, delete=True)

    def look(self) -> dict:
        w = self.win
        if w not in w.shared.windows:
            return {"konec": True}
        out = {"konec": False, "vpředu": w.tab() and w.tab().vdoc.name, "záložky": [t.vdoc.name for t in w.all_tabs()], "okna": len(w.shared.windows),
               "panel": w.dock.isVisible(), "hledání": w.findbar.isVisible(), **w.cfg.values}
        for t in windows.tabs(w):
            v, name = t.vdoc, "" if t.vdoc.name == "a.pdf" else t.vdoc.name + ": "
            if name[:2] in ("", "b.", "c."):                       # nový dokument, který příkaz vyrobil, k porovnání není
                out |= {name + "obsah": v.state_key(), name + "neuložené": v.dirty, name + "místo": t.view.current, name + "zvětšení": round(t.view.zoom, 2),
                        name + "organizér": t.organizer(), name + "nástroj": t.view.tool, name + "výběr": t.view.selected_text()}
        return out

    def run(self, cid: str) -> set[str]:
        """Spustí příkaz a vrátí, co se v okně změnilo."""
        before = self.look()
        self.asked, self.wrong[:] = [], []
        self.win.cmd.run(cid)
        uihelp.pump(self.app)
        assert uihelp.wait(self.app, lambda: job.running(self.win) is None, 90), f"{cid}: práce na pozadí neskončila"
        uihelp.pump(self.app)
        assert uihelp.wait(self.app, lambda: self.app.activePopupWidget() is None, 10), f"{cid}: nabídka se nezavřela"      # jinak by patřila dalšímu příkazu
        after = self.look()
        return {k for k in before if k in after and before[k] != after[k]}


@pytest.fixture
def desk(app, monkeypatch, tmp_path):
    d = Desk(app, monkeypatch, tmp_path)
    d.fresh()
    yield d
    d.close()
    d.escape.stop()
    uihelp.default_look(tmp_path)


def allowed(cid: str) -> set[str]:
    may = set(next((what for pattern, what in MAY if fnmatch(cid, pattern)), "").split())
    return may | ({"neuložené"} if "obsah" in may else set())


def test_every_command_belongs_to_a_tested_group(desk):
    assert {cid.split(".")[0] for cid in desk.win.cmd.actions} <= set(GROUPS)


@pytest.mark.parametrize("group", GROUPS)
def test_command_changes_only_what_it_is_for(desk, group):
    bad = []
    for cid in [c for c in desk.win.cmd.actions if c.startswith(group + ".")]:
        if not desk.win.cmd[cid].isEnabled():
            continue
        desk.yes = True
        changed = desk.run(cid)
        if extra := changed - allowed(cid):
            bad.append(f"{cid} změnil i: {', '.join(sorted(extra))}")
        bad += [f"{cid}: {e}" for e in desk.wrong]
        asked = list(desk.asked)
        if changed or asked:
            desk.fresh()
        if asked:
            desk.yes = False
            if changed := desk.run(cid):
                bad.append(f"{cid} po zrušení dotazu „{asked[0]}“ změnil: {', '.join(sorted(changed))}")
            desk.fresh()
    assert not bad, "\n".join(bad)


def test_refused_edit_is_never_silent(desk, monkeypatch):
    """Poškozený soubor úpravu odmítne (D-124). Člověk se to musí dozvědět a v dokumentu se nesmí změnit nic, ať na úpravu dojde
    z kteréhokoli příkazu: nad označeným textem, s vybranou poznámkou i bez ničeho."""
    tried, seen, bad = [], set(), []

    def refuse(_source):
        tried.append(1)
        raise steady.Reverted("Soubor je poškozený a nejde v něm nic změnit.")
    for chosen in ("text", "poznámka", ""):
        for cid in [c for c in desk.win.cmd.actions if c.split(".")[0] not in ("file", "view", "go", "help")]:
            view = desk.win.tab().view
            view.sel = [(2, 0), (2, 2)] if chosen == "text" else None
            view.picked = view.things(2)[0][0] if chosen == "poznámka" else None
            if not desk.win.cmd[cid].isEnabled():
                continue
            tried.clear()
            with monkeypatch.context() as m:
                m.setattr(snap, "_ready", refuse)
                changed = desk.run(cid)
            if tried:
                seen.add(cid)
                if not desk.wrong and not desk.asked:
                    bad.append(f"{cid} ({chosen}): úprava se nepovedla a nikdo to neřekl")
                if "obsah" in changed:
                    bad.append(f"{cid} ({chosen}): úprava se nepovedla, a přesto se dokument změnil")
            if changed or desk.asked or desk.wrong:
                desk.fresh()
    assert not bad, "\n".join(bad)
    assert len(seen) > 5, seen
