"""Kopie původní verze vedle přepsaného souboru: vznikne jedna a jen tehdy, když se soubor opravdu přepíše.

Do 0.19.3 se dělala ještě před dotazem na začernění. Po každém stornu, po „Nejdřív mi to ukaž“ i po každém nepovedeném zápisu přibyla
další a všechny byly čitelné, i když člověk nakonec uložil začerněný dokument (rešerše 2026-12-25)."""
import os

import pymupdf
import pytest
from uihelp import copy_of, pump

from pdfboy.core import annots, safeio
from pdfboy.ui import annot_ui, dialogs, ops, tools_ui


class Talk:
    """Dotazy: co zaznělo a co se odpoví. `no` = nadpis, který se zruší."""

    def __init__(self, monkeypatch):
        self.said, self.no, self.pick, self.path = [], "", None, ""
        monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: self.hear(title, text) or title != self.no)
        monkeypatch.setattr(dialogs, "choice_hook", lambda title, text, options: (self.hear(title, text) or self.pick, False))
        monkeypatch.setattr(dialogs, "error", lambda win, title, text: self.hear(title, text))
        monkeypatch.setattr(dialogs, "path_hook", lambda title, default="": self.path)

    def hear(self, title, text):
        self.said.append((title, text))

    def about(self, title) -> str:
        return next((text for t, text in reversed(self.said) if t == title), "")


@pytest.fixture
def talk(monkeypatch):
    return Talk(monkeypatch)


@pytest.fixture
def tab(app, win, pdfs, tmp_path):
    """Dokument s jedním místem označeným k začernění."""
    (tmp_path / "slozka").mkdir()
    t = win.open_path(copy_of(pdfs, "text", tmp_path / "slozka", "smlouva.pdf"))
    blacken(app, win, t, 0)
    return t


def blacken(app, win, tab, row):
    word = tab.vdoc.load(row).get_text("words")[0]
    annots.redact_mark(tab.vdoc, row, [pymupdf.Rect(word[:4])])
    annot_ui._after_edit(win, tab)
    pump(app)


def read(path) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def beside(tab) -> list[str]:
    return sorted(os.listdir(os.path.dirname(tab.path)))


def busy(*_a, **_k):
    raise safeio.TargetBusy("Soubor drží jiný program.")


def test_cancelled_question_leaves_no_copy(win, tab, talk):
    src, before = tab.path, read(tab.path)
    talk.no = "Začernění"
    for _ in range(3):
        assert not ops.save_over(win) and beside(tab) == ["smlouva.pdf"]
    talk.no = ""
    assert ops.save_over(win) and beside(win.tab()) == ["smlouva (1).pdf", "smlouva.pdf"]
    assert read(src[:-4] + " (1).pdf") == before != read(src)


def test_failed_write_leaves_no_copy(win, tab, talk, monkeypatch):
    before = read(tab.path)
    with monkeypatch.context() as m:
        m.setattr(safeio, "swap", busy)
        for _ in range(2):
            assert not ops.save_over(win)
    assert "jiný program" in talk.about("Uložení se nepodařilo") and beside(tab) == ["smlouva.pdf"] and read(tab.path) == before
    assert ops.save_over(win) and beside(win.tab()) == ["smlouva (1).pdf", "smlouva.pdf"]


def test_copy_stays_when_the_original_is_already_gone(win, tab, talk, monkeypatch):
    """Síťový disk: soubor se vyměnil, ale není celý. Kopie je teď jediná dobrá verze na disku."""
    src, before = tab.path, read(tab.path)
    with monkeypatch.context() as m:
        m.setattr(safeio, "_whole", lambda *a: False)
        assert not ops.save_over(win)
    assert read(src[:-4] + " (1).pdf") == before


def test_nothing_is_overwritten_when_the_copy_cannot_be_made(win, tab, talk, monkeypatch):
    before = read(tab.path)

    def full(_path):
        raise OSError(28, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(safeio, "backup", full)
        assert not ops.save_over(win)
    assert "Vedle nejde uložit kopii původní verze" in talk.about("Uložení se nepodařilo")
    assert read(tab.path) == before and beside(tab) == ["smlouva.pdf"] and tab.vdoc.dirty


def test_question_says_where_the_readable_version_stays(app, win, tab, talk, tmp_path):
    assert ops.save_over(win) and "„smlouva (1).pdf“" in talk.about("Začernění")
    talk.said.clear()
    blacken(app, win, win.tab(), 1)                                # podruhé v téže relaci další kopie nevzniká, čitelná zůstává ta první
    assert ops.save_over(win) and "„smlouva (1).pdf“" in talk.about("Začernění") and beside(win.tab()) == ["smlouva (1).pdf", "smlouva.pdf"]
    talk.said.clear()
    blacken(app, win, win.tab(), 2)
    assert ops.save_copy(win, str(tmp_path / "jina.pdf"))
    assert talk.about("Začernění") and "čitelná" not in talk.about("Začernění"), "kopie jinam nic nepřepisuje"


def test_no_word_about_a_copy_when_backups_are_off(win, tab, talk):
    win.cfg.set("files.backup", False, save=False)
    assert ops.save_over(win)
    assert talk.about("Začernění") and "čitelná" not in talk.about("Začernění") and beside(win.tab()) == ["smlouva.pdf"]


def test_overwriting_another_file_keeps_it_once(win, tab, talk, tmp_path):
    other = tmp_path / "slozka" / "jina.pdf"
    other.write_bytes(b"%PDF-1.4 puvodni")
    talk.no = "Začernění"
    for _ in range(2):
        assert not ops.save_copy(win, str(other)) and other.read_bytes() == b"%PDF-1.4 puvodni"
    assert beside(tab) == ["jina.pdf", "smlouva.pdf"]
    talk.no = ""
    assert ops.save_copy(win, str(other)) and "čitelná" not in talk.about("Začernění")
    assert (tmp_path / "slozka" / "jina (1).pdf").read_bytes() == b"%PDF-1.4 puvodni"


def test_other_place_after_a_failed_save_keeps_the_file_it_replaces(win, tab, talk, tmp_path, monkeypatch):
    other = tmp_path / "slozka" / "jina.pdf"
    other.write_bytes(b"%PDF-1.4 puvodni")
    real, tries = safeio.swap, []

    def first_fails(tmp, path, *a, **k):
        tries.append(path)
        return busy() if len(tries) == 1 else real(tmp, path, *a, **k)
    monkeypatch.setattr(safeio, "swap", first_fails)
    talk.pick, talk.path = 1, str(other)                           # „Vybrat jiné místo…“ a tam soubor, který už existuje
    assert ops.save_over(win) and win.tab().path == str(other)
    assert (tmp_path / "slozka" / "jina (1).pdf").read_bytes() == b"%PDF-1.4 puvodni"
    assert beside(win.tab()) == ["jina (1).pdf", "jina.pdf", "smlouva.pdf"]


def test_failed_shrink_leaves_no_copy(win, pdfs, tmp_path, talk, monkeypatch):
    win.open_path(copy_of(pdfs, "text", tmp_path, "velky.pdf"))
    target = tmp_path / "maly.pdf"
    target.write_bytes(b"%PDF-1.4 puvodni")
    monkeypatch.setattr(safeio, "swap", busy)
    try:
        tools_ui.shrink(win, preset="email", path=str(target))
    except OSError:
        pass
    assert target.read_bytes() == b"%PDF-1.4 puvodni" and not (tmp_path / "maly (1).pdf").exists()
