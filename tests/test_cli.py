"""Příkazová řádka včetně výstupu s diakritikou do roury (na Windows to dřív padalo na cp1252)."""
import os
import subprocess
import sys

import pymupdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args, encoding_env="cp1252"):
    env = dict(os.environ, PYTHONIOENCODING=encoding_env)      # napodobí přesměrovaný výstup ve Windows
    return subprocess.run([sys.executable, os.path.join(ROOT, "spustit.py"), "--cli", *args], capture_output=True, env=env)


def test_cli_info_utf8_and_ops(pdfs, tmp_path):
    r = run("info", pdfs["text"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    out = r.stdout.decode("utf-8")
    assert "Počet stran: 12" in out and "Změněn na disku" in out
    merged = str(tmp_path / "s.pdf")
    assert run("sloucit", merged, pdfs["text"], pdfs["png"], "--a4").returncode == 0
    assert pymupdf.open(merged).page_count == 13
    ex = str(tmp_path / "e.pdf")
    assert run("vytahnout", pdfs["text"], "3, 1", ex).returncode == 0
    assert [p.get_text().split("UNIKAT")[1][:4] for p in pymupdf.open(ex)] == ["0003", "0001"]
    assert run("rozdelit", pdfs["text"], str(tmp_path / "casti"), "--po", "6").returncode == 0
    assert len(os.listdir(tmp_path / "casti")) == 2
    bad = run("info", str(tmp_path / "neni.pdf"))
    assert bad.returncode == 1 and b"Chyba" in bad.stderr
