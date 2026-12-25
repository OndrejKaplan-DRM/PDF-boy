"""Virtuální dokument: seznam odkazů na stránky zdrojových souborů.

Stránkové operace (přesun, mazání, otočení, sloučení) mění jen tento seznam.
Zdrojové soubory zůstávají netknuté; nové PDF vzniká až v build()/save_as().
"""
from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from typing import Iterable, NamedTuple

import pymupdf

from . import assemble, catalog, owners, pagetree, safeio, steady
from . import look, paper  # noqa: F401 – při načtení opraví v PyMuPDF text strany s polem pro podpis a matice stran s vlastní jednotkou
from .savecheck import ink, verify_saved
from .source import COPY, IMAGE_EXT, NeedsPassword, Source, WrongPassword, file_ext, image_to_pdf, is_encrypted  # noqa: F401 – berou se odsud

MANY_OBJECTS = 8000            # od tolika objektů se při uložení nehledají stejné objekty (5000 stran: 10 s místo 0,05 s)
MEM_LIMIT = 256 * 1024 * 1024  # do této velikosti se soubor čte do paměti a na disku se nezamyká


class PageRef(NamedTuple):
    src: int       # index zdroje ve VDoc.sources
    index: int     # číslo stránky ve zdroji (od 0)
    rot: int = 0   # přidané otočení 0/90/180/270


def page_matrix(w_pt: float, h_pt: float, rot: int, scale: float) -> pymupdf.Matrix:
    """Bod zobrazené strany (v bodech, před přidaným otočením) → bod po přidaném otočení (počátek vlevo nahoře)."""
    m = pymupdf.Matrix(scale, scale).prerotate(rot)
    b = pymupdf.Rect(0, 0, w_pt, h_pt) * m
    m.e, m.f = -b.x0, -b.y0
    return m


def open_source(path: str, password: str | None = None, *, fit_a4: bool = False,
                mem_limit: int | None = None) -> Source:
    path = os.path.abspath(path)
    ext = file_ext(path)
    if ext in IMAGE_EXT:
        return Source(path, image_to_pdf(path, fit_a4), kind="image")
    size = os.path.getsize(path)
    data = None
    if size <= (MEM_LIMIT if mem_limit is None else mem_limit):
        with open(path, "rb") as f:
            data = f.read()
        doc = pymupdf.open(stream=data, filetype=ext or "pdf")
    else:
        doc = pymupdf.open(path)
    if not doc.is_pdf:
        pdf = pymupdf.open("pdf", doc.convert_to_pdf())
        doc.close()
        return Source(path, pdf, kind=ext or "jiný")
    if doc.needs_pass:
        if password is None:
            doc.close()
            raise NeedsPassword(path)
        if not doc.authenticate(password):
            doc.close()
            raise WrongPassword(path)
    if (lost := pagetree.mend(doc)) is not None:
        data = pagetree.rewritten(doc, pymupdf.PDF_ENCRYPT_KEEP if is_encrypted(doc) else pymupdf.PDF_ENCRYPT_NONE)
        doc.close()
        doc = pymupdf.open(stream=data, filetype="pdf")
        if password is not None:
            doc.authenticate(password)
        if not pagetree.readable(doc):
            whole = doc.page_count + lost
            doc.close()
            raise ValueError(f"Soubor je poškozený a nezbyla v něm žádná čitelná strana (původně jich měl {whole}). Stáhni ho nebo si ho "
                             "vyžádej znovu.")
    owners.settle(doc)
    return Source(path, doc, data=data, password=password, lost=lost)


