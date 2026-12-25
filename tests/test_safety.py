"""Nic omylem nepřepsat ani nesmazat: ukládání, cizí změny na disku, slučování a práce se stranami (D-068, D-069).
Případy vzešly z prověrky a z rešerše 2026-12-24; ve verzi 0.12.0 většina z nich přišla o data."""
import os

import pymupdf
import pytest

from pdfboy.core import safeio
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import dialogs, ops, ops_pages
from uihelp import copy_of, marks


@pytest.fixture()
def errors(monkeypatch):
    seen = []
    monkeypatch.setattr(dialogs, "error", lambda parent, title, text: seen.append((title, text)))
    return seen


@pytest.fixture()
def asked(monkeypatch):
    """Otázky s tlačítky: `asked.pick` je pořadí tlačítka, které se zmáčkne (None = storno)."""
    class Asked(list):
        pick = 0

    seen = Asked()

    def choice(title, text, options):
        seen.append((title, text, options))
        return seen.pick, False
    monkeypatch.setattr(dialogs, "choice_hook", choice)
    return seen


def read(path) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def drop_page(win, row=3):
    win.tab().view.goto(row)
    win.cmd.run("page.delete")


def foreign_save(src, pdfs) -> bytes:
    """Soubor přepíše jiný program."""
    other = read(pdfs["druhy"])
    with open(src, "wb") as f:
        f.write(other)
    os.utime(src, (os.path.getmtime(src) + 50,) * 2)
    return other


def files(folder) -> dict:
    return {f: read(os.path.join(folder, f)) for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))}


# ---------- uložení, které se nepovede ----------
def test_bad_result_never_replaces_original(win, pdfs, tmp_path, monkeypatch, asked):
    """Kontrola uloženého souboru proběhne PŘED výměnou originálu, ne po ní."""
    src = copy_of(pdfs, "text", tmp_path)
    before = read(src)
    win.cfg.set("files.backup", False, save=False)
    win.open_path(src)
    drop_page(win)
    real = VDoc.build
    monkeypatch.setattr(VDoc, "build", lambda self, rows=None: real(self, [0, 1] if rows is None else rows))   # chybí strany
    asked.pick = None
    assert not ops.save_over(win)
    assert "Originál zůstal beze změny" in asked[0][1] and read(src) == before
    monkeypatch.setattr(VDoc, "build", real)
    assert ops.save_over(win, asked=True) and marks(src) == [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12]


def test_disk_writing_zeros_is_caught(win, pdfs, tmp_path, monkeypatch, asked):
    """Síťový disk místo dat zapíše nuly: původní soubor zůstane, i když se v téhle relaci už jednou ukládalo."""
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src)
    drop_page(win)
    assert ops.save_over(win)
    good = read(src)
    drop_page(win, 0)
    real = pymupdf.Document.save

    def zeros(self, target, *a, **k):
        real(self, target, *a, **k)
        with open(target, "r+b") as f:
            f.write(b"\0" * os.path.getsize(target))
    monkeypatch.setattr(pymupdf.Document, "save", zeros)
    asked.pick = None
    assert not ops.save_over(win) and read(src) == good
    assert win.tab().vdoc.dirty and not [f for f in os.listdir(tmp_path) if f.endswith(".tmp")]


def test_emptied_pages_are_caught(pdfs, tmp_path):
    """Strana po uložení bez obsahu (Acrobat to uměl) se pozná podle obrazu."""
    from pdfboy.core import vdoc
    full, empty = str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")
    v = VDoc.open(pdfs["text"])
    v.save_as(full)
    doc = v.build()
    before = vdoc.ink(doc)
    vdoc.verify_saved(full, 12, None, before)
    doc.update_stream(doc[0].get_contents()[0], b" ")
    doc.save(empty)
    with pytest.raises(OSError, match="straně 1"):
        vdoc.verify_saved(empty, 12, None, before)


@pytest.mark.parametrize("big", [False, True])
def test_locked_target_offers_another_way(win, pdfs, tmp_path, monkeypatch, asked, errors, big):
    """Cíl drží jiný program: originál zůstane, práce taky, a jedním kliknutím je uložená vedle.
    Velký soubor se čte rovnou z disku, tam je nová verze vedle hned."""
    from pdfboy.core import vdoc as vd
    if big:
        monkeypatch.setattr(vd, "MEM_LIMIT", 0)
        win.cfg.set("files.mem_limit_mb", 0, save=False)
    src = copy_of(pdfs, "text", tmp_path)
    before = read(src)
    tab = win.open_path(src)
    assert (tab.vdoc.sources[0].data is None) == big
    drop_page(win)
    real = os.replace

    def busy(a, b):
        if os.path.abspath(b) == os.path.abspath(src):
            raise PermissionError(13, "soubor používá jiný proces", b)
        return real(a, b)
    monkeypatch.setattr(os, "replace", busy)
    monkeypatch.setattr(safeio.time, "sleep", lambda s: None)
    ok = ops.save_over(win)
    want = [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12]
    assert read(src) == before and marks(win.tab().path) == want and win.tab().path != src and not win.tab().vdoc.dirty
    if big:
        assert not ok and "nová verze" in errors[0][1]
    else:
        assert ok and "otevřený jiný program" in asked[0][1]


