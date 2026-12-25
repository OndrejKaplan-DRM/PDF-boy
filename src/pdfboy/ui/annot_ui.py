"""Poznámky v okně: zvýraznění, psací stroj, komentář, obrázek/podpis, začernění, formulář, ověření podpisů."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog,
                               QLabel, QListWidget, QListWidgetItem, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core import annots, sigs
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


def _ask_text(win, title: str, label: str) -> str | None:
    if text_hook is not None:
        return text_hook(title)
    text, ok = QInputDialog.getMultiLineText(win, title, label)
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
            annots.redact_mark(tab.vdoc, i, rects)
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


def delete_at_cursor(win):
    tab = win.tab()
    pos = getattr(tab.view, "menu_pos", None) if tab else None
    if pos is None:
        return False
    i = tab.view.page_at(pos)
    hit = annots.annot_at(tab.vdoc, i, tab.view.to_page(i, pos)) if i >= 0 else None
    if not hit:
        _msg(win, "Pod kurzorem není žádná poznámka.")
        return False
    annots.delete_annot(tab.vdoc, i, hit["xref"])
    _after_edit(win, tab)
    _msg(win, f"Poznámka smazána ({hit['type']}).")
    return True


# ---------- panel poznámek ----------
class AnnotPanel(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel("")
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setWordWrap(True)
        row = QHBoxLayout()
        b_ref, b_del = QPushButton("Obnovit"), QPushButton("Smazat vybranou")
        row.addWidget(b_ref)
        row.addWidget(b_del)
        lay.addWidget(self.head)
        lay.addWidget(self.list)
        lay.addLayout(row)
        b_ref.clicked.connect(lambda: self.refill(self.win.tab()))
        b_del.clicked.connect(self.delete_current)
        self.list.itemClicked.connect(self.jump)
        self.list.itemActivated.connect(self.jump)

    def refill(self, tab):
        self.list.clear()
        if not tab:
            self.head.setText("")
            return
        items = annots.list_annots(tab.vdoc)
        self.head.setText(f"Poznámek: {len(items)}" + (f" · k začernění: {tab.vdoc.redact_pending}" if tab.vdoc.redact_pending else ""))
        names = {"Highlight": "zvýraznění", "Underline": "podtržení", "StrikeOut": "přeškrtnutí", "FreeText": "text",
                 "Text": "komentář", "Stamp": "obrázek/razítko", "Redact": "K ZAČERNĚNÍ", "Ink": "kresba", "Square": "obdélník"}
        for a in items:
            label = f"str. {a['row'] + 1} · {names.get(a['type'], a['type'])}" + (f": {a['text'][:80]}" if a["text"] else "")
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, (a["row"], a["xref"], tuple(a["rect"])))
            self.list.addItem(it)

    def jump(self, it):
        tab = self.win.tab()
        data = it.data(Qt.ItemDataRole.UserRole)
        if tab and data:
            tab.set_organizer(False)
            tab.view.show_rect(data[0], pymupdf.Rect(data[2]))

    def delete_current(self):
        tab = self.win.tab()
        it = self.list.currentItem()
        if tab and it:
            row, xref, _rect = it.data(Qt.ItemDataRole.UserRole)
            annots.delete_annot(tab.vdoc, row, xref)
            _after_edit(self.win, tab)
            self.refill(tab)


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
        every = fields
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
                    values[(next(x["row"] for x in every if x["xref"] == ed.currentData()), ed.currentData())] = True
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
        data = src.data if src.data is not None else open(src.path, "rb").read()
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
    c("annot.delete", "Smazat poznámku pod kurzorem", lambda: delete_at_cursor(win), group=g)
    c("annot.panel", "Seznam poznámek", lambda: show_panel(win), group=g)
    c("form.fill", "Vyplnit formulář (tabulka polí)…", lambda: fill_form(win), group="Formulář")
    c("sig.verify", "Ověřit elektronické podpisy…", lambda: verify_signatures(win), group="Podpisy")
    c("redact.selection", "Začernit vybraný text", lambda: markup_selection(win, "redact"), group="Začernění")
    c("redact.area", "Začernit oblast…", lambda: set_tool(win, "redact"), group="Začernění")
    tools_ui.EXTRA_MENU[:] = [None, ("Poznámky", ["annot.highlight", "annot.highlight_zelená", "annot.highlight_růžová",
                                                  "annot.highlight_modrá", "annot.underline", "annot.strike", None,
                                                  "annot.typewriter", "annot.note", "annot.image", "annot.stamp", ("Kreslení", DRAWING),
                                                  None, "annot.panel"]),
                              "form.fill", "sig.verify", ("Začernění", ["redact.selection", "redact.area", "redact.hits"])]
    tools_ui.VIEW_MENU[:] = ["annot.highlight", "annot.typewriter", "annot.delete"]
    for name in ("marker", "typewriter", "note", "image", "redact"):
        tools_ui._TOOL_HANDLERS[name] = on_tool
    from . import edit_ui
    edit_ui.register(win)


def show_panel(win):
    win.dock.show()
    win.side.setCurrentWidget(win.annot_panel)
    win.annot_panel.refill(win.tab())
