"""Oprava textu, který v PDF už je: přepíše řádek písmem dokumentu, ne podobným (D-073).

Vložená písma bývají ořezaná na použité znaky a nemají tabulku znaků, takže je jiné programy umí jen zobrazit. Tady se
znaky dohledají v převodní tabulce (ToUnicode) a na stranu se zapíšou týmiž kódy, jaké používá zbytek dokumentu. Teprve
když písmeno v písmu opravdu není, použije se podobné písmo a uživatel se to dozví předem."""
from __future__ import annotations

import difflib
import re
import unicodedata

import pymupdf

from . import snap

NUM = r"-?\d*\.?\d+"


def _name(full: str) -> str:
    """Jméno písma k porovnání: bez značky výřezu, mezer a slova Regular (strana a písmo ho píšou různě)."""
    return re.sub(r"[\s,_-]|Regular$", "", re.sub(r"^[A-Z]{6}\+", "", full).replace("#20", ""))


class CodeFace:
    """Písmo dokumentu, do kterého se píše přímo jeho kódy znaků."""

    def __init__(self, doc, xref: int):
        self.doc, self.xref = doc, xref
        self.codes: dict[str, int] = {}
        self.uni: dict[int, str] = {}                              # kód → písmeno, jak to tvrdí převodní tabulka
        self.widths: dict[int, float] = {}
        self.default = 0.0
        self.bytes = 1
        kind = doc.xref_get_key(xref, "Subtype")[1]
        self._to_unicode()
        if kind == "/Type0":
            self.bytes = 2
            if doc.xref_get_key(xref, "Encoding")[1] != "/Identity-H":
                self.codes = {}                                    # jiné kódování by chtělo celou tabulku CMap
            self._cid_widths()
        elif kind in ("/TrueType", "/Type1"):
            self._simple()
        else:
            self.codes = {}

    def _value(self, xref: int, key: str) -> str:
        kind, val = self.doc.xref_get_key(xref, key)
        if kind == "xref":
            x = int(val.split()[0])
            return "" if self.doc.xref_is_stream(x) else self.doc.xref_object(x, compressed=1)
        return "" if kind == "null" else val

    def _to_unicode(self) -> None:
        kind, val = self.doc.xref_get_key(self.xref, "ToUnicode")
        if kind != "xref":
            return
        text = (self.doc.xref_stream(int(val.split()[0])) or b"").decode("latin-1")

        def uni(h: str) -> str:
            return bytes.fromhex(h).decode("utf-16-be", "ignore") if len(h) % 4 == 0 else chr(int(h, 16))

        def note(code: int, char: str) -> None:
            self.codes.setdefault(char, code)
            self.uni[code] = char
        for part in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
            for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", part):
                note(int(a, 16), uni(b))
        for part in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
            for a, b, c, many in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]+)>|\[([^\]]*)\])", part):
                lo, hi = int(a, 16), int(b, 16)
                if many:
                    for k, h in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", many)):
                        note(lo + k, uni(h))
                elif c and hi - lo < 70000:
                    first = uni(c)
                    for k in range(hi - lo + 1):
                        if first:
                            note(lo + k, first[:-1] + chr(ord(first[-1]) + k))

    def _cid_widths(self) -> None:
        up = re.search(r"(\d+) 0 R", self._value(self.xref, "DescendantFonts"))
        if not up:
            self.codes = {}
            return
        cid = int(up.group(1))
        dw = self._value(cid, "DW")
        self.default = float(dw) if re.fullmatch(NUM, dw) else 1000.0
        toks = re.findall(rf"\[|\]|{NUM}", self._value(cid, "W")[1:-1])
        i = 0
        while i < len(toks):
            first = int(float(toks[i]))
            if i + 1 < len(toks) and toks[i + 1] == "[":
                j = toks.index("]", i)
                for k, t in enumerate(toks[i + 2:j]):
                    self.widths[first + k] = float(t)
                i = j + 1
            elif i + 2 < len(toks):
                for c in range(first, min(int(float(toks[i + 1])), first + 70000) + 1):
                    self.widths[c] = float(toks[i + 2])
                i += 3
            else:
                break

    def _simple(self) -> None:
        enc = self._value(self.xref, "Encoding")
        if not self.codes:
            table = "cp1252" if "WinAnsi" in enc else "mac_roman" if "MacRoman" in enc else ""
            if table:
                self.codes = {bytes([c]).decode(table, "ignore"): c for c in range(255, 31, -1) if bytes([c]).decode(table, "ignore")}
            diff = re.search(r"/Differences\s*\[(.*?)\]", enc, re.S)
            at = 0
            for t in re.findall(r"\d+|/[^\s/\[\]]+", diff.group(1)) if diff else ():
                if t[0] != "/":
                    at = int(t)
                    continue
                u = pymupdf.glyph_name_to_unicode(t[1:])
                if u and u != 65533:
                    self.codes[chr(u)] = at
                at += 1
        first = self._value(self.xref, "FirstChar")
        if first.isdigit():
            for k, t in enumerate(re.findall(NUM, self._value(self.xref, "Widths"))):
                self.widths[int(first) + k] = float(t)
        if not self.widths:
            self.codes = {}

    def glyphs_are_codes(self) -> bool:
        """Je číslo obrysu v písmu zároveň kódem znaku? (Identity-H s Identity převodem: Word, LibreOffice, většina tiskáren)"""
        up = re.search(r"(\d+) 0 R", self._value(self.xref, "DescendantFonts"))
        if self.bytes != 2 or not up or self.doc.xref_get_key(self.xref, "Encoding")[1] != "/Identity-H":
            return False
        cid = int(up.group(1))
        kind, val = self.doc.xref_get_key(cid, "CIDToGIDMap")
        return self.doc.xref_get_key(cid, "Subtype")[1] == "/CIDFontType2" and (kind == "null" or val == "/Identity")

    def has(self, char: str) -> bool:
        """Umí písmo znak? Šířka 0 u jednoduchého písma znamená, že ve výřezu není (tak je zapisuje Word)."""
        code = self.codes.get(char)
        return code is not None and self.widths.get(code, self.default) > 0

    def length(self, codes, size: float) -> float:
        return sum(self.widths.get(c, self.default) for c in codes) * size / 1000

    def put(self, page, at, codes, size: float, color, d, sx: float = 1, tc: float = 0) -> None:
        """Zapíše kódy znaků od bodu at; d = směr řádku v souřadnicích strany (y dolů), sx = zúžení písma, tc = proložení."""
        key = f"Pb{self.xref}"
        _font_resource(page, key, self.xref)
        to_pdf = ~page.transformation_matrix
        p = pymupdf.Point(at) * to_pdf
        hexa = "".join(f"{c:0{2 * self.bytes}X}" for c in codes)
        ops = ["q", " ".join(f"{v:.4g}" for v in color) + " rg BT", f"/{key} {size:.4f} Tf {tc / sx:.4f} Tc",
               f"{d[0] * sx:.5f} {-d[1] * sx:.5f} {d[1]:.5f} {d[0]:.5f} {p.x:.3f} {p.y:.3f} Tm <{hexa}> Tj", "ET", "Q"]
        page.wrap_contents()
        pymupdf.TOOLS._insert_contents(page, ("\n".join(ops) + "\n").encode("latin-1"), 1)


