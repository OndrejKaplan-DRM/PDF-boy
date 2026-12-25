"""Nástroje nad dokumentem v okně: zmenšení, metadata, hesla, porovnání verzí."""
from __future__ import annotations

import html
import os

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QSplitter, QTextEdit, QVBoxLayout, QWidget)

from ..core import compare as ccompare
from ..core import safeio, steady, tools
from . import dialogs

EXTRA_MENU: list = []      # další příkazy do nabídky Nástroje (doplňují moduly P2/P3)
VIEW_MENU: list = []       # další příkazy do místní nabídky zobrazení
_TOOL_HANDLERS: dict = {}  # název nástroje → funkce(win, tab, kind, i, data)


def register_extra(win):
    from . import annot_ui
    annot_ui.register(win)


def tool_event(win, tab, kind: str, i: int, data):
    fn = _TOOL_HANDLERS.get(getattr(tab, "tool_name", None))
    if fn:
        fn(win, tab, kind, i, data)


def _msg(win, text: str, ms: int = 7000):
    win.statusBar().showMessage(text, ms)


def _pixmap(doc: pymupdf.Document, page: int, clip: pymupdf.Rect | None, dpi: int = 110) -> QPixmap:
    pix = doc[page].get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), clip=clip, alpha=False)
    return QPixmap.fromImage(QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888))


# ---------- zmenšení ----------
def _image_page(doc: pymupdf.Document) -> int:
    for i in range(min(doc.page_count, 30)):
        if doc[i].get_images():
            return i
    return 0


class ShrinkPreview(QDialog):
    """Před uložením: velikost před/po a výřez téže strany v obou verzích ve skutečné velikosti."""

    def __init__(self, parent, before: pymupdf.Document, after: pymupdf.Document, text: str):
        super().__init__(parent)
        self.setWindowTitle("Zmenšení – náhled kvality")
        self.resize(1000, 620)
        lay = QVBoxLayout(self)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        row = QHBoxLayout()
        page = _image_page(before)
        r = before[page].rect
        clip = pymupdf.Rect(r.x0, r.y0, r.x0 + min(r.width, 340), r.y0 + min(r.height, 300))
        for title, doc in (("PŘED", before), ("PO", after)):
            col = QVBoxLayout()
            col.addWidget(QLabel(f"{title} (strana {page + 1}, levý horní roh, 200 %)"))
            pic = QLabel()
            pic.setPixmap(_pixmap(doc, page, clip, 144))
            area = QScrollArea()
            area.setWidget(pic)
            col.addWidget(area)
            row.addLayout(col)
        lay.addLayout(row, 1)
        btn = QHBoxLayout()
        btn.addStretch(1)
        b_ok, b_no = QPushButton("Uložit zmenšenou kopii…"), QPushButton("Storno")
        b_ok.clicked.connect(self.accept)
        b_no.clicked.connect(self.reject)
        btn.addWidget(b_ok)
        btn.addWidget(b_no)
        lay.addLayout(btn)


