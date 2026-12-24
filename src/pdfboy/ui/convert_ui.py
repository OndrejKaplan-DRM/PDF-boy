"""Převod do Wordu a Excelu z okna (D-041): spustí `PDFboy-cli prevod --json` jako proces (OCR, Pillow, numpy ani OpenCV
se do okna nenačtou), průběh ukazuje pruh OCR, výsledek je souhrn s kontrolami. Výstupy se uloží vedle originálu."""
from __future__ import annotations

import json
import os
import tempfile
import time

from PySide6.QtCore import QProcess, QProcessEnvironment, QUrl
from PySide6.QtGui import QDesktopServices

from ..core import safeio
from . import dialogs, ocr_ui

open_hook = None                   # testy: místo spuštění Wordu/Excelu zavolat tohle (cesta)


def open_file(path: str) -> bool:
    """Otevře výstup aplikací, kterou má systém pro jeho příponu (Word, Excel, LibreOffice). Síť se nepoužívá."""
    if open_hook is not None:
        return open_hook(path)
    if os.environ.get("PDFBOY_NO_OPEN"):
        return False
    return QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path)))


def windows(win) -> list:
    """Otevřená okna pracovních kopií. Zavřené okno se samo smaže (WA_DeleteOnClose) a jeho objekt v Pythonu pak
    nejde ani zeptat, jestli je vidět (0.8.0: druhý převod po zavření prvního okna skončil výjimkou a nic neotevřel)."""
    import shiboken6
    alive = [w for w in getattr(win, "convert_windows", []) if shiboken6.isValid(w)]
    win.convert_windows = alive
    return alive


def close_all(win) -> bool:
    """Hlavní okno končí: zavřít pracovní kopie (neuložené úpravy se zeptají samy). False = uživatel zavření zrušil."""
    for w in list(windows(win)):
        if not w.close():
            return False
    win.convert_windows = []
    return True


def _key(tab) -> str:
    return os.path.normcase(os.path.abspath(tab.path)) if tab.path else f"bez-jmena-{id(tab)}"


def ask_same(win, tab, again: str | None = None, title: str = "Převést do Wordu a Excelu") -> bool:
    """Má tento dokument už otevřenou pracovní kopii? Pak se zeptá: ukázat ji, nebo číst znovu do dalšího okna.
    Vrací True, když se má pokračovat novým čtením (i když žádná kopie otevřená není)."""
    same = [w for w in windows(win) if getattr(w, "source_key", None) == _key(tab)]
    if not same:
        return True
    edited = any(w.doc.isModified() for w in same)                 # neztratit otevřenou kopii z očí
    again = again or (dialogs.ask(win, title, [
        {"key": "again", "label": "Co teď", "kind": "choice", "default": "show",
         "choices": [("show", "ukázat otevřenou pracovní kopii" + (" (má neuložené úpravy)" if edited else "")),
                     ("new", "přečíst a převést znovu do dalšího okna (otevřená kopie zůstane)")]}],
        "Tento dokument už má otevřenou pracovní kopii.", ok_text="Pokračovat") or {}).get("again")
    if again == "show":
        show_window(same[-1])
    return again == "new"


