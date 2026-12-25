import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PDFBOY_NO_OPEN", "1")                 # převod v testech nespouští Word ani Excel
# Testy nesmí samy najít skutečné sourozence sady (OCR-boy vedle repa by změnil, kdo čte): sada je prázdná,
# dokud si ji test nepostaví (fixture `boy`). Skutečný OCR-boy zkouší jen test_ocrboy_real.py přes PDFBOY_TEST_OCRBOY.
os.environ.setdefault("PDFBOY_SADA", os.path.join(ROOT, "tests", "_data", "_bez_sady"))
os.environ.pop("PDFBOY_OCRBOY", None)
os.environ.pop("PDFBOY_OCR_MOTOR", None)


@pytest.fixture(autouse=True)
def windows_locks(monkeypatch):
    """Windows nesmaže ani nepřepíše soubor, který má někdo otevřený, Linux ano. Aby se takové chyby poznaly už tady, odmítnou
    os.remove a os.replace soubor, který tenhle proces právě drží (0.13.0: po nepovedeném uložení zbyl vedle originálu .tmp)."""
    if not os.path.isdir("/proc/self/fd"):
        return

    def held(path) -> bool:
        real = os.path.realpath(path)
        for fd in os.listdir("/proc/self/fd"):
            try:
                if os.readlink(f"/proc/self/fd/{fd}") == real:
                    return True
            except OSError:
                pass
        return False
    remove, replace = os.remove, os.replace

    def _remove(path, *a, **k):
        if held(path):
            raise PermissionError(13, "soubor je otevřený (jako ve Windows)", path)
        return remove(path, *a, **k)

    def _replace(src, dst, *a, **k):
        if held(src) or held(dst):
            raise PermissionError(13, "soubor je otevřený (jako ve Windows)", src)
        return replace(src, dst, *a, **k)
    monkeypatch.setattr(os, "remove", _remove)
    monkeypatch.setattr(os, "replace", _replace)


@pytest.fixture(scope="session")
def pdfs():
    import gen_pdfs
    return gen_pdfs.make_all(os.path.join(ROOT, "tests", "_data"))


@pytest.fixture()
def boy(tmp_path, monkeypatch):
    """Napodobená sada Boy: složka `Boy/` s OCR-boy (tests/fake_ocrboy.py), kterou PDF-boy najde jako sourozence.
    Vrací objekt s cestami; `boy.truth(pravda)` nastaví, co má napodobenina „přečíst“, `boy.mode(…)` její chování."""
    import boy_cases
    from pdfboy.core import suite

    class Boy:
        root = str(tmp_path / "Boy")
        cli = boy_cases.fake_ocrboy(os.path.join(str(tmp_path / "Boy"), "OCRboy"))
        log = str(tmp_path / "ocrboy-volani.jsonl")

        def truth(self, truth: dict, **kw) -> None:
            monkeypatch.setenv("FAKE_OCRBOY_PRAVDA", boy_cases.write_truth(str(tmp_path / "pravda.json"), truth, **kw))

        def pages(self, pages: dict) -> None:
            import json
            path = str(tmp_path / "pravda.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(pages, f, ensure_ascii=False)
            monkeypatch.setenv("FAKE_OCRBOY_PRAVDA", path)

        def mode(self, mode: str) -> None:
            monkeypatch.setenv("FAKE_OCRBOY_REZIM", mode)

        def calls(self) -> list:
            import json
            if not os.path.exists(self.log):
                return []
            with open(self.log, encoding="utf-8") as f:
                return [json.loads(ln) for ln in f if ln.strip()]

    b = Boy()
    monkeypatch.setenv("PDFBOY_SADA", b.root)
    monkeypatch.setenv("FAKE_OCRBOY_ZAZNAM", b.log)
    monkeypatch.delenv("FAKE_OCRBOY_REZIM", raising=False)
    suite.tools(refresh=True)
    yield b
    monkeypatch.undo()
    suite.tools(refresh=True)


# ---------- okno (pomocníci v uihelp.py) ----------
@pytest.fixture(scope="session")
def app():
    import uihelp
    return uihelp.qapp()


@pytest.fixture()
def win(app, tmp_path, monkeypatch):
    """Hlavní okno s čistým nastavením; dotazy se samy potvrzují a po testu se okno zavře."""
    import uihelp
    with uihelp.window(monkeypatch, tmp_path, size=(1200, 800)) as w:
        yield w
        w.password_hook = None


@pytest.fixture()
def work(tmp_path, monkeypatch):
    """Dočasná složka jen pro tento test: je vidět, co v ní zbylo."""
    import tempfile
    folder = tmp_path / "docasne"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


@pytest.fixture()
def owin(app, work, win):
    """Okno pro práce na pozadí: (aplikace, okno, dočasná složka)."""
    import uihelp
    yield app, win, work
    uihelp.pump(app, delete=True)
