"""Písma strany pro opravu textu: kódy znaků, šířky a obrysy vložených písem a psaní týmiž kódy (D-073)."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from contextlib import contextmanager

import pymupdf

from . import paper

mu = pymupdf.mupdf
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


@contextmanager
def loaded(doc, xref: int, page=None):
    """Písmo dokumentu načtené tak, jak ho MuPDF kreslí. None = je poškozené, takže ani na straně nic neukáže. Písmo Type3 bez vlastních
    prostředků si je půjčuje ze strany (`page`); kdyby je nedostalo od nikoho, MuPDF spadne i s celým programem."""
    pdf = pymupdf._as_pdf_document(doc)
    o = mu.pdf_new_indirect(pdf, xref, 0)
    around = mu.pdf_resource_stack()
    around.next = None
    around.resources = mu.ll_pdf_page_resources(pymupdf._as_pdf_page(page).m_internal) if page is not None else None
    try:
        font = mu.ll_pdf_load_font(pdf.m_internal, around, o.m_internal)
    except Exception:
        yield None
        return
    try:
        yield font
    finally:
        mu.ll_pdf_drop_font(font)


def _outline(font, gid: int) -> tuple | None:
    """Obrys číslo gid načteného písma (x0, y0, x1, y1 při velikosti 1, y nahoru); None = nic nekreslí."""
    r = mu.fz_bound_glyph(mu.FzFont(mu.ll_fz_keep_font(font.font)), gid, mu.FzMatrix(1, 0, 0, 1, 0, 0))
    return (r.x0, r.y0, r.x1, r.y1) if max(r.x1 - r.x0, r.y1 - r.y0) > 0.005 else None      # prázdný má 0,0000001


def draws_nothing(page, name: str, gid: int) -> bool:
    """Je obrys číslo gid prázdný ve všech písmech strany, která se takhle jmenují?"""
    seen = False
    for x in dict.fromkeys(f[0] for f in page.parent.get_page_fonts(page.number, full=True)):
        with loaded(page.parent, x, page) as font:
            if font and plain_name(mu.ll_fz_font_name(font.font)) == plain_name(name):
                if _outline(font, gid):
                    return False
                seen = True
    return seen


class CodeFace:
    """Písmo dokumentu, do kterého se píše přímo jeho kódy znaků."""

    def __init__(self, doc, xref: int):
        self.doc, self.xref = doc, xref
        self.codes: dict[str, int] = {}                            # písmeno → kód pro nový text
        self.uni: dict[int, str] = {}                              # kód → písmeno, jak to tvrdí převodní tabulka
        self.widths: dict[int, float] = {}
        self.gids: dict[int, int] = {}
        self.shapes: dict[int, tuple | None] = {}
        self.default = 0.0
        self.bytes = 1
        kind = doc.xref_get_key(xref, "Subtype")[1]
        self._to_unicode()
        if kind == "/Type0" and doc.xref_get_key(xref, "Encoding")[1] == "/Identity-H":
            self.bytes = 2
            self._cid_widths()
        elif kind in ("/TrueType", "/Type1"):
            self._simple()
        else:                                                      # jiné kódování by chtělo celou tabulku CMap, Type3 kresbu písmen
            raise ValueError(f"písmo {kind} neumím použít znovu")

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
        cid = int(re.search(r"(\d+) 0 R", self._value(self.xref, "DescendantFonts")).group(1))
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
        if not self.widths:                                        # standardní písma (Helvetica, Times, Courier) je mít nemusí
            with loaded(self.doc, self.xref) as font:
                self.widths = {code: mu.ll_pdf_lookup_hmtx(font, code).w for code in self.codes.values()} if font else {}
        for code, char in self.uni.items():
            if self.widths.get(code) and not self.widths.get(self.codes.get(char)):
                self.codes[char] = code

    def glyph(self, code: int) -> int:
        """Číslo obrysu, kterým se kód kreslí (0 = žádný)."""
        if code not in self.gids:
            with loaded(self.doc, self.xref) as font:
                self.gids[code] = max(0, mu.ll_pdf_font_cid_to_gid(font, code)) if font else 0
        return self.gids[code]

    def shape(self, code: int) -> tuple | None:
        """Obrys písmene (x0, y0, x1, y1 při velikosti 1, y nahoru). None = písmo ho nemá: ve výřezu bývají i písmena, která jsou jen
        v tabulkách, a na straně by po nich zbylo prázdné místo (do 0.19.3 zbylo z „však“ jen „v ak“)."""
        if code not in self.shapes:
            self.shapes[code] = None
            if gid := self.glyph(code):
                with loaded(self.doc, self.xref) as font:
                    self.shapes[code] = _outline(font, gid)
        return self.shapes[code]

    def in_unicode(self) -> bool:
        """Dvoubajtové písmo bez převodní tabulky: CorelDRAW v něm znaky čísluje rovnou podle Unicode, jiné programy pořadím obrysů, a pak by
        se místo napsaného písmene vytisklo jiné. Musí proto být vidět na tvaru: g, p, q, y sahají pod účaří a malá a, c, e… jsou nižší
        než b, d, h."""
        low, tall, deep = ([b for c in some if self.widths.get(ord(c)) and (b := self.shape(ord(c)))] for some in ("acemnorsuvxz", "bdhkl", "gpqy"))
        return (len(low) > 3 and bool(tall and deep) and max(b[3] for b in low) < min(b[3] for b in tall)
                and max(b[1] for b in deep) < min(b[1] for b in low + tall) - 0.05)

    def learn(self, read: dict[int, str]) -> None:
        """Jednoduché písmo bez převodní tabulky, které má kódování jen uvnitř sebe: který kód je které písmeno, se pozná z toho, co je
        jím na straně napsané (`read`: číslo obrysu → písmeno)."""
        if self.bytes == 1 and not self.uni:
            for code, wide in self.widths.items():
                if wide > 0 and (char := read.get(self.glyph(code))):
                    self.codes.setdefault(char, code)

    def drew(self, char: str, shown: str, gid: int) -> int | None:
        """Kód, kterým je na straně nakreslené písmeno: obrys číslo `gid`, podle písma znak `shown`, podle textu strany `char`. Musí sedět
        obrys i znak. Tabulka totiž mívá dva kódy pro jeden znak a výřezy téhož písma stejná čísla obrysů, i když je obrys jen v jednom."""
        ways = [c for c, u in self.uni.items() if u == shown]
        if self.bytes == 1:
            ways = [c for c in (self.codes.get(shown), *ways, *self.widths) if c is not None]
        elif shown == "\ufffd" and ord(char[0]) not in self.uni:
            ways = [ord(char[0])]                                  # znak, který tabulka nezná, hlásí text strany přímo jeho kódem
        return next((c for c in ways if self.glyph(c) == gid and (shown.isspace() or self.shape(c))), None)

    def code(self, char: str) -> int | None:
        """Kód, kterým jde znak napsat, nebo None. Šířka 0 u jednoduchého písma znamená, že ve výřezu není (tak je zapisuje Word); mezera
        naopak nesmí nic kreslit (za mezeru se vydává i háček kreslený zvlášť)."""
        first = self.codes.get(char)
        ways = [c for c in (first, *(c for c, u in self.uni.items() if u == char and c != first)) if c is not None]
        return next((c for c in ways if self.widths.get(c, self.default) > 0 and (self.shape(c) is None) == char.isspace()), None)

    def blank(self) -> list[int] | None:
        """Mezera, jestli ji písmo má."""
        code = self.code(" ")
        return None if code is None else [code]

    def length(self, codes, size: float) -> float:
        return sum(self.widths.get(c, self.default) for c in codes) * size / 1000

    def put(self, page, at, codes, size: float, color, d, sx: float = 1, tc: float = 0, pins=()) -> None:
        """Zapíše kódy znaků od bodu at; d = směr řádku v souřadnicích strany (y dolů), sx = zúžení písma, tc = proložení,
        pins = kde má který znak začínat (při velikosti 1, vůči prvnímu), když to neplyne ze šířek písma."""
        key = f"Pb{self.xref}"
        _font_resource(page, key, self.xref)
        said = [f"{c:0{2 * self.bytes}X}" for c in codes]
        for k, (a, b) in enumerate(zip(pins, pins[1:])):
            said[k] += f"> {1000 * (self.length(codes[k:k + 1], 1) - (b - a) / sx):.1f} <"
        ops = ["q", " ".join(f"{v:.4g}" for v in color) + " rg BT", f"/{key} {size:.4f} Tf {tc / sx:.4f} Tc",
               f"{paper.text_at(page, at, d, sx)} [<{''.join(said)}>] TJ", "ET", "Q"]
        paper.add_content(page, "\n".join(ops))


class FreeFace:
    """Podobné písmo s celou češtinou, když v písmu dokumentu potřebné písmeno není."""

    def __init__(self, base: str):
        self.font = pymupdf.Font(base)

    def blank(self) -> str:
        return " "

    def length(self, text: str, size: float) -> float:
        return self.font.text_length(text, size)

    def put(self, page, at, text: str, size: float, color, d, sx: float = 1, tc: float = 0, pins=()) -> None:
        at = pymupdf.Point(at) + paper.slip(page)
        tw = pymupdf.TextWriter(page.rect, color=color)
        tw.append(at, text, font=self.font, fontsize=size)
        plain = d[0] > 0.9999 and sx == 1
        tw.write_text(page, morph=None if plain else (at, pymupdf.Matrix(d[0] * sx, -d[1] * sx, d[1], d[0], 0, 0)))


class Run:
    """Slovo připravené k zápisu: kousky [(písmo, kódy nebo text)]. Jedno slovo může v dokumentu skládat víc výřezů písma."""

    def __init__(self, parts: list):
        self.parts = parts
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
        if self.spaced and blank is None:
            end = self.length(size)
            _gap(page, pymupdf.Point(at.x + d[0] * end, at.y + d[1] * end), size, d)
        x, k = 0.0, 0
        for n, (face, what) in enumerate(self.parts, 1):
            pins, k = self.pins[k:k + len(what)], k + len(what)
            x = pins[0] * size if pins else x
            said = what + blank if blank and n == len(self.parts) else what
            face.put(page, pymupdf.Point(at.x + d[0] * x, at.y + d[1] * x), said, size, color, d, self.sx, self.tc * size, pins)
            x += (face.length(what, 1) * self.sx + len(what) * self.tc) * size

    def like(self, word: dict) -> bool:
        """Převezme zúžení a proložení od slova na straně (musí jít o totéž slovo). False = písmo má jiné šířky, slovo je tedy z jiného."""
        size, nat, wide = word["style"]["size"], self.each(), word["wide"]
        if len(nat) != len(word["chars"]):
            return False
        at = self._stands(word)
        scale = sorted(w / size / n for w, n in zip(wide, nat) if n > 0) if wide else sorted((b - a) / n for a, b, n in zip(at, at[1:], nat) if n > 0)
        usual = scale[len(scale) // 2] if scale else 0.0
        if not 0.4 < usual < 2.5 or sum(abs(k / usual - 1) < 0.03 for k in scale) < 0.7 * len(scale):
            return False
        self.sx = usual if abs(usual - 1) > 0.005 else 1.0
        more = sorted(b - a - self.sx * n for a, b, n in zip(at, at[1:], nat))
        extra = more[len(more) // 2] if more else 0.0
        self.tc = extra if abs(extra) > 0.003 and sum(abs(m - extra) < 0.03 for m in more) >= 0.7 * len(more) else 0.0
        return True

    def pin(self, word: dict) -> None:
        """Posadí znaky přesně tam, kde ve slově stojí, když to ze šířek neplyne (podřezávání dvojic, zarovnání do bloku, háček kreslený
        zvlášť): slovo, které se jen posouvá, musí vypadat stejně."""
        x, at = 0.0, self._stands(word)
        for a, n in zip(at, self.each()):
            if abs(a - x) > 0.01:
                self.pins, self.total, self.tc = at, (word["x1"] - word["x0"]) / word["style"]["size"], 0.0
                return
            x += self.sx * n + self.tc

    @staticmethod
    def _stands(word: dict) -> list[float]:
        """Kde na řádku stojí znaky slova, vůči prvnímu a při velikosti 1."""
        at = [p for _c, p in word["chars"]]
        return [abs(p - at[0]) / word["style"]["size"] for p in at]


def _joined(pairs: list) -> Run:
    """[(písmo, kód)] → kousky po sobě jdoucích kódů jednoho písma."""
    parts: list = []
    for face, code in pairs:
        if parts and parts[-1][0] is face:
            parts[-1][1].append(code)
        else:
            parts.append((face, [code]))
    return Run(parts)


def _gap(page, at, size: float, d) -> None:
    """Mezera za slovem, jehož písmo mezeru nemá: běžným písmem, které se do souboru nevkládá. Je úzká, aby se vešla i do zúženého textu.
    Bez ní by se dvě slova blízko sebe zkopírovala a hledala jako jedno (D-132)."""
    key = "PbGap"
    if not any(f[4] == key for f in page.parent.get_page_fonts(page.number)):
        x = page.parent.get_new_xref()
        page.parent.update_object(x, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
        _font_resource(page, key, x)
    paper.add_content(page, f"q BT /{key} {size:.4f} Tf {paper.text_at(page, at, d, 0.3)} ( ) Tj ET Q")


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

    def __init__(self, page):
        self.page = page
        self.known: dict[str, list[CodeFace]] = {}
        self.free: dict[str, FreeFace] = {}
        self.glyphs: dict[tuple, list] = {}
        self.read: dict[str, dict[int, str]] = {}                  # písmo → {číslo obrysu, který strana ukazuje: písmeno}
        for sp in page.get_texttrace():
            read = self.read.setdefault(plain_name(sp["font"]), {})
            drawn: list[tuple] = []                                # (x, y, písmena, číslo obrysu); -1 = další písmeno téhož obrysu
            for ucs, gid, (x, y), _box in sp["chars"]:
                char = LIGATURES.get(chr(ucs), chr(ucs))
                if gid < 0 and drawn:
                    char, gid = drawn[-1][2] + char, drawn.pop()[3]
                drawn.append((x, y, char, gid))
            for x, y, char, gid in drawn:
                if char != "\ufffd":
                    read.setdefault(gid, char)
                self.glyphs.setdefault((int(x), int(y)), []).append((x, y, char, gid))
        self.called: dict[int, str] = {}                           # číslo písma v souboru → jméno, kterým ho hlásí text strany
        for x in dict.fromkeys(f[0] for f in page.parent.get_page_fonts(page.number, full=True)):
            with loaded(page.parent, x, page) as font:            # bývá zkrácené a u nevloženého písma patří náhradnímu
                self.called[x] = plain_name(mu.ll_fz_font_name(font.font)) if font else ""

    def own(self, font: str) -> list[CodeFace]:
        name = plain_name(font)
        if name not in self.known:
            faces = self.known[name] = []
            same = [x for x, called in self.called.items() if called == name]
            if any(self.page.parent.xref_get_key(x, "Subtype")[1] == "/Type3" for x in same):
                same = []                                          # kreslené písmo čísluje obrysy po svém a vložené by podle něj psalo jiná písmena
            for x in same:
                try:
                    face = CodeFace(self.page.parent, x)
                    face.learn(self.read.get(name, {}))
                except Exception:                                  # nečitelné písmo: píše se podobným
                    continue
                faces.append(face)
            bare = [f for f in faces if f.bytes == 2 and not f.uni]
            if any(f.in_unicode() for f in bare):                  # výřez jen s pár písmeny to sám neukáže, soused ano
                for f in bare:
                    f.codes = {chr(c): c for c, wide in f.widths.items() if c >= 32 and wide > 0}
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
        faces, model = self.own(near["style"]["font"]), self._same(near)
        if model:                                                  # víc výřezů pod jedním jménem: přednost má ten, kterým je psaný soused
            faces = sorted(faces, key=lambda f: f is not model.parts[0][0])
        letters = self._letters(faces, text, plain_name(near["style"]["font"]))
        pairs = [next(((f, code) for f in faces if (code := f.code(c)) is not None), None) for c in letters]
        if all(pairs):
            run = _joined(pairs)
            if model:
                run.sx, run.tc = model.sx, model.tc
            return run, ""
        return self._similar(near, text)

    def _letters(self, faces: list[CodeFace], text: str, name: str) -> list[str]:
        """Text po znacích písma: kde dokument místo dvou nebo tří písmen kreslí slitek (ﬁ), použije se i v novém slově."""
        out, k, used = [], 0, {c for c in self.read.get(name, {}).values() if len(c) > 1}
        while k < len(text):
            n = next((n for n in (3, 2) if (t := text[k:k + n]) in used and any(f.code(t) is not None for f in faces)), 1)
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

    def _glyph(self, char: str, at) -> tuple[int, str]:
        """(číslo obrysu, kterým je písmeno v bodě at na straně nakreslené, nebo 0; které písmeno to je podle písma). Není-li tam to, co hlásí
        text strany, bere se nejbližší: rozdělovník na konci řádku nebo nedělitelný spojovník hlásí text strany jinak než písmo."""
        near = [(abs(g[0] - at.x) + abs(g[1] - at.y), g) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                for g in self.glyphs.get((int(at.x) + dx, int(at.y) + dy), ())]
        best = min((x for x in near if x[0] < 0.5), key=lambda x: (x[1][2] != char, x[0]), default=None)
        return (best[1][3], best[1][2]) if best else (0, char)

    def again(self, word: dict) -> tuple[Run, str]:
        """(slovo, které se jen posune, jméno podobného písma nebo ""). Písmem dokumentu jen tehdy, když bude vypadat stejně."""
        run = self._same(word)
        if run:
            run.pin(word)
            return run, ""
        if any(unicodedata.category(c[:1]) in ("Cc", "Co", "Cn") or "\ufffd" in (c, self._glyph(c, at)[1]) for c, at in word["chars"]):
            raise ValueError("Řádek nejde bezpečně přepsat: text za opravou má v dokumentu poškozenou tabulku písmen a po posunutí by "
                             "vypadal jinak. Nic se nezměnilo. Pomůže Začernit oblast a Psací stroj.")
        return self._similar(word, word["text"])

    def _same(self, word: dict) -> Run | None:
        """Slovo týmiž kódy, jakými na straně je. None = nejde to nebo by mělo jinou šířku."""
        faces = self.own(word["style"]["font"])
        for k in range(len(faces)):
            pairs = [self._code(faces[k:] + faces[:k], char, at) for char, at in word["chars"]]
            if all(pairs) and (run := _joined(pairs)).like(word):
                return run
        return None

    def _code(self, faces: list[CodeFace], char: str, at) -> tuple | None:
        """(písmo, kód) znaku nakresleného v bodě at; přednost má první písmo."""
        gid, shown = self._glyph(char, at)
        for f in faces if gid else ():
            if (code := f.drew(char, shown, gid)) is not None:
                return f, code
        return None
