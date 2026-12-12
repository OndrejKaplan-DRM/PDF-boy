"""OCR v okně: kdy funkci nabídnout, spuštění v odděleném procesu a výsledek se semaforem a místy ke kontrole.
Samotné rozpoznávání (a Pillow) se do okna nenačítá – běží jako „PDFboy-cli ocr … --json“ na pozadí,
takže okno zůstává živé a start aplikace se nezpomaluje."""
from __future__ import annotations

import json
import os
import shutil
import signal
import sys
import tempfile

import pymupdf
import time

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .. import paths
from ..core import docinfo, safeio
from . import dialogs

COLORS = {"zelená": "#2e7d32", "žlutá": "#b58900", "červená": "#c62828"}
MEANING = {"zelená": "spolehlivé ke čtení a hledání; čísla ověřte namátkou",
           "žlutá": "zkontrolujte označená místa, hlavně čísla",
           "červená": "na rozpoznaný text nespoléhejte; důležité údaje opište z obrazu"}
MAX_ROWS = 400


def scan_pages(tab) -> list[int]:
    """Strany, na kterých je co rozpoznávat (sken bez textu, nebo text s vloženým obrázkem). Počítá se jednou na verzi dokumentu."""
    key = (tab.vdoc.rev, tab.vdoc.page_count)
    if getattr(tab, "_ocr_scan", (None,))[0] != key:
        kinds = [docinfo.page_kind(tab.vdoc.load(i)) for i in range(tab.vdoc.page_count)]
        tab._ocr_scan = (key, [i for i, k in enumerate(kinds) if k == "sken"], [i for i, k in enumerate(kinds) if k == "smíšená"])
    return tab._ocr_scan[1]


def data_dir() -> str | None:
    for cand in (os.environ.get("PDFBOY_TESSDATA"), os.path.join(paths.app_dir(), "ocr", "tessdata")):
        if cand and os.path.isdir(cand) and any(f.endswith(".traineddata") for f in os.listdir(cand)):
            return cand
    return None


def reader(win) -> tuple[str, object]:
    """Kdo bude číst → („ocrboy“, nástroj OCR-boy) | („vlastni“, None) | („“, None), když není ani jedno.
    OCR-boy se hledá ve společné složce sady nebo podle nastavení `ocr.ocrboy_path`; `ocr.engine` volbu vynutí."""
    from ..core import ocrboy
    want = win.cfg.get("ocr.engine")
    tool = None if want == "vlastni" else ocrboy.locate(win.cfg.get("ocr.ocrboy_path"))
    if tool is not None:
        return "ocrboy", tool
    if want == "ocrboy":
        return "", None
    return ("vlastni", None) if data_dir() else ("", None)


def missing_text(win) -> str:
    """Věta pro chvíli, kdy není čím číst: kam rozbalit OCR-boy."""
    from ..core import suite
    first = ("V nastavení je zvoleno číst jen přes OCR-boy, a ten vedle PDF-boy není." if win.cfg.get("ocr.engine") == "ocrboy"
             else "Vedle PDF-boy není OCR-boy a chybí i nouzové vestavěné OCR.")
    return (first + f"\n\nOCR-boy rozbal (OCRboy-win64.zip) do společné složky sady:\n{suite.suite_folder()}\n\n"
            "Leží-li jinde, zadej cestu v Nastavení → „Cesta k OCR-boy“.")


def worker_command(args: list[str]) -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):
        return os.path.join(paths.app_dir(), "PDFboy-cli.exe" if os.name == "nt" else "PDFboy-cli"), args
    return sys.executable, [os.path.join(paths.app_dir(), "spustit.py"), "--cli", *args]


