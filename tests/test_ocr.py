"""OCR: části bez rozpoznávání (geometrie, rozvržení, opravy jednotek, semafor) běží vždy;
zkoušky se skutečným čtením jen tam, kde jsou jazyková data (python packaging/get_tessdata.py)."""
import math
import os
import shutil
import subprocess
import sys

import pymupdf
import pytest
from PIL import Image

from pdfboy.core import docinfo, ocr, ocr_layout, ocr_out
from uihelp import wait

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.slow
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


def test_compare_ignores_punctuation_splitting_and_lost_diacritics():
    from pdfboy.core import ocr_vote as vote
    first = [("Sodík", 10, 10, 60, 22), ("141", 80, 10, 110, 22), ("mmol/l", 130, 10, 190, 22), ("navíc", 10, 40, 60, 52),
             ("138/84", 200, 10, 260, 22), ("Hrubý", 280, 10, 330, 22), ("Zdravotní", 10, 70, 90, 82), ("72,0", 280, 40, 320, 52)]
    second = [("Sodík,", 11, 11, 59, 21), ("147", 81, 11, 109, 21), ("mmol/l]", 131, 11, 189, 21),
              ("138", 200, 11, 224, 21), ("/", 228, 11, 234, 21), ("84", 238, 11, 260, 21), ("Hruby", 281, 11, 329, 21),
              ("Zdravotní", 11, 71, 89, 81), ("Zdrav...", 12, 80, 60, 92), ("72.0", 281, 41, 319, 51)]
    # „Zdrav…“ z dalšího řádku leží středem mimo pruh slova, „Hruby“ jen ztratilo čárku, „navíc“ druhé čtení nepřečetlo
    assert vote.compare(first, second) == {1: "147", 3: "", 7: "72.0"}
    assert vote.compare(first, second, strict=True) == {1: "147", 3: "", 5: "Hruby", 7: "72.0"}   # pro pojistku motoru háčky platí


def test_referee_decides_by_majority_not_by_veto(monkeypatch):
    from PIL import Image
    from pdfboy.core import ocr_vote as vote
    first = [("slevy", 10, 10, 60, 30), ("26 985", 100, 10, 150, 30), ("6d", 200, 10, 220, 30), ("Sodík", 300, 10, 350, 30)]
    second = [("stew", 10, 10, 60, 30), ("26 935", 100, 10, 150, 30), ("Sodik", 301, 11, 349, 29)]
    asked = []

    def fake_referee(gray, words, picks, read, others):            # rozhodčí čtení sporných slov
        asked.extend(picks)
        return dict(zip(picks, ["slevy", "26 935", "8d"]))
    monkeypatch.setattr(vote, "referee", fake_referee)
    res = vote.decide(first, second, Image.new("L", (400, 60), 255), None)
    assert asked == [0, 1, 2]                                      # „Sodik“ jen bez čárky: nespor
    assert res[0] == ("ok", "slevy", "stew")                       # slabší čtení samo nic nezpochybní
    assert res[1] == ("oprava", "26 935", "26 985")                # druhé a rozhodčí čtení proti prvnímu
    assert res[2][0] == "sporné"                                   # každé čtení jinak


def test_referee_sheet_reads_each_disputed_word_alone():
    from PIL import Image, ImageDraw, ImageFont
    from pdfboy.core import ocr, ocr_vote as vote
    if not ocr.languages():
        pytest.skip("chybí jazyková data OCR")
    img = Image.new("L", (900, 200), 255)
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("DejaVuSans.ttf", 30)
    except OSError:
        f = ImageFont.load_default()
    d.text((20, 20), "Zdravotní odvod 1 245", fill=0, font=f)
    d.text((20, 62), "Příplatek osobní", fill=0, font=f)
    words = [(t, x0, y0, x1, y1) for t, x0, y0, x1, y1 in ocr.read(img, ocr.default_lang())]
    pick = [i for i, w in enumerate(words) if w[0].startswith("Zdrav") or w[0] == "1"]
    got = vote.referee(img, words, pick, lambda sheet: ocr.read(sheet, ocr.default_lang()), [tuple(w[1:5]) for w in words])
    assert any(v.startswith("Zdravotn") for v in got.values()) and not any("Příplatek" in v for v in got.values())


