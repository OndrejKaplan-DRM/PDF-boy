"""Bezpečný zápis: nejdřív dočasný soubor vedle cíle, pak přejmenování; záloha originálu."""
from __future__ import annotations

import os
import re
import shutil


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


def atomic_write(path: str, write_fn) -> None:
    """write_fn(tmp_path) zapíše soubor; teprve hotový se přejmenuje na cíl."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".~{os.path.basename(path)}.{os.getpid()}.tmp")
    try:
        write_fn(tmp)
        if not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
            raise OSError("zápis nevytvořil žádná data")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def atomic_write_bytes(path: str, data: bytes) -> None:
    def _w(tmp):
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    atomic_write(path, _w)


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
