"""Chyba, kterou nikdo nezachytil, se ukáže člověku (D-125)."""
import sys

import pytest

from pdfboy.core import steady
from pdfboy.ui import alarm
from uihelp import close, open_window, pump


@pytest.fixture()
def shown(app, monkeypatch, tmp_path):
    """Okno s ohlášením nečekaných chyb jako ve skutečném programu; dialogy se jen zapíšou."""
    out = []
    monkeypatch.setattr(sys, "excepthook", alarm.Alarm())
    monkeypatch.setattr(sys, "__excepthook__", lambda *_a: None)
    monkeypatch.setattr(alarm, "show_hook", lambda text, details: out.append((text, details)))
    out.append(open_window(monkeypatch, tmp_path / "cfg"))
    win = out.pop()
    yield win, out
    close(win)


def fail(e):
    raise e


def test_command_that_fails_says_so(app, shown):
    win, out = shown
    win.cmd.add("zkouska.pad", "Spadne", lambda: fail(KeyError("strana")), doc=False)
    win.cmd.run("zkouska.pad")
    pump(app)
    (text, details), = out
    assert text.startswith("KeyError: 'strana'") and "Ctrl+Z" in text and "in fail" in details


def test_the_same_error_is_not_shown_over_and_over(app, shown, monkeypatch):
    win, out = shown
    win.cmd.add("zkouska.pad", "Spadne", lambda: fail(KeyError("strana")), doc=False)
    win.cmd.add("zkouska.jina", "Spadne jinak", lambda: fail(IndexError("mimo")), doc=False)
    for cid in ("zkouska.pad", "zkouska.pad", "zkouska.jina", "zkouska.pad"):
        win.cmd.run(cid)
        pump(app)
    assert [t.split(":")[0] for t, _d in out] == ["KeyError", "IndexError"]
    monkeypatch.setattr(alarm, "AGAIN", 0.0)
    win.cmd.run("zkouska.pad")
    pump(app)
    assert len(out) == 3


def test_sentence_for_people_stays_without_technical_name():
    assert alarm.words(steady.Reverted("Soubor je poškozený a nejde v něm nic změnit.")) == "Soubor je poškozený a nejde v něm nic změnit."
    assert alarm.words(ValueError("Dokument nemá záložky první úrovně.")) == "Dokument nemá záložky první úrovně."
    assert alarm.words(ValueError("page not in document")) == "ValueError: page not in document"
    assert alarm.words(KeyError()) == "KeyError: "


def test_error_shown_while_another_one_is_open(app, shown, monkeypatch):
    """Dialog má vlastní smyčku událostí: další chyba v něm počká, až člověk první zavře."""
    win, out = shown
    order = []

    def slow(text, _details):
        order.append(f"otevřít {text[:8]}")
        if len(order) == 1:
            win.cmd.run("zkouska.druha")
            pump(app)
        order.append(f"zavřít {text[:8]}")
    monkeypatch.setattr(alarm, "show_hook", slow)
    win.cmd.add("zkouska.prvni", "První", lambda: fail(KeyError(1)), doc=False)
    win.cmd.add("zkouska.druha", "Druhá", lambda: fail(OSError("dvě")), doc=False)
    win.cmd.run("zkouska.prvni")
    pump(app)
    assert order == ["otevřít KeyError", "zavřít KeyError", "otevřít OSError:", "zavřít OSError:"]
