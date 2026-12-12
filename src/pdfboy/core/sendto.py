"""Zástupci PDF-boy v nabídce Průzkumníka „Odeslat do“ (rozhodnutí 3a, 2026-12-11): bez instalace a bez registru.

Zástupce je soubor .lnk ve složce `%APPDATA%\\Microsoft\\Windows\\SendTo`. Přidává a odebírá je uživatel tlačítkem
v nastavení; PDF-boy sám od sebe do profilu nic nezapisuje. Soubor .lnk vyrábí Windows (WScript.Shell přes PowerShell
v odděleném procesu – žádné COM v procesu aplikace, hodnoty se předávají proměnnými prostředí, ne v textu příkazu).
PDF-boy pak ověří, že soubor vznikl a vede na tento program. Odebírají se jen zástupci s našimi jmény.

Modul nepotřebuje Qt a při startu okna se nenačítá."""
from __future__ import annotations

import os
import subprocess
import sys

from .. import paths

# jméno v nabídce „Odeslat do“, argumenty před vybranými soubory, popisek zástupce
ENTRIES = (
    ("PDF-boy – sloučit do jednoho PDF", ["--sloucit", "--seradit"], "Sloučí vybrané soubory (PDF, obrázky) do nového dokumentu"),
    ("PDF-boy – otevřít", [], "Otevře vybrané soubory v PDF-boy"),
)
TIMEOUT_S = 30


class SendToError(Exception):
    """Zástupce se nepodařilo vytvořit nebo odebrat; text je pro uživatele."""


def folder() -> str | None:
    """Složka „Odeslat do“ přihlášeného uživatele; None = tady není (jiný systém). PDFBOY_SENDTO ji nahradí (testy)."""
    env = os.environ.get("PDFBOY_SENDTO")
    if env is not None:
        return env if env and os.path.isdir(env) else None
    if os.name != "nt":
        return None
    path = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "SendTo")
    return path if os.path.isdir(path) else None


def target() -> tuple[str, list[str]]:
    """Program, na který zástupci vedou, a jeho pevné argumenty. Sestavená aplikace: PDFboy.exe ve složce aplikace;
    ze zdrojáku (vývoj, testy): interpret a spustit.py."""
    if getattr(sys, "frozen", False):
        return os.path.join(paths.app_dir(), "PDFboy.exe" if os.name == "nt" else "PDFboy"), []
    exe = sys.executable
    if os.name == "nt" and os.path.basename(exe).lower() == "python.exe":
        win = os.path.join(os.path.dirname(exe), "pythonw.exe")       # bez černého okna
        exe = win if os.path.isfile(win) else exe
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return exe, [os.path.join(root, "spustit.py")]


def link_path(name: str) -> str | None:
    f = folder()
    return os.path.join(f, name + ".lnk") if f else None


def _contains(data: bytes, text: str) -> bool:
    """Je v souboru .lnk tento text? Cesty jsou v něm v UTF-16 (někdy i v kódové stránce); velikost písmen nerozhoduje."""
    if not text:
        return True
    low = text.lower()
    for shift in (0, 1):                                              # řetězec může začínat na lichém bajtu
        if low in data[shift:].decode("utf-16-le", "ignore").lower():
            return True
    for enc in ("mbcs", "cp1250", "utf-8"):
        try:
            if low.encode(enc) in data.lower():
                return True
        except (LookupError, UnicodeError):
            continue
    return False


def points_here(path: str) -> bool:
    """Vede zástupce na tento PDF-boy (program i pevné argumenty)? Čte se soubor, nic se nespouští."""
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 20)
    except OSError:
        return False
    exe, fixed = target()
    return _contains(data, exe) and all(_contains(data, a) for a in fixed)


def state() -> dict:
    """Stav pro okno: {"slozka", "stav": nejde|nejsou|jsou|jinam|castecne, "polozky": [{jmeno, cesta, existuje, sem}]}."""
    f = folder()
    if not f:
        return {"slozka": "", "stav": "nejde", "polozky": []}
    items = []
    for name, _args, _tip in ENTRIES:
        path = os.path.join(f, name + ".lnk")
        there = os.path.isfile(path)
        items.append({"jmeno": name, "cesta": path, "existuje": there, "sem": there and points_here(path)})
    n, here = sum(i["existuje"] for i in items), sum(i["sem"] for i in items)
    st = "nejsou" if n == 0 else "jsou" if here == len(items) else "jinam" if here < n else "castecne"
    return {"slozka": f, "stav": st, "polozky": items}


