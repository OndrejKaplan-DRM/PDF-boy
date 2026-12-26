"""Začerněný údaj, který v souboru zůstává jinde: v názvu dokumentu, v záložce, v komentáři, v odkazu nebo na další straně (D-102).

Pruh odstraní jen to, co je pod ním. Jméno ale bývá i ve vlastnostech dokumentu nebo v záložce, kde ho člověk nevidí. Z textu pod
pruhy se proto vyberou údaje, podle kterých jde někoho poznat (jména, čísla, e-maily), a hledají se jinde, jména i skloňovaná
(Nováka, Novákem) a přilepená k jinému slovu (MUDr.Novák, Novák/Dvořák). Slova psaná s malým písmenem se nehledají, jinak by se našla
skoro každá věta; jen v e-mailech, webových adresách, jménech souborů a přihlašovacích jménech se jméno píše malými a bez háčků
(jan.novak@…, /lide/novak-jan, D:\\Smlouvy\\jnovak), tam se hledá i tak (D-112)."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from html import unescape
from typing import NamedTuple
from urllib.parse import unquote

import pymupdf

from . import catalog, comments, links, outline, redact, search, textfix, tools, unseen

DIGITS = 5                                                         # od tolika číslic je číslo údaj, ne letopočet nebo číslo strany
ALONE = 3                                                          # jedno slovo se hledá, jen když je pruh krátký (nejvýš tolik slov)
EDGE = " .,;:!?()[]{}<>„“”\"'‚‘’«»…*–-|/\\"
TITLES = set("""ing mgr bc mudr judr phdr rndr mvdr pharmdr thdr paeddr doc prof phd ph.d ph th.d th csc drsc mba dis dr ll.m ll arch
pan pani pana panu panem""".split())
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
LETTERS = re.compile(r"[^\W\d_]+")
PART = re.compile(r"[^.,;:/\\|()+=&–—]+[.,;:/\\|()+=&–—]*|[.,;:/\\|()+=&–—]+")     # MUDr.Novák,CSc. → MUDr.| Novák,| CSc.
SQUEEZE = re.compile(rf"[\s{re.escape(''.join(search.HYPHENS))}]+")
HEX = re.compile(r"[0-9A-Fa-f{}-]{16,}")
LABEL = re.compile(r"[^\W\d_]+(?:[./][^\W\d_]+)*[.:]*(?=\+?\d[\d\s./+-]{2,}$)")     # popisek přilepený k číslu: RČ:800101/1234, tel.777123456
# adresa, cesta, jméno souboru nebo přihlašovací jméno: píše se malými a bez háčků
ADDRESS = re.compile(r"@|^(?:www\.|https?:|ftp:|file:|[a-z]:\\|\\\\)|[\w-]\.[a-z]{2,4}(?:[/?#]|$)|[^\W_]_[^\W_]", re.I)


@dataclass
class Found:
    """Kde všude údaj ještě je."""
    what: list[str] = field(default_factory=list)                  # údaje, které se jinde opravdu našly
    title: list[str] = field(default_factory=list)                 # vlastnosti dokumentu, ve kterých je (název, autor…)
    outline: list[str] = field(default_factory=list)               # názvy záložek
    notes: list[int] = field(default_factory=list)                 # strany, na kterých je v komentáři nebo v jeho autorovi
    links: list[int] = field(default_factory=list)                 # strany, na kterých je v adrese odkazu (není vidět)
    behind: list[int] = field(default_factory=list)                # strany, na kterých je v textu, který se nekreslí (ořez, vypnutá vrstva)
    unseen: list[str] = field(default_factory=list)                # skryté údaje mimo strany, slovy: popis pro čtečky, údaje podpisu…
    marks: dict[int, list] = field(default_factory=dict)           # strana → obdélníky nezačerněných výskytů
    places: int = 0                                                # kolik jich je
    searched: int = 0                                              # kolik stran se prohledalo
    done: bool = False                                             # prohledalo se všechno, i skryté údaje

    def __bool__(self) -> bool:
        return bool(self.title or self.outline or self.notes or self.links or self.behind or self.unseen or self.marks)


def _bare(word: str) -> str:
    return word.strip(EDGE)


def _number(text: str) -> bool:
    return sum(c.isdigit() for c in text) >= DIGITS


def _cut(word: str) -> set[str]:
    """Slovo a jeho podoby bez koncovky."""
    return {word} | {word[:-len(end)] for end in ENDINGS if word.endswith(end) and len(word) - len(end) >= 2}


@lru_cache(maxsize=20000)
def _stems(word: str) -> frozenset[str]:
    """Slovo a jeho možné kmeny: Novákovi → novak, Marek i Marka → mark, Elišce → elisk."""
    out = _cut(word)
    if len(word) > 3 and word[-2] == "e" and word[-1] not in "aeiouy":
        out.add(word[:-2] + word[-1])
    out |= {word[:-2] + hard for soft, hard in (("ce", "k"), ("ze", "h"), ("ze", "g")) if word.endswith(soft)}
    return frozenset(out)


class Name(NamedTuple):
    """Sled písmen na straně. Slovo jich může mít víc (MUDr.Novák, Novák/Dvořák) a jeden může přetéct přes řádek (No-vák)."""
    word: str                                                      # malými a bez háčků
    start: tuple[int, int]                                         # (slovo, znak v něm)
    end: tuple[int, int]
    big: bool


def _letters(words: list) -> list[list[Name]]:
    """Sledy písmen, jak je dělí slova, a navíc jak je čte hledání: to spojí jméno rozdělené na konci řádku (No-vák) a kusy, které na
    sebe navazují bez mezery. Dvě jména bez mezery (šířka nula) by naopak splynula, proto platí obojí čtení."""
    out = [[Name(search.fold(m[0]), (k, m.start()), (k, m.end() - 1), m[0][0].isupper())
            for k, w in enumerate(words) for m in LETTERS.finditer(w[4])]]
    for hyphens in (False, True) if any(w[4][-1:] in search.HYPHENS for w in words) else (False,):
        text, at = search.stream(words, hyphens=hyphens)
        spans = [m.span() for m in LETTERS.finditer(text)]
        out.append([Name(text[a:b], at[a][:2], at[b - 1][:2], words[at[a][0]][4][at[a][1]].isupper()) for a, b in spans])
    return out


def _unglued(part: str) -> list[str]:
    """Co může být příjmení ve slepeném slově: jnovak, novakj, mudrnovak."""
    return [part[1:], part[2:], part[:-1], part[:-2]] + [part[len(t):] for t in TITLES if part.startswith(t)]


class Secret:
    """Jeden údaj pod pruhem: číslo nebo e-mail (hledá se přesně), nebo slova (hledají se po sobě a v libovolném pádě)."""

    def __init__(self, text: str):
        self.text = text
        self.exact = "@" in text or _number(text)
        self.words = [_stems(w) for w in LETTERS.findall(search.fold(text))]
        self.short = 2 if len(self.words) > 1 else 3               # jak krátký smí být společný kmen

    def starts(self) -> list[str]:
        """Začátky, z nichž některý musí být v každém textu s údajem (viz _flat)."""
        if not self.exact:
            return [max((min(stems, key=len)[:-1] for stems in self.words), key=len)] if self.words else []
        return [re.split(r"[\W_]", _flat(form).lstrip("+"))[0][:3] for form in self._forms()]

    def likely(self, flat: str) -> bool:
        """Rychlé síto: může údaj být v textu strany (bez háčků, mezer a spojovníků)?"""
        if self.exact:
            return all(c in flat for c in LETTERS.findall(search.fold(self.text))) and re.sub(r"\D", "", self._forms()[-1]) in re.sub(r"\D", "", flat)
        return all(min(stems, key=len)[:-1] in flat for stems in self.words)

    def hits(self, words: list, letters: list[list[Name]]) -> list[tuple[int, int, int, int]]:
        """Výskyty ve slovech strany ve tvaru `search.matches`; `letters` viz _letters."""
        if self.exact:
            plain = not any(c.isalpha() for c in self.text)
            return [h for form in self._forms() for h in search.matches(words, form, whole=not plain, number=plain)]
        n = len(self.words)
        return [(*names[k].start, *names[k + n - 1].end) for names in letters for k in range(len(names) - n + 1) if n and names[k].big
                and all(self._same(stems, names[k + j].word) for j, stems in enumerate(self.words))]

    def inside(self, address: str) -> bool:
        """Je údaj v e-mailu, webové adrese, cestě k souboru nebo přihlašovacím jménu? jan.novak@…, jnovak@…, /lide/novak-jan,
        /in/jannovak, D:\\Smlouvy\\novakj, tel:+420777123456"""
        said = search.fold(unquote(address))
        if "@" in self.text:
            return search.fold(self.text) in said
        if self.exact:
            digits = re.sub(r"\D", "", self.text)
            digits = digits[-9:] if re.match(r"(\+|00)420", self.text) else digits
            runs = re.findall(r"\d+", said) + re.findall(r"\d+", re.sub(r"(?<=\d)[\s/().-]+(?=\d)", "", said))
            return any(run == digits or len(digits) >= 9 and run.endswith(digits) for run in runs)
        parts = [p for p in re.split(r"[^a-z]+", said) if p]
        if self.words and all(any(self._same(stems, p) for p in parts) for stems in self.words):
            return True
        if len(self.words) == 2:                                   # jannovak, novakjan
            both = {a + b for one, two in (self.words, self.words[::-1]) for a in one for b in two if min(len(a), len(b)) >= 3}
            return any(b in p for b in both for p in parts)
        if len(self.words) != 1:
            return False
        name = max(self.words[0], key=len)
        return any(len(q) >= 5 and any(len(s) >= 4 for s in self.words[0] & _cut(q)) for p in parts for q in _unglued(p)) \
            or len(name) >= 5 and "@" in said and name in said.split("@")[0]

    def _same(self, stems: frozenset[str], word: str) -> bool:
        return word[:2] == min(stems, key=len)[:2] and (word == max(stems, key=len) or any(len(s) >= self.short for s in stems & _stems(word)))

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
    """Čísla a e-maily z řádku; číslo psané s mezerami patří k sobě: 777 123 456. Popisek přilepený k číslu k němu nepatří."""
    out, run = [], []
    for w in [*line, ""]:
        w = LABEL.sub("", _bare(w)) if "@" not in w else w
        if any(c.isdigit() for c in w) and not any(c.isalpha() for c in w) or re.fullmatch(r"[A-Z]{2}\d\d", w):          # CZ65 0800 …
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
    line = [p for w in line for p in ([w] if search.fold(_bare(w)) in TITLES else PART.findall(w))]
    colon = max((k for k, w in enumerate(line) if w.endswith(":")), default=-1)
    line = line[colon + 1:]
    few = sum(search.fold(_bare(w)) not in TITLES for w in line) <= ALONE
    runs: list[list[str]] = [[]]
    for w in line:
        bare = _bare(w)
        if bare[:1].isupper() and re.sub("[-'’]", "", bare).isalpha() and search.fold(bare) not in LABELS:
            if len(bare) > 1 and search.fold(bare) not in TITLES:
                runs[-1].append(bare)
        elif search.fold(bare) not in TITLES:
            runs.append([])
        if w[-1:] in ",;)/\\|+=&–—":
            runs.append([])
    out = []
    for run in runs:
        if len(run) > 1:
            out.append(" ".join(run))
        family = [w for w in run if search.fold(w) not in GIVEN]
        if len(run) == 2 or 1 < len(run) != len(family):           # člověk: jinde bývá jen jeho příjmení
            out += [w for w in family[-1:] if len(w) > 3]
        if len(run) == 1 and len(run[0]) > 3 and few:
            out.append(run[0])
    return out


def _bars(page) -> list[pymupdf.Rect]:
    return [pymupdf.Rect(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]


def _under(w, bars) -> bool:
    mid = pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
    return any(mid in bar for bar in bars)


def _on(letter: pymupdf.Rect, bar: pymupdf.Rect, share: float) -> bool:
    """Leží písmeno pod pruhem aspoň z části `share`? Druhé písmeno slitku nemá šířku, u něj rozhoduje, kde stojí."""
    whole = abs(letter)
    return abs(letter & bar) > share * whole if whole else bar.x0 < letter.x0 < bar.x1 + 0.5 and bar.y0 < (letter.y0 + letter.y1) / 2 < bar.y1


def _covered(page, bars) -> dict[tuple, list[str]]:
    """Slova pod pruhy po řádcích. Ze slova, přes které vede pruh jen zčásti (Dvořák/Novák), jen písmena pod ním."""
    out: dict[tuple, list[str]] = {}
    words = textfix.words(page, sort=False)
    for w, own in zip(words, search.letters(page, words, bars)):
        text = w[4] if _under(w, bars) else ""
        if own:
            text = "".join(c if any(_on(b, bar, 0.3) for bar in bars) else " " for c, b in zip(w[4], map(pymupdf.Rect, own)))
        if text.strip():
            out.setdefault((w[5], w[6]), []).extend(text.split())
    return out


def waiting(vdoc, row: int) -> list[pymupdf.Rect]:
    """Místa strany, která budou začerněná, jakmile dokument půjde z programu ven."""
    return _bars(vdoc.load(row)) if vdoc.redact_pending else []


def veiled(vdoc, row: int, words: list) -> list:
    """Slova strany pro schránku: písmena, která čekají na začernění, jdou ven jako █, ať jméno neodejde v mailu."""
    page = vdoc.load(row)
    bars = waiting(vdoc, row)
    if not bars:
        return words
    gone = [pymupdf.Rect(ch["bbox"]) for _spot, ch in redact.covered(page, bars) if ch["c"].strip()]
    out = []
    for w, own in zip(words, search.letters(page, words, bars)):
        box, text = pymupdf.Rect(w[:4]), w[4]
        if own:
            mine = [g for g in gone if g.intersects(box)]
            text = "".join("█" if any(_on(b, g, 0.5) for g in mine) else c for c, b in zip(text, map(pymupdf.Rect, own)))
        elif any(abs(box & r) > 0 for r in bars):                  # písmena ke slovu přiřadit nejde (slitek, opravený text): celé
            text = "█" * len(text)
        out.append((*w[:4], text, *w[5:]))
    return out


def secrets(vdoc) -> list[str]:
    """Údaje pod všemi značkami začernění v dokumentu, bez stropu: do 0.19.1 se jich hledalo jen prvních 80 a nikde to nestálo."""
    out: dict[str, None] = {}
    for row in range(vdoc.page_count):
        page = vdoc.load(row)
        if bars := _bars(page):
            for line in _covered(page, bars).values():
                out.update(dict.fromkeys(_numbers(line) + _names(line)))
    return list(out)


# ---------- kde je ještě ----------
def _flat(text: str) -> str:
    """Text bez háčků, mezer a spojovníků, malými písmeny."""
    return SQUEEZE.sub("", search.fold(text))


def _as_words(text: str) -> list[tuple]:
    return [(0, 0, 0, 0, w, 0, 0, n) for n, w in enumerate((text or "").split())]


def _hits(known: list[Secret], words: list, login: bool = False) -> list[tuple[Secret, tuple]]:
    """Výskyty všech údajů; každé místo se počítá jednou („Jan Novák“ není ještě jednou „Novák“). login: jméno může být psané
    malými a slepené (autor komentáře, jméno souboru)."""
    flat = _flat(" ".join(w[4] for w in words))
    likely = {s for s in known if s.likely(flat)}
    letters, taken, out = _letters(words) if any(not s.exact for s in likely) else [], set(), []
    addresses = [k for k, w in enumerate(words) if login or ADDRESS.search(w[4].strip(EDGE))]
    for s in sorted(known, key=lambda s: -len(s.text)):
        for h in [_whole(words, k) for k in addresses if s.inside(words[k][4])] + (s.hits(words, letters) if s in likely else []):
            span = {(k, c) for k in range(h[0], h[2] + 1)
                    for c in range(h[1] if k == h[0] else 0, h[3] + 1 if k == h[2] else len(words[k][4]))}
            if not span <= taken:
                taken |= span
                out.append((s, h))
    return out


def _whole(words: list, k: int) -> tuple[int, int, int, int]:
    """Celé slovo `k` bez okrajových znamének ve tvaru `search.matches`."""
    text = words[k][4]
    return k, len(text) - len(text.lstrip(EDGE)), k, len(text.rstrip(EDGE)) - 1


def mentions(texts: list[str], text: str, login: bool = False) -> bool:
    """Je v textu některý z údajů? login=True pro jméno souboru: bývá v něm malými písmeny."""
    return _mentions([Secret(t) for t in texts], text, login=login)


def _asker(known: list[Secret], what: list[str] | None = None) -> unseen.Ask:
    """Ptaní na desetitisíce krátkých textů: nejdřív síto podle začátků údajů, každý text jen jednou. V dlouhém šestnáctkovém čísle se
    jména nehledají (Bača, Čada), čísla ano (karta, IBAN DE… a BE…)."""
    sieve, seen = re.compile("|".join(re.escape(start) for s in known for start in s.starts())), {}
    numbers = [s for s in known if s.exact]

    def hit(text: str, login: bool) -> bool:
        if (text, login) not in seen:
            seen[text, login] = bool(sieve.search(_flat(unquote(text)))) and _mentions(numbers if HEX.fullmatch(text) else known, text, what, login)
        return seen[text, login]
    return hit


def _mentions(known: list[Secret], text: str, what: list[str] | None = None, login: bool = False) -> bool:
    got = [s.text for s, _h in _hits(known, _as_words(text), login)]
    if what is not None:
        what += [t for t in got if t not in what]
    return bool(got)


def _plain(xmp: str) -> str:
    """Texty z XMP: obsah značek i hodnoty atributů (bez deklarací jmenných prostorů)."""
    said = re.findall(r"""\s(?!xmlns)[\w:.-]+\s*=\s*(?:"([^"]*)"|'([^']*)')""", xmp or "")
    return unescape(" ".join([re.sub(r"<[^>]*>", " ", xmp or ""), *(a or b for a, b in said)]))


