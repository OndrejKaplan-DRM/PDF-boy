"""V uloženém souboru je přesně to, co má: nic nechybí a nic smazaného v něm nezůstalo ani skrytě. Soudí druhý čtenář (pypdf).

Dvě zkoušky na náhodných kombinacích, protože chyby tohoto druhu se dřív opravovaly po jedné v devíti vydáních:
- náhodná práce se stranami, komentáři, odkazy, poli a začerněním proti jednoduchému modelu (`Sheet`),
- začerněné jméno schované na několika místech souboru najednou (`hidden_places.py`).
Delší běh: NAHODA=0:300 python -m pytest tests/test_second_reader.py"""
import os
import random
import re
from typing import NamedTuple

import pymupdf
import pytest

import hidden_places as places
import second_reader
from pdfboy.core import annots, leftover, links
from pdfboy.core.vdoc import VDoc

FIRST, LAST = (int(x) for x in os.environ.get("NAHODA", "0:12").split(":"))
STEPS = 40
MARK = re.compile(r"\b(TEXT|CIZI|NOTA|ODKAZ|POLE|HODNOTA|KAPITOLA|PRILOHA)-([a-z]\d*(?:x\d+)?)\b")
OPS = ("delete", "delete", "move", "rotate", "duplicate", "duplicate", "reverse", "insert", "insert", "replace", "drop_note", "drop_note", "drop_link",
       "drop_link", "fill", "fill", "redact", "redact", "unmark", "unmark", "undo", "undo", "redo", "save", "save", "extract", "extract")
BLACK = [pymupdf.PDF_ANNOT_REDACT]


class Sheet(NamedTuple):
    """Co má být na jedné straně; `value` je text za HODNOTA- v jejím poli, `copy` říká, že jde o zdvojenou stranu. `own` = text je
    označený k začernění, `alien` = text, který tak označil jiný program (2), ještě neoznačil nebo je značka smazaná (1), nebo už je pryč (0)."""
    tag: str
    value: str
    alien: int
    text: bool = True
    own: bool = False
    note: bool = True
    link: bool = True
    turn: int = 0
    copy: bool = False


def paper(path: str, name: str, count: int) -> list[Sheet]:
    """PDF, ve kterém má každá strana vlastní text, komentář, odkaz, pole a záložku a dokument přílohu."""
    d = pymupdf.open()
    for i in range(count):
        p, tag = d.new_page(), f"{name}{i}"
        p.insert_text((72, 100), f"TEXT-{tag}")
        p.insert_text((72, 400), f"CIZI-{tag}")
        if i % 3 == 1:
            p.add_redact_annot(pymupdf.Rect(60, 380, 300, 410))
        p.add_text_annot((400, 100), f"NOTA-{tag}")
        p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 200, 200, 220), "uri": f"https://example.cz/ODKAZ-{tag}"})
        w = pymupdf.Widget()
        w.field_type, w.field_name, w.field_value = pymupdf.PDF_WIDGET_TYPE_TEXT, f"POLE-{tag}", f"HODNOTA-{tag}"
        w.rect = pymupdf.Rect(72, 300, 250, 320)
        p.add_widget(w)
    d.set_toc([[1, f"KAPITOLA-{name}{i}", i + 1] for i in range(count)])
    d.embfile_add(f"PRILOHA-{name}.txt", b"obsah")
    d.save(path)
    d.close()
    return [Sheet(f"{name}{i}", f"{name}{i}", 2 if i % 3 == 1 else 1) for i in range(count)]


def blackened(sheets: list[Sheet], agreed: bool = False) -> list[Sheet]:
    """Strany, jak vyjdou z programu ven: s vlastní značkou se provedou všechny, samotné cizí jen se souhlasem."""
    if not agreed and not any(s.own for s in sheets):
        return sheets
    return [s._replace(text=s.text and not s.own, own=False, alien=s.alien % 2) for s in sheets]