# ---------- vytvoření a odebrání ----------
PS_SCRIPT = ("$ErrorActionPreference='Stop';"
             "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:PDFBOY_LNK);"
             "$s.TargetPath=$env:PDFBOY_LNK_CIL;$s.Arguments=$env:PDFBOY_LNK_ARG;"
             "$s.WorkingDirectory=$env:PDFBOY_LNK_SLOZKA;$s.Description=$env:PDFBOY_LNK_POPIS;"
             "if($env:PDFBOY_LNK_IKONA){$s.IconLocation=$env:PDFBOY_LNK_IKONA};$s.Save()")


def quote_args(args: list[str]) -> str:
    """Argumenty do jednoho řetězce zástupce (pravidla Windows: uvozovky kolem argumentu s mezerou)."""
    return subprocess.list2cmdline(args)


def _powershell() -> str:
    root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    path = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return path if os.path.isfile(path) else "powershell.exe"


def _make_link_windows(path: str, exe: str, args: str, workdir: str, tip: str, icon: str) -> None:
    env = dict(os.environ, PDFBOY_LNK=path, PDFBOY_LNK_CIL=exe, PDFBOY_LNK_ARG=args, PDFBOY_LNK_SLOZKA=workdir,
               PDFBOY_LNK_POPIS=tip, PDFBOY_LNK_IKONA=icon)
    try:
        r = subprocess.run([_powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", PS_SCRIPT],
                           env=env, capture_output=True, timeout=TIMEOUT_S, stdin=subprocess.DEVNULL,
                           creationflags=0x08000000)                  # CREATE_NO_WINDOW
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SendToError(f"Windows PowerShell se nepodařilo spustit ({e}).") from e
    if r.returncode != 0:
        why = (r.stderr or r.stdout or b"").decode("utf-8", "replace").strip().splitlines()
        raise SendToError("Windows zástupce nevytvořily" + (f": {why[0][:200]}" if why else "."))


def _make_link_stub(path: str, exe: str, args: str, workdir: str, tip: str, icon: str) -> None:
    """Mimo Windows (vývoj a testy se složkou z PDFBOY_SENDTO): soubor se stejnými údaji, který Windows nečtou."""
    with open(path, "wb") as f:
        f.write(b"PDFBOY-LNK-NAPODOBENINA\0" + "\0".join([exe, args, workdir, tip, icon]).encode("utf-16-le"))


def make_link(path: str, exe: str, args: str, workdir: str, tip: str, icon: str = "") -> None:
    (_make_link_windows if os.name == "nt" else _make_link_stub)(path, exe, args, workdir, tip, icon)


def install() -> list[str]:
    """Vytvoří (nebo přepíše) naše zástupce a ověří je zpětným čtením. Vrací jejich cesty."""
    f = folder()
    if not f:
        raise SendToError("Složka „Odeslat do“ tu není (funguje jen ve Windows).")
    exe, fixed = target()
    if not os.path.isfile(exe):
        raise SendToError(f"Program, na který mají zástupci vést, neexistuje:\n{exe}")
    icon = f"{exe},0" if getattr(sys, "frozen", False) else ""
    made = []
    for name, args, tip in ENTRIES:
        path = os.path.join(f, name + ".lnk")
        make_link(path, exe, quote_args(fixed + args), os.path.dirname(exe), tip, icon)
        if not os.path.isfile(path) or not points_here(path):
            raise SendToError(f"Zástupce se vytvořil, ale nevede na tento PDF-boy:\n{path}")
        made.append(path)
    return made


def remove() -> int:
    """Odebere naše zástupce (jen soubory s našimi jmény). Vrací, kolik jich bylo."""
    f = folder()
    if not f:
        return 0
    n = 0
    for name, _args, _tip in ENTRIES:
        path = os.path.join(f, name + ".lnk")
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError as e:
                raise SendToError(f"Zástupce se nepodařilo odebrat:\n{path}\n{e}") from e
            n += 1
    return n
