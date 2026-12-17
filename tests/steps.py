"""Počítadlo kroků pro rozpočet „běžný úkol ≤ 3 kroky“ (rozhodnutí 4a, 2026-12-11).

Krok = jedna věc, kterou musí uživatel udělat nebo rozhodnout:
  1. vyvolat příkaz: klávesou nebo tlačítkem na viditelné liště 1 krok; příkaz jen v nabídce 2 (otevřít nabídku,
     vybrat), v podnabídce 3; příkaz jen v paletě 3 (F10, napsat, Enter);
  2. každé okno, na které musí odpovědět (výběr souboru, formulář, dotaz), 1 krok;
  3. gesto myší (výběr stran, přetažení strany nebo souboru, „Odeslat do“ v Průzkumníku) 1 krok.
Úkol začíná s dokumentem otevřeným v okně (sloučení s prázdným oknem) a končí, když je změna v dokumentu vidět;
uložení je samostatný úkol a končí souborem na disku.

Počítadlo kroky neodhaduje: cenu příkazu čte ze skutečného okna (zkratky, lišty, nabídky) a okna počítá tím, že je
zachytí – odebraná zkratka, schované tlačítko nebo dotaz navíc se proto v testu projeví."""
from __future__ import annotations

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QFileDialog, QInputDialog

from pdfboy.ui import dialogs


def reach(win, cid: str) -> tuple[int, str]:
    """Kolik kroků stojí vyvolat příkaz a jak (nejlevnější cesta)."""
    act = win.cmd[cid]
    if act.shortcuts():
        return 1, "klávesa " + act.shortcuts()[0].toString()
    for bar_name in ("toolbar", "fkeys"):
        bar = getattr(win, bar_name, None)
        if bar is not None and bar.isVisible() and any(a.objectName() == cid for a in bar.actions()):
            return 1, "tlačítko na liště"

    def depth(menu, level):
        best = 99
        for a in menu.actions():
            if a.objectName() == cid:
                best = min(best, level)
            elif a.menu() is not None:
                best = min(best, depth(a.menu(), level + 1))
        return best
    best = min([depth(top.menu(), 2) for top in win.menuBar().actions() if top.menu() is not None] + [99])
    if best < 99:
        return best, "nabídka" if best == 2 else "podnabídka"
    return 3, "paleta příkazů"


class Steps:
    """Kontext, který počítá kroky jednoho úkolu a odpovídá na okna připravenými odpověďmi."""

    def __init__(self, win, monkeypatch, *, files=None, save=None, form=None, confirm=True, number=None, choice=0):
        self.win, self.n, self.log = win, 0, []
        self._mp = monkeypatch
        self._answers = {"files": list(files or []), "save": save, "form": form, "confirm": confirm, "number": number,
                         "choice": choice}

    def _count(self, what: str):
        self.n += 1
        self.log.append(what)

    def __enter__(self):
        a, mp = self._answers, self._mp

        def open_many(*_args, **_kw):
            self._count("okno: výběr souborů")
            return list(a["files"]), ""

        def open_one(*_args, **_kw):
            self._count("okno: výběr souboru")
            return (a["files"][0] if a["files"] else ""), ""

        def save_one(_parent, _title, default="", *_args, **_kw):
            self._count("okno: kam uložit")
            return (a["save"] or default), ""

        def get_int(_parent, _title, _label, value=1, *_args, **_kw):
            self._count("okno: číslo")
            return (a["number"] if a["number"] is not None else value), True

        def ask(title, fields):
            self._count(f"okno: {title}")
            out = {f["key"]: f.get("default") for f in fields if f.get("key") and f.get("kind") not in ("button", "note")}
            out.update(a["form"] or {})
            return out

        def confirm(title, _text):
            self._count(f"dotaz: {title}")
            return a["confirm"]

        def choose(title, _text, options):
            self._count(f"dotaz: {title} → {options[a['choice']]}")
            return a["choice"], False
        mp.setattr(QFileDialog, "getOpenFileNames", staticmethod(open_many))
        mp.setattr(QFileDialog, "getOpenFileName", staticmethod(open_one))
        mp.setattr(QFileDialog, "getSaveFileName", staticmethod(save_one))
        mp.setattr(QInputDialog, "getInt", staticmethod(get_int))
        mp.setattr(dialogs, "ask_hook", ask)
        mp.setattr(dialogs, "confirm_hook", confirm)
        mp.setattr(dialogs, "choice_hook", choose)
        return self

    def __exit__(self, *_exc):
        self._mp.setattr(dialogs, "ask_hook", None)
        self._mp.setattr(dialogs, "choice_hook", None)
        self._mp.setattr(dialogs, "confirm_hook", lambda title, text: True)
        return False

    # ---------- co uživatel dělá ----------
    def command(self, cid: str):
        cost, how = reach(self.win, cid)
        self.n += cost
        self.log.append(f"příkaz {cid}: {how} ({cost})")
        self.win.cmd.run(cid)

    def gesture(self, what: str, fn):
        self._count(f"gesto: {what}")
        return fn()

    def drag_page(self, row: int, before: int):
        """Přetažení strany v organizéru před jinou stranu (skutečná událost puštění)."""
        grid = self.win.tab().grid
        model = grid.model()
        rect = grid.visualRect(model.index(before))
        data = model.mimeData([model.index(row)])                  # držet po dobu události: QDropEvent si data nevlastní
        ev = QDropEvent(QPointF(rect.left() + 2, rect.center().y()), Qt.DropAction.MoveAction, data,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.gesture(f"přetažení strany {row + 1} před stranu {before + 1}", lambda: grid.dropEvent(ev))
        return data                                                # volající nic nedělá; data jen přežijí událost

    def _pump(self):
        from PySide6.QtWidgets import QApplication
        for _ in range(20):                                        # puštění se zpracuje až po návratu z události
            QApplication.instance().processEvents()

    def drop_files(self, paths: list[str]):
        """Soubory přetažené z Průzkumníka do okna (skutečná událost puštění)."""
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        ev = QDropEvent(QPointF(60, 60), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.gesture(f"přetažení {len(paths)} souborů do okna", lambda: self.win.dropEvent(ev))
        self._pump()
        return data

    def drag_pages_to(self, src_tab, rows: list[int], dst_tab):
        """Strany tažené z organizéru přes záložku jiného dokumentu (ta se pod kurzorem sama přepne – hlídá
        tests/test_pages_clip.py) a puštěné na jeho stránku: jedno gesto."""
        model = src_tab.grid.model()
        data = model.mimeData([model.index(r) for r in rows])
        ev = QDropEvent(QPointF(300, 300), Qt.DropAction.MoveAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)

        def drag():
            self.win.tabs.setCurrentWidget(dst_tab)
            self.win.dropEvent(ev)
        self.gesture(f"přetažení {len(rows)} stran přes záložku do dokumentu {dst_tab.vdoc.name}", drag)
        self._pump()
        return data

    def __str__(self):
        return f"{self.n} kroků: " + "; ".join(self.log)
