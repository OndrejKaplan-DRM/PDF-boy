"""Virtuální dokument: seznam odkazů na stránky zdrojových souborů.

Stránkové operace (přesun, mazání, otočení, sloučení) mění jen tento seznam.
Zdrojové soubory zůstávají netknuté; nové PDF vzniká až v build()/save_as().
"""
from __future__ import annotations

import os
import time
from typing import Iterable, NamedTuple

import pymupdf

from . import catalog, safeio

MANY_OBJECTS = 8000            # od tolika objektů se při uložení nehledají stejné objekty (5000 stran: 10 s místo 0,05 s)
MEM_LIMIT = 256 * 1024 * 1024  # do této velikosti se soubor čte do paměti a na disku se nezamyká
IMAGE_EXT = {"png", "jpg", "jpeg", "bmp", "gif", "tif", "tiff", "webp", "jp2", "jpx", "pnm", "pgm", "ppm", "pbm"}
OTHER_EXT = {"xps", "oxps", "epub", "cbz", "fb2", "mobi", "svg", "txt"}
A4 = (595.276, 841.89)


class NeedsPassword(Exception):
    """Soubor je zaheslovaný a heslo nebylo zadáno."""


class WrongPassword(Exception):
    """Zadané heslo neplatí."""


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


class Source:
    """Jeden otevřený zdrojový soubor (vždy jako PDF; obrázky a jiné formáty se převedou)."""

    def __init__(self, path: str, doc: pymupdf.Document, *, data: bytes | None = None,
                 password: str | None = None, kind: str = "pdf"):
        self.path = path
        self.doc = doc
        self.data = data            # původní bajty (None = otevřeno z disku, soubor je zamčený)
        self.password = password
        self.kind = kind            # "pdf" | "image" | jiný původní formát
        self.encrypted = is_encrypted(doc)
        self.modified = False       # změněn obsah zdroje (poznámky, oprava textu…), ne jen pořadí stránek
        self.hard = 0               # úpravy, které neumí krok zpět (jen starší cesty); roste s každou
        self.ver = 0                # roste s každou změnou obsahu (zneplatní vykreslené dlaždice)
        try:
            st = os.stat(path)
            self.size, self.mtime = st.st_size, st.st_mtime
        except OSError:
            self.size, self.mtime = (len(data) if data else 0), 0.0

    @property
    def synthetic(self) -> bool:
        return self.kind != "pdf"

    def unchanged(self) -> bool:
        """Je na disku ještě ten soubor, který je načtený? (Po uložení nebo po zásahu jiného programu už ne.)"""
        try:
            return os.stat(self.path).st_mtime == self.mtime
        except OSError:
            return False


def is_encrypted(doc: pymupdf.Document) -> bool:
    """Dokument je šifrovaný (i když už je odemčený heslem).
    POZOR: po authenticate() se nesmí volat doc.needs_pass – MuPDF při něm zkusí prázdné heslo,
    zahodí platný klíč a uložení s PDF_ENCRYPT_KEEP pak vyrobí nečitelný soubor."""
    try:
        return bool(doc.is_encrypted or (doc.metadata or {}).get("encryption"))
    except Exception:
        return False


def _blocks(rows: list[int], slack: int = 4) -> list[tuple[int, int]]:
    """Strany (vzestupně) → úseky, které se vloží vcelku. Menší mezery se vloží taky (a pak vynechají): odkazy mezi
    stranami jednoho úseku zůstanou funkční. Z dlouhého souboru, ze kterého je potřeba jen pár stran, se zbytek nevkládá."""
    if not rows:
        return []
    lo, hi = rows[0], rows[-1]
    if hi - lo + 1 <= slack * len(rows) + 20:
        return [(lo, hi)]
    out = [[lo, lo]]
    for r in rows[1:]:
        if r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return [(a, b) for a, b in out]


def _ext(path: str) -> str:
    return os.path.splitext(path)[1].lower().lstrip(".")


