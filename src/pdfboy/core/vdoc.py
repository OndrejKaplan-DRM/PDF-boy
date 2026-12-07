"""Virtuální dokument: seznam odkazů na stránky zdrojových souborů.

Stránkové operace (přesun, mazání, otočení, sloučení) mění jen tento seznam.
Zdrojové soubory zůstávají netknuté; nové PDF vzniká až v build()/save_as().
"""
from __future__ import annotations

import os
from typing import Iterable, NamedTuple

import pymupdf

from . import safeio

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
        self.modified = False       # změněn obsah zdroje (poznámky apod.), ne jen pořadí stránek
        self.ver = 0                # roste s každou změnou obsahu (zneplatní vykreslené dlaždice)
        try:
            st = os.stat(path)
            self.size, self.mtime = st.st_size, st.st_mtime
        except OSError:
            self.size, self.mtime = (len(data) if data else 0), 0.0

    @property
    def synthetic(self) -> bool:
        return self.kind != "pdf"


def is_encrypted(doc: pymupdf.Document) -> bool:
    """Dokument je šifrovaný (i když už je odemčený heslem).
    POZOR: po authenticate() se nesmí volat doc.needs_pass – MuPDF při něm zkusí prázdné heslo,
    zahodí platný klíč a uložení s PDF_ENCRYPT_KEEP pak vyrobí nečitelný soubor."""
    try:
        return bool(doc.is_encrypted or (doc.metadata or {}).get("encryption"))
    except Exception:
        return False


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

    # ---------- otevření ----------
    @classmethod
    def open(cls, path: str, password: str | None = None) -> "VDoc":
        v = cls()
        s = v.add_source(path, password)
        v.pages = [PageRef(s, i) for i in range(v.sources[s].doc.page_count)]
        v.clean_pages = list(v.pages)
        v.path = v.sources[s].path
        return v

    def add_source(self, path: str, password: str | None = None, fit_a4: bool = False) -> int:
        path = os.path.abspath(path)
        for i, s in enumerate(self.sources):
            if s.path == path and not (s.kind == "image" and fit_a4):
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

    @property
    def pages_changed(self) -> bool:
        return self.pages != self.clean_pages

    @property
    def dirty(self) -> bool:
        return (self.pages_changed or self.meta_override is not None or self.strip_xmp
                or self.encrypt is not None or any(s.modified for s in self.sources))

    def is_identity(self) -> bool:
        """Stránky jsou přesně hlavní zdroj v původním pořadí a bez otočení."""
        n = self.sources[0].doc.page_count if self.sources else 0
        return len(self.pages) == n and all(p == PageRef(0, i) for i, p in enumerate(self.pages))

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
        refs = list(self.pages) if rows is None else [self.pages[r] for r in self._rows(rows)]
        if not refs:
            raise ValueError("Dokument by neměl žádnou stránku.")
        idx = [r.index for r in refs]
        single = len({r.src for r in refs}) == 1 and len(set(idx)) == len(idx)
        if single:
            out = self._clone(self.sources[refs[0].src])
            if idx != list(range(out.page_count)):
                out.select(idx)
        else:
            out = self._build_merged(refs)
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

    def _build_merged(self, refs: list[PageRef]) -> pymupdf.Document:
        out = pymupdf.open()
        runs: list[tuple[int, int, int]] = []          # (zdroj, od, do) – souvislé běhy
        for r in refs:
            if runs and runs[-1][0] == r.src and runs[-1][2] + 1 == r.index:
                runs[-1] = (r.src, runs[-1][1], r.index)
            else:
                runs.append((r.src, r.index, r.index))
        last_run = {s: n for n, (s, _, _) in enumerate(runs)}
        named = len({s for s, _, _ in runs}) > 1
        seen: set[int] = set()
        toc: list[list] = []
        for n, (s, a, b) in enumerate(runs):
            src = self.sources[s]
            start = out.page_count
            out.insert_pdf(src.doc, from_page=a, to_page=b, final=1 if last_run[s] == n else 0)
            shift = 0
            if named and s not in seen:
                seen.add(s)
                toc.append([1, os.path.splitext(os.path.basename(src.path))[0], start + 1])
            if named:
                shift = 1
            try:
                for lvl, title, page in src.doc.get_toc():
                    if a <= page - 1 <= b:
                        toc.append([lvl + shift, title, start + (page - 1 - a) + 1])
            except Exception:
                pass
        if toc:
            prev = 0
            for e in toc:                               # úrovně musí růst nejvýš o 1
                e[0] = max(1, min(e[0], prev + 1))
                prev = e[0]
            try:
                out.set_toc(toc)
            except Exception:
                pass
        if self.sources and self.meta_override is None:
            try:
                out.set_metadata(dict(self.sources[refs[0].src].doc.metadata or {}))
            except Exception:
                pass
        return out

    def save_as(self, path: str, rows: Iterable[int] | None = None, *, garbage: int = 3,
                deflate: bool = True, doc: pymupdf.Document | None = None) -> None:
        """Sestaví PDF a bezpečně ho zapíše (dočasný soubor → přejmenování)."""
        out = doc or self.build(rows)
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
        try:
            safeio.atomic_write(path, lambda tmp: out.save(tmp, **kw))
        finally:
            out.close()
