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
    doc.set_toc([row for row in ([1, "Začátek", 1], [1, "Prostředek", 4], [2, "Podkapitola", 5]) if row[2] <= pages])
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


def _outside_step(step):
    """Cizí program (Word, PicsViewer) spuštěný z hotového exe nesmí dostat naše knihovny (D-120)."""
    from .core import outside
    root, name = outside._root(), "cizí program se spustí bez knihoven PDF-boye"
    shell = [os.environ.get("COMSPEC") or "cmd.exe", "/d", "/c", "set"] if os.name == "nt" else ["env"]
    try:
        seen = outside.run(shell, 30, **outside.quiet()).stdout.decode("oem" if os.name == "nt" else "utf-8", "replace").splitlines()
        left = [line.split("=")[0] for line in seen if root and root in os.path.normcase(line)]
        folder = inside = ""
        if os.name == "nt":
            folder = outside._library_folder(None)                 # co hotové exe nastavilo při startu
            outside._library_folder(folder or None)
            with outside.clean():
                inside = outside._library_folder(None)
        step(name, len(seen) > 3 and not left and not inside, f"proměnných {len(seen)}, s naší složkou {left}; složka knihoven {folder!r}, pro cizí program {inside!r}")
    except Exception as e:
        step(name, False, f"{type(e).__name__}: {e}")


def _convert_step(app, win, out: str, step, pdf: str):
    """Převod do Wordu a Excelu tak, jak ho člověk používá: třikrát po sobě, mezi tím okno pracovní kopie zavřít
    (0.8.0: šlo to jen poprvé). Podruhé sken – nejistá místa, jejich potvrzení a uložení Wordu se značkami."""
    from PySide6.QtCore import QCoreApplication, QEvent

    from .ui import convert_ui, dialogs, opener
    opener.hook = lambda path: False                               # při zkoušce nespouštět Word ani Excel
    dialogs.path_hook = lambda title, default: os.path.join(out, os.path.basename(default))
    notes, ok = [], True

    def pump(n=30):
        for _ in range(n):
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(0.01)

    try:
        for k, (path, opts) in enumerate(((pdf, {"scope": "page", "window": True}),
                                          (os.path.join(out, "sken.pdf"), {"scope": "all", "window": True}),
                                          (pdf, {"scope": "page", "window": True}))):
            if not os.path.isfile(path):
                notes.append(f"{k + 1}: chybí {os.path.basename(path)}")
                ok = False
                continue
            win.open_path(path)
            pump()
            t0 = time.perf_counter()
            convert_ui.start(win, opts)
            while getattr(win, "ocr_job", None) is not None and time.perf_counter() - t0 < 150:
                app.processEvents()
                time.sleep(0.02)
            pump()
            wins = convert_ui.windows(win)
            good = len(wins) == 1 and wins[0].isVisible() and bool(wins[0].edit.toPlainText().strip())
            note = f"{k + 1}: oken {len(wins)}, {round(time.perf_counter() - t0, 1)} s"
            if good and k == 1:                                    # sken: kontrola nejistých míst a Word se značkami
                cw = wins[0]
                before = cw.tally()
                cw.confirm()
                pump(5)
                cw.grab().save(os.path.join(out, "06_prevod_kontrola.png"))
                made = cw.save_docx()
                import zipfile
                names = zipfile.ZipFile(made).namelist() if made and os.path.isfile(made) else []
                after = cw.tally()
                marked = sum(before.values())
                good = bool(made) and "word/document.xml" in names and (not marked or (
                    "word/comments.xml" in names or after != before))
                note += f", značky {before} → {after}, Word {os.path.basename(made) if made else 'neuložen'}"
            ok = ok and good
            notes.append(note)
            for w in wins:
                w.force_close = True
                w.close()
            pump()
        step("převod do Wordu třikrát po sobě (okno se otevře pokaždé, kontrola, Word se značkami)", ok, "; ".join(notes))
    except Exception as e:
        step("převod do Wordu třikrát po sobě (okno se otevře pokaždé, kontrola, Word se značkami)", False, f"{type(e).__name__}: {e}")
    finally:
        opener.hook = None
        dialogs.path_hook = None


