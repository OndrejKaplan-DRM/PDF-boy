"""OCR přes OCR-boy (rozhodnutí 1a): adaptér `core/ocrboy*.py` proti napodobenině OCR-boy (tests/fake_ocrboy.py).

Napodobenina mluví stejným protokolem a zapisuje MODEL.json podle smlouvy 1, ale nic nečte – slova bere z pravdy,
kterou test zná na bod přesně (tests/boy_cases.py). Zkouší se proto to, co je práce PDF-boy: textová vrstva kopie leží
na slovech, zpráva a semafor, text a CSV, chyby a úklid. Skutečný OCR-boy: tests/test_ocrboy_real.py."""
import json
import os
import subprocess
import sys
import tempfile
import time

import boy_cases
import pymupdf
import pytest

from pdfboy.core import docinfo, ocrboy, ocrboy_out
from pdfboy.core import ocrboy_page as bpage

SPUSTIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "spustit.py")


def run(boy, src, tmp_path, **kw):
    out = str(tmp_path / "kopie.pdf")
    phases = []
    rep = ocrboy_out.run(src, out_pdf=out, out_txt=str(tmp_path / "text.txt"), out_csv=str(tmp_path / "csv"),
                         phase=lambda text, **d: phases.append((text, d)), **kw)
    return rep, phases


# ---------- textová vrstva leží na slovech ----------
@pytest.mark.parametrize("variant", boy_cases.VARIANTS)
def test_layer_lands_on_words(boy, tmp_path, variant):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, variant)
    boy.truth(truth)
    rep, _ph = run(boy, src, tmp_path)
    assert rep["motory"] == ["ocr-boy"] and rep["ocrboy"]["smlouva"] == 1 and rep["ocrboy"]["profil"] == "rychly"
    err = boy_cases.layer_errors(rep["vystupy"]["pdf"], truth)[0]
    assert err["chybi"] == 0 and err["ve_vrstve"] == err["slov"], err
    assert err["max"] < 2.0, err                                   # body; řádek má ~13 bodů
    page = pymupdf.open(rep["vystupy"]["pdf"])[0]
    turn = boy_cases.OCR_TURN.get(variant, 0)
    assert page.rotation == (360 - turn) % 360                     # sken naležato nebo vzhůru nohama je v kopii otočený ke čtení
    assert rep["otoceno"] == ([1] if turn else [])
    assert docinfo.own_layer(page)
    # zobrazeně se první řádek čte zleva doprava na jedné výšce
    first = [w for w in page.get_text("words")][:5]
    shown = [pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) * page.rotation_matrix for w in first]
    assert [w[4] for w in first] == ["Zkušební", "stránka", "pro", "sadu", "Boy"]
    slant = {"sklon3": 0.06, "sklon-7": 0.13, "foto": 0.08}.get(variant, 0.0)      # šikmý sken zůstává šikmý: řádek stoupá s ním
    span = shown[-1].x - shown[0].x
    assert all(b.x > a.x for a, b in zip(shown, shown[1:])) and max(p.y for p in shown) - min(p.y for p in shown) < 4 + slant * span
    # hledání najde slovo tam, kde je vidět
    hit = page.search_for("Faktura")
    want = next(w for row in truth["strany"][0]["radky"] for w in row if w["text"] == "Faktura")
    assert hit and abs((hit[0].x0 + hit[0].x1) / 2 - want["stred"][0]) < 3 and abs((hit[0].y0 + hit[0].y1) / 2 - want["stred"][1]) < 3