class FreeFace:
    """Podobné písmo s celou češtinou, když v písmu dokumentu potřebné písmeno není."""

    def __init__(self, base: str):
        self.font = pymupdf.Font(base)

    def length(self, text: str, size: float) -> float:
        return self.font.text_length(text, size)

    def put(self, page, at, text: str, size: float, color, d, sx: float = 1, tc: float = 0) -> None:
        tw = pymupdf.TextWriter(page.rect, color=color)
        tw.append(at, text, font=self.font, fontsize=size)
        plain = d[0] > 0.9999 and sx == 1
        tw.write_text(page, morph=None if plain else (pymupdf.Point(at), pymupdf.Matrix(d[0] * sx, -d[1] * sx, d[1], d[0], 0, 0)))


class Run:
    """Slovo připravené k zápisu: kousky [(písmo, kódy nebo text)]. Jedno slovo může v dokumentu skládat víc výřezů písma."""

    def __init__(self, parts: list, doubt: list | None = None):
        self.parts = parts
        self.doubt = doubt or []                                   # [(písmeno, posun, šířka)] při velikosti 1: ověřit, že je vidět
        self.pins: list[float] = []                                # přesná místa znaků, když nesedí na šířky písma
        self.total = 0.0
        self.sx, self.tc = 1.0, 0.0                                # zúžení písma a proložení (v násobku velikosti), jak je má okolí

    def each(self) -> list[float]:
        """Šířky jednotlivých znaků při velikosti 1, bez zúžení."""
        return [face.length(what[k:k + 1], 1) for face, what in self.parts for k in range(len(what))]

    def length(self, size: float) -> float:
        return self.total * size if self.pins else sum(self.sx * w + self.tc for w in self.each()) * size

    def put(self, page, at, size: float, color, d) -> None:
        if self.pins:
            one = [(face, what[k:k + 1]) for face, what in self.parts for k in range(len(what))]
            for (face, what), x in zip(one, self.pins):
                face.put(page, pymupdf.Point(at.x + d[0] * x * size, at.y + d[1] * x * size), what, size, color, d)
            return
        x = 0.0
        for face, what in self.parts:
            face.put(page, pymupdf.Point(at.x + d[0] * x, at.y + d[1] * x), what, size, color, d, self.sx, self.tc * size)
            x += (face.length(what, 1) * self.sx + len(what) * self.tc) * size

    def like(self, word: dict) -> bool:
        """Převezme zúžení nebo proložení od slova na straně (musí jít o totéž slovo). False = nesedí ani tak."""
        size, nat = word["style"]["size"], self.each()
        at = [p for _c, p in word["chars"]]
        if len(nat) != len(at) or not sum(nat):
            return False
        if len(nat) == 1:
            adv, nat = [(word["x1"] - word["x0"]) / size], nat
        else:
            adv, nat = [abs(b - a) / size for a, b in zip(at, at[1:])], nat[:-1]
        if not sum(nat):
            return False
        ratio, extra = sum(adv) / sum(nat), (sum(adv) - sum(nat)) / len(nat)
        if max(abs(a - n) for a, n in zip(adv, nat)) <= 0.02:
            return True
        if 0.4 < ratio < 2 and max(abs(a - n * ratio) for a, n in zip(adv, nat)) <= 0.04:
            self.sx = ratio
            return True
        if max(abs(a - n - extra) for a, n in zip(adv, nat)) <= 0.04:
            self.tc = extra
            return True
        return False

    def pin(self, word: dict) -> bool:
        """Posadí znaky přesně tam, kde ve slově stojí (podřezávání dvojic, háček kreslený zvlášť). False = písmo má jinou šířku."""
        size, nat, at = word["style"]["size"], self.each(), [p for _c, p in word["chars"]]
        if len(nat) != len(at) or len(nat) < 2:
            return False
        ratio = sorted(abs(b - a) / size / n for a, b, n in zip(at, at[1:], nat) if n > 0)
        if not ratio or not 0.9 < ratio[len(ratio) // 2] < 1.1:
            return False
        self.pins, self.total = [abs(p - at[0]) / size for p in at], (word["x1"] - word["x0"]) / size
        return True


class Blank(Exception):
    """Písmeno má v písmu dokumentu kód i šířku, ale žádný obrys (tabulky zůstaly celé, obrysy jsou vyhozené)."""


def _joined(pairs: list) -> Run:
    """[(písmo, kód)] → kousky po sobě jdoucích kódů jednoho písma."""
    parts: list = []
    for face, code in pairs:
        if parts and parts[-1][0] is face:
            parts[-1][1].append(code)
        else:
            parts.append((face, [code]))
    return Run(parts)


def _font_resource(page, key: str, font: int) -> None:
    """Přidá písmo do zdrojů strany; zděděné zdroje napřed opíše ke straně."""
    doc, x = page.parent, page.xref
    kind, val = doc.xref_get_key(x, "Resources")
    up = x
    while kind == "null":
        k, v = doc.xref_get_key(up, "Parent")
        if k != "xref":
            doc.xref_set_key(x, "Resources", "<<>>")
            break
        up = int(v.split()[0])
        kind, val = doc.xref_get_key(up, "Resources")
        if kind != "null":
            doc.xref_set_key(x, "Resources", val)
    kind, val = doc.xref_get_key(x, "Resources")
    at, path = (int(val.split()[0]), "") if kind == "xref" else (x, "Resources/")
    kind, val = doc.xref_get_key(at, path + "Font")
    if kind == "xref":
        doc.xref_set_key(int(val.split()[0]), key, f"{font} 0 R")
    else:
        doc.xref_set_key(at, f"{path}Font/{key}", f"{font} 0 R")


def _level(d) -> pymupdf.Matrix:
    """Otočení, po kterém řádek se směrem d běží zleva doprava."""
    return pymupdf.Matrix(d[0], -d[1], d[1], d[0], 0, 0)


def _touches(line: pymupdf.Rect, pick: pymupdf.Rect) -> bool:
    """Zasahuje výběr do řádku? Soused nad a pod ním, kterého se jen dotýká, se nepočítá."""
    return (min(line.y1, pick.y1) - max(line.y0, pick.y0) > 0.4 * min(line.height, pick.height)
            and min(line.x1, pick.x1) - max(line.x0, pick.x0) > 0.5)


def text_at(vdoc, row: int, rects: list) -> dict | None:
    """Řádky pod výběrem připravené k opravě (celé, i s kusy v jiném písmu). None = text tu není."""
    page = vdoc.load(row)
    lines = []
    for block in page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES)["blocks"]:
        for ln in block.get("lines", ()):
            level = _level(ln["dir"])
            box = (pymupdf.Rect(ln["bbox"]) * level).normalize()
            if not any(_touches(box, (pymupdf.Rect(r) * level).normalize()) for r in rects):
                continue
            words = _split(ln, level)
            if words:
                lines.append({"text": " ".join(w["text"] for w in words), "words": words, "dir": ln["dir"]})
    return {"row": row, "lines": lines, "text": "\n".join(ln["text"] for ln in lines)} if lines else None


