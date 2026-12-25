"""Označené k začernění se uloží začerněné, ať se s dokumentem mezitím dělá cokoli: náhodné sledy úprav proti modelu, který ví, co je
na které straně označené. Údaj může být text, vložený nápis, obrázek, kresba, pole i komentář.

Takhle se našly dva úniky, na které jednotlivé testy nemyslely: oprava textu značku spotřebovala a podpis pod ní nechala (D-126) a
změna velikosti stran posunula obsah, ale ne značku (D-127). Delší běh: NAHODA=0:3000 python -m pytest tests/test_random_marks.py"""
import os
import random
import re
from typing import NamedTuple

import pymupdf
import pytest

from pdfboy.core import annots, attach, edits, links, resize, retype
from pdfboy.core.vdoc import VDoc

FIRST, LAST = (int(x) for x in os.environ.get("NAHODA", "0:40").split(":"))
PINK, GREEN = (200, 0, 120), (0.0, 0.6, 0.25)
WORDS = {"text": "Taj{}x", "nápis": "Frm{}x", "pole": "Pole{}x", "komentář": "Poz{}x"}
KINDS = (*WORDS, "obrázek", "kresba")


class Sheet(NamedTuple):
    n: int
    secret: frozenset = frozenset()                                # druhy údajů, které na straně uloženého souboru nesmějí být
    live: bool = False                                             # má na sobě čekající značku; zdvojená strana už je začerněná


def paper(first: int, count: int) -> bytes:
    d, pink = pymupdf.open(), pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 160, 60))
    pink.set_rect(pink.irect, PINK)
    for n in range(first, first + count):
        p = d.new_page(width=500, height=700)
        for y, line in ((60, "Smlouva uzavrena podle zakona"), (100, f"Jmeno: {WORDS['text'].format(n)}, bytem Dvorek"), (400, "Pokracuje to na dalsim liste")):
            p.insert_text((50, y), line, fontsize=12)
        with pymupdf.open() as f:
            f.new_page(width=200, height=30).insert_text((5, 20), f"{WORDS['nápis'].format(n)} vlozeny", fontsize=12)
            p.show_pdf_page(pymupdf.Rect(50, 130, 250, 160), f, 0)
        p.insert_image(pymupdf.Rect(50, 200, 210, 260), pixmap=pink)
        p.draw_polyline([(260, 250), (300, 205), (340, 255), (400, 210)], color=GREEN, width=3)
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect, w.field_value = f"p{n}", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(50, 300, 250, 320), WORDS["pole"].format(n)
        p.add_widget(w)
        p.add_text_annot((400, 300), WORDS["komentář"].format(n))
    return d.tobytes()


