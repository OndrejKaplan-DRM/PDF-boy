"""Zátěžové měření (nespouští se s běžnými testy): python tests/bench.py [složka]
Vyrobí velké zkušební soubory (5000 stran, sken ~300 MB, A0) a změří otevření, vykreslení a paměť."""
from __future__ import annotations

import os
import resource
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pymupdf  # noqa: E402


def rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def big_scan(path: str, pages: int, dpi: int = 300):
    src = pymupdf.open()
    pg = src.new_page()
    pg.insert_htmlbox(pymupdf.Rect(50, 50, 545, 790), "<p>" + "Sken skenu skenem. " * 400 + "</p>")
    base = pg.get_pixmap(dpi=dpi, alpha=False)
    out = pymupdf.open()
    raw = bytearray(base.samples)
    seed = 1
    for n in range(pages):
        for i in range(n % 5, len(raw), 5):                    # šum: každá strana jiná a špatně komprimovatelná
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            raw[i] = (raw[i] ^ (seed >> 16)) & 0xFF if (seed >> 8) & 3 == 0 else raw[i]
        pix = pymupdf.Pixmap(base.colorspace, base.width, base.height, bytes(raw), False)
        page = out.new_page()
        page.insert_image(page.rect, pixmap=pix)
    out.save(path)
    out.close()


def main(folder: str):
    os.makedirs(folder, exist_ok=True)
    import gen_pdfs
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    os.environ["PDFBOY_CONFIG"] = os.path.join(folder, "cfg")
    from pdfboy.config import Config
    from pdfboy.ui.mainwin import MainWindow
    win = MainWindow(Config())
    win.resize(1536, 864)                                       # 1920×1080 při měřítku 125 %
    win.show()

    def settle(limit=30.0):
        t = time.perf_counter()
        while time.perf_counter() - t < limit:
            app.processEvents()
            if not win.renderer.busy():
                break
        app.processEvents()

    rows = []

    def measure(name, fn):
        t = time.perf_counter()
        out = fn()
        settle()
        rows.append((name, (time.perf_counter() - t) * 1000, rss_mb()))
        return out

    p5000 = os.path.join(folder, "5000.pdf")
    if not os.path.exists(p5000):
        gen_pdfs.big_doc(p5000, 5000)
    tab = measure("5000 stran: otevření + první strana", lambda: win.open_path(p5000))
    measure("5000 stran: skok na stranu 4999", lambda: tab.view.goto(4998))
    measure("5000 stran: organizér", lambda: win.cmd.run("view.organizer"))
    measure("5000 stran: přesun 1000 stran na začátek", lambda: tab.grid.move_rows(list(range(4000, 5000)), 0))
    measure("5000 stran: zpět do čtení", lambda: win.cmd.run("view.organizer"))
    t = time.perf_counter()
    for i in range(0, 5000, 250):
        tab.view.goto(i)
        settle()
    rows.append(("5000 stran: 20 skoků s vykreslením", (time.perf_counter() - t) * 1000, rss_mb()))
    win.close_tab(force=True)

    a0 = os.path.join(folder, "a0.pdf")
    if not os.path.exists(a0):
        gen_pdfs.mixed_doc(a0)
    tab = measure("A0: otevření", lambda: win.open_path(a0))
    tab.view.goto(3)
    measure("A0: zoom 800 %", lambda: tab.view.set_zoom(8.0))
    measure("A0: zoom 3200 %", lambda: tab.view.set_zoom(32.0))
    t = time.perf_counter()
    vb = tab.view.verticalScrollBar()
    for _ in range(30):
        vb.setValue(vb.value() + 400)
        settle()
    rows.append(("A0 při 3200 %: 30 posunů", (time.perf_counter() - t) * 1000, rss_mb()))
    win.close_tab(force=True)

    scan = os.path.join(folder, "sken300.pdf")
    if not os.path.exists(scan):
        t = time.perf_counter()
        big_scan(scan, 40)
        print(f"(výroba skenu {os.path.getsize(scan) / 1e6:.0f} MB: {time.perf_counter() - t:.0f} s)")
    size = os.path.getsize(scan) / 1e6
    tab = measure(f"sken {size:.0f} MB: otevření + první strana", lambda: win.open_path(scan))
    t = time.perf_counter()
    for i in range(1, 12):
        tab.view.goto(i)
        settle()
    rows.append((f"sken {size:.0f} MB: 11 stran po sobě", (time.perf_counter() - t) * 1000, rss_mb()))
    measure(f"sken {size:.0f} MB: organizér (miniatury viditelných)", lambda: win.cmd.run("view.organizer"))
    win.close_tab(force=True)

    print(f"\n{'měření':<52}{'ms':>9}{'paměť MB':>10}")
    for name, ms, mem in rows:
        print(f"{name:<52}{ms:>9.0f}{mem:>10.0f}")
    win.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pdfboy-bench")