@pytest.mark.parametrize("variant,rotate", [("otoceny90", 90), ("otoceny270", 270), ("otoceny180", 180), ("cisty", 90)])
def test_layer_on_pages_with_rotate_entry(boy, tmp_path, variant, rotate):
    """Stránka s /Rotate: OCR-boy dává rámečky v bodech zobrazené stránky, TextWriter píše do neotočené – vrstva
    přesto musí ležet na slovech (chyba nalezená 2026-12-11 na skutečném OCR-boy: slova mimo stránku)."""
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, variant)
    doc = pymupdf.open(src)
    doc[0].set_rotation(rotate)
    doc.saveIncr()
    m, shown = doc[0].rotation_matrix, doc[0].rect
    doc.close()
    tp = truth["strany"][0]
    seen = {"otisk": tp["otisk"], "otoceni": 0 if variant != "cisty" else 90, "radky": []}   # co OCR-boy vidí: zobrazenou stránku
    for row in tp["radky"]:
        out = []
        for w in row:
            pts = [pymupdf.Point(w["quad"][k], w["quad"][k + 1]) * m for k in (0, 2, 4, 6)]
            out.append({"text": w["text"], "quad": [v for p in pts for v in (p.x, p.y)]})
        seen["radky"].append(out)
    boy.pages({"*": dict(boy_cases.contract_page(seen), rozmer=[shown.width, shown.height])})
    rep, _ph = run(boy, src, tmp_path)
    err = boy_cases.layer_errors(rep["vystupy"]["pdf"], truth)[0]
    assert err["chybi"] == 0 and err["max"] < 2.0, err
    page = pymupdf.open(rep["vystupy"]["pdf"])[0]
    first = page.get_text("words")[:5]
    disp = [pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) * page.rotation_matrix for w in first]
    assert all(b.x > a.x for a, b in zip(disp, disp[1:])) and max(p.y for p in disp) - min(p.y for p in disp) < 8


# ---------- zpráva, semafor, text, tabulky ----------
def test_report_grades_and_text(boy, tmp_path):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "cisty", pages=3)
    pages = {tp["otisk"]: boy_cases.contract_page(tp) for tp in truth["strany"]}
    a, b, c = (pages[tp["otisk"]] for tp in truth["strany"])
    a.update(boy_cases.contract_page(truth["strany"][0], unsure=("12", "žluťoučký"), hand=("Faktura",)))
    a["znacky"] = [{"box": [400, 600, 500, 660], "druh": "stamp"}]
    a["kontroly"] = [{"druh": "součet", "ok": True, "text": "12 345,60"}, {"druh": "IČO", "ok": False, "text": "12345678"}]
    a["kroky"] = ["zvětšeno ×1.33", "sklon +1.20° narovnán"]
    c["radky"] = c["radky"][:1]
    c["radky"][0]["slova"] = c["radky"][0]["slova"][:2]            # skoro prázdná strana
    boy.pages(pages)
    rep, phases = run(boy, src, tmp_path)
    p1, p2, p3 = rep["strany"]
    assert [p["strana"] for p in rep["strany"]] == [1, 2, 3]
    assert p1["semafor"] == "žlutá" and p2["semafor"] == "zelená" and p3["semafor"] == "červená"
    assert "čísel ke kontrole: 1" in p1["proc"] and "razítka nebo podpisy: 1" in p1["proc"] and "rukopis: 1" in p1["proc"]
    assert "kontrol, které nesedí: 1" in p1["proc"]
    assert p1["pocty"]["nejistych"] == 3 and p1["pocty"]["nejistych_cisel"] == 1 and p1["pocty"]["razitek"] == 1
    check = {c["text"]: c for c in p1["kontrola"]}
    assert set(check) == {"12", "žluťoučký", "Faktura"} and check["12"]["cislo"] and not check["Faktura"]["cislo"]
    assert check["žluťoučký"]["jinak"] == "Xluťoučký" and "motory" in check["žluťoučký"]["proc"][0]
    assert check["Faktura"]["proc"][0].startswith("možná rukopis")
    assert len(check["12"]["rect"]) == 4 and check["12"]["rect"][2] > check["12"]["rect"][0]
    notes = " | ".join(p1["poznamky"])
    assert "sklon +1.20° narovnán" in notes and "zvětšeno" not in notes and "kontrola nesedí: IČO 12345678" in notes
    assert "na stránce se nepodařilo přečíst skoro nic" in p3["proc"]
    text = open(rep["vystupy"]["txt"], encoding="utf-8-sig").read()
    assert "=== Strana 1 – semafor: žlutá" in text and "Příliš žluťoučký kůň úpěl ďábelské ódy a pak ještě jednou." in text
    assert "--- ke kontrole: " in text and "žluťoučký (jiné čtení: Xluťoučký)" in text
    assert text.index("=== Strana 2") < text.index("Poslední řádek stránky končí tečkou. [1]") < text.index("=== Strana 3")
    # průběh pro okno: strany, řádky s rámečky v bodech stránky, na konci všechna slova
    names = [t for t, _d in phases]
    assert names.count("strana") == 3 and "řádek" in names and "zapisuji prohledávatelnou kopii" in names
    line = next(d for t, d in phases if t == "řádek")
    assert line["boxy"] and len(line["boxy"][0]) == 5 and 0 < line["boxy"][0][0] < 595 and 0 < line["boxy"][0][1] < 842


