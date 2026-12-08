"""OCR: části bez rozpoznávání (geometrie, rozvržení, opravy jednotek, semafor) běží vždy;
zkoušky se skutečným čtením jen tam, kde jsou jazyková data (python packaging/get_tessdata.py)."""
import math
import os
import subprocess
import sys

import pymupdf
import pytest

from pdfboy.core import ocr, ocr_layout, ocr_out

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
needs_data = pytest.mark.skipif(not ocr.languages(), reason="chybí ocr/tessdata (python packaging/get_tessdata.py)")
W = ocr.Word


def test_fix_units_and_suspicious():
    assert ocr.fix_units("mmol/1") == ("mmol/l", False)
    assert ocr.fix_units("umol/1") == ("µmol/l", False)
    assert ocr.fix_units("µkat/|") == ("µkat/l", False)
    assert ocr.fix_units("1079/1.") == ("10^9/l.", True)            # nejistá oprava se hlásí
    assert ocr.fix_units("138/84") == ("138/84", False)             # tlak není jednotka
    assert ocr.fix_units("24/1") == ("24/1", False)
    assert ocr.suspicious("g/1") and ocr.suspicious("Sod1k") and ocr.suspicious("5|4")
    assert not ocr.suspicious("5,4") and not ocr.suspicious("mmol/l") and not ocr.suspicious("100mg") and not ocr.suspicious("10^9/l")


def test_disagreements_ignore_punctuation_and_find_changes():
    first = [("Sodík", 10, 10, 60, 22), ("141", 80, 10, 110, 22), ("mmol/l", 130, 10, 190, 22), ("navíc", 10, 40, 60, 52)]
    second = [("Sodík,", 8, 8, 48, 18), ("147", 64, 8, 88, 18), ("mmol/l]", 104, 8, 152, 18)]
    bad = ocr.disagreements(first, second, 0.8)
    assert bad == {1: "147", 3: ""}


def test_cross_check_tolerates_different_word_splitting():
    first = [("138/84", 10, 10, 70, 22), ("Sodík", 100, 10, 150, 22), ("141", 170, 10, 200, 22), ("sám", 10, 40, 40, 52)]
    second = [("138", 10, 10, 34, 22), ("/", 38, 10, 44, 22), ("84", 48, 10, 70, 22), ("Sodik", 101, 11, 149, 21), ("141,", 170, 10, 204, 22)]
    assert ocr.cross_check(first, second) == {1: "Sodik", 3: ""}


