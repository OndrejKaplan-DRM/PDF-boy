"""Pomocné skripty sestavení: hlídání rozpočtu startu z měření v CI."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))


def test_start_budget_warns_but_never_fails(tmp_path):
    import start_budget
    budgets = json.load(open(os.path.join(ROOT, "project.json"), encoding="utf-8"))["budgets"]
    assert budgets["start_cold_ms"] == 2000 and budgets["start_warm_ms"] == 1000
    # skutečná čísla z běhu 47940952403 (verze 0.2.1): první start nad rozpočtem, teplé v něm
    lines = [f"start {i} (proces → první strana → konec): {ms} ms" for i, ms in enumerate((8710, 658, 648, 643), 1)]
    out = start_budget.verdict(lines, budgets)
    assert out == ["VAROVÁNÍ: první start po sestavení 8710 ms je nad rozpočtem 2000 ms",
                   "teplý start (nejdelší z dalších) 658 ms: v rozpočtu 1000 ms"]
    assert start_budget.verdict(["start 1 (x): 1200 ms", "start 2 (x): 1100 ms"], budgets)[1].startswith("VAROVÁNÍ: teplý start")
    assert start_budget.verdict([], budgets) == ["VAROVÁNÍ: start nebyl změřen"]
    # jako v CI: soubor psaný PowerShellem (UTF-8 se značkou BOM), výsledek se připíše a kód je 0
    path = tmp_path / "start.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    run = subprocess.run([sys.executable, os.path.join(ROOT, "packaging", "start_budget.py"), str(path), os.path.join(ROOT, "project.json")],
                         capture_output=True)
    assert run.returncode == 0 and "::warning::VAROVÁNÍ: první start".encode("utf-8") in run.stdout
    text = path.read_text(encoding="utf-8-sig")
    assert text.count("ms") >= 6 and "VAROVÁNÍ: první start po sestavení 8710 ms" in text


def test_language_data_survive_a_busy_server(tmp_path, monkeypatch, capsys):
    """Server odpověděl 503 a dva běhy ve Windows po sobě spadly na třech testech čtení: stahuje se znovu a výpadek má jasnou zprávu."""
    import hashlib
    import io
    import urllib.error

    import get_tessdata
    asked, waited = [], []

    def busy(url, timeout=0, good_from=3):
        asked.append(url)
        if len(asked) < good_from:
            raise urllib.error.HTTPError(url, 503, "Backend.max_conn reached", {}, None)
        return io.BytesIO(b"data")

    monkeypatch.setattr(get_tessdata.time, "sleep", waited.append)
    monkeypatch.setattr(get_tessdata, "ROOT", str(tmp_path))
    monkeypatch.setattr(get_tessdata, "FILES", {"ces.traineddata": hashlib.sha256(b"data").hexdigest()})
    monkeypatch.setattr(get_tessdata.urllib.request, "urlopen", busy)
    assert get_tessdata.main() == 0 and len(asked) == 3 and waited == [5, 10]
    assert (tmp_path / "ocr" / "tessdata" / "ces.traineddata").read_bytes() == b"data"
    assert get_tessdata.main() == 0 and len(asked) == 3                # podruhé se nestahuje, stačí otisk (mezipaměť v CI)
    (tmp_path / "ocr" / "tessdata" / "ces.traineddata").write_bytes(b"jina")
    monkeypatch.setattr(get_tessdata.urllib.request, "urlopen", lambda url, timeout=0: busy(url, good_from=99))
    assert get_tessdata.main() == 1 and len(asked) == 9
    assert "CHYBA: jazyková data se nestáhla" in capsys.readouterr().out
