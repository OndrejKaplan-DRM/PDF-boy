"""Náhodná práce s dokumentem: desítky náhodných kroků a po každém porovnání s tím, co má platit.

- Zpět vrátí přesně předchozí stav, Znovu přesně stav po kroku a Zpět až na začátek vrátí otevřený soubor.
- Uložený soubor po otevření odpovídá oknu (strany, pořadí, otočení, ořez, poznámky, hodnoty polí); okno se uložením nezmění.
- Záchranný otisk po načtení odpovídá oknu.
- Začernění odstraní text pod pruhem a nic mimo něj: slova, pole ani poznámky.
- Vložené soubory na disku se nezmění.

Nalezená chyba vypíše semínko a poslední kroky; stejné semínko dá vždycky stejný průběh.
Delší běh: NAHODA=0:300 python -m pytest tests/test_nahodna_prace.py (průchod trvá asi 1,5 s)."""
import hashlib
import os
import random
import re

import pymupdf
import pytest

from pdfboy.core import annots, edits, recovery
from pdfboy.core.vdoc import VDoc

STEPS = 60
FIRST, LAST = (int(x) for x in os.environ.get("NAHODA", "0:16").split(":"))
PASSWORD = "tajne"
NOT_NOTES = (pymupdf.PDF_ANNOT_LINK, pymupdf.PDF_ANNOT_WIDGET, pymupdf.PDF_ANNOT_POPUP, pymupdf.PDF_ANNOT_REDACT)
ON_TEXT = ("Highlight", "Underline", "StrikeOut")
TAG = re.compile(r"UNIKAT(\d{4})\s*(\w*)")                       # značka strany z gen_pdfs
PARTS = ("značka", "otočení", "poznámky", "pole", "rozměr")
OPS = ("move", "delete", "rotate", "duplicate", "reverse", "insert", "replace", "note", "mark", "write", "stamp", "shape", "water",
       "field", "crop", "uncrop", "redact", "drop_note", "move_note", "undo", "undo", "undo", "redo", "redo", "save", "save", "rescue")


# ---------- otisky ----------
def look(page, turn: int = 0) -> tuple:
    """Co je na straně vidět: (značka, otočení, poznámky, hodnoty polí, rozměr)."""
    tag = TAG.search(page.get_text())
    notes = []
    for a in page.annots():
        if a.type[0] not in NOT_NOTES:
            at = (0, 0) if a.type[1] == "Text" else (round(a.rect.x0), round(a.rect.y0))   # ikonka na otočené straně mění místo
            notes.append((a.type[1], (a.info or {}).get("content", ""), *at))
    fields = sorted((w.field_type, str(w.field_value)) for w in page.widgets())
    box = page.cropbox
    return (tag.groups() if tag else ("-", str(len(page.get_images()))), (page.rotation + turn) % 360, tuple(sorted(notes)),
            tuple(fields), (round(box.width), round(box.height)))


def shown(v: VDoc) -> list:
    return [look(v.load(i), v.pages[i].rot) for i in range(v.page_count)]


def saved(path: str, password: str | None) -> list:
    d = pymupdf.open(path)
    try:
        assert not d.needs_pass or (password and d.authenticate(password)), "uložený soubor nejde otevřít heslem"
        return [look(p) for p in d]
    finally:
        d.close()


def difference(want: list, got: list) -> str:
    if len(want) != len(got):
        return f"stran {len(got)} místo {len(want)}"
    for i, (a, b) in enumerate(zip(want, got)):
        for name, x, y in zip(PARTS, a, b):
            if x != y:
                return f"strana {i + 1}, {name}: má být {x}, je {y}"
    return ""


def words(page) -> list:
    """Slova strany bez poznámek a polí: [(obdélník, text)]."""
    d = pymupdf.open()
    d.insert_pdf(page.parent, from_page=page.number, to_page=page.number, annots=False, links=False, widgets=False)
    try:
        return [(pymupdf.Rect(w[:4]), w[4]) for w in d[0].get_text("words")]
    finally:
        d.close()


