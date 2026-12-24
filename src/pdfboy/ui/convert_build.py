"""Stavba okna „Převod – pracovní kopie“ (chování je v convert_win.py): lišta, panel s originálem a rámečky, bílý list
s výsledkem na šedé ploše. Funkce berou okno `w` a věší na něj jeho části (w.acts, w.edit, w.orig, w.banner…)."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QImage, QKeySequence, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QFontComboBox, QHBoxLayout, QLabel, QScrollArea, QSplitter, QTextEdit, QToolBar,
                               QToolButton, QVBoxLayout, QWidget)

from . import glyphs, theme
from .convert_doc import SIZES, UNSURE
from .convert_review import CONFIRMED, FIXED, ReviewStrip, chip


class PaperEdit(QTextEdit):
    """Editor s bílým listem na šedé ploše (pracovní kopie, ne hotový dokument)."""

    def paintEvent(self, e):
        p = QPainter(self.viewport())
        size = self.document().documentLayout().documentSize()
        r = QRectF(-self.horizontalScrollBar().value(), -self.verticalScrollBar().value(), size.width(), size.height())
        p.fillRect(r.adjusted(2, 2, 2, 2), QColor(0, 0, 0, 40))     # stín
        p.fillRect(r, QColor(theme.c["paper"]))
        p.setPen(QColor(theme.c["page_edge"]))
        p.drawRect(r.adjusted(0, 0, -1, -1))
        p.end()
        super().paintEvent(e)


# ---------- levá strana: originál s rámečky ----------
class Original(QWidget):
    """Stránka originálu (vykreslená MuPDF v hlavním vlákně) s rámečky bloků převodu: odstavce šedě, tabulky modře,
    vybraný blok silněji. Klik na rámeček přesune kurzor vpravo."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.pix: QPixmap | None = None
        self.scale = 1.0
        self.boxes: list[tuple[int, str, tuple]] = []
        self.current = -1
        self.focus: tuple | None = None                # právě kontrolované slovo (rámeček na originálu)
        self.setMinimumWidth(240)

    def show_page(self, pdf, index: int, boxes: list, width: int):
        page = pdf[index]
        self.scale = max(0.2, (width - 24) / page.rect.width)
        pm = page.get_pixmap(matrix=pymupdf.Matrix(self.scale, self.scale), alpha=False)
        img = QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format.Format_RGB888).copy()
        self.pix = QPixmap.fromImage(img)
        self.boxes = boxes
        self.setFixedSize(self.pix.width() + 24, self.pix.height() + 24)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.c["desk"]))
        if self.pix is None:
            return
        p.drawPixmap(12, 12, self.pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for bi, kind, box in self.boxes:
            if not box:
                continue
            r = QRectF(12 + box[0] * self.scale - 2, 12 + box[1] * self.scale - 2,
                       (box[2] - box[0]) * self.scale + 4, (box[3] - box[1]) * self.scale + 4)
            col = QColor(theme.c["accent"]) if kind == "table" else QColor(theme.c["ink3"])
            if kind == "picture":
                col = QColor(theme.c["stamp"])
            sel = bi == self.current
            pen = QPen(col, 2.5 if sel else 1.2)
            if kind not in ("table", "picture") and not sel:
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            if sel:
                fill = QColor(col)
                fill.setAlpha(28)
                p.setBrush(fill)
            else:
                p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)                                  # bez popisku: překrýval text nad tabulkou (snímek z Windows)
        if self.focus:                                     # kontrolované slovo: výrazný rámeček (je vidět, co se právě řeší)
            x0, y0, x1, y1 = self.focus
            p.setPen(QPen(QColor(theme.c["focus"]), 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(12 + x0 * self.scale - 4, 12 + y0 * self.scale - 4, (x1 - x0) * self.scale + 8, (y1 - y0) * self.scale + 8))

    def mousePressEvent(self, e):
        x, y = (e.position().x() - 12) / self.scale, (e.position().y() - 12) / self.scale
        hits = [(bi, box) for bi, _k, box in self.boxes if box and box[0] <= x <= box[2] and box[1] <= y <= box[3]]
        if hits:
            bi = min(hits, key=lambda h: (h[1][2] - h[1][0]) * (h[1][3] - h[1][1]))[0]
            self.owner.goto_block(bi)


# ---------- lišta ----------
def toolbar(w) -> None:
    bar = QToolBar("Převod")
    bar.setMovable(False)
    w.addToolBar(bar)
    w.acts = {}

    def act(key, text, fn, shortcut=None, icon=None, tip=None):
        a = QAction(text, w)
        if icon:
            a.setIcon(glyphs.icon(icon))
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setToolTip(f"{tip or text}" + (f" ({shortcut})" if shortcut else ""))
        a.triggered.connect(fn)
        bar.addAction(a)
        w.acts[key] = a
        return a

    main = [act("docx", "Uložit Word", w.save_docx, "Ctrl+S", "save", "Uložit do Wordu (.docx)"),
            act("xlsx", "Uložit Excel", w.save_xlsx, "Ctrl+E", "export", "Uložit tabulky do Excelu (.xlsx)")]
    if w.pdf_copy:                                          # sken přečtený přes „Přečíst sken“: i prohledávatelná kopie
        main.append(act("pdf", "Uložit PDF s textem", w.save_pdf, "Ctrl+Shift+S", "ocr",
                        "Uložit kopii skenu, ve které jde text hledat a kopírovat (obraz stránek se nemění)"))
    for a in main:
        bar.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)   # hlavní volby i s textem
    bar.addSeparator()
    act("undo", "Zpět", lambda: w.edit.undo(), "Ctrl+Z", "undo")
    act("redo", "Znovu", lambda: w.edit.redo(), "Ctrl+Y", "redo")
    bar.addSeparator()
    _font_boxes(w, bar)
    act("bold", "Tučně", w.toggle_bold, "Ctrl+B", None)
    act("left", "Vlevo", lambda: w._align(Qt.AlignmentFlag.AlignLeft), "Ctrl+L")
    act("center", "Na střed", lambda: w._align(Qt.AlignmentFlag.AlignHCenter), "Ctrl+Shift+E")
    act("right", "Vpravo", lambda: w._align(Qt.AlignmentFlag.AlignRight), "Ctrl+R")
    bar.addSeparator()
    act("row_add", "Řádek +", w.row_add, None, "plus", "Přidat řádek tabulky pod kurzor")
    act("row_del", "Řádek −", w.row_del, None, "minus", "Smazat řádek tabulky s kurzorem")
    act("copy_table", "Kopírovat tabulku", w.copy_table, "Ctrl+Shift+C", "copy", "Tabulka s kurzorem do schránky (vložit do Excelu)")
    bar.addSeparator()
    act("next", "Další ke kontrole", lambda: w.next_unsure(), "F3", "search", "Přejít na další žluté místo")
    act("ok", "Je to správně", w.confirm, "Ctrl+Return", None, "Potvrdit čtení: místo zezelená a zůstane dohledatelné")
    for key, text, fn, sc in (("prev", "Předchozí ke kontrole", lambda: w.next_unsure(True), "Shift+F3"),
                              ("alt", "Použít jiné čtení", w.use_alt, "Ctrl+J")):
        a = QAction(text, w)                                # jen zkratka; tlačítka jsou v pruhu kontroly
        a.setShortcut(QKeySequence(sc))
        a.triggered.connect(fn)
        w.addAction(a)
        w.acts[key] = a


