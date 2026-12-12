"""Sada Boy: sourozenecké nástroje ve společné složce a jejich popis `nastroj.json` (rozhodnutí 2a, 2026-12-11).

    Boy\\
      PDFboy\\      PDFboy.exe, PDFboy-cli.exe, nastroj.json
      OCRboy\\      OCRboy.exe, OCRboy-cli.exe, nastroj.json   (text ze skenu a fotky; od 0.7.0)
      PicsViewer\\  PicsViewer.exe                             (prohlížení obrázků)
      PaintBoy\\    PaintBoy.exe                               (úprava snímku)

Nic se neinstaluje a nic se nezapisuje do registru: nástroj je „v sadě“, když leží ve vedlejší složce. Hledá se
ve složce nad PDF-boy a o patro výš (Průzkumník při „Extrahovat vše“ zabalí každý zip do složky navíc). Nástroj se
pozná podle `nastroj.json` (tvar zavedl OCR-boy 0.7.0: id, nazev, verze, okno, cli, smlouva, slovesa), nástroj bez něj
podle jména spustitelného souboru (`KNOWN`). Popis formátu pro ostatní sešny: `docs/SADA_BOY.md`.
Modul nepotřebuje Qt a při startu okna se nenačítá."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field

from .. import APP_NAME, __version__, paths

FORMAT = 1                       # verze formátu nastroj.json (nepovinný klíč „sada“); vyšší se nečte
OWN_ID = "pdf-boy"
PDF_EXT = [".pdf"]
IMAGE_EXT = [".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"]
HINTS = ("boy", "ocr", "pics", "paint", "pdf")      # o patro níž se dívá jen do složek s takovým jménem
MAX_DIRS = 300                   # strop prohledaných složek (Stažené soubory mívají stovky podsložek)
CACHE_S = 5.0

# Nástroje sady, které ještě nemají nastroj.json (stav 2026-12-11): poznají se podle spustitelného souboru.
KNOWN = {
    "ocr-boy": {"nazev": "OCR-boy", "okno": "OCRboy", "cli": "OCRboy-cli", "osa": "dobry",
                "popis": "Text ze skenu a fotky; Word a Excel", "prijima": PDF_EXT + IMAGE_EXT},
    "picsviewer": {"nazev": "PicsViewer", "okno": "PicsViewer", "cli": "", "osa": "rychly",
                   "popis": "Prohlížení obrázků a dokumentů, převody formátů", "prijima": PDF_EXT + IMAGE_EXT},
    "paint-boy": {"nazev": "Paint-Boy", "okno": "PaintBoy", "cli": "", "osa": "rychly",
                  "popis": "Úprava snímku: šipka, rámeček, bublina", "prijima": IMAGE_EXT},
}


@dataclass
class Action:
    """Sloveso nástroje: co umí udělat se souborem a jak ho zavolat."""
    id: str
    title: str                                   # popis slovesa („Přečíst text do Wordu a Excelu“)
    exts: list = field(default_factory=list)     # přípony, pro které dává smysl (prázdné = všechny z „prijima“)
    args: list = field(default_factory=lambda: ["{soubor}"])
    gui: bool = True                             # běží v okně nástroje; False = příkazová řádka (bez okna)
    min_files: int = 1


@dataclass
class Tool:
    id: str
    name: str
    folder: str
    gui: str = ""                                # úplná cesta k oknu nástroje („“ = nemá)
    cli: str = ""                                # úplná cesta k příkazové řádce („“ = nemá)
    version: str = ""
    about: str = ""
    axis: str = ""                               # rychly | dobry (Ondřej 2026-12-10: zvlášť rychlé a zvlášť přesné nástroje)
    accepts: list = field(default_factory=list)
    actions: list = field(default_factory=list)
    contract: int = 0                            # verze smlouvy modelu, kterou nástroj dává (OCR-boy: 1)
    manifest: bool = False                       # popsán souborem nastroj.json (jinak poznán podle jména exe)
    problem: str = ""                            # proč nejde použít (novější formát, chybí exe)

    def takes(self, path: str) -> bool:
        return os.path.splitext(path)[1].lower() in self.accepts

    def action(self, action_id: str) -> Action | None:
        return next((a for a in self.actions if a.id == action_id), None)

    def label(self, action: Action) -> str:
        """Text položky v nabídce „Otevřít v…“: jméno nástroje a co udělá."""
        return f"{self.name} – {action.title[0].lower() + action.title[1:]}" if action.title else self.name


def exe_name(base: str) -> str:
    """Jméno spustitelného souboru na tomto systému (Windows .exe; jinde bez přípony – vývoj a testy)."""
    if not base:
        return ""
    return base if os.name != "nt" or base.lower().endswith((".exe", ".cmd", ".bat")) else base + ".exe"


def _exe_in(folder: str, base: str) -> str:
    """Cesta ke spustitelnému souboru ve složce, nebo „“. Ve Windows se jména nerozlišují podle velikosti písmen."""
    if not base:
        return ""
    bare = base[:-4] if base.lower().endswith(".exe") else base   # popis psaný pro Windows, vývoj a testy jinde
    for cand in dict.fromkeys((exe_name(base), base, bare)):
        path = os.path.join(folder, cand)
        if os.path.isfile(path):
            return path
    return ""


# ---------- vlastní popis ----------
def own_manifest() -> dict:
    """Popis PDF-boy pro ostatní nástroje sady, ve tvaru, který zavedl OCR-boy 0.7.0. Zapisuje ho sestavení (build.py)
    do složky aplikace jako nastroj.json; jediný zdroj je tato funkce (verze z balíku)."""
    docs = PDF_EXT + [".xps", ".epub", ".cbz"] + IMAGE_EXT
    return {
        "sada": FORMAT, "id": OWN_ID, "nazev": APP_NAME, "verze": __version__, "osa": "rychly",
        "popis": "Rychlé stránkové operace s PDF – sloučit, vyměnit, vložit, otočit, vytáhnout – a čtení",
        "okno": "PDFboy.exe", "cli": "PDFboy-cli.exe",           # vydává se jen sestavení pro Windows
        "cte_smlouvu": 1,                                         # model OCR-boy (docs/SYNC_OCR.md)
        "slovesa": [
            {"id": "otevrit", "popis": "Otevřít a prohlížet", "pripony": docs, "okno": True, "argumenty": ["{soubor}"]},
            {"id": "sloucit", "popis": "Sloučit do jednoho PDF", "pripony": PDF_EXT + IMAGE_EXT, "okno": True, "min": 2,
             "argumenty": ["--sloucit", "{soubory}"]},
            {"id": "ocr", "popis": "Prohledávatelná kopie skenu bez okna", "pripony": PDF_EXT,
             "argumenty": ["ocr", "{soubor}"]},
        ],
    }


def write_own_manifest(folder: str) -> str:
    path = os.path.join(folder, "nastroj.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(own_manifest(), f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


# ---------- čtení popisu sourozence ----------
def _clean_exts(items) -> list:
    out = []
    for e in items if isinstance(items, list) else []:
        if isinstance(e, str) and e.strip():
            e = e.strip().lower()
            out.append(e if e.startswith(".") else "." + e)
    return list(dict.fromkeys(out))


def read_manifest(folder: str) -> Tool | None:
    """nastroj.json ve složce → Tool; poškozený nebo cizí soubor → None (složka se zkusí poznat podle exe).
    Neznámé klíče se přeskakují (nástroj je smí přidávat)."""
    path = os.path.join(folder, "nastroj.json")
    try:
        if os.path.getsize(path) > 256 * 1024:
            return None
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not d["id"].strip():
        return None
    tool = Tool(d["id"].strip().lower(), str(d.get("nazev") or d["id"]), folder, version=str(d.get("verze") or ""),
                about=str(d.get("popis") or ""), axis=str(d.get("osa") or ""), manifest=True)
    try:
        fmt = int(d.get("sada", FORMAT))
        tool.contract = int(d.get("smlouva") or 0)
    except (TypeError, ValueError):
        fmt = 0
    if fmt != FORMAT:
        tool.problem = (f"popis nástroje má formát {d.get('sada')!r}, tento PDF-boy umí {FORMAT} – "
                        + ("aktualizuj PDF-boy" if fmt > FORMAT else "aktualizuj nástroj"))
        return tool
    tool.gui = _exe_in(folder, str(d.get("okno") or ""))
    tool.cli = _exe_in(folder, str(d.get("cli") or ""))
    for a in d.get("slovesa") if isinstance(d.get("slovesa"), list) else []:
        if not isinstance(a, dict) or not isinstance(a.get("id"), str):
            continue
        raw = a.get("argumenty")
        args = [x for x in raw if isinstance(x, str)] if isinstance(raw, list) else []
        try:
            need = max(1, int(a.get("min", 1)))
        except (TypeError, ValueError):
            need = 1
        tool.actions.append(Action(a["id"], str(a.get("popis") or a["id"]), _clean_exts(a.get("pripony")),
                                   args or ["{soubor}"], bool(a.get("okno")), need))
    tool.accepts = _clean_exts(d.get("prijima")) or list(dict.fromkeys(e for a in tool.actions for e in a.exts))
    if tool.gui and not any(a.gui for a in tool.actions):
        tool.actions.append(Action("otevrit", "Otevřít", list(tool.accepts)))
    if not tool.gui and not tool.cli:
        tool.problem = "ve složce nástroje chybí spustitelný soubor uvedený v nastroj.json"
    return tool


def _known_in(folder: str) -> Tool | None:
    for tid, k in KNOWN.items():
        gui, cli = _exe_in(folder, k["okno"]), _exe_in(folder, k["cli"])
        if gui or cli:
            tool = Tool(tid, k["nazev"], folder, gui, cli, about=k["popis"], axis=k["osa"], accepts=list(k["prijima"]))
            if gui:
                tool.actions.append(Action("otevrit", k["popis"], list(k["prijima"])))
            return tool
    return None


def identify(folder: str) -> Tool | None:
    """Je ve složce nástroj sady? Nejdřív nastroj.json, pak známá jména spustitelných souborů."""
    return read_manifest(folder) or _known_in(folder)


# ---------- hledání ----------
def roots() -> list[str]:
    """Složky, ve kterých se hledají sourozenci. PDFBOY_SADA (testy, vlastní umístění) má přednost a je pak jediná."""
    env = os.environ.get("PDFBOY_SADA")
    if env is not None:
        return [env] if env and os.path.isdir(env) else []
    app = os.path.abspath(paths.app_dir())
    parent = os.path.dirname(app)
    out = [parent]
    grand = os.path.dirname(parent)
    if grand and grand != parent:
        out.append(grand)
    return [r for r in dict.fromkeys(out) if os.path.isdir(r)]


def _subdirs(folder: str) -> list[str]:
    try:
        with os.scandir(folder) as it:
            return sorted(e.path for e in it if e.is_dir(follow_symlinks=True) and not e.name.startswith("."))
    except OSError:
        return []


def scan(root_dirs: list[str] | None = None) -> list[Tool]:
    """Sourozenci (bez PDF-boy samotného), každý nástroj jednou – bližší složka a novější popis mají přednost."""
    own = os.path.normcase(os.path.abspath(paths.app_dir()))
    found: dict[str, Tool] = {}
    seen = 0
    for root in roots() if root_dirs is None else root_dirs:
        hinted = lambda path: any(h in os.path.basename(path).lower() for h in HINTS)   # noqa: E731
        for sub in sorted(_subdirs(root), key=lambda path: (not hinted(path), path)):    # složky se jménem nástroje dřív
            if seen >= MAX_DIRS:
                break
            seen += 1
            if os.path.normcase(os.path.abspath(sub)) == own:
                continue
            tool = identify(sub)
            if tool is None and any(h in os.path.basename(sub).lower() for h in HINTS):
                for deep in _subdirs(sub)[:20]:                    # „Extrahovat vše“: Boy\OCRboy-win64\OCRboy\…
                    if os.path.normcase(os.path.abspath(deep)) == own:
                        continue
                    tool = identify(deep)
                    if tool is not None:
                        break
            if tool is None or tool.id == OWN_ID:
                continue
            old = found.get(tool.id)
            if old is None or (old.problem and not tool.problem) or (tool.manifest and not old.manifest and not tool.problem):
                found[tool.id] = tool
    order = {tid: k for k, tid in enumerate(KNOWN)}
    return sorted(found.values(), key=lambda t: (order.get(t.id, 99), t.name.lower()))


_cache: tuple[float, tuple, list] | None = None


def tools(refresh: bool = False) -> list[Tool]:
    """Sourozenci s krátkou mezipamětí (nabídka se otevírá často, disk se neprohledává pokaždé)."""
    global _cache
    key = (os.environ.get("PDFBOY_SADA"), paths.app_dir())
    now = time.monotonic()
    if refresh or _cache is None or _cache[1] != key or now - _cache[0] > CACHE_S:
        _cache = (now, key, scan())
    return list(_cache[2])


def find(tool_id: str, refresh: bool = False) -> Tool | None:
    return next((t for t in tools(refresh) if t.id == tool_id and not t.problem), None)


def suite_folder() -> str:
    """Kam rozbalit další nástroj, aby ho PDF-boy našel (pro nápovědu v okně)."""
    r = roots()
    return r[0] if r else os.path.dirname(os.path.abspath(paths.app_dir()))


def offers(path: str | None, count: int = 1) -> list[tuple[Tool, Action]]:
    """Co jde se souborem udělat v oknech jiných nástrojů sady: [(nástroj, sloveso)] pro nabídku „Otevřít v…“.
    Slovesa bez okna (příkazová řádka) do nabídky nepatří – nedala by najevo, že něco běží ani kdy skončila."""
    ext = os.path.splitext(path)[1].lower() if path else ""
    out = []
    for tool in tools():
        if tool.problem or not tool.gui:
            continue
        for a in tool.actions:
            exts = a.exts or tool.accepts
            if not a.gui or count < a.min_files or (ext and exts and ext not in exts):
                continue
            out.append((tool, a))
    return out


# ---------- spuštění ----------
def command(tool: Tool, action: Action, files: list[str], output: str = "") -> list[str]:
    """Příkaz pro sloveso: {soubor} = první soubor, {soubory} = všechny, {vystup} = kam má nástroj zapsat výsledek."""
    exe = tool.gui if action.gui else tool.cli
    if not exe:
        raise OSError(f"{tool.name}: chybí spustitelný soubor")
    argv = [exe]
    for a in action.args:
        if a == "{soubory}":
            argv += files
        elif a == "{soubor}":
            argv += files[:1]
        elif a == "{vystup}":
            argv.append(output)
        else:
            argv.append(a)
    return argv


def launch(tool: Tool, action: Action, files: list[str]) -> list[str]:
    """Spustí sourozence odděleně od PDF-boy (jeho zavření druhý nástroj neukončí). Vrací použitý příkaz."""
    argv = command(tool, action, [os.path.abspath(f) for f in files])
    kw: dict = {"cwd": tool.folder, "close_fds": True, "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200                 # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(argv, **kw)
    return argv


def describe() -> dict:
    """Stav sady pro `PDFboy-cli sada` a pro O aplikaci: kde se hledá a co se našlo."""
    return {"hleda_se_v": roots(), "nastroje": [
        {"id": t.id, "nazev": t.name, "verze": t.version, "slozka": t.folder, "okno": t.gui, "cli": t.cli, "popis": t.about,
         "nastroj_json": t.manifest, "slovesa": [a.id for a in t.actions], "smlouva": t.contract, "potiz": t.problem}
        for t in tools(refresh=True)]}


def report() -> str:
    """Kde PDF-boy sourozence hledá a co našel – lidsky, pro `PDFboy-cli sada` a pro hlášení v okně."""
    info = describe()
    lines = ["Nástroje sady Boy (OCR-boy, PicsViewer, Paint-Boy) se neinstalují: stačí je rozbalit do společné složky "
             "vedle PDF-boy.", "", f"Společná složka: {suite_folder()}"]
    if len(info["hleda_se_v"]) > 1:
        lines.append("Hledá se i v: " + "; ".join(info["hleda_se_v"][1:]))
    lines.append("")
    if not info["nastroje"]:
        lines.append("Nalezeno: nic.")
    for t in info["nastroje"]:
        how = "nastroj.json" if t["nastroj_json"] else "podle jména programu"
        state = f"NEJDE POUŽÍT – {t['potiz']}" if t["potiz"] else "v pořádku"
        lines.append(f"• {t['nazev']} {t['verze']}".rstrip() + f" ({how}): {state}\n   {t['slozka']}")
    return "\n".join(lines)


if __name__ == "__main__":                                            # python -m pdfboy.core.suite → vlastní nastroj.json
    json.dump(own_manifest(), sys.stdout, ensure_ascii=False, indent=1)
