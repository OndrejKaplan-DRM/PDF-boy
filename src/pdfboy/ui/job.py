"""Jeden životní cyklus pracovního procesu okna (U2): spuštění `PDFboy-cli … --json`, čtení hlášení, průběh ve žlutém
pruhu, čtecí rámeček, odhad času, zrušení i s potomky a úklid. OCR (ocr_ui) i převod (convert_ui) sem dávají jen své
argumenty, text průběhu po straně a co udělat na konci. Najednou běží nejvýš jeden běh: slovník `win.ocr_job`."""
from __future__ import annotations

import json
import os
import shutil
import signal
import sys
import time

from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer

from .. import paths
from . import dialogs


def worker_command(args: list[str]) -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):
        return os.path.join(paths.app_dir(), "PDFboy-cli.exe" if os.name == "nt" else "PDFboy-cli"), args
    return sys.executable, [os.path.join(paths.app_dir(), "spustit.py"), "--cli", *args]


def running(win) -> dict | None:
    return getattr(win, "ocr_job", None)


def free(win, title: str) -> bool:
    """Smí začít další čtení nebo převod? Najednou běží nejvýš jeden, i když má program víc oken: dvě čtení zaráz by si na 8 GB
    paměti překážela a trvala déle než po sobě. Když nesmí, řekne proč."""
    busy = next((w for w in win.shared.windows if running(w)), None)
    if busy is None:
        return True
    where = "" if busy is win else f" ve vedlejším okně („{running(busy)['tab'].vdoc.name}“)"
    dialogs.info(win, title, f"Na pozadí už běží čtení nebo převod{where}. Počkej, až skončí, nebo ho zruš ve žlutém pruhu.")
    return False


def run(win, args: list[str], *, what: str, page_text, done, work: str, boy=None, password: str = "", **data) -> dict:
    """Spustí pracovní proces a vrátí slovník běhu (`data` jsou údaje volajícího, dostane je zpátky v `done`).
    page_text(běh, hlášení) → text pruhu po dočtené straně; done(okno, běh, zpráva | None, chyba) se zavolá právě jednou,
    zpráva je None po zrušení i po chybě (rozliší je běh["cancelled"]). `work` je složka pro dočasné soubory potomků."""
    proc = QProcess(win)
    env = QProcessEnvironment.systemEnvironment()
    if password:                                                   # heslo jde prostředím, ne argumenty (ty jsou vidět v systému)
        env.insert("PDFBOY_HESLO", password)
    if boy is not None:
        env.insert("PDFBOY_OCRBOY", boy.cli)                       # tentýž OCR-boy, který okno našlo (i cesta z nastavení)
    for key in ("TMPDIR", "TEMP", "TMP"):                          # dočasné soubory potomků do pracovní složky běhu
        env.insert(key, work)
    env.insert("PDFBOY_OCR_SKUPINA", "1")                          # mimo Windows: vlastní skupina procesů, ať jde zrušit celá
    proc.setProcessEnvironment(env)
    job = {"proc": proc, "buf": b"", "err": b"", "report": None, "t0": time.monotonic(), "what": what,
           "page_text": page_text, "finish": done, "password": password, **data}
    win.ocr_job = job
    proc.readyReadStandardOutput.connect(lambda: _read(win, job))
    proc.readyReadStandardError.connect(lambda: _read_err(job))
    proc.finished.connect(lambda code, _status: _done(win, job, code))
    proc.errorOccurred.connect(lambda _e: proc.state() == QProcess.ProcessState.NotRunning and _done(win, job, -1))
    win.ocr_bar.progress(what + ": připravuji…")
    program, full = worker_command(args)
    proc.start(program, full)
    return job


def _read_err(job: dict) -> None:
    job["err"] += bytes(job["proc"].readAllStandardError())


def _read(win, job: dict) -> None:
    if running(win) is not job:
        return
    job["buf"] += bytes(job["proc"].readAllStandardOutput())
    *lines, job["buf"] = job["buf"].split(b"\n")
    for raw in lines:
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            continue
        if msg.get("udalost") == "strana":
            job["eta"] = eta_text(job, msg["hotovo"], msg["z"])
            win.ocr_bar.progress(job["page_text"](job, msg) + job["eta"])
        elif msg.get("udalost") == "faze":
            win.ocr_bar.progress(phase_text(job["what"], job, msg))
            live_event(job, msg)
        elif msg.get("udalost") == "konec":
            job["report"] = msg["zprava"]


def _done(win, job: dict, code: int) -> None:
    if running(win) is not job:                                    # po pádu přijde errorOccurred i finished: platí první
        return
    _read(win, job)
    _read_err(job)
    win.ocr_job = None
    win.ocr_bar.hide()
    failed = bool(job.get("cancelled")) or code != 0
    live_end(job, cancelled=failed)
    err = "\n".join(job["err"].decode("utf-8", "replace").strip().splitlines()[-6:])
    job["finish"](win, job, None if failed else job["report"], err)


def cancel(win) -> None:
    job = running(win)
    if job:
        job["cancelled"] = True
        live_end(job, cancelled=True)
        kill_tree(job["proc"])


def close(win) -> None:
    """Okno končí: ukončit běh i s potomky (OCR-boy) a uklidit hned, časovač už by nedoběhl. Ve Windows drží končící proces soubory
    ještě chvíli po ukončení, proto se to zkouší znovu, nejvýš dvě sekundy; jinak by v dočasné složce zůstala kopie dokumentu."""
    job = running(win)
    if not job:
        return
    job["cancelled"] = True
    kill_tree(job["proc"])
    job["proc"].waitForFinished(3000)
    end = time.monotonic() + 2
    for folder in filter(None, (job.get("tmp"), job.get("keep"))):
        remove_work(folder)
        while os.path.isdir(folder) and time.monotonic() < end:
            time.sleep(0.05)
            remove_work(folder)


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


# ---------- texty a ukázka průběhu ----------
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
    return f"{what}: {where} – {job.get('phase', '')}…" + job.get("eta", "")


def eta_text(job: dict, done: int, total: int) -> str:
    """Odhad zbývajícího času z dosavadního tempa po stranách: „ · zbývá asi 3 min“ (prázdné, dokud není z čeho)."""
    if not job.get("t0") or done <= 0 or done >= total:
        return ""
    left = (time.monotonic() - job["t0"]) / done * (total - done)
    return " · zbývá asi " + ("necelá minuta" if left < 55 else f"{round(left / 60) or 1} min")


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
    """Konec ukázky. Dokument mohl člověk mezitím zavřít a zobrazení už není: výsledek práce kvůli tomu nesmí zapadnout."""
    live = job.pop("live", None)
    try:
        if live is not None:
            live.stop() if cancelled else live.finish()
    except RuntimeError:
        pass