def image_to_pdf(path: str, fit_a4: bool = False) -> pymupdf.Document:
    """Obrázek (i vícestránkový TIFF) → PDF v paměti. fit_a4: stránka A4, obrázek vepsaný s okrajem."""
    img = pymupdf.open(path)
    try:
        raw = pymupdf.open("pdf", img.convert_to_pdf())
    finally:
        img.close()
    if not fit_a4:
        return raw
    out = pymupdf.open()
    margin = 28.35  # 1 cm
    for pg in raw:
        w, h = pg.rect.width, pg.rect.height
        pw, ph = (A4[1], A4[0]) if w > h else A4
        page = out.new_page(width=pw, height=ph)
        scale = min((pw - 2 * margin) / w, (ph - 2 * margin) / h)
        tw, th = w * scale, h * scale
        rect = pymupdf.Rect((pw - tw) / 2, (ph - th) / 2, (pw + tw) / 2, (ph + th) / 2)
        page.show_pdf_page(rect, raw, pg.number)
    raw.close()
    return out


def open_source(path: str, password: str | None = None, *, fit_a4: bool = False,
                mem_limit: int | None = None) -> Source:
    path = os.path.abspath(path)
    ext = _ext(path)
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
    return Source(path, doc, data=data, password=password)


class VDoc:
    def __init__(self):
        self.sources: list[Source] = []
        self.pages: list[PageRef] = []
        self.clean_pages: list[PageRef] = []
        self.path: str | None = None
        self.meta_override: dict | None = None   # None = ponechat metadata zdroje
        self.strip_xmp = False
        self.encrypt: dict | None = None          # None = ponechat; {"mode": "none"} | {"mode": "aes", "user":…, "owner":…, "perm":…}
        self.rev = 0                              # roste s každou změnou seznamu stránek
        self.redact_pending = 0                   # počet oblastí označených k začernění (odstraní se při uložení)
        self._undo: list[tuple] = []              # (popis, seznam stran | None, úprava poznámek | None)
        self._redo: list[tuple] = []
        self._branch: tuple | None = None         # (hloubka rozvětvení, odložené kroky „znovu“)
        self._sizes: dict[tuple[int, int], tuple[float, float]] = {}
        self._turns: dict[tuple[int, int], tuple[int, pymupdf.Matrix]] = {}
        self.opened = False                       # dokument otevřený ze souboru (False = vznikl sloučením)
        self._dropped: tuple = ()                 # úpravy, které už z historie vypadly (strop 200 kroků)
        self._clean: tuple = ()                   # stav při otevření nebo posledním uložení (state_key)

    # ---------- otevření ----------
    @classmethod
    def open(cls, path: str, password: str | None = None) -> "VDoc":
        v = cls()
        s = v.add_source(path, password)
        v.pages = [PageRef(s, i) for i in range(v.sources[s].doc.page_count)]
        v.path = v.sources[s].path
        v.opened = True
        v.mark_clean()
        return v

    def add_source(self, path: str, password: str | None = None, fit_a4: bool = False) -> int:
        path = os.path.abspath(path)
        for i, s in enumerate(self.sources):
            if s.path == path and not (s.kind == "image" and fit_a4) and s.unchanged():
                return i
        self.sources.append(open_source(path, password, fit_a4=fit_a4))
        return len(self.sources) - 1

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
        return os.path.basename(self.path) if self.path else "bez názvu"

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
        out = sorted({int(r) for r in rows})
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
        s = self.add_source(path, password, fit_a4)
        n = self.sources[s].doc.page_count
        return self.insert(at, [PageRef(s, i) for i in range(n)], "Vložení souboru")

    def duplicate(self, rows: Iterable[int]) -> list[int]:
        rows = self._rows(rows)
        if not rows:
            return []
        return self.insert(rows[-1] + 1, [self.pages[r] for r in rows], "Zdvojení stránek")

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
        self.pages[row] = PageRef(s, src_page)
        self._changed()

    # ---------- sestavení nového PDF ----------
    def _clone(self, src: Source) -> pymupdf.Document:
        """Samostatná kopie zdroje, do které smíme zasahovat."""
        if src.modified or (src.data is None and src.synthetic):
            return pymupdf.open("pdf", src.doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE))
        doc = pymupdf.open(stream=src.data, filetype="pdf") if src.data is not None else pymupdf.open(src.path)
        if doc.needs_pass:
            doc.authenticate(src.password or "")
        return doc

    def build(self, rows: Iterable[int] | None = None) -> pymupdf.Document:
        """Nové PDF ze seznamu stran. Základem je kopie hlavního dokumentu, takže přežije všechno, co k němu patří a na
        stranách to není: přílohy, formulář, vrstvy, popisky stran, záložky (D-069). S `rows` vznikne jen výtah stran
        (vytažení, schránka) a přílohy ani vlastnosti celého dokumentu se do něj neberou."""
        refs = list(self.pages) if rows is None else [self.pages[r] for r in self._rows(rows)]
        if not refs:
            raise ValueError("Dokument by neměl žádnou stránku.")
        whole = rows is None
        base = 0 if whole and not self.sources[0].synthetic else refs[0].src
        out = self._clone(self.sources[base])
        order, foreign = self._gather(out, base, refs)
        if order != list(range(out.page_count)):
            keep = catalog.take(out) if whole else None
            labels = self._labels(refs) if whole else []
            out.select(order)
            if keep is not None:
                catalog.put_back(out, keep, labels)
        if foreign:
            self._merge_toc(out, refs, base)
            if whole:
                for s in sorted(foreign):
                    catalog.copy_attachments(self.sources[s].doc, out)
        for n, r in enumerate(refs):
            if r.rot:
                pg = out[n]
                pg.set_rotation((pg.rotation + r.rot) % 360)
        if self.meta_override is not None:
            out.set_metadata(self.meta_override)
        if self.strip_xmp:
            out.del_xml_metadata()
        if self.redact_pending > 0:
            from .annots import finalize_redactions
            finalize_redactions(out)
        return out

    def _gather(self, out: pymupdf.Document, base: int, refs: list[PageRef]) -> tuple[list[int], set[int]]:
        """Přidá na konec `out` strany, které v něm nejsou (cizí soubory a zdvojené strany). Vrací čísla stran v `out`
        v pořadí dokumentu a množinu cizích zdrojů. Souvislý kus cizího souboru se vkládá vcelku, ať v něm zůstanou odkazy."""
        order: list[int] = [-1] * len(refs)
        seen: set[tuple[int, int]] = set()
        extra: dict[int, list[tuple[int, int]]] = {}               # zdroj → [(strana zdroje, místo v pořadí)]
        for n, r in enumerate(refs):
            if r.src == base and (r.src, r.index) not in seen:
                order[n] = r.index
            else:
                extra.setdefault(r.src, []).append((r.index, n))
            seen.add((r.src, r.index))
        for s, want in extra.items():
            doc = self.sources[s].doc
            first: dict[int, int] = {}                             # první výskyt každé strany; další jsou zdvojené
            again: list[tuple[int, int]] = []
            for index, n in want:
                if index in first or s == base:
                    again.append((index, n))
                else:
                    first[index] = n
            blocks = _blocks(sorted(first)) + [(i, i) for i, _n in again]
            places = [{i: first[i] for i in range(a, b + 1) if i in first} for a, b in _blocks(sorted(first))] + [{i: n} for i, n in again]
            hidden = catalog.layers(doc)
            for k, ((a, b), at) in enumerate(zip(blocks, places)):
                start, top = out.page_count, out.xref_length()
                out.insert_pdf(doc, from_page=a, to_page=b, final=1 if k == len(blocks) - 1 else 0)
                if hidden:
                    catalog.adopt_layers(out, top, hidden)
                for index, n in at.items():
                    order[n] = start + index - a
        return order, set(extra) - {base}

    def _labels(self, refs: list[PageRef]) -> list[dict]:
        """Popisky stran (i, ii, A-1…): každá strana si nechá svůj, protože bývá vytištěný i na ní."""
        rules = {s: catalog.labels(self.sources[s].doc) for s in {r.src for r in refs}}
        if not any(rules.values()):
            return []
        return catalog.label_rules([rules[r.src][r.index] if rules[r.src] else None for r in refs])

    def _merge_toc(self, out: pymupdf.Document, refs: list[PageRef], base: int) -> None:
        """Záložky po vložení cizích stran. Sloučený dokument má na první úrovni jména souborů; do otevřeného dokumentu
        přibude záložka jen za vložený soubor s víc stranami a jeho vlastní záložky zůstanou, jak byly."""
        first: dict[tuple[int, int], int] = {}
        for n, r in enumerate(refs):
            first.setdefault((r.src, r.index), n)
        groups = []                                                # (od které strany, položky)
        for s in sorted({r.src for r in refs}):
            if s == base and self.opened:
                continue
            pages = [n for (src, _i), n in first.items() if src == s]
            if self.opened and len(pages) < 2:
                continue
            src = self.sources[s]
            items = [[1, os.path.splitext(os.path.basename(src.path))[0], min(pages) + 1]]
            try:
                own = src.doc.get_toc()
            except Exception:
                own = []
            items += [[lvl + 1, title, first[(s, page - 1)] + 1] for lvl, title, page in own if (s, page - 1) in first]
            groups.append((min(pages), items))
        if not groups:
            return
        if self.opened:                                            # vlastní záložky po skupinách první úrovně, vložené mezi ně
            try:
                own = out.get_toc(False)                           # i s cílem a vzhledem záložky
            except Exception:
                own = []
            mine: list[tuple[int, list]] = []
            for item in own:
                if item[0] == 1 or not mine:
                    mine.append((max(0, item[2] - 1), []))
                mine[-1][1].append(item)
            groups = sorted(mine + groups, key=lambda g: g[0])
        toc, prev = [], 0
        for _at, items in groups:
            for lvl, *rest in items:
                prev = max(1, min(lvl, prev + 1))                  # úrovně musí růst nejvýš o 1
                toc.append([prev, *rest])
        try:
            out.set_toc(toc)
        except Exception:
            pass

    def save_options(self, out: pymupdf.Document, garbage: int = 3, deflate: bool = True) -> dict:
        """Parametry uložení sestaveného dokumentu: úklid, komprese a zachované nebo nové heslo."""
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
                raise OSError(f"sestavený dokument má {out.page_count} stran místo {expect}")
            kw = self.save_options(out, garbage, deflate)
            before = ink(out)
            pages, password = out.page_count, self.saved_password()
            safeio.atomic_write(path, lambda tmp: out.save(tmp, **kw), lambda tmp: verify_saved(tmp, pages, password, before))
        finally:
            out.close()


