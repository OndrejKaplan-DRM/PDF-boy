"""Zástupci PDF-boy v nabídce Průzkumníka „Odeslat do“ (rozhodnutí 3a, 2026-12-11): bez instalace a bez registru.

Zástupce je soubor .lnk ve složce `%APPDATA%\\Microsoft\\Windows\\SendTo`. Přidává a odebírá je uživatel tlačítkem
v nastavení; PDF-boy sám od sebe do profilu nic nezapisuje. Soubor .lnk vyrábí Windows (WScript.Shell přes PowerShell
v odděleném procesu – žádné COM v procesu aplikace, hodnoty se předávají proměnnými prostředí, ne v textu příkazu).
PDF-boy pak ověří, že soubor vznikl a vede na tento program. Odebírají se jen zástupci s našimi jmény.

Modul nepotřebuje Qt a při startu okna se nenačítá."""
from __future__ import annotations

import os
import re
import struct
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
    """Je v souboru .lnk tento text? Hledá se přímo v bajtech, bez dekódování souboru (binární okolí řetězců by
    dekódování UTF-16 rozhodilo o bajt): jako UTF-16 i jako jednobajtové kódování, velikost písmen nerozhoduje."""
    if not text:
        return True
    for enc in ("utf-16-le", "mbcs", "cp1250", "utf-8"):
        parts = []
        try:
            for ch in text:
                alts = sorted({v.encode(enc) for v in (ch, ch.lower(), ch.upper())})
                parts.append(re.escape(alts[0]) if len(alts) == 1 else b"(?:" + b"|".join(re.escape(x) for x in alts) + b")")
        except (LookupError, UnicodeError):                           # kódování tu není, nebo znak neumí
            continue
        if re.search(b"".join(parts), data, re.S):
            return True
    return False


# příznaky hlavičky zástupce (MS-SHLLINK, ShellLinkHeader.LinkFlags)
HAS_IDLIST, HAS_LINKINFO, HAS_NAME, HAS_RELPATH, HAS_WORKDIR, HAS_ARGS, HAS_ICON, IS_UNICODE = (1 << k for k in range(8))


def read_link(data: bytes) -> dict | None:
    """Cíl a argumenty ze souboru .lnk (formát MS-SHLLINK): {"cil", "argumenty", "slozka", "popis"}; None = není to
    zástupce nebo má jinou stavbu. Jen čtení – zástupce píší Windows."""
    try:
        if len(data) < 76 or struct.unpack_from("<I", data, 0)[0] != 0x4C:
            return None
        flags = struct.unpack_from("<I", data, 20)[0]
        pos = 76
        if flags & HAS_IDLIST:
            pos += 2 + struct.unpack_from("<H", data, pos)[0]
        target = ""
        if flags & HAS_LINKINFO:
            size, head, _fl, _vol, base, _net, suffix = struct.unpack_from("<7I", data, pos)
            ubase = usuffix = 0
            if head >= 0x24:
                ubase, usuffix = struct.unpack_from("<2I", data, pos + 28)

            def ansi(off):
                if not off:
                    return ""
                raw = data[pos + off:data.index(b"\0", pos + off)]
                for enc in ("mbcs", "cp1250"):
                    try:
                        return raw.decode(enc)
                    except (LookupError, UnicodeError):
                        continue
                return raw.decode("latin-1")

            def wide(off):
                if not off:
                    return ""
                end = pos + off
                while data[end:end + 2] not in (b"\0\0", b""):
                    end += 2
                return data[pos + off:end].decode("utf-16-le", "replace")
            target = (wide(ubase) + wide(usuffix)) if ubase else (ansi(base) + ansi(suffix))
            pos += size
        out = {"cil": target, "argumenty": "", "slozka": "", "popis": ""}
        for bit, key in ((HAS_NAME, "popis"), (HAS_RELPATH, ""), (HAS_WORKDIR, "slozka"), (HAS_ARGS, "argumenty"), (HAS_ICON, "")):
            if not flags & bit:
                continue
            n = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            if flags & IS_UNICODE:
                text, pos = data[pos:pos + 2 * n].decode("utf-16-le", "replace"), pos + 2 * n
            else:
                text, pos = data[pos:pos + n].decode("cp1250", "replace"), pos + n
            if key:
                out[key] = text
        return out
    except (struct.error, ValueError, IndexError):
        return None