def test_tables_go_to_csv_and_text_as_rows(boy, tmp_path):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "cisty")
    page = boy_cases.contract_page(truth["strany"][0])
    second, third = page["radky"][1], page["radky"][2]
    box = [min(second["box"][0], third["box"][0]), second["box"][1], max(second["box"][2], third["box"][2]), third["box"][3]]
    page["tabulky"] = [{"box": box, "radku": 2, "sloupcu": 3, "linky": True, "bunky": [
        {"r": 0, "c": 0, "rs": 1, "cs": 1, "box": box, "text": "Položka"}, {"r": 0, "c": 1, "rs": 1, "cs": 1, "box": box, "text": "Kusů"},
        {"r": 0, "c": 2, "rs": 1, "cs": 1, "box": box, "text": "Cena"}, {"r": 1, "c": 0, "rs": 1, "cs": 1, "box": box, "text": "Odvoz  odpadu"},
        {"r": 1, "c": 1, "rs": 1, "cs": 1, "box": box, "text": "2"}, {"r": 1, "c": 2, "rs": 1, "cs": 1, "box": box, "text": "1 781,00"}]}]
    boy.pages({"*": page})
    rep, _ph = run(boy, src, tmp_path)
    assert rep["strany"][0]["tabulek"] == 1 and len(rep["vystupy"]["csv"]) == 1
    assert os.path.basename(rep["vystupy"]["csv"][0]) == "strana-001-tabulka-1.csv"
    with open(rep["vystupy"]["csv"][0], encoding="utf-8-sig", newline="") as f:
        assert f.read() == "Položka;Kusů;Cena\r\nOdvoz odpadu;2;1 781,00\r\n"          # středníky a CRLF: Excel otevře poklepáním
    text = open(rep["vystupy"]["txt"], encoding="utf-8-sig").read().splitlines()
    assert text[1] == "Zkušební stránka pro sadu Boy" and text[2] == "Položka\tKusů\tCena" and text[3] == "Odvoz odpadu\t2\t1 781,00"
    assert text[4].startswith("Druhý odstavec")                    # řádky tabulky se neopakují jako věty


