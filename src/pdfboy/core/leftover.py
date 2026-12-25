"""Začerněný údaj, který v souboru zůstává jinde: v názvu dokumentu, v záložce, v komentáři, v odkazu nebo na další straně (D-102).

Pruh odstraní jen to, co je pod ním. Jméno ale bývá i ve vlastnostech dokumentu nebo v záložce, kde ho člověk nevidí. Z textu pod
pruhy se proto vyberou údaje, podle kterých jde někoho poznat (jména, čísla, e-maily), a hledají se jinde, jména i skloňovaná
(Nováka, Novákem). Slova psaná s malým písmenem se nehledají, jinak by se našla skoro každá věta; jen v e-mailech a webových
adresách se jméno píše malými a bez háčků (jan.novak@…, /lide/novak-jan), tam se hledá i tak (D-112)."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import unquote

import pymupdf

from . import catalog, comments, links, outline, search, textfix, tools

DIGITS = 5                                                         # od tolika číslic je číslo údaj, ne letopočet nebo číslo strany
ALONE = 3                                                          # jedno slovo se hledá, jen když je pruh krátký (nejvýš tolik slov)
MOST = 80                                                          # kolik údajů se hledá, když je začerněná celá strana
EDGE = " .,;:!?()[]{}<>„“”\"'‚‘’«»…*–-|/\\"
TITLES = set("ing mgr bc mudr judr phdr rndr mvdr pharmdr thdr paeddr doc prof phd ph.d csc drsc mba dis dr ll.m pan pani pana panu panem".split())
GIVEN = set("""jan jana jiri petr petra pavel pavla josef martin martina tomas jaroslav jaroslava miroslav miroslava zdenek zdenka frantisek
frantiska vaclav vaclava karel karla milan milana jakub lukas michal michaela ondrej david vladimir ladislav roman stanislav marek radek daniel
daniela filip antonin vojtech adam matej dominik ales miloslav milos jindrich bohumil libor lubos vit rudolf patrik robert oldrich ivan ivana
simon marie eva hana anna lenka katerina lucie vera alena veronika jitka ludmila helena tereza zuzana eliska barbora kristyna monika marketa
dana dagmar natalie adela iveta blanka vlasta kamila sarka simona renata nikola irena jarmila bozena gabriela sona olga romana""".split())
LABELS = set("""jmeno prijmeni nazev adresa bydliste sidlo datum narozeni rodne cislo telefon mobil email fax podpis razitko misto stat obec
ulice mesto okres kraj ucet banka castka celkem cena sazba smlouva dodatek priloha clanek strana kapitola tabulka obrazek poznamka vec predmet
prijemce odesilatel objednatel zhotovitel kupujici prodavajici najemce pronajimatel zamestnanec zamestnavatel pacient pacientka lekar klient
zakaznik dodavatel odberatel faktura objednavka zadatel ceska republika name surname address date birth phone signature total amount page
contract""".split())                                               # popisky a běžná slova: velké písmeno mají, údaj to není
ENDINGS = """a u e i y o ou em um im ym am ovi ove ova ovou ovu uv ech ich ych ach ami ymi eho emu iho imu ama ovy""".split()
BLOCK = "█████"


@dataclass
class Found:
    """Kde všude údaj ještě je."""
    what: list[str] = field(default_factory=list)                  # údaje, které se jinde opravdu našly
    title: list[str] = field(default_factory=list)                 # vlastnosti dokumentu, ve kterých je (název, autor…)
    outline: list[str] = field(default_factory=list)               # názvy záložek
    notes: list[int] = field(default_factory=list)                 # strany, na kterých je v komentáři nebo v jeho autorovi
    links: list[int] = field(default_factory=list)                 # strany, na kterých je v adrese odkazu (není vidět)
    marks: dict[int, list] = field(default_factory=dict)           # strana → obdélníky nezačerněných výskytů
    places: int = 0                                                # kolik jich je
    searched: int = 0                                              # kolik stran se stihlo prohledat

    def __bool__(self) -> bool:
        return bool(self.title or self.outline or self.notes or self.links or self.marks)


def _bare(word: str) -> str:
    return word.strip(EDGE)


def _number(text: str) -> bool:
    return sum(c.isdigit() for c in text) >= DIGITS


def _address(word: str) -> bool:
    return "@" in word or word.lower().lstrip(EDGE).startswith(("www.", "http:", "https:"))


@lru_cache(maxsize=20000)
def _stems(word: str) -> frozenset[str]:
    """Slovo a jeho možné kmeny: Novákovi → novak, Marek i Marka → mark, Elišce → elisk."""
    out = {word}
    for end in ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= 2:
            out.add(word[:-len(end)])
    if len(word) > 3 and word[-2] == "e" and word[-1] not in "aeiouy":
        out.add(word[:-2] + word[-1])
    out |= {word[:-2] + hard for soft, hard in (("ce", "k"), ("ze", "h"), ("ze", "g")) if word.endswith(soft)}
    return frozenset(out)


class Secret:
    """Jeden údaj pod pruhem: číslo nebo e-mail (hledá se přesně), nebo slova (hledají se po sobě a v libovolném pádě)."""

    def __init__(self, text: str):
        self.text = text
        self.exact = "@" in text or _number(text)
        self.words = [_stems(search.fold(_bare(w))) for w in text.split()]
        self.short = 2 if len(self.words) > 1 else 3               # jak krátký smí být společný kmen

    def hits(self, words: list, folded: list[str]) -> list[tuple[int, int, int, int]]:
        """Výskyty ve slovech strany ve tvaru `search.matches`."""
        if self.exact:
            return [h for form in self._forms() for h in search.matches(words, form, whole=True)]
        n, out = len(self.words), []
        for k in range(len(folded) - n + 1):
            if all(self._same(stems, folded[k + j]) for j, stems in enumerate(self.words)):
                a, b = words[k][4], words[k + n - 1][4]
                start = len(a) - len(a.lstrip(EDGE))
                if a[start].isupper():
                    out.append((k, start, k + n - 1, len(b.rstrip(EDGE)) - 1))
        return out

    def inside(self, address: str) -> bool:
        """Je údaj v e-mailu, webové adrese nebo cestě k souboru? jan.novak@…, jnovak@…, /lide/novak-jan, tel:+420777123456"""
        said = search.fold(unquote(address))
        if "@" in self.text:
            return search.fold(self.text) in said
        if self.exact:
            digits = re.sub(r"\D", "", self.text)
            digits = digits[-9:] if re.match(r"(\+|00)420", self.text) else digits
            runs = re.findall(r"\d+", said) + re.findall(r"\d+", re.sub(r"(?<=\d)[\s/().-]+(?=\d)", "", said))
            return any(run == digits or len(digits) >= 9 and run.endswith(digits) for run in runs)
        parts = [p.strip("0123456789") for p in re.split(r"[^a-z0-9]+", said)]
        if all(any(self._same(stems, p) for p in parts if p) for stems in self.words):
            return True
        name = max(self.words[-1], key=len)                        # jnovak@…, novakj@…: iniciála přilepená k příjmení
        return len(self.words) == 1 and len(name) >= 5 and "@" in said and name in said.split("@")[0]

    def _same(self, stems: frozenset[str], word: str) -> bool:
        return word[:2] == min(stems, key=len)[:2] and any(len(s) >= self.short for s in stems & _stems(word))

    def _forms(self) -> list[str]:
        """Rodné číslo se píše s lomítkem i bez něj, telefon s předvolbou i bez ní."""
        out = [self.text]
        if m := re.fullmatch(r"(\d{6})\s?/?\s?(\d{3,4})", self.text):
            out = [m[1] + mid + m[2] for mid in ("/", "", " / ")]
        if m := re.fullmatch(r"(?:\+|00)420\s?((?:\d\s?){9})", self.text):
            out.append(m[1])
        return out


# ---------- co je pod pruhem ----------
def _numbers(line: list[str]) -> list[str]:
    """Čísla a e-maily z řádku; číslo psané s mezerami patří k sobě: 777 123 456."""
    out, run = [], []
    for w in [*line, ""]:
        if w and any(c.isdigit() for c in w) and not any(c.isalpha() for c in w):
            run.append(w)
            continue
        if _number("".join(run)):
            out.append(" ".join(run).strip(EDGE))
        run = []
        if "@" in w or (any(c.isalpha() for c in w) and _number(w)):
            out.append(_bare(w))
    return out


def _names(line: list[str]) -> list[str]:
    """Slova s velkým písmenem, která stojí za sebou (Jan Novák). Popisky, tituly a iniciály se vynechají."""
    colon = max((k for k, w in enumerate(line) if w.endswith(":")), default=-1)
    runs: list[list[str]] = [[]]
    for w in line[colon + 1:]:
        bare = _bare(w)
        if bare[:1].isupper() and bare.replace("-", "").isalpha() and search.fold(bare) not in LABELS:
            if len(bare) > 1 and search.fold(bare) not in TITLES:
                runs[-1].append(bare)
        elif search.fold(bare) not in TITLES:
            runs.append([])
        if w[-1:] in ",;)":
            runs.append([])
    out = []
    for run in runs:
        if len(run) > 1:
            out.append(" ".join(run))
        family = [w for w in run if search.fold(w) not in GIVEN]
        if len(run) == 2 or 1 < len(run) != len(family):           # člověk: jinde bývá jen jeho příjmení
            out += [w for w in family[-1:] if len(w) > 3]
        if len(run) == 1 and len(run[0]) > 3 and len(line) - colon - 1 <= ALONE:
            out.append(run[0])
    return out


def _bars(page) -> list[pymupdf.Rect]:
    return [pymupdf.Rect(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]


def _under(w, bars) -> bool:
    mid = pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
    return any(mid in bar for bar in bars)


def secrets(vdoc) -> list[str]:
    """Údaje pod všemi značkami začernění v dokumentu."""
    out: dict[str, None] = {}
    for row in range(vdoc.page_count):
        page = vdoc.load(row)
        bars = _bars(page)
        lines: dict[tuple, list[str]] = {}
        for w in textfix.words(page, sort=False) if bars else ():
            if _under(w, bars):
                lines.setdefault((w[5], w[6]), []).append(w[4])
        for line in lines.values():
            out.update(dict.fromkeys(_numbers(line) + _names(line)))
    return list(out)[:MOST]


# ---------- kde je ještě ----------
def _as_words(text: str) -> list[tuple]:
    return [(0, 0, 0, 0, w, 0, 0, n) for n, w in enumerate(re.sub(r"[_\s]+", " ", text or "").split())]


def _hits(known: list[Secret], words: list) -> list[tuple[Secret, tuple]]:
    """Výskyty všech údajů; každé slovo se počítá jednou („Jan Novák“ není ještě jednou „Novák“)."""
    folded, taken, out = [search.fold(_bare(w[4])) for w in words], set(), []
    addresses = [k for k, w in enumerate(words) if _address(w[4])]
    for s in sorted(known, key=lambda s: -len(s.text)):
        for h in s.hits(words, folded) + [_whole(words, k) for k in addresses if s.inside(words[k][4])]:
            span = set(range(h[0], h[2] + 1))
            if not span <= taken:
                taken |= span
                out.append((s, h))
    return out


def _whole(words: list, k: int) -> tuple[int, int, int, int]:
    """Celé slovo `k` bez okrajových znamének ve tvaru `search.matches`."""
    text = words[k][4]
    return k, len(text) - len(text.lstrip(EDGE)), k, len(text.rstrip(EDGE)) - 1


def mentions(texts: list[str], text: str) -> bool:
    """Je v textu (třeba ve jménu souboru) některý z údajů?"""
    return _mentions([Secret(t) for t in texts], text)


def _mentions(known: list[Secret], text: str, what: list[str] | None = None) -> bool:
    got = [s.text for s, _h in _hits(known, _as_words(text))]
    if what is not None:
        what += [t for t in got if t not in what]
    return bool(got)


def _plain(xmp: str) -> str:
    return re.sub(r"<[^>]*>", " ", xmp or "")


def find(vdoc, texts: list[str] | None = None, limit: float = 2.0) -> Found:
    """Kde v dokumentu ještě jsou údaje, které leží pod značkami začernění. Strany se prohledávají nejvýš `limit` sekund."""
    found, known = Found(), [Secret(t) for t in (secrets(vdoc) if texts is None else texts)]
    if not known:
        return found
    meta, names = tools.current_meta(vdoc), dict(tools.META_KEYS[:4])
    found.title = [names[k].lower() for k in names if _mentions(known, meta[k], found.what)]
    if not found.title and not vdoc.strip_xmp and vdoc.main and _mentions(known, _plain(vdoc.main.doc.get_xml_metadata()), found.what):
        found.title = ["skryté vlastnosti"]
    found.outline = [m.title for m, _row in outline.shown(vdoc) if _mentions(known, m.title, found.what)]
    end = time.perf_counter() + limit
    for row in range(vdoc.page_count):
        _search_page(vdoc.load(row), row, known, found)
        _search_links(vdoc, row, known, found)
        found.searched = row + 1
        if time.perf_counter() > end:
            break
    return found


def _search_page(page, row: int, known: list[Secret], found: Found) -> None:
    bars, words = _bars(page), textfix.words(page, sort=False)
    left = [(s, h) for s, h in _hits(known, words) if not all(_under(w, bars) for w in words[h[0]:h[2] + 1])]
    if left:
        found.marks[row] = [r for boxes in search.places(page, words, [h for _s, h in left]) for r in boxes]
        found.places += len(left)
        found.what += [t for t in dict.fromkeys(s.text for s, _h in left) if t not in found.what]
    for a in page.annots():
        said = " ".join(_said(a).values())
        if said and not any(a.rect.intersects(bar) for bar in bars) and _mentions(known, said, found.what):
            found.notes.append(row)
            break


def _in_link(known: list[Secret], address: str, note: str) -> list[str]:
    """Údaje v adrese a v popisu odkazu; na straně vidět nejsou, bývají pod textem jako „napište nám“."""
    what = [s.text for s in known if address and s.inside(address)]
    if note:
        _mentions(known, note, what)
    return what


def _search_links(vdoc, row: int, known: list[Secret], found: Found) -> None:
    ref = vdoc.pages[row]
    said = {k: what for k, address, note in links.hidden(vdoc.sources[ref.src].doc, ref.index) if (what := _in_link(known, address, note))}
    if said:                                                       # odkaz pod pruhem zmizí s ním
        bars = _bars(vdoc.load(row))
        under = {ln.n for ln in links.on_page(vdoc, row) if any(ln.rect.intersects(bar) for bar in bars)}
        if left := [t for k, what in said.items() if k not in under for t in what]:
            found.links.append(row)
            found.what += [t for t in dict.fromkeys(left) if t not in found.what]


def _said(a) -> dict[str, str]:
    """Texty poznámky, které nejsou vidět na straně: komentář, jeho autor a předmět. Text psaný na stránku je mezi slovy strany."""
    if a.type[0] == pymupdf.PDF_ANNOT_REDACT or comments.is_state(a):
        return {}
    keys = ("title", "subject") if a.type[0] == pymupdf.PDF_ANNOT_FREE_TEXT else ("content", "title", "subject")
    return {k: a.info[k] for k in keys if a.info.get(k)}


# ---------- vyčištění při ukládání ----------
def clean(doc: pymupdf.Document, texts: list[str]) -> None:
    """V sestaveném dokumentu dá místo údajů v záložkách a komentářích černé čtverečky a smaže vlastnosti, ve kterých jsou,
    a odkazy na adresy s nimi. Skryté vlastnosti (XMP) nesou tytéž údaje podruhé, zahodí se proto celé."""
    known, meta = [Secret(t) for t in texts], dict(doc.metadata or {})
    bad = [k for k, _name in tools.META_KEYS[:4] if _mentions(known, meta.get(k) or "")]
    if bad:
        doc.set_metadata({k: "" if k in bad else meta.get(k) or "" for k, _name in tools.META_KEYS})
    if bad or _mentions(known, _plain(doc.get_xml_metadata())):
        doc.del_xml_metadata()
    for item in doc.get_toc(False):
        if (new := _blocked(known, item[1])) != item[1]:
            doc.xref_set_key(item[3]["xref"], "Title", pymupdf.get_pdf_str(new))
    bad = {n: [k for k, address, note in links.hidden(doc, n) if _in_link(known, address, note)] for n in range(doc.page_count)}
    links.wipe(doc, {n: which for n, which in bad.items() if which})
    for page in doc:
        for a in page.annots():
            said = _said(a)
            new = {k: _blocked(known, v) for k, v in said.items()}
            for key, k in (("Contents", "content"), ("T", "title"), ("Subj", "subject")):
                if new.get(k) != said.get(k):
                    doc.xref_set_key(a.xref, key, pymupdf.get_pdf_str(new[k]))
                    catalog.unset(doc, a.xref, "RC")               # naformátovaná kopie téhož textu


def _blocked(known: list[Secret], text: str) -> str:
    """Text s čtverečky místo údajů; bez nálezu se vrátí, jak je."""
    words = _as_words(text)
    hits = [h for _s, h in _hits(known, words)]
    if not hits:
        return text
    first, gone = {h[0]: h for h in hits}, {k for h in hits for k in range(h[0], h[2] + 1)}
    out = []
    for k, w in enumerate(words):
        if k in first:
            _a, c0, last, c1 = first[k]
            out.append(w[4][:c0] + BLOCK + words[last][4][c1 + 1:])
        elif k not in gone:
            out.append(w[4])
    return " ".join(out)
