"""Odpovědi na komentáře, jejich stavy a seskupené značky z Acrobatu se při skládání dokumentu neztratí (D-100)."""
import pymupdf
import pytest

from pdfboy.core import annots, tools
from pdfboy.core.vdoc import VDoc

SECRET = "TAJNE JMENO"


def _reply(doc, page, to, text, **keys):
    a = page.add_text_annot(to.rect.tl, text)
    a.update()
    a.set_irt_xref(to.xref)
    for k, v in keys.items():
        doc.xref_set_key(a.xref, k, v)
    return a


def _reviewed(path):
    """Tři strany; na druhé je komentář s odpovědí, odpovědí na ni a stavem „Dokončeno“ a „Nahradit text“ (stříška + přeškrtnutí)."""
    d = pymupdf.open()
    for n in range(3):
        d.new_page().insert_text((72, 100), f"Strana {n + 1}: {SECRET} ve smlouve", fontsize=14)
    p = d[1]
    a = p.add_text_annot((300, 300), "Zkontrolovat castku")
    a.update()
    r = _reply(d, p, a, "Opraveno")
    _reply(d, p, r, "Diky")
    _reply(d, p, a, "Completed", StateModel="(Review)", State="(Completed)", F="30")
    caret = p.add_caret_annot((225, 90))
    caret.set_info(content="NOVE JMENO")
    caret.update()
    strike = p.add_strikeout_annot(p.search_for(SECRET)[0])
    strike.update()
    strike.set_irt_xref(caret.xref)
    d.xref_set_key(strike.xref, "RT", "/Group")
    d.save(path)
    return path


def _tree(page):
    """{(druh, text): text poznámky, na kterou odpovídá}; odkaz mimo stranu by byl None."""
    notes = {a.xref: a for a in page.annots()}
    text = {x: a.info["content"] or a.type[1] for x, a in notes.items()}
    return {(a.type[1], a.info["content"]): text.get(a.irt_xref) if a.irt_xref else "" for a in notes.values()}


WHOLE = {("Text", "Zkontrolovat castku"): "", ("Text", "Opraveno"): "Zkontrolovat castku", ("Text", "Diky"): "Opraveno",
         ("Text", "Completed"): "Zkontrolovat castku", ("Caret", "NOVE JMENO"): "", ("StrikeOut", ""): "NOVE JMENO"}


def _plain(path):
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), "Jiny dokument")
    d.save(path)
    return path


def _merged(work, src):
    out = str(work / "slouceno.pdf")
    tools.merge_files([_plain(str(work / "jiny.pdf")), src], out)
    return out, 2


def _way(change):
    def run(work, src):
        v, out = VDoc.open(_plain(str(work / "jiny.pdf"))), str(work / "ven.pdf")
        row = change(v, src)
        v.save_as(out)
        return out, row
    return run


WAYS = {"sloučení souborů": _merged,
        "vložený soubor": _way(lambda v, src: v.insert_file(1, src) and 2),
        "vyměněná strana": _way(lambda v, src: v.replace(0, src, 1) or 0)}


@pytest.mark.parametrize("way", list(WAYS))
def test_replies_come_along_with_the_page(work, way):
    out, row = WAYS[way](work, _reviewed(str(work / "posudek.pdf")))
    with pymupdf.open(out) as d:
        assert _tree(d[row]) == WHOLE
        assert all(not list(p.annots()) for p in d if p.number != row)
        assert d.xref_get_key(next(a.xref for a in d[row].annots() if a.type[1] == "StrikeOut"), "RT")[1] == "/Group"


def test_doubled_and_pasted_page_keeps_replies(work):
    v = VDoc.open(_reviewed(str(work / "posudek.pdf")))
    assert v.duplicate([1]) == [2]
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        assert _tree(d[1]) == WHOLE and _tree(d[2]) == WHOLE
        assert not {a.xref for a in d[1].annots()} & {a.xref for a in d[2].annots()}
    assert _tree(v.load(1)) == WHOLE, "otevřený dokument se uložením nemění"


def test_only_the_page_comes_not_the_rest_of_its_file(work):
    """Poznámka odkazuje na svou stranu a ta na celý soubor; do nového dokumentu smí jen vložená strana."""
    src = _reviewed(str(work / "posudek.pdf"))
    v = VDoc.open(_plain(str(work / "jiny.pdf")))
    v.replace(0, src, 1)
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        kinds = [d.xref_get_key(x, "Type")[1] for x in range(1, d.xref_length())]
        assert d.page_count == 1 and kinds.count("/Page") == 1


def test_reply_to_a_missing_comment_stays_as_a_comment(work):
    path = _reviewed(str(work / "posudek.pdf"))
    d = pymupdf.open(path)
    lost = d[0].add_text_annot((50, 50), "Puvodni")
    lost.update()
    _reply(d, d[1], lost, "Bez puvodni poznamky")
    d.saveIncr()
    v = VDoc.open(_plain(str(work / "jiny.pdf")))
    v.replace(0, path, 1)
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        assert _tree(d[0]) == {**WHOLE, ("Text", "Bez puvodni poznamky"): ""}


def test_note_written_right_in_the_list_of_the_page(work):
    """Některé programy nedají poznámce vlastní objekt; po vložení z ní býval odkaz do prázdna."""
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 100), "Smlouva")
    a = p.add_highlight_annot(pymupdf.Rect(72, 88, 120, 104))
    a.set_info(content="Vlozena")
    a.update()
    t = p.add_text_annot((200, 200), "Druha")
    t.update()
    d.xref_set_key(p.xref, "Annots", f"[{d.xref_object(a.xref, compressed=1)} {t.xref} 0 R]")
    path = str(work / "vstup.pdf")
    d.save(path)
    v = VDoc.open(_plain(str(work / "jiny.pdf")))
    v.insert_file(1, path)
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        assert _tree(d[1]) == {("Highlight", "Vlozena"): "", ("Text", "Druha"): ""}


def test_redacting_struck_text_removes_its_replacement_too(work):
    """Pruh přes přeškrtnuté jméno nesmí nechat v souboru stříšku s novým zněním, i když sama pod pruh nezasahuje."""
    v = VDoc.open(_reviewed(str(work / "posudek.pdf")))
    box = v.load(1).search_for(SECRET)[0]
    caret = next(a for a in v.load(1).annots() if a.type[1] == "Caret")
    v.sources[0].doc.xref_set_key(caret.xref, "Rect", f"[{box.x1 + 3} 740 {box.x1 + 9} 750]")
    annots.redact_mark(v, 1, [box])
    v.save_as(str(work / "ven.pdf"))
    with pymupdf.open(str(work / "ven.pdf")) as d:
        assert _tree(d[1]) == {k: t for k, t in WHOLE.items() if k[0] == "Text"}
        assert not any("NOVE JMENO" in d.xref_object(x) for x in range(1, d.xref_length()))
        assert SECRET not in d[1].get_text() and SECRET in d[0].get_text()
