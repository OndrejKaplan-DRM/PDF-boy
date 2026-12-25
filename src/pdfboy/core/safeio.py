"""Bezpečný zápis: dočasný soubor vedle cíle → na disk → ověření → teprve pak výměna; záloha originálu."""
from __future__ import annotations

import atexit
import filecmp
import os
import re
import shutil
import time
from contextlib import contextmanager


class TargetBusy(OSError):
    """Cílový soubor drží jiný program (nebo je jen pro čtení), takže ho nejde vyměnit. Nic se nezměnilo."""


class Incomplete(OSError):
    """Výměna už proběhla, ale soubor na disku není celý (síťový disk). Původní soubor je pryč, práci je potřeba uložit jinam."""


class NoBackup(OSError):
    """Dosavadní podobu souboru nejde uložit vedle, proto se nepřepsal."""


def unique_path(path: str) -> str:
    """Vrátí cestu, která ještě neexistuje (přidá " (2)", " (3)" …)."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


def natural_key(path: str) -> list:
    """Klíč řazení jmen jako v Průzkumníku: „sken 2“ před „sken 10“, bez ohledu na velikost písmen; pak podle složky."""
    name = os.path.basename(path).lower()
    parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", name) if p]
    return parts + [(2, 0, os.path.dirname(path).lower())]


def copy_name(path: str, suffix: str = "upraveno") -> str:
    """Návrh jména kopie vedle originálu: „soubor (upraveno).pdf“."""
    base, ext = os.path.splitext(path)
    return unique_path(f"{base} ({suffix}){ext or '.pdf'}")


def backup_name(path: str) -> str:
    """Jméno další zálohy: „soubor (1).pdf“, pak „(2)“ … – číslo o jedno vyšší než nejvyšší existující, takže čísla
    jdou chronologicky a záloha zůstane PDF, které jde otevřít (Ondřej 2026-12-10: místo „soubor.pdf.bak“)."""
    folder = os.path.dirname(os.path.abspath(path))
    base, ext = os.path.splitext(os.path.basename(path))
    pat = re.compile(re.escape(base) + r" \((\d+)\)" + re.escape(ext) + "$", re.I)
    top = max([int(m.group(1)) for f in os.listdir(folder) for m in [pat.match(f)] if m] + [0])
    return os.path.join(folder, f"{base} ({top + 1}){ext}")


def backup(path: str) -> str | None:
    """Zkopíruje existující soubor do další očíslované kopie (backup_name); starší zálohy nepřepíše."""
    if not os.path.isfile(path):
        return None
    bak = backup_name(path)
    shutil.copy2(path, bak)
    return bak


@contextmanager
def keeping(path: str, on: bool = True):
    """Soubor se teď přepíše a jeho dosavadní podoba zůstane vedle v očíslované kopii. Když se nakonec nepřepíše, zmizí i kopie: jinak by
    po každém nepovedeném pokusu přibyla další, u začernění pokaždé čitelná."""
    try:
        bak = backup(path) if on else None
    except OSError as e:
        raise NoBackup(f"Vedle nejde uložit kopii původní verze ({e.strerror or e}), proto soubor nepřepisuji.") from e
    try:
        yield bak
    except BaseException:
        if bak and _same(bak, path):
            _discard(bak)
        raise


def _same(a: str, b: str) -> bool:
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False                                               # nejde ověřit: kopii nechat


def _to_disk(path: str) -> None:
    """Obsah souboru opravdu na disk, ne jen do paměti systému (výpadek proudu hned po uložení)."""
    try:
        with open(path, "r+b") as f:
            os.fsync(f.fileno())
    except OSError:
        pass                                                       # některé síťové disky fsync neumí; zápis tím není horší


def swap(tmp: str, path: str, tries: int = 6, pause_s: float = 0.15) -> None:
    """Vymění hotový soubor za cíl. Antivir nebo indexace drží čerstvý soubor jen chvilku, proto několik pokusů;
    když ho drží jiný program (Acrobat, Word), vyhodí TargetBusy a cíl zůstane, jak byl."""
    for k in range(tries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:
            if k == tries - 1:
                raise TargetBusy("Soubor drží jiný program, nebo je jen pro čtení.") from e
            time.sleep(pause_s)


def _whole(path: str, size: int, tries: int = 5, pause_s: float = 0.2) -> bool:
    """Má soubor po výměně správnou velikost? Síťový disk ji umí chvilku hlásit starou, proto několik pohledů."""
    for k in range(tries):
        if k:
            time.sleep(pause_s)
        try:
            if os.path.getsize(path) == size:
                return True
        except OSError:
            continue
    return False


def atomic_write(path: str, write_fn, verify=None) -> None:
    """write_fn(tmp_path) zapíše soubor vedle cíle; verify(tmp_path) ho zkontroluje (vyhodí výjimku, když nesedí) a teprve
    ověřený soubor vystřídá cíl. Cokoli selže před výměnou, nechá cíl beze změny; Incomplete říká, že selhal disk po ní."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".~{os.path.basename(path)}.{os.getpid()}.tmp")
    try:
        write_fn(tmp)
        if not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
            raise OSError("zápis nevytvořil žádná data")
        _to_disk(tmp)
        if verify is not None:
            verify(tmp)
        size = os.path.getsize(tmp)
        swap(tmp, path)
        if not _whole(path, size):
            raise Incomplete("Soubor na disku má po uložení jinou velikost, než jakou měl zapsaný soubor.")
    finally:
        _discard(tmp)