# ---------- ověření uloženého souboru ----------
INK_PAGES = 5            # kolik stran se po uložení porovná obrazem (první, poslední a něco mezi)
INK_SECONDS = 1.5        # déle porovnávání netrvá, u obřích skenů se zkontroluje méně stran


def ink(doc: pymupdf.Document, rows: list[int] | None = None) -> dict[int, float]:
    """Kolik „inkoustu“ je na vzorku stran: {strana: průměrná tmavost 0–255}. Slouží k poznání, že se při ukládání
    neztratil obsah stran (Acrobat uměl uložit prázdné strany)."""
    n = doc.page_count
    if rows is None:
        rows = sorted({0, n - 1, *(round(k * (n - 1) / (INK_PAGES - 1)) for k in range(INK_PAGES))}) if n else []
    out: dict[int, float] = {}
    end = time.perf_counter() + INK_SECONDS
    for i in rows:
        page = doc[i]
        k = 150 / max(page.rect.width, page.rect.height, 1)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(k, k), colorspace=pymupdf.csGRAY, alpha=False)
        data = pix.samples
        out[i] = 255 - sum(data) / max(1, len(data))
        if time.perf_counter() > end:
            break
    return out


def verify_saved(path: str, pages: int, password: str | None, before: dict[int, float]) -> None:
    """Zkontroluje právě zapsaný soubor (ještě dočasný): jde otevřít, má všechny strany a na vzorku stran stejný obsah.
    Když něco nesedí, vyhodí výjimku a původní soubor se nevymění."""
    with pymupdf.open(path, filetype="pdf") as doc:
        if doc.needs_pass and not (password and doc.authenticate(password)):
            raise OSError("uložený soubor nejde otevřít zadaným heslem")
        if doc.page_count != pages:
            raise OSError(f"uložený soubor má {doc.page_count} stran místo {pages}")
        for i, now in ink(doc, list(before)).items():
            if before[i] > 0.05 and now < before[i] * 0.6:
                raise OSError(f"na straně {i + 1} uloženého souboru chybí část obsahu")
