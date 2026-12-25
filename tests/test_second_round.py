"""Druhé kolo prověrky (2026-12-25): zaheslovaný dokument po pádu a po uložení, začernění a poznámky na sousedním řádku."""
import os

import pymupdf
import pytest

from pdfboy.core import annots, recovery
from pdfboy.core.vdoc import VDoc


def test_locked_document_survives_a_crash_after_saving(pdfs, tmp_path):
    """Uložení (i tisk nebo převod) zaheslovaného dokumentu s úpravou nesmí zkazit další záchranné otisky."""
    v = VDoc.open(pdfs["heslo"], "tajne")
    session = recovery.Session(str(tmp_path / "nastaveni"))
    annots.note(v, 0, (100, 100), "před uložením")
    v.save_as(str(tmp_path / "ven.pdf"), expect=v.page_count)
    v.mark_clean()
    annots.note(v, 0, (100, 200), "po uložení")
    text = v.load(1).get_text()
    session.snapshot("d", v, 0.0)()
    w, _note = recovery.load(os.path.join(session.folder, "d"), lambda *_a: "tajne")
    try:
        assert w.load(1).get_text() == text
        assert [a["text"] for a in annots.list_annots(w)] == ["před uložením", "po uložení"]
    finally:
        w.close()
        session.close()
        v.close()


def test_saving_keeps_the_owner_password_and_rights(pdfs, tmp_path):
    """Kdo zná jen heslo pro čtení, nesmí uložením komentáře získat plná práva a majitel nesmí přijít o své heslo."""
    out = str(tmp_path / "ven.pdf")
    v = VDoc.open(pdfs["heslo"], "tajne")
    annots.note(v, 0, (100, 100), "komentář")
    v.save_as(out, expect=v.page_count)
    v.close()
    for password, level in (("tajne", 2), ("vlastnik", 4)):       # 2 = čtenář, 4 = majitel
        for path in (pdfs["heslo"], out):
            d = pymupdf.open(path)
            assert d.authenticate(password) == level, (password, path)
            d.close()


@pytest.mark.parametrize("edited", [False, True])
@pytest.mark.parametrize("main,foreign,opens_with", [("text", "heslo", None), ("heslo", "text", "tajne")])
def test_pages_from_another_file_follow_the_password_of_the_document(pdfs, tmp_path, main, foreign, opens_with, edited):
    """Strany vložené z jiného souboru jdou vytáhnout i uložit, i když je zaheslovaný jen jeden z nich."""
    words = {"text": None, "heslo": "tajne"}
    v = VDoc.open(pdfs[main], words[main])
    at = v.page_count
    v.insert_file(at, pdfs[foreign], words[foreign])
    text = v.load(at).get_text()
    if edited:
        annots.note(v, at, (100, 100), "poznámka")
    for name, rows in (("strany.pdf", [at]), ("celé.pdf", None)):
        v.save_as(str(tmp_path / name), rows)
        d = pymupdf.open(str(tmp_path / name))
        assert bool(d.needs_pass) is bool(opens_with), name
        assert not opens_with or d.authenticate(opens_with), name
        assert d[0 if rows else at].get_text() == text
        d.close()
    v.close()


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("kind,style", [("highlight", "rovné"), ("highlight", "fixa"), ("underline", "rovné"), ("strikeout", "rovné")])
def test_redaction_leaves_marks_on_the_next_line(pdfs, tmp_path, kind, style, turn):
    """Rámečky sousedních řádků se o pár bodů překrývají; zvýraznění s komentářem o řádek níž není pod pruhem."""
    v = VDoc.open(pdfs["druhy"])
    lines: dict[int, list] = {}
    for w in v.load(0).get_text("words"):
        lines.setdefault(round(w[3]), []).append(pymupdf.Rect(w[:4]))
    rows = [lines[k] for k in sorted(lines)]
    at = next(k for k in range(1, len(rows) - 1) if len(rows[k]) > 4 and rows[k][0].y1 > rows[k + 1][0].y0)
    annots.redact_mark(v, 0, [rows[at][0] | rows[at][2]])
    annots.markup(v, 0, rows[at + 1][:4], kind, content="zůstat", style=style)
    annots.markup(v, 0, rows[at][1:5], kind, content="zmizet", style=style)
    v.rotate([0], turn)
    out = str(tmp_path / "ven.pdf")
    v.save_as(out, expect=v.page_count)
    v.close()
    d = pymupdf.open(out)
    left = [(a.info or {}).get("content") for a in d[0].annots()]
    d.close()
    assert left == ["zůstat"]


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_redaction_leaves_a_note_beside_the_bar(pdfs, tmp_path, turn):
    """Ikonka komentáře na otočené straně mění místo až po otočení; vedle pruhu musí zůstat při každém otočení."""
    v = VDoc.open(pdfs["druhy"])
    word = pymupdf.Rect(v.load(0).get_text("words")[12][:4])
    annots.redact_mark(v, 0, [word])
    annots.note(v, 0, (word.x1 + 6, word.y0 - 2), "vedle")
    v.rotate([0], turn)
    out = str(tmp_path / "ven.pdf")
    v.save_as(out, expect=v.page_count)
    v.close()
    d = pymupdf.open(out)
    left = [(a.info or {}).get("content") for a in d[0].annots()]
    d.close()
    assert left == ["vedle"]