def test_second_engine_is_dropped_when_it_fails_or_disagrees_wholesale(monkeypatch):
    from PIL import Image
    words = [(f"slovo{chr(97 + i)}", 20 + 60 * (i % 8), 20 + 30 * (i // 8), 70 + 60 * (i % 8), 40 + 30 * (i // 8)) for i in range(24)]
    page = Image.new("RGB", (600, 400), "white")

    def fake(mode):
        def read(gray, lang, engine="tess"):
            k = gray.width / 600
            if abs(gray.width / gray.height - 1.5) > 0.02:
                return []                                          # kontaktní arch rozhodčího čtení: nic nepřečte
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


def test_text_layer_keeps_one_font_size_per_line_and_the_word_widths():
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=300)
    words = [W("Hrubý", 20, 50, 70, 62), W("příjem", 75, 51, 135, 64), W("26", 300, 50, 320, 61), W("985", 325, 50, 350, 61),
             W("Odvody", 20, 80, 80, 92), W("4", 300, 80, 308, 91), W("NADPIS", 20, 120, 200, 146)]
    res = ocr.PageResult(words, (500, 300), [], 1.0)
    assert ocr_out.add_layer(page, res) == len(words)
    spans = [sp for b in pymupdf.open("pdf", doc.tobytes())[0].get_text("dict")["blocks"] for ln in b.get("lines", [])
             for sp in ln["spans"]]
    tall = {sp["text"].strip(): round(sp["bbox"][3] - sp["bbox"][1], 1) for sp in spans if sp["text"].strip()}
    top = {sp["text"].strip(): round(sp["bbox"][1], 1) for sp in spans if sp["text"].strip()}
    assert tall["Hrubý"] == tall["příjem"] == tall["26"] == tall["985"] == tall["Odvody"] == tall["4"]   # jedna výška textu
    assert top["Hrubý"] == top["příjem"] == top["26"] == top["985"]                                  # společné účaří řádku
    assert tall["NADPIS"] > 1.5 * tall["Hrubý"]                                                     # nadpis zůstane větší
    p2 = pymupdf.open("pdf", doc.tobytes())[0]
    for w in words:                                                # šířka slova sedí na obraz
        hit = p2.search_for(w.text)[0]
        assert abs(hit.x0 - w.x0) < 2 and abs(hit.x1 - w.x1) < 2, w.text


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
    """Okno aplikace nesmí při startu načíst rozpoznávání, Pillow, numpy ani OpenCV (start by se zpomalil; D-015, D-040)
    a nehledá sourozence ze sady Boy ani zástupce v „Odeslat do“ (až při použití)."""
    code = ("import sys, os; os.environ['QT_QPA_PLATFORM']='offscreen'; import pdfboy.app, pdfboy.ui.mainwin; "
            "bad=[m for m in sys.modules if m in ('PIL','numpy','cv2','pdfboy.core.suite','pdfboy.core.sendto') "
            "or m.startswith('pdfboy.core.ocr') or m.startswith('winrt')]; "
            "print(bad); sys.exit(1 if bad else 0)")
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "src"))
    assert subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, encoding="utf-8", errors="replace").returncode == 0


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
    pix = page.get_pixmap(clip=hits[0] * page.rotation_matrix, dpi=100, colorspace=pymupdf.csGRAY)   # nález je v neotočených
    assert sum(1 for v in pix.samples if v < 128) > 0.05 * len(pix.samples)   # nález leží na inkoustu
    assert "Zimní údržba chodníku" in page.get_text()
    if damage != "sklon 11":                                       # v kopii je strana otočená, aby se četla
        assert rep["otoceno"] == [1]
        first = [ln for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])][0]
        m, (dx, dy) = page.rotation_matrix, first["dir"]           # směr řádku tak, jak je strana zobrazená
        assert dx * m.a + dy * m.c > 0.99                          # text jde zleva doprava, ne vzhůru nohama
        assert not docinfo.layer_quality(page)                     # vlastní vrstvu nehlásit jako rozbitou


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
def owin(app, win):
    return app, win


@needs_data
def test_window_offers_ocr_only_when_it_helps_and_runs_it_in_background(owin, tmp_path, pdfs):
    from pdfboy.ui import dialogs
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
    from pdfboy.ui import ocr_live
    got, orig = [], ocr_live.LiveRead.words
    ocr_live.LiveRead.words = lambda self, boxes: (got.append((self.page, len(boxes))), orig(self, boxes))[1]
    try:
        win.cmd.run("tool.ocr")
        assert win.ocr_job is not None and win.ocr_bar.action.text() == "Zrušit"
        assert wait(app, lambda: win.ocr_job is None)
    finally:
        ocr_live.LiveRead.words = orig
    assert got and got[0][0] == 0 and got[0][1] > 20               # čtecí rámeček dostal přečtená slova první strany
    live = getattr(win.tab().view, "live", None)
    assert live is None or live.ending                             # po konci dojede a zmizí
    rep = win.ocr_last
    assert os.path.isfile(rep["vystupy"]["pdf"]) and rep["vystupy"]["pdf"].endswith("(ocr).pdf")
    assert "10 735,20" in open(rep["vystupy"]["txt"], encoding="utf-8-sig").read()
    assert any("Odvoz odpadu;2;890,50;1 781,00" in open(f, encoding="utf-8-sig").read() for f in rep["vystupy"]["csv"])
    dlg = win.ocr_result
    assert dlg.isVisible() and not dlg.isModal() and dlg.tree.topLevelItemCount() == 1
    dlg.close()
    win.cmd.run("tool.ocr")
    assert win.ocr_job is not None
    from pdfboy.ui import job
    job.cancel(win)
    assert wait(app, lambda: win.ocr_job is None, 20)
    assert len([f for f in os.listdir(tmp_path) if f.endswith(".pdf")]) == 2      # zrušení nic neuložilo


@needs_data
def test_reads_from_a_folder_with_czech_letters(tmp_path, monkeypatch):
    """Program rozbalený třeba do „Stažené soubory“. V Linuxu projde vždycky, ve Windows do 0.21 čtení skončilo chybou."""
    folder = tmp_path / "Příkladné složky – ěščřž"
    folder.mkdir()
    for name in ("ces.traineddata", "eng.traineddata"):
        source = os.path.join(ocr.tessdata_dir(), name)
        if os.path.isfile(source):
            shutil.copy(source, folder / name)
    monkeypatch.setenv("PDFBOY_TESSDATA", str(folder))
    d = pymupdf.open()
    d.new_page(width=300, height=80).insert_text((20, 45), "Smlouva 2026", fontsize=24)
    pix, here = d[0].get_pixmap(dpi=300, colorspace=pymupdf.csGRAY), os.getcwd()
    words = [w[0] for w in ocr.read(Image.frombytes("L", (pix.width, pix.height), pix.samples), "ces")]
    assert "Smlouva" in words and "2026" in words and os.getcwd() == here
