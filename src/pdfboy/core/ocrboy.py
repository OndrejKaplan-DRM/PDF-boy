"""OCR přes sourozenecký nástroj OCR-boy (rozhodnutí 1a, 2026-12-11; smlouva: OCR `docs/SMLOUVA.md`, naše strana
`docs/SYNC_OCR.md`).

PDF-boy sám nerozpoznává: pustí `OCRboy-cli prevod SOUBOR --proces MODEL.json --profil rychly` jako proces, čte jeho
průběh (řádky JSON na stdout) a z `MODEL.json` vezme oddíl `pdf` (slova s rámečky v bodech stránky). Tento modul:
  1. najde OCR-boy (proměnná PDFBOY_OCRBOY, jinak vedlejší složka sady – core/suite.py),
  2. řídí proces (průběh, hlídání zaseknutí, úklid pracovní složky, chyba čitelnou větou),
  3. ověří verzi smlouvy; OCR-boy 0.6.x bez smlouvy čte po stránkách ze souborů `strana_N.json`.
Bez Qt, Pillow, numpy a OpenCV – jen standardní knihovna, takže OCR přes OCR-boy nepotřebuje nic z vlastního OCR."""
from __future__ import annotations

import json
import mmap
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

from . import suite

CONTRACT = 1                     # hlavní verze smlouvy, kterou tento PDF-boy umí
LEGACY_SCHEMA = 1                # OCR-boy 0.6.x: model bez „smlouva“, schema 1, rámečky v bodech upravené stránky
PROFILES = {"rychly": "rychlý", "plny": "plný"}
STALL_S = float(os.environ.get("PDFBOY_OCRBOY_STALL", "300"))     # tak dlouho smí OCR-boy mlčet (start motorů, obří strana)
OFF = ("", "0", "ne", "no", "off", "vlastni")
PDF_KEY = re.compile(rb'(?<!\\)"pdf"\s*:\s*\{')                  # klíč v JSON (uvozovky uvnitř textu jsou vždy se zpětným lomítkem)
CONTRACT_KEY = re.compile(rb'(?<!\\)"smlouva"\s*:\s*("[^"]*"|[0-9.]+)\s*,\s*$')


class OcrBoyError(RuntimeError):
    """OCR-boy nejde použít nebo selhal; text je věta pro uživatele."""


# ---------- hledání ----------
def _at(path: str) -> suite.Tool | None:
    """Cesta k OCRboy-cli nebo ke složce OCR-boy → nástroj; neplatná cesta → None."""
    path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if os.path.isdir(path):
        tool = suite.identify(path)
        return tool if tool and tool.id == "ocr-boy" and tool.cli and not tool.problem else None
    if os.path.isfile(path):
        tool = suite.identify(os.path.dirname(path))
        if tool and tool.id == "ocr-boy" and not tool.problem and tool.cli and os.path.samefile(tool.cli, path):
            return tool                                           # i s verzí a smlouvou z nastroj.json
        return suite.Tool("ocr-boy", "OCR-boy", os.path.dirname(path), cli=path)
    return None


def locate(custom: str = "") -> suite.Tool | None:
    """OCR-boy s příkazovou řádkou, nebo None. Pořadí: proměnná PDFBOY_OCRBOY (testy, pracovní proces okna; prázdná
    nebo „ne“ hledání vypne a čte se vestavěným OCR), cesta z nastavení (`custom`), vedlejší složka sady."""
    env = os.environ.get("PDFBOY_OCRBOY")
    if env is not None:
        return None if env.strip().lower() in OFF else _at(env)
    if custom.strip():
        tool = _at(custom)
        if tool is not None:
            return tool
    tool = suite.find("ocr-boy")
    return tool if tool and tool.cli else None


def status(tool: suite.Tool | None = None, timeout: float = 20.0) -> dict:
    """`OCRboy-cli stav` → {"verze", "tesseract", …}; nedostupný nebo rozbitý OCR-boy → {"chyba": věta}."""
    tool = tool or locate()
    if tool is None:
        return {"chyba": "OCR-boy vedle PDF-boy není"}
    try:
        out = subprocess.run([tool.cli, "stav"], capture_output=True, timeout=timeout, **_quiet())
        data = json.loads(out.stdout.decode("utf-8", "replace"))
        return dict(data, cesta=tool.cli) if isinstance(data, dict) else {"chyba": "OCR-boy vrátil nečitelný stav"}
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return {"chyba": f"OCR-boy nejde spustit: {e}", "cesta": tool.cli}


def _quiet() -> dict:
    """Ve Windows bez okna konzole (PDFboy-cli běží z okna bez konzole; konzolový potomek by si jinak otevřel vlastní)."""
    return {"creationflags": 0x08000000, "stdin": subprocess.DEVNULL} if os.name == "nt" else {"stdin": subprocess.DEVNULL}