def _read_step(app, win, out: str, step):
    """„Přečíst sken“ (D-065) tak, jak ho člověk používá: dvakrát po sobě jedním příkazem, bez dotazu předem; pracovní
    kopie se otevře sama a samo se nic neuloží. Čte OCR-boy, je-li vedle, jinak vestavěné OCR."""
    from .ui import convert_ui, dialogs, ocr_ui
    scan = os.path.join(out, "sken.pdf")
    notes, ok = [], True

    def no_dialog(title, fields):
        raise RuntimeError(f"ptá se předem: {title}")

    try:
        before = sorted(os.listdir(out))
        for k in range(2):
            tab = win.open_path(scan)
            ocr_ui.hint(win, "find")
            if k == 0:
                app.processEvents()
                win.grab().save(os.path.join(out, "08_sken_nabidka.png"))
            dialogs.ask_hook = no_dialog if k == 0 else (lambda title, fields: {"again": "new"})
            t0 = time.perf_counter()
            win.cmd.run("tool.read")
            started = getattr(win, "ocr_job", None) is not None
            while getattr(win, "ocr_job", None) is not None and time.perf_counter() - t0 < 150:
                app.processEvents()
                time.sleep(0.02)
            for _ in range(30):
                app.processEvents()
            wins = convert_ui.windows(win)
            cw = wins[-1] if len(wins) == k + 1 else None
            text = cw.edit.toPlainText() if cw else ""
            good = started and cw is not None and "žluťoučký" in text and "2026/004718" in text
            ok = ok and good
            notes.append(f"{k + 1}: {round(time.perf_counter() - t0, 1)} s, " +
                         (f"kopie {'s PDF' if cw.pdf_copy else 'bez PDF'}, ke kontrole {cw.tally().get('nejiste')}" if cw else "okno se neotevřelo"))
            if cw is not None and k == 0:
                cw.grab().save(os.path.join(out, "09_precist_sken.png"))
            win.close_tab(win.tabs.indexOf(tab), force=True)
        for w in convert_ui.windows(win):
            w.force_close = True
            w.close()
        for _ in range(30):
            app.processEvents()
        same = set(os.listdir(out)) == set(before) | {"08_sken_nabidka.png", "09_precist_sken.png"}
        step("Přečíst sken jedním příkazem dvakrát po sobě (pracovní kopie se otevře, samo se nic neuloží)", ok and same,
             "; ".join(notes) + ("" if same else f"; přibylo: {sorted(set(os.listdir(out)) - set(before))}"))
    except Exception as e:
        step("Přečíst sken jedním příkazem", False, f"{type(e).__name__}: {e}")
    finally:
        dialogs.ask_hook = None


def _pages_step(app, win, out: str, step, shot):
    """Strany mezi dokumenty přes schránku systému a sloučení souborů přetažených do okna (D-062, D-063)."""
    from .ui import dialogs, ops_tabs

    def marks(tab):
        d = tab.vdoc.build()
        try:
            return [p.get_text().split("ZNACKA")[1][:3] for p in d]
        finally:
            d.close()

    try:
        a, b = os.path.join(out, "strany A.pdf"), os.path.join(out, "strany B.pdf")
        _make_pdf(a, 4)
        _make_pdf(b, 3)
        ta, tb = win.open_path(a), win.open_path(b)
        for _ in range(2):                                         # dvakrát po sobě, podruhé s jinými stranami
            win.tabs.setCurrentWidget(ta)
            ta.set_organizer(True)
            ta.grid.select_rows([1, 2] if _ == 0 else [3])
            win.cmd.run("edit.copy")
            for _i in range(20):
                app.processEvents()
            held = ops_tabs.clip(win)
            win.tabs.setCurrentWidget(tb)
            tb.set_organizer(True)
            tb.grid.select_rows([0])
            win.cmd.run("edit.paste")
        got = marks(tb)
        how = "nese značku" if held and not held["solo"] else "značku nevzala, strany drží jen okno"
        step("strany do jiného dokumentu přes schránku (Ctrl+C a Ctrl+V, dvakrát)", got == ["001", "004", "002", "003", "002", "003"]
             and marks(ta) == ["001", "002", "003", "004"], f"{got}; schránka systému {how}")
        t = time.perf_counter()
        while time.perf_counter() - t < 1.5:                       # náhledy vložených stran dokreslit před snímkem
            app.processEvents()                                    # (kreslí se až po zobrazení; busy() je do té doby False)
            time.sleep(0.01)
        shot("07_strany_ze_schranky.png")
        before = win.tabs.count()
        dialogs.choice_hook = lambda title, text, options: (options.index("Sloučit do jednoho"), False)
        merged = win.dropped([b, a])
        step("soubory přetažené do okna → Sloučit do jednoho (pořadí podle jména)", merged is not None and win.tabs.count() == before + 1
             and marks(merged) == ["001", "002", "003", "004", "001", "002", "003"] and merged.organizer(), str(merged and marks(merged)))
        for _ in range(3):                                         # sloučený dokument, B a A zavřít bez ukládání
            win.cmd.run("file.close")
    except Exception as e:
        step("strany mezi dokumenty a sloučení přetažením", False, f"{type(e).__name__}: {e}")
    finally:
        dialogs.choice_hook = None