def expected(sheets: list[Sheet], whole: bool, stood: dict[str, set]) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """(co v souboru být musí, co v něm být smí). Přílohy patří otevřenému souboru a těm vloženým, ze kterých je v dokumentu aspoň
    jedna původní strana; vytažené strany je nemají. Záložka smí být jen ke straně, která v souboru je nebo někdy nahradila tu původní
    (`stood`), a ke stranám otevřeného souboru být musí."""
    must = set()
    for s in sheets:
        must |= {("POLE", s.tag), ("HODNOTA", s.value)}
        must |= {(k, s.tag) for k, on in (("TEXT", s.text), ("CIZI", s.alien), ("NOTA", s.note), ("ODKAZ", s.link)) if on}
    if whole:
        must |= {("PRILOHA", f) for f in {s.tag[0] for s in sheets if not s.copy} | {"a"}}
        must |= {("KAPITOLA", s.tag) for s in sheets if s.tag[0] == "a" and not s.copy}
    return must, must | {("KAPITOLA", m) for s in sheets for m in {s.tag} | stood.get(s.tag, set())}


class Walk:
    def __init__(self, seed: int, folder):
        self.rnd, self.folder = random.Random(seed), folder
        self.files = {name: (str(folder / f"{name}.pdf"), paper(str(folder / f"{name}.pdf"), name, n)) for name, n in (("a", 6), ("b", 3), ("c", 1))}
        self.v, self.now = VDoc.open(self.files["a"][0]), list(self.files["a"][1])
        self.past, self.future, self.log, self.stood = [], [], [], {}

    def did(self, name: str, fn, after: list[Sheet]) -> None:
        depth = len(self.v._undo)
        fn()
        assert len(self.v._undo) == depth + 1, f"{name}: krok se nezapsal"
        self.log.append(name)
        self.past.append(self.now)
        self.now, self.future = after, []

    def note(self, row: int) -> int:
        return next(a["xref"] for a in annots.list_annots(self.v) if a["row"] == row and a["type"] == "Text")

    def step(self, n: int) -> None:
        v, rnd, now, count = self.v, self.rnd, list(self.now), len(self.now)
        op, rows = rnd.choice(OPS), sorted(rnd.sample(range(count), rnd.randint(1, min(count, 3))))
        row = rows[0]
        if op == "delete" and count > len(rows):
            self.did(f"smazat {rows}", lambda: v.delete(rows), [s for i, s in enumerate(now) if i not in rows])
        elif op == "move" and count > 1:
            to = rnd.randint(0, count)
            left, block = [s for i, s in enumerate(now) if i not in rows], [now[i] for i in rows]
            at = to - sum(i < to for i in rows)
            after = left[:at] + block + left[at:]
            if after != now:
                self.did(f"přesun {rows} na {to}", lambda: v.move(rows, to), after)
        elif op == "rotate":
            self.did(f"otočit {rows}", lambda: v.rotate(rows, 90), [s._replace(turn=(s.turn + 90) % 360) if i in rows else s for i, s in enumerate(now)])
        elif op == "duplicate" and count < 16:
            after, got = list(now), []
            fn = lambda: got.extend(v.duplicate(rows))                                                          # noqa: E731
            self.did(f"zdvojit {rows}", fn, after)
            for new, sheet in zip(sorted(got), blackened([now[r] for r in rows])):         # kopie má začernění hned provedené
                after.insert(new, sheet._replace(copy=True))
        elif op == "reverse" and count > 1:
            self.did("obrátit pořadí", lambda: v.reverse(None), now[::-1])
        elif op == "insert" and count < 16:
            path, sheets = self.files[rnd.choice("bc")]
            at = rnd.randint(0, count)
            self.did(f"vložit {sheets[0].tag[0]} na {at}", lambda: v.insert_file(at, path), now[:at] + sheets + now[at:])
        elif op == "replace":
            path, sheets = self.files["b"]
            self.did(f"vyměnit {row}", lambda: v.replace(row, path, 1), now[:row] + [sheets[1]] + now[row + 1:])
            self.stood.setdefault(sheets[1].tag, set()).update({now[row].tag} | self.stood.get(now[row].tag, set()))
        elif op == "drop_note" and now[row].note:
            now[row] = now[row]._replace(note=False)
            self.did(f"smazat komentář na {row}", lambda: annots.delete_annot(v, row, self.note(row)), now)
        elif op == "drop_link" and now[row].link:
            now[row] = now[row]._replace(link=False)
            self.did(f"smazat odkaz na {row}", lambda: links.remove(v, {row: [links.on_page(v, row)[0].n]}), now)
        elif op == "fill":
            fields = [f for f in annots.form_fields(v) if f["row"] == row]
            value = f"{now[row].tag}x{n}"
            now[row] = now[row]._replace(value=value)
            self.did(f"vyplnit pole na {row}", lambda: annots.set_fields(v, {(row, fields[0]["xref"]): f"HODNOTA-{value}"}), now)
        elif op == "redact" and now[row].text and not now[row].own:
            now[row] = now[row]._replace(own=True)
            self.did(f"začernit na {row}", lambda: annots.redact_many(v, {row: [pymupdf.Rect(60, 80, 300, 110)]}), now)
        elif op == "unmark" and (now[row].own or now[row].alien == 2):
            page, own = v.load(row), now[row].own
            x = next(a.xref for a in page.annots(types=BLACK) if (a.rect.y0 < 200) == own)
            del page
            now[row] = now[row]._replace(own=False) if own else now[row]._replace(alien=1)
            self.did(f"smazat {'vlastní' if own else 'cizí'} značku na {row}", lambda: annots.delete_annot(v, row, x), now)
        elif op == "undo" and self.past:
            v.undo()
            self.future.append(self.now)
            self.now = self.past.pop()
            self.log.append("zpět")
        elif op == "redo" and self.future:
            v.redo()
            self.past.append(self.now)
            self.now = self.future.pop()
            self.log.append("znovu")
        elif op == "save":
            self.save(None, agreed=rnd.random() < 0.2)
        elif op == "extract":
            self.save(rnd.choices(range(count), k=len(rows)))                        # v jakémkoli pořadí, i tatáž strana dvakrát

    def save(self, rows: list[int] | None, agreed: bool = False) -> None:
        path, want = str(self.folder / "ven.pdf"), blackened(self.now if rows is None else [self.now[r] for r in rows], agreed)
        self.log.append(("uložit" if rows is None else f"vytáhnout {rows}") + " i s cizími značkami" * agreed)
        self.v.redact_theirs = agreed
        self.v.save_as(path, rows)
        self.v.redact_theirs = False
        found, (must, may) = set(MARK.findall(second_reader.everything(path))), expected(want, rows is None, self.stood)
        assert must <= found <= may, f"navíc {sorted(found - may)}, chybí {sorted(must - found)}"
        got = second_reader.pages(path)
        assert len(got) == len(want), f"stran {len(got)} místo {len(want)}"
        for i, (g, s) in enumerate(zip(got, want)):
            assert (f"TEXT-{s.tag}" in g["text"]) == s.text and g["otočení"] == s.turn, f"strana {i + 1}: {g}"
            assert g["komentáře"] == [f"NOTA-{s.tag}"] * s.note and g["odkazy"] == [f"https://example.cz/ODKAZ-{s.tag}"] * s.link, f"strana {i + 1}: {g}"
            assert g["pole"] == [f"HODNOTA-{s.value}"] and g["značky"] == (s.alien == 2), f"strana {i + 1}: {g}"
        os.remove(path)


