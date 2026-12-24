"""Snímky okna k posouzení vzhledu (není to test: nic neověřuje, jen ukládá obrázky).

    python tests/shots.py SLOŽKA [--style modern|classic] [--scale 1.25]

Běží bez obrazovky v Linuxu i ve skutečném okně na Windows (CI). Dokument je vymyšlený návod, žádná skutečná data."""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

CHAPTERS = [("Než začnete", "Zvlhčovač Mlha 300 je určen pro obytné místnosti do 35 m². Před prvním zapnutím nechte přístroj dvě hodiny "
             "stát při pokojové teplotě a odstraňte přepravní pojistku pod nádržkou."),
            ("Popis přístroje", "Přístroj tvoří základna s ultrazvukovým měničem, odnímatelná nádržka o objemu 3 litry, otočná tryska "
             "a ovládací kolečko. Kontrolka na přední straně svítí bíle při provozu a oranžově, když dochází voda."),
            ("Plnění nádržky", "Nádržku sejměte, otočte dnem vzhůru a vyšroubujte uzávěr. Plňte studenou pitnou vodou; nejlépe převařenou "
             "nebo filtrovanou. Tvrdá voda zanechává na nábytku bílý prach a zkracuje životnost měniče."),
            ("Zapnutí a nastavení výkonu", "Kolečkem otočte doprava. Výkon se mění plynule od 80 do 300 ml za hodinu. Pro ložnici "
             "doporučujeme nastavení do poloviny stupnice a vlhkost hlídat vlhkoměrem; cílem je 40 až 55 %."),
            ("Čištění", "Jednou týdně vylijte zbylou vodu, základnu vytřete měkkým hadříkem a měnič očistěte přiloženým štětečkem. "
             "Jednou měsíčně odstraňte vodní kámen roztokem kyseliny citronové: lžíce na půl litru vlažné vody, nechte 20 minut působit."),
            ("Co dělat, když", "Přístroj nemlží: zkontrolujte hladinu vody a zda je nádržka správně nasazena. Mlha je cítit: vyměňte vodu "
             "a vyčistěte nádržku. Kontrolka bliká: měnič je zanesen vodním kamenem, proveďte čištění podle předchozí kapitoly.")]
TABLE = [("Příkon", "25 W"), ("Objem nádržky", "3,0 l"), ("Výkon zvlhčování", "80–300 ml/h"), ("Doba provozu na jedno naplnění", "10–36 h"),
         ("Hlučnost", "do 32 dB"), ("Rozměry", "210 × 210 × 325 mm"), ("Hmotnost", "1,4 kg")]


