"""Zkouška sama sebe ve skutečném okně (běží i v sestavené aplikaci na Windows v CI).

PDFboy.exe --selftest SLOŽKA  → SLOŽKA/selftest.json + snímky okna; návratový kód 0 = v pořádku."""
from __future__ import annotations

import json
import os
import platform
import sys
import time
import traceback

import pymupdf


def _make_pdf(path: str, pages: int = 8):
    doc = pymupdf.open()
    for n in range(1, pages + 1):
        page = doc.new_page()
        html = (f"<h2>Zkušební strana {n}</h2><p>" + "Příliš žluťoučký kůň úpěl ďábelské ódy. " * 25 +
                f"</p><p>ZNACKA{n:03d}</p>")
        page.insert_htmlbox(pymupdf.Rect(60, 60, 535, 780), html, css="body{font-size:11pt;font-family:sans-serif}")
    doc.set_toc([[1, "Začátek", 1], [1, "Prostředek", 4], [2, "Podkapitola", 5]])
    doc.save(path)
    doc.close()


def _make_scan(path: str):
    """Napodobený sken: stránka je jen obrázek textu (150 DPI), bez textové vrstvy."""
    src = pymupdf.open()
    page = src.new_page()
    html = ("<h2>Zkouška čtení</h2><p>" + "Příliš žluťoučký kůň úpěl ďábelské ódy. " * 6 +
            "</p><p>Hodnota 12,5 mmol/l, číslo jednací 2026/004718.</p>")
    page.insert_htmlbox(pymupdf.Rect(60, 60, 535, 400), html, css="body{font-size:12pt;font-family:serif}")
    pix = page.get_pixmap(dpi=150, alpha=False)
    doc = pymupdf.open()
    doc.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), pixmap=pix)
    doc.save(path)


def _ocr_step(app, win, out: str, step, shot):
    """OCR tak, jak ho spouští okno: oddělený proces PDFboy-cli, výsledek v nemodálním okně."""
    from .ui import ocr_ui
    if not ocr_ui.data_dir():
        step("OCR", False, "chybí ocr/tessdata")
        return
    scan = os.path.join(out, "sken.pdf")
    _make_scan(scan)
    tab = win.open_path(scan)
    t0 = time.perf_counter()
    ocr_ui.start(win, {"scope": "all", "pdf": True, "txt": True, "csv": False, "careful": True})
    while getattr(win, "ocr_job", None) is not None and time.perf_counter() - t0 < 150:
        app.processEvents()
        time.sleep(0.02)
    rep = getattr(win, "ocr_last", None) or {}
    made = rep.get("vystupy", {}).get("pdf", "")
    text = pymupdf.open(made)[0].get_text() if made and os.path.isfile(made) else ""
    step("OCR na pozadí (sken → prohledávatelná kopie)", "2026/004718" in text and "žluťoučký" in text,
         f"{round(time.perf_counter() - t0, 1)} s; motory {rep.get('motory')}; semafor {[p['semafor'] for p in rep.get('strany', [])]}; {text[:60]!r}")
    app.processEvents()
    if getattr(win, "ocr_result", None):
        win.ocr_result.grab().save(os.path.join(out, "05_ocr_vysledek.png"))
        win.ocr_result.close()
    win.close_tab(win.tabs.indexOf(tab), force=True)


def _suite_step(win, out: str, step):
    """Sada Boy v sestavené aplikaci: popis nástroje leží vedle exe, nabídka „Otevřít v…“ se složí, zástupci
    „Odeslat do“ jdou vytvořit a odebrat (do zkušební složky, skutečná nabídka Průzkumníka se nemění)."""
    from . import paths
    from .core import sendto, suite
    own = suite.own_manifest()
    path = os.path.join(paths.app_dir(), "nastroj.json")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            step("sada Boy: nastroj.json vedle programu", json.load(f) == own, path)
    else:
        step("sada Boy: nastroj.json vedle programu", not getattr(sys, "frozen", False), "ze zdrojáku se nezapisuje")
    found = suite.tools(refresh=True)
    win.open_in_menu.aboutToShow.emit()
    items = [a.text() for a in win.open_in_menu.actions() if not a.isSeparator()]
    step("sada Boy: nabídka „Otevřít v…“", len(items) >= 2 and items[-1].startswith("Kde se"),
         f"sourozenci: {[t.id + ' ' + t.version for t in found]}; položky: {items}")
    if os.name != "nt":
        step("„Odeslat do“", sendto.state()["stav"] == "nejde" or bool(os.environ.get("PDFBOY_SENDTO")), "jen Windows")
        return
    real = sendto.state()
    trial = os.path.join(out, "sendto")
    os.makedirs(trial, exist_ok=True)
    old = os.environ.get("PDFBOY_SENDTO")
    os.environ["PDFBOY_SENDTO"] = trial
    try:
        made = sendto.install()
        ok = sendto.state()["stav"] == "jsou" and all(open(m, "rb").read(4) == b"L\x00\x00\x00" for m in made)
        removed = sendto.remove()
        step("„Odeslat do“: zástupci vzniknou, vedou sem a jdou odebrat", ok and removed == len(made) and not os.listdir(trial),
             f"{[os.path.basename(m) for m in made]}; cíl {sendto.target()[0]}; skutečná složka: {real['stav']}")
    except sendto.SendToError as e:
        step("„Odeslat do“: zástupci vzniknou, vedou sem a jdou odebrat", False, str(e))
    finally:
        if old is None:
            os.environ.pop("PDFBOY_SENDTO", None)
        else:
            os.environ["PDFBOY_SENDTO"] = old