def test_second_engine_is_dropped_when_it_fails_or_disagrees_wholesale(monkeypatch):
    from PIL import Image
    words = [(f"slovo{i}", 20 + 60 * (i % 8), 20 + 30 * (i // 8), 70 + 60 * (i % 8), 40 + 30 * (i // 8)) for i in range(24)]
    page = Image.new("RGB", (600, 400), "white")

    def fake(mode):
        def read(gray, lang, engine="tess"):
            k = gray.width / 600
            if engine == "tess":
                return [(t, x0 * k, y0 * k, x1 * k, y1 * k) for t, x0, y0, x1, y1 in words]
            if mode == "crash":
                raise OSError("motor není")
            if mode == "garbage":
                return [("xx", x0, y0, x1, y1) for _t, x0, y0, x1, y1 in words]
            return [(("jinak" if i == 3 else t), x0, y0, x1, y1) for i, (t, x0, y0, x1, y1) in enumerate(words)]
        return read

    for mode, engines, flagged in (("crash", ("tess",), 0), ("garbage", ("tess",), 0), ("one", ("tess", "win"), 1)):
        monkeypatch.setattr(ocr, "read", fake(mode))
        res = ocr.recognize_image(page, 300, lang="ces", engs=("tess", "win"), fixed=True)
        assert res.engines == engines and sum("neshoda" in w.flags for w in res.words) == flagged
        assert len(res.words) == 24 and (mode == "one" or any("druhý motor" in n for n in res.notes))


@pytest.mark.skipif(os.name != "nt", reason="OCR z Windows")
def test_windows_engine_reads_a_page():
    """Druhý motor: čtení přes Windows.Media.Ocr (v CI je k dispozici jen angličtina)."""
    from PIL import Image

    from pdfboy.core import ocr_win
    if not ocr_win.available("eng"):
        pytest.skip("Windows nemá rozpoznávání pro angličtinu")
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 100), "The quick brown fox jumps over 12,5 lazy dogs.", fontsize=14)
    pix = doc[0].get_pixmap(dpi=200, alpha=False)
    words = ocr_win.read(Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L"), "eng")
    text = " ".join(w[0] for w in words)
    assert "quick" in text and "brown" in text and all(w[3] > w[1] and w[4] > w[2] for w in words)
    fox = next(w for w in words if w[0] == "fox")
    assert abs((fox[2] + fox[4]) / 2 * 72 / 200 - 96) < 8           # poloha slova sedí (řádek textu je u y = 100 bodů)


def test_to_page_inverts_rotation():
    for ang in (11.0, -7.0, 90.0, 180.0, 270.0):
        w1, h1 = 400.0, 300.0
        r = math.radians(ang)
        w2, h2 = abs(w1 * math.cos(r)) + abs(h1 * math.sin(r)), abs(w1 * math.sin(r)) + abs(h1 * math.cos(r))
        dx, dy = 102 - w1 / 2, 52 - h1 / 2
        x, y = dx * math.cos(r) + dy * math.sin(r) + w2 / 2, -dx * math.sin(r) + dy * math.cos(r) + h2 / 2
        res = ocr.PageResult([], (w2, h2), [(ang, w1, h1, w2, h2)], 1.0)
        bx, by = res.to_page(x, y)
        assert abs(bx - 102) < 0.01 and abs(by - 52) < 0.01


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
@pytest.mark.parametrize("ang", [0.0, 11.0, 90.0, 268.5])
def test_text_layer_lands_where_the_word_is(ang, rot):
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    page.set_rotation(rot)
    pw, ph = page.rect.width, page.rect.height
    r = math.radians(ang)
    w2, h2 = abs(pw * math.cos(r)) + abs(ph * math.sin(r)), abs(pw * math.sin(r)) + abs(ph * math.cos(r))
    tx, ty = 0.3 * pw, 0.4 * ph
    dx, dy = tx - pw / 2, ty - ph / 2
    cx, cy = dx * math.cos(r) + dy * math.sin(r) + w2 / 2, -dx * math.sin(r) + dy * math.cos(r) + h2 / 2
    res = ocr.PageResult([W("Slovo", cx - 20, cy - 5, cx + 20, cy + 5)], (w2, h2), [(ang, pw, ph, w2, h2)] if ang else [], 1.0)
    assert ocr_out.add_layer(page, res) == 1
    hit = pymupdf.open("pdf", doc.tobytes())[0].search_for("Slovo")[0]
    assert abs((hit.x0 + hit.x1) / 2 - tx) < 5 and abs((hit.y0 + hit.y1) / 2 - ty) < 5
    assert "Slovo" in pymupdf.open("pdf", doc.tobytes())[0].get_text()


def _line(y, items):
    return [W(t, x, y, x + 5.5 * len(t), y + 9) for x, t in items]


def test_layout_two_columns_and_loose_table():
    words = _line(40, [(60, "Nadpis"), (100, "přes"), (130, "oba"), (155, "sloupce"), (200, "dohromady"), (270, "je"), (290, "tady"), (320, "nahoře")])
    for i in range(6):
        y = 70 + i * 14
        words += _line(y, [(60, f"levý{i}"), (95, "sloupec"), (140, "má"), (160, "dlouhé"), (200, "řádky")])
        words += _line(y, [(320, f"pravý{i}"), (360, "sloupec"), (405, "taky"), (435, "dlouhé"), (475, "řádky")])
    text = ocr_layout.page_text(ocr.PageResult(words, (595, 842)))
    assert text.index("levý5") < text.index("pravý0") and text.startswith("Nadpis")
    rows = [_line(100 + i * 14, [(60, name), (220, str(n)), (300, price)]) for i, (name, n, price) in
            enumerate([("Položka", "Ks", "Cena"), ("Úklid", 4, "1250,00"), ("Odvoz", 2, "890,50"), ("Revize", 6, "145,00")])]
    table = ocr_layout.page_tables(ocr.PageResult([w for r in rows for w in r], (595, 842)))
    assert table == [[["Položka", "Ks", "Cena"], ["Úklid", "4", "1250,00"], ["Odvoz", "2", "890,50"], ["Revize", "6", "145,00"]]]


def test_grade_follows_uncertainty():
    def page(n_bad, num_bad=False, unread=0.0, stamps=0):
        ws = [W(f"slovo{i}"[:5] + "a", 10 * i, 10, 10 * i + 8, 20) for i in range(100)]
        for w in ws[:n_bad]:
            w.flags.add("nestabilní")
        if num_bad:
            ws.append(W("5,4", 500, 10, 520, 20, "text", {"číslo", "podezřelé"}))
        r = ocr.PageResult(ws, (595, 842), unread=unread)
        r.stamps = stamps
        return ocr_out.grade(r)[0]
    assert page(0) == "zelená" and page(3) == "zelená"
    assert page(8) == "žlutá" and page(0, num_bad=True) == "žlutá" and page(0, stamps=1) == "žlutá" and page(0, unread=0.05) == "žlutá"
    assert page(30) == "červená" and page(0, unread=0.5) == "červená"


def test_window_start_does_not_load_ocr():
    """Okno aplikace nesmí při startu načíst rozpoznávání, Pillow, numpy ani OpenCV (start by se zpomalil; D-015, D-040)."""
    code = ("import sys, os; os.environ['QT_QPA_PLATFORM']='offscreen'; import pdfboy.app, pdfboy.ui.mainwin; "
            "bad=[m for m in sys.modules if m in ('PIL','numpy','cv2') or m.startswith('pdfboy.core.ocr') or m.startswith('winrt')]; "
            "print(bad); sys.exit(1 if bad else 0)")
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "src"))
    assert subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True).returncode == 0