# ---------- soubor na disku se mezitím změnil ----------
def test_new_file_under_old_name_is_backed_up(win, pdfs, tmp_path):
    """Uložím, zavřu, pod stejným jménem přijde jiný soubor, otevřu, upravím, Ctrl+S: zeptá se a zazálohuje ho."""
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src)
    drop_page(win)
    assert ops.save_over(win)
    win.close_tab()
    other = foreign_save(src, pdfs)
    win.open_path(src)
    win.tab().vdoc.rotate([0], 90)
    seen = []
    dialogs.confirm_hook = lambda title, text: seen.append(title) or True
    assert ops.save_over(win)
    assert seen and other in files(tmp_path).values()


@pytest.mark.parametrize("pick", [None, 0, 1])
def test_change_made_by_other_program_is_not_lost(win, pdfs, tmp_path, asked, pick):
    """Soubor mezitím uložil jiný program: storno nic neudělá, jinak vznikne kopie vedle, nebo záloha cizí verze."""
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src)
    drop_page(win)
    assert ops.save_over(win)
    drop_page(win)
    other = foreign_save(src, pdfs)
    win._reload_changed()
    win._reload_changed()                                          # opakované hlášení o změně nesmí pojistku zrušit
    assert win.tab().vdoc.dirty and "na disku změnil" in win.statusBar().currentMessage()
    asked.pick = pick
    assert ops.save_over(win) == (pick is not None)
    now = files(tmp_path)
    assert asked[0][0] == "Na disku je novější verze" and other in now.values()
    if pick == 0:
        assert read(src) == other and "(upraveno)" in win.tab().path
    if pick == 1:
        assert marks(src) == [1, 2, 3, 6, 7, 8, 9, 10, 11, 12]


def test_background_reload_keeps_current_tab(win, pdfs, tmp_path):
    a, b = copy_of(pdfs, "text", tmp_path), copy_of(pdfs, "druhy", tmp_path)
    win.open_path(a)
    win.open_path(b)
    with pymupdf.open(a) as d:
        d.delete_page(0)
        data = d.tobytes()
    with open(a, "wb") as f:
        f.write(data)
    os.utime(a, (os.path.getmtime(a) + 50,) * 2)
    win._reload_changed()
    assert win.tab().path == b and next(t for t in win.all_tabs() if t.path == a).vdoc.page_count == 11


# ---------- po uložení ----------
def test_undo_survives_saving(win, pdfs, tmp_path):
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src)
    drop_page(win)
    assert ops.save_over(win) and not win.tab().vdoc.dirty
    win.cmd.run("edit.undo")
    assert win.tab().vdoc.page_count == 12 and win.tab().vdoc.dirty
    assert ops.save_over(win) and marks(src) == list(range(1, 13))
    win.cmd.run("edit.redo")
    assert ops.save_over(win) and marks(src) == [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12]


def test_inserting_the_saved_file_takes_what_is_on_disk(win, pdfs, tmp_path):
    """Po uložení je na disku jiný obsah než v paměti z otevření: vložit se má ten z disku."""
    src = copy_of(pdfs, "text", tmp_path)
    win.open_path(src)
    drop_page(win)
    ops.save_over(win)
    v = win.tab().vdoc
    v.insert_file(v.page_count, src)
    assert v.page_count == 22


# ---------- výstupy příkazů a kopie ----------
def test_extract_never_overwrites_open_document_and_backs_up_others(win, pdfs, tmp_path, errors):
    src, other = copy_of(pdfs, "text", tmp_path), copy_of(pdfs, "druhy", tmp_path)
    win.open_path(src)
    orig, before = read(src), read(other)
    fields = {"rows": "1-2", "path": src, "remove": False, "open": False}
    dialogs.ask_hook = lambda title, f: dict(fields)
    ops_pages.extract(win)
    assert read(src) == orig and errors and "otevřený" in errors[0][0]
    fields["path"] = other
    dialogs.confirm_hook = lambda title, text: False
    ops_pages.extract(win)
    assert read(other) == before
    seen = []
    dialogs.confirm_hook = lambda title, text: seen.append(title) or True
    ops_pages.extract(win)
    assert seen and marks(other) == [1, 2] and before in files(tmp_path).values()