def places(page, n: int) -> dict[str, pymupdf.Rect]:
    """Kde na straně který údaj je; co na ní není, chybí i tady."""
    out = {}
    for w in page.get_text("words"):
        out |= {k: pymupdf.Rect(w[:4]) for k in ("text", "nápis") if WORDS[k].format(n) in w[4]}
    out |= {"pole": w.rect for w in page.widgets() if w.field_value == WORDS["pole"].format(n)}
    out |= {"komentář": a.rect for a in page.annots() if a.info["content"] == WORDS["komentář"].format(n)}
    out |= {"kresba": g["rect"] + (-3, -3, 3, 3) for g in page.get_drawings() if g["color"] and max(abs(a - b) for a, b in zip(g["color"], GREEN)) < 0.02}
    for im in page.get_image_info(xrefs=True):
        px = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(page.parent, im["xref"]))
        if any(max(abs(a - b) for a, b in zip(px.pixel(px.width // 2, y), PINK)) < 40 for y in range(0, px.height, 4)):
            out["obrázek"] = pymupdf.Rect(im["bbox"])
    return out


def everything(path: str) -> bytes:
    with pymupdf.open(path) as d:
        return b"\n".join(d.xref_object(x).encode() + (d.xref_stream(x) or b"" if d.xref_is_stream(x) else b"") for x in range(1, d.xref_length()))


class Work:
    def __init__(self, folder, seed: int):
        self.rnd, self.folder, self.fresh = random.Random(seed), folder, 10
        self.v = VDoc()
        self.v.insert_bytes(0, paper(1, 3), "smlouva.pdf", "Otevření")
        self.sheets, self.before, self.after, self.log = [Sheet(1), Sheet(2), Sheet(3)], [], [], []
        self.base = len(self.v.history()[0])

    def mark(self, r):
        s = self.sheets[r]
        free = {k: b for k, b in places(self.v.load(r), s.n).items() if k not in s.secret}
        if picked := self.rnd.sample(sorted(free), min(len(free), self.rnd.randint(1, 3))):
            annots.redact_mark(self.v, r, [free[k] for k in picked])
            self.sheets[r] = s._replace(secret=s.secret | set(picked), live=True)

    def retype(self, r):
        words = [w for w in self.v.load(r).get_text("words") if w[4].isalpha()]
        if words and (found := retype.text_at(self.v, r, [pymupdf.Rect(self.rnd.choice(words)[:4]) + (2, 2, -2, -2)])):
            parts = found["text"].split(" ")
            k = self.rnd.choice([k for k, p in enumerate(parts) if not re.search(r"\dx", p)])
            parts[k] = self.rnd.choice(["Dohoda", "velmi dlouhe slovo navic", parts[k] + "i"])
            retype.replace_text(self.v, found, " ".join(parts))

    def twice(self, r):
        self.v.duplicate([r])
        self.sheets.insert(r + 1, self.sheets[r]._replace(live=False))

    def paste(self, r):
        ref, at = self.v.pages[r], self.rnd.randrange(self.v.page_count + 1)
        with self.v.build([r], pins=True) as d:
            self.v.paste(at, [ref], [self.v.sources[ref.src].ver], d.tobytes(garbage=1), "smlouva.pdf")
        self.sheets.insert(at, self.sheets[r]._replace(live=False))

    def insert(self, r):
        """Vložený soubor, ve kterém už čekají vlastní značky. Je stejně stavěný, takže má i stejná čísla objektů."""
        other, path, n = VDoc(), str(self.folder / "jiny.pdf"), self.fresh
        other.insert_bytes(0, paper(n, 3), "jiny.pdf", "Otevření")
        at = places(other.load(0), n)
        annots.redact_mark(other, 0, [at["text"], at["obrázek"]])
        other.sources[0].doc.save(path)
        self.v.insert_file(r, path)
        self.sheets[r:r] = [Sheet(n, frozenset(("text", "obrázek")), True), Sheet(n + 1), Sheet(n + 2)]
        self.fresh += 3

    def move(self, r):
        to = self.rnd.randrange(self.v.page_count + 1)
        self.v.move([r], to)
        self.sheets.insert(to - (to > r), self.sheets.pop(r))

    def delete(self, r):
        if self.v.page_count > 1:
            self.v.delete([r])
            del self.sheets[r]

    def turn_round(self, r):
        self.v.reverse()
        self.sheets.reverse()

    def plain(self, r):
        """Úpravy, které na označených místech nic nemění."""
        v, every = self.v, range(self.v.page_count)
        at = self.rnd.randint(20, 300), self.rnd.randint(60, 600)
        self.rnd.choice([
            lambda: annots.note(v, r, at, "Zavolat"), lambda: annots.typewriter(v, r, at, "Souhlasim"), lambda: attach.add(v, "ceny.txt", b"100"),
            lambda: edits.shape(v, r, "obdélník", [pymupdf.Point(40, 180), pymupdf.Point(420, 330)]), lambda: edits.text_stamp(v, r, pymupdf.Point(200, 220), "SCHVÁLENO"),
            lambda: links.add(v, {r: [pymupdf.Rect(50, 45, 200, 65)]}, ("https://example.com/", -1)), lambda: edits.watermark(v, every, "KOPIE"),
            lambda: edits.running_text(v, every, "List {n}"), lambda: edits.crop(v, [r], r, pymupdf.Rect(20, 20, 470, 650)),
            lambda: v.rotate([r], self.rnd.choice([90, 180, 270]))])()

    def resize(self, r):
        resize.unify(self.v, range(self.v.page_count), self.rnd.choice([(420, 595), (595, 842)]))

    def step(self):
        r, old, done = self.rnd.randrange(self.v.page_count), list(self.sheets), len(self.v.history()[0])
        name = self.rnd.choice(("mark", "mark", "mark", "retype", "retype", "twice", "paste", "insert", "move", "delete", "turn_round", "plain", "plain",
                                "plain", "resize", "resize", "undo", "undo", "redo"))
        self.log.append(f"{name} {r + 1}")
        if name == "undo" and self.before:
            self.v.undo()
            self.after.append(old)
            self.sheets = self.before.pop()
        elif name == "redo" and self.after:
            self.v.redo()
            self.before.append(old)
            self.sheets = self.after.pop()
        elif name not in ("undo", "redo"):
            try:
                getattr(self, name)(r)
            except ValueError:                                     # odmítnutá oprava textu nesmí změnit nic
                pass
            if len(self.v.history()[0]) > done:
                self.before.append(old)
                self.after.clear()


@pytest.mark.parametrize("seed", range(FIRST, LAST))
def test_what_was_marked_is_not_in_the_saved_file(tmp_path, seed):
    w = Work(tmp_path, seed)
    for _ in range(w.rnd.randint(4, 12)):
        w.step()
        assert bool(w.v.marked()[0]) == any(s.live for s in w.sheets), w.log
    out = str(tmp_path / "ven.pdf")
    w.v.save_as(out)
    with pymupdf.open(out) as d:
        assert d.page_count == len(w.sheets), w.log
        left = [(i + 1, k) for i, s in enumerate(w.sheets) for k in places(d[i], s.n) if k in s.secret]
        assert not left, (left, w.log)
    raw, shown = everything(out), {(s.n, k) for s in w.sheets for k in WORDS if k not in s.secret}
    hidden = {(s.n, k) for s in w.sheets for k in WORDS if k in s.secret} - shown
    left = [t for n, k in hidden for t in [WORDS[k].format(n)] if t.encode() in raw or t.encode("utf-16-be") in raw]
    assert not left, (left, w.log)