def test_line_fit_handles_slope_descenders_and_single_words():
    """Smlouva dává osově rovnoběžné obaly; směr řádku, účaří a rozměr slova se z nich dopočítají."""
    import math
    a = math.radians(4.0)
    words, x = [], 100.0
    for text, w in (("Praha", 40.0), ("gyp", 26.0), ("je", 14.0), ("hlavní", 44.0), ("město", 38.0)):
        desc = 3.0 if set(text) & set("gypj") else 0.0             # dolní dotah: slovo je vyšší směrem dolů
        cx, cy, h = x + w / 2, 300.0 + desc / 2, 9.0 + desc
        px, py = 100 + (cx - 100) * math.cos(a) - (cy - 300) * math.sin(a), 300 + (cx - 100) * math.sin(a) + (cy - 300) * math.cos(a)
        ew, eh = w * math.cos(a) + h * math.sin(a), h * math.cos(a) + w * math.sin(a)
        words.append({"text": text, "box": [px - ew / 2, py - eh / 2, px + ew / 2, py + eh / 2], "stav": "ok"})
        x += w + 6
    page = bpage.page_from_contract(0, {"otoceni": 0, "radky": [{"box": [0, 0, 1, 1], "velikost": 0, "slova": words},
                                                                 {"box": [0, 0, 1, 1], "velikost": 0, "slova": [dict(words[0], box=[100, 400, 140, 409])]}]})
    line, single = page.lines
    bx0, by0, bx1, by1 = line.base
    assert abs(math.degrees(math.atan2(by1 - by0, bx1 - bx0)) - 4.0) < 0.6           # směr řádku z těžišť obalů
    # účaří = spodek slov bez dolního dotahu (ve směru kolmém na řádek), ne spodek „gyp“
    praha = line.words[0].quad
    assert abs(((praha[5] + praha[7]) / 2 - by0) - ((praha[4] + praha[6]) / 2 - bx0) * math.tan(a)) < 1.2
    assert abs(line.size - 9.0 / bpage.CAP) < 1.5                                     # velikost z výšky slov, ne z obalu
    quad = line.words[3].quad                                                         # rozměr slova zpět z většího obalu
    assert abs(math.hypot(quad[2] - quad[0], quad[3] - quad[1]) - 44.0) < 1.0
    assert abs(math.degrees(math.atan2(single.base[3] - single.base[1], single.base[2] - single.base[0])) - 4.0) < 0.6   # krátký řádek: sklon stránky
    assert bpage.alt_from_why("žlufoučký", ["„f“: motory f / ť"]) == "žluťoučký"
    assert bpage.alt_from_why("12", ["„2“: motory 2 / Z", "součet ✓"]) == "1Z"
    assert bpage.alt_from_why("ab", ["„x“: motory x / y"]) == ""                      # stopa na slovo nesedí: nehádat


# ---------- vstup: heslo, rozsah, stránka s textem, rozbitá vrstva ----------
def test_page_subset_goes_straight_to_original(boy, tmp_path):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "cisty", pages=4)
    boy.truth(truth)
    rep, _ph = run(boy, src, tmp_path, pages=[1, 3])
    call = boy.calls()[-1]
    assert call[:2] == ["prevod", src] and call[call.index("--strany") + 1] == "2,4" and call[call.index("--profil") + 1] == "rychly"
    assert [p["strana"] for p in rep["strany"]] == [2, 4] and rep["preskoceno"] == 0
    copy = pymupdf.open(rep["vystupy"]["pdf"])
    assert copy.page_count == 4 and not copy[0].get_text().strip() and "[1]" in copy[1].get_text() and "[3]" in copy[3].get_text()
    assert ocrboy.page_spec([0, 1, 2, 6, 8, 9]) == "1-3,7,9-10"
    rep2 = ocrboy_out.run(src, out_pdf=str(tmp_path / "plny.pdf"), profile="plny")
    call = boy.calls()[-1]
    assert call[call.index("--profil") + 1] == "plny" and rep2["ocrboy"]["profil"] == "plny" and len(rep2["strany"]) == 4


def test_encrypted_scan_is_handed_over_without_password(boy, tmp_path):
    src = str(tmp_path / "tajny.pdf")
    truth = boy_cases.scan(src, "cisty", pages=2, encrypt="heslo")
    boy.truth(truth)
    with pytest.raises(RuntimeError, match="heslem"):
        ocrboy_out.run(src, out_pdf=str(tmp_path / "x.pdf"))
    rep, _ph = run(boy, src, tmp_path, password="heslo")
    handed = boy.calls()[-1][1]
    assert handed != src and not os.path.exists(os.path.dirname(handed))       # dočasná kopie bez hesla, po běhu smazaná
    assert "--strany" in boy.calls()[-1] and len(rep["strany"]) == 2
    err = boy_cases.layer_errors(rep["vystupy"]["pdf"], truth, password="heslo")
    assert all(e["chybi"] == 0 and e["max"] < 2.0 for e in err), err
    copy = pymupdf.open(rep["vystupy"]["pdf"])
    assert copy.needs_pass and copy.authenticate("heslo")                       # kopie zůstává chráněná stejným heslem