def start(win, options: dict | None = None):
    tab = win.tab()
    if not tab:
        return
    if getattr(win, "ocr_job", None):
        dialogs.info(win, "Převod do Wordu a Excelu", "Na pozadí už běží rozpoznávání nebo převod. Počkejte, až skončí.")
        return
    if not ask_same(win, tab, (options or {}).get("again")):
        return
    cur = tab.view.current
    who, boy = ocr_ui.reader(win)                                  # kdo přečte skeny a fotky (rozhodnutí 1a: OCR-boy, je-li vedle)
    scans = bool(ocr_ui.scan_pages(tab) or tab._ocr_scan[2] or ocr_ui.bad_layer_pages(tab))
    fields = [
        {"key": "scope", "label": "Rozsah", "kind": "choice", "default": "all",
         "choices": [("all", f"celý dokument ({tab.vdoc.page_count} str.)"), ("page", f"jen aktuální strana ({cur + 1})")]},
        {"key": "window", "label": "Výsledek", "kind": "bool", "default": True,
         "text": "otevřít pracovní kopii: originál a výsledek vedle sebe, kontrola nejistých míst, pak Uložit Word / Excel"},
        {"key": "docx", "label": "Bez okna uložit", "kind": "bool", "default": True, "text": "Word (.docx): odstavce, nadpisy, tabulky, razítka jako obrázky"},
        {"key": "xlsx", "label": "", "kind": "bool", "default": True, "text": "Excel (.xlsx): tabulky, čísla jako čísla"}]
    if scans and who == "ocrboy":
        fields.append({"key": "profile", "label": "Čtení skenů", "kind": "choice", "default": "rychly",
                       "choices": [("rychly", "rychle (výchozí)"), ("plny", "důkladně – asi 1,7× déle; vyplatí se u nekvalitních skenů")]})
    reads = ("" if not scans else
             f"Skeny a fotky čte OCR-boy{' ' + boy.version if boy.version else ''} ze sady Boy.\n" if who == "ocrboy" else
             "Skeny a fotky se čtou nouzově vestavěným OCR (OCR-boy vedle PDF-boy není; u fotek je znatelně méně přesné).\n"
             if who == "vlastni" else "Skeny a fotky nebude čím přečíst (chybí OCR-boy i vestavěné OCR): převede se jen text.\n")
    ans = options or dialogs.ask(win, "Převést do Wordu a Excelu", fields,
        "Výsledek je upravitelný text, ne kopie vzhledu: žádná textová pole, řádky se spojí do odstavců.\n" + reads +
        "Co si program nebyl jistý, je žlutě a v pracovní kopii to jde projít, potvrdit nebo opravit;\n"
        "součty a součiny v tabulkách přepočítá a nesedící označí. Originál zůstane beze změny.", ok_text="Převést")
    window = bool(ans and ans.get("window", True))
    if ans is None or not (window or ans.get("docx", True) or ans.get("xlsx", True)):
        return
    vdoc = tab.vdoc
    tmp = tempfile.mkdtemp(prefix="pdfboy-prevod-")                # model pro okno, případně rozdělaný dokument
    if tab.path and vdoc.is_identity() and not vdoc.dirty and not ocr_ui.is_image(tab):
        src = tab.path
    else:                                                          # rozdělaný dokument nebo obrázek: převést aktuální stav
        src = os.path.join(tmp, "dokument.pdf")
        vdoc.build().save(src)
    folder = os.path.dirname(tab.path) if tab.path else win.cfg.state.get("last_dir", os.path.expanduser("~"))
    base = os.path.join(folder, os.path.splitext(os.path.basename(tab.path))[0] if tab.path else "dokument")
    args = ["prevod", src, "--json"]
    if window:                                                     # ukládá až okno (Uložit Word / Excel)
        args += ["--model", os.path.join(tmp, "model.json"), "--bez-docx", "--bez-xlsx"]
    else:
        args += ["--docx", base + " (převod).docx"] if ans.get("docx", True) else ["--bez-docx"]
        args += ["--xlsx", base + " (převod).xlsx"] if ans.get("xlsx", True) else ["--bez-xlsx"]
    if ans.get("scope") == "page":
        args += ["--strany", str(cur + 1)]
    if who:
        args += ["--motor", who]
    if who == "ocrboy":
        args += ["--profil", ans.get("profile") or "rychly"]
    proc = QProcess(win)
    env = QProcessEnvironment.systemEnvironment()
    work = os.path.join(tmp, "prace")                              # dočasné soubory pracovního procesu a OCR-boy: po běhu pryč
    os.makedirs(work, exist_ok=True)
    for key in ("TMPDIR", "TEMP", "TMP"):
        env.insert(key, work)
    if who == "ocrboy":
        env.insert("PDFBOY_OCRBOY", boy.cli)                       # tentýž OCR-boy, který okno našlo (i cesta z nastavení)
    env.insert("PDFBOY_OCR_SKUPINA", "1")                          # mimo Windows: „Zrušit“ ukončí i OCR-boy
    if vdoc.main and vdoc.main.password and src == tab.path:      # zamčený originál: heslo pracovnímu procesu (ne do argumentů)
        env.insert("PDFBOY_HESLO", vdoc.main.password)
    proc.setProcessEnvironment(env)
    win.ocr_job = {"proc": proc, "tab": tab, "tmp": tmp, "buf": b"", "report": None, "err": b"", "kind": "prevod", "base": base,
                   "key": _key(tab), "password": vdoc.main.password if vdoc.main and src == tab.path else "", "work": work,
                   "t0": time.monotonic()}
    proc.readyReadStandardOutput.connect(lambda: _read(win))
    proc.readyReadStandardError.connect(lambda: win.ocr_job and win.ocr_job.__setitem__("err", win.ocr_job["err"] + bytes(proc.readAllStandardError())))
    proc.finished.connect(lambda code, _status: _done(win, code))
    proc.errorOccurred.connect(lambda _e: proc.state() == QProcess.ProcessState.NotRunning and _done(win, -1))
    win.ocr_bar.progress("Převod do Wordu a Excelu: připravuji…")
    program, full = ocr_ui.worker_command(args)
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
            how = "text z PDF" if msg.get("zdroj") == "text" else "OCR"
            job["eta"] = ocr_ui.eta_text(job, msg["hotovo"], msg["z"])
            win.ocr_bar.progress(f"Převod: hotovo {msg['hotovo']} z {msg['z']} stran ({how})…" + job["eta"])
        elif msg.get("udalost") == "faze":
            win.ocr_bar.progress(ocr_ui.phase_text("Převod do Wordu a Excelu", job, msg))
            ocr_ui.live_event(job, msg)
        elif msg.get("udalost") == "konec":
            job["report"] = msg["zprava"]


