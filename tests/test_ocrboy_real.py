"""OCR přes skutečný OCR-boy (rozhodnutí 1a). Běží jen s proměnnou PDFBOY_TEST_OCRBOY = cesta k OCRboy-cli
(sestavený OCR-boy ze sady, nebo vývojový skript, který pouští jeho zdroják); jinak se přeskočí.

    PDFBOY_TEST_OCRBOY=C:\\Boy\\OCRboy\\OCRboy-cli.exe python -m pytest tests/test_ocrboy_real.py -q

Zkouší se spojení dvou nástrojů, ne čtení samo (to měří OCR-boy na vlastních sadách): vrstva kopie leží na slovech
u rovného, šikmého, otočeného i vyfoceného skenu, stránka s /Rotate, heslo, zrušení a úklid.
Naměřeno 2026-12-11 s OCR-boy 0.7.0: chybí 0–1 slovo ze 42, medián odchylky 0,25–0,53 bodu, nejvýš 1,32."""
import json
import os
import subprocess
import sys
import tempfile
import time

import boy_cases
import pymupdf
import pytest

from pdfboy.core import ocrboy, ocrboy_out

REAL = os.environ.get("PDFBOY_TEST_OCRBOY", "")
pytestmark = pytest.mark.skipif(not (REAL and os.path.isfile(REAL)), reason="bez skutečného OCR-boy (PDFBOY_TEST_OCRBOY)")
SPUSTIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "spustit.py")


@pytest.fixture()
def real(monkeypatch):
    monkeypatch.setenv("PDFBOY_OCRBOY", REAL)
    tool = ocrboy.locate()
    assert tool is not None and tool.cli == REAL
    return tool


@pytest.mark.parametrize("variant", boy_cases.VARIANTS)
def test_layer_lands_on_words(real, tmp_path, variant):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, variant)
    before = open(src, "rb").read()
    rep = ocrboy_out.run(src, out_pdf=str(tmp_path / "kopie.pdf"), out_txt=str(tmp_path / "t.txt"))
    assert open(src, "rb").read() == before                        # originál beze změny
    assert rep["ocrboy"]["smlouva"] == 1, "OCR-boy starší než 0.7.0 (bez smlouvy 1)"
    err = boy_cases.layer_errors(rep["vystupy"]["pdf"], truth)[0]
    assert err["chybi"] <= 2 and err["median"] < 1.0 and err["max"] < 3.0, err
    page = pymupdf.open(rep["vystupy"]["pdf"])[0]
    turn = boy_cases.OCR_TURN.get(variant, 0)
    assert page.rotation == (360 - turn) % 360 and rep["otoceno"] == ([1] if turn else [])
    text = open(rep["vystupy"]["txt"], encoding="utf-8-sig").read()
    assert "Zkušební stránka pro sadu Boy" in text and "Faktura" in text
    p1 = rep["strany"][0]
    assert p1["semafor"] in ("zelená", "žlutá") and p1["pocty"]["slov"] >= 40
    hit = page.search_for("Faktura")
    want = next(w for row in truth["strany"][0]["radky"] for w in row if w["text"] == "Faktura")
    assert hit and abs((hit[0].x0 + hit[0].x1) / 2 - want["stred"][0]) < 4 and abs((hit[0].y0 + hit[0].y1) / 2 - want["stred"][1]) < 4


@pytest.mark.parametrize("variant,rotate", [("otoceny90", 90), ("otoceny270", 270), ("otoceny180", 180), ("cisty", 90)])
def test_pages_with_rotate_entry(real, tmp_path, variant, rotate):
    src = str(tmp_path / "sken.pdf")
    truth = boy_cases.scan(src, variant)
    doc = pymupdf.open(src)
    doc[0].set_rotation(rotate)
    doc.saveIncr()
    doc.close()
    rep = ocrboy_out.run(src, out_pdf=str(tmp_path / "kopie.pdf"))
    err = boy_cases.layer_errors(rep["vystupy"]["pdf"], truth)[0]
    assert err["chybi"] <= 2 and err["median"] < 1.0 and err["max"] < 3.0, err
    page = pymupdf.open(rep["vystupy"]["pdf"])[0]
    first = page.get_text("words")[:5]
    shown = [pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) * page.rotation_matrix for w in first]
    assert all(b.x > a.x for a, b in zip(shown, shown[1:])) and max(p.y for p in shown) - min(p.y for p in shown) < 8