def _file_like(text: str, key: str = "") -> bool:
    """Může v textu být jméno malými písmeny? Text bez mezer bývá jméno souboru, autor přihlašovací jméno."""
    return key == "author" or len(text.split()) == 1


def _more(doc) -> tuple[int, dict[str, str]]:
    """(objekt, další vlastnosti dokumentu mimo obvyklé): Outlook a Acrobat ve Wordu sem píšou jméno a e-mail odesílatele."""
    kind, val = doc.xref_get_key(-1, "Info")
    x = int(val.split()[0]) if kind == "xref" else 0
    known = {"Title", "Author", "Subject", "Keywords", "Creator", "Producer", "CreationDate", "ModDate", "Trapped"}
    return x, {k: v for k in (doc.xref_get_keys(x) if x else ()) if k not in known for t, v in [doc.xref_get_key(x, k)] if t == "string"}


def find(vdoc, texts: list[str] | None = None, step: Callable[[int, int], bool] | None = None) -> Found:
    """Kde v dokumentu ještě jsou údaje, které leží pod značkami začernění. step(hotovo, celkem) se volá průběžně; když vrátí False,
    hledání skončí a výsledek je neúplný (`done`)."""
    found, known = Found(), [Secret(t) for t in (secrets(vdoc) if texts is None else texts)]
    if not known:
        found.done = True
        return found
    total, going = vdoc.page_count + 1, True

    def go() -> bool:
        nonlocal going
        going = going and (step is None or step(found.searched, total))
        return going
    meta, names = tools.current_meta(vdoc), dict(tools.META_KEYS[:5])
    found.title = [names[k].lower() for k in names if _mentions(known, meta.get(k) or "", found.what, _file_like(meta.get(k) or "", k))]
    if vdoc.main and vdoc.meta_override != {}:
        found.title += [k for k, v in _more(vdoc.main.doc)[1].items() if _mentions(known, v, found.what, True)]
    if not found.title and not vdoc.strip_xmp and vdoc.main and _mentions(known, _plain(vdoc.main.doc.get_xml_metadata()), found.what):
        found.title = ["skryté vlastnosti"]
    found.outline = [m.title for m, _row in outline.shown(vdoc) if _mentions(known, m.title, found.what, _file_like(m.title))]
    base = outline.base_of(vdoc, vdoc.pages)
    told = {src: Told(unseen.has_hidden_layer(vdoc.sources[src].doc)) for src in {base, *(ref.src for ref in vdoc.pages)}}
    for row, ref in enumerate(vdoc.pages):
        if not go():
            return found
        _search_page(vdoc.load(row), row, known, found, told[ref.src])
        _search_links(vdoc, row, known, found)
        found.searched = row + 1
    hit = _asker(known, found.what)
    for src, t in told.items():
        doc = vdoc.sources[src].doc
        live = {doc.page_xref(ref.index) for ref in vdoc.pages if ref.src == src}
        found.unseen += [k for k in unseen.find(doc, live, hit, t.shown, t.gone, t.dark, src == base, go) if k not in found.unseen]
    found.done = going
    return found


