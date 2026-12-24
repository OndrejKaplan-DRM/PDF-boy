"""Okno „Převod – pracovní kopie“ (volba 4a, D-043): vlevo originál s rámečky odstavců a tabulek, vpravo upravitelný výsledek
převodu na šedé ploše s pruhem „pracovní kopie“. Základní formátování (písmo, velikost, tučně, zarovnání), práce s tabulkami
(řádek přidat a smazat, kopírovat jako tabulku pro Excel), přechod na další nejisté místo a jeho potvrzení, uložení do Wordu
a Excelu. Model dokumentu přichází jako JSON z procesu `PDFboy-cli prevod --model` (OCR, Pillow, numpy ani OpenCV se do okna
nenačtou); zápis .docx a .xlsx je čistý Python (core/conv_docx, conv_xlsx)."""
from __future__ import annotations

import os

import pymupdf
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QFont, QImage, QKeySequence, QPainter, QPalette, QPen, QPixmap,
                           QTextCharFormat, QTextCursor)
from PySide6.QtWidgets import (QApplication, QComboBox, QFontComboBox, QHBoxLayout, QLabel, QMainWindow, QScrollArea,
                               QSplitter, QTextEdit, QToolBar, QToolButton, QVBoxLayout, QWidget)

from ..core import conv_docx, conv_xlsx, safeio
from ..core.conv_model import Doc, Para, Picture, Table
from . import dialogs, glyphs, theme
from .convert_doc import BLOCK, PAGE, SIZES, UNSURE, build_document, export_model
from .convert_review import CONFIRMED, FIXED, Review, ReviewStrip, chip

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