def test_copy_over_existing_file_keeps_the_old_one(win, pdfs, tmp_path, errors):
    src, other, third = copy_of(pdfs, "text", tmp_path), copy_of(pdfs, "druhy", tmp_path), copy_of(pdfs, "ruzne", tmp_path)
    before = read(other)
    win.open_path(third)
    win.open_path(src)
    drop_page(win)
    dialogs.path_hook = lambda title, default: other
    assert ops.save_copy(win) and before in files(tmp_path).values() and len(marks(other)) == 11
    drop_page(win)
    dialogs.path_hook = lambda title, default: third                # soubor otevřený v jiné záložce
    assert not ops.save_copy(win) and errors and read(third) == read(pdfs["ruzne"])


# ---------- slučování ----------
def test_merge_names_every_file_that_did_not_get_in(win, pdfs, tmp_path, errors):
    cut, junk = str(tmp_path / "useknuty.pdf"), str(tmp_path / "nesmysl.pdf")
    with open(cut, "wb") as f:
        f.write(read(pdfs["text"])[:3000])
    with open(junk, "wb") as f:
        f.write(b"%PDF-1.7\nnesmysl")
    tab = ops.merge_new(win, [pdfs["druhy"], cut, junk, pdfs["text"]])
    assert tab.vdoc.page_count == 17 and "2 soubory z 4" in win.statusBar().currentMessage()
    assert "useknuty.pdf" in errors[0][1] and "nesmysl.pdf" in errors[0][1] and "Vloženo 2 z 4" in errors[0][1]


def test_repaired_file_is_reported(win, pdfs, tmp_path, errors):
    tab = ops.merge_new(win, [pdfs["druhy"], pdfs["vadny"]])
    assert tab.vdoc.page_count > 5 and "poškozený" in errors[0][1] and "vadny" in errors[0][1]


# ---------- práce se stranami nesmí zahodit zbytek dokumentu ----------
def _rich(path):
    """Šest stran s přílohou, polem formuláře, odkazy v obsahu, skrytou vrstvou, popisky stran a záložkami."""
    d = pymupdf.open()
    for i in range(6):
        d.new_page().insert_text((72, 72), f"strana {i + 1}")
    for a, b in ((0, 4), (4, 0)):
        d[a].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(70, 100, 200, 120), "page": b, "to": pymupdf.Point(0, 0)})
    for row, name in ((1, "jmeno"), (2, "druhe")):
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.field_value = name, pymupdf.PDF_WIDGET_TYPE_TEXT, "vyplneno"
        w.rect = pymupdf.Rect(50, 300, 250, 330)
        d[row].add_widget(w)
    d[1].draw_rect(pymupdf.Rect(100, 400, 300, 500), fill=(1, 0, 0), oc=d.add_ocg("Skryta", on=False))
    d.embfile_add("priloha.txt", b"dulezita priloha", filename="priloha.txt")
    d.set_page_labels([{"startpage": 0, "prefix": "A-", "style": "D", "firstpagenum": 1}])
    d.set_toc([[1, "Prvni", 1], [2, "Pod", 2], [1, "Paty", 5]])
    d.xref_set_key(d.pdf_catalog(), "Lang", "(cs-CZ)")
    d.save(path)
    d.close()
    return path


def _parts(path) -> dict:
    with pymupdf.open(path) as d:
        cat = d.pdf_catalog()
        return {"přílohy": [d.embfile_get(n) for n in d.embfile_names()], "jazyk": d.xref_get_key(cat, "Lang")[1],
                "odkazy": sum(x["kind"] == pymupdf.LINK_GOTO for p in d for x in p.get_links()),
                "vrstvy": {v["name"]: v["on"] for v in d.get_ocgs().values()},
                "formulář": len(d.xref_get_key(cat, "AcroForm/Fields")[1].split(" R")) - 1 or d.is_form_pdf,
                "pole": sorted(w.field_name for p in d for w in p.widgets()),
                "záložky": [t[1] for t in d.get_toc()], "popisky": [p.get_label() for p in d]}


