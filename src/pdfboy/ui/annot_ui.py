"""Poznámky v okně: zvýraznění, psací stroj, komentář, obrázek/podpis, začernění, formulář, ověření podpisů."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog,
                               QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core import annots, comments, sigs
from . import dialogs, tools_ui

text_hook = None          # testy: funkce (titulek) → text | None
HINTS = {"marker": "Fixa: táhni myší přes text a zvýrazní se. Esc nástroj ukončí.",
         "typewriter": "Psací stroj: klikni na místo, kam chceš psát. Esc nástroj ukončí.",
         "note": "Komentář: klikni na místo poznámky. Esc nástroj ukončí.",
         "image": "Obrázek: táhni myší obdélník, kam se má vložit. Esc nástroj ukončí.",
         "redact": "Začernění: táhni myší přes oblast. Obsah se nevratně odstraní až při uložení. Esc nástroj ukončí."}
# nástroj → co si od myši bere; další přidává edit_ui
KINDS = {None: None, "marker": "text", "typewriter": "point", "note": "point", "image": "rect", "redact": "rect"}
DRAWING = ["annot.draw_pen", "annot.draw_line", "annot.draw_arrow", "annot.draw_rect", "annot.draw_ellipse", None, "annot.draw_style"]


def _msg(win, text: str, ms: int = 7000):
    win.statusBar().showMessage(text, ms)


def _after_edit(win, tab):
    """Po změně poznámek: překreslit, obnovit miniatury a panel."""
    tab.view.viewport().update()
    tab.grid_model.reset()
    tab.side_model.reset()
    if win.side.currentWidget() is win.annot_panel:
        win.annot_panel.refill(tab)
    win.update_ui()


def _ask_text(win, title: str, label: str, now: str = "") -> str | None:
    if text_hook is not None:
        return text_hook(title)
    text, ok = QInputDialog.getMultiLineText(win, title, label, now)
    return text if ok and text.strip() else None


# ---------- nástroje ----------
def set_tool(win, name: str | None):
    tab = win.tab()
    if not tab:
        return
    tab.set_organizer(False)
    tab.tool_name = name
    tab.view.close_field()
    tab.view.drop_pick()
    tab.view.tool = KINDS[name]
    tab.view.show_links = name == "link"
    tab.view.viewport().setCursor(Qt.CursorShape.CrossCursor if name else Qt.CursorShape.ArrowCursor)
    _msg(win, HINTS.get(name, "Nástroj ukončen."), 0 if name else 2500)
    tab.view.setFocus()
    win.sync_tools()


def on_tool(win, tab, kind: str, i: int, data):
    name = getattr(tab, "tool_name", None)
    if kind == "cancel":
        set_tool(win, None)
        return
    if name == "marker":
        if kind == "text":
            markup_selection(win, "highlight")
        return
    try:
        if name == "typewriter" and kind == "point":
            text = _ask_text(win, "Text na stránku", "Text (víc řádků = Enter):")
            if text:
                annots.typewriter(tab.vdoc, i, data, text, win.cfg.get("annot.font_pt"))
        elif name == "note" and kind == "point":
            text = _ask_text(win, "Komentář", "Text komentáře:")
            if text:
                annots.note(tab.vdoc, i, data, text)
        elif name == "image" and kind == "rect":
            annots.image(tab.vdoc, i, data, tab.image_path, clear=bool(win.cfg.state.get("image_clear", True)))
            set_tool(win, None)
        elif name == "redact" and kind == "rect":
            annots.redact_mark(tab.vdoc, i, [data])
            _msg(win, f"K začernění označeno oblastí: {tab.vdoc.redact_pending}. Obsah se odstraní při uložení (F2).", 0)
    except Exception as e:
        dialogs.error(win, "Poznámku nejde vložit", str(e))
        return
    _after_edit(win, tab)


def comment_selection(win):
    """Zvýrazní označený text a připojí k němu komentář (jako „Přidat k textu poznámku“ v Acrobatu)."""
    tab = win.tab()
    if not tab or not tab.view.sel_range():
        _msg(win, "Nejdřív označ text myší, pak k němu přidej komentář.")
        return 0
    text = _ask_text(win, "Komentář k označenému textu", "Komentář:")
    return markup_selection(win, "highlight", "žlutá", text) if text else 0


def markup_selection(win, kind: str = "highlight", color: str = "žlutá", content: str = ""):
    tab = win.tab()
    rng = tab.view.sel_range() if tab else None
    if not rng:
        _msg(win, "Nejdřív označ text myší, pak zvýrazni (H).")
        return 0
    n = 0
    for i in range(rng[0][0], rng[1][0] + 1):
        rects = tab.view.sel_rects(i)
        if not rects:
            continue
        if kind == "redact":
            annots.redact_text(tab.vdoc, {i: rects})
        else:
            annots.markup(tab.vdoc, i, rects, kind, annots.COLORS[color], content if n == 0 else "", win.cfg.get("annot.highlight"))
        n += 1
    tab.view.clear_selection()
    _after_edit(win, tab)
    if kind == "redact":
        _msg(win, f"K začernění označeno oblastí: {tab.vdoc.redact_pending}. Obsah se odstraní při uložení (F2).", 0)
    return n


def highlight_or_marker(win):
    """Klávesa H: s označeným textem ho zvýrazní; bez označení zapne (nebo vypne) fixu, která zvýrazňuje tažením."""
    tab = win.tab()
    if tab and tab.view.sel_range():
        return markup_selection(win, "highlight")
    if tab:
        set_tool(win, None if tab.tool_name == "marker" else "marker")
    return 0


def pick_image(win, path: str | None = None):
    from . import sign_ui
    sign_ui.pick_image(win, path)


def at_cursor(win) -> dict | None:
    """Poznámka na místě, kde je otevřená místní nabídka."""
    tab = win.tab()
    pos = getattr(tab.view, "menu_pos", None) if tab else None
    i = tab.view.page_at(pos) if pos is not None else -1
    return annots.annot_at(tab.vdoc, i, tab.view.to_page(i, pos)) if i >= 0 else None


def _target(win) -> dict | None:
    """Poznámka, které se příkaz týká: ta pod otevřenou místní nabídkou, jinak vybraná na straně, jinak vybraná v panelu."""
    tab = win.tab()
    picked = tab.view.picked if tab else None
    listed = win.annot_panel if win.side.currentWidget() is win.annot_panel else None      # skrytý panel může patřit jinému dokumentu
    hit = at_cursor(win) or (annots.annot(tab.vdoc, picked["row"], picked["xref"]) if picked else listed and listed.current())
    if not hit:
        _msg(win, "Nejdřív klikni na poznámku na straně nebo ji vyber v panelu Komentáře.")
    return hit


def delete_note(win, hit: dict | None = None) -> bool:
    """Smaže poznámku a řekne kterou: vybraná může být odrolovaná mimo okno."""
    tab, hit = win.tab(), hit or _target(win)
    if not hit:
        return False
    tab.view.drop_pick()
    if not win.guarded("Poznámku nejde smazat", annots.delete_annot, tab.vdoc, hit["row"], hit["xref"]):
        return False
    _after_edit(win, tab)
    _msg(win, f"Smazáno: {NAMES.get(hit['type'], hit['type'])} na straně {hit['row'] + 1}. Vrátit jde přes Ctrl+Z.")
    return True


def edit_note(win, hit: dict | None = None) -> bool:
    """Přepíše text komentáře, komentáře u zvýraznění nebo textu psaného na stránku."""
    tab, hit = win.tab(), hit or _target(win)
    if not hit:
        return False
    if hit["type"] == "FileAttachment":                            # soubor připnutý na stranu (sponka): dvojklik ho otevře
        from . import attach_ui
        return attach_ui.open_pinned(win, tab, hit)
    if hit["type"] in comments.FIXED:
        _msg(win, "Obrázek, razítko ani značka začernění nemají text, který by šel přepsat.")
        return False
    if hit["type"] == "FreeText":
        text = _ask_text(win, "Upravit text na stránce", "Text (víc řádků = Enter):", hit["text"])
    else:
        text = _ask_text(win, "Upravit komentář", f"Komentář napsal/a {hit['who']}:" if hit["who"] else "Text komentáře:", hit["text"])
    try:
        if text is None or not comments.rewrite(tab.vdoc, hit["row"], hit["xref"], text):
            return False
    except Exception as e:
        dialogs.error(win, "Poznámku nejde přepsat", str(e))
        return False
    _after_edit(win, tab)
    _msg(win, "Přepsáno. Vrátit jde přes Ctrl+Z.")
    return True


def tick(win, hit: dict | None = None, on: bool | None = None) -> bool:
    """Odškrtne komentář jako vyřízený, nebo odškrtnutí zruší."""
    tab, hit = win.tab(), hit or _target(win)
    if not hit:
        return False
    if on is None:
        on = not annots.is_done(tab.vdoc, hit["row"], hit["xref"])
    if not win.guarded("Poznámku nejde odškrtnout", comments.set_done, tab.vdoc, hit["row"], hit["xref"], on):
        return False
    win.update_ui()
    if win.side.currentWidget() is win.annot_panel:
        win.annot_panel.mark(hit["row"], hit["xref"], on)
    _msg(win, "Hotovo. V Acrobatu to uvidí jako „Dokončeno“." if on else "Odškrtnutí zrušené.")
    return True


# ---------- panel poznámek ----------
NAMES = {"Highlight": "zvýraznění", "Underline": "podtržení", "StrikeOut": "přeškrtnutí", "Squiggly": "podtržení", "FreeText": "text",
         "Text": "komentář", "Stamp": "obrázek/razítko", "Redact": "K ZAČERNĚNÍ", "Ink": "kresba", "Square": "obdélník", "Circle": "elipsa",
         "Line": "čára", "Polygon": "tvar", "PolyLine": "tvar", "Caret": "vložit text", "FileAttachment": "příloha"}
SHOWN = 200                                                        # delší text je celý v bublině pod myší
NOTE = Qt.ItemDataRole.UserRole


class AnnotPanel(QWidget):
    """Seznam poznámek: klik ukáže místo, čtvereček odškrtne hotové, dvojklik přepíše text."""

    def __init__(self, win):
        super().__init__()
        self.win, self.items, self._busy = win, [], False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel("")
        self.hide_done = QCheckBox("Skrýt hotové")
        self.hide_done.setChecked(bool(win.cfg.state.get("notes_hide_done")))
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setWordWrap(True)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        top, row = QVBoxLayout(), QHBoxLayout()
        top.setContentsMargins(8, 6, 8, 4)
        row.setContentsMargins(6, 6, 6, 6)
        self.b_edit, self.b_del = QPushButton("Upravit…"), QPushButton("Smazat")
        for box, *widgets in ((top, self.head, self.hide_done), (row, self.b_edit, self.b_del)):
            for w in widgets:
                box.addWidget(w)
        lay.addLayout(top)
        lay.addWidget(self.list)
        lay.addLayout(row)
        self.hide_done.toggled.connect(self._hide)
        self.b_edit.clicked.connect(self.edit)
        self.b_del.clicked.connect(self.delete_current)
        self.list.itemClicked.connect(self.jump)
        self.list.itemActivated.connect(self.jump)
        self.list.itemDoubleClicked.connect(self.edit)
        self.list.itemChanged.connect(self._ticked)
        self.list.customContextMenuRequested.connect(self._menu)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list, self.delete_current, context=Qt.ShortcutContext.WidgetShortcut)
        self._sum_up(None)

    def refill(self, tab):
        """Naplní seznam znovu; vybraná poznámka a místo, kam je seznam odrolovaný, zůstanou."""
        now, at = self.current(), self.list.verticalScrollBar().value()
        self._busy = True
        self.list.clear()
        self.items = annots.list_annots(tab.vdoc) if tab else []
        here = {(n["row"], n["xref"]) for n in self.items}
        for n in self.items:
            reply = (n["row"], n["to"]) in here
            what = ("      ↳ " + (n["who"] or "odpověď")) if reply else f"str. {n['row'] + 1} · {NAMES.get(n['type'], n['type'])}" + (f" · {n['who']}" if n["who"] else "")
            text = n["text"].strip()
            it = QListWidgetItem(what + (f" ({n['verdict']})" if n["verdict"] else "")
                                 + (f": {text[:SHOWN]}{'…' if len(text) > SHOWN else ''}" if text else ""))
            it.setData(NOTE, (n["row"], n["xref"], tuple(n["rect"])))
            it.setToolTip(text if len(text) > SHOWN else "")
            if not reply and n["type"] != "Redact":
                it.setCheckState(Qt.CheckState.Checked if n["done"] else Qt.CheckState.Unchecked)
            self.list.addItem(it)
            self._look(it, n["done"])
            if now and (now["row"], now["xref"]) == (n["row"], n["xref"]):
                self.list.setCurrentItem(it)
        self._busy = False
        self._hide()
        self._sum_up(tab)
        self.list.doItemsLayout()                                  # rozsah posuvníku se jinak spočítá až později
        self.list.verticalScrollBar().setValue(at)

    def current(self) -> dict | None:
        k = self.list.currentRow()
        return self.items[k] if 0 <= k < len(self.items) else None

    def _look(self, it, done: bool):
        """Hotová poznámka je šedá a přeškrtnutá."""
        font = it.font()
        font.setStrikeOut(done)
        it.setFont(font)
        it.setForeground(self.palette().placeholderText() if done else self.palette().text())

    def _hide(self, on=None):
        if on is not None:
            self.win.cfg.state["notes_hide_done"] = bool(on)
        gone = {(n["row"], n["xref"]) for n in self.items if n["done"]} if self.hide_done.isChecked() else set()
        for k, n in enumerate(self.items):
            self.list.item(k).setHidden((n["row"], n["xref"]) in gone or (n["row"], n["to"]) in gone)

    def _sum_up(self, tab):
        notes = [n for n in self.items if not n["to"]]
        ready = sum(n["done"] for n in notes)
        marks = sum(tab.vdoc.marked()) if tab else 0
        self.head.setText((f"Poznámek: {len(notes)}" + (f" · hotovo {ready}" if ready else "") + (f" · k začernění: {marks}" if marks else "")) if tab else "")
        self.hide_done.setVisible(bool(ready))
        self.b_edit.setEnabled(bool(self.items))
        self.b_del.setEnabled(bool(self.items))

    def _ticked(self, it):
        if not self._busy:
            n = self.items[self.list.row(it)]
            on = it.checkState() == Qt.CheckState.Checked
            if on != n["done"] and not tick(self.win, n, on):
                self.mark(n["row"], n["xref"], n["done"])

    def mark(self, row: int, xref: int, done: bool):
        """Změní jeden řádek na místě; při odškrtávání se seznam pod rukama nepřestavuje."""
        for k, n in enumerate(self.items):
            if (n["row"], n["xref"]) == (row, xref):
                n["done"], self._busy = done, True
                it = self.list.item(k)
                it.setCheckState(Qt.CheckState.Checked if done else Qt.CheckState.Unchecked)
                self._look(it, done)
                self._busy = False
        self._hide()
        self._sum_up(self.win.tab())

    def jump(self, it):
        tab = self.win.tab()
        data = it.data(NOTE)
        if tab and data:
            tab.set_organizer(False)
            tab.view.show_rect(data[0], pymupdf.Rect(data[2]))

    def edit(self, *_):
        n = self.current()
        if n:
            edit_note(self.win, n)

    def _menu(self, pos):
        from . import note_clip                                    # až při použití, start okna ho nepotřebuje
        it = self.list.itemAt(pos)
        if not it:
            return
        self.list.setCurrentItem(it)
        n, m = self.current(), QMenu(self)
        m.addAction("Upravit…", self.edit).setEnabled(n["type"] not in comments.FIXED)
        if it.data(Qt.ItemDataRole.CheckStateRole) is not None:
            m.addAction("Zrušit odškrtnutí" if n["done"] else "Odškrtnout jako hotové", lambda: tick(self.win, n, not n["done"]))
        m.addAction("Kopírovat", lambda: note_clip.copy(self.win, n))
        m.addAction("Smazat", self.delete_current)
        m.popup(self.list.viewport().mapToGlobal(pos))

    def delete_current(self):
        tab, n, k = self.win.tab(), self.current(), self.list.currentRow()
        if tab and n:
            annots.delete_annot(tab.vdoc, n["row"], n["xref"])
            _after_edit(self.win, tab)
            self.refill(tab)
            left = [j for j in range(self.list.count()) if not self.list.item(j).isHidden()]
            if left:                                               # vybere se další, ať jde mazat po řadě
                self.list.setCurrentRow(next((j for j in left if j >= k), left[-1]))


# ---------- formulář ----------
def _as_text(value) -> str:
    return ", ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value or "")


def fill_form(win, values: dict | None = None):
    tab = win.tab()
    if not tab:
        return 0
    fields = annots.form_fields(tab.vdoc)
    if not fields:
        _msg(win, "Dokument nemá vyplnitelná pole. Pro psaní do „papírového“ formuláře použij psací stroj (T).")
        return 0
    if values is None:
        dlg = QDialog(win)
        dlg.setWindowTitle("Vyplnit formulář")
        dlg.resize(720, 520)
        groups = annots.radio_groups(tab.vdoc, fields)
        fields = [f for f in fields if f["type"] != "RadioButton"] + groups
        fields.sort(key=lambda f: f["row"])
        table = QTableWidget(len(fields), 3)
        table.setHorizontalHeaderLabels(["Pole", "Strana", "Hodnota"])
        editors = []
        for r, f in enumerate(fields):
            for c, txt in ((0, f["label"] or f["name"]), (1, str(f["row"] + 1))):
                it = QTableWidgetItem(txt)
                it.setFlags(Qt.ItemFlag.ItemIsEnabled)
                table.setItem(r, c, it)
            if f in groups:
                ed = QComboBox()
                for xref, text in ([(None, "")] if f["value"] is None else []) + f["choices"]:
                    ed.addItem(text, xref)
                ed.setCurrentIndex(max(0, ed.findData(f["value"])))
                table.setCellWidget(r, 2, ed)
            elif f["type"] == "CheckBox":
                ed = QCheckBox()
                ed.setChecked(f["value"] not in (False, "Off", "", None))
                table.setCellWidget(r, 2, ed)
            elif f["choices"]:
                ed, now = QComboBox(), _as_text(f["value"])
                ed.addItems([now, *f["choices"]] if now not in f["choices"] else f["choices"])     # nevybráno zůstane nevybráno
                ed.setCurrentText(now)
                table.setCellWidget(r, 2, ed)
            else:
                ed = None
                table.setItem(r, 2, QTableWidgetItem(_as_text(f["value"])))
            editors.append(ed)
        table.resizeColumnToContents(0)
        table.horizontalHeader().setStretchLastSection(True)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        box.accepted.connect(dlg.accept)
        box.rejected.connect(dlg.reject)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Vyplnit jde i přímo na straně kliknutím do pole. Hodnoty se zapíšou až po OK, na disk uložením; vrátí je Ctrl+Z."))
        lay.addWidget(table)
        lay.addWidget(box)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return 0
        values = {}
        for r, f in enumerate(fields):
            ed = editors[r]
            if f in groups:
                if ed.currentData() is not None:
                    values[(f["rows"][ed.currentData()], ed.currentData())] = True
                continue
            if isinstance(ed, QCheckBox):
                val, was = ed.isChecked(), f["value"] not in (False, "Off", "", None)
            else:
                val, was = ed.currentText() if ed else table.item(r, 2).text(), _as_text(f["value"])
            if val != was:                                         # čeho se člověk nedotkl, to se nepřepisuje
                values[(f["row"], f["xref"])] = val
    n = annots.set_fields(tab.vdoc, values)
    _after_edit(win, tab)
    _msg(win, f"Změněno polí: {n}. Ulož kopii (F2).")
    return n


# ---------- podpisy ----------
def verify_signatures(win):
    tab = win.tab()
    if not tab or not tab.vdoc.main:
        return None
    try:
        src = tab.vdoc.file_source()                               # podpis platí pro soubor na disku, ne pro rozdělanou práci
        data = src.data if src.data is not None and src.lost is None else open(src.path, "rb").read()
        results = sigs.verify(src.doc, data)
    except Exception as e:
        dialogs.error(win, "Ověření podpisů", str(e))
        return None
    if dialogs.confirm_hook is None:
        dlg = dialogs.InfoDialog(win, f"Podpisy – {tab.vdoc.name}", sigs.report(results))
        dlg.tree.expandAll()
        dlg.exec()
    return results


def _save_flat(win):
    from . import sign_ui
    return sign_ui.save_flat(win)


# ---------- registrace ----------
def register(win):
    c = win.cmd.add
    g = "Poznámky"
    c("annot.highlight", "Zvýraznit vybraný text / fixa", lambda: highlight_or_marker(win), "H", group=g)
    for name in ("zelená", "růžová", "modrá"):
        c(f"annot.highlight_{name}", f"Zvýraznit – {name}", lambda n=name: markup_selection(win, "highlight", n), group=g)
    c("annot.comment_sel", "Komentář k označenému textu…", lambda: comment_selection(win), "Shift+N", group=g)
    c("annot.underline", "Podtrhnout vybraný text", lambda: markup_selection(win, "underline"), "U", group=g)
    c("annot.strike", "Přeškrtnout vybraný text", lambda: markup_selection(win, "strikeout"), group=g)
    c("annot.typewriter", "Psací stroj (text na stránku)", lambda: set_tool(win, "typewriter"), "T", group=g)
    c("annot.note", "Komentář", lambda: set_tool(win, "note"), "N", group=g)
    c("annot.image", "Vložit obrázek / podpis / razítko…", lambda: pick_image(win), "I", group=g)
    c("file.save_flat", "Uložit kopii s podpisem napevno…", lambda: _save_flat(win), group="Soubor")
    c("annot.edit", "Upravit poznámku…", lambda: edit_note(win), group=g)
    c("annot.done", "Odškrtnout poznámku jako hotovou", lambda: tick(win), group=g)
    c("annot.delete", "Smazat poznámku", lambda: delete_note(win), group=g)
    c("annot.panel", "Seznam poznámek", lambda: show_panel(win), group=g)
    c("form.fill", "Vyplnit formulář (tabulka polí)…", lambda: fill_form(win), group="Formulář")
    c("sig.verify", "Ověřit elektronické podpisy…", lambda: verify_signatures(win), group="Podpisy")
    c("redact.selection", "Začernit vybraný text", lambda: markup_selection(win, "redact"), group="Začernění")
    c("redact.area", "Začernit oblast…", lambda: set_tool(win, "redact"), group="Začernění")
    tools_ui.EXTRA_MENU[:] = [None, ("Poznámky", ["annot.highlight", "annot.highlight_zelená", "annot.highlight_růžová",
                                                  "annot.highlight_modrá", "annot.underline", "annot.strike", None,
                                                  "annot.typewriter", "annot.note", "annot.image", "annot.stamp", ("Kreslení", DRAWING),
                                                  None, "annot.edit", "annot.done", "annot.panel"]),
                              "form.fill", "sig.verify", ("Začernění", ["redact.selection", "redact.area", "redact.hits"])]
    tools_ui.VIEW_MENU[:] = ["annot.highlight", "annot.typewriter", "annot.delete"]
    for name in ("marker", "typewriter", "note", "image", "redact"):
        tools_ui._TOOL_HANDLERS[name] = on_tool
    from . import edit_ui
    edit_ui.register(win)
    from . import link_ui                                          # až tady: link_ui bere nástroje z tohohle modulu
    link_ui.register(win)


def show_panel(win):
    win.dock.show()
    win.side.setCurrentWidget(win.annot_panel)
    win.annot_panel.refill(win.tab())