class HintBar(QFrame):
    """Nemodální pruh u lišty hledání (klasický vzhled dole nad ní, moderní nahoře pod ní): nabídka OCR a průběh rozpoznávání. Nikdy nevyskakuje sám od sebe –
    ukáže se, až když uživatel udělá něco, co na skenu nemůže fungovat (hledání, výběr textu, export textu)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("ocrbar")
        self.setStyleSheet("#ocrbar { background: #fff8c4; border-top: 1px solid #b9a94a; } #ocrbar QLabel { color: #222; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 6, 3)
        self.label = QLabel()
        self.action = QPushButton("Rozpoznat text (OCR)…")
        self.action.clicked.connect(self._act)
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedWidth(24)
        self.close_btn.setToolTip("Zavřít (u tohoto dokumentu už nenabízet)")
        self.close_btn.clicked.connect(self._dismiss)
        lay.addWidget(self.label, 1)
        lay.addWidget(self.action)
        lay.addWidget(self.close_btn)
        self.mode = "hint"
        self.text, self.t0 = "", 0.0
        self.clock = QTimer(self)                                  # běžící čas: je vidět, že se pracuje
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self._tick)
        self.hide()

    def set_top(self):
        """Pruh je nahoře pod lištou hledání (moderní vzhled): dělicí linka patří dolů."""
        self.setStyleSheet("#ocrbar { background: #fff8c4; border-bottom: 1px solid #b9a94a; } #ocrbar QLabel { color: #222; }")

    def offer(self, text: str, replace: bool = False):
        self.mode = "hint"
        self.clock.stop()
        self.replace = replace
        self.label.setText(text)
        self.label.setWordWrap(True)
        self.action.setText("Rozpoznat znovu (OCR)…" if replace else "Rozpoznat text (OCR)…")
        self.show()

    def progress(self, text: str):
        if self.mode != "job" or not self.isVisible():
            self.t0 = time.monotonic()
            self.clock.start()
        self.mode = "job"
        self.text = text
        self._tick()
        self.action.setText("Zrušit")
        self.show()

    def _tick(self):
        if self.mode != "job":
            self.clock.stop()
            return
        self.label.setText(f"{self.text}   ⏱ {int(time.monotonic() - self.t0)} s")

    def hideEvent(self, e):
        self.clock.stop()
        super().hideEvent(e)

    def _act(self):
        if self.mode == "job":
            cancel(self.win)
        else:
            self.hide()
            start(self.win, replace=getattr(self, "replace", False))

    def _dismiss(self):
        tab = self.win.tab()
        if self.mode == "hint" and tab:
            tab._ocr_dismissed = True
        self.hide()


def bad_layer_pages(tab, limit: int = 40) -> list[int]:
    """Strany skenu, jejichž textová vrstva (od skeneru nebo cizího programu) je rozbitá (D-039). Prvních `limit` stran,
    jednou na verzi dokumentu."""
    key = (tab.vdoc.rev, tab.vdoc.page_count)
    if getattr(tab, "_ocr_bad", (None,))[0] != key:
        bad = []
        for i in range(min(tab.vdoc.page_count, limit)):
            page = tab.vdoc.load(i)
            q = docinfo.layer_quality(page)
            app = docinfo.scanner_layer(page)
            if (q is not None and q >= docinfo.BAD_LAYER) or app:
                bad.append(i)
                tab._ocr_app = app or getattr(tab, "_ocr_app", None)
        tab._ocr_bad = (key, bad)
    return tab._ocr_bad[1]


def hint(win, why: str) -> bool:
    """Nabídne OCR, pokud má dokument strany bez textu, nebo sken s rozbitou textovou vrstvou.
    why: find | text | select (sken bez textu i rozbitá vrstva) | open | copy (jen rozbitá vrstva). Vrací, zda se nabídka ukázala."""
    tab = win.tab()
    if not tab or getattr(win, "ocr_job", None) or getattr(tab, "_ocr_dismissed", False) or not reader(win)[0]:
        return False
    n = len(scan_pages(tab)) if why in ("find", "text", "select") else 0
    if not n:
        bad = bad_layer_pages(tab)
        if not bad:
            return False
        total = tab.vdoc.page_count
        where = "tohoto skenu" if len(bad) == total else f"{len(bad)} z {total} stran skenu"
        app = getattr(tab, "_ocr_app", None)
        if app:
            win.ocr_bar.offer(f"Text {where} rozpoznala aplikace {app} a bývá nespolehlivý, hlavně čísla – "
                              "kopírování a hledání může dát jiné hodnoty, než jsou na obrázku.", replace=True)
        else:
            win.ocr_bar.offer(f"Text {where} je rozbitý (sken byl nakřivo nebo zvlněný a program, který ho četl, se spletl) – "
                              "kopírování a hledání dává nesmysly.", replace=True)
        return True
    total = tab.vdoc.page_count
    whole = n == total
    what = "Celý dokument je sken bez textu" if whole else f"{n} z {total} stran je sken bez textu"
    tail = {"find": "hledání v něm nic nenajde" if whole else "hledání na nich nic nenajde",
            "text": "text z něj nejde vytáhnout" if whole else "text z nich nejde vytáhnout",
            "select": "text v něm nejde označit ani kopírovat" if whole else "text na nich nejde označit ani kopírovat"}[why]
    win.ocr_bar.offer(f"{what} – {tail}.")
    return True


def tab_changed(win):
    if not getattr(win, "ocr_job", None):
        win.ocr_bar.hide()


def start(win, options: dict | None = None, replace: bool = False):
    tab = win.tab()
    if not tab:
        return
    if getattr(win, "ocr_job", None):
        dialogs.info(win, "OCR", "Rozpoznávání už běží. Počkejte, až skončí, nebo ho zrušte v pruhu dole.")
        return
    who, boy = reader(win)
    if not who:
        dialogs.error(win, "OCR", missing_text(win))
        return
    scans = scan_pages(tab)
    mixed = tab._ocr_scan[2]
    bad = bad_layer_pages(tab) if replace else []
    if not scans and not mixed and not bad:
        dialogs.info(win, "OCR", "Dokument už text má a nejsou v něm obrázky – není co rozpoznávat.\n\n"
                                  "Jak dobře by OCR četlo právě tento typ dokumentu, zjistíte příkazem „Vyzkoušet OCR na tomto dokumentu“.")
        return
    cur = tab.view.current
    scope = [("all", f"všechny strany bez textu ({len(scans)})" + (f" a obrázky na {len(mixed)} stranách s textem" if mixed else ""))]
    if replace:
        scope = [("all", f"strany s rozbitým textem ({len(bad)}{'+' if tab.vdoc.page_count > 40 else ''}) a strany bez textu ({len(scans)})")]
    if cur in scans or cur in mixed:
        scope.append(("page", f"jen aktuální strana ({cur + 1})"))
    if who == "ocrboy":                                           # čte sourozenec ze sady (rozhodnutí 1a): rychlý profil, plný volbou
        way = {"key": "profile", "label": "Způsob", "kind": "choice", "default": "rychly",
               "choices": [("rychly", "rychle (výchozí)"), ("plny", "důkladně – asi 1,7× déle; vyplatí se u nekvalitních skenů")]}   # měření: docs/OCR.md
        ver = f" {boy.version}" if boy.version else ""
        lead = f"Čte OCR-boy{ver} ze sady Boy (dva nezávislé motory; kde se neshodnou, označí místo ke kontrole).\n"
    else:
        way = {"key": "careful", "label": "Způsob", "kind": "bool", "default": True,
               "text": "kontrolní čtení – trvá asi dvakrát déle, ale označí místa, kde si program není jistý"}
        lead = ("OCR-boy vedle PDF-boy není: čte se nouzově vestavěným OCR (u fotek a slabých skenů znatelně méně přesné).\n"
                if win.cfg.get("ocr.engine") != "vlastni" else "")
    ans = options or dialogs.ask(win, "Rozpoznat text ve skenu (OCR)", [
        {"key": "scope", "label": "Rozsah", "kind": "choice", "default": "all", "choices": scope},
        {"key": "pdf", "label": "Výstupy", "kind": "bool", "default": True, "text": "prohledávatelná kopie PDF (obraz stránek se nemění)"},
        {"key": "txt", "label": "", "kind": "bool", "default": False, "text": "text do souboru .txt"},
        {"key": "csv", "label": "", "kind": "bool", "default": False, "text": "tabulky do souborů .csv (pro Excel)"},
        way],
        lead + ("Rozbitý text skenu se v kopii nahradí novým rozpoznáním; obraz stránek zůstane stejný.\n" if replace else "") +
        "Originál zůstane beze změny; výstupy se uloží vedle něj. Rozpoznávání běží na pozadí a jde zrušit.\n"
        "Čísla, data a jména po OCR vždy zkontrolujte podle obrazu – program ukáže, kde hlavně.", ok_text="Rozpoznat")
    if ans is None:
        return
    vdoc = tab.vdoc
    # Pracovní složka běhu: sem si pracovní proces i OCR-boy dávají dočasné soubory (kopie stran bez hesla, obrazy
    # stran, model). Maže ji okno, až proces skončí – i když skončil zrušením nebo pádem a sám uklidit nestihl.
    tmp = tempfile.mkdtemp(prefix="pdfboy-ocr-")
    built = not (tab.path and vdoc.is_identity() and not vdoc.dirty)
    if built:                                                      # rozdělaný dokument: rozpoznat aktuální stav
        src = os.path.join(tmp, "dokument.pdf")
        vdoc.build().save(src)
    else:
        src = tab.path
    folder = os.path.dirname(tab.path) if tab.path else win.cfg.state.get("last_dir", os.path.expanduser("~"))
    base = os.path.join(folder, os.path.splitext(os.path.basename(tab.path))[0] if tab.path else "sloučeno")
    args = ["ocr", src, "--json"]
    args += ["--pdf", safeio.copy_name(base + ".pdf", "ocr")] if ans.get("pdf", True) else ["--bez-pdf"]
    if ans.get("txt"):
        args += ["--text", base + " (ocr).txt"]
    if ans.get("csv"):
        args += ["--tabulky", base + " (ocr) tabulky"]
    args += ["--motor", who]
    if who == "ocrboy":
        args += ["--profil", ans.get("profile") or "rychly"]
    elif not ans.get("careful", True):
        args.append("--rychle")
    if replace:
        args.append("--nahradit")
    if ans.get("scope") == "page":
        args += ["--strany", str(cur + 1)]
    proc = QProcess(win)
    env = QProcessEnvironment.systemEnvironment()
    if vdoc.main and vdoc.main.password and not built:
        env.insert("PDFBOY_HESLO", vdoc.main.password)
    if who == "ocrboy":
        env.insert("PDFBOY_OCRBOY", boy.cli)                       # tentýž OCR-boy, který okno našlo (i cesta z nastavení)
    for key in ("TMPDIR", "TEMP", "TMP"):                          # dočasné soubory potomků do pracovní složky běhu
        env.insert(key, tmp)
    env.insert("PDFBOY_OCR_SKUPINA", "1")                          # mimo Windows: vlastní skupina procesů, ať jde zrušit celá
    proc.setProcessEnvironment(env)
    win.ocr_job = {"proc": proc, "tab": tab, "tmp": tmp, "buf": b"", "report": None, "err": b""}
    proc.readyReadStandardOutput.connect(lambda: _read(win))
    proc.readyReadStandardError.connect(lambda: win.ocr_job and win.ocr_job.__setitem__("err", win.ocr_job["err"] + bytes(proc.readAllStandardError())))
    proc.finished.connect(lambda code, _status: _done(win, code))
    proc.errorOccurred.connect(lambda _e: proc.state() == QProcess.ProcessState.NotRunning and _done(win, -1))
    win.ocr_bar.progress("OCR: připravuji…")
    program, full = worker_command(args)
    proc.start(program, full)


def _read(win):
    job = getattr(win, "ocr_job", None)
    if not job:
        return
    job["buf"] += bytes(job["proc"].readAllStandardOutput())
    *lines, job["buf"] = job["buf"].split(b"\n")
    for raw in lines:
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            continue
        if msg.get("udalost") == "strana":
            job["done"] = msg["hotovo"]
            job.setdefault("graded", []).append(f"{msg['strana']}: {msg['semafor']}")
            win.ocr_bar.progress(f"OCR: hotovo {msg['hotovo']} z {msg['z']} stran (" + ", ".join(job["graded"][-3:]) + ")")
        elif msg.get("udalost") == "faze":
            win.ocr_bar.progress(phase_text("OCR", job, msg))
            live_event(job, msg)
        elif msg.get("udalost") == "konec":
            job["report"] = msg["zprava"]


def phase_text(what: str, job: dict, msg: dict) -> str:
    """Text pruhu pro krok práce: „OCR: strana 2 z 3 (v dokumentu 5) – kontrolní čtení…“."""
    if msg["text"] == "strana":
        job["page"] = (msg["poradi"], msg["z"], msg["strana"])
        job["phase"] = "začínám"
    elif msg["text"] == "slova":                                   # rámečky přečtených slov (čtecí rámeček v okně)
        job["words"] = msg.get("boxy", [])
        job["phase"] = f"přečteno slov: {len(job['words'])}, nejistých {sum(b[4] for b in job['words'])}"
    elif msg["text"] == "řádek":                                   # OCR-boy hlásí řádek po řádku, jak je čte
        job["phase"] = f"čtu řádek {msg.get('cislo', '')}".rstrip()
    else:
        job["phase"] = msg["text"]
    k, n, real = job.get("page", (0, 0, 0))
    where = f"strana {k} z {n}" + (f" (v dokumentu {real})" if real != k else "") if n else "připravuji"
    return f"{what}: {where} – {job.get('phase', '')}…"


def live_event(job: dict, msg: dict) -> None:
    """Čtecí rámeček v zobrazení dokumentu (ui/ocr_live.py): začátek strany a přečtená slova. Jen ukázka postupu:
    chyba v ní nesmí shodit čtení."""
    try:
        if msg["text"] == "strana":
            if job.get("live") is None:
                from .ocr_live import LiveRead
                job["live"] = LiveRead(job["tab"].view)
            job["live"].start_page(msg["strana"] - 1)
        elif msg["text"] == "řádek" and job.get("live") is not None:
            job["live"].add_line(msg.get("boxy", []))
        elif msg["text"] == "slova" and job.get("live") is not None:
            if msg.get("hotovo"):                                  # OCR-boy: řádky už byly vidět po jednom, zbývá dozvuk
                job["live"].words(msg.get("boxy", []), swept=True)
            else:
                job["live"].words(msg.get("boxy", []))
    except (KeyError, TypeError, AttributeError, RuntimeError):
        pass


def live_end(job: dict, cancelled: bool = False) -> None:
    live = job.get("live")
    if live is not None:
        live.stop() if cancelled else live.finish()


def kill_tree(proc: QProcess) -> None:
    """Ukončí pracovní proces i s potomky (PDFboy-cli → OCRboy-cli). Samotné `kill()` potomky nechává běžet: osiřelý
    OCR-boy by skončil až při nejbližším hlášení (zavřená roura) a do té doby by četl dál.
    Windows: `taskkill /T` musí doběhnout, dokud rodič žije (jinak strom nenajde) – proto synchronně, před `kill()`.
    Jinde: pracovní proces si při startu založí vlastní skupinu (`PDFBOY_OCR_SKUPINA`), ukončí se celá."""
    pid = int(proc.processId() or 0)
    if pid and os.name == "nt":
        QProcess.execute("taskkill", ["/PID", str(pid), "/T", "/F"])
    elif pid:
        try:
            if os.getpgid(pid) == pid:                             # jen když skupinu opravdu založil (jinak by to byla naše)
                os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    proc.kill()


def remove_work(folder: str, owner=None, tries: int = 6) -> None:
    """Smaže pracovní složku běhu. Ve Windows mohou soubory ještě chvíli držet končící procesy: zkouší se znovu
    (0,5 s, 1 s, 2 s, …), ať po zrušeném čtení nezůstane v dočasné složce kopie dokumentu."""
    shutil.rmtree(folder, ignore_errors=True)
    if os.path.isdir(folder) and tries > 0 and owner is not None:
        QTimer.singleShot(int(500 * 2 ** (6 - tries)), owner, lambda: remove_work(folder, owner, tries - 1))


def cancel(win):
    job = getattr(win, "ocr_job", None)
    if job:
        job["cancelled"] = True
        live_end(job, cancelled=True)
        kill_tree(job["proc"])


def _done(win, code: int):
    job = getattr(win, "ocr_job", None)
    if not job:
        return
    _read(win)
    win.ocr_job = None
    win.ocr_bar.hide()
    live_end(job, cancelled=bool(job.get("cancelled")) or code != 0)
    if job["tmp"]:
        remove_work(job["tmp"], win)
    if job.get("cancelled"):
        win.statusBar().showMessage("OCR zrušeno. Nic se neuložilo.", 6000)
        return
    rep = job["report"]
    if code != 0 or rep is None:
        err = job["err"].decode("utf-8", "replace").strip().splitlines()
        dialogs.error(win, "OCR", "Rozpoznávání se nepovedlo.\n\n" + "\n".join(err[-6:]))
        return
    win.ocr_last = rep
    if not rep["strany"]:
        dialogs.info(win, "OCR", "Na vybraných stranách nebylo co rozpoznat.")
        return
    win.ocr_result = ResultDialog(win, job["tab"], rep)
    win.ocr_result.show()


class ResultDialog(QDialog):
    """Výsledek: semafor po stranách a místa ke kontrole s výřezem obrazu. Dvojklik skočí na místo v dokumentu."""

    def __init__(self, win, tab, rep: dict):
        super().__init__(win)
        self.win, self.tab, self.rep = win, tab, rep
        self.setWindowTitle("Výsledek OCR")
        self.setModal(False)
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        pages = rep["strany"]
        cnt = {g: sum(1 for p in pages if p["semafor"] == g) for g in COLORS}
        from html import escape

        from .. import ocr_cli
        head = QLabel(f"Rozpoznáno stran: <b>{len(pages)}</b> – " + ", ".join(
            f"<span style='color:{COLORS[g]}'><b>{g} {cnt[g]}</b></span>" for g in COLORS if cnt[g]) +
            f" &nbsp;·&nbsp; četl: {escape(ocr_cli.reader(rep))}" +
            "<br>" + "<br>".join(f"<span style='color:{COLORS[g]}'>●</span> {g}: {MEANING[g]}" for g in COLORS if cnt[g]))
        head.setWordWrap(True)
        lay.addWidget(head)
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
            top.setExpanded(p["semafor"] != "zelená")
        for col, width in enumerate((230, 230, 110)):
            self.tree.setColumnWidth(col, width)
        lay.addWidget(self.tree, 1)
        foot = QLabel("Dvojklik na řádek ukáže místo v dokumentu. Nahoře jsou čísla – ta kontrolujte nejdřív. "
                      "Co program neoznačil, může být i tak špatně; u důležitých údajů se dívejte do obrazu.")
        foot.setWordWrap(True)
        lay.addWidget(foot)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        out = rep.get("vystupy", {})
        if out.get("pdf"):
            box.addButton("Otevřít kopii s textem", QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(lambda: win.open_path(out["pdf"]))
        if out.get("txt") or out.get("csv"):
            target = out.get("txt") or os.path.dirname(out["csv"][0])
            box.addButton("Ukázat soubory ve složce", QDialogButtonBox.ButtonRole.ActionRole).clicked.connect(lambda: _reveal(target))
        box.button(QDialogButtonBox.StandardButton.Close).setText("Zavřít")
        box.rejected.connect(self.close)
        lay.addWidget(box)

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
        idx = self.win.tabs.indexOf(self.tab)
        if idx < 0:
            return
        self.win.tabs.setCurrentIndex(idx)
        if rect:
            self.tab.view.show_rect(page, pymupdf.Rect(rect))
        else:
            self.tab.view.goto(page)


def _reveal(path: str):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path)))


def trial(win):
    """Vyzkouší OCR na dokumentu, který text má: stránky vykreslí jako sken, přečte a porovná s pravým textem."""
    tab = win.tab()
    if not tab or not tab.path:
        return
    if not data_dir():
        dialogs.error(win, "OCR", "Chybí jazyková data pro rozpoznávání (složka ocr\\tessdata vedle PDFboy.exe).")
        return
    dlg = QDialog(win)
    dlg.setWindowTitle("Zkouška OCR na tomto dokumentu")
    dlg.resize(680, 300)
    lay = QVBoxLayout(dlg)
    lay.addWidget(QLabel("Strany, které text mají, se vykreslí jako sken ve 200 DPI, přečtou a porovnají s pravým textem. "
                         "Dokument se nikam neposílá."))
    out = QPlainTextEdit()
    out.setReadOnly(True)
    out.setPlainText("Počítám…")
    lay.addWidget(out, 1)
    proc = QProcess(dlg)
    env = QProcessEnvironment.systemEnvironment()
    if tab.vdoc.main and tab.vdoc.main.password:
        env.insert("PDFBOY_HESLO", tab.vdoc.main.password)
    proc.setProcessEnvironment(env)
    proc.finished.connect(lambda *_a: out.setPlainText(bytes(proc.readAllStandardOutput()).decode("utf-8", "replace").strip() or
                                                       bytes(proc.readAllStandardError()).decode("utf-8", "replace").strip()))
    dlg.finished.connect(lambda _r: proc.kill())
    program, full = worker_command(["ocr-zkouska", tab.path])
    proc.start(program, full)
    win.ocr_trial = dlg
    dlg.show()
