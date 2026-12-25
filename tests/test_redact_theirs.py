"""Místa, která k začernění jen označil jiný program (kolega v Acrobatu) a nikdo to neprovedl. Text pod nimi v souboru pořád je: člověk
se to musí dozvědět, rozhodnout o tom sám a dialog nesmí tvrdit, že se začerní méně míst, než se opravdu začerní."""
import pymupdf
import pytest

from pdfboy.core import annots
from pdfboy.ui import dialogs, ops

from uihelp import pump


@pytest.fixture
def asked(monkeypatch):
    """Co se program zeptal; odpovědi se nastavují v .pick (výběr) a .go (potvrzení)."""
    class Asked(list):
        pick, go = 1, True
    log = Asked()
    monkeypatch.setattr(dialogs, "choice_hook", lambda title, text, options: (log.append((title, text, list(options))), (log.pick, False))[1])
    monkeypatch.setattr(dialogs, "confirm_hook", lambda title, text: (log.append((title, text, [])), log.go)[1])
    return log


@pytest.fixture
def theirs(app, win, tmp_path):
    """Dokument se třemi značkami od kolegy, pokaždé přes jméno, a se čtvrtým jménem bez značky."""
    with pymupdf.open() as d:
        for i in range(2):
            page = d.new_page()
            for k in range(2):
                page.insert_text((72, 100 + 40 * k), f"Pihovata{i}{k} zbytek")
                if (i, k) != (1, 1):
                    page.add_redact_annot(page.search_for(f"Pihovata{i}{k}")[0])
        d.save(tmp_path / "od kolegy.pdf")
    tab = win.open_path(str(tmp_path / "od kolegy.pdf"))
    pump(app)
    return tab


def words(path):
    with pymupdf.open(path) as d:
        return [w for p in d for w in p.get_text().split() if w != "zbytek"], sum(len(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for p in d)


def test_status_says_that_the_document_waits_for_blacking_out(win, theirs):
    assert theirs.vdoc.marked() == (0, 3) and not theirs.vdoc.dirty
    assert "k začernění: 3" in win.lbl["flags"].text()


def test_marks_may_stay_and_the_question_comes_once(app, win, theirs, asked, tmp_path):
    out = str(tmp_path / "ven.pdf")
    assert ops.save_copy(win, out)
    assert [t for t, _x, _o in asked] == ["Označeno, ale nezačerněno"] and "jsou 3 místa" in asked[0][1]
    assert words(out) == (["Pihovata00", "Pihovata01", "Pihovata10", "Pihovata11"], 3), "nechat být = nic se nezměnilo"
    annots.note(win.tab().vdoc, 0, pymupdf.Point(300, 500), "poznámka")
    asked.clear()
    assert ops.save_over(win) and "Označeno, ale nezačerněno" not in [t for t, _x, _o in asked]


def test_marks_can_be_carried_out(app, win, theirs, asked, tmp_path):
    asked.pick, out = 0, str(tmp_path / "ven.pdf")
    assert ops.save_copy(win, out)
    assert "začerněno oblastí: 3" in asked[1][1]
    assert words(out) == (["Pihovata11"], 0)


@pytest.mark.parametrize("pick, go", [(None, True), (0, False)])
def test_cancel_writes_nothing_and_asks_again(app, win, theirs, asked, tmp_path, pick, go):
    asked.pick, asked.go, out = pick, go, tmp_path / "ven.pdf"
    assert not ops.save_copy(win, str(out)) and not out.exists()
    assert theirs.vdoc.redact_pending == 0
    asked.pick, asked.go = 1, True
    asked.clear()
    assert ops.save_copy(win, str(out)) and len(asked) == 1


def test_dialog_counts_every_place_that_will_be_blacked_out(app, win, theirs, asked, tmp_path):
    out = str(tmp_path / "ven.pdf")
    annots.redact_mark(theirs.vdoc, 1, theirs.vdoc.load(1).search_for("Pihovata11"))
    assert theirs.vdoc.marked() == (1, 3)
    assert ops.save_copy(win, out)
    assert len(asked) == 1 and "začerněno oblastí: 4. Z toho označených dřív v jiném programu: 3." in asked[0][1]
    assert words(out) == ([], 0)


def test_deleting_their_mark_does_not_switch_off_my_own(app, win, theirs, asked, tmp_path):
    """Do 0.19.1 počítadlo po smazání cizí značky kleslo na nulu a vlastní místo se uložilo nezačerněné, bez dotazu."""
    v, out = theirs.vdoc, str(tmp_path / "ven.pdf")
    annots.redact_mark(v, 1, v.load(1).search_for("Pihovata11"))
    page = v.load(0)
    first = next(a.xref for a in page.annots())
    del page
    assert annots.delete_annot(v, 0, first) and v.marked() == (1, 2) and v.redact_pending == 3
    assert ops.save_copy(win, out)
    assert "začerněno oblastí: 3" in asked[0][1] and words(out) == (["Pihovata00"], 0)


def three(tmp_path):
    """Tři strany se stejným jménem."""
    with pymupdf.open() as d:
        for _ in range(3):
            d.new_page().insert_text((72, 100), "Pihovaty Dvorek")
        d.save(tmp_path / "tri.pdf")
    return str(tmp_path / "tri.pdf")


def test_marks_on_deleted_pages_do_not_count(app, win, asked, tmp_path):
    tab = win.open_path(three(tmp_path))
    v = tab.vdoc
    for row in range(2):
        annots.redact_mark(v, row, [pymupdf.Rect(300, 300, 340, 320)])
    v.delete([1])
    assert ops._redact_ok(win, tab) and "začerněno oblastí: 1" in asked[0][1]
    asked.clear()
    v.delete([0])
    assert ops._redact_ok(win, tab) and not asked, "označené strany jsou pryč, není se na co ptát"
    v.undo()
    v.undo()
    assert ops._redact_ok(win, tab) and "začerněno oblastí: 2" in asked[0][1] and v.redact_pending == 2


def test_showing_other_places_first_keeps_every_mark_after_undo(app, win, asked, tmp_path):
    tab = win.open_path(three(tmp_path))
    v = tab.vdoc
    annots.redact_mark(v, 0, v.load(0).search_for("Pihovaty Dvorek"))
    asked.pick = 1                                                 # „Nejdřív mi to ukaž“
    assert not ops.save_copy(win, str(tmp_path / "ven.pdf"))
    assert v.marked() == (3, 0) and v.redact_pending == 3
    v.undo()
    assert v.marked() == (1, 0) and v.redact_pending == 1
