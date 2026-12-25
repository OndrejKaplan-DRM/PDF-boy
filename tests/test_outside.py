"""Cizí program spuštěný z PDF-boye nesmí zdědit jeho knihovny ani heslo dokumentu (core/outside.py, ui/opener.py)."""
import json
import os
import subprocess
import sys

import pytest

from pdfboy.core import outside
from pdfboy.ui import opener

SHOW = [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"]


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    """Jako hotové exe: proměnné ukazují do vlastní složky `_internal`, jedna vedle ní na složku podobného jména."""
    root = tmp_path / "PDFboy" / "_internal"
    (root / "PySide6").mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(root), raising=False)
    others = [str(tmp_path / "PDFboy" / "_internal2"), *os.environ["PATH"].split(os.pathsep)]
    monkeypatch.setenv("PATH", os.pathsep.join([str(root), others[0], str(root / "PySide6"), *others[1:]]))
    monkeypatch.setenv("QT_PLUGIN_PATH", str(root / "PySide6" / "plugins"))
    monkeypatch.setenv("_PYI_PARENT_PROCESS_LEVEL", "1")
    monkeypatch.setenv("PDFBOY_HESLO", "tajne")
    monkeypatch.setenv("JINA_PROMENNA", "zustane")
    return others


def _clean(env: dict, others: list[str]) -> None:
    assert not {"QT_PLUGIN_PATH", "_PYI_PARENT_PROCESS_LEVEL", "PDFBOY_HESLO"} & set(env)
    assert env["PATH"].split(os.pathsep) == others and env["JINA_PROMENNA"] == "zustane"


def test_other_program_gets_neither_our_libraries_nor_the_password(frozen):
    before = dict(os.environ)
    _clean(json.loads(outside.run(SHOW, 60).stdout), frozen)
    p = outside.start(SHOW, {"NAVIC": "1"}, stdout=subprocess.PIPE)
    env = json.loads(p.communicate(timeout=60)[0])
    _clean(env, frozen)
    assert env["NAVIC"] == "1" and dict(os.environ) == before and "NAVIC" not in os.environ


def test_from_sources_only_the_password_is_kept_back(monkeypatch):
    monkeypatch.setenv("PDFBOY_HESLO", "tajne")
    assert outside.environment() == {k: v for k, v in os.environ.items() if k != "PDFBOY_HESLO"}


def test_environment_returns_even_when_the_program_does_not_start(frozen):
    before = dict(os.environ)
    with pytest.raises(OSError):
        outside.start([os.path.join("neni", "takovy-program")])
    with pytest.raises(subprocess.TimeoutExpired):
        outside.run([sys.executable, "-c", "import time; time.sleep(60)"], 0.5)
    assert dict(os.environ) == before


def test_file_is_opened_with_the_clean_environment(frozen, monkeypatch, tmp_path):
    """Otevření ve Wordu dělají Windows samy a prostředí si berou z PDF-boye, proto se na tu chvíli vymění."""
    seen = []
    monkeypatch.delenv("PDFBOY_NO_OPEN", raising=False)
    monkeypatch.setattr(opener.QDesktopServices, "openUrl", lambda url: seen.append((url.toLocalFile() or url.toString(), dict(os.environ))) or True)
    before = dict(os.environ)
    assert opener.path(str(tmp_path / "smlouva, verze 2.docx")) and opener.url("https://example.org/a?b=c%20d")
    assert [os.path.normpath(t) if "://" not in t else t for t, _env in seen] == [str(tmp_path / "smlouva, verze 2.docx"), "https://example.org/a?b=c d"]
    for _t, env in seen:
        _clean(env, frozen)
    assert dict(os.environ) == before


def test_folder_is_shown_with_the_file_selected():
    """Čárka ve jménu příkaz Průzkumníka dělí a otevřely by se Dokumenty: cesta je v uvozovkách vždycky."""
    assert opener.select_command(os.path.join("D:", "Smlouvy", "a,b.pdf")).endswith(' /select,"' + os.path.join("D:", "Smlouvy", "a,b.pdf") + '"')


@pytest.mark.skipif(os.name != "nt", reason="jen Windows")
def test_library_folder_is_switched_off_and_returned(frozen, tmp_path):
    before = outside._library_folder(str(tmp_path))
    try:
        with outside.clean():
            inside = outside._library_folder(None)
        assert inside == "" and outside._library_folder(str(tmp_path)) == str(tmp_path)
    finally:
        outside._library_folder(before or None)