class VDoc:
    def __init__(self):
        self.sources: list[Source] = []
        self.pages: list[PageRef] = []
        self.clean_pages: list[PageRef] = []
        self.path: str | None = None
        self.label, self.home = "", ""            # jméno a složka k uložení, když dokument nemá vlastní soubor (příloha z PDF)
        self.meta_override: dict | None = None   # None = ponechat metadata zdroje
        self.strip_xmp = False
        self.encrypt: dict | None = None          # None = ponechat; {"mode": "none"} | {"mode": "aes", "user":…, "owner":…, "perm":…}
        self.rev = 0                              # roste s každou změnou seznamu stránek
        self.redact_theirs = False                # provést i značky začernění z jiného programu (člověk to potvrdil)
        self.redact_pictures: list[int] = []      # strany, které se při začernění musely převést na obraz (poslední sestavení)
        self.redact_clean: list[str] = []         # začerněné údaje, které se mají smazat i z vlastností, záložek a komentářů
        self._undo: list[tuple] = []              # (popis, seznam stran | None, úprava poznámek | None)
        self._redo: list[tuple] = []
        self._branch: tuple | None = None         # (hloubka rozvětvení, odložené kroky „znovu“)
        self._sizes: dict[tuple[int, int], tuple[float, float]] = {}
        self._turns: dict[tuple[int, int], tuple[int, pymupdf.Matrix]] = {}
        self.uid = uuid.uuid4().hex               # značka dokumentu v odkazech na strany jiných zdrojů (core/links.py)
        self.opened = False                       # dokument otevřený ze souboru (False = vznikl sloučením)
        self.instead: dict[tuple, tuple] = {}     # strana (zdroj, strana) → výměna nebo kopie, která bez ní převezme její záložky
        self.marks: tuple | None = None           # osnova, kterou uživatel upravil: (záložky, zdroje, které v ní už jsou); None = ze souborů
        self._dropped: tuple = ()                 # úpravy, které už z historie vypadly (strop 200 kroků)
        self._clean: tuple = ()                   # stav při otevření nebo posledním uložení (state_key)

    # ---------- otevření ----------
    @classmethod
    def open(cls, path: str, password: str | None = None) -> "VDoc":
        v = cls()
        s = v.add_source(path, password)
        v.pages = v._all_pages(s)
        v.path = v.sources[s].path
        v.opened = True
        v.mark_clean()
        return v

    def add_source(self, path: str, password: str | None = None, fit_a4: bool = False) -> int:
        """Otevře soubor jako zdroj stran. Soubor, ze kterého už strany v dokumentu jsou, se otevře znovu: druhý exemplář
        téhož formuláře má mít vlastní políčka a úprava jednoho nesmí změnit druhý (D-087). Totéž platí pro soubor, jehož strany
        se mezitím upravily a z dokumentu zmizely: podruhé se vloží tak, jak je na disku, ne s vyplněnými poli nebo pruhy z prvně."""
        path = os.path.abspath(path)
        used = {p.src for p in self.pages}
        for i, s in enumerate(self.sources):
            if s.path == path and i not in used and not s.modified and not (s.kind == "image" and fit_a4) and s.unchanged():
                return i
        self.sources.append(open_source(path, password, fit_a4=fit_a4))
        return len(self.sources) - 1

    def _all_pages(self, s: int) -> list[PageRef]:
        """Všechny strany zdroje. Strana, kterou má soubor zapsanou víckrát jako tentýž objekt (tak zdvojoval PDF-boy do 0.14.3),
        dostane pro další výskyty vlastní obsah; jinak by se poznámka nebo začernění projevily na všech naráz (D-087)."""
        doc, first, again = self.sources[s].doc, {}, []
        refs = [PageRef(s, i) for i in range(doc.page_count)]
        for ref in refs:
            at = first.setdefault(doc.page_xref(ref.index), ref.index)
            if at != ref.index:
                again.append((ref.index, at))
        if again:
            own = self._copies([PageRef(s, at) for _i, at in again], assemble.labels(self, [refs[i] for i, _at in again]))
            for (i, _at), ref in zip(again, own):
                refs[i] = ref
        return refs

    def close(self):
        for s in self.sources:
            try:
                s.doc.close()
            except Exception:
                pass
        self.sources, self.pages = [], []

    # ---------- čtení ----------
    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def main(self) -> Source | None:
        return self.sources[0] if self.sources else None

    @property
    def name(self) -> str:
        return os.path.basename(self.path) if self.path else self.label or "bez názvu"

    def load(self, i: int) -> pymupdf.Page:
        r = self.pages[i]
        return self.sources[r.src].doc[r.index]

    def page_size(self, i: int) -> tuple[float, float]:
        """Rozměr stránky v bodech včetně přidaného otočení."""
        r = self.pages[i]
        key = (r.src, r.index)
        wh = self._sizes.get(key)
        if wh is None:
            rect = self.sources[r.src].doc[r.index].rect
            wh = self._sizes[key] = (rect.width, rect.height)
        return (wh[1], wh[0]) if r.rot in (90, 270) else wh

    def _turn(self, i: int) -> tuple[int, pymupdf.Matrix]:
        r = self.pages[i]
        key = (r.src, r.index)
        got = self._turns.get(key)
        if got is None:
            page = self.sources[r.src].doc[r.index]
            got = self._turns[key] = (page.rotation, pymupdf.Matrix(page.rotation_matrix))
        return got

    def turn(self, i: int) -> int:
        """O kolik stupňů po směru hodin je strana při zobrazení otočená (otočení uložené v souboru + přidané v okně)."""
        return (self._turn(i)[0] + self.pages[i].rot) % 360

    def to_view(self, i: int) -> pymupdf.Matrix:
        """Souřadnice strany, v jakých PyMuPDF vrací text a poznámky (vždy bez otočení strany), → strana tak, jak je vidět.
        Odkazy a výsledky OCR jsou naopak v souřadnicích už otočené strany (tam platí jen page_matrix)."""
        r = self.pages[i]
        w, h = self.page_size(i)
        if r.rot in (90, 270):
            w, h = h, w
        return self._turn(i)[1] * page_matrix(w, h, r.rot, 1.0)

    @property
    def pages_changed(self) -> bool:
        return self.pages != self.clean_pages

    def state_key(self) -> tuple:
        """Čím se dokument liší od otevřených souborů. Po návratu krokem zpět je stejný jako předtím, takže okno pozná,
        že není co ukládat, i když se mezitím něco změnilo a vrátilo."""
        edits = tuple(u[2].uid for u in self._undo if u[2] is not None)
        meta = tuple(sorted(self.meta_override.items())) if self.meta_override is not None else None
        enc = tuple(sorted((k, str(v)) for k, v in self.encrypt.items())) if self.encrypt is not None else None
        return (tuple(self.pages), self._dropped + edits, meta, self.strip_xmp, enc,
                tuple((s.path, s.hard) for s in self.sources if s.hard))

    def mark_clean(self) -> None:
        """Současný stav je na disku (po otevření a po uložení)."""
        self.clean_pages = list(self.pages)
        self._clean = self.state_key()

    @property
    def dirty(self) -> bool:
        return self.state_key() != self._clean

    def is_identity(self) -> bool:
        """Stránky jsou přesně hlavní zdroj v původním pořadí a bez otočení."""
        n = self.sources[0].doc.page_count if self.sources else 0
        return len(self.pages) == n and all(p == PageRef(0, i) for i, p in enumerate(self.pages))

    def on_disk(self) -> bool:
        """Je v okně přesně to, co v souboru? Pak ho převod i čtení dostane rovnou, jinak se jim sestaví kopie."""
        return bool(self.path and self.main and self.main.lost is None and self.is_identity() and not self.dirty)

    def file_source(self) -> Source | None:
        """Soubor na disku, ke kterému dokument patří. Po uložení je to nový soubor, ne ten, ze kterého se strany berou."""
        main = self.main
        if main is None or not self.path or not os.path.isfile(self.path) or (self.path == main.path and main.unchanged()):
            return main
        return open_source(self.path, self.saved_password())

    def as_shown(self) -> pymupdf.Document:
        """Dokument tak, jak je teď v okně: s pořadím stran a neuloženými úpravami."""
        return self.main.doc if self.is_identity() else self.build()

    def has_signatures(self) -> bool:
        used = {p.src for p in self.pages}
        for i in used:
            try:
                if self.sources[i].doc.get_sigflags() > 0:
                    return True
            except Exception:
                pass
        return False

    def saved_password(self) -> str | None:
        """Heslo, kterým půjde otevřít uložená kopie (None = bez hesla nebo neznámé)."""
        enc = self.encrypt
        if enc is None:
            return self.main.password if self.main else None
        if enc.get("mode") == "aes":
            return enc.get("user") or enc.get("owner") or None
        return None

    def find_ref(self, src: int, index: int) -> int:
        """Pozice stránky zdroje ve virtuálním dokumentu, nebo -1."""
        for i, p in enumerate(self.pages):
            if p.src == src and p.index == index:
                return i
        return -1

    # ---------- krok zpět ----------
    def _fork(self):
        """Nová úprava po kroku zpět: kroky „znovu“ se nezahodí, odloží se jako větev, ke které se jde vrátit."""
        if self._redo:
            self._branch = (len(self._undo), list(self._redo))
            self._redo.clear()
        if len(self._undo) >= 200:                                 # historie má strop; s nejstarším krokem se posune i větev
            if self._undo[0][2] is not None:
                self._dropped += (self._undo[0][2].uid,)
            del self._undo[0]
            if self._branch:
                self._branch = (self._branch[0] - 1, self._branch[1]) if self._branch[0] > 0 else None

    def _push(self, label: str):
        self._fork()
        self._undo.append((label, list(self.pages), None))

    def push_edit(self, edit):
        """Zapíše provedenou úpravu poznámek (objekt s apply/revert) do historie kroků zpět."""
        self._fork()
        self._undo.append((edit.label, None, edit))

    def history(self) -> tuple[list[str], list[str]]:
        """(provedené kroky od nejstaršího, kroky „znovu“ v pořadí, jak přijdou na řadu)."""
        return [u[0] for u in self._undo], [r[0] for r in reversed(self._redo)]

    def branch(self) -> list[str]:
        """Odložená větev: kroky, které by jinak zahodila nová úprava po kroku zpět."""
        return [r[0] for r in reversed(self._branch[1])] if self._branch else []

    def switch_branch(self) -> int:
        """Vrátí dokument do místa rozvětvení a k „znovu“ nabídne odloženou větev; současná větev se odloží místo ní.
        Vrací počet kroků, které jsou teď k dispozici pro „znovu“."""
        if not self._branch:
            return 0
        depth, lost = self._branch
        while len(self._undo) > depth and self.undo():
            pass
        while len(self._undo) < depth and self.redo():
            pass
        if len(self._undo) != depth:
            return 0
        self._branch = (depth, list(self._redo)) if self._redo else None
        self._redo = list(lost)
        return len(lost)

    def _changed(self):
        self.rev += 1

    def bump(self):
        """Obsah některé strany se změnil (core/snap.py): všechno počítané na verzi dokumentu se spočítá znovu."""
        self.rev += 1

    # ---------- označeno k začernění ----------
    def marked(self) -> tuple[int, int]:
        """Kolik míst je označených k začernění: (tady, v jiném programu). Počítá se vždy ze stran, jak právě jsou. Počítadlo, které
        se vedlo zvlášť, se s nimi rozešlo a označené místo se uložilo čitelné (do 0.19.1, D-119)."""
        each = [owners.blacked(self.sources[p.src].doc, (p.index,)) for p in self.pages]
        return sum(own for own, _theirs in each), sum(theirs for _own, theirs in each)

    @property
    def redact_pending(self) -> int:
        """Kolik míst se začerní, až dokument půjde z programu ven: jakmile je v něm vlastní značka, všechna označená; samotné
        značky z jiného programu jen se souhlasem."""
        own, theirs = self.marked()
        return own + theirs if own or self.redact_theirs else 0

    @contextmanager
    def outgoing(self):
        """Dokument, jak smí z programu ven i bez uložení (tisk, obrázky, text): označená místa jsou v něm začerněná. Když není
        co začernit, je to on sám. Čísla stran sedí."""
        if not self.redact_pending:
            yield self
            return
        out = VDoc()
        out.sources.append(Source(self.path or "", self.build(), kind=COPY))
        out.pages = [PageRef(0, i) for i in range(self.page_count)]
        try:
            yield out
        finally:
            out.close()

    def forget_size(self, src: int, index: int):
        self._sizes.pop((src, index), None)
        self._turns.pop((src, index), None)

    def can_undo(self) -> str | None:
        return self._undo[-1][0] if self._undo else None

    def can_redo(self) -> str | None:
        return self._redo[-1][0] if self._redo else None

    def _step(self, src: list, dst: list, forward: bool) -> str | None:
        if not src:
            return None
        label, pages, edit = src.pop()
        if edit is not None:
            edit.apply(self) if forward else edit.revert(self)
            dst.append((label, None, edit))
        else:
            dst.append((label, list(self.pages), None))
            self.pages = pages
            self._changed()
        return label

    def undo(self) -> str | None:
        return self._step(self._undo, self._redo, False)

    def redo(self) -> str | None:
        return self._step(self._redo, self._undo, True)

    # ---------- stránkové operace ----------
    def _rows(self, rows: Iterable[int]) -> list[int]:
        return sorted(set(self._listed(rows)))

    def _listed(self, rows: Iterable[int]) -> list[int]:
        out = [int(r) for r in rows]
        if any(r < 0 or r >= len(self.pages) for r in out):
            raise IndexError("stránka mimo rozsah")
        return out

    def move(self, rows: Iterable[int], dest: int) -> list[int]:
        """Přesune stránky před pozici dest (0…počet). Vrací nové pozice přesunutých."""
        rows = self._rows(rows)
        if not rows:
            return []
        dest = max(0, min(int(dest), len(self.pages)))
        chosen = set(rows)
        picked = [self.pages[r] for r in rows]
        rest = [p for i, p in enumerate(self.pages) if i not in chosen]
        at = dest - sum(1 for r in rows if r < dest)
        new = rest[:at] + picked + rest[at:]
        if new == self.pages:
            return rows
        self._push("Přesun stránek")
        self.pages = new
        self._changed()
        return list(range(at, at + len(picked)))

    def delete(self, rows: Iterable[int]) -> int:
        rows = self._rows(rows)
        if not rows:
            return 0
        if len(rows) >= len(self.pages):
            raise ValueError("Dokument musí mít aspoň jednu stránku.")
        chosen = set(rows)
        self._push("Smazání stránek")
        self.pages = [p for i, p in enumerate(self.pages) if i not in chosen]
        self._changed()
        return len(rows)

    def rotate(self, rows: Iterable[int], deg: int) -> None:
        rows = self._rows(rows)
        deg %= 360
        if not rows or deg == 0:
            return
        if deg % 90:
            raise ValueError("otočení jen po 90°")
        self._push("Otočení stránek")
        for r in rows:
            p = self.pages[r]
            self.pages[r] = p._replace(rot=(p.rot + deg) % 360)
        self._changed()

    def insert(self, at: int, refs: list[PageRef], label: str = "Vložení stránek") -> list[int]:
        if not refs:
            return []
        at = max(0, min(int(at), len(self.pages)))
        self._push(label)
        self.pages[at:at] = refs
        self._changed()
        return list(range(at, at + len(refs)))

    def insert_file(self, at: int, path: str, password: str | None = None, fit_a4: bool = False) -> list[int]:
        return self.insert(at, self._all_pages(self.add_source(path, password, fit_a4)), "Vložení souboru")

    def insert_bytes(self, at: int, data: bytes, name: str, label: str, kind: str = "pdf") -> list[int]:
        """Vloží strany hotového PDF z paměti (schránka, tažení mezi záložkami)."""
        return self.insert(at, self._from_bytes(data, name, kind), label)

    def _from_bytes(self, data: bytes, name: str, kind: str) -> list[PageRef]:
        self.sources.append(Source(name, pymupdf.open("pdf", data), data=data, kind=kind))
        k = len(self.sources) - 1
        return [PageRef(k, i) for i in range(self.sources[k].doc.page_count)]

    def _copies(self, refs: list[PageRef], labels: list[dict]) -> list[PageRef]:
        """Tytéž strany podruhé, s vlastním obsahem, poznámkami i políčky (nový zdroj druhu COPY)."""
        doc = assemble.build(self, refs, False, pins=True)
        try:
            doc.set_toc([])
            if labels:                                             # popisek strany (i, ii, A-1) bývá vytištěný i na ní
                doc.set_page_labels(labels)
            data = steady.tobytes(doc, garbage=1)                          # bez komprese: beze změny se stejný obrázek pozná a uloží jednou
        finally:
            doc.close()
        return self._from_bytes(data, os.path.basename(self.sources[refs[0].src].path), COPY)

    def duplicate(self, rows: Iterable[int]) -> list[int]:
        """Zdvojené strany mají vlastní obsah: poznámka, vyplněné pole ani začernění na jedné se na druhé neprojeví (D-087)."""
        rows = self._rows(rows)
        refs = [self.pages[r] for r in rows]
        if not refs:
            return []
        return self._stand_in(refs, self.insert(rows[-1] + 1, self._copies(refs, assemble.labels(self, refs)), "Zdvojení stránek"))

    def _stand_in(self, refs: list[PageRef], rows: list[int]) -> list[int]:
        """Strany na řádcích `rows` jsou kopie stran `refs`: když originál z dokumentu zmizí, vedou jeho záložky a odkazy na kopii,
        a když zmizí kopie, vedou její odkazy na originál."""
        for r, n in zip(refs, rows):
            new = self.pages[n][:2]
            if new != r[:2]:
                self.instead[r[:2]] = new
                self.instead.setdefault(new, r[:2])
        return rows

    def paste(self, at: int, refs: list[PageRef], vers: list[int], data: bytes, name: str) -> list[int]:
        """Vloží strany zkopírované nebo vyjmuté z tohoto dokumentu (`vers` = ver jejich zdrojů, `data` = jejich PDF z té chvíle).
        Vyjmuté se vrátí samy, je to přesun: zůstanou jim záložky, odkazy i pole. Které v dokumentu pořád jsou, přibudou jako kopie."""
        if not {r[:2] for r in refs} & {p[:2] for p in self.pages} and [self.sources[r.src].ver for r in refs] == vers:
            return self.insert(at, refs, "Vložení vyjmutých stran")
        return self._stand_in(refs, self.insert_bytes(at, data, name, "Vložení zkopírovaných stran", COPY))

    def reverse(self, rows: Iterable[int] | None = None) -> None:
        rows = self._rows(rows) if rows else list(range(len(self.pages)))
        if len(rows) < 2:
            return
        self._push("Obrácení pořadí")
        vals = [self.pages[r] for r in rows][::-1]
        for r, v in zip(rows, vals):
            self.pages[r] = v
        self._changed()

    def replace(self, row: int, path: str, src_page: int = 0, password: str | None = None,
                fit_a4: bool = False) -> None:
        """Vymění jednu stránku za stránku z jiného souboru (např. sken podepsané strany)."""
        self._rows([row])
        s = self.add_source(path, password, fit_a4)
        if not 0 <= src_page < self.sources[s].doc.page_count:
            raise IndexError("stránka ve vkládaném souboru neexistuje")
        self._push("Výměna stránky")
        self.instead[self.pages[row][:2]] = (s, src_page)
        self.pages[row] = PageRef(s, src_page)
        self._changed()

    # ---------- sestavení nového PDF ----------
    def build(self, rows: Iterable[int] | None = None, pins: bool = False) -> pymupdf.Document:
        """Nové PDF ze seznamu stran. Základem je kopie hlavního dokumentu, takže přežije všechno, co k němu patří a na
        stranách to není: přílohy, formulář, vrstvy, popisky stran, záložky (D-069). S `rows` vznikne jen výtah stran
        (vytažení, schránka) v zadaném pořadí, i s opakováním; přílohy ani vlastnosti celého dokumentu se do něj neberou. pins=True
        jen pro strany, které se mohou vrátit do tohoto dokumentu: jejich odkazy si pamatují i cíle mimo výtah (core/links.py)."""
        refs = list(self.pages) if rows is None else [self.pages[r] for r in self._listed(rows)]
        return assemble.build(self, refs, rows is None, pins)

    def save_options(self, out: pymupdf.Document, garbage: int = 3, deflate: bool = True) -> dict:
        """Parametry uložení sestaveného dokumentu: úklid, komprese a zachované nebo nové heslo."""
        if garbage == 3 and len({p.src for p in self.pages}) > 1:
            garbage = 4                                            # stejné obrázky a písma zdvojených a sloučených stran jen jednou
        if garbage > 2 and out.xref_length() > MANY_OBJECTS:
            garbage = 2
        kw = dict(garbage=garbage, deflate=deflate, use_objstms=1)
        enc = self.encrypt
        if enc is None:
            main = self.main
            if is_encrypted(out):
                kw["encryption"] = pymupdf.PDF_ENCRYPT_KEEP
            elif main is not None and main.encrypted and main.password:
                # kopie vznikla odemčená (úpravy poznámek nebo sloučení): zamkni ji stejným heslem
                kw.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=main.password, owner_pw=main.password,
                          permissions=int(main.doc.permissions))
            else:
                kw["encryption"] = pymupdf.PDF_ENCRYPT_NONE
        elif enc.get("mode") == "aes":
            kw.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=enc.get("user") or None,
                      owner_pw=enc.get("owner") or enc.get("user") or None,
                      permissions=int(enc.get("perm", -1)))
        else:
            kw["encryption"] = pymupdf.PDF_ENCRYPT_NONE
        return kw

    def save_as(self, path: str, rows: Iterable[int] | None = None, *, garbage: int = 3,
                deflate: bool = True, doc: pymupdf.Document | None = None, expect: int | None = None) -> None:
        """Sestaví PDF a bezpečně ho zapíše: dočasný soubor → znovu otevřít a porovnat → teprve pak výměna za cíl.
        expect: kolik stran má výsledek mít (pojistka proti chybě v sestavení)."""
        out = doc or self.build(rows)
        try:
            if expect is not None and out.page_count != expect:
                raise OSError(f"sestavený dokument má jiný počet stran: {out.page_count} místo {expect}")
            kw = self.save_options(out, garbage, deflate)
            if kw["garbage"] == 4:
                catalog.share_pictures(out)
            before = ink(out)
            pages, password = out.page_count, self.saved_password()
            safeio.atomic_write(path, lambda tmp: steady.save(out, tmp, **kw), lambda tmp: verify_saved(tmp, pages, password, before))
        finally:
            out.close()