@dataclass
class Told:
    """Co se o jednom zdroji ví z prohledání stran, aby se to nehlásilo podruhé mezi skrytými údaji."""
    layers: bool                                                   # má vypnutou vrstvu
    shown: set[int] = field(default_factory=set)                   # pole, jejichž hodnota je vidět na straně nebo zmizí s pruhem
    gone: set[int] = field(default_factory=set)                    # poznámky, odkazy a pole pod pruhem
    dark: set[int] = field(default_factory=set)                    # strany, které budou začerněné


def _search_page(page, row: int, known: list[Secret], found: Found, told: Told) -> None:
    bars, every = _bars(page), textfix.words(page, sort=False, **unseen.EVERYWHERE)
    away: dict[str, None] = {}

    def look(some: list) -> list:
        got = _hits(known, some)
        away.update(dict.fromkeys(s.text for s, _h in got))
        return [h for _s, h in got]
    if any(not _under(r, bars) for r in unseen.behind(page, look, told.layers, every)):
        found.behind.append(row)
        found.what += [t for t in away if t not in found.what]
    words = unseen.split(page, every)[0]
    hits = _hits(known, words)
    spots = search.places(page, words, [h for _s, h in hits])
    left = [(s, boxes) for (s, _h), boxes in zip(hits, spots) if not all(_under(b, bars) for b in boxes)]
    if left:
        found.marks[row] = [r for _s, boxes in left for r in boxes]
        found.places += len(left)
        found.what += [t for t in dict.fromkeys(s.text for s, _boxes in left) if t not in found.what]
    fields, notes = redact.goes(page) if bars else ([], [])
    gone = {a.xref for a in (*fields, *notes)}
    told.gone |= gone
    told.dark |= {page.xref} if bars or left else set()
    if left and page.parent.is_form_pdf:                           # vyplněnou hodnotu našlo hledání na straně
        fields += [w for w in page.widgets() if any(w.rect.intersects(r) for r in found.marks[row])]
    told.shown |= {x for w in fields for x in (w.xref, *catalog.above(page.parent, w.xref))}
    for a in page.annots():
        said = _said(a)
        if said and a.xref not in gone and any([_mentions(known, v, found.what, k == "title") for k, v in said.items()]):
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
        under = {ln.n for ln in links.on_page(vdoc, row) if redact.over(ln.rect, bars)}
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
    bad = [k for k, _name in tools.META_KEYS[:5] if _mentions(known, meta.get(k) or "", None, _file_like(meta.get(k) or "", k))]
    if bad:
        doc.set_metadata({k: "" if k in bad else meta.get(k) or "" for k, _name in tools.META_KEYS})
    x, more = _more(doc)
    catalog.unset(doc, x, *(worse := [k for k, v in more.items() if _mentions(known, v, None, True)]))
    if bad or worse or _mentions(known, _plain(doc.get_xml_metadata())):
        doc.del_xml_metadata()
    bad = {n: [k for k, address, note in links.hidden(doc, n) if _in_link(known, address, note)] for n in range(doc.page_count)}
    links.wipe(doc, {n: which for n, which in bad.items() if which})
    for page in doc:
        for a in page.annots():
            said = _said(a)
            new = {k: _blocked(known, v, k == "title") for k, v in said.items()}
            for key, k in (("Contents", "content"), ("T", "title"), ("Subj", "subject")):
                if new.get(k) != said.get(k):
                    doc.xref_set_key(a.xref, key, pymupdf.get_pdf_str(new[k]))
                    catalog.unset(doc, a.xref, "RC")               # naformátovaná kopie téhož textu
    unseen.clean(doc, _asker(known), lambda text, login: _blocked(known, text, login))
    layers = unseen.has_hidden_layer(doc)
    for page in doc:
        unseen.erase(page, lambda words: [h for _s, h in _hits(known, words)], layers)


def _blocked(known: list[Secret], text: str, login: bool = False) -> str:
    """Text s čtverečky místo údajů; všechno ostatní, i konce řádků, zůstane, jak je."""
    starts = [m.start() for m in re.finditer(r"\S+", text)]
    out, at = "", 0
    for a, b in sorted((starts[h[0]] + h[1], starts[h[2]] + h[3] + 1) for _s, h in _hits(known, _as_words(text), login)):
        if a >= at:
            out += text[at:a] + BLOCK
        at = max(at, b)
    return out + text[at:]
