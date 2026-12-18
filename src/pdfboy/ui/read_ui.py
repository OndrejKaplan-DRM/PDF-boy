"""„Přečíst sken“ (volba 6a, D-065): jedno tlačítko místo příkazů OCR a převodu zvlášť.

Sken nebo obrázek se přečte jednou (OCR-boy ze sady, nouzově vestavěné OCR), výsledek se ukáže v pracovní kopii vedle
originálu s kontrolou nejistých míst a neuloží se nic, dokud to uživatel neřekne: Uložit Word, Uložit Excel, Uložit PDF
s textem. Bez dialogu předem: rozsah a způsob čtení mají vlastní příkazy (jen tato strana, důkladně)."""
from __future__ import annotations

import os

from . import convert_ui, dialogs, ocr_ui

TITLE = "Přečíst sken"


def start(win, scope: str = "all", profile: str = "rychly", again: str | None = None):
    """scope: all | page (aktuální strana); profile: rychly | plny (OCR-boy). `again` jen pro testy: show | new."""
    tab = win.tab()
    if not tab:
        return
    if getattr(win, "ocr_job", None):
        dialogs.info(win, TITLE, "Na pozadí už běží čtení nebo převod. Počkejte, až skončí, nebo ho zrušte ve žlutém pruhu.")
        return
    scans, mixed, bad = ocr_ui.scan_pages(tab), tab._ocr_scan[2], ocr_ui.bad_layer_pages(tab)
    if not scans and not mixed and not bad:                        # dokument s textem: číst není co, převést jde
        pick, _ = dialogs.choose(win, TITLE, "V tomto dokumentu není sken ani obrázek s textem – text už v něm je a jde "
                                 "označit, hledat i kopírovat.\n\nChcete ho převést do Wordu a Excelu? Otevře se pracovní kopie "
                                 "vedle originálu; uloží se až tlačítky Uložit Word / Uložit Excel.",
                                 ["Převést do Wordu a Excelu"])
        if pick == 0:
            convert_ui.start(win, {"scope": scope, "window": True})
        return
    who, _boy = ocr_ui.reader(win)
    if not who:
        dialogs.error(win, TITLE, ocr_ui.missing_text(win))
        return
    if not convert_ui.ask_same(win, tab, again, TITLE):            # tento dokument už pracovní kopii má
        return
    if scope == "page" and tab.view.current not in set(scans) | set(mixed) | set(bad):
        dialogs.info(win, TITLE, f"Na straně {tab.view.current + 1} není sken ani obrázek s textem – text už na ní je.")
        return
    if who != "ocrboy":                                            # nouzové vestavěné OCR: pracovní kopii umí jen převod
        convert_ui.start(win, {"scope": scope, "window": True, "again": "new"})
        return
    ocr_ui.start(win, {"scope": scope, "profile": profile, "read": True}, replace=bool(bad))


def finish(win, job: dict, rep: dict, keep: str) -> None:
    """Čtení doběhlo: otevře pracovní kopii nad týmž čtením. `keep` je složka s modelem a kopií PDF s textem; patří
    od teď pracovní kopii, která ji při zavření smaže."""
    tab = job["tab"]
    model = rep.get("vystupy", {}).get("model")
    if not keep or not model or not os.path.exists(model):
        if keep:
            ocr_ui.remove_work(keep, win)
        dialogs.error(win, TITLE, "Čtení doběhlo, ale nevznikl podklad pro kontrolu (model dokumentu). Nic se neuložilo.")
        return
    folder = os.path.dirname(tab.path) if tab.path else win.cfg.state.get("last_dir", os.path.expanduser("~"))
    base = os.path.join(folder, os.path.splitext(os.path.basename(tab.path))[0] if tab.path else "dokument")
    try:
        cw = convert_ui.open_window(win, model, base, rep.get("prevod"), lambda: ocr_ui.remove_work(keep, win),
                                    job.get("password") or "", reading=rep)
    except Exception as e:                                         # ve slotu by výjimka zmizela beze stopy: říct to
        ocr_ui.remove_work(keep, win)
        dialogs.error(win, TITLE, f"Čtení doběhlo, ale okno pracovní kopie se nepodařilo otevřít.\n\n{e}")
        return
    cw.source_key = convert_ui._key(tab)
    todo = sum(len(p["kontrola"]) for p in rep["strany"])
    win.statusBar().showMessage(
        f"Přečteno stran: {len(rep['strany'])}" + (f", míst ke kontrole: {todo}" if todo else "") +
        ". Otevřena pracovní kopie – zatím se nic neuložilo (Uložit Word, Excel nebo PDF s textem je v ní).", 15000)