def test_copy_keeps_owner_restrictions(tmp_path):
    """PDF, které se otevírá bez hesla, ale má omezení (tisk ano, úpravy ne): kopie s vrstvou je neztratí.
    Do 0.7.0 kopie z OCR heslo i omezení tiše zahodila (po odemčení `is_encrypted` neplatí)."""
    from pdfboy.core import ocr_common
    src = str(tmp_path / "omezene.pdf")
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "omezeno")
    doc.save(src, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="vlastnik", permissions=pymupdf.PDF_PERM_PRINT)
    doc.close()
    doc = pymupdf.open(src)
    assert not doc.is_encrypted and doc.metadata["encryption"]
    limits = doc.permissions
    copy = pymupdf.open(ocr_common.save_copy(doc, str(tmp_path / "kopie.pdf")))
    assert copy.metadata["encryption"] and copy.permissions == limits and "omezeno" in copy[0].get_text()
    assert ocr_common.MARK in copy.metadata["keywords"]


def test_page_with_text_keeps_only_what_is_extra(boy, tmp_path):
    """Stránka, která text má a k němu obrázek s textem: do vrstvy jen to, co je navíc v obrázku."""
    scan = str(tmp_path / "obrazek.pdf")
    truth = boy_cases.scan(scan, "cisty")
    src = str(tmp_path / "smisena.pdf")
    doc = pymupdf.open(scan)
    doc[0].insert_text((60, 700), "Tento text už ve stránce je", fontname="helv", fontsize=11)
    doc.save(src)
    doc.close()
    have = pymupdf.open(src)[0].get_text("words")
    page = boy_cases.contract_page(truth["strany"][0])
    box = [have[0][0], have[0][1], have[0][2], have[0][3]]
    page["radky"].append({"box": box, "velikost": 11, "slova": [{"text": "Tento", "box": box, "stav": "ok"}]})
    boy.pages({"*": page})
    rep, _ph = run(boy, src, tmp_path)
    handed = boy.calls()[-1][1]
    assert handed != src                                           # OCR-boy dostal kopii bez textové vrstvy (jinak by nečetl obraz)
    words = [w[4] for w in pymupdf.open(rep["vystupy"]["pdf"])[0].get_text("words")]
    assert words.count("Tento") == 1 and words.count("Zkušební") == 1 and "navíc v obrázcích" in " ".join(rep["strany"][0]["poznamky"])


