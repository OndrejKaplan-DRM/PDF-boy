"""Nic omylem nepřepsat ani nesmazat: případy, které ve verzi 0.12.0 (6cc1dd0) ztratí data nebo práci. Hotové = všechny projdou."""
import os

import pymupdf
import pytest

from pdfboy.core import safeio
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops
from uihelp import copy_of, marks


@pytest.fixture()
def errors(monkeypatch):
    seen = []
    monkeypatch.setattr(dialogs, "error", lambda parent, title, text: seen.append((title, text)))
    return seen


def test_bad_result_never_replaces_original(win, pdfs, tmp_path, monkeypatch, errors):
    """Kontrola uloženého souboru musí proběhnout PŘED výměnou originálu, ne po ní."""
    src = copy_of(pdfs, "text", tmp_path)
    before = open(src, "rb").read()
    win.cfg.set("files.backup", False, save=False)
    win.open_path(src).view.goto(3)
    win.cmd.run("page.delete")
    real = VDoc.save_as

    def broken(self, path, rows=None, **kw):                                # vadný výsledek: chybí strany
        return real(self, path, [0, 1], **kw)
    monkeypatch.setattr(VDoc, "save_as", broken)
    assert not ops.save_over(win)
    assert "Originál zůstal beze změny" in errors[0][1]
    assert open(src, "rb").read() == before, "hláška tvrdí, že originál zůstal, a přitom je přepsaný"


def test_locked_target_keeps_work_in_window(win, app, pdfs, tmp_path, monkeypatch, errors):
    """Velký soubor (čte se z disku) a cíl drží jiný program: uložení selže, úpravy v okně musí zůstat použitelné."""
    from pdfboy.core import vdoc as vd
    monkeypatch.setattr(vd, "MEM_LIMIT", 0)
    win.cfg.set("files.mem_limit_mb", 0, save=False)
    src = copy_of(pdfs, "text", tmp_path)
    tab = win.open_path(src)
    assert tab.vdoc.sources[0].data is None
    tab.view.goto(3)
    win.cmd.run("page.delete")

    real = os.replace

    def busy(a, b):
        if os.path.abspath(b) == os.path.abspath(src):
            raise PermissionError(13, "soubor používá jiný proces", b)
        return real(a, b)
    monkeypatch.setattr(ops.os, "replace", busy)
    assert not ops.save_over(win)
    monkeypatch.setattr(ops.os, "replace", real)
    assert errors
    out = str(tmp_path / "zachrana.pdf")
    win.tab().vdoc.save_as(out)                                               # „tak to uložím jinam“
    assert marks(out) == [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12]


def test_new_file_under_old_name_is_backed_up(win, pdfs, tmp_path):
    """Uložím, zavřu, pod stejným jménem přijde jiný soubor, otevřu, upravím, Ctrl+S: musí se zeptat a zálohovat."""
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src).view.goto(3)
    win.cmd.run("page.delete")
    assert ops.save_over(win)
    win.close_tab()
    with open(pdfs["druhy"], "rb") as a, open(src, "wb") as b:
        other = a.read()
        b.write(other)
    win.open_path(src).view.goto(0)
    win.cmd.run("page.rot_right") if "page.rot_right" in getattr(win.cmd, "cmds", {}) else win.tab().vdoc.rotate([0], 90)
    asked = []
    dialogs.confirm_hook = lambda title, text: asked.append(title) or True
    assert ops.save_over(win)
    backups = [open(os.path.join(tmp_path, f), "rb").read() for f in os.listdir(tmp_path) if f.endswith(").pdf")]
    assert asked and other in backups, "nový soubor byl přepsán bez dotazu a bez zálohy"


def test_change_made_by_other_program_is_not_lost(win, pdfs, tmp_path):
    """Soubor mezitím uložil jiný program: druhé Ctrl+S ho nesmí tiše přepsat."""
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src).view.goto(3)
    win.cmd.run("page.delete")
    assert ops.save_over(win)
    win.tab().view.goto(3)
    win.cmd.run("page.delete")
    with open(pdfs["druhy"], "rb") as a, open(src, "wb") as b:
        other = a.read()
        b.write(other)
    os.utime(src, (1, 1))
    asked = []
    dialogs.confirm_hook = lambda title, text: asked.append(title) or True
    ops.save_over(win)
    kept = [f for r, _, fs in os.walk(tmp_path) for f in fs if open(os.path.join(r, f), "rb").read() == other]
    assert asked and kept, "cizí verze nezůstala v původním souboru ani v záloze"


def _rich(path):
    """Šest stran s přílohou, polem formuláře, odkazy v obsahu, skrytou vrstvou a popisky stran."""
    d = pymupdf.open()
    for i in range(6):
        d.new_page().insert_text((72, 72), f"strana {i + 1}")
    d[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(70, 100, 200, 120), "page": 4, "to": pymupdf.Point(0, 0)})
    d[4].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(70, 100, 200, 120), "page": 0, "to": pymupdf.Point(0, 0)})
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.field_value = "jmeno", pymupdf.PDF_WIDGET_TYPE_TEXT, "vyplněno"
    w.rect = pymupdf.Rect(50, 300, 250, 330)
    d[1].add_widget(w)
    d[1].draw_rect(pymupdf.Rect(100, 400, 300, 500), fill=(1, 0, 0), oc=d.add_ocg("Skrytá", on=False))
    d.embfile_add("priloha.txt", b"dulezita priloha", filename="priloha.txt")
    d.set_page_labels([{"startpage": 0, "prefix": "A-", "style": "D", "firstpagenum": 1}])
    d.save(path)
    d.close()
    return path