@pytest.mark.parametrize("what", ["smazat", "přesunout", "vložit", "duplikovat"])
def test_page_operations_keep_the_rest_of_document(pdfs, tmp_path, what):
    src = _rich(str(tmp_path / "bohaty.pdf"))
    was = _parts(src)
    v = VDoc.open(src)
    {"smazat": lambda: v.delete([2]), "přesunout": lambda: v.move([5], 2), "vložit": lambda: v.insert_file(3, pdfs["druhy"]),
     "duplikovat": lambda: v.duplicate([1])}[what]()
    out = str(tmp_path / "vysledek.pdf")
    v.save_as(out)
    now = _parts(out)
    for key in ("přílohy", "jazyk", "vrstvy", "záložky"):
        extra = ["druhý dokument"] if what == "vložit" and key == "záložky" else []
        assert now[key] == was[key] or (extra and [x for x in now[key] if x not in extra] == was[key]), key
    assert now["odkazy"] >= was["odkazy"]
    labels = ["A-1", "A-2", "A-3", "A-4", "A-5", "A-6"]
    if what == "smazat":
        assert now["pole"] == ["jmeno"] and now["popisky"] == ["A-1", "A-2", "A-4", "A-5", "A-6"]
        with pymupdf.open(out) as d:                               # obsah smazané strany v souboru nezůstal
            assert not any(b"strana 3" in (d.xref_stream(x) or b"") for x in range(1, d.xref_length()) if d.xref_is_stream(x))
    elif what == "duplikovat":
        assert len(now["pole"]) == 3 and now["popisky"] == labels[:2] + ["A-2"] + labels[2:]
    elif what == "vložit":
        assert now["pole"] == was["pole"] and [x for x in now["popisky"] if x.startswith("A-")] == labels
    else:
        assert now["pole"] == was["pole"] and now["popisky"] == ["A-1", "A-2", "A-6", "A-3", "A-4", "A-5"]


def test_merge_carries_attachments_and_hidden_layers(pdfs, tmp_path):
    a, b = _rich(str(tmp_path / "a.pdf")), _rich(str(tmp_path / "b.pdf"))
    v = VDoc()
    v.insert_file(0, pdfs["druhy"])
    v.insert_file(5, a)
    v.insert_file(11, b)
    out = str(tmp_path / "spolu.pdf")
    v.save_as(out)
    with pymupdf.open(out) as d:
        assert d.page_count == 17 and d.embfile_count() == 2
        assert [o["on"] for o in d.get_ocgs().values()] in ([False], [False, False]), "stejné vrstvy uložení smí spojit v jednu"
        assert [t[1] for t in d.get_toc() if t[0] == 1] == ["druhý dokument", "a", "b"]
        assert [(p.number, x["page"]) for p in d for x in p.get_links() if x["kind"] == pymupdf.LINK_GOTO and p.number > 4] == \
            [(5, 9), (9, 5), (11, 15), (15, 11)]


def test_extracted_pages_do_not_carry_attachments(tmp_path):
    """Vytažená strana jde často někomu poslat: přílohy celého dokumentu v ní nemají co dělat."""
    v = VDoc.open(_rich(str(tmp_path / "bohaty.pdf")))
    out = str(tmp_path / "vytah.pdf")
    v.save_as(out, [0, 1])
    with pymupdf.open(out) as d:
        assert d.page_count == 2 and d.embfile_count() == 0


# ---------- zápis a nastavení ----------
def test_interrupted_write_leaves_no_garbage_and_keeps_target(tmp_path):
    p = str(tmp_path / "a.pdf")
    safeio.atomic_write_bytes(p, b"puvodni")

    def half(tmp):
        with open(tmp, "wb") as f:
            f.write(b"pul")
        raise OSError(28, "disk je plný")
    with pytest.raises(OSError):
        safeio.atomic_write(p, half)
    assert read(p) == b"puvodni" and os.listdir(tmp_path) == ["a.pdf"]


def test_damaged_settings_are_put_aside(tmp_path):
    from pdfboy.config import Config
    with open(tmp_path / "stav.json", "w", encoding="utf-8") as f:
        f.write('{"oblibene": ["/slozka"], "rec')
    cfg = Config(str(tmp_path))
    cfg.save_state()
    assert "oblibene" in (tmp_path / "stav.vadny.json").read_text(encoding="utf-8")


def test_info_after_saving_describes_the_new_file(win, app, work, pdfs, monkeypatch):
    """Záložka po uložení zůstává s původními zdroji; okno informací, podpisy a porovnání musí mluvit o tom, co je vidět."""
    from pdfboy.ui import dialogs, ops_view, tools_ui
    path = copy_of(pdfs, "text", work, "a.pdf")
    tab = win.open_path(path)
    n = tab.vdoc.page_count
    tab.vdoc.delete([0, 1])
    out = str(work / "b.pdf")
    assert ops.save_copy(win, out)
    assert tab.path == out and tab.vdoc.file_source().doc.page_count == n - 2
    seen = {}

    class Dlg:
        def __init__(self, _win, title, sections, deep_fn=None):
            seen["title"], seen["data"] = title, dict(sections)

        def exec(self):
            return 0
    monkeypatch.setattr(dialogs, "InfoDialog", Dlg)
    ops_view.show_info(win)
    assert dict(seen["data"]["Dokument"])["Počet stran"] == str(n - 2)
    assert {p[2] for p in tools_ui.compare_look(win, out)["pairs"]} == {"stejné"}
