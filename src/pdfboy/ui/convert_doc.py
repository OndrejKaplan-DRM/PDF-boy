"""Model převodu (core/conv_model.Doc) ↔ QTextDocument okna „Převod – pracovní kopie“ (D-043): odstavce s formátem znaků,
tabulky s nejistými buňkami žlutě, obrázky razítek, oddělovače stran; zpět do modelu pro zápis .docx a .xlsx. Vlastnosti
bloků (druh, pořadí na stránce, skupina tabulek, poznámky) drží vazbu na rámečky originálu vlevo."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument,
                           QTextFormat, QTextFrameFormat, QTextImageFormat, QTextLength, QTextTableFormat)

from ..core.conv_model import Cell, Doc, Page, Para, Picture, Run, Table
from . import theme

KIND = QTextFormat.Property.UserProperty + 1          # druh bloku: "page" (oddělovač strany), "p", "h1", "h2", "li"
BLOCK = QTextFormat.Property.UserProperty + 2         # pořadí bloku na stránce (pro rámeček vlevo)
PAGE = QTextFormat.Property.UserProperty + 3          # index strany modelu
GROUP = QTextFormat.Property.UserProperty + 4         # skupina tabulek (oddíly formuláře) → jeden list Excelu
NOTES = QTextFormat.Property.UserProperty + 5         # poznámky kontroly tabulky (oddělené \n)
def unsure() -> QColor:
    """Žlutá „ke kontrole“ (theme, stejná jako výplň v Excelu)."""
    return QColor(theme.c["unsure"])
SIZES = ["8", "9", "10", "11", "12", "14", "16", "18", "24"]


# ---------- model → dokument okna ----------
def build_document(model: Doc) -> tuple[QTextDocument, dict]:
    """conv_model.Doc → QTextDocument; vrací i obrázky podle jména (pro zpětný převod)."""
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Calibri", 11))
    root = doc.rootFrame().frameFormat()
    root.setPadding(28)
    doc.rootFrame().setFrameFormat(root)
    images: dict[str, Picture] = {}
    cur = QTextCursor(doc)
    first = True
    for pi, page in enumerate(model.pages):
        sep = QTextBlockFormat()
        sep.setProperty(KIND, "page")
        sep.setProperty(PAGE, pi)
        sep.setTopMargin(0 if first else 14)
        sep.setBottomMargin(4)
        sf = QTextCharFormat()
        sf.setForeground(QColor(theme.c["ink3"]))
        sf.setFontPointSize(8)
        if first:
            cur.setBlockFormat(sep)
            cur.setCharFormat(sf)
        else:
            cur.movePosition(QTextCursor.MoveOperation.End)
            cur.insertBlock(sep, sf)
        first = False
        label = f"— strana {pi + 1} ({'text z PDF' if page.source == 'text' else 'rozpoznáno OCR'}) —"
        cur.insertText(label, sf)
        for bi, b in enumerate(page.blocks):
            cur.movePosition(QTextCursor.MoveOperation.End)
            if isinstance(b, Para):
                _insert_para(cur, b, pi, bi)
            elif isinstance(b, Table):
                _insert_table(doc, cur, b, pi, bi)
            elif isinstance(b, Picture):
                name = f"pdfboy-img-{pi}-{bi}"
                images[name] = b
                doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), QImage.fromData(b.png))
                bf = QTextBlockFormat()
                bf.setProperty(KIND, "p")
                bf.setProperty(PAGE, pi)
                bf.setProperty(BLOCK, bi)
                cur.insertBlock(bf, QTextCharFormat())
                f = QTextImageFormat()
                f.setName(name)
                f.setWidth(min(360.0, b.width_pt * 1.0))
                f.setHeight(min(360.0, b.width_pt * 1.0) * b.height_pt / max(1.0, b.width_pt))
                f.setToolTip(b.alt)
                cur.insertImage(f)
    doc.clearUndoRedoStacks()
    doc.setModified(False)
    return doc, images


def _insert_para(cur: QTextCursor, p: Para, pi: int, bi: int):
    bf = QTextBlockFormat()
    bf.setProperty(KIND, p.kind)
    bf.setProperty(PAGE, pi)
    bf.setProperty(BLOCK, bi)
    bf.setAlignment({"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight}.get(p.align, Qt.AlignmentFlag.AlignLeft))
    bf.setBottomMargin(6)
    if p.kind in ("h1", "h2"):
        bf.setHeadingLevel(1 if p.kind == "h1" else 2)
        bf.setTopMargin(8)
    if p.kind == "li":
        bf.setIndent(1)
    cur.insertBlock(bf, QTextCharFormat())
    for r in p.runs:
        f = QTextCharFormat()
        f.setFontWeight(QFont.Weight.Bold if (r.bold or p.kind in ("h1", "h2")) else QFont.Weight.Normal)
        if p.kind in ("h1", "h2"):
            f.setFontPointSize(16 if p.kind == "h1" else 13)
        if r.unsure:
            f.setBackground(unsure())
        cur.insertText(r.text, f)


def _insert_table(doc: QTextDocument, cur: QTextCursor, t: Table, pi: int, bi: int):
    tf = QTextTableFormat()
    tf.setBorder(1)
    tf.setBorderBrush(QBrush(QColor(theme.c["accent"])))
    tf.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
    tf.setCellPadding(3)
    tf.setCellSpacing(0)
    tf.setTopMargin(6)
    tf.setBottomMargin(8)
    tf.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
    tf.setProperty(KIND, "table")
    tf.setProperty(PAGE, pi)
    tf.setProperty(BLOCK, bi)
    tf.setProperty(GROUP, t.group)
    tf.setProperty(NOTES, "\n".join(t.notes))
    rows, cols = len(t.rows), max(1, t.ncols)
    table = cur.insertTable(rows, cols, tf)
    for r, row in enumerate(t.rows):
        for c in range(cols):
            cell = row[c] if c < len(row) else Cell("")
            tc = table.cellAt(r, c).firstCursorPosition()
            f = QTextCharFormat()
            f.setFontWeight(QFont.Weight.Bold if cell.bold else QFont.Weight.Normal)
            if cell.unsure:
                f.setBackground(unsure())
            tc.insertText(cell.text, f)
    cur.movePosition(QTextCursor.MoveOperation.End)


# ---------- dokument okna → model ----------
def _runs(block) -> list[Run]:
    out: list[Run] = []
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        it += 1
        if not frag.isValid() or frag.charFormat().isImageFormat():
            continue
        f = frag.charFormat()
        yellow = f.background().style() != Qt.BrushStyle.NoBrush and f.background().color().rgb() == unsure().rgb()
        bold = f.fontWeight() >= QFont.Weight.DemiBold
        text = frag.text().replace(" ", " ")
        if out and out[-1].unsure == yellow and out[-1].bold == bold:
            out[-1].text += text
        else:
            out.append(Run(text, yellow, bold))
    return out


def _images_in(block, images: dict) -> list[Picture]:
    out = []
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        it += 1
        if frag.isValid() and frag.charFormat().isImageFormat():
            pic = images.get(frag.charFormat().toImageFormat().name())
            if pic is not None:
                out.append(pic)
    return out


def export_model(doc: QTextDocument, images: dict, title: str = "") -> Doc:
    """Upravený dokument okna → conv_model.Doc (pro zápis .docx a .xlsx). Oddělovače stran se nepřenášejí."""
    model = Doc(title=title)
    page = Page()

    def flush_page():
        nonlocal page
        if page.blocks or model.pages:
            model.pages.append(page)
        page = Page()

    it = doc.rootFrame().begin()
    while not it.atEnd():
        frame, block = it.currentFrame(), it.currentBlock()
        it += 1
        if frame is not None:
            table = frame if hasattr(frame, "cellAt") else None
            if table is None:
                continue
            fmt = table.format()
            rows = []
            for r in range(table.rows()):
                row = []
                for c in range(table.columns()):
                    cell = table.cellAt(r, c)
                    texts, unsure, bold = [], False, True
                    b = cell.firstCursorPosition().block()
                    end = cell.lastCursorPosition().block()
                    while b.isValid():
                        rs = _runs(b)
                        texts.append("".join(x.text for x in rs))
                        unsure = unsure or any(x.unsure for x in rs if x.text.strip())
                        bold = bold and all(x.bold for x in rs if x.text.strip())
                        if b == end:
                            break
                        b = b.next()
                    text = " ".join(t for t in texts if t.strip()).strip()
                    row.append(Cell(text, unsure, bold and bool(text)))
                rows.append(row)
            notes = [n for n in str(fmt.property(NOTES) or "").split("\n") if n]
            page.blocks.append(Table(rows, False, notes, str(fmt.property(GROUP) or "")))
            continue
        if not block.isValid():
            continue
        kind = block.blockFormat().property(KIND)
        if kind == "page":
            flush_page()
            continue
        for pic in _images_in(block, images):
            page.blocks.append(pic)
        runs = [r for r in _runs(block)]
        if not "".join(r.text for r in runs).strip():
            continue
        al = block.blockFormat().alignment()
        align = "center" if al & Qt.AlignmentFlag.AlignHCenter else "right" if al & Qt.AlignmentFlag.AlignRight else "left"
        level = block.blockFormat().headingLevel()
        k = {1: "h1", 2: "h2"}.get(level, kind if kind in ("p", "li") else "p")
        page.blocks.append(Para(runs, k, align))
    flush_page()
    return model
