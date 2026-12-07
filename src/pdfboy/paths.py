"""Kde aplikace žije: vše ve vlastní složce, nic v registru ani v profilu uživatele."""
from __future__ import annotations

import os
import sys


def app_dir() -> str:
    """Složka aplikace (u sestavené verze vedle PDFboy.exe, při vývoji kořen repa)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _writable(folder: str) -> bool:
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".zapis")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return True
    except OSError:
        return False


def config_dir() -> str:
    """Složka nastavení: PDFBOY_CONFIG (testy) → <aplikace>/config → nouzově profil uživatele."""
    env = os.environ.get("PDFBOY_CONFIG")
    if env:
        os.makedirs(env, exist_ok=True)
        return env
    local = os.path.join(app_dir(), "config")
    if _writable(local):
        return local
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    fallback = os.path.join(base, "PDF-boy")
    os.makedirs(fallback, exist_ok=True)
    return fallback
