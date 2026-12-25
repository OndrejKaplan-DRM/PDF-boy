"""Soubory, ve kterých není všechno vidět: formulář Adobe XFA („Please wait…“) ukáže jen Adobe Reader, v portfoliu jsou dokumenty
uvnitř jako přílohy, v poškozeném souboru chybí strany. Člověk čeká a nic se neděje, nebo o ničem neví; PDF-boy to proto řekne česky
ve žlutém pruhu a nabídne, co s tím."""
from __future__ import annotations

import os
import subprocess
import sys

from ..core import attach, catalog
from . import dialogs, job as jobs

TEXT = ("Tohle je formulář Adobe XFA. Ukázat a vyplnit ho umí jen Adobe Reader na počítači, jinde je místo něj zpráva "
        "„Please wait…“. Čekat není na co.")
FREE = " Adobe Reader je zdarma na get.adobe.com/cz/reader."
LEFT = ("V souboru je jen zpráva „Please wait…“. Formulář Adobe XFA, ke kterému patřila, v něm není: ztratí se při sloučení "
        "nebo uložení jiným programem. Vyžádej si původní soubor.")
BOX = "Tohle je „portfolio“ PDF: jen obal, vlastní dokumenty jsou uvnitř jako přílohy. Acrobat na ně nepotřebuješ."
HOLE = "Soubor je poškozený, chybí v něm {gone} z {whole}. Stáhni ho nebo si ho vyžádej znovu. Na disku zůstal, jak byl."


def kind(tab) -> str:
    """„xfa“ = formulář jen pro Adobe Reader, „left“ = zbyla po něm jen zpráva, „box“ = obal na soubory, „hole“ = v souboru chybí
    strany, prázdné = obyčejný dokument. Zjišťuje se jednou."""
    if not hasattr(tab, "_xfa"):
        doc = tab.vdoc.main.doc if tab.vdoc.opened and tab.vdoc.main else None
        tab._xfa = "" if doc is None else "hole" if tab.vdoc.main.lost else "xfa" if catalog.reader_only(doc) else \
            "box" if attach.portfolio(doc) else "left" if _leftover(doc) else ""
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
    if tab._xfa == "hole":
        from .ops import plural
        n = tab.vdoc.main.lost
        win.ocr_bar.note(HOLE.format(gone=plural(n), whole=n + tab.vdoc.main.doc.page_count))
    elif tab._xfa == "left":
        win.ocr_bar.note(LEFT)
    elif tab._xfa == "box":
        win.ocr_bar.note(BOX, "Ukázat soubory", lambda: win.cmd.run("file.attachments"))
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