def test_broken_layer_is_replaced(boy, tmp_path):
    """Sken s rozbitou neviditelnou vrstvou (D-039): s volbou nahradit se stará vrstva odstraní a napíše nová."""
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "cisty")
    doc = pymupdf.open(src)
    tw = pymupdf.TextWriter(doc[0].rect)
    for k in range(40):
        tw.append((60 + (k % 8) * 60, 100 + (k // 8) * 30), "x~q#" + "§" * (k % 3), fontsize=9)
    tw.write_text(doc[0], render_mode=3)
    doc.saveIncr()
    doc.close()
    assert docinfo.layer_quality(pymupdf.open(src)[0]) >= docinfo.REPLACE_FROM
    boy.truth(truth)
    kept = ocrboy_out.run(src, out_pdf=str(tmp_path / "stara-vrstva.pdf"))
    assert kept["nahrazeno"] == [] and "x~q#" in pymupdf.open(kept["vystupy"]["pdf"])[0].get_text()   # bez volby stará vrstva zůstává
    rep, _ph = run(boy, src, tmp_path, replace=True)
    assert rep["nahrazeno"] == [1] and boy.calls()[-1][1] != src
    text = pymupdf.open(rep["vystupy"]["pdf"])[0].get_text()
    assert "x~q#" not in text and "Zkušební stránka" in text
    assert boy_cases.layer_errors(rep["vystupy"]["pdf"], truth)[0]["chybi"] == 0


# ---------- starší OCR-boy, neznámá smlouva, chyby, úklid ----------
def test_ocrboy_06_without_contract_still_works(boy, tmp_path):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "posunuty", pages=2)
    boy.truth(truth, unsure=("jablko,",))
    boy.mode("stary")
    rep, phases = run(boy, src, tmp_path)
    assert rep["ocrboy"]["smlouva"] == 0 and len(rep["strany"]) == 2
    done = [d for t, d in phases if t == "slova"]                  # starý OCR-boy: stránka je hotová hned, okno dostane všechna slova
    assert len(done) == 2 and done[0]["hotovo"] and len(done[0]["boxy"]) == 42
    assert all(e["chybi"] == 0 and e["max"] < 2.5 for e in boy_cases.layer_errors(rep["vystupy"]["pdf"], truth))
    p1 = rep["strany"][0]
    assert p1["semafor"] == "žlutá" and p1["kontrola"][0]["text"] == "jablko," and p1["presna_poloha"]
    assert "starší než smlouva 1" in " ".join(p1["poznamky"])


@pytest.mark.parametrize("mode,needle", [("smlouva9", "smlouvou"), ("chyba", "napodobená chyba čtení"), ("pad", "napodobený pád motoru"),
                                         ("bezmodelu", "nezapsal model"), ("bezpdf", "oddíl „pdf“")])
def test_failures_are_clear_and_leave_nothing_behind(boy, tmp_path, monkeypatch, mode, needle):
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    boy.mode(mode)
    work = tmp_path / "tmp"
    work.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(work))
    with pytest.raises(ocrboy.OcrBoyError, match=needle) as e:
        ocrboy_out.run(src, out_pdf=str(tmp_path / "kopie.pdf"))
    if mode == "smlouva9":
        assert "Aktualizuj PDF-boy" in str(e.value)
    assert os.listdir(work) == [] and not os.path.exists(tmp_path / "kopie.pdf")   # pracovní složka uklizená, nic se neuložilo


def test_success_cleans_work_folder_too(boy, tmp_path, monkeypatch):
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty", pages=2))
    work = tmp_path / "tmp"
    work.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(work))
    ocrboy_out.run(src, out_pdf=str(tmp_path / "kopie.pdf"))
    assert os.listdir(work) == []


def test_silent_ocrboy_is_stopped(boy, tmp_path):
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    boy.mode("zasek")
    t0 = time.time()
    with ocrboy.Run(boy.cli, src, stall_s=1.5) as job:
        with pytest.raises(ocrboy.OcrBoyError, match="neozval"):
            for _ev in job:
                pass
        proc = job.proc
    assert time.time() - t0 < 15 and proc.poll() is not None


def test_contract_is_read_from_the_tail_of_a_big_model(tmp_path):
    """Oddíl „pdf“ se čte z konce souboru; text, který klíč jen napodobuje, ho nesplete."""
    path = str(tmp_path / "model.json")
    tricky = 'slovo "pdf": {"strany": 1} a "smlouva": 7, uvozovky'
    root = {"source": tricky, "pages": [{"lines": [{"text": tricky}] * 2000}], "schema": 1, "smlouva": 1,
            "pdf": {"nastroj": "OCR-boy", "verze": "0.7.0", "strany": [{"strana": 1, "radky": [{"slova": [{"text": tricky}]}]}]}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(root, f, ensure_ascii=False)
    ver, pdf = ocrboy.read_contract(path)
    assert ver == 1 and pdf["verze"] == "0.7.0" and pdf["strany"][0]["radky"][0]["slova"][0]["text"] == tricky
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"source": "x", "pages": [], "engines": {}, "schema": 1}, f)
    assert ocrboy.read_contract(path) == (0, None)                 # OCR-boy 0.6.x
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"pages": [], "schema": 5}, f)
    with pytest.raises(ocrboy.OcrBoyError, match="neznámé schéma"):
        ocrboy.read_contract(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "smlouva": "2.1", "pdf": {"strany": []}}, f)
    with pytest.raises(ocrboy.OcrBoyError, match="Aktualizuj PDF-boy"):
        ocrboy.read_contract(path)


