"""Formulář Adobe XFA: místo něj je v souboru jen strana „Please wait…“, ukázat ho umí jen Adobe Reader. Člověk čeká a nic se
neděje, proto to PDF-boy řekne česky ve žlutém pruhu a nabídne otevření tam, kde formulář funguje."""
from __future__ import annotations

import os
import subprocess
import sys

from ..core import catalog
from . import dialogs, job as jobs

TEXT = ("Tohle je formulář Adobe XFA. Ukázat a vyplnit ho umí jen Adobe Reader na počítači, jinde je místo něj zpráva "
        "„Please wait…“. Čekat není na co.")
FREE = " Adobe Reader je zdarma na get.adobe.com/cz/reader."
LEFT = ("V souboru je jen zpráva „Please wait…“. Formulář Adobe XFA, ke kterému patřila, v něm není: ztratí se při sloučení "
        "nebo uložení jiným programem. Vyžádej si původní soubor.")


def kind(tab) -> str:
    """„xfa“ = formulář jen pro Adobe Reader, „left“ = zbyla po něm jen zpráva, prázdné = obyčejný dokument. Zjišťuje se jednou."""
    if not hasattr(tab, "_xfa"):
        src = tab.vdoc.main if tab.vdoc.opened else None
        tab._xfa = "" if src is None else "xfa" if catalog.reader_only(src.doc) else "left" if _leftover(src.doc) else ""
    return tab._xfa


def _leftover(doc) -> bool:
    if not doc.is_pdf or doc.page_count != 1:
        return False
    text = " ".join(doc[0].get_text().split())
    return text.startswith("Please wait") and "may not be able to display this type of document" in text


def adobe() -> str | None:
    """Cesta k Adobe Readeru (nebo Acrobatu) nainstalovanému ve Windows, jinak None."""
    if sys.platform != "win32":
        return None
    import winreg
    for exe in ("Acrobat.exe", "AcroRd32.exe"):
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                path = winreg.QueryValue(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}").strip('"')
            except OSError:
                continue
            if os.path.isfile(path):
                return path
    return None


def hint(win) -> bool:
    """Ukáže vysvětlení, patří-li k aktuální záložce a člověk ho už nezavřel. Vrací, zda je v pruhu."""
    tab = win.tab()
    if not tab or jobs.running(win) or getattr(tab, "_note_dismissed", False) or not kind(tab):
        return False
    exe = adobe() if tab._xfa == "xfa" else None
    if tab._xfa == "left":
        win.ocr_bar.note(LEFT)
    elif exe:
        win.ocr_bar.note(TEXT, "Otevřít v Adobe Readeru", lambda: _open(win, exe, tab.path))
    else:
        win.ocr_bar.note(TEXT + FREE)
    return True


def _open(win, exe: str, path: str) -> None:
    try:
        subprocess.Popen([exe, path])
    except OSError as e:
        dialogs.error(win, "Adobe Reader se nepodařilo spustit", str(e))