def _font_boxes(w, bar: QToolBar) -> None:
    w.font_box = QFontComboBox()
    w.font_box.setMaximumWidth(170)
    w.font_box.setToolTip("Písmo vybraného textu")
    w.font_box.currentFontChanged.connect(lambda f: w._merge(family=f.family()))
    bar.addWidget(w.font_box)
    w.size_box = QComboBox()
    w.size_box.setEditable(True)
    w.size_box.addItems(SIZES)
    w.size_box.setCurrentText("11")
    w.size_box.setMaximumWidth(56)
    w.size_box.setToolTip("Velikost písma")
    w.size_box.textActivated.connect(lambda s: w._merge(size=s))
    bar.addWidget(w.size_box)


# ---------- střed ----------
def central(w) -> None:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    w.banner = QLabel()
    w.banner.setObjectName("prevodPruh")
    w.banner.setWordWrap(True)
    w.banner.setStyleSheet(f"QLabel#prevodPruh{{background:{theme.c['work_bar']};color:{theme.c['paper']};padding:5px 10px;font-weight:bold}}")
    lay.addWidget(w.banner)
    w.review = ReviewStrip(w)
    lay.addWidget(w.review)
    split = QSplitter(Qt.Orientation.Horizontal)
    split.addWidget(_left(w))
    split.addWidget(_right(w))
    split.setSizes([480, 800])
    lay.addWidget(split, 1)
    w.setCentralWidget(box)
    w.counts = QLabel()
    w.statusBar().addPermanentWidget(w.counts)


