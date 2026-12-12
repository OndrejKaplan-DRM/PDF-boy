"""„Odeslat do“ (rozhodnutí 3a): zástupci PDF-boy v nabídce Průzkumníka – přidat, poznat, opravit, odebrat.
Mimo Windows se místo skutečného .lnk píše napodobenina se stejnými údaji (složku dává PDFBOY_SENDTO); skutečné
zástupce vyrábí a zpětně čte až test označený jen pro Windows (běží v CI)."""
import os
import shutil
import subprocess

import pytest

from pdfboy.config import Config
from pdfboy.core import sendto
from pdfboy.ui import dialogs, sendto_ui, style
from pdfboy.ui.mainwin import MainWindow

NAMES = ["PDF-boy – otevřít.lnk", "PDF-boy – sloučit do jednoho PDF.lnk"]


@pytest.fixture()
def menu(tmp_path, monkeypatch):
    folder = tmp_path / "SendTo"
    folder.mkdir()
    monkeypatch.setenv("PDFBOY_SENDTO", str(folder))
    return folder


@pytest.fixture()
def win(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    cfg = Config()
    style.apply(app, cfg)
    w = MainWindow(cfg)
    w.show()
    dialogs.confirm_hook = lambda title, text: True
    yield w
    dialogs.confirm_hook = lambda title, text: True
    w.close()
    dialogs.confirm_hook = None
    dialogs.ask_hook = None


def test_install_recognise_repair_remove(menu, monkeypatch):
    other = menu / "Poznámkový blok.lnk"
    other.write_bytes(b"cizi zastupce")
    assert sendto.state()["stav"] == "nejsou" and sendto.remove() == 0
    made = sendto.install()
    assert sorted(os.path.basename(p) for p in made) == NAMES and all(os.path.getsize(p) > 0 for p in made)
    st = sendto.state()
    assert st["stav"] == "jsou" and st["slozka"] == str(menu) and all(i["existuje"] and i["sem"] for i in st["polozky"])
    exe, fixed = sendto.target()
    merge, single = (sendto.read_link(open(m, "rb").read()) for m in made)
    assert sendto._same_path(merge["cil"], exe) and merge["argumenty"].endswith("--sloucit --seradit")   # sloučení řadí podle jména
    assert all(a in merge["argumenty"] for a in fixed) and "--sloucit" not in single["argumenty"]
    assert plain(merge["popis"]) == plain(sendto.ENTRIES[0][2]) and sendto._same_path(merge["slozka"], os.path.dirname(exe))
    assert not [f for f in os.listdir(menu) if f.startswith("pdfboy-zastupce-")]         # dočasné jméno po sobě nezůstává
    assert sendto.inspect(made[0]) == {"sem": True, "cil": merge["cil"], "argumenty": merge["argumenty"], "jak": "stavba zástupce"}
    # PDF-boy se přesunul (jiná složka, jiné písmeno flashky): zástupci vedou jinam, „Opravit“ je přepíše
    real = sendto.target
    monkeypatch.setattr(sendto, "target", lambda: (os.path.join(os.path.dirname(exe), "jinde", os.path.basename(exe)), fixed))
    assert sendto.state()["stav"] == "jinam" and not sendto.points_here(made[0])
    monkeypatch.setattr(sendto, "target", real)
    os.remove(made[1])
    assert sendto.state()["stav"] == "castecne"
    assert len(sendto.install()) == 2 and sendto.state()["stav"] == "jsou"
    assert sendto.remove() == 2 and sendto.state()["stav"] == "nejsou"
    assert os.listdir(menu) == ["Poznámkový blok.lnk"] and other.read_bytes() == b"cizi zastupce"   # cizí zástupce zůstal


def test_without_sendto_folder_nothing_happens(monkeypatch, tmp_path):
    monkeypatch.setenv("PDFBOY_SENDTO", str(tmp_path / "neni"))
    assert sendto.folder() is None and sendto.state() == {"slozka": "", "stav": "nejde", "polozky": []}
    with pytest.raises(sendto.SendToError, match="jen ve Windows"):
        sendto.install()
    assert sendto.remove() == 0


def test_arguments_survive_spaces_and_quotes():
    assert sendto.quote_args(["C:\\Moje programy\\Boy\\spustit.py", "--sloucit", "--seradit"]) == \
        '"C:\\Moje programy\\Boy\\spustit.py" --sloucit --seradit'
    assert sendto._contains("x C:\\Boy\\PDFboy\\PDFBOY.EXE y".encode("utf-16-le"), "c:\\boy\\pdfboy\\PDFboy.exe")
    assert sendto._contains(b"\x00" + "C:\\Boy\\PDFboy.exe".encode("utf-16-le"), "C:\\Boy\\PDFboy.exe")   # lichý posun
    assert sendto._contains(b"...C:\\Boy\\PDFboy.exe...", "C:\\Boy\\PDFboy.exe") and not sendto._contains(b"nic", "C:\\Boy")
    assert sendto.read_link(b"neni zastupce") is None and sendto.read_link(b"L\x00\x00\x00" + bytes(40)) is None
    assert sendto._same_path("C:/Boy/PDFboy/PDFBOY.EXE", "c:\\boy\\pdfboy\\PDFboy.exe") and not sendto._same_path("", "")


def test_button_adds_and_removes_and_says_what_it_does(menu, win):
    asked = []
    dialogs.confirm_hook = lambda title, text: asked.append((title, text)) or True
    assert sendto_ui.manage(win) == "pridano"
    assert asked[0][0] == sendto_ui.TITLE and str(menu) in asked[0][1] and "nezapisuje do registru" in asked[0][1]
    assert "PDF-boy – sloučit do jednoho PDF" in asked[0][1] and sorted(os.listdir(menu)) == NAMES
    assert "Odeslat do" in win.statusBar().currentMessage()
    dialogs.confirm_hook = lambda title, text: False                                      # „Zavřít“ nic nemění
    assert sendto_ui.manage(win) == "" and sorted(os.listdir(menu)) == NAMES
    dialogs.confirm_hook = lambda title, text: True
    assert sendto_ui.manage(win) == "odebrano" and os.listdir(menu) == []
    # tlačítko je v nastavení a příkaz v nabídce Úpravy a v paletě
    seen = {}
    dialogs.ask_hook = lambda title, fields: seen.update(fields={f["key"]: f for f in fields}) or None
    win.cmd.run("edit.settings")
    button = seen["fields"]["_sendto"]
    assert button["kind"] == "button" and "Odeslat do" in button["text"]
    assert button["run"](win) == "pridano" and sorted(os.listdir(menu)) == NAMES
    assert "edit.sendto" in win.cmd.actions
    assert "edit.sendto" in [a.objectName() for a in win.menuBar().actions()[1].menu().actions()]


def test_settings_form_shows_the_button_and_keeps_values(menu, win):
    """Skutečný formulář nastavení (bez háčku): tlačítko v něm je, stisk udělá akci a hodnoty nastavení se nerozbijí."""
    from PySide6.QtWidgets import QPushButton

    from pdfboy.config import SCHEMA
    fields = [{"key": "view.cache_mb", "label": "Mezipaměť", "kind": "int", "default": 64, "min": 1, "max": 999},
              {"key": "_sendto", "kind": "button", "label": "Průzkumník", "text": "Zástupci v „Odeslat do“…",
               "run": lambda dlg: sendto_ui.manage(win, dlg)}]
    form = dialogs.Form(win, "Nastavení", fields, "", "OK")
    btn = next(b for b in form.findChildren(QPushButton) if "Odeslat do" in b.text())
    btn.click()
    assert sorted(os.listdir(menu)) == NAMES
    assert form.values() == {"view.cache_mb": 64} and "_sendto" not in SCHEMA
    form.deleteLater()


def plain(text: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


@pytest.mark.skipif(os.name != "nt", reason="skutečné zástupce .lnk vyrábí a čte jen Windows")
def test_windows_makes_real_shortcuts(menu):
    made = sendto.install()
    exe, fixed = sendto.target()
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:PDFBOY_LNK);"
          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;Write-Output $s.TargetPath;Write-Output $s.Arguments;Write-Output $s.Description")
    for k, (path, (_name, args, tip)) in enumerate(zip(made, sendto.ENTRIES)):
        with open(path, "rb") as f:
            assert f.read(4) == b"L\x00\x00\x00"                                          # hlavička zástupce Windows
        probe = str(menu.parent / f"cteni{k}.lnk")                     # WScript.Shell neotevře jméno s háčky mimo kódovou
        shutil.copyfile(path, probe)                                   # stránku Windows (vrátí prázdný zástupce): číst kopii
        r = subprocess.run([sendto._powershell(), "-NoProfile", "-NonInteractive", "-Command", ps],
                           env=dict(os.environ, PDFBOY_LNK=probe), capture_output=True, timeout=120)
        out = r.stdout.decode("utf-8", "replace").splitlines()
        assert r.returncode == 0 and len(out) >= 3, r.stderr.decode("utf-8", "replace")
        assert sendto._same_path(out[0], exe), (out, exe)             # Windows smí cestu zapsat jinak (krátká jména, spojení složek)
        assert out[1] == sendto.quote_args(fixed + args), out
        assert plain(out[2]) == plain(tip), out                        # popisek jde přes kódovou stránku Windows (č → c)
        seen = sendto.read_link(open(path, "rb").read())               # vlastní čtení se shoduje s tím, co vrací Windows
        assert seen and sendto._same_path(seen["cil"], out[0]) and seen["argumenty"] == out[1] and seen["popis"] == out[2], (seen, out)
        assert sendto.inspect(path)["sem"], sendto.inspect(path)
    assert sorted(os.listdir(menu)) == NAMES                           # jména s háčky a pomlčkou přesně, i mimo českou kódovou stránku
    assert sendto.state()["stav"] == "jsou" and sendto.remove() == 2