def _explorer_step(app, win, out: str, step, shot) -> None:
    """Průzkumník (0.12): náhledy z pracovního procesu, dvakrát po sobě (zavřít a otevřít), a sloučení označených."""
    import shutil
    folder = os.path.join(out, "pruzkumnik ěšč")
    try:
        os.makedirs(folder, exist_ok=True)
        names = [os.path.join(folder, n) for n in ("smlouva 2.pdf", "smlouva 10.pdf")]
        for p, n in zip(names, (2, 3)):
            _make_pdf(p, n)
        got = []
        for _ in range(2):
            ex = win.show_explorer(folder)
            t = time.perf_counter()
            while time.perf_counter() - t < 30 and len([p for p in names if p in ex.thumbs.last]) < 2:
                app.processEvents()
                time.sleep(0.01)
            got.append([(v.state, v.pages) for v in (ex.thumbs.last.get(p) for p in names) if v] + [round(time.perf_counter() - t, 2)])
            ex.select(names)
            shot("10_pruzkumnik.png")
            if _ == 0:
                win.close_tab(win.tabs.indexOf(ex))
        step("Průzkumník: náhledy PDF ze složky, po zavření znovu", all(g[:2] == [("ok", 2), ("ok", 3)] for g in got), str(got))
        ex.b_merge.click()
        tab = win.tab()
        step("Průzkumník: sloučit označené", tab is not None and tab.vdoc.page_count == 5 and tab.organizer())
        win.close_tab(win.tabs.indexOf(tab), force=True)
        win.close_tab(win.tabs.indexOf(ex))
    except Exception as e:
        step("Průzkumník", False, f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _beside_step(app, win, out: str, step, shot, settle) -> None:
    """Dva dokumenty vedle sebe (0.15): rozdíly textu a společný posun, dvakrát po sobě s jiným souborem."""
    from .ui import dialogs
    try:
        old = os.path.join(out, "vedle stará.pdf")
        _make_pdf(old, 8)
        got = []
        for other in win.all_tabs():                               # jinak se vedle ukáže naposled čtený z nich a na soubor se program neptá
            win.close_tab(win.tabs.indexOf(other), force=True)
        for gone in (2, 5):                                        # v druhém souboru jedna strana chybí
            new = os.path.join(out, f"vedle nová {gone}.pdf")
            with pymupdf.open(old) as d:
                d.delete_page(gone)
                d.save(new)
            tab = win.open_path(old)
            dialogs.path_hook = lambda title, default, path=new: path
            win.cmd.run("tool.compare")
            pane = win.beside
            t = time.perf_counter()
            while time.perf_counter() - t < 20 and pane.foot.busy():
                app.processEvents()
            settle()
            tab.view.goto(6, 0.4)                                  # vpravo má být totéž o stranu dřív
            settle()
            got.append((pane.count(), [c.kind for c in pane.foot.changes], tab.view.spot(pane.line())[0], pane.view.spot(pane.line())[0]))
            pane.foot.step(1)
            settle()
            if gone == 5:
                shot("11_vedle_sebe.png")
            win.close_tab(win.tabs.indexOf(pane.tab), force=True)
            win.close_tab(win.tabs.indexOf(tab), force=True)
        step("dva dokumenty vedle sebe: chybějící strana se najde a posun jde podle textu, dvakrát po sobě",
             got == [(1, ["vypuštěno"], 6, 5)] * 2 and win.beside.isHidden(), str(got))
    except Exception as e:
        step("dva dokumenty vedle sebe", False, f"{type(e).__name__}: {e}")
    finally:
        dialogs.path_hook = None


def _narrow_step(app, win, pdf: str, step, shot, settle) -> None:
    """Okno na půl obrazovky (0.16), v opravdovém okně s opravdovým písmem: 768 bodů je polovina Full HD při měřítku 125 %."""
    before = win.size()
    try:
        win.open_path(pdf)
        settle()
        got = []
        for name, on, off in (("čtení", lambda: None, lambda: None), ("hledání", win.find_open, win.findbar.close_bar),
                              ("boční panel", win.dock.show, win.dock.hide)):
            on()
            win.resize(1100, before.height())
            settle()
            win.resize(768, before.height())
            settle()
            app.processEvents()
            find = win.toolbar.widgetForAction(win.cmd["edit.find"])
            got.append((name, win.width(), find is not None and find.isVisible() and (name != "hledání" or win.findbar.isVisible())))
            shot(f"12_pul_obrazovky_{len(got)}.png")
            off()
        step("okno na půl obrazovky: jde zúžit na 768 bodů i s hledáním a panelem, hledání zůstane na liště",
             all(w == 768 and seen for _n, w, seen in got), str(got))
    except Exception as e:
        step("okno na půl obrazovky", False, f"{type(e).__name__}: {e}")
    finally:
        win.resize(before)
        settle()


def _windows_step(app, win, out: str, step, settle) -> None:
    """Dokument ve vlastním okně (0.19): vytáhnout, upravit a vrátit, dvakrát po sobě. Potřetí zůstane venku, ať se ověří i konec
    programu se dvěma okny."""
    from .ui import windows
    try:
        a, b = os.path.join(out, "okno A.pdf"), os.path.join(out, "okno B.pdf")
        _make_pdf(a, 2)
        _make_pdf(b, 4)
        win.open_path(a)
        tab = win.open_path(b)
        count, got, ms = win.tabs.count(), [], []
        for n in range(3):
            t = time.perf_counter()
            win.cmd.run("view.move_out")
            other = windows.front(win.shared)
            while time.perf_counter() - t < 8 and (not other.renderer.rendered or other.renderer.busy()):
                app.processEvents()
            ms.append(round((time.perf_counter() - t) * 1000))
            tab = other.tab()
            tab.vdoc.delete([0])                                   # neuložená úprava přejde s dokumentem
            tab.refresh([0])
            got.append((other is not win and other.isVisible(), other.renderer.rendered > 0, win.tabs.count() == count - 1, tab.vdoc.page_count))
            if n == 0:
                app.processEvents()
                other.grab().save(os.path.join(out, "13_vlastni_okno.png"))
            if n < 2:
                other.cmd.run("view.move_other")
                t = time.perf_counter()
                while time.perf_counter() - t < 5 and len(win.shared.windows) > 1:
                    app.processEvents()
                got.append((len(win.shared.windows) == 1, win.tab().vdoc.name == "okno B.pdf", win.tabs.count() == count, win.tab().vdoc.page_count))
                settle()
        step("dokument do vlastního okna a zpátky, dvakrát po sobě, i s neuloženou úpravou",
             got == [(True, True, True, 3), (True, True, True, 3), (True, True, True, 2), (True, True, True, 2), (True, True, True, 1)],
             f"{got}; okno vidět za {ms} ms")
    except Exception as e:
        step("dokument do vlastního okna", False, f"{type(e).__name__}: {e}")


def run(app, win, out: str) -> int:
    from .ui import dialogs, ops, printing, tools_ui, windows
    os.makedirs(out, exist_ok=True)
    res: dict = {"ok": False, "steps": [], "errors": [], "times_ms": {}}
    dialogs.confirm_hook = lambda title, text: True
    sys.excepthook = lambda kind, e, tb: res["errors"].append("".join(traceback.format_exception(kind, e, tb)))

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
        sec = dict(docinfo.collect(tab.vdoc.file_source().doc, tab.path, deep=True))
        step("info okno", sec["Dokument"][1][1] == "7", str(sec["Dokument"][:2]))
        win.cmd.run("view.organizer")
        tab.view.set_zoom(2.0)
        settle()
        shot("04_zoom200.png")
        _suite_step(win, out, step)
        _outside_step(step)
        _ocr_step(app, win, out, step, shot)
        _convert_step(app, win, out, step, pdf)
        _read_step(app, win, out, step)
        _pages_step(app, win, out, step, shot)
        _explorer_step(app, win, out, step, shot)
        _beside_step(app, win, out, step, shot, settle)
        _narrow_step(app, win, pdf, step, shot, settle)
        _windows_step(app, win, out, step, settle)
        win.save_session()
        step("nastavení ve vlastní složce", os.path.isfile(os.path.join(win.cfg.folder, "stav.json")), win.cfg.folder)
        res["ok"] = not res["errors"]
    except Exception:
        res["errors"].append(traceback.format_exc())
    with open(os.path.join(out, "selftest.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    windows.quit_all(win)
    # Data schránky vložená z Pythonu maže Qt až po konci interpretu a proces by v Linuxu spadl (SIGSEGV v Shiboken).
    app.clipboard().clear()
    return 0 if res["ok"] else 1