def shrink(win, preset: str | None = None, target_mb: float = 0, path: str | None = None):
    tab = win.tab()
    if not tab:
        return None
    vdoc = tab.vdoc
    if preset is None:
        ans = dialogs.ask(win, "Zmenšit velikost souboru", [
            {"key": "preset", "label": "Způsob", "kind": "choice", "default": "email",
             "choices": [(k, v["label"]) for k, v in tools.SHRINK_PRESETS.items()]},
            {"key": "target", "label": "…nebo cílová velikost", "kind": "int", "default": 0, "min": 0, "max": 2000, "suffix": "MB",
             "tip": "0 = použít zvolený způsob; jinak se zkouší stupně, dokud se soubor nevejde"}],
            "Zmenšuje se kopie – originál zůstane beze změny. Text a vektory zůstanou ostré, zmenšují se jen obrázky. "
            f"Černobílé skeny neklesnou pod {tools.BITONAL_DPI} DPI, aby se písmena nerozpadla.",
            ok_text="Spočítat")
        if ans is None:
            return None
        preset, target_mb = ans["preset"], ans["target"]
    src_size = vdoc.main.size if vdoc.main and vdoc.is_identity() else 0
    prog = dialogs.Progress(win, "Zmenšuji…")
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        before = vdoc.build()
        fp = tools.text_fingerprint(before)
        if not src_size:
            src_size = len(steady.tobytes(before, encryption=pymupdf.PDF_ENCRYPT_KEEP))     # bez hesla by se v dokumentu smazal klíč
        if target_mb:
            data, step, fit = tools.shrink_to_target(vdoc.build, int(target_mb * 1024 * 1024),
                                                     lambda k, n, dpi: prog.step(k, n, f"zkouším {dpi or 'bezztrátově'} DPI…"))
        else:
            p = tools.SHRINK_PRESETS[preset]
            data, step, fit = tools.shrink_bytes(vdoc.build(), p["dpi"], p["quality"]), (p["dpi"], p["quality"]), True
        after = pymupdf.open("pdf", data)
        if vdoc.main and vdoc.main.password and after.needs_pass:
            after.authenticate(vdoc.main.password)
        same_text = tools.text_fingerprint(after) == fp
    except Exception as e:
        QGuiApplication.restoreOverrideCursor()
        prog.close()
        dialogs.error(win, "Zmenšení se nepodařilo", str(e))
        return None
    QGuiApplication.restoreOverrideCursor()
    prog.close()
    if len(data) >= src_size:
        dialogs.info(win, "Soubor už menší nebude", f"Má {safeio.human_size(src_size)} a po zmenšení by měl {safeio.human_size(len(data))}. "
                     "Kopii proto neukládám, originál je beze změny.")
        return None
    pct = (1 - len(data) / src_size) * 100
    text = (f"Před: {safeio.human_size(src_size)}   →   po: {safeio.human_size(len(data))}   (úspora {pct:.0f} %)\n"
            f"Obrázky: {'beze změny' if not step[0] else f'{step[0]} DPI, kvalita {step[1]}'}.   "
            f"Text: {'zachován beze změny' if same_text else 'POZOR – liší se, zkontroluj výsledek'}."
            + ("" if fit else "\nDo cílové velikosti se soubor nevešel ani při nejsilnější kompresi – nabízím nejmenší dosažený."))
    if len(data) >= src_size * 0.98:
        text += "\nSoubor už je úsporný – zmenšení skoro nic nepřinese."
    if path is None:
        if dialogs.confirm_hook is None and ShrinkPreview(win, before, after, text).exec() != QDialog.DialogCode.Accepted:
            return None
        base = tab.path or os.path.join(win.cfg.state.get("last_dir", ""), "sloučeno.pdf")
        path, _ = QFileDialog.getSaveFileName(win, "Uložit zmenšenou kopii", safeio.copy_name(base, "zmenšeno"), "PDF (*.pdf)")
        if not path:
            return None
    with safeio.keeping(path) as kept:                     # zmenšené obrázky nejdou vrátit: přepsaný soubor zůstane vedle jako kopie
        safeio.atomic_write_bytes(path, data)
    path_note = f" (předchozí verze: {os.path.basename(kept)})" if kept else ""
    _msg(win, f"Zmenšeno: {safeio.human_size(src_size)} → {safeio.human_size(len(data))} ({pct:.0f} %) → {path}{path_note}", 12000)
    return {"path": path, "before": src_size, "after": len(data), "same_text": same_text, "step": step}


# ---------- metadata a hesla ----------
def edit_meta(win):
    tab = win.tab()
    if not tab:
        return
    cur = tools.current_meta(tab.vdoc)
    fields = [{"key": k, "label": lab, "kind": "str", "default": cur.get(k, "")} for k, lab in tools.META_KEYS]
    ans = dialogs.ask(win, "Metadata", fields, "Změna se zapíše při uložení (F2). Data nech ve tvaru D:RRRRMMDDHHMMSS nebo prázdná.")
    if ans is not None:
        tools.set_meta(tab.vdoc, ans)
        win.update_ui()
        _msg(win, "Metadata upravena – zapíšou se při uložení.")


def clean_meta(win):
    tab = win.tab()
    if tab:
        tools.clean_meta(tab.vdoc)
        win.update_ui()
        _msg(win, "Metadata (včetně XMP) budou při uložení vymazána.")


def set_password(win):
    tab = win.tab()
    if not tab:
        return
    ans = dialogs.ask(win, "Heslo a oprávnění", [
        {"key": "user", "label": "Heslo pro otevření", "kind": "password", "default": ""},
        {"key": "user2", "label": "Heslo znovu", "kind": "password", "default": ""},
        {"key": "owner", "label": "Heslo vlastníka", "kind": "password", "default": "", "tip": "prázdné = stejné jako heslo pro otevření"},
        {"key": "print", "label": "", "kind": "bool", "text": "povolit tisk", "default": True},
        {"key": "copy", "label": "", "kind": "bool", "text": "povolit kopírování textu", "default": True},
        {"key": "modify", "label": "", "kind": "bool", "text": "povolit úpravy", "default": True},
        {"key": "annot", "label": "", "kind": "bool", "text": "povolit poznámky a formuláře", "default": True}],
        "Šifrování AES-256. Použije se při uložení. Zapomenuté heslo nejde obnovit.")
    if ans is None:
        return
    if ans["user"] != ans["user2"]:
        dialogs.error(win, "Heslo", "Hesla se neshodují.")
        return
    if not ans["user"] and not ans["owner"]:
        dialogs.error(win, "Heslo", "Zadej aspoň jedno heslo.")
        return
    tools.set_password(tab.vdoc, ans["user"], ans["owner"], tools.perm_mask(ans["print"], ans["copy"], ans["modify"], ans["annot"]))
    win.update_ui()
    _msg(win, "Heslo nastaveno – použije se při uložení.")


def remove_password(win):
    tab = win.tab()
    if not tab:
        return
    if not (tab.vdoc.main and tab.vdoc.main.encrypted) and tab.vdoc.encrypt is None:
        _msg(win, "Dokument není zaheslovaný.")
        return
    tools.remove_password(tab.vdoc)
    win.update_ui()
    _msg(win, "Uložená kopie bude bez hesla a bez omezení.")