# ---------- se skutečným čtením ----------
def _case(kind, damage, font="patkové"):
    import ocr_cases
    for name, k, f, d, truth, doc in ocr_cases.cases():
        if kind in k and f == font and damage in d:
            return truth, doc
    raise KeyError((kind, damage))


@needs_data
def test_clean_scan_reads_text_table_and_stamp(tmp_path):
    truth, doc = _case("zpráva", "čistý")
    src = str(tmp_path / "sken.pdf")
    doc.save(src)
    before = open(src, "rb").read()
    rep = ocr_out.run(src, out_pdf=str(tmp_path / "sken (ocr).pdf"), out_txt=str(tmp_path / "t.txt"), out_csv=str(tmp_path / "csv"))
    assert open(src, "rb").read() == before                        # originál beze změny
    text = open(rep["vystupy"]["txt"], encoding="utf-8-sig").read()
    assert "sinusový rytmus" in text and "2026/004718" in text and "12345678" in text
    assert "Glukóza;5,4;mmol/l;3,9-5,6" in open(rep["vystupy"]["csv"][0], encoding="utf-8-sig").read()
    page = rep["strany"][0]
    assert page["semafor"] == "žlutá" and page["pocty"]["razitek"] == 1  # razítko je vždy ke kontrole
    out = pymupdf.open(rep["vystupy"]["pdf"])
    assert "OCR" in out.metadata["keywords"] and out[0].search_for("troponin")
    assert out[0].get_images() and out[0].get_pixmap(dpi=40).samples == pymupdf.open(src)[0].get_pixmap(dpi=40).samples   # obraz stejný
    again = ocr_out.run(src, out_pdf=str(tmp_path / "sken (ocr).pdf"))
    assert again["vystupy"]["pdf"] != rep["vystupy"]["pdf"]         # existující výstup se nepřepíše


@needs_data
@pytest.mark.parametrize("damage", ["sklon 11", "na boku", "vzhůru"])
def test_turned_scans_are_straightened_and_searchable(tmp_path, damage):
    truth, doc = _case("vyúčtování", damage)
    src = str(tmp_path / "s.pdf")
    doc.save(src)
    rep = ocr_out.run(src, out_pdf=str(tmp_path / "o.pdf"), careful=False)
    page = pymupdf.open(rep["vystupy"]["pdf"])[0]
    hits = page.search_for("10 735,20") or page.search_for("735,20")
    assert hits
    pix = page.get_pixmap(clip=hits[0], dpi=100, colorspace=pymupdf.csGRAY)
    assert sum(1 for v in pix.samples if v < 128) > 0.05 * len(pix.samples)   # nález leží na inkoustu
    assert "Zimní údržba chodníku" in page.get_text()