# ---------- okno ----------
class ConvertWindow(Review, QMainWindow):
    def __init__(self, parent, model: Doc, pdf_path: str, page_map: list[int], base: str, report: dict | None = None,
                 cleanup=None, password: str = "", reading: dict | None = None):
        # Samostatné okno (bez vlastníka): ve Windows by jinak leželo vždy nad hlavním oknem a nešlo by se k němu vrátit
        # pro další soubor (Ondřej 2026-12-12). Hlavní okno si pracovní kopie pamatuje a při zavření je zavře samo.
        super().__init__(None)
        self.win = parent
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.model, self.base, self.report, self.cleanup = model, base, report or {}, cleanup
        self.page_map = page_map
        self.reading = reading or {}                               # „Přečíst sken“: zpráva čtení (kdo četl, semafor, kopie PDF)
        copy = self.reading.get("vystupy", {}).get("pdf") or ""
        self.pdf_copy = copy if copy and os.path.exists(copy) else ""
        self.pdf = pymupdf.open(pdf_path) if pdf_path and os.path.exists(pdf_path) else None
        if self.pdf is not None and self.pdf.is_encrypted and not (password and self.pdf.authenticate(password)):
            self.pdf.close()                                        # zamčený originál bez hesla: výsledek ano, obraz vlevo ne
            self.pdf = None
        self.cur_page = 0
        self.setWindowTitle(f"Převod – pracovní kopie – {os.path.basename(base)}[*]")
        self.resize(1280, 820)
        self._build()
        self.doc, self.images = build_document(model)
        self.edit.setDocument(self.doc)
        self._init_review()
        self.doc.modificationChanged.connect(lambda m: self.setWindowModified(m))
        self.edit.cursorPositionChanged.connect(self._cursor_moved)
        self.edit.selectionChanged.connect(self._update_review)
        self._update_counts()
        self._cursor_moved()
        if self.tally()[UNSURE]:                                   # rovnou ukázat první místo ke kontrole
            self.next_unsure()

    # stavba
    def _build(self):
        bar = QToolBar("Převod")
        bar.setMovable(False)
        self.addToolBar(bar)
        self.acts = {}

        def act(key, text, fn, shortcut=None, icon=None, tip=None):
            a = QAction(text, self)
            if icon:
                a.setIcon(glyphs.icon(icon))
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            a.setToolTip(f"{tip or text}" + (f" ({shortcut})" if shortcut else ""))
            a.triggered.connect(fn)
            bar.addAction(a)
            self.acts[key] = a
            return a

        main = [act("docx", "Uložit Word", self.save_docx, "Ctrl+S", "save", "Uložit do Wordu (.docx)"),
                act("xlsx", "Uložit Excel", self.save_xlsx, "Ctrl+E", "export", "Uložit tabulky do Excelu (.xlsx)")]
        if self.pdf_copy:                                          # sken přečtený přes „Přečíst sken“: i prohledávatelná kopie
            main.append(act("pdf", "Uložit PDF s textem", self.save_pdf, "Ctrl+Shift+S", "ocr",
                            "Uložit kopii skenu, ve které jde text hledat a kopírovat (obraz stránek se nemění)"))
        for a in main:
            bar.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)   # hlavní volby i s textem
        bar.addSeparator()
        act("undo", "Zpět", lambda: self.edit.undo(), "Ctrl+Z", "undo")
        act("redo", "Znovu", lambda: self.edit.redo(), "Ctrl+Y", "redo")
        bar.addSeparator()
        self.font_box = QFontComboBox()
        self.font_box.setMaximumWidth(170)
        self.font_box.setToolTip("Písmo vybraného textu")
        self.font_box.currentFontChanged.connect(lambda f: self._merge(family=f.family()))
        bar.addWidget(self.font_box)
        self.size_box = QComboBox()
        self.size_box.setEditable(True)
        self.size_box.addItems(SIZES)
        self.size_box.setCurrentText("11")
        self.size_box.setMaximumWidth(56)
        self.size_box.setToolTip("Velikost písma")
        self.size_box.textActivated.connect(lambda s: self._merge(size=s))
        bar.addWidget(self.size_box)
        act("bold", "Tučně", self.toggle_bold, "Ctrl+B", None)
        act("left", "Vlevo", lambda: self._align(Qt.AlignmentFlag.AlignLeft), "Ctrl+L")
        act("center", "Na střed", lambda: self._align(Qt.AlignmentFlag.AlignHCenter), "Ctrl+Shift+E")
        act("right", "Vpravo", lambda: self._align(Qt.AlignmentFlag.AlignRight), "Ctrl+R")
        bar.addSeparator()
        act("row_add", "Řádek +", self.row_add, None, "plus", "Přidat řádek tabulky pod kurzor")
        act("row_del", "Řádek −", self.row_del, None, "minus", "Smazat řádek tabulky s kurzorem")
        act("copy_table", "Kopírovat tabulku", self.copy_table, "Ctrl+Shift+C", "copy", "Tabulka s kurzorem do schránky (vložit do Excelu)")
        bar.addSeparator()
        act("next", "Další ke kontrole", lambda: self.next_unsure(), "F3", "search", "Přejít na další žluté místo")
        act("ok", "Je to správně", self.confirm, "Ctrl+Return", None, "Potvrdit čtení: místo zezelená a zůstane dohledatelné")
        for key, text, fn, sc in (("prev", "Předchozí ke kontrole", lambda: self.next_unsure(True), "Shift+F3"),
                                  ("alt", "Použít jiné čtení", self.use_alt, "Ctrl+J")):
            a = QAction(text, self)                                # jen zkratka; tlačítka jsou v pruhu kontroly
            a.setShortcut(QKeySequence(sc))
            a.triggered.connect(fn)
            self.addAction(a)
            self.acts[key] = a

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.banner = QLabel()
        self.banner.setObjectName("prevodPruh")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(f"QLabel#prevodPruh{{background:{theme.c['work_bar']};color:{theme.c['paper']};padding:5px 10px;font-weight:bold}}")
        lay.addWidget(self.banner)
        self.review = ReviewStrip(self)
        lay.addWidget(self.review)
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)
        nav = QHBoxLayout()
        nav.setContentsMargins(8, 3, 8, 3)
        self.prev_btn, self.next_btn = QToolButton(), QToolButton()
        self.prev_btn.setIcon(glyphs.icon("up"))
        self.next_btn.setIcon(glyphs.icon("down"))
        self.prev_btn.setToolTip("Předchozí strana originálu")
        self.next_btn.setToolTip("Další strana originálu")
        self.prev_btn.clicked.connect(lambda: self.show_page(self.cur_page - 1))
        self.next_btn.clicked.connect(lambda: self.show_page(self.cur_page + 1))
        self.page_lbl = QLabel()
        nav.addWidget(QLabel("Originál"))
        nav.addStretch(1)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.page_lbl)
        nav.addWidget(self.next_btn)
        ll.addLayout(nav)
        self.orig = Original(self)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.orig)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.scroll.setStyleSheet(f"QScrollArea{{background:{theme.c['desk']};border:none}}")
        ll.addWidget(self.scroll, 1)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        head = QLabel(f"  Výsledek – upravitelný text (tabulky v modrém rámečku) &nbsp; {chip(UNSURE)} {chip(CONFIRMED)} {chip(FIXED)}")
        head.setTextFormat(Qt.TextFormat.RichText)
        head.setStyleSheet(f"color:{theme.c['ink2']};padding:4px 6px")
        rl.addWidget(head)
        self.edit = PaperEdit()
        self.edit.setAcceptRichText(False)
        self.edit.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
        self.edit.setLineWrapColumnOrWidth(720)
        self.edit.setStyleSheet("QTextEdit{border:none}")
        pal = self.edit.viewport().palette()                        # šedá plocha kolem listu: je to provizorium, ne dokument
        pal.setColor(QPalette.ColorRole.Base, QColor(theme.c["work_desk"]))
        self.edit.viewport().setPalette(pal)
        self.edit.viewport().setAutoFillBackground(True)
        self.edit.setPalette(pal)
        self.edit.document().setDocumentMargin(18)
        rl.addWidget(self.edit, 1)
        split.addWidget(right)
        split.setSizes([480, 800])
        lay.addWidget(split, 1)
        self.setCentralWidget(central)
        self.counts = QLabel()
        self.statusBar().addPermanentWidget(self.counts)

    # stav
    def _update_counts(self):
        tables = sum(1 for p in self.model.pages for b in p.blocks if isinstance(b, Table))
        paras = sum(1 for p in self.model.pages for b in p.blocks if isinstance(b, Para))
        n = self.tally()
        checks = self.report.get("kontroly") or []
        txt = (f"PRACOVNÍ KOPIE – {'čtení skenu' if self.reading else 'převod z'} „{os.path.basename(self.base)}“"
               f"{self._read_by()}. Originál se nemění; uloží se jen to, co uložíte tlačítky Uložit Word / Uložit Excel"
               f"{' / Uložit PDF s textem' if self.pdf_copy else ''}.  Ke kontrole (žlutě): {n[UNSURE]}")
        if n[CONFIRMED] or n[FIXED]:
            txt += f" · potvrzeno {n[CONFIRMED]} · opraveno {n[FIXED]}"
        if checks:
            txt += f" · přepočet tabulek nesedí: {len(checks)}"
        self.banner.setText(txt)
        self.counts.setText(f"stran {len(self.model.pages)} · odstavců {paras} · tabulek {tables} · ke kontrole {n[UNSURE]}")
        self._update_review()

    def _read_by(self) -> str:
        """Kdo sken četl a jak dopadly strany: „ (četl OCR-boy 0.7.0, rychlý profil; strany: zelená 2, žlutá 1)“."""
        pages = self.reading.get("strany") or []
        if not pages:
            return ""
        from .. import ocr_cli
        marks = [f"{g} {k}" for g in ("zelená", "žlutá", "červená") if (k := sum(1 for p in pages if p.get("semafor") == g))]
        return f" (četl {ocr_cli.reader(self.reading)}" + ("; strany: " + ", ".join(marks) if marks else "") + ")"

    def _block_of_cursor(self) -> tuple[int, int]:
        cur = self.edit.textCursor()
        table = cur.currentTable()
        if table is not None:
            f = table.format()
            return int(f.property(PAGE) or 0), int(f.property(BLOCK) if f.property(BLOCK) is not None else -1)
        bf = cur.block().blockFormat()
        page = bf.property(PAGE)
        b = cur.block()
        while page is None and b.isValid():                         # nový odstavec napsaný ručně: strana z předchozího
            b = b.previous()
            page = b.blockFormat().property(PAGE)
        blk = bf.property(BLOCK)
        return int(page or 0), int(blk) if blk is not None else -1

    def _cursor_moved(self):
        page, blk = self._block_of_cursor()
        if page != self.cur_page or self.orig.pix is None:
            self.show_page(page)
        if self.orig.current != blk:
            self.orig.current = blk
            self.orig.update()
            self._scroll_to(blk)
        f = self.edit.currentCharFormat()
        self.size_box.blockSignals(True)
        self.size_box.setCurrentText(str(round(f.fontPointSize() or 11)))
        self.size_box.blockSignals(False)
        self._update_review()
        if self.orig.focus:                                         # kontrolované slovo na originálu do zorného pole
            x0, y0, x1, y1 = self.orig.focus
            self.scroll.ensureVisible(int(12 + (x0 + x1) / 2 * self.orig.scale), int(12 + (y0 + y1) / 2 * self.orig.scale), 60, 90)

    def show_page(self, index: int):
        if not self.model.pages:
            return
        index = max(0, min(len(self.model.pages) - 1, index))
        self.cur_page = index
        self.page_lbl.setText(f"strana {index + 1} z {len(self.model.pages)}")
        self.prev_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(index < len(self.model.pages) - 1)
        if self.pdf is None:
            return
        src = self.page_map[index] if index < len(self.page_map) else index
        if src >= self.pdf.page_count:
            return
        boxes = []
        for bi, b in enumerate(self.model.pages[index].blocks):
            kind = "table" if isinstance(b, Table) else "picture" if isinstance(b, Picture) else "para"
            boxes.append((bi, kind, getattr(b, "box", None)))
        self.orig.show_page(self.pdf, src, boxes, max(300, self.scroll.viewport().width() - 6))

    def _scroll_to(self, blk: int):
        for bi, _k, box in self.orig.boxes:
            if bi == blk and box:
                self.scroll.ensureVisible(int(12 + (box[0] + box[2]) / 2 * self.orig.scale),
                                          int(12 + (box[1] + box[3]) / 2 * self.orig.scale), 40, 120)
                return

    def goto_block(self, blk: int):
        """Klik na rámeček vlevo → kurzor na začátek bloku vpravo."""
        b = self.doc.begin()
        while b.isValid():
            f = b.blockFormat()
            t = QTextCursor(b).currentTable()
            pf = t.format() if t is not None else f
            if pf.property(PAGE) == self.cur_page and pf.property(BLOCK) == blk:
                cur = QTextCursor(b)
                self.edit.setTextCursor(cur)
                self.edit.ensureCursorVisible()
                self.edit.setFocus()
                return
            b = b.next()

    # úpravy
    def _merge(self, family: str | None = None, size: str | None = None):
        f = QTextCharFormat()
        if family:
            f.setFontFamilies([family])
        if size:
            try:
                f.setFontPointSize(float(size.replace(",", ".")))
            except ValueError:
                return
        cur = self.edit.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.SelectionType.WordUnderCursor)
        self._busy = True                                           # změna písma není oprava čtení
        try:
            cur.mergeCharFormat(f)
            self.edit.mergeCurrentCharFormat(f)
        finally:
            self._busy = False

    def toggle_bold(self):
        f = QTextCharFormat()
        f.setFontWeight(QFont.Weight.Normal if self.edit.fontWeight() >= QFont.Weight.DemiBold else QFont.Weight.Bold)
        cur = self.edit.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.SelectionType.WordUnderCursor)
        self._busy = True
        try:
            cur.mergeCharFormat(f)
        finally:
            self._busy = False

    def _align(self, how) -> None:
        self._busy = True
        try:
            self.edit.setAlignment(how)
        finally:
            self._busy = False

    def row_add(self):
        t = self.edit.textCursor().currentTable()
        if t is None:
            self.statusBar().showMessage("Kurzor není v tabulce.", 4000)
            return
        cell = t.cellAt(self.edit.textCursor())
        r0, c0 = cell.row(), max(0, cell.column())
        t.insertRows(r0 + 1, 1)
        self.edit.setTextCursor(t.cellAt(r0 + 1, c0).firstCursorPosition())   # kurzor do nového řádku

    def row_del(self):
        cur = self.edit.textCursor()
        t = cur.currentTable()
        if t is None:
            self.statusBar().showMessage("Kurzor není v tabulce.", 4000)
            return
        if t.rows() <= 1:
            return
        cell = t.cellAt(cur)
        r0, c0 = cell.row(), max(0, cell.column())                  # buňka po smazání neplatí (pád Qt při čtení)
        t.removeRows(r0, 1)
        self.edit.setTextCursor(t.cellAt(min(r0, t.rows() - 1), c0).firstCursorPosition())   # kurzor zůstane v tabulce

    def copy_table(self):
        cur = self.edit.textCursor()
        t = cur.currentTable()
        if t is None:
            self.statusBar().showMessage("Kurzor není v tabulce – klikněte do tabulky, kterou chcete kopírovat.", 5000)
            return
        model = export_model(self.doc, self.images)
        starts = [f.firstPosition() for f in self.doc.rootFrame().childFrames() if hasattr(f, "cellAt")]
        idx = starts.index(t.firstPosition()) if t.firstPosition() in starts else -1
        tables = model.tables()
        if 0 <= idx < len(tables):
            QApplication.clipboard().setText(conv_xlsx.tsv(tables[idx]))
            self.statusBar().showMessage(f"Tabulka ({len(tables[idx].rows)} řádků) je ve schránce – v Excelu Ctrl+V.", 5000)

    # uložení
    def _target(self, ext: str) -> str:
        title = "Uložit do Wordu" if ext == "docx" else "Uložit tabulky do Excelu"
        return dialogs.save_path(self, title, safeio.unique_path(self.base + f" (převod).{ext}"), ext) or ""

    def save_docx(self) -> str:
        path = self._target("docx")
        if not path:
            return ""
        model = export_model(self.doc, self.images, self.model.title)
        safeio.atomic_write_bytes(path, conv_docx.to_bytes(model))
        self.doc.setModified(False)
        self._opened(path)
        return path

    def save_xlsx(self) -> str:
        model = export_model(self.doc, self.images, self.model.title)
        if not model.tables():
            dialogs.info(self, "Uložit Excel", "V převodu není žádná tabulka. Do Excelu jde jen obsah tabulek.")
            return ""
        path = self._target("xlsx")
        if not path:
            return ""
        safeio.atomic_write_bytes(path, conv_xlsx.to_bytes(model))
        self._opened(path)
        return path

    def save_pdf(self) -> str:
        """Prohledávatelná kopie skenu z téhož čtení: obraz stránek beze změny, pod ním text k hledání a kopírování."""
        if not self.pdf_copy or not os.path.exists(self.pdf_copy):
            return ""
        path = dialogs.save_path(self, "Uložit PDF s textem", safeio.copy_name(self.base + ".pdf", "ocr"), "pdf")
        if not path:
            return ""
        with open(self.pdf_copy, "rb") as f:
            safeio.atomic_write_bytes(path, f.read())
        cfg = getattr(self.win, "cfg", None)
        shown = bool(cfg and cfg.get("convert.open")) and self.win.open_path(path) is not None
        self.statusBar().showMessage(("Uloženo a otevřeno v hlavním okně PDF-boy: " if shown else "Uloženo: ") + path, 12000)
        n = self.tally()
        if n[FIXED] or self.doc.isModified():                      # opravy z kontroly v PDF zatím nejsou (volba 7a: později)
            dialogs.info(self, "PDF s textem je uložené",
                         f"{path}\n\nPozor: text v tomto PDF je čtení programu před vašimi úpravami. Opravy z kontroly"
                         + (f" ({n[FIXED]})" if n[FIXED] else "") + " jsou zatím jen ve Wordu a Excelu.")
        return path

    def _opened(self, path: str) -> None:
        """Po uložení výsledek otevřít ve Wordu nebo Excelu (volba convert.open, D-046) a říct, kde leží."""
        from . import convert_ui
        cfg = getattr(self.win, "cfg", None)
        app = "ve Wordu" if path.endswith(".docx") else "v Excelu"
        done = bool(cfg and cfg.get("convert.open")) and convert_ui.open_file(path)
        self.statusBar().showMessage((f"Uloženo a otevřeno {app}: " if done else "Uloženo: ") + path, 12000)

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_fitted", False):                     # originál překreslit na skutečnou šířku levé části
            self._fitted = True                                     # (při stavbě okna ji ještě nezná a stránka přetékala)
            QTimer.singleShot(0, self._refit)

    def _refit(self):
        self.show_page(self.cur_page)
        self._update_review()
        self.orig.update()

    def closeEvent(self, e):
        if self.doc.isModified() and not getattr(self, "force_close", False):
            ans = dialogs.save_changes(self, [f"převod „{os.path.basename(self.base)}“ (Word)"])
            if ans == "cancel":
                e.ignore()
                return
            if ans == "save" and not self.save_docx():
                e.ignore()
                return
        if self.pdf is not None:
            self.pdf.close()
        if self.cleanup:
            self.cleanup()
        e.accept()