# ---------- porovnání ----------
class CompareDialog(QDialog):
    def __init__(self, parent, old: pymupdf.Document, new: pymupdf.Document, names: tuple[str, str], result: dict):
        super().__init__(parent)
        self.old, self.new, self.result = old, new, result
        self.setWindowTitle(f"Porovnání: {names[0]}  ↔  {names[1]}")
        self.resize(1200, 760)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(result["summary"] + "   (vlevo stará verze, vpravo nová)"))
        split = QSplitter()
        self.list = QListWidget()
        self.only = QCheckBox("jen rozdíly")
        self.only.setChecked(True)
        self.mask = QCheckBox("rozdílová maska (shodné = černé)")
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.only)
        ll.addWidget(self.mask)
        ll.addWidget(self.list)
        split.addWidget(left)
        right = QSplitter(Qt.Orientation.Vertical)
        pics = QWidget()
        pl = QHBoxLayout(pics)
        self.pa, self.pb = QLabel(), QLabel()
        for lab in (self.pa, self.pb):
            area = QScrollArea()
            area.setWidget(lab)
            area.setWidgetResizable(False)
            pl.addWidget(area)
        right.addWidget(pics)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        right.addWidget(self.text)
        right.setSizes([520, 180])
        split.addWidget(right)
        split.setSizes([240, 960])
        lay.addWidget(split, 1)
        self.only.toggled.connect(lambda _v: self.fill())
        self.mask.toggled.connect(lambda _v: self.show_pair())
        self.list.currentRowChanged.connect(lambda _r: self.show_pair())
        self.fill()

    def fill(self):
        self.list.clear()
        for a, b, state, ratio in self.result["pairs"]:
            if self.only.isChecked() and state == "stejné":
                continue
            left = f"{a + 1}" if a is not None else "—"
            right = f"{b + 1}" if b is not None else "—"
            extra = f" ({ratio * 100:.0f} % shoda)" if state == "změněno" else ""
            it = QListWidgetItem(f"{left} ↔ {right}: {state}{extra}")
            it.setData(Qt.ItemDataRole.UserRole, (a, b, state))
            self.list.addItem(it)
        if self.list.count() == 0:
            self.list.addItem("(žádné rozdíly v textu)")
        self.list.setCurrentRow(0)

    def show_pair(self):
        it = self.list.currentItem()
        data = it.data(Qt.ItemDataRole.UserRole) if it else None
        if not data:
            self.pa.clear()
            self.pb.clear()
            self.text.clear()
            return
        a, b, _state = data
        pm_a = _pixmap(self.old, a, None, 80) if a is not None else QPixmap()
        pm_b = _pixmap(self.new, b, None, 80) if b is not None else QPixmap()
        if self.mask.isChecked() and not pm_a.isNull() and not pm_b.isNull():
            diff = QPixmap(pm_b.size())
            diff.fill(Qt.GlobalColor.white)
            p = QPainter(diff)
            p.drawPixmap(0, 0, pm_a)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Difference)
            p.drawPixmap(0, 0, pm_b)
            p.end()
            pm_b = diff
        for lab, pm in ((self.pa, pm_a), (self.pb, pm_b)):
            lab.setPixmap(pm)
            lab.resize(pm.size() if not pm.isNull() else lab.sizeHint())
        ta = " ".join(self.old[a].get_text("text").split()) if a is not None else ""
        tb = " ".join(self.new[b].get_text("text").split()) if b is not None else ""
        parts = []
        for op, chunk in ccompare.word_diff(ta, tb):
            esc = html.escape(chunk)
            if op == "=":
                parts.append(esc if len(esc) < 400 else esc[:180] + " … " + esc[-180:])
            elif op == "-":
                parts.append(f'<span style="background:#FFC8C8;text-decoration:line-through">{esc}</span>')
            else:
                parts.append(f'<span style="background:#C8F0C8">{esc}</span>')
        self.text.setHtml(" ".join(parts) or "<i>(bez textu)</i>")


def compare_look(win, other: str | None = None, vdoc=None):
    """Porovná strany i podle vzhledu (obrázky, čáry, skeny) v samostatném okně: se souborem `other`, nebo s už otevřeným
    dokumentem `vdoc`. Text po slovech porovnává ui/beside."""
    tab = win.tab()
    if not tab or not tab.vdoc.main:
        return None
    if other is None and vdoc is None:
        other, _ = QFileDialog.getOpenFileName(win, "Porovnat s (novější verze)…", os.path.dirname(tab.path or ""), "PDF (*.pdf)")
        if not other:
            return None
    vd = vdoc or win.load_vdoc(other)
    if vd is None:
        return None
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        mine, theirs = tab.vdoc.as_shown(), vd.as_shown()
        result = ccompare.compare_docs(mine, theirs)
    finally:
        QGuiApplication.restoreOverrideCursor()
    if dialogs.confirm_hook is None:
        CompareDialog(win, mine, theirs, (tab.vdoc.name, vd.name), result).exec()
    if vd is not vdoc:
        vd.close()
    _msg(win, result["summary"])
    return result