# ---------- začernění ----------
def expect_redacted(v: VDoc) -> list[dict]:
    """Co má po začernění zbýt na každé straně; počítá se před uložením."""
    out = []
    for i in range(v.page_count):
        page = v.load(i)
        bars = [pymupdf.Rect(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]

        def free(a) -> bool:
            for b in bars:
                high = min(a.rect.y1, b.y1) - max(a.rect.y0, b.y0)
                if a.rect.intersects(b) and (a.type[1] not in ON_TEXT or high > 0.3 * min(a.rect.height, b.height)):
                    return False
            return True
        out.append({"bars": bars, "words": words(page),
                    "notes": {(a.type[1], (a.info or {}).get("content", "")) for a in page.annots() if a.type[0] not in NOT_NOTES and free(a)},
                    "fields": [(w.field_type, str(w.field_value)) for w in page.widgets() if not any(w.rect.intersects(b) for b in bars)]})
    return out


def check_redacted(path: str, password: str | None, want: list[dict]) -> str:
    d = pymupdf.open(path)
    try:
        if d.needs_pass:
            d.authenticate(password or "")
        for i, (page, w) in enumerate(zip(d, want)):
            notes = {(a.type[1], (a.info or {}).get("content", "")) for a in page.annots()}
            if w["notes"] - notes:
                return f"strana {i + 1}: zmizela poznámka mimo pruh {w['notes'] - notes}"
            fields = [(f.field_type, str(f.field_value)) for f in page.widgets()]
            for f in w["fields"]:
                if f not in fields:
                    return f"strana {i + 1}: zmizelo pole mimo pruh {f}"
                fields.remove(f)
            left = [t for _r, t in words(page)]
            for r, t in w["words"]:
                core = r + (0.5, 0.2 * r.height, -0.5, -0.2 * r.height)
                if t not in left and not any(b.intersects(r) for b in w["bars"]):
                    return f"strana {i + 1}: zmizelo slovo mimo pruh {t!r}"
                if any(b.contains(core) for b in w["bars"]) and left.count(t) >= sum(t == x for _q, x in w["words"]):
                    return f"strana {i + 1}: pod pruhem zůstalo slovo {t!r}"
        return ""
    finally:
        d.close()


# ---------- průchod ----------
class Walk:
    def __init__(self, seed: int, files: dict, folder: str):
        self.rnd, self.files, self.folder = random.Random(seed), files, folder
        start = self.rnd.choice([k for k in ("text", "ruzne", "formular", "heslo", "druhy", "sken", "podepsany") if k in files])
        self.v = VDoc.open(files[start], PASSWORD if start == "heslo" else None)
        self.rescue = recovery.Session(os.path.join(folder, "nastaveni"))
        self.log = [f"otevřít {start}"]
        self.past: list[list] = []
        self.future: list[list] = []
        self.now = shown(self.v)

    def close(self):
        self.rescue.close()
        self.v.close()

    def did(self, name: str, fn) -> None:
        """Provede krok a zapíše stav před ním; krok, který nic nezměnil, nesmí změnit ani okno."""
        depth, before = len(self.v._undo), self.now
        fn()
        self.log.append(name)
        self.now = shown(self.v)
        if len(self.v._undo) == depth:
            assert self.now == before, f"{name} změnilo dokument bez kroku zpět: " + difference(before, self.now)
        else:
            self.past.append(before)
            self.future = []

    def back(self) -> None:
        self.v.undo()
        self.log.append("zpět")
        self.future.append(self.now)
        want, self.now = self.past.pop(), shown(self.v)
        assert self.now == want, "Zpět nevrátil předchozí stav: " + difference(want, self.now)

    def again(self) -> None:
        self.v.redo()
        self.log.append("znovu")
        self.past.append(self.now)
        want, self.now = self.future.pop(), shown(self.v)
        assert self.now == want, "Znovu nevrátil stav po kroku: " + difference(want, self.now)

    def save(self, n: int) -> None:
        v, path = self.v, os.path.join(self.folder, f"ven{n}.pdf")
        want = expect_redacted(v) if v.redact_pending else None
        v.save_as(path, expect=v.page_count)
        self.log.append("uložit")
        password = v.saved_password()
        got = saved(path, password)
        if want is None:
            assert got == self.now, "uložený soubor je jiný než okno: " + difference(self.now, got)
        else:
            wrong = check_redacted(path, password, want)
            assert not wrong, "začernění: " + wrong
            assert [(x[1], x[4]) for x in got] == [(x[1], x[4]) for x in self.now], "začernění změnilo otočení nebo rozměr strany"
        after = shown(v)
        assert after == self.now, "uložení změnilo dokument v okně: " + difference(self.now, after)
        if want is None and self.rnd.random() < 0.3:              # dál se pracuje nad uloženým souborem
            v.close()
            self.v = VDoc.open(path, password)
            self.past, self.future = [], []
            self.rescue.docs.clear()
            self.log.append("otevřít uložené")
            self.now = shown(self.v)
            assert self.now == got, "znovu otevřený soubor je jiný: " + difference(got, self.now)
        else:
            os.remove(path)

    def crash(self) -> None:
        self.rescue.snapshot("d", self.v, 0.0)()
        w, _note = recovery.load(os.path.join(self.rescue.folder, "d"), lambda *_a: PASSWORD)
        self.log.append("záchrana")
        try:
            got = shown(w)
        finally:
            w.close()
        assert got == self.now, "záchranný otisk je jiný než okno: " + difference(self.now, got)

    def step(self, n: int) -> None:
        v, rnd, count = self.v, self.rnd, self.v.page_count
        op = rnd.choice(OPS)
        rows = sorted(rnd.sample(range(count), rnd.randint(1, min(count, 4))))
        row, spot = rows[0], (rnd.randint(50, 300), rnd.randint(50, 300))
        if op == "move":
            to = rnd.randint(0, count)
            self.did(f"přesun {rows} na {to}", lambda: v.move(rows, to))
        elif op == "delete" and count > 2:
            self.did(f"smazat {rows[:count - 1]}", lambda: v.delete(rows[:count - 1]))
        elif op == "rotate":
            deg = rnd.choice((90, 180, 270))
            self.did(f"otočit {rows} o {deg}", lambda: v.rotate(rows, deg))
        elif op == "duplicate" and count < 40:
            self.did(f"zdvojit {rows}", lambda: v.duplicate(rows))
        elif op == "reverse":
            self.did(f"obrátit {rows}", lambda: v.reverse(rows if len(rows) > 1 else None))
        elif op == "insert" and count < 40:
            what, at = rnd.choice(("text", "ruzne", "formular", "heslo", "druhy", "png", "jpg", "sken")), rnd.randint(0, count)
            self.did(f"vložit {what} na {at}", lambda: v.insert_file(at, self.files[what], PASSWORD if what == "heslo" else None,
                                                                    what in ("png", "jpg") and at % 2 == 0))
        elif op == "replace":
            what = rnd.choice(("text", "druhy", "formular"))
            self.did(f"vyměnit {row} za {what}", lambda: v.replace(row, self.files[what], 0))
        elif op == "note":
            self.did(f"komentář na {row}", lambda: annots.note(v, row, spot, f"poznámka {n}"))
        elif op in ("mark", "redact"):
            found = [w for w in v.load(row).get_text("words")]
            if len(found) > 9:
                at = rnd.randint(0, min(40, len(found) - 4))
                rects = [pymupdf.Rect(w[:4]) for w in found[at:at + (4 if op == "mark" else 2)]]
                if op == "redact":
                    self.did(f"začernit na {row}", lambda: annots.redact_mark(v, row, rects))
                else:
                    kind, style = rnd.choice(("highlight", "underline", "strikeout")), rnd.choice(("fixa", "rovné"))
                    self.did(f"{kind} na {row}", lambda: annots.markup(v, row, rects, kind, content=f"značka {n}", style=style))
        elif op == "write":
            self.did(f"text na {row}", lambda: annots.typewriter(v, row, spot, f"Žluťoučký {n}"))
        elif op == "stamp":
            self.did(f"razítko na {row}", lambda: edits.text_stamp(v, row, spot, f"SCHVÁLENO {n}"))
        elif op == "shape":
            kind = rnd.choice(tuple(edits.SHAPES))
            self.did(f"{kind} na {row}", lambda: edits.shape(v, row, kind, [(60, 60), (200, 160)]))
        elif op == "water":
            self.did(f"vodoznak {rows}", lambda: edits.watermark(v, rows, f"KOPIE{n}"))
        elif op == "field":
            fields = annots.form_fields(v)
            if fields:
                f, value = rnd.choice(fields), rnd.choice(("Ondřej", "x", "", f"hodnota {n}"))
                self.did(f"pole {f['name']} = {value!r}", lambda: annots.set_fields(v, {(f["row"], f["xref"]): value}))
        elif op == "crop":
            w, h = v.page_size(row)
            self.did(f"ořez {rows}", lambda: edits.crop(v, rows, row, (30, 30, w - 40, h - 50)))
        elif op == "uncrop":
            self.did(f"zrušit ořez {rows}", lambda: edits.uncrop(v, rows))
        elif op in ("drop_note", "move_note"):
            notes = [a for a in annots.list_annots(v) if a["type"] != "Redact"]
            if notes:
                a = rnd.choice(notes)
                if op == "move_note":
                    self.did(f"posun poznámky na {a['row']}", lambda: edits.place_annot(v, a["row"], a["xref"], a["rect"] + (12, 9, 12, 9)))
                else:
                    self.did(f"smazat poznámku na {a['row']}", lambda: annots.delete_annot(v, a["row"], a["xref"]))
        elif op == "undo" and self.past:
            self.back()
        elif op == "redo" and self.future:
            self.again()
        elif op == "save":
            self.save(n)
        elif op == "rescue":
            self.crash()


def _digest(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@pytest.mark.parametrize("seed", range(FIRST, LAST))
def test_random_work_matches_the_window(pdfs, tmp_path, seed):
    pymupdf.TOOLS.mupdf_display_errors(False)
    before = {k: _digest(p) for k, p in pdfs.items()}
    walk = Walk(seed, pdfs, str(tmp_path))
    try:
        for n in range(STEPS):
            walk.step(n)
        while walk.past:
            walk.back()
        assert walk.v.undo() is None
    except Exception as e:
        pytest.fail(f"semínko {seed}: {type(e).__name__}: {e}\nposlední kroky: " + " | ".join(walk.log[-12:]), pytrace=not isinstance(e, AssertionError))
    finally:
        walk.close()
    assert {k: _digest(p) for k, p in pdfs.items()} == before