def test_locate_prefers_env_then_setting_then_suite(boy, tmp_path, monkeypatch):
    found = ocrboy.locate()
    assert found.cli == boy.cli and found.version == "9.9.9" and found.contract == 1
    other = boy_cases.fake_ocrboy(str(tmp_path / "Jinde" / "OCRboy"))
    assert ocrboy.locate(custom=other).cli == other                 # cesta z nastavení: soubor
    assert ocrboy.locate(custom=os.path.dirname(other)).cli == other            # … nebo složka
    assert ocrboy.locate(custom=str(tmp_path / "neni")).cli == boy.cli          # neplatná cesta: zpět k sadě
    monkeypatch.setenv("PDFBOY_OCRBOY", other)
    assert ocrboy.locate().cli == other
    monkeypatch.setenv("PDFBOY_OCRBOY", "ne")
    assert ocrboy.locate() is None and ocrboy.locate(custom=other) is None      # výslovně vypnuto
    monkeypatch.delenv("PDFBOY_OCRBOY")
    assert ocrboy.status()["verze"].startswith("9.9.9")


# ---------- příkazová řádka ----------
def cli(args, env_extra=None, timeout=240):
    env = dict(os.environ, **(env_extra or {}))
    r = subprocess.run([sys.executable, SPUSTIT, "--cli", *args], capture_output=True, env=env, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def test_cli_uses_ocrboy_when_present_and_reports_who_read(boy, tmp_path):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "sklon3", pages=2)
    boy.truth(truth, unsure=("12",))
    code, out, err = cli(["ocr", src, "--pdf", str(tmp_path / "k.pdf"), "--json"])
    assert code == 0, err
    events = [json.loads(ln) for ln in out.splitlines() if ln.startswith("{")]
    kinds = [(e["udalost"], e.get("text")) for e in events]
    assert ("faze", "strana") in kinds and ("faze", "řádek") in kinds and kinds[-1][0] == "konec"
    done = [e for e in events if e["udalost"] == "strana"]
    assert [e["hotovo"] for e in done] == [1, 2] and done[0]["semafor"] == "přečteno"
    rep = events[-1]["zprava"]
    assert rep["motory"] == ["ocr-boy"] and rep["ocrboy"]["verze"].startswith("9.9.9") and "nouzove" not in rep
    assert all(e["chybi"] == 0 and e["max"] < 2.0 for e in boy_cases.layer_errors(rep["vystupy"]["pdf"], truth))
    code, out, err = cli(["ocr", src, "--bez-pdf"])
    assert code == 0 and "četl: OCR-boy 9.9.9" in out and "rychlý profil" in out and "str. 1: 12" in out
    code, out, _err = cli(["ocr-stav"])
    st = json.loads(out)
    assert st["ocrboy"]["nalezen"] and st["ocrboy"]["verze"].startswith("9.9.9") and st["ocrboy"]["cesta"] == boy.cli


def test_cli_without_ocrboy_says_so(tmp_path, monkeypatch):
    src = str(tmp_path / "sken.pdf")
    boy_cases.scan(src, "cisty")
    code, out, err = cli(["ocr", src, "--bez-pdf", "--motor", "ocrboy"])
    assert code == 3 and "OCR-boy vedle PDF-boy není" in err
    code, out, _err = cli(["ocr-stav"])
    assert json.loads(out)["ocrboy"] == {"nalezen": False}