def _left(w) -> QWidget:
    """Originál: přechod po stranách a stránka s rámečky."""
    left = QWidget()
    ll = QVBoxLayout(left)
    ll.setContentsMargins(0, 0, 0, 0)
    ll.setSpacing(0)
    nav = QHBoxLayout()
    nav.setContentsMargins(8, 3, 8, 3)
    w.prev_btn, w.next_btn = QToolButton(), QToolButton()
    w.prev_btn.setIcon(glyphs.icon("up"))
    w.next_btn.setIcon(glyphs.icon("down"))
    w.prev_btn.setToolTip("Předchozí strana originálu")
    w.next_btn.setToolTip("Další strana originálu")
    w.prev_btn.clicked.connect(lambda: w.show_page(w.cur_page - 1))
    w.next_btn.clicked.connect(lambda: w.show_page(w.cur_page + 1))
    w.page_lbl = QLabel()
    nav.addWidget(QLabel("Originál"))
    nav.addStretch(1)
    nav.addWidget(w.prev_btn)
    nav.addWidget(w.page_lbl)
    nav.addWidget(w.next_btn)
    ll.addLayout(nav)
    w.orig = Original(w)
    w.scroll = QScrollArea()
    w.scroll.setWidget(w.orig)
    w.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    w.scroll.setStyleSheet(f"QScrollArea{{background:{theme.c['desk']};border:none}}")
    ll.addWidget(w.scroll, 1)
    return left


def _right(w) -> QWidget:
    """Výsledek: legenda barev a upravitelný list."""
    right = QWidget()
    rl = QVBoxLayout(right)
    rl.setContentsMargins(0, 0, 0, 0)
    rl.setSpacing(0)
    head = QLabel(f"  Výsledek – upravitelný text (tabulky v modrém rámečku) &nbsp; {chip(UNSURE)} {chip(CONFIRMED)} {chip(FIXED)}")
    head.setTextFormat(Qt.TextFormat.RichText)
    head.setStyleSheet(f"color:{theme.c['ink2']};padding:4px 6px")
    rl.addWidget(head)
    w.edit = PaperEdit()
    w.edit.setAcceptRichText(False)
    w.edit.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
    w.edit.setLineWrapColumnOrWidth(720)
    w.edit.setStyleSheet("QTextEdit{border:none}")
    pal = w.edit.viewport().palette()                        # šedá plocha kolem listu: je to provizorium, ne dokument
    pal.setColor(QPalette.ColorRole.Base, QColor(theme.c["work_desk"]))
    w.edit.viewport().setPalette(pal)
    w.edit.viewport().setAutoFillBackground(True)
    w.edit.setPalette(pal)
    w.edit.document().setDocumentMargin(18)
    rl.addWidget(w.edit, 1)
    return right
