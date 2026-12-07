"""Bezpečný zápis: nejdřív dočasný soubor vedle cíle, pak přejmenování; záloha originálu."""
from __future__ import annotations

import os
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


def copy_name(path: str, suffix: str = "upraveno") -> str:
    """Návrh jména kopie vedle originálu: „soubor (upraveno).pdf“."""
    base, ext = os.path.splitext(path)
    return unique_path(f"{base} ({suffix}){ext or '.pdf'}")


def backup(path: str) -> str | None:
    """Zkopíruje existující soubor do „soubor.pdf.bak“ (starší zálohu nepřepíše)."""
    if not os.path.isfile(path):
        return None
    bak = unique_path(path + ".bak")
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