def summary(rep: dict) -> str:
    out = [f"Stran: {rep['stran']}, odstavců: {rep['odstavcu']}, tabulek: {rep['tabulek']}, obrázků (razítka): {rep['obrazku']}."]
    if rep["nejistych_slov"] or rep["nejistych_bunek"]:
        out.append(f"Ke kontrole (žlutě): slov {rep['nejistych_slov']}, buněk tabulek {rep['nejistych_bunek']}.")
    if rep["kontroly"]:
        out.append("\nPřepočet tabulek nesedí – zkontrolujte čísla podle originálu:")
        out += [f"• {k}" for k in rep["kontroly"][:12]]
    other = [w for w in rep["varovani"] if "tabulka: řádek" not in w]
    if other:
        out.append("\nUpozornění:")
        out += [f"• {w}" for w in other[:12]]
    out.append("\nUloženo:")
    out += [f"• {v}" for v in rep["vystupy"].values()] or ["• nic (v dokumentu nebyla tabulka pro Excel)"]
    return "\n".join(out)


def _done(win, code: int):
    job = getattr(win, "ocr_job", None)
    if not job:
        return
    _read(win)
    win.ocr_job = None
    win.ocr_bar.hide()
    ocr_ui.live_end(job, cancelled=bool(job.get("cancelled")) or code != 0)

    def cleanup():                                                 # ve Windows drží končící procesy soubory ještě chvíli:
        if job["tmp"]:                                             # mazání se zkouší opakovaně (ocr_ui.remove_work)
            ocr_ui.remove_work(job["tmp"], win)
    if job.get("work"):                                            # co si pracovní proces a OCR-boy odložili
        ocr_ui.remove_work(job["work"], win)
    rep = job["report"]
    model_path = (rep or {}).get("vystupy", {}).get("model")
    if job.get("cancelled") or code != 0 or rep is None or not model_path:
        cleanup()
    if job.get("cancelled"):
        win.statusBar().showMessage("Převod zrušen. Nic se neuložilo.", 6000)
        return
    if code != 0 or rep is None:
        err = job["err"].decode("utf-8", "replace").strip().splitlines()
        dialogs.error(win, "Převod do Wordu a Excelu", "Převod se nepovedl.\n\n" + "\n".join(err[-6:]))
        return
    win.convert_last = rep
    if model_path:
        try:
            cw = open_window(win, model_path, job.get("base", "dokument"), rep, cleanup, job.get("password") or "")
        except Exception as e:                                     # ve slotu by výjimka zmizela beze stopy: říct to
            cleanup()
            dialogs.error(win, "Převod do Wordu a Excelu", f"Převod doběhl, ale okno pracovní kopie se nepodařilo otevřít.\n\n{e}")
            return
        cw.source_key = job.get("key")
        win.statusBar().showMessage("Převod hotový: otevřena pracovní kopie „" + os.path.basename(job.get("base", "dokument")) +
                                    "“. Uloží se až tlačítky Uložit Word / Uložit Excel.", 12000)
        return
    files = [p for k, p in rep.get("vystupy", {}).items() if k in ("docx", "xlsx") and os.path.exists(p)]
    opened = [p for p in files if win.cfg.get("convert.open") and open_file(p)]
    text = summary(rep)
    if opened:
        text += "\n\nOtevřeno ve " + " a ".join("Wordu" if p.endswith(".docx") else "Excelu" for p in opened) + \
            " (vypnout: Nastavení → Po převodu otevřít výsledek)."
    win.statusBar().showMessage("Převod hotový: " + ", ".join(os.path.basename(p) for p in files), 15000)
    dialogs.info(win, "Převod do Wordu a Excelu", text)


def open_window(win, model_path: str, base: str, rep: dict | None = None, cleanup=None, password: str = "",
                reading: dict | None = None):
    """Okno „Převod – pracovní kopie“ nad modelem z procesu převodu (D-042). `reading` je zpráva čtení skenu
    („Přečíst sken“, D-065): kdo četl, semafor stran a kopie PDF s textem, kterou okno umí uložit."""
    from ..core import conv_model
    from .convert_win import ConvertWindow
    with open(model_path, encoding="utf-8") as f:
        data = json.load(f)
    others = windows(win)
    cw = ConvertWindow(win, conv_model.from_dict(data), data.get("zdroj", ""), data.get("strany_zdroje", []), base, rep, cleanup,
                       password, reading)
    names = [w.windowTitle() for w in others]
    k = 2
    while cw.windowTitle() in names:                               # stejný dokument podruhé: „… – faktura (2)“
        cw.setWindowTitle(f"Převod – pracovní kopie – {os.path.basename(base)} ({k})[*]")
        k += 1
    win.convert_windows = others + [cw]
    if others:                                                     # další okno o kus vedle, ne přesně přes předchozí
        g = others[-1].geometry()
        cw.move(g.x() + 28, g.y() + 28)
    show_window(cw)
    return cw


def show_window(cw) -> None:
    """Okno pracovní kopie do popředí (i když bylo zmenšené na lištu)."""
    from PySide6.QtCore import Qt
    cw.setWindowState((cw.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
    cw.show()
    cw.raise_()
    cw.activateWindow()


def outputs_exist(rep: dict) -> bool:
    return all(os.path.exists(p) for p in rep.get("vystupy", {}).values())


__all__ = ["start", "summary", "safeio", "windows", "close_all", "show_window", "ask_same"]