@needs_data
def test_pages_with_text_are_left_alone_and_images_on_them_are_read(tmp_path):
    import ocr_cases
    sheet = ocr_cases.dopis("serif")
    src = str(tmp_path / "text.pdf")
    sheet.doc.save(src)
    assert ocr_out.run(src, out_pdf=str(tmp_path / "o.pdf"))["strany"] == []      # jen text: nic k rozpoznání
    pix = ocr_cases.formular("serif").doc[0].get_pixmap(dpi=150, clip=pymupdf.Rect(50, 40, 545, 230))
    page = sheet.doc[0]
    page.insert_image(pymupdf.Rect(55, 520, 545, 706), pixmap=pix)                 # do textové stránky vložený obrázek s textem
    mixed = str(tmp_path / "mixed.pdf")
    sheet.doc.save(mixed)
    rep = ocr_out.run(mixed, out_pdf=str(tmp_path / "m.pdf"), careful=False)
    text = pymupdf.open(rep["vystupy"]["pdf"])[0].get_text()
    assert "Vzorová Marie" in text and text.count("Odvoz odpadu") == 1          # přibyl jen text z obrázku


# ---------- okno ----------
@pytest.fixture()
def owin(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from pdfboy.config import Config
    from pdfboy.ui import dialogs, style
    from pdfboy.ui.mainwin import MainWindow
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.resize(1100, 760)
    w.show()
    dialogs.confirm_hook = lambda title, text: True
    yield app, w
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None
    dialogs.ask_hook = None


def _wait(app, cond, seconds=150):
    import time
    end = time.time() + seconds
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.02)
    return cond()


@needs_data
def test_window_offers_ocr_only_when_it_helps_and_runs_it_in_background(owin, tmp_path, pdfs):
    from pdfboy.ui import dialogs, ocr_ui
    app, win = owin
    truth, doc = _case("vyúčtování", "sklon 3")
    scan = str(tmp_path / "sken.pdf")
    doc.save(scan)
    win.open_path(scan)
    assert not win.ocr_bar.isVisible()                             # po otevření skenu se samo nic neděje
    win.cmd.run("edit.find")
    win.findbar.edit.setText("strana")
    win.find_start()
    assert win.ocr_bar.isVisible() and "sken bez textu" in win.ocr_bar.label.text()
    win.open_path(pdfs["text"])
    assert not win.ocr_bar.isVisible()                             # dokument s textem: nic nenabízet
    win.tabs.setCurrentIndex(0)
    assert win.ocr_bar.isVisible()
    dialogs.ask_hook = lambda title, fields: {"scope": "all", "pdf": True, "txt": True, "csv": True, "careful": False}
    win.cmd.run("tool.ocr")
    assert win.ocr_job is not None and win.ocr_bar.action.text() == "Zrušit"
    assert _wait(app, lambda: win.ocr_job is None)
    rep = win.ocr_last
    assert os.path.isfile(rep["vystupy"]["pdf"]) and rep["vystupy"]["pdf"].endswith("(ocr).pdf")
    assert "10 735,20" in open(rep["vystupy"]["txt"], encoding="utf-8-sig").read()
    assert any("Odvoz odpadu;2;890,50;1 781,00" in open(f, encoding="utf-8-sig").read() for f in rep["vystupy"]["csv"])
    dlg = win.ocr_result
    assert dlg.isVisible() and not dlg.isModal() and dlg.tree.topLevelItemCount() == 1
    dlg.close()
    win.cmd.run("tool.ocr")
    assert win.ocr_job is not None
    ocr_ui.cancel(win)
    assert _wait(app, lambda: win.ocr_job is None, 20)
    assert len([f for f in os.listdir(tmp_path) if f.endswith(".pdf")]) == 2      # zrušení nic neuložilo