def _split(ln: dict, level) -> list[dict]:
    """Řádek → slova; kusy bez mezery mezi sebou (rozseknuté „společ nosti“) jsou jedno slovo. x0, x1 = místo na řádku."""
    words: list[dict] = []
    open_word = False
    blank: list = []                                               # mezery od posledního písmene
    for s in ln["spans"]:
        for c in s["chars"]:
            if c["c"].isspace():
                open_word = False
                blank.append((c["c"], pymupdf.Point(c["origin"])))
                continue
            box = (pymupdf.Rect(c["bbox"]) * level).normalize()
            at = pymupdf.Point(c["origin"])
            glued = words and words[-1]["style"]["font"] == s["font"] and abs(words[-1]["style"]["size"] - s["size"]) < 0.1 \
                and -0.05 * box.height <= box.x0 - words[-1]["x1"] <= 0.04 * box.height
            if open_word and words[-1]["style"] is not s and not glued:
                open_word = False                                  # slovo přechází do jiného písma: dva kusy bez mezery
                words[-1]["tight"] = True
            if not open_word and not glued:
                words.append({"text": "", "style": s, "origin": at, "x0": box.x0, "x1": box.x1, "y0": box.y0, "y1": box.y1,
                              "chars": [], "tight": False})
            w = words[-1]
            if not open_word and glued:                            # „mezera“ uvnitř slova bývá háček kreslený zvlášť
                w["chars"] += blank
            open_word, blank = True, []
            w["text"] += c["c"]
            w["chars"].append((c["c"], at))
            w["x1"], w["y0"], w["y1"] = max(w["x1"], box.x1), min(w["y0"], box.y0), max(w["y1"], box.y1)
    return words


