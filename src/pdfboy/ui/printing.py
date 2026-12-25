"""Tisk: systémové dialogové okno, rozsah stran, přizpůsobení na papír, samočinné otočení."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo, QPrintPreviewDialog

from ..core import look
from . import dialogs
from .ops import plural

MAX_PIXELS = 40_000_000        # strop na jednu vykreslenou stranu (A0 ve 300 DPI by nešlo do paměti)


def paint_pages(printer: QPrinter, vdoc, rows: list[int], dpi: int = 300, fit: bool = True, progress=None) -> int:
    """Vykreslí strany na tiskárnu. fit=True zmenší/zvětší na tiskovou plochu, jinak skutečná velikost. Místa označená k začernění
    se vytisknou začerněná, i když dokument ještě není uložený."""
    with vdoc.outgoing() as shown:
        return _paint(printer, shown, rows, dpi, fit, progress)


def _paint(printer: QPrinter, vdoc, rows: list[int], dpi: int, fit: bool, progress) -> int:
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError("Tiskárna neodpovídá.")
    done = 0
    try:
        res = printer.resolution()
        for k, row in enumerate(rows):
            if progress and progress(k, len(rows)) is False:
                break
            if k:
                printer.newPage()
            area = painter.viewport()
            w_pt, h_pt = vdoc.page_size(row)
            ref = vdoc.pages[row]
            turn = (w_pt > h_pt) != (area.width() > area.height())      # stránka na šířku, papír na výšku (nebo naopak)
            pw, ph = (h_pt, w_pt) if turn else (w_pt, h_pt)
            scale = min(area.width() / pw, area.height() / ph) if fit else res / 72
            use_dpi = min(dpi, res)
            if (w_pt * use_dpi / 72) * (h_pt * use_dpi / 72) > MAX_PIXELS:
                use_dpi = int(72 * (MAX_PIXELS / (w_pt * h_pt)) ** 0.5)
            m = pymupdf.Matrix(use_dpi / 72, use_dpi / 72).prerotate((ref.rot + (90 if turn else 0)) % 360)
            with look.plain(vdoc.load(row)) as page:
                pix = page.get_pixmap(matrix=m, alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
            tw, th = round(pw * scale), round(ph * scale)
            x = area.x() + max(0, (area.width() - tw) // 2)
            y = area.y() + max(0, (area.height() - th) // 2)
            painter.drawImage(QRect(x, y, tw, th), img)
            done += 1
    finally:
        painter.end()
    return done


def _rows(printer: QPrinter, tab) -> list[int]:
    n = tab.vdoc.page_count
    rng = printer.printRange()
    if rng == QPrinter.PrintRange.PageRange and printer.fromPage() > 0:
        return list(range(max(1, printer.fromPage()) - 1, min(n, printer.toPage() or n)))
    if rng == QPrinter.PrintRange.CurrentPage:
        return [tab.view.current]
    if rng == QPrinter.PrintRange.Selection:
        return tab.target_rows()
    return list(range(n))


def setup(printer: QPrinter) -> dict:
    """Volby tisku, které se mají příště nabídnout znovu (bez počtu kopií a rozsahu stran: ty patří jen k tomuhle tisku)."""
    return {"printer": printer.printerName(), "paper": printer.pageLayout().pageSize().id().value,
            "duplex": printer.duplex().value, "color": printer.colorMode().value, "tray": printer.paperSource().value}


def recall(printer: QPrinter, saved: dict) -> None:
    """Nastaví tiskárnu podle minula. Tiskárna, která tu už není, se přeskočí a nabídne se výchozí."""
    if not saved or saved.get("printer") and QPrinterInfo.printerInfo(saved["printer"]).isNull():
        return
    try:
        if saved.get("printer"):
            printer.setPrinterName(saved["printer"])
        printer.setPageSize(QPageSize(QPageSize.PageSizeId(saved["paper"])))
        printer.setDuplex(QPrinter.DuplexMode(saved["duplex"]))
        printer.setColorMode(QPrinter.ColorMode(saved["color"]))
        printer.setPaperSource(QPrinter.PaperSource(saved["tray"]))
    except (KeyError, TypeError, ValueError):
        return                                                     # poškozené nastavení nesmí zabránit tisku


def print_dialog(win):
    tab = win.tab()
    if not tab:
        return
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    recall(printer, win.cfg.state.get("print", {}))
    printer.setDocName(tab.vdoc.name)
    dlg = QPrintDialog(printer, win)
    dlg.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, True)
    dlg.setOption(QPrintDialog.PrintDialogOption.PrintCurrentPage, True)
    if len(tab.target_rows()) > 1:
        dlg.setOption(QPrintDialog.PrintDialogOption.PrintSelection, True)
    dlg.setMinMax(1, tab.vdoc.page_count)
    if dlg.exec() != QPrintDialog.DialogCode.Accepted:
        return
    win.cfg.state["print"] = setup(printer)
    rows = _rows(printer, tab)
    prog = dialogs.Progress(win, "Tisknu…", len(rows))
    try:
        n = paint_pages(printer, tab.vdoc, rows, win.cfg.get("print.dpi"), True, prog.step)
        win.statusBar().showMessage(f"Odesláno na tiskárnu: {plural(n)}.", 6000)
    except Exception as e:
        dialogs.error(win, "Tisk se nepodařil", str(e))
    finally:
        prog.close()


def preview(win):
    tab = win.tab()
    if not tab:
        return
    printer = QPrinter(QPrinter.PrinterMode.ScreenResolution)
    dlg = QPrintPreviewDialog(printer, win)
    dlg.setWindowTitle(f"Náhled tisku – {tab.vdoc.name}")
    rows = list(range(min(tab.vdoc.page_count, 200)))
    with tab.vdoc.outgoing() as shown:
        dlg.paintRequested.connect(lambda p: paint_pages(p, shown, rows, 110, True))
        dlg.resize(900, 700)
        dlg.exec()


def print_to_pdf(vdoc, path: str, rows: list[int] | None = None, dpi: int = 150) -> int:
    """Tisk do souboru PDF přes tiskový ovladač Qt (používají testy tiskové cesty)."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(path)
    return paint_pages(printer, vdoc, rows if rows is not None else list(range(vdoc.page_count)), dpi, True)
