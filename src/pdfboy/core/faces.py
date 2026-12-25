"""Písma strany pro opravu textu: kódy znaků, šířky a obrysy vložených písem a psaní týmiž kódy (D-073)."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

import pymupdf

from . import paper

NUM = r"-?\d*\.?\d+"
# rodiny písem podle jména; příznak patkového písma v PDF bývá špatně (CorelDRAW ho dává i Arialu), rozhoduje jen u neznámých
SANS = re.compile("arial|helv|calib|sans|myriad|verdana|tahoma|trebuc|segoe|frutiger|univers|futura|roboto|lato|corbel|candara|franklin|gothic|"
                  "grotes|avenir|aptos|carlito|swiss|optima|officina|cmss|heros")
SERIF = re.compile("times|roman|serif|georgia|garamond|cambria|constantia|palatin|bookman|minion|century|caslon|baskerv|bodoni|antiqua|cmr")


LIGATURES = {c: unicodedata.normalize("NFKC", c) for c in map(chr, range(0xFB00, 0xFB07))}      # ﬀ → ff


def plain_name(full: str) -> str:
    """Jméno písma k porovnání: bez značky výřezu, mezer a slova Regular (strana a písmo ho píšou různě)."""
    return re.sub(r"[\s,_-]|Regular$", "", re.sub(r"^[A-Z]{6}\+", "", full).replace("#20", ""))


def model(words: list[dict], k: int) -> dict:
    """Slovo, jehož písmem se píše text vložený před k-té: to předchozí. Horní index (m², odkaz na poznámku) vzorem být nemá."""
    sizes = Counter()
    for w in words:
        sizes[round(w["style"]["size"], 1)] += len(w["text"])
    usual, before, after = sizes.most_common(1)[0][0], words[max(0, k - 1)], words[min(k, len(words) - 1)]
    return after if before["style"]["size"] < 0.85 * usual <= after["style"]["size"] else before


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
            char = LIGATURES.get(char, char)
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
                    self.codes[LIGATURES.get(chr(u), chr(u))] = at
                at += 1
        first = self._value(self.xref, "FirstChar")
        if first.isdigit():
            for k, t in enumerate(re.findall(NUM, self._value(self.xref, "Widths"))):
                self.widths[int(first) + k] = float(t)
        if not self.widths:
            self.codes = {}
        for code, char in self.uni.items():
            if self.widths.get(code) and not self.widths.get(self.codes.get(char)):
                self.codes[char] = code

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

    def ways(self, char: str) -> int:
        """Kolika kódy jde znak zapsat. Převodní tabulky z TeXu mají některé znaky dvakrát, druhý kód ale ve výřezu není."""
        return sum(u == char and self.widths.get(code, self.default) > 0 for code, u in self.uni.items())

    def blank(self) -> list[int] | None:
        """Mezera, jestli ji písmo má."""
        return [self.codes[" "]] if self.has(" ") else None

    def length(self, codes, size: float) -> float:
        return sum(self.widths.get(c, self.default) for c in codes) * size / 1000

    def put(self, page, at, codes, size: float, color, d, sx: float = 1, tc: float = 0) -> None:
        """Zapíše kódy znaků od bodu at; d = směr řádku v souřadnicích strany (y dolů), sx = zúžení písma, tc = proložení."""
        key = f"Pb{self.xref}"
        _font_resource(page, key, self.xref)
        p = pymupdf.Point(at) * paper.to_pdf(page)
        hexa = "".join(f"{c:0{2 * self.bytes}X}" for c in codes)
        ops = ["q", " ".join(f"{v:.4g}" for v in color) + " rg BT", f"/{key} {size:.4f} Tf {tc / sx:.4f} Tc",
               f"{d[0] * sx:.5f} {-d[1] * sx:.5f} {d[1]:.5f} {d[0]:.5f} {p.x:.3f} {p.y:.3f} Tm <{hexa}> Tj", "ET", "Q"]
        paper.add_content(page, "\n".join(ops))


class FreeFace:
    """Podobné písmo s celou češtinou, když v písmu dokumentu potřebné písmeno není."""

    def __init__(self, base: str):
        self.font = pymupdf.Font(base)

    def blank(self) -> str:
        return " "

    def length(self, text: str, size: float) -> float:
        return self.font.text_length(text, size)

    def put(self, page, at, text: str, size: float, color, d, sx: float = 1, tc: float = 0) -> None:
        at = pymupdf.Point(at) + paper.slip(page)
        tw = pymupdf.TextWriter(page.rect, color=color)
        tw.append(at, text, font=self.font, fontsize=size)
        plain = d[0] > 0.9999 and sx == 1
        tw.write_text(page, morph=None if plain else (at, pymupdf.Matrix(d[0] * sx, -d[1] * sx, d[1], d[0], 0, 0)))


class Run:
    """Slovo připravené k zápisu: kousky [(písmo, kódy nebo text)]. Jedno slovo může v dokumentu skládat víc výřezů písma."""

    def __init__(self, parts: list):
        self.parts = parts
        self.doubt: list[tuple] = []                                 # [(písmo, písmeno)], která strana ještě neukazuje: ověřit, že mají obrys
        self.pins: list[float] = []                                # přesná místa znaků, když nesedí na šířky písma
        self.total = 0.0
        self.sx, self.tc = 1.0, 0.0                                # zúžení písma a proložení (v násobku velikosti), jak je má okolí
        self.spaced = False                                        # za slovem je mezera (jinak by se zkopírovala dvě úzce stojící slova jako jedno)

    def each(self) -> list[float]:
        """Šířky jednotlivých znaků při velikosti 1, bez zúžení."""
        return [face.length(what[k:k + 1], 1) for face, what in self.parts for k in range(len(what))]

    def length(self, size: float) -> float:
        return self.total * size if self.pins else sum(self.sx * w + self.tc for w in self.each()) * size

    def put(self, page, at, size: float, color, d) -> None:
        blank = self.parts[-1][0].blank() if self.spaced else None
        if self.pins:
            one = [(face, what[k:k + 1]) for face, what in self.parts for k in range(len(what))]
            for n, ((face, what), x) in enumerate(zip(one, self.pins), 1):
                what = what + blank if blank and n == len(one) else what
                face.put(page, pymupdf.Point(at.x + d[0] * x * size, at.y + d[1] * x * size), what, size, color, d, self.sx)
            return
        x = 0.0
        for n, (face, what) in enumerate(self.parts, 1):
            said = what + blank if blank and n == len(self.parts) else what
            face.put(page, pymupdf.Point(at.x + d[0] * x, at.y + d[1] * x), said, size, color, d, self.sx, self.tc * size)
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
        if not ratio or not 0.4 < (usual := ratio[len(ratio) // 2]) < 2:
            return False
        if not 0.9 < usual < 1.1:                                  # zúžené písmo: musí být zúžená všechna písmena stejně
            if sum(abs(r / usual - 1) < 0.03 for r in ratio) < 0.7 * len(ratio):
                return False
            self.sx = usual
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


def similar(name: str, flags: int) -> tuple[str, str]:
    """Nejbližší písmo s češtinou: (jméno pro PyMuPDF, jméno pro uživatele)."""
    low = plain_name(name).lower()
    bold, italic = bool(flags & 16) or "bold" in low, bool(flags & 2) or "ital" in low or "obli" in low
    k = 2 * bold + italic
    if flags & 8 or "cour" in low or "mono" in low:
        return ("cour", "coit", "cobo", "cobi")[k], "Courier"
    if SANS.search(low) or not (flags & 4 or SERIF.search(low)):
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
            name = plain_name(sp["font"])
            drawn: list[tuple] = []                                # (x, y, písmena, číslo obrysu); -1 = další písmeno téhož obrysu
            for ucs, gid, (x, y), _box in sp["chars"]:
                char = LIGATURES.get(chr(ucs), chr(ucs))
                if gid < 0 and drawn:
                    char, gid = drawn[-1][2] + char, drawn.pop()[3]
                drawn.append((x, y, char, gid))
            for x, y, char, gid in drawn:
                self.seen |= {(name, gid), (name, char)}
                self.glyphs.setdefault((int(x), int(y)), []).append((x, y, char, gid))

    def own(self, font: str) -> list[CodeFace]:
        name = plain_name(font)
        if name not in self.known:
            self.known[name] = []
            mine = [f for f in self.fonts if plain_name(f[3]) == name]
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

    @staticmethod
    def tell(notes: list, style: dict, word: str, label: str) -> None:
        """Doplní vysvětlení, když se místo písma dokumentu použilo podobné; prázdné slovo = nic nového, jen se posouvalo."""
        if label:
            name = plain_name(style["font"])
            notes.append(f"Písmo dokumentu ({name}) neobsahuje všechna písmena slova „{word}“, použije se podobné ({label})." if word else
                         f"Písmo dokumentu ({name}) nejde použít znovu, posunutá slova jsou podobným písmem ({label}).")

    def pick(self, near: dict, text: str) -> tuple[Run, str]:
        """(slovo k zápisu, jméno podobného písma nebo "") pro nový text; písmo, velikost i zúžení má od slova near."""
        style = near["style"]
        faces, model = self.own(style["font"]), self._same(near)
        pairs = [(next((f for f in faces if f.has(c) and (f.xref, c) not in self.blank), None), c) for c in self._letters(faces, text, plain_name(style["font"]))]
        if faces and all(f for f, _c in pairs):
            run, name = _joined([(f, f.codes[c]) for f, c in pairs]), plain_name(style["font"])
            run.doubt = [(f, c) for f, c in pairs if (name, f.codes[c] if f.glyphs_are_codes() else c) not in self.seen]
            if model and model.like(near):
                run.sx, run.tc = model.sx, model.tc
            return run, ""
        return self._similar(near, text)

    def _letters(self, faces: list[CodeFace], text: str, name: str) -> list[str]:
        """Text po znacích písma: kde dokument místo dvou nebo tří písmen kreslí slitek (ﬁ), použije se i v novém slově."""
        out, k = [], 0
        while k < len(text):
            n = next((n for n in (3, 2) if len(t := text[k:k + n]) == n and t.isalpha()
                      and any(f.has(t) and (name, t) in self.seen for f in faces)), 1)
            out.append(text[k:k + n])
            k += n
        return out

    def _similar(self, near: dict, text: str) -> tuple[Run, str]:
        """Náhradní písmo, zúžené nebo roztažené tak, aby se šířkou podobalo písmu dokumentu."""
        style = near["style"]
        base, label = similar(style["font"], style["flags"])
        free = self.free.setdefault(base, FreeFace(base))
        odd = next((c for c in text if not free.font.has_glyph(ord(c))), None)
        if odd:
            raise ValueError(f"Znak „{odd}“ neumí písmo dokumentu ani náhradní písmo. Nic se nezměnilo.")
        low = plain_name(style["font"]).lower()
        same = any(k in low for k in {"Arial": ("arial", "helvet", "nimbussans"), "Times New Roman": ("times", "nimbusroman"),
                                      "Courier": ("courier", "nimbusmono")}[label])
        run = Run([(free, text)])
        ratio = (near["x1"] - near["x0"]) / (free.length(near["text"], style["size"]) or 1)
        run.sx = 1.0 if abs(ratio - 1) < 0.03 else max(0.6, min(1.4, ratio))
        return run, "" if same else label

    def _glyph(self, char: str, at) -> int:
        """Číslo obrysu, kterým je písmeno v bodě at na straně nakreslené (0 = nenašlo se)."""
        cell = [g for dx in (-1, 0, 1) for dy in (-1, 0, 1) for g in self.glyphs.get((int(at.x) + dx, int(at.y) + dy), ())
                if g[2] == char]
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
                elif f.has(char) and (not f.uni or f.ways(char) == 1):
                    found.append((f, f.codes[char]))
            if not found:
                return None
            pairs.append(found[0])
        return _joined(pairs)