@pytest.mark.parametrize("seed", range(FIRST, LAST))
def test_file_holds_exactly_what_it_should(tmp_path, seed):
    walk = Walk(seed, tmp_path)
    try:
        for n in range(STEPS):
            walk.step(n)
        walk.save(None)
    except Exception as e:
        pytest.fail(f"semínko {seed}: {type(e).__name__}: {e}\nposlední kroky: " + " | ".join(walk.log[-14:]), pytrace=not isinstance(e, AssertionError))
    finally:
        walk.v.close()


@pytest.mark.parametrize("seed", range(FIRST, LAST))
def test_blackened_name_is_nowhere_in_the_file(tmp_path, seed):
    rnd = random.Random(seed)
    pick, how = rnd.sample(list(places.PLACES), rnd.randint(2, 8)), rnd.choice((None, *places.BEHIND))

    def make(d):
        for p in pick:
            places.PLACES[p][1](d)
        if how:
            places.behind(d, how)
    v = places.opened(places.paper(str(tmp_path / "a.pdf"), make))
    known, out = leftover.secrets(v), str(tmp_path / "b.pdf")
    assert "pihovat" in places.fold(second_reader.everything(str(tmp_path / "a.pdf")))
    places.saved(v, out).close()
    v.close()
    assert "pihovat" not in places.fold(second_reader.everything(out)), f"zbylo po {pick}, {how}"
    again = VDoc.open(out)
    assert not leftover.find(again, known), f"hlásí se znovu po {pick}, {how}"
    again.close()