def run(app, win, out: str) -> int:
    from .ui import dialogs, ops, printing, tools_ui
    os.makedirs(out, exist_ok=True)
    res: dict = {"ok": False, "steps": [], "errors": [], "times_ms": {}}
    dialogs.confirm_hook = lambda title, text: True

    def settle(limit: float = 8.0):
        t = time.perf_counter()
        while time.perf_counter() - t < limit:
            app.processEvents()
            if not win.renderer.busy() and not win._find_timer.isActive():
                break
        app.processEvents()

    def shot(name: str):
        app.processEvents()
        win.grab().save(os.path.join(out, name))

    def step(name: str, ok: bool, note: str = ""):
        res["steps"].append({"name": name, "ok": bool(ok), "note": note})
        if not ok:
            res["errors"].append(f"{name}: {note}")

    try:
        res["times_ms"]["okno"] = round((time.perf_counter() - win.t_boot) * 1000)
        res["env"] = {"python": sys.version.split()[0], "platform": platform.platform(), "frozen": bool(getattr(sys, "frozen", False)),
                      "pymupdf": pymupdf.__version__, "mupdf": pymupdf.mupdf_version, "dpr": win.devicePixelRatioF(),
                      "style": app.style().objectName(), "font": f"{app.font().family()} {app.font().pointSize()}",
                      "platform_plugin": app.platformName(), "config": win.cfg.folder}
        pdf = os.path.join(out, "zkouška ěščřž.pdf")
        _make_pdf(pdf)
        t0 = time.perf_counter()
        tab = win.open_path(pdf)
        settle()
        res["times_ms"]["prvni_strana"] = round((time.perf_counter() - t0) * 1000)
        step("otevření a vykreslení", tab is not None and win.renderer.rendered >= 1, f"dlaždic: {win.renderer.rendered}")
        shot("01_ctecka.png")
        win.find_open()
        win.findbar.edit.setText("ZNACKA006")
        win.find_start()
        settle()
        step("hledání", tab.search.current == (5, 0), str(tab.search.current))
        shot("02_hledani.png")
        win.findbar.close_bar()
        t0 = time.perf_counter()
        for p in (7, 0, 3):
            tab.view.goto(p)
            settle()
        res["times_ms"]["tri_skoky"] = round((time.perf_counter() - t0) * 1000)
        win.cmd.run("view.organizer")
        tab.grid.select_rows([0, 1])
        tab.grid.move_rows([0, 1], 8)
        tab.grid.select_rows([0])
        win.cmd.run("page.rot_r")
        tab.grid.select_rows([1])
        win.cmd.run("page.delete")
        settle()
        shot("03_organizer.png")
        step("organizér", tab.vdoc.page_count == 7 and tab.vdoc.dirty)
        copy = os.path.join(out, "kopie.pdf")
        ok = ops.save_copy(win, copy)
        d = pymupdf.open(copy)
        marks = [p.get_text().split("ZNACKA")[1][:3] for p in d]
        step("uložení kopie", ok and marks == ["003", "005", "006", "007", "008", "001", "002"] and d[0].rotation == 90, str(marks))
        d.close()
        step("originál beze změny", pymupdf.open(pdf).page_count == 8)
        tab = win.tab()
        small = tools_ui.shrink(win, "email", 0, os.path.join(out, "zmenseno.pdf"))
        step("zmenšení", bool(small) and small["same_text"], str(small and (small["before"], small["after"])))
        n = printing.print_to_pdf(tab.vdoc, os.path.join(out, "tisk.pdf"), [0, 1], dpi=100)
        step("tisková cesta (do PDF)", n == 2 and os.path.getsize(os.path.join(out, "tisk.pdf")) > 2000)
        from .core import docinfo
        sec = dict(docinfo.collect(tab.vdoc.main.doc, tab.path, deep=True))
        step("info okno", sec["Dokument"][1][1] == "7", str(sec["Dokument"][:2]))
        win.cmd.run("view.organizer")
        tab.view.set_zoom(2.0)
        settle()
        shot("04_zoom200.png")
        _suite_step(win, out, step)
        _ocr_step(app, win, out, step, shot)
        win.save_session()
        step("nastavení ve vlastní složce", os.path.isfile(os.path.join(win.cfg.folder, "stav.json")), win.cfg.folder)
        res["ok"] = not res["errors"]
    except Exception:
        res["errors"].append(traceback.format_exc())
    with open(os.path.join(out, "selftest.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    win.close()
    return 0 if res["ok"] else 1