def test_protected_multipage_and_cli(real, tmp_path, monkeypatch):
    src = str(tmp_path / "tajny.pdf")
    truth = boy_cases.scan(src, "sklon3", pages=3, encrypt="heslo")
    work = tmp_path / "docasne"
    work.mkdir()
    env = dict(os.environ, PDFBOY_OCRBOY=REAL, PDFBOY_HESLO="heslo", TMPDIR=str(work), TEMP=str(work), TMP=str(work))
    r = subprocess.run([sys.executable, SPUSTIT, "--cli", "ocr", src, "--pdf", str(tmp_path / "k.pdf"), "--strany", "1,3", "--json",
                        "--motor", "ocrboy"], capture_output=True, env=env, timeout=600)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-800:]
    events = [json.loads(ln) for ln in r.stdout.decode("utf-8").splitlines() if ln.startswith("{")]
    rep = events[-1]["zprava"]
    assert [p["strana"] for p in rep["strany"]] == [1, 3] and rep["ocrboy"]["smlouva"] == 1
    assert sum(1 for e in events if e.get("text") == "řádek") >= 1                        # okno má co ukazovat po řádcích
    # (kolik hlášení řádků projde, záleží na rychlosti stroje: hlášení se řídnou, Windows CI 2026-12-12 dalo 3)
    err = boy_cases.layer_errors(rep["vystupy"]["pdf"], truth, password="heslo")
    assert err[0]["chybi"] <= 2 and err[2]["chybi"] <= 2 and err[1]["ve_vrstve"] == 0 and err[0]["max"] < 3.0, err
    copy = pymupdf.open(rep["vystupy"]["pdf"])
    assert copy.needs_pass and copy.authenticate("heslo")
    assert os.listdir(work) == []                                                         # kopie bez hesla ani obrazy stran nezůstaly


def test_killing_the_worker_stops_ocrboy(real, tmp_path):
    """Pracovní proces zabitý uprostřed čtení: OCR-boy skončí sám nejpozději u dalšího hlášení (zavřená roura)."""
    src = str(tmp_path / "sken.pdf")
    boy_cases.scan(src, "cisty", pages=6)
    work = tmp_path / "docasne"
    work.mkdir()
    env = dict(os.environ, PDFBOY_OCRBOY=REAL, TMPDIR=str(work), TEMP=str(work), TMP=str(work))
    proc = subprocess.Popen([sys.executable, SPUSTIT, "--cli", "ocr", src, "--bez-pdf", "--json", "--motor", "ocrboy"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    seen = b""
    end = time.time() + 120
    while time.time() < end and b"\xc5\x99\xc3\xa1dek" not in seen:                       # „řádek“: OCR-boy už čte
        seen += proc.stdout.readline()
    assert b"\xc5\x99\xc3\xa1dek" in seen
    proc.kill()
    proc.wait()

    def model_grows():
        return sum(os.path.getsize(os.path.join(r, f)) for r, _d, fs in os.walk(work) for f in fs)

    quiet, last, end = 0, -1, time.time() + 60
    while time.time() < end and quiet < 4:                                                # nic dalšího už nevzniká = OCR-boy skončil
        time.sleep(1.0)
        now = model_grows()
        quiet, last = (quiet + 1, now) if now == last else (0, now)
    assert quiet >= 4


def test_status_reports_real_version(real):
    st = ocrboy.status(real)
    assert "chyba" not in st and st["verze"] and st["cesta"] == REAL
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "prazdna.pdf")
        doc = pymupdf.open()
        doc.new_page()
        doc.save(src)
        rep = ocrboy_out.run(src, out_pdf=os.path.join(tmp, "k.pdf"))
        assert rep["strany"] == [] and rep["vystupy"] == {}                               # není co číst: OCR-boy se ani nespustí