def make_pdf(path: str):
    import pymupdf
    doc = pymupdf.open()
    css = ("body{font-family:sans-serif;font-size:11pt;line-height:1.45;color:#1a1a1a} h1{font-size:25pt;margin:0 0 4pt 0} "
           "h2{font-size:16pt;margin:14pt 0 5pt 0} .sub{color:#666;font-size:12pt} td{padding:3pt 14pt 3pt 0;border-bottom:0.5pt solid #bbb} "
           "p{margin:0 0 7pt 0}")
    toc = []
    fill = ("Dodržujte pokyny v tomto návodu; výrobce neodpovídá za škody způsobené jiným použitím. Návod uschovejte pro další potřebu "
            "a předejte ho s přístrojem, pokud ho darujete nebo prodáte. ")
    for n, (title, text) in enumerate(CHAPTERS, 1):
        page = doc.new_page()
        html = ""
        if n == 1:
            html += "<h1>Zvlhčovač vzduchu Mlha 300</h1><p class='sub'>Návod k použití · model M300-B · vydání 2</p>"
        html += f"<h2>{n}. {title}</h2><p>{text}</p><p>{fill * 2}</p>"
        if n == 2:
            html += "<h2>Technické údaje</h2><table>" + "".join(f"<tr><td>{a}</td><td><b>{b}</b></td></tr>" for a, b in TABLE) + "</table>"
        html += f"<p>{text} {fill}</p><p>{fill * 3}</p>"
        page.insert_htmlbox(pymupdf.Rect(64, 60, 531, 790), html, css=css)
        page.insert_text((64, 815), "Mlha 300 – návod k použití", fontsize=8, color=(0.45, 0.45, 0.45))
        page.insert_text((520, 815), str(n), fontsize=8, color=(0.45, 0.45, 0.45))
        toc.append([1, f"{n}. {title}", n])
        if n == 2:
            toc.append([2, "Technické údaje", n])
    doc.set_toc(toc)
    doc.save(path)
    doc.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--style", default="modern")
    ap.add_argument("--scale", default="1.25")
    ap.add_argument("--size", default="1536x780", help="velikost okna v logických bodech (T460: 1920×1080 při 125 %)")
    args = ap.parse_args(argv)
    # Ve Windows skutečné okno: platforma offscreen tam nemá systémová písma a popisky vyjdou jako čtverečky.
    # Okno se vejde jen na obrazovku aspoň 1920 × 1080 (v CI ji nastavuje krok workflow).
    os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
    os.environ["QT_SCALE_FACTOR"] = args.scale
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    os.environ["PDFBOY_CONFIG"] = os.path.join(out, "config")

    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from pdfboy.config import Config
    from pdfboy.ui import annot_ui, dialogs, style
    from pdfboy.ui.mainwin import MainWindow

    app = QApplication(sys.argv[:1])
    cfg = Config()
    cfg.set("ui.style", args.style, save=False)
    cfg.set("ui.restore_session", False, save=False)
    style.apply(app, cfg)
    win = MainWindow(cfg)
    w, h = (int(v) for v in args.size.split("x"))
    win.move(0, 0)
    win.resize(w, h)
    win.show()
    app.processEvents()
    print("okno:", win.width(), "x", win.height(), "měřítko", win.devicePixelRatioF(), "písmo", app.font().family())
    dialogs.confirm_hook = lambda title, text: True
    annot_ui.text_hook = lambda title: "Zkontrolovat u nového kusu: v návodu je 3,0 l, na štítku 2,8 l."

    def settle(rounds: int = 400):
        for _ in range(rounds):
            app.processEvents()
            if not win.renderer.busy():
                break
        app.processEvents()

    def shot(name: str):
        settle()
        win.grab().save(os.path.join(out, f"{args.style}_{name}.png"))
        print("snímek:", name)

    a, b = os.path.join(out, "Mlha 300 navod.pdf"), os.path.join(out, "Zaruka a servis.pdf")
    make_pdf(a)
    make_pdf(b)
    win.open_path(b)
    tab = win.open_path(a)
    settle()
    shot("1_cteni")

    # pracovní stav: panel stran, 100 %, fixa a komentář
    tab.view.set_zoom(1.0)
    if win.rail_panels:
        win.rail_panels["side_grid"].trigger()
    else:
        win.dock.show()
    settle()
    view = tab.view
    words = view.words(0)
    def at(k):                                             # střed slova k v souřadnicích výřezu
        r = view.page_rect_on_screen(0, __import__("pymupdf").Rect(words[k][:4]))
        d = view.devicePixelRatioF()
        return QPoint(round(r.center().x() / d), round(r.center().y() / d))
    k0 = next(k for k, wd in enumerate(words) if wd[4].startswith("Před"))
    k1 = next(k for k, wd in enumerate(words) if wd[4].startswith("nádržkou"))
    annot_ui.set_tool(win, "marker")
    vp = view.viewport()
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(k0))
    QTest.mouseMove(vp, at(k0 + 3))
    QTest.mouseMove(vp, at(k1))
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(k1))
    settle()
    shot("2_prace")
    win.cmd.run("view.organizer")
    settle()
    shot("3_organizer")
    win.cmd.run("view.organizer")
    annot_ui.set_tool(win, None)
    win.find_open()
    win.findbar.edit.setText("nádržk")
    settle()
    for _ in range(60):
        app.processEvents()
    win.find_next(1)
    shot("4_hledani")
    win.findbar.close_bar()
    from pdfboy.ui import ops_tabs
    ops_tabs.mark_tab(win, 0, shift=True)                       # Ctrl/Shift+klik na záložky: obě označené ke sloučení
    shot("11_zalozky_oznacene")
    win.marked_tabs.clear()
    ops_tabs.paint_marks(win)
    shot_about(app, win, out, args.style)
    from pdfboy.ui import menus
    win.cmd.run("edit.select_all")                        # pravé tlačítko na označeném textu: ikony a volby (D-038)
    m = menus.view_menu(win)
    m.popup(win.mapToGlobal(QPoint(420, 160)))
    settle(30)
    m.grab().save(os.path.join(out, f"{args.style}_7_prave_tlacitko.png"))
    m.close()
    tab.view.clear_selection()
    while win.tabs.count():
        win.close_tab(0, force=True)
    win.dock.hide()
    win.statusBar().clearMessage()
    shot("0_uvod")
    for name, menu in (("5_nabidka", win.menuBar().actions()[0]), ("6_vsechny_nastroje", None)):
        m = menu.menu() if menu is not None else None       # 0.4: nabídka Soubor z řádku nabídek (D-035)
        if m is None and win.rail_tools:
            from pdfboy.ui import chrome_modern
            m = chrome_modern._tasks_menu(win)
        if m is not None:
            m.popup(win.mapToGlobal(QPoint(60, 60)))
            settle(30)
            m.grab().save(os.path.join(out, f"{args.style}_{name}.png"))
            m.close()
    try:
        shot_explorer(app, win, out, args.style)
    except Exception:
        import traceback
        traceback.print_exc(file=sys.stdout)
    try:
        shot_live(app, win, out, args.style)
    except Exception:
        import traceback
        traceback.print_exc(file=sys.stdout)
    try:
        shot_convert(app, win, out, args.style, w, h)
    except Exception:                                          # snímky výše zůstanou; příčina do výpisu (nahled/snimky.txt)
        import traceback
        traceback.print_exc(file=sys.stdout)
    win.close()
    return 0