def test_cli_strict_ocrboy_fails_loudly_and_auto_falls_back(boy, tmp_path):
    from pdfboy.ui import ocr_ui
    src = str(tmp_path / "sken.pdf")
    boy.truth(boy_cases.scan(src, "cisty"))
    boy.mode("smlouva9")
    code, _out, err = cli(["ocr", src, "--bez-pdf", "--motor", "ocrboy"])
    assert code == 1 and "smlouvou" in err and "Aktualizuj PDF-boy" in err
    code, out, err = cli(["ocr", src, "--bez-pdf", "--json"])
    if not ocr_ui.data_dir():                                      # bez jazykových dat není ani nouzové OCR
        assert code == 3 and "smlouvou" in err
        return
    assert code == 0, err
    events = [json.loads(ln) for ln in out.splitlines() if ln.startswith("{")]
    rep = events[-1]["zprava"]
    assert rep["motory"] != ["ocr-boy"] and "smlouvou" in rep["nouzove"]
    assert any(e.get("text", "").startswith("OCR-boy selhal") for e in events)
    code, out, _err = cli(["ocr", src, "--bez-pdf", "--motor", "vlastni"])
    assert code == 0 and "vestavěné OCR" in out and "nouzově: vyžádáno vestavěné OCR" in out


# ---------- velikosti písma (Ondřej 2026-12-12: „vrací se různé velikosti textu… předvídej“) ----------
def test_line_sizes_fall_into_a_few_classes():
    from pdfboy.core.ocrboy_page import Line, Page, Word, unify_sizes

    def line(size, text="Zkušební řádek běžného textu dokumentu"):
        return Line([Word(t, (0, 0, 10, 0, 10, 10, 0, 10)) for t in text.split()], (0, 10, 100, 10), size)
    body = [line(s) for s in (9.6, 10.2, 10.4, 9.9, 10.7, 10.1, 9.8, 10.3, 10.6, 10.0)]
    head = [line(15.7, "Nadpis dokumentu"), line(16.3, "Druhý nadpis")]
    noise = [line(11.4, "x")]                                      # jeden krátký řádek změřený o chlup větší: není to nové písmo
    small = [line(7.1, "poznámka pod čarou malým písmem k dokumentu a další text"), line(6.8, "druhá poznámka pod čarou malým písmem")]
    pages = [Page(0, body[:5] + head[:1] + noise), Page(1, body[5:] + head[1:] + small)]
    assert unify_sizes(pages) == [7.0, 10.0, 16.0]
    assert {ln.size for ln in body + noise} == {10.0} and {ln.size for ln in head} == {16.0} and {ln.size for ln in small} == {7.0}
    assert unify_sizes([Page(0, [line(13.1), line(12.9)])]) == [13.0]             # mimo běžné velikosti: na půl bodu
    assert unify_sizes([Page(0, [])]) == []


def test_copy_has_one_font_size_per_kind_of_text(boy, tmp_path):
    """Kopie po OCR: řádky, které OCR-boy změřil každý trochu jinak, mají v textové vrstvě jednu velikost písma."""
    import json
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, "cisty", pages=2)
    pages = {tp["otisk"]: boy_cases.contract_page(tp) for tp in truth["strany"]}
    k = 0
    for page in pages.values():                                    # každý řádek „změřený“ jinak, v rozmezí ±5 %
        for ln in page["radky"]:
            ln["velikost"] = round(ln["velikost"] * (0.95 + 0.02 * (k % 6)), 2)
            k += 1
    assert len({ln["velikost"] for p in pages.values() for ln in p["radky"]}) >= 5
    boy.pages(pages)
    rep = ocrboy_out.run(src, out_pdf=str(tmp_path / "kopie.pdf"))
    classes = rep["ocrboy"]["velikosti"]
    assert 1 <= len(classes) <= 2, classes                         # zkušební stránka má nadpis a text, ne šest velikostí
    copy = pymupdf.open(rep["vystupy"]["pdf"])
    import re                                                      # velikost písma zapsaná v PDF (operátor Tf); šířku slova dorovnává
    sizes = {float(v) for pg in copy for v in re.findall(r" ([\d.]+) Tf", pg.read_contents().decode("latin-1"))}   # měřítko zvlášť
    assert sizes == set(classes), (sizes, classes)
    assert all(e["chybi"] == 0 and e["max"] < 2.0 for e in boy_cases.layer_errors(rep["vystupy"]["pdf"], truth))   # a poloha slov sedí dál
    json.dumps(rep)