_left: set[str] = set()          # dočasné soubory, které hned smazat nešly (Windows: něco je ještě drží)


def _discard(tmp: str | None = None) -> None:
    """Smaže dočasný soubor. Když to nejde, zkusí to znovu při dalším uložení a při ukončení programu, aby vedle
    dokumentu nezůstal nepořádek."""
    if tmp:
        _left.add(tmp)
    for p in list(_left):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
        except OSError:
            continue
        _left.discard(p)


atexit.register(_discard)


def atomic_write_bytes(path: str, data: bytes) -> None:
    def _w(tmp):
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    atomic_write(path, _w)


def mark_foreign(path: str) -> None:
    """Soubor přišel odjinud (příloha z PDF): Windows si to poznamenají jako u příloh z pošty a Word ho otevře chráněný, bez maker."""
    if os.name != "nt":
        return
    try:
        with open(path + ":Zone.Identifier", "w", encoding="ascii") as f:
            f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
    except OSError:
        pass                                                       # disk bez NTFS (flashka) poznámku neumí


TEMP_PREFIX = "pdfboy-"          # všechny dočasné složky aplikace (pracovní složky OCR a převodu, strany jako obrázek…)
TEMP_STALE_S = 2 * 24 * 3600


def sweep_temp(folder: str | None = None, older_than_s: float = TEMP_STALE_S, now: float | None = None) -> int:
    """Smaže dočasné složky aplikace starší dvou dnů a vrátí jejich počet. Běžně po sobě každá práce uklidí sama;
    tohle je záchranná síť pro to, co zbylo po pádu, po vypnutí počítače nebo po obrázku strany předaném jinému nástroji
    (ten se nesmí smazat hned, nástroj ho má otevřený). Jsou v nich jen odvozená data, nikdy originály."""
    import tempfile
    import time
    folder = folder or tempfile.gettempdir()
    now = time.time() if now is None else now
    n = 0
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return 0
    for e in entries:
        try:
            if e.name.startswith(TEMP_PREFIX) and e.is_dir(follow_symlinks=False) and now - e.stat().st_mtime > older_than_s:
                shutil.rmtree(e.path, ignore_errors=True)
                n += not os.path.exists(e.path)
        except OSError:
            continue
    return n


def human_size(n: int) -> str:
    """Velikost česky: 1 234 B, 12,3 kB, 4,56 MB."""
    if n < 1024:
        return f"{n} B"
    for unit, div in (("kB", 1024), ("MB", 1024 ** 2), ("GB", 1024 ** 3)):
        if n < div * 1024 or unit == "GB":
            val = n / div
            txt = f"{val:.2f}" if val < 10 else f"{val:.1f}" if val < 100 else f"{val:.0f}"
            return txt.replace(".", ",") + " " + unit
    return f"{n} B"
