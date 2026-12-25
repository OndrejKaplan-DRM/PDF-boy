"""Pomocníci testů okna na jednom místě: okno s vlastním nastavením, čekání a úklid háčků dialogů.
Přípravky `app` a `win` nad nimi jsou v conftest.py; přípravky se mezi testovacími soubory neimportují."""
from __future__ import annotations

import os
import shutil
import time
from contextlib import contextmanager

import pymupdf
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

HOOKS = ("confirm_hook", "ask_hook", "choice_hook", "save_hook", "path_hook")


def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def reset_hooks() -> None:
    from pdfboy.ui import dialogs
    for name in HOOKS:
        setattr(dialogs, name, None)


def close(*windows) -> None:
    """Zavře okna (i ta, která z nich test vytáhl) bez dotazu, skutečný dialog by test zavěsil, a teprve potom zruší háčky."""
    from pdfboy.ui import dialogs
    dialogs.confirm_hook = lambda title, text: True
    every = [one for w in windows for one in [*reversed(w.shared.windows), w]]
    for one in every:
        one.close()
    reset_hooks()
    assert [one.trouble for one in every if one.trouble] == [], "úklid zavíraného okna selhal"


def open_window(monkeypatch, folder, size=(1100, 760), confirm=True, **settings):
    """Hlavní okno s nastavením ve složce `folder`; settings: ui_style="classic" → klíč ui.style."""
    from pdfboy.config import Config
    from pdfboy.ui import dialogs, style
    from pdfboy.ui.mainwin import MainWindow
    monkeypatch.setenv("PDFBOY_CONFIG", str(folder))
    cfg = Config()
    for k, v in settings.items():
        cfg.set(k.replace("_", ".", 1), v, save=False)
    style.apply(qapp(), cfg)
    w = MainWindow(cfg)
    w.resize(*size)
    w.show()
    if confirm:
        dialogs.confirm_hook = lambda title, text: True
    return w


@contextmanager
def window(monkeypatch, tmp_path, **kw):
    w = open_window(monkeypatch, tmp_path / "cfg", **kw)
    yield w
    close(w)


def default_look(tmp_path) -> None:
    """Další testy začínají ve výchozím vzhledu."""
    from pdfboy.config import Config
    from pdfboy.ui import style
    style.apply(qapp(), Config(str(tmp_path / "po")))


def settle(win, app, limit=600) -> None:
    """Počká, až okno dokreslí a dohledá."""
    for _ in range(limit):
        app.processEvents()
        if not win.renderer.busy() and not win._find_timer.isActive():
            break
    app.processEvents()


def pump(app, n=20, delete=False) -> None:
    for _ in range(n):
        app.processEvents()
        if delete:                                                 # zavřená okna se opravdu smažou
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(0.005)


def wait(app, cond, seconds=90):
    end = time.time() + seconds
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.02)
    return cond()


def copy_of(pdfs, key, tmp_path, name=None) -> str:
    dst = str(tmp_path / (name or os.path.basename(pdfs[key])))
    shutil.copy(pdfs[key], dst)
    return dst


def marks(path) -> list:
    """Čísla stran podle značky UNIKAT, kterou do zkušebních PDF píše gen_pdfs."""
    out = []
    with pymupdf.open(path) as doc:
        for p in doc:
            t = p.get_text()
            out.append(int(t.split("UNIKAT")[1][:4]) if "UNIKAT" in t else None)
    return out