def shot_explorer(app, win, out: str, style: str):
    """Průzkumník (3d): složka s vymyšlenými PDF, dva soubory označené ke sloučení."""
    import shutil
    import time

    import pymupdf
    root = os.path.join(out, "Dokumenty")
    folder = os.path.join(root, "Domácnost")
    for sub in ("Domácnost/Záruky", "Domácnost/Faktury 2026", "Auto", "Škola"):
        os.makedirs(os.path.join(root, *sub.split("/")), exist_ok=True)
    make_pdf(os.path.join(folder, "Mlha 300 návod.pdf"))
    for n, (name, color) in enumerate((("Záruka a servis.pdf", (0.14, 0.35, 0.75)), ("Smlouva o dodávce elektřiny 2026.pdf", (0.1, 0.5, 0.3)),
                                       ("Vyúčtování vody.pdf", (0.1, 0.5, 0.7)), ("Pojištění domácnosti.pdf", (0.6, 0.3, 0.1)),
                                       ("Plán zahrady A3.pdf", (0.3, 0.5, 0.1)), ("Recepty.pdf", (0.7, 0.2, 0.2)))):
        d = pymupdf.open()
        for k in range(n + 1):
            wide = "A3" in name
            pg = d.new_page(width=842 if wide else 595, height=595 if wide else 842)
            pg.draw_rect((0, 0, pg.rect.width, 90), fill=color, color=color)
            pg.insert_text((50, 60), f"{n + 1}. dokument, strana {k + 1}", fontsize=26, color=(1, 1, 1))
            for r in range(24):
                pg.draw_line((50, 140 + r * 18), (pg.rect.width - 60 - (r * 37) % 160, 140 + r * 18), color=(0.6, 0.6, 0.6), width=4)
        d.save(os.path.join(folder, name))
        d.close()
    d = pymupdf.open(os.path.join(folder, "Recepty.pdf"))
    d.save(os.path.join(folder, "Výpis zaheslovaný.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    d.close()
    ex = win.show_explorer(folder)
    end = time.time() + 40
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)
        if time.time() > end - 38 and not ex.thumbs.busy():
            break
    ex.select([os.path.join(folder, "Vyúčtování vody.pdf"), os.path.join(folder, "Záruka a servis.pdf")])
    for _ in range(40):
        app.processEvents()
        time.sleep(0.01)
    win.grab().save(os.path.join(out, f"{style}_16_pruzkumnik.png"))
    print("snímek: 16_pruzkumnik, náhledů", len(ex.thumbs.last))
    win.close_tab(win.tabs.indexOf(ex))
    shutil.rmtree(root)


def shot_about(app, win, out: str, style: str):
    """O aplikaci (0.7): bez zvuku, tučný název a verze, údaje v tabulce."""
    from PySide6.QtWidgets import QMessageBox
    from pdfboy.ui import dialogs, ops_misc
    keep_hook, keep_exec, boxes = dialogs.confirm_hook, QMessageBox.exec, []
    QMessageBox.exec = lambda self: (boxes.append(self), self.show(), 0)[2]
    dialogs.confirm_hook = None
    try:
        ops_misc.about(win)
    finally:
        QMessageBox.exec, dialogs.confirm_hook = keep_exec, keep_hook
    for _ in range(30):
        app.processEvents()
    boxes[-1].grab().save(os.path.join(out, f"{style}_10_o_aplikaci.png"))
    boxes[-1].close()
    print("snímek: 10_o_aplikaci")


def shot_live(app, win, out: str, style: str):
    """Čtecí rámeček během OCR (ui/ocr_live.py): slova přečtená z vymyšleného skenu, rámeček v polovině stránky."""
    import time
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ocr_cases
    from pdfboy.core import ocr
    from pdfboy.ui.ocr_live import LiveRead
    kind = next(k for k in ocr_cases.KINDS if k.startswith("zpráva"))
    src = os.path.join(out, "Zprava sken.pdf")
    case = ocr_cases.KINDS[kind](ocr_cases.FONTS["patkové"])
    img, dpi = ocr_cases.d_skew3(case.doc, __import__("numpy").random.default_rng(3))
    ocr_cases.scan_pdf(img, dpi).save(src)
    tab = win.open_path(src)
    tab.view.set_zoom(1.0)
    page = __import__("pymupdf").open(src)[0]
    res = ocr.recognize_page(page, careful=True)
    live = LiveRead(tab.view)
    live.start_page(0)
    live.words([[*ocr.word_box(res, w), int(w.uncertain)] for w in res.words])
    live.t0 = time.monotonic() - 0.45 * live._sweep_time()
    live.timer.stop()                                      # zastavit v polovině průchodu
    for _ in range(40):
        app.processEvents()
    win.ocr_bar.progress(f"OCR: strana 1 z 1 – přečteno slov: {len(res.words)}, nejistých {sum(w.uncertain for w in res.words)}…")
    win.ocr_bar.t0 -= 4
    win.ocr_bar._tick()
    for _ in range(20):
        app.processEvents()
    win.grab().save(os.path.join(out, f"{style}_12_ocr_cteni.png"))
    print("snímek: 12_ocr_cteni")
    live.stop()
    win.ocr_bar.hide()
    win.close_tab(win.tabs.indexOf(tab), force=True)


def shot_convert(app, win, out: str, style: str, w: int, h: int):
    """Okno „Převod – pracovní kopie“ (D-043) nad vymyšleným vyúčtováním (sken z tests/ocr_cases.py)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ocr_cases
    from pdfboy.core import convert
    from pdfboy.ui import convert_ui
    kind = next(k for k in ocr_cases.KINDS if k.startswith("vyúčtování"))
    src = os.path.join(out, "Vyuctovani.pdf")
    case = ocr_cases.KINDS[kind](ocr_cases.FONTS["patkové"])
    import random
    img, dpi = ocr_cases.d_skew3(case.doc, __import__("numpy").random.default_rng(7))    # sken s mírným sklonem a šumem
    ocr_cases.scan_pdf(img, dpi).save(src)
    random.seed(7)
    model = os.path.join(out, "model.json")
    rep = convert.run(src, out_model=model)
    cw = convert_ui.open_window(win, model, os.path.splitext(src)[0], rep)
    cw.force_close = True
    cw.move(0, 0)
    cw.resize(w, h)
    for _ in range(50):
        app.processEvents()
    cw.next_unsure()
    for _ in range(20):
        app.processEvents()
    cw.grab().save(os.path.join(out, f"{style}_8_prevod.png"))
    print("snímek: 8_prevod")
    cw.goto_block(next((i for i, b in enumerate(cw.model.pages[0].blocks) if type(b).__name__ == "Table"), 0))
    for _ in range(20):
        app.processEvents()
    cw.grab().save(os.path.join(out, f"{style}_9_prevod_tabulka.png"))
    print("snímek: 9_prevod_tabulka")
    cw.close()
    shot_read(app, win, out, style, w, h, src, model, rep)


def shot_read(app, win, out: str, style: str, w: int, h: int, src: str, model: str, rep: dict):
    """„Přečíst sken“ (volba 6a, D-065): žlutý pruh s jedním tlačítkem nad skenem, šipka u tlačítka na liště a pracovní
    kopie po čtení s „Uložit PDF s textem“. OCR-boy v CI není, proto okno dostane zprávu čtení, jakou by vydal
    (kdo četl, semafor strany, kopie PDF) – skutečné čtení zkouší tests/test_read_ui.py a test_ocrboy_real.py."""
    from PySide6.QtCore import QPoint
    from pdfboy.ui import convert_ui, ocr_ui

    def pump(n=60):
        for _ in range(n):
            app.processEvents()

    win.open_path(src)
    pump()
    for _ in range(400):
        app.processEvents()
        if not win.renderer.busy():
            break
    ocr_ui.hint(win, "find")
    pump(20)
    win.grab().save(os.path.join(out, f"{style}_13_sken_nabidka.png"))
    print("snímek: 13_sken_nabidka")
    btn = getattr(win, "read_btn", None)
    if btn is not None and btn.menu() is not None:              # co je pod šipkou u „Přečíst sken“
        btn.menu().popup(btn.mapToGlobal(QPoint(0, btn.height())))
        pump(30)
        btn.menu().grab().save(os.path.join(out, f"{style}_14_precist_sken_sipka.png"))
        btn.menu().close()
        print("snímek: 14_precist_sken_sipka")
    reading = {"strany": [{"semafor": "žlutá", "kontrola": []}], "ocrboy": {"verze": "0.7.0", "profil": "rychly"},
               "vystupy": {"pdf": src}}
    import json
    with open(model, encoding="utf-8") as f:                    # i stránky modelu ať říkají totéž co pruh nahoře
        data = json.load(f)
    for page in data.get("doc", data).get("pages", []):
        page["source"] = "ocrboy"
    shown = os.path.join(out, "model_ukazka.json")
    with open(shown, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    cw = convert_ui.open_window(win, shown, os.path.splitext(src)[0], rep, reading=reading)
    cw.force_close = True
    cw.move(0, 0)
    cw.resize(w, h)
    pump(50)
    cw.next_unsure()
    pump(20)
    cw.grab().save(os.path.join(out, f"{style}_15_precist_sken_kopie.png"))
    print("snímek: 15_precist_sken_kopie")
    cw.close()


if __name__ == "__main__":
    sys.exit(main())