def similar(name: str, flags: int) -> tuple[str, str]:
    """Nejbližší písmo s češtinou: (jméno pro PyMuPDF, jméno pro uživatele)."""
    low = _name(name).lower()
    bold, italic = bool(flags & 16) or "bold" in low, bool(flags & 2) or "ital" in low or "obli" in low
    k = 2 * bold + italic
    if flags & 8 or "cour" in low or "mono" in low:
        return ("cour", "coit", "cobo", "cobi")[k], "Courier"
    if "arial" in low or "helv" in low or "calib" in low or "sans" in low or not flags & 4 and "times" not in low:
        return ("helv", "heit", "hebo", "hebi")[k], "Arial"
    return ("tiro", "tiit", "tibo", "tibi")[k], "Times New Roman"


class Faces:
    """Písma, kterými se řádek přepisuje. Pod jedním jménem mívá dokument víc výřezů (základní písmena zvlášť, háčky zvlášť)."""

    def __init__(self, page, blank: set):
        self.page, self.blank = page, blank
        self.seen: set[tuple] = set()                              # (písmo, číslo obrysu nebo písmeno), které strana už ukazuje
        self.fonts = page.parent.get_page_fonts(page.number, full=True)
        self.known: dict[str, list[CodeFace]] = {}
        self.free: dict[str, FreeFace] = {}
        self.outside: set[str] = set()                             # písma, která v dokumentu nejsou vložená
        self.glyphs: dict[tuple, list] = {}
        for sp in page.get_texttrace():
            name = _name(sp["font"])
            for c in sp["chars"]:
                self.seen |= {(name, c[1]), (name, chr(c[0]))}
                self.glyphs.setdefault((int(c[2][0]), int(c[2][1])), []).append((c[2][0], c[2][1], c[0], c[1]))

    def own(self, font: str) -> list[CodeFace]:
        name = _name(font)
        if name not in self.known:
            self.known[name] = []
            mine = [f for f in self.fonts if _name(f[3]) == name]
            if not mine:                                           # nevložené písmo hlásí strana jménem náhradního (Times-Roman)
                mine = [f for f in self.fonts if f[1] == "n/a" and similar(f[3], 0)[1] == similar(font, 0)[1]
                        and ("bold" in f[3].lower()) == ("bold" in font.lower()) and ("italic" in f[3].lower()) == ("italic" in font.lower())]
                self.outside.add(name)
            for x in dict.fromkeys(f[0] for f in mine):
                try:
                    face = CodeFace(self.page.parent, x)
                except Exception:
                    continue
                if face.codes:
                    self.known[name].append(face)
        return self.known[name]

    def pick(self, near: dict, text: str) -> tuple[Run, str]:
        """(slovo k zápisu, jméno podobného písma nebo "") pro nový text; písmo, velikost i zúžení má od slova near."""
        style = near["style"]
        faces, model = self.own(style["font"]), self._same(near)
        pairs = [(next((f for f in faces if f.has(c) and (f.xref, c) not in self.blank), None), c) for c in text]
        if faces and all(f for f, _c in pairs):
            run, name, x = _joined([(f, f.codes[c]) for f, c in pairs]), _name(style["font"]), 0.0
            for f, c in pairs:
                wide = f.length([f.codes[c]], 1)
                if (name, f.codes[c] if f.glyphs_are_codes() else c) not in self.seen:
                    run.doubt.append(((f.xref, c), x, wide))
                x += wide
            if model and model.like(near):
                run.sx, run.tc = model.sx, model.tc
                run.doubt = [(c, x * run.sx + n * run.tc, w * run.sx) for n, (c, x, w) in enumerate(run.doubt)]
            return run, ""
        return self._similar(near, text)

    def _similar(self, near: dict, text: str) -> tuple[Run, str]:
        """Náhradní písmo, zúžené nebo roztažené tak, aby se šířkou podobalo písmu dokumentu."""
        style = near["style"]
        base, label = similar(style["font"], style["flags"])
        free = self.free.setdefault(base, FreeFace(base))
        odd = next((c for c in text if not free.font.has_glyph(ord(c))), None)
        if odd:
            raise ValueError(f"Znak „{odd}“ neumí písmo dokumentu ani náhradní písmo. Nic se nezměnilo.")
        low = _name(style["font"]).lower()
        same = any(k in low for k in {"Arial": ("arial", "helvet", "nimbussans"), "Times New Roman": ("times", "nimbusroman"),
                                      "Courier": ("courier", "nimbusmono")}[label])
        run = Run([(free, text)])
        ratio = (near["x1"] - near["x0"]) / (free.length(near["text"], style["size"]) or 1)
        run.sx = 1.0 if abs(ratio - 1) < 0.03 else max(0.6, min(1.4, ratio))
        return run, "" if same else label

    def _glyph(self, char: str, at) -> int:
        """Číslo obrysu, kterým je písmeno v bodě at na straně nakreslené (0 = nenašlo se)."""
        cell = [g for dx in (-1, 0, 1) for dy in (-1, 0, 1) for g in self.glyphs.get((int(at.x) + dx, int(at.y) + dy), ())
                if g[2] == ord(char[0])]
        best = min(cell, key=lambda g: abs(g[0] - at.x) + abs(g[1] - at.y), default=None)
        return best[3] if best and abs(best[0] - at.x) + abs(best[1] - at.y) < 0.5 else 0

    def again(self, word: dict) -> tuple[Run, str]:
        """(slovo, které se jen posune, jméno podobného písma nebo ""). Písmem dokumentu jen tehdy, když bude vypadat stejně."""
        run = self._same(word)
        if run is not None and (run.like(word) or run.pin(word)):
            return run, ""
        if any(unicodedata.category(c) in ("Cc", "Co", "Cn") or c == "\ufffd" for c in word["text"]):
            raise ValueError("Řádek nejde bezpečně přepsat: text za opravou má v dokumentu poškozenou tabulku písmen a po posunutí by "
                             "vypadal jinak. Nic se nezměnilo. Pomůže Začernit oblast a Psací stroj.")
        return self._similar(word, word["text"])

    def _same(self, word: dict) -> Run | None:
        faces, pairs = self.own(word["style"]["font"]), []
        for char, at in word["chars"]:
            gid, found = self._glyph(char, at), []
            whole = [f for f in faces if f.glyphs_are_codes()]
            if char.isspace() and gid and len(whole) == 1:         # háček kreslený zvlášť se vydává za mezeru
                pairs.append((whole[0], gid))
                continue
            for f in faces:
                if f.glyphs_are_codes():
                    if gid and f.uni.get(gid) == char:
                        found.append((f, gid))
                elif f.has(char) and (not f.uni or sum(u == char for u in f.uni.values()) == 1):
                    found.append((f, f.codes[char]))
            if not found:
                return None
            pairs.append(found[0])
        return _joined(pairs)