# ---------- smlouva ----------
def check_contract(value) -> int:
    """Hlavní verze smlouvy z hodnoty pole „smlouva“ (1, "1", "1.2"). Jiná než naše je srozumitelná chyba, ne pád."""
    try:
        major = int(str(value).strip().strip('"').split(".")[0])
    except ValueError:
        major = -1
    if major != CONTRACT:
        raise OcrBoyError(f"OCR-boy mluví smlouvou {value!r}, tento PDF-boy umí smlouvu {CONTRACT}. "
                          + ("Aktualizuj PDF-boy." if major > CONTRACT else "Aktualizuj OCR-boy."))
    return major


def read_contract(model_path: str) -> tuple[int, dict | None]:
    """Z MODEL.json jen to, co PDF-boy čte: (verze smlouvy, oddíl „pdf“) nebo (0, None) u modelu bez smlouvy.
    Oddíl „pdf“ leží na konci souboru a je malý; zbytek (model pro okno OCR-boy se znaky a jejich rámečky) bývá
    desetkrát větší, proto se nenačítá celý – najde se klíč a přečte se jen konec. Když to nejde, čte se soubor celý."""
    size = os.path.getsize(model_path)
    if size == 0:
        raise OcrBoyError("OCR-boy zapsal prázdný model dokumentu.")
    try:
        with open(model_path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            last = None
            for last in PDF_KEY.finditer(mm):
                pass
            if last is not None:
                before = bytes(mm[max(0, last.start() - 200):last.start()])
                tail = bytes(mm[last.end() - 1:]).decode("utf-8")
                pdf, _end = json.JSONDecoder().raw_decode(tail)
                m = CONTRACT_KEY.search(before)
                if m and isinstance(pdf, dict) and "strany" in pdf:
                    return check_contract(m.group(1).decode("utf-8")), pdf
    except (ValueError, OSError):
        pass
    with open(model_path, encoding="utf-8") as f:
        doc = json.load(f)
    if "smlouva" in doc:
        ver = check_contract(doc["smlouva"])
        if not isinstance(doc.get("pdf"), dict):
            raise OcrBoyError("Model OCR-boy uvádí smlouvu, ale chybí v něm oddíl „pdf“.")
        return ver, doc["pdf"]
    if doc.get("schema") != LEGACY_SCHEMA:
        raise OcrBoyError(f"Model OCR-boy má neznámé schéma {doc.get('schema')!r} a neuvádí verzi smlouvy. Aktualizuj PDF-boy.")
    return 0, None


def page_spec(pages: list[int]) -> str:
    """Čísla stran od nuly → „1-3,7“ pro --strany (rozsahy, ať je příkaz krátký i u tisíců stran). Pořadí zůstává."""
    out, i = [], 0
    while i < len(pages):
        j = i
        while j + 1 < len(pages) and pages[j + 1] == pages[j] + 1:
            j += 1
        out.append(f"{pages[i] + 1}-{pages[j] + 1}" if j > i else str(pages[i] + 1))
        i = j + 1
    return ",".join(out)


# ---------- proces ----------
class Run:
    """Jeden běh OCR-boy nad souborem. Použití:

        with Run(cli, "sken.pdf", pages=[0, 1]) as run:
            for ev in run:            # události OCR-boy (dict s klíčem „krok“)
                ...
        run.contract                  # 1 = smlouva (stránky v run.pdf["strany"]); 0 = OCR-boy 0.6.x
        run.pdf                       # oddíl „pdf“ z MODEL.json (smlouva 1), jinak None

    U OCR-boy 0.6.x nese událost „strana_hotova“ navíc ev["page"] (stránka modelu ze `strana_N.json`).
    Chyba OCR-boy, zaseknutí nebo neznámá smlouva → OcrBoyError. Pracovní složku (model, obrazy stran) uklidí vždy."""

    def __init__(self, cli: str, src: str, pages: list[int] | None = None, profile: str = "rychly", stall_s: float | None = None):
        if profile not in PROFILES:
            raise OcrBoyError(f"Neznámý profil OCR-boy: {profile}")
        self.cli, self.src, self.pages, self.profile = cli, src, pages, profile
        self.stall_s = STALL_S if stall_s is None else stall_s
        self.work = tempfile.mkdtemp(prefix="pdfboy-ocrboy-")
        self.model = os.path.join(self.work, "model.json")
        self.proc: subprocess.Popen | None = None
        self.contract: int | None = None
        self.pdf: dict | None = None
        self.seconds = 0.0
        self.engines: dict = {}
        self._modern: bool | None = None          # OCR-boy se smlouvou (stránky až z MODEL.json), pozná se u první strany
        self._q: queue.Queue = queue.Queue()

    def __enter__(self):
        argv = [self.cli, "prevod", self.src, "--proces", self.model, "--profil", self.profile]
        if self.pages is not None:
            argv += ["--strany", page_spec(self.pages)]
        self._err = open(os.path.join(self.work, "stderr.txt"), "wb")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        try:
            self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=self._err, env=env, **_quiet())
        except OSError as e:
            self._cleanup()
            raise OcrBoyError(f"OCR-boy nejde spustit ({self.cli}): {e}") from e
        self.t0 = time.perf_counter()
        threading.Thread(target=self._pump, daemon=True).start()
        return self

    def _pump(self):
        try:
            for raw in self.proc.stdout:
                self._q.put(raw)
        except (OSError, ValueError):
            pass                                                  # roura zavřená při ukončení
        finally:
            self._q.put(None)

    def __iter__(self):
        while True:
            try:
                raw = self._q.get(timeout=self.stall_s)
            except queue.Empty:
                self.kill()
                raise OcrBoyError(f"OCR-boy se {int(self.stall_s)} s neozval – ukončen.") from None
            if raw is None:
                break
            try:
                ev = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                continue                                          # cizí řádek (varování knihovny) průběh neruší
            if not isinstance(ev, dict) or "krok" not in ev:
                continue
            if ev["krok"] == "chyba":
                self.kill()
                raise OcrBoyError("OCR-boy: " + str(ev.get("zprava") or "neznámá chyba"))
            if ev["krok"] == "strana_hotova":
                self._page_done(ev)
            yield ev
        code = self.proc.wait()
        self.seconds = round(time.perf_counter() - self.t0, 1)
        if code != 0:
            raise OcrBoyError(f"OCR-boy skončil chybou (kód {code}). {self._stderr_tail()}".strip())
        if not os.path.isfile(self.model):
            raise OcrBoyError("OCR-boy doběhl, ale nezapsal model dokumentu. " + self._stderr_tail())
        self.contract, self.pdf = read_contract(self.model)
        if self.contract == 0 and self._modern:
            raise OcrBoyError("OCR-boy nezapsal do modelu smlouvu (oddíl „pdf“).")

    def _page_done(self, ev: dict) -> None:
        """Po každé straně smaže její obrazy (OCR-boy je ukládá pro své okno; PNG upravené strany má i 20 MB a PDF-boy
        je nepotřebuje). U OCR-boy 0.6.x, který smlouvu neumí, přiloží k události model strany ze `strana_N.json`."""
        k = ev.get("strana")
        path = ev.get("model")
        if self._modern is not True and isinstance(path, str) and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
                page = (doc.get("pages") or [None])[0]
                self.engines = doc.get("engines") or self.engines
                if self._modern is None:                          # 0.7.0+ zapisuje do prep kroky geometrie pro smlouvu
                    self._modern = isinstance(page, dict) and "geom" in (page.get("prep") or {})
                if not self._modern and page is not None:
                    if doc.get("schema") != LEGACY_SCHEMA:
                        raise OcrBoyError(f"Model OCR-boy má neznámé schéma {doc.get('schema')!r}. Aktualizuj PDF-boy.")
                    ev["page"] = page
            except (OSError, ValueError):
                pass
        for name in (f"strana_{k}.png", f"strana_{k}.json", f"puvodni_{k}.jpg", f"nahled_{k}.jpg", f"mapa_{k}.png"):
            try:
                os.remove(os.path.join(self.work, name))
            except OSError:
                pass

    def _stderr_tail(self, lines: int = 4) -> str:
        try:
            self._err.flush()
            with open(os.path.join(self.work, "stderr.txt"), encoding="utf-8", errors="replace") as f:
                tail = [ln.strip() for ln in f.read().splitlines() if ln.strip()][-lines:]
            return " | ".join(tail)[:600]
        except OSError:
            return ""

    def kill(self) -> None:
        """Ukončí OCR-boy i s jeho potomky (zavaděč jednosouborového sestavení, dávka ve zkouškách)."""
        if self.proc is None or self.proc.poll() is not None:
            return
        if os.name == "nt":
            try:                                                   # strom procesů: samotné kill() potomky nechává běžet
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True, timeout=15, **_quiet())
            except (OSError, subprocess.TimeoutExpired):
                pass
        try:
            self.proc.kill()
            self.proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def _cleanup(self) -> None:
        try:
            self._err.close()
        except (OSError, AttributeError):
            pass
        if os.environ.get("PDFBOY_OCRBOY_KEEP"):                  # ladění: pracovní složku nechat
            return
        for wait in (0.0, 0.2, 0.5, 1.0, 2.0):                     # Windows: končící proces ještě chvíli drží soubory
            time.sleep(wait)
            shutil.rmtree(self.work, ignore_errors=True)
            if not os.path.isdir(self.work):
                break

    def __exit__(self, *_exc):
        self.kill()
        if self.proc is not None and self.proc.stdout is not None:
            try:
                self.proc.stdout.close()
            except OSError:
                pass
        self._cleanup()
        return False
