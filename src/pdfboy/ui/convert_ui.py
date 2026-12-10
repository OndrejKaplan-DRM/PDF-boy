"""Převod do Wordu a Excelu z okna (D-041): spustí `PDFboy-cli prevod --json` jako proces (OCR, Pillow, numpy ani OpenCV
se do okna nenačtou), průběh ukazuje pruh OCR, výsledek je souhrn s kontrolami. Výstupy se uloží vedle originálu."""
from __future__ import annotations

import json
import os
import shutil
import tempfile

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


def start(win, options: dict | None = None):
    tab = win.tab()
    if not tab:
        return
    if getattr(win, "ocr_job", None):
        dialogs.info(win, "Převod do Wordu a Excelu", "Na pozadí už běží rozpoznávání nebo převod. Počkejte, až skončí.")
        return
    cur = tab.view.current
    ans = options or dialogs.ask(win, "Převést do Wordu a Excelu", [
        {"key": "scope", "label": "Rozsah", "kind": "choice", "default": "all",
         "choices": [("all", f"celý dokument ({tab.vdoc.page_count} str.)"), ("page", f"jen aktuální strana ({cur + 1})")]},
        {"key": "window", "label": "Výsledek", "kind": "bool", "default": True,
         "text": "otevřít pracovní kopii: originál a výsledek vedle sebe, úpravy, pak Uložit Word / Excel"},
        {"key": "docx", "label": "Bez okna uložit", "kind": "bool", "default": True, "text": "Word (.docx): odstavce, nadpisy, tabulky, razítka jako obrázky"},
        {"key": "xlsx", "label": "", "kind": "bool", "default": True, "text": "Excel (.xlsx): tabulky, čísla jako čísla"}],
        "Výsledek je upravitelný text, ne kopie vzhledu: žádná textová pole, řádky se spojí do odstavců.\n"
        "Skeny a fotky se nejdřív rozpoznají (OCR). Co si program nebyl jistý, je ve Wordu i Excelu žlutě;\n"
        "součty a součiny v tabulkách přepočítá a nesedící označí. Originál zůstane beze změny.", ok_text="Převést")
    window = bool(ans and ans.get("window", True))
    if ans is None or not (window or ans.get("docx", True) or ans.get("xlsx", True)):
        return
    vdoc = tab.vdoc
    tmp = tempfile.mkdtemp(prefix="pdfboy-prevod-")                # model pro okno, případně rozdělaný dokument
    if tab.path and vdoc.is_identity() and not vdoc.dirty:
        src = tab.path
    else:                                                          # rozdělaný dokument: převést aktuální stav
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
    proc = QProcess(win)
    env = QProcessEnvironment.systemEnvironment()
    if vdoc.main and vdoc.main.password and tmp is None:
        env.insert("PDFBOY_HESLO", vdoc.main.password)
    proc.setProcessEnvironment(env)
    win.ocr_job = {"proc": proc, "tab": tab, "tmp": tmp, "buf": b"", "report": None, "err": b"", "kind": "prevod", "base": base}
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
            win.ocr_bar.progress(f"Převod: hotovo {msg['hotovo']} z {msg['z']} stran ({how})…")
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

    def cleanup():
        if job["tmp"]:
            shutil.rmtree(job["tmp"], ignore_errors=True)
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
        open_window(win, model_path, job.get("base", "dokument"), rep, cleanup)
        return
    files = [p for k, p in rep.get("vystupy", {}).items() if k in ("docx", "xlsx") and os.path.exists(p)]
    opened = [p for p in files if win.cfg.get("convert.open") and open_file(p)]
    text = summary(rep)
    if opened:
        text += "\n\nOtevřeno ve " + " a ".join("Wordu" if p.endswith(".docx") else "Excelu" for p in opened) + \
            " (vypnout: Nastavení → Po převodu otevřít výsledek)."
    win.statusBar().showMessage("Převod hotový: " + ", ".join(os.path.basename(p) for p in files), 15000)
    dialogs.info(win, "Převod do Wordu a Excelu", text)


def open_window(win, model_path: str, base: str, rep: dict | None = None, cleanup=None):
    """Okno „Převod – pracovní kopie“ nad modelem z procesu převodu (D-042)."""
    from ..core import conv_model
    from .convert_win import ConvertWindow
    with open(model_path, encoding="utf-8") as f:
        data = json.load(f)
    cw = ConvertWindow(win, conv_model.from_dict(data), data.get("zdroj", ""), data.get("strany_zdroje", []), base, rep, cleanup)
    win.convert_windows = [w for w in getattr(win, "convert_windows", []) if w.isVisible()] + [cw]
    cw.show()
    return cw


def outputs_exist(rep: dict) -> bool:
    return all(os.path.exists(p) for p in rep.get("vystupy", {}).values())


__all__ = ["start", "summary", "safeio"]