def _same_path(a: str, b: str) -> bool:
    """Tatáž cesta bez ohledu na velikost písmen a lomítka; existují-li oba soubory, i přes krátká jména (PROGRA~1)."""
    def norm(p):
        return os.path.normcase(os.path.normpath(p)).lower().replace("/", "\\")
    if not a or not b:
        return False
    if norm(a) == norm(b):
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def inspect(path: str) -> dict:
    """Co je v zástupci a jestli vede na tento PDF-boy: {"sem": bool, "cil", "argumenty", "jak"} (jak = čím se to poznalo)."""
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 20)
    except OSError as e:
        return {"sem": False, "cil": "", "argumenty": "", "jak": f"soubor nejde číst: {e}"}
    exe, fixed = target()
    link = read_link(data)
    if link and link["cil"]:
        ok = _same_path(link["cil"], exe) and all(a.lower() in link["argumenty"].lower() for a in fixed)
        return {"sem": ok, "cil": link["cil"], "argumenty": link["argumenty"], "jak": "stavba zástupce"}
    ok = _contains(data, exe) and all(_contains(data, a) for a in fixed)      # neobvyklá stavba: hledat cestu v bajtech
    return {"sem": ok, "cil": link["cil"] if link else "", "argumenty": link["argumenty"] if link else "",
            "jak": "hledání v bajtech" + ("" if link else " (hlavička není zástupce)")}


def points_here(path: str) -> bool:
    """Vede zástupce na tento PDF-boy (program i pevné argumenty)? Čte se soubor, nic se nespouští."""
    return inspect(path)["sem"]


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
    """Mimo Windows (vývoj a testy se složkou z PDFBOY_SENDTO): soubor se stavbou zástupce podle MS-SHLLINK – hlavička,
    LinkInfo s cestou cíle (i v UTF-16) a řetězce. Stačí pro vlastní čtení; skutečné zástupce píší jen Windows."""
    def text(value: str) -> bytes:
        return struct.pack("<H", len(value)) + value.encode("utf-16-le")
    flags = HAS_LINKINFO | HAS_NAME | HAS_WORKDIR | HAS_ARGS | IS_UNICODE | (HAS_ICON if icon else 0)
    header = struct.pack("<I16sI", 0x4C, bytes.fromhex("0114020000000000c000000000000046"), flags) + bytes(76 - 24)
    base_a = exe.encode("cp1250", "replace") + b"\0"
    base_w = exe.encode("utf-16-le") + b"\0\0"
    head = 0x24
    off_a, off_sfx = head, head + len(base_a)
    off_w = off_sfx + 1
    off_wsfx = off_w + len(base_w)
    body = base_a + b"\0" + base_w + b"\0\0"
    info = struct.pack("<9I", head + len(body), head, 1, 0, off_a, 0, off_sfx, off_w, off_wsfx) + body
    with open(path, "wb") as f:
        f.write(header + info + text(tip) + text(workdir) + text(args) + (text(icon) if icon else b"") + bytes(4))


def make_link(path: str, exe: str, args: str, workdir: str, tip: str, icon: str = "") -> None:
    """Zástupce vznikne pod dočasným jménem z písmen ASCII a pak se přejmenuje: WScript.Shell převádí jméno souboru
    přes kódovou stránku Windows a na počítači s jinou než středoevropskou by z „sloučit“ udělal „sloucit“
    (Windows CI 2026-12-12). Přejmenování už dělá Python v Unicode."""
    tmp = os.path.join(os.path.dirname(path), f"pdfboy-zastupce-{os.getpid()}.lnk")
    try:
        (_make_link_windows if os.name == "nt" else _make_link_stub)(tmp, exe, args, workdir, tip, icon)
        if not os.path.isfile(tmp):
            raise SendToError(f"Windows zástupce nevytvořily (složka {os.path.dirname(path)}).")
        os.replace(tmp, path)
    except OSError as e:
        raise SendToError(f"Zástupce se nepodařilo zapsat:\n{path}\n{e}") from e
    finally:
        if os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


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
        seen = inspect(path)
        if not seen["sem"]:
            try:                                                   # vadný zástupce v nabídce nenechávat
                os.remove(path)
            except OSError:
                pass
            raise SendToError(f"Zástupce nevede na tento PDF-boy (cesta k programu má nejspíš znaky, které kódová stránka "
                              f"Windows neumí):\nvede na: {seen['cil'] or '?'} {seen['argumenty']}\n"
                              f"má vést na: {exe} {quote_args(fixed + args)}\n({seen['jak']})")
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