def replace_text(vdoc, found: dict, new: str) -> dict:
    """Přepíše řádky nalezené přes text_at. Mění se jen změněná slova; slova za nimi se posunou, slova před nimi zůstanou
    netknutá. Starý text se ze strany opravdu odstraní; obrázky a čáry pod ním zůstanou.
    Vrací {"pozn": co má uživatel vědět, "zmena": změnilo se něco}."""
    blank: set = set()
    while True:
        try:
            return _replace(vdoc, found, new, blank)
        except Blank as e:                                         # tohle písmeno písmo jen slibuje: znovu, náhradním písmem
            blank.add(e.args[0])


def _replace(vdoc, found: dict, new: str, blank: set) -> dict:
    row, old = found["row"], found["lines"]
    fresh = [" ".join(ln.split()) for ln in new.replace("\r\n", "\n").split("\n")]
    notes: list[str] = []
    with snap.edit(vdoc, "Oprava textu", [row]) as ed:
        for page in ed.pages():
            faces = Faces(page, blank)
            others = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
            sheet = (page.rect * page.derotation_matrix).normalize()
            jobs = []
            for k, ln in enumerate(old):
                text = fresh[k] if k < len(fresh) else ""
                if text != ln["text"]:
                    jobs.append((ln["dir"], *_layout(ln, text.split(), faces, others, sheet, notes)))
            for extra in range(len(old), len(fresh)):              # řádky navíc pod posledním
                if fresh[extra]:
                    jobs.append((old[-1]["dir"], [], _below(old[-1], fresh[extra], extra - len(old) + 1, faces, notes)))
            for d, gone, _put in jobs:
                level = _level(d)
                for w in gone:                                     # úzký pruh kolem účaří: sousedních řádků se nesmí dotknout
                    h = w["y1"] - w["y0"]
                    strip = pymupdf.Rect(w["x0"] + 0.1, w["y0"] + h * 0.3, w["x1"] - 0.1, w["y1"] - h * 0.3)
                    if strip.width > 0:
                        page.add_redact_annot((strip * ~level).normalize(), fill=False, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            for d, _gone, put in jobs:
                for run, at, size, color in put:
                    spots = [_spot(page, at, d, size, x, wide) for _c, x, wide in run.doubt]
                    before = [page.get_pixmap(clip=s, dpi=200).samples for s in spots]
                    run.put(page, at, size, color, d)
                    for (letter, _x, _w), s, was in zip(run.doubt, spots, before):
                        if page.get_pixmap(clip=s, dpi=200).samples == was:
                            raise Blank(letter)
    return {"pozn": " ".join(dict.fromkeys(notes)), "zmena": ed.result is not None}


def _spot(page, at, d, size: float, x: float, wide: float) -> pymupdf.Rect:
    """Kde na straně (jak je vidět) stojí písmeno posunuté o x od začátku slova."""
    a, b = at + pymupdf.Point(d) * (x * size), at + pymupdf.Point(d) * ((x + wide) * size)
    up = pymupdf.Point(d[1], -d[0]) * size
    pts = [p * page.rotation_matrix for p in (a + up * 0.95, b + up * 0.95, a - up * 0.25, b - up * 0.25)]
    return pymupdf.Rect(min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts))


