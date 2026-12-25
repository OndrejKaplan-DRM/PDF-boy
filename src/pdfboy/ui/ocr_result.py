"""Okno „Výsledek OCR“: semafor po stranách, místa ke kontrole s výřezem obrazu, co se kam uložilo a co s tím dál.

Po zkoušce 0.8.0 (Ondřej 2026-12-12): okno musí říct, které soubory vznikly a kde; „Otevřít kopii s textem“ musí být
vidět (nová záložka, zpráva v okně); a z míst ke kontrole vede cesta ke skutečné kontrole a opravě – okno „Převod –
pracovní kopie“ nad týmž čtením (bez druhého čtení), odkud se ukládá Word a Excel se značkami."""
from __future__ import annotations

import os
from html import escape

import pymupdf
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from .ocr_ui import COLORS, MAX_ROWS, MEANING
from .ops import plural

OUT_NAMES = {"pdf": "kopie s textem (jde v ní hledat, označovat a kopírovat)", "txt": "text", "csv": "tabulky pro Excel (CSV)"}


def reveal(path: str):
    QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path)))


class ResultDialog(QDialog):
    """Výsledek: semafor po stranách a místa ke kontrole s výřezem obrazu. Klik na řádek ukáže místo v dokumentu."""

    def __init__(self, win, tab, rep: dict, keep: str = "", password: str = ""):
        super().__init__(win)
        self.win, self.tab, self.rep = win, tab, rep
        self.keep, self.password = keep, password      # složka s modelem pro kontrolu (smaže se, když se nepoužije)
        self.review_win = None
        self.setWindowTitle("Výsledek OCR")
        self.setModal(False)
        self.resize(780, 600)
        lay = QVBoxLayout(self)
        pages = rep["strany"]
        cnt = {g: sum(1 for p in pages if p["semafor"] == g) for g in COLORS}
        from .. import ocr_cli
        todo = sum(len(p["kontrola"]) for p in pages)
        head = QLabel(f"Rozpoznáno stran: <b>{len(pages)}</b> – " + ", ".join(
            f"<span style='color:{COLORS[g]}'><b>{g} {cnt[g]}</b></span>" for g in COLORS if cnt[g]) +
            f" &nbsp;·&nbsp; četl: {escape(ocr_cli.reader(rep))}" +
            (f" &nbsp;·&nbsp; míst ke kontrole: <b>{todo}</b>" if todo else "") +
            "<br>" + "<br>".join(f"<span style='color:{COLORS[g]}'>●</span> {g}: {MEANING[g]}" for g in COLORS if cnt[g]))
        head.setWordWrap(True)
        lay.addWidget(head)
        self.saved = QLabel()
        self.saved.setWordWrap(True)
        self.saved.setTextFormat(Qt.TextFormat.RichText)
        self.saved.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.saved)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Strana / přečteno", "Obraz", "Jiné čtení", "Proč"])
        self.tree.setRootIsDecorated(True)
        self.tree.setIconSize(QPixmap(220, 30).size())
        self.tree.itemActivated.connect(self._jump)
        self.tree.itemClicked.connect(self._jump)
        rows = 0
        for p in pages:
            top = QTreeWidgetItem([f"Strana {p['strana']} – {p['semafor']}", "", "", "; ".join([p["proc"], *p["poznamky"]])])
            top.setForeground(0, QColor(COLORS[p["semafor"]]))
            top.setData(0, Qt.ItemDataRole.UserRole, (p["strana"] - 1, None))
            self.tree.addTopLevelItem(top)
            for c in sorted(p["kontrola"], key=lambda c: not c["cislo"]):       # čísla nahoře
                if rows >= MAX_ROWS:
                    break
                it = QTreeWidgetItem([c["text"], "", c["jinak"], ", ".join(c["proc"]) + (" (číslo)" if c["cislo"] else "")])
                it.setData(0, Qt.ItemDataRole.UserRole, (p["strana"] - 1, c["rect"]))
                it.setIcon(1, QIcon(self._crop(p["strana"] - 1, c["rect"])))
                top.addChild(it)
                rows += 1
            if hidden := len(p["kontrola"]) - top.childCount():
                more = QTreeWidgetItem([f"… a {plural(hidden, 'další', 'další', 'dalších')} ke kontrole", "", "", "projdeš je v kontrole"])
                more.setData(0, Qt.ItemDataRole.UserRole, (p["strana"] - 1, None))
                top.addChild(more)
            top.setExpanded(p["semafor"] != "zelená")
        for col, width in enumerate((230, 230, 110)):
            self.tree.setColumnWidth(col, width)
        lay.addWidget(self.tree, 1)
        foot = QLabel("Klik na řádek ukáže místo v dokumentu. Nahoře jsou čísla – ta kontroluj nejdřív. Co program neoznačil, "
                      "může být i tak špatně. <b>Potvrdit a opravit</b> čtení jde v kontrole: tlačítko vlevo dole otevře text "
                      "vedle originálu, nejistá místa projdeš jedno po druhém a výsledek uložíš do Wordu a Excelu.")
        foot.setWordWrap(True)
        lay.addWidget(foot)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        out = rep.get("vystupy", {})
        self.review_btn = box.addButton("Zkontrolovat a převést do Wordu a Excelu…", QDialogButtonBox.ButtonRole.ActionRole)
        self.review_btn.clicked.connect(self.review)
        self.review_btn.setDefault(True)
        self.copy_btn = None
        if out.get("pdf"):
            self.copy_btn = box.addButton("Otevřít kopii s textem", QDialogButtonBox.ButtonRole.ActionRole)
            self.copy_btn.clicked.connect(self.open_copy)
        if out.get("pdf") or out.get("txt") or out.get("csv"):
            target = out.get("pdf") or out.get("txt") or os.path.dirname(out["csv"][0])
            box.addButton("Ukázat soubory ve složce", QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(lambda: reveal(target))
        box.button(QDialogButtonBox.StandardButton.Close).setText("Zavřít")
        box.rejected.connect(self.close)
        lay.addWidget(box)
        self._show_saved()

    # ---- co se uložilo ----
    def outputs(self) -> list[tuple[str, str]]:
        out = self.rep.get("vystupy", {})
        files = [(k, out[k]) for k in ("pdf", "txt") if out.get(k)]
        files += [("csv", p) for p in out.get("csv") or []]
        return files

    def _show_saved(self, note: str = "") -> None:
        files = self.outputs()
        if not files:
            self.saved.setText("<b>Nic se neuložilo</b> (v dialogu nebyl zvolen žádný výstup). Originál je beze změny.")
            return
        folder = os.path.dirname(files[0][1])
        rows = "".join(f"<br>&nbsp;&nbsp;• <b>{escape(os.path.basename(p))}</b> – {OUT_NAMES[k]}" for k, p in files)
        self.saved.setText(f"<b>Uloženo</b> vedle originálu do složky {escape(folder)}:{rows}"
                           + (f"<br><span style='color:{COLORS['zelená']}'><b>{escape(note)}</b></span>" if note else "")
                           + "<br>Originál je beze změny.")

    def open_copy(self):
        """Kopii s textem otevře v nové záložce – a řekne to, protože kopie vypadá stejně jako sken (0.8.0: „neotevře se nic“)."""
        path = self.rep.get("vystupy", {}).get("pdf")
        tab = self.win.open_path(path) if path else None
        if tab is None:
            self._show_saved("Kopii se nepodařilo otevřít.")
            return
        self.tab = tab                                             # řádky teď ukazují místa v kopii (text v ní jde označit)
        name = os.path.basename(path)
        self._show_saved(f"✔ Kopie „{name}“ je otevřená v nové záložce hlavního okna – vypadá stejně jako sken, "
                         "ale text v ní jde označit, hledat a kopírovat.")
        if self.copy_btn is not None:
            self.copy_btn.setText("Kopie je otevřená ✔")
            self.copy_btn.setEnabled(False)
        self.win.statusBar().showMessage(f"Otevřena kopie s textem: {name}", 10000)

    # ---- kontrola a převod ----
    def review(self):
        """Otevře pracovní kopii převodu: s OCR-boy nad týmž čtením hned, jinak spustí převod dokumentu."""
        from . import convert_ui
        import shiboken6
        if self.review_win is not None and shiboken6.isValid(self.review_win):
            convert_ui.show_window(self.review_win)
            return
        model = self.rep.get("vystupy", {}).get("model")
        if model and os.path.exists(model):
            src = self.rep.get("soubor") or ""
            base = os.path.splitext(self.tab.path)[0] if self.tab.path else os.path.join(os.path.dirname(model), "dokument")
            keep, self.keep = self.keep, ""                        # složku s modelem teď drží pracovní kopie
            try:
                from . import job as jobs
                self.review_win = convert_ui.open_window(self.win, model, base, self.rep.get("prevod"),
                                                         (lambda: jobs.remove_work(keep, self.win)) if keep else None,
                                                         self.password)
            except Exception as e:
                from . import dialogs
                dialogs.error(self, "Kontrola a převod", f"Pracovní kopii se nepodařilo otevřít.\n\n{e}\n\nSoubor: {src}")
                return
            self.close()
            return
        tab = self._live_tab()                                     # bez modelu (četlo vestavěné OCR): běžný převod
        win = tab.win if tab else self.win
        if tab:
            win.tabs.setCurrentWidget(tab)
        self.close()
        convert_ui.start(win)

    def _live_tab(self):
        """Záložka přečteného dokumentu: mezitím mohla přejít do jiného okna, nebo ji uživatel zavřel (pak None)."""
        from . import windows
        return next((t for t in windows.tabs(self.win) if t.vdoc is self.tab.vdoc), None)

    def closeEvent(self, e):
        if self.keep:                                              # model nikdo nepoužil: uklidit
            from . import job as jobs
            jobs.remove_work(self.keep, self.win)
            self.keep = ""
        super().closeEvent(e)

    # ---- místa ke kontrole ----
    def _crop(self, page: int, rect) -> QPixmap:
        try:
            r = pymupdf.Rect(rect) + (-14, -4, 14, 4)
            pix = self.tab.vdoc.load(page).get_pixmap(clip=r, dpi=110, alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            return QPixmap.fromImage(img).scaled(220, 30, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        except Exception:
            return QPixmap()

    def _jump(self, item, _col=0):
        page, rect = item.data(0, Qt.ItemDataRole.UserRole)
        tab = self._live_tab()
        if tab is None:
            return
        tab.win.tabs.setCurrentWidget(tab)
        if tab.win is not self.win:                                # nad svým oknem je tenhle dialog vidět, jiné se musí ukázat
            tab.win.raise_()
        if rect:
            shown = pymupdf.Rect(rect)                             # místa hlásí OCR na zobrazené straně
            tab.view.show_rect(page, (shown * tab.vdoc.load(page).derotation_matrix).normalize())
        else:
            tab.view.goto(page)