def _parts(path):
    with pymupdf.open(path) as d:
        return {"přílohy": d.embfile_count(), "odkazy uvnitř": sum(1 for p in d for x in p.get_links() if x["kind"] == pymupdf.LINK_GOTO),
                "vrstvy": [v["on"] for v in d.get_ocgs().values()], "pole": [x.field_value for p in d for x in (p.widgets() or [])],
                "popisky": bool(d.get_page_labels())}


@pytest.mark.parametrize("what", ["smazat", "přesunout", "vložit", "duplikovat"])
def test_page_operations_keep_the_rest_of_document(pdfs, tmp_path, what):
    """Práce se stranami nesmí tiše zahodit přílohy, odkazy v obsahu, vrstvy, formulář ani popisky stran."""
    src = _rich(str(tmp_path / "bohaty.pdf"))
    want = _parts(src)
    v = VDoc.open(src)
    {"smazat": lambda: v.delete([2]), "přesunout": lambda: v.move([5], 2), "vložit": lambda: v.insert_file(3, pdfs["druhy"]),
     "duplikovat": lambda: v.duplicate([2])}[what]()
    out = str(tmp_path / "vysledek.pdf")
    v.save_as(out)
    if what == "vložit":                                          # vložený soubor si přinese vlastní odkazy v obsahu
        want["odkazy uvnitř"] += _parts(pdfs["druhy"])["odkazy uvnitř"]
    assert _parts(out) == want


def test_interrupted_write_leaves_no_garbage_and_keeps_target(tmp_path):
    p = str(tmp_path / "a.pdf")
    safeio.atomic_write_bytes(p, b"puvodni")

    def half(tmp):
        with open(tmp, "wb") as f:
            f.write(b"pul")
        raise OSError(28, "disk je plný")
    with pytest.raises(OSError):
        safeio.atomic_write(p, half)
    assert open(p, "rb").read() == b"puvodni" and os.listdir(tmp_path) == ["a.pdf"]


def _groups(path):
    """Přepínače v souboru: {strana: [(hodnota skupiny, zapnutá kolečka, ví o nich skupina?)]}."""
    d = pymupdf.open(path)
    out = {}
    for page in d:
        for w in page.widgets():
            up = int(d.xref_get_key(w.xref, "Parent")[1].split()[0])
            out.setdefault(page.number, []).append((d.xref_get_key(up, "V")[1], w.field_value not in (False, "Off"),
                                                    f"{w.xref} 0 R" in d.xref_get_key(up, "Kids")[1]))
    n = d.is_form_pdf
    d.close()
    return n, out


def test_inserted_form_survives_every_save(work, pdfs):
    """Formulář vložený do dokumentu bez formuláře musí být i ve druhém a třetím uložení (0.13.0 ho od druhého tiše ztratila)."""
    from test_edits import _radio_doc
    _radio_doc(str(work / "formular.pdf"))
    v = VDoc.open(pdfs["text"])
    v.insert_file(2, str(work / "formular.pdf"))
    seen = []
    for k in range(3):
        v.save_as(str(work / f"ulozeno{k}.pdf"))
        seen.append(_groups(str(work / f"ulozeno{k}.pdf")))
    assert seen[0] == seen[1] == seen[2]
    n, groups = seen[0]
    assert n and groups == {2: [("/Choice1", True, True), ("/Choice1", False, True)]}
    v.close()


def test_doubled_form_page_can_be_used_again(work, pdfs):
    """Zdvojená strana s přepínači: skupina ví o svých kolečkách a uložený soubor jde vložit do jiného i znovu zdvojit."""
    from test_edits import _radio_doc
    v, _ = _radio_doc(str(work / "formular.pdf"))
    v.duplicate([0])
    v.save_as(str(work / "zdvojeny.pdf"))
    n, groups = _groups(str(work / "zdvojeny.pdf"))
    assert n and sorted(groups) == [0, 1] and all(known for page in groups.values() for *_x, known in page)
    other = VDoc.open(pdfs["druhy"])
    other.insert_file(1, str(work / "zdvojeny.pdf"))
    other.duplicate([1])
    other.save_as(str(work / "dal.pdf"))
    n, groups = _groups(str(work / "dal.pdf"))
    assert n and len(groups) == 3 and all(known for page in groups.values() for *_x, known in page)


def test_shrinking_over_a_file_keeps_the_old_one(win, pdfs, tmp_path):
    """Zmenšené obrázky nejdou vrátit: když se zmenšená kopie uloží přes existující soubor, jeho verze zůstane vedle."""
    from pdfboy.ui import tools_ui
    src = copy_of(pdfs, "sken", tmp_path)
    before = open(src, "rb").read()
    win.open_path(src)
    assert tools_ui.shrink(win, preset="email", path=src)
    kept = [f for f in os.listdir(tmp_path) if f.endswith(".pdf") and f != os.path.basename(src)]
    assert len(kept) == 1 and open(tmp_path / kept[0], "rb").read() == before
    assert open(src, "rb").read() != before


def test_command_line_never_overwrites_silently(pdfs, tmp_path, capsys):
    """`sloucit a.pdf b.pdf c.pdf` bez jména výstupu bere jako výstup a.pdf: jeho původní verze musí zůstat vedle."""
    from pdfboy import cli
    a, b = copy_of(pdfs, "text", tmp_path, "a.pdf"), copy_of(pdfs, "druhy", tmp_path, "b.pdf")
    before = open(a, "rb").read()
    assert not cli.main(["sloucit", a, b])
    assert open(tmp_path / "a (1).pdf", "rb").read() == before and "a (1).pdf" in capsys.readouterr().err
    assert not cli.main(["otocit", b, "90", b])
    assert (tmp_path / "b (1).pdf").exists()