def _below(ln: dict, text: str, down: int, faces: Faces, notes: list) -> list:
    """Řádek navíc pod řádkem ln, stejným písmem."""
    first, (dx, dy) = ln["words"][0], ln["dir"]
    style = first["style"]
    step = style["size"] * 1.2 * down
    at = pymupdf.Point(first["origin"].x - dy * step, first["origin"].y + dx * step)
    out, x = [], 0.0
    for part in text.split():
        run, label = faces.pick(first, part)
        _tell(notes, style, part, label)
        out.append((run, pymupdf.Point(at.x + dx * x, at.y + dy * x), style["size"], pymupdf.sRGB_to_pdf(style["color"])))
        x += run.length(style["size"]) + 0.28 * style["size"]
    return out


def _tell(notes: list, style: dict, word: str, label: str) -> None:
    if label:
        notes.append(f"Písmo dokumentu ({_name(style['font'])}) neobsahuje všechna písmena slova „{word}“, použije se podobné ({label}).")


def _layout(ln: dict, fresh: list[str], faces: Faces, others: list, sheet, notes: list) -> tuple[list, list]:
    """Rozvrhne změněný řádek. Vrací (slova ke smazání, [(slovo, bod, velikost, barva)])."""
    old, (dx, dy) = ln["words"], ln["dir"]
    parts: list[list] = []                                         # [původní slovo | None, text, styl, slovo k zápisu | None, šířka]
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, [w["text"] for w in old], fresh, autojunk=False).get_opcodes():
        if op == "equal":
            parts += [[old[a0 + k], fresh[b0 + k], old[a0 + k]["style"], None, old[a0 + k]["x1"] - old[a0 + k]["x0"]] for k in range(a1 - a0)]
            continue
        for k in range(b1 - b0):
            near = old[min(a0 + k, a1 - 1)] if a1 > a0 else old[max(0, a0 - 1)]
            run, label = faces.pick(near, fresh[b0 + k])
            _tell(notes, near["style"], fresh[b0 + k], label)
            parts.append([None, fresh[b0 + k], near["style"], run, run.length(near["style"]["size"])])
    same = 0
    while same < min(len(parts), len(old)) and parts[same][0] is old[same]:
        same += 1
    if same == len(parts):                                         # jen se ubíralo na konci
        return old[same:], []
    gaps = [b["x0"] - a["x1"] for a, b in zip(old, old[1:]) if not a["tight"]]
    usual = sorted(gaps)[len(gaps) // 2] if gaps else 0.28 * old[0]["style"]["size"]
    start = old[same]["x0"] if same < len(old) else old[-1]["x1"] + usual

    behind = same
    while behind < len(parts) and parts[behind][0] is None:
        behind += 1
    rest = [p[0] for p in parts[behind:]]
    if rest and all(p is w for p, w in zip(rest, old[-len(rest):])) and not old[-len(rest) - 1]["tight"]:
        room = rest[0]["x0"] - start - sum(p[4] for p in parts[same:behind]) - usual * (behind - same - 1)
        if behind > same and 0.5 * usual <= room <= 1.7 * usual:   # vejde se na místo starého: zbytek řádku se nehne
            parts, old = parts[:behind], old[:-len(rest)]

    def gap(k: int) -> float:
        a, b = parts[k - 1][0], parts[k][0]
        if a is not None and b is not None and any(p is a and q is b for p, q in zip(old, old[1:])):
            return b["x0"] - a["x1"]
        return usual
    space = [gap(k) for k in range(same + 1, len(parts))]
    width = sum(p[4] for p in parts[same:])
    end, height = old[-1]["x1"], old[0]["y1"] - old[0]["y0"]
    level, right = _level(ln["dir"]), None
    right = (sheet * level).normalize().x1 - 8
    mid = (old[-1]["y0"] + old[-1]["y1"]) / 2
    for w in others:
        w = (w * level).normalize()
        if w.x0 >= end - 0.5 and w.y0 < mid < w.y1:
            right = min(right, w.x0 - 0.2 * height)
    total = width + sum(space)
    k = 1.0
    if space and sum(space) > 0:
        if abs(start + total - end) < 0.04 * (end - old[0]["x0"]):  # skoro stejně dlouhý: pravý okraj nechat, kde byl
            fit = (end - start - width) / sum(space)
            space = [g * fit for g in space] if 0.6 < fit < 1.6 else space
        elif start + total > right:                                # nevejde se: napřed stáhnout mezery, pak zmenšit písmo
            fit = max(0.6, (right - start - width) / sum(space))
            space = [g * fit for g in space]
    total = width + sum(space)
    if start + total > right:
        k = max(0.85, (right - start) / total) if right > start else 0.85
        if start + total * k > right + 1:
            notes.append("Nový text je delší než volné místo na řádku, zasahuje do dalšího textu nebo za okraj.")
    put, gone, x = [], [w for w in old[same:] if not any(p[0] is w for p in parts)], start
    base = old[same]["origin"] if same < len(old) else old[-1]["origin"]
    base_x = (base * level).x
    for n, (word, text, style, run, wide) in enumerate(parts[same:]):
        if n:
            x += space[n - 1] * k
        if word is not None and abs(x - word["x0"]) < 0.05 and k == 1:
            x += wide                                              # stojí, kde stál: nesahat na něj
            continue
        if word is not None:
            run, label = faces.again(word)
            if label:
                notes.append(f"Písmo dokumentu ({_name(style['font'])}) nejde použít znovu, posunutá slova jsou podobným písmem ({label}).")
            gone.append(word)
        shift = x - base_x
        put.append((run, pymupdf.Point(base.x + dx * shift, base.y + dy * shift), style["size"] * k, pymupdf.sRGB_to_pdf(style["color"])))
        x += wide * k
    return gone, put
