"""Sada Boy (core/suite.py): hledání sourozenců ve společné složce, čtení nastroj.json, nabídka „Otevřít v…“ a vlastní
popis PDF-boy. Bez okna, bez skutečných nástrojů – složky a „exe“ si test vyrobí."""
import json
import os

import boy_cases
import pytest

from pdfboy import __version__
from pdfboy.core import suite


def _exe(folder, name):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, suite.exe_name(name))
    open(path, "w").close()
    return path


@pytest.fixture()
def sada(tmp_path, monkeypatch):
    root = tmp_path / "Boy"
    root.mkdir()
    monkeypatch.setenv("PDFBOY_SADA", str(root))
    suite.tools(refresh=True)
    yield root
    monkeypatch.undo()
    suite.tools(refresh=True)


def test_empty_suite_offers_nothing(sada):
    assert suite.tools(refresh=True) == [] and suite.offers("a.pdf") == [] and suite.find("ocr-boy") is None
    assert suite.suite_folder() == str(sada)


def test_missing_suite_folder_is_not_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("PDFBOY_SADA", str(tmp_path / "neni"))
    assert suite.roots() == [] and suite.tools(refresh=True) == []


def test_known_tools_are_found_by_executable_name(sada):
    """Nástroje bez nastroj.json (PicsViewer 1.2, Paint-Boy 0.8, OCR-boy 0.6) se poznají podle jména exe."""
    _exe(sada / "PicsViewer", "PicsViewer")
    _exe(sada / "PaintBoy", "PaintBoy")
    _exe(sada / "OCRboy", "OCRboy")
    _exe(sada / "OCRboy", "OCRboy-cli")
    (sada / "Cizí složka").mkdir()
    found = {t.id: t for t in suite.tools(refresh=True)}
    assert set(found) == {"ocr-boy", "picsviewer", "paint-boy"}
    assert found["ocr-boy"].cli and found["ocr-boy"].gui and not found["ocr-boy"].manifest
    assert not found["picsviewer"].cli
    pdf = {(t.id, a.id) for t, a in suite.offers(str(sada / "dokument.pdf"))}
    assert pdf == {("ocr-boy", "otevrit"), ("picsviewer", "otevrit")}          # Paint-Boy PDF neumí
    png = {t.id for t, _a in suite.offers("snimek.PNG")}
    assert png == {"ocr-boy", "picsviewer", "paint-boy"}


def test_manifest_in_ocrboy_shape_is_read(sada):
    """Tvar, který zavedl OCR-boy 0.7.0: slovesa s popisem, příponami, příznakem okna a argumenty."""
    boy_cases.fake_ocrboy(str(sada / "OCRboy"))
    tool = suite.find("ocr-boy", refresh=True)
    assert tool.manifest and tool.version == "9.9.9" and tool.contract == 1 and tool.axis == "dobry"
    assert [a.id for a in tool.actions] == ["precist", "prevod", "model"]
    read, conv, model = tool.actions
    assert read.gui and not conv.gui and ".pdf" in read.exts
    offers = suite.offers("sken.pdf")
    assert [(t.id, a.id) for t, a in offers] == [("ocr-boy", "precist")]        # slovesa bez okna do nabídky nepatří
    assert offers[0][0].label(offers[0][1]) == "OCR-boy – přečíst text do Wordu a Excelu"
    assert suite.command(tool, read, ["/x/a.pdf"]) == [tool.gui, "/x/a.pdf"]
    assert suite.command(tool, model, ["/x/a.pdf"], output="/t/m.json") == [tool.cli, "prevod", "/x/a.pdf", "--proces", "/t/m.json",
                                                                             "--profil", "rychly"]
    assert suite.offers("tabulka.xlsx") == []


def test_extract_all_wrapper_folders_are_searched_one_level_deeper(sada):
    """Průzkumník při „Extrahovat vše“ rozbalí OCRboy-win64.zip do OCRboy-win64\\OCRboy\\…"""
    boy_cases.fake_ocrboy(str(sada / "OCRboy-win64" / "OCRboy"))
    _exe(sada / "Fotky z dovolené" / "PaintBoy", "PaintBoy")                    # hlouběji jen ve složkách se jménem nástroje
    assert [t.id for t in suite.tools(refresh=True)] == ["ocr-boy"]


def test_broken_or_newer_manifest_does_not_break_the_menu(sada):
    bad = sada / "Rozbity"
    bad.mkdir()
    (bad / "nastroj.json").write_text("{tohle není json", encoding="utf-8")
    new = sada / "Novy"
    new.mkdir()
    (new / "nastroj.json").write_text(json.dumps({"sada": 7, "id": "novy-boy", "nazev": "Nový"}), encoding="utf-8")
    noexe = sada / "BezExe"
    noexe.mkdir()
    (noexe / "nastroj.json").write_text(json.dumps({"id": "bez-exe", "nazev": "Bez exe", "okno": "Neni.exe"}), encoding="utf-8")
    tools = {t.id: t for t in suite.tools(refresh=True)}
    assert "aktualizuj PDF-boy" in tools["novy-boy"].problem and "chybí spustitelný" in tools["bez-exe"].problem
    assert suite.offers("a.pdf") == [] and suite.find("novy-boy") is None
    info = suite.describe()
    assert {t["id"]: bool(t["potiz"]) for t in info["nastroje"]} == {"novy-boy": True, "bez-exe": True}


def test_own_manifest_describes_this_build(tmp_path):
    path = suite.write_own_manifest(str(tmp_path))
    d = json.loads(open(path, encoding="utf-8").read())
    assert d["id"] == "pdf-boy" and d["verze"] == __version__ and d["okno"] == "PDFboy.exe" and d["cli"] == "PDFboy-cli.exe"
    verbs = {v["id"]: v for v in d["slovesa"]}
    assert verbs["otevrit"]["okno"] and verbs["sloucit"]["argumenty"] == ["--sloucit", "{soubory}"] and verbs["sloucit"]["min"] == 2
    assert ".pdf" in verbs["otevrit"]["pripony"] and not verbs["ocr"].get("okno")
    # sourozenec, který čte stejný tvar, PDF-boy pozná (a sám sebe mezi sourozence nepočítá)
    own = suite.read_manifest(str(tmp_path))
    assert own.id == suite.OWN_ID and [a.id for a in own.actions] == ["otevrit", "sloucit", "ocr"] and own.actions[1].min_files == 2


def test_self_is_skipped_and_command_is_built(sada):
    me = sada / "PDFboy"
    me.mkdir()
    suite.write_own_manifest(str(me))
    viewer = _exe(sada / "PicsViewer", "PicsViewer")
    tools = suite.tools(refresh=True)
    assert [t.id for t in tools] == ["picsviewer"]                              # vlastní popis ve vedlejší složce se přeskočí
    tool, action = suite.offers("a.pdf")[0]
    assert suite.command(tool, action, [os.path.abspath("a.pdf")]) == [viewer, os.path.abspath("a.pdf")]
