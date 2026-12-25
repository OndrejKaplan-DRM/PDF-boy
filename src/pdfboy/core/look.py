"""Vlastní vzhled psaného textu a vyplněných polí: text s vloženým písmem, stejný ve všech prohlížečích.

MuPDF umí poznámky a pole nakreslit samo, jenže u písmen mimo západní znakovou sadu (ě, č, ř, ť, ď, ň, ů) text posune
nebo usekne a jiné programy pak ukážou totéž. Proto se vzhled skládá tady: písmo s celou češtinou (Nimbus Sans, metricky
Helvetica) se vloží do souboru jednou a vzhled na ně jen odkazuje (D-070)."""
from __future__ import annotations

import functools
from contextlib import contextmanager

import pymupdf


mu = pymupdf.mupdf
FALLBACK = "zalozni"                                    # Droid Sans Fallback: ostatní abecedy a značky
LINE = 1.25                                             # řádkování vůči velikosti písma
FLAGS = mu.pdf_new_name("F")                            # příznaky poznámky (skrytá, tiskne se…)
# otočení obsahu proti směru hodin o `turn` stupňů, aby na otočené straně stál rovně
TURN = {0: "1 0 0 1 0 0", 90: "0 1 -1 0 0 0", 180: "-1 0 0 -1 0 0", 270: "0 -1 1 0 0 0"}


@functools.lru_cache(maxsize=16)
def font(name: str) -> pymupdf.Font:
    return pymupdf.Font(ordering=0) if name == FALLBACK else pymupdf.Font(name)


def font_xref(doc, name: str) -> int:
    """Číslo objektu písma v dokumentu; vloží se při prvním použití."""
    have = doc.__dict__.setdefault("_pdfboy_fonts", {})
    if name not in have:
        obj = mu.pdf_add_cid_font(pymupdf._as_pdf_document(doc), font(name).this)
        have[name] = mu.pdf_to_num(obj)
    return have[name]


def base_font(name: str) -> str:
    """Písmo z formuláře nebo z poznámky (Helv, TiRo, CourierNewPS-BoldMT…) → nejbližší z písem s češtinou."""
    n = name.lower()
    bold = "bold" in n or n in ("hebo", "tibo", "cobo") or n.endswith(("bd", "-b"))
    if "cour" in n or n.startswith("co") or "mono" in n:
        return "cobo" if bold else "cour"
    if "tim" in n or n.startswith("ti") or ("serif" in n and "sans" not in n) or "roman" in n:
        return "tibo" if bold else "tiro"
    return "hebo" if bold else "helv"


def _runs(text: str, name: str) -> list[tuple[str, str]]:
    """Text rozdělený podle písma, které znak má: [(písmo, kus)]."""
    main, out = font(name), []
    for ch in text:
        use = name if main.has_glyph(ord(ch)) or ch == " " or not font(FALLBACK).has_glyph(ord(ch)) else FALLBACK
        if out and out[-1][0] == use:
            out[-1][1].append(ch)
        else:
            out.append((use, [ch]))
    return [(f, "".join(cs)) for f, cs in out]


def width(text: str, size: float, name: str = "helv") -> float:
    """Šířka řádku v bodech i s českými písmeny (pymupdf.get_text_length je u „helv“ neumí)."""
    return sum(font(f).text_length(part, size) for f, part in _runs(text, name))


def wrap(text: str, size: float, room: float, name: str = "helv") -> list[str]:
    """Zalomí text do šířky; slovo delší než řádek rozdělí po znacích."""
    out: list[str] = []
    for para in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = ""
        for word in para.split(" "):
            probe = f"{line} {word}" if line else word
            if width(probe, size, name) <= room:
                line = probe
                continue
            if line:
                out.append(line)
            while width(word, size, name) > room and len(word) > 1:
                k = len(word) - 1
                while k > 1 and width(word[:k], size, name) > room:
                    k -= 1
                out.append(word[:k])
                word = word[k:]
            line = word
        out.append(line)
    return out


def rgb(color) -> str:
    c = tuple(color or (0, 0, 0))
    return {1: "{} g", 3: "{} {} {} rg", 4: "{} {} {} {} k"}[len(c)].format(*(f"{v:.4g}" for v in c))


class Canvas:
    """Skládá obsah vzhledu; souřadnice mají počátek vlevo dole, jako v PDF."""

    def __init__(self, doc, w: float, h: float):
        self.doc, self.w, self.h = doc, w, h
        self.ops: list[str] = []
        self.fonts: dict[str, int] = {}
        self.extra = ""                                 # další zdroje (průhlednost, obrázek)

    def text(self, x: float, y: float, s: str, size: float, color=(0, 0, 0), name: str = "helv") -> None:
        """Řádek textu s účařím ve výšce y."""
        parts = []
        for f, part in _runs(s, name):
            key = f"F{f}"
            self.fonts[key] = font_xref(self.doc, f)
            fnt = font(f)
            codes = "".join(f"{fnt.has_glyph(ord(c)) or fnt.has_glyph(ord('?')):04X}" for c in part)
            parts.append(f"/{key} {size:.4g} Tf <{codes}> Tj")
        self.ops.append(f"BT {rgb(color)} {x:.3f} {y:.3f} Td " + " ".join(parts) + " ET")

    def rect(self, box, fill=None, stroke=None, line: float = 0) -> None:
        x0, y0, x1, y1 = box
        paint = "B" if fill and stroke and line else "f" if fill else "S" if stroke and line else ""
        if not paint:
            return
        pen = f"{rgb(stroke).replace('rg', 'RG').replace(' g', ' G').replace(' k', ' K')} {line:.3g} w " if stroke and line else ""
        self.ops.append(f"q {rgb(fill) + ' ' if fill else ''}{pen}{x0:.3f} {y0:.3f} {x1 - x0:.3f} {y1 - y0:.3f} re {paint} Q")

    def picture(self, xref: int, box=None, clear: bool = False) -> None:
        """Obrázek (číslo objektu) přes celou plochu nebo do obdélníku (x0, y0, x1, y1); clear = bílá je průhledná (násobení)."""
        x0, y0, x1, y1 = box or (0, 0, self.w, self.h)
        self.extra += f"/XObject<</Im {xref} 0 R>>" + ("/ExtGState<</Mul<</Type/ExtGState/BM/Multiply/AIS false>>>>" if clear else "")
        self.ops.append(f"q {'/Mul gs ' if clear else ''}{x1 - x0:.3f} 0 0 {y1 - y0:.3f} {x0:.3f} {y0:.3f} cm /Im Do Q")

    def form(self, turn: int = 0, group: bool = False) -> int:
        """Hotový vzhled jako objekt dokumentu (Form XObject); `turn` ho otočí, aby na otočené straně stál rovně."""
        fonts = "".join(f"/{k} {x} 0 R" for k, x in self.fonts.items())
        res = f"<</Font<<{fonts}>>{self.extra}>>" if fonts else f"<<{self.extra}>>"
        x = self.doc.get_new_xref()
        self.doc.update_object(x, f"<</Type/XObject/Subtype/Form/FormType 1/BBox[0 0 {self.w:.3f} {self.h:.3f}]"
                                  f"/Matrix[{TURN[turn % 360]}]/Resources{res}{'/Group<</S/Transparency>>' if group else ''}>>")
        self.doc.update_stream(x, "\n".join(self.ops).encode("latin-1"), compress=1)
        return x


def set_look(doc, annot_xref: int, form_xref: int) -> None:
    doc.xref_set_key(annot_xref, "AP", f"<</N {form_xref} 0 R>>")


def paragraph(cv: Canvas, lines: list[str], size: float, color=(0, 0, 0), name: str = "helv", pad: float = 2,
              align: int = 0) -> None:
    """Řádky textu od horního okraje; align 0 vlevo, 1 na střed, 2 vpravo."""
    asc = font(name).ascender * size
    y = cv.h - pad - asc * 0.95
    for ln in lines:
        x = pad if align == 0 else (cv.w - width(ln, size, name)) / (2 if align == 1 else 1) - (pad if align == 2 else 0)
        if ln:
            cv.text(x, y, ln, size, color, name)
        y -= size * LINE


def box_for(lines: list[str], size: float, name: str = "helv", pad: float = 2) -> tuple[float, float]:
    """Rozměr, do kterého se řádky vejdou celé."""
    return max([width(ln, size, name) for ln in lines] + [size]) + 2 * pad, len(lines) * size * LINE + 2 * pad


# ---------- pole formuláře ----------
def _da(widget) -> tuple[str, float, tuple]:
    size = float(widget.text_fontsize or 0)
    return base_font(widget.text_font or "Helv"), size, tuple(widget.text_color or (0, 0, 0))


def needs_own(text: str) -> bool:
    """Má text písmena, na kterých vzhled od MuPDF selže (mimo Windows-1252)?"""
    try:
        text.encode("cp1252")
        return False
    except UnicodeEncodeError:
        return True


def fit_size(text: str, w: float, h: float, name: str, multi: bool) -> float:
    """Velikost písma pole s automatickou velikostí: jeden řádek podle výšky pole, víc řádků nejvýš 12."""
    if not multi:
        size = max(4.0, min(h * 0.72, 40))
        while size > 4 and width(text, size, name) > w:
            size -= 0.25
        return size
    size = 12.0
    while size > 4 and len(wrap(text, size, w, name)) * size * LINE > h:
        size -= 0.5
    return size


def text_field(doc, widget, text: str) -> int:
    """Vzhled textového pole nebo rozevíracího seznamu s hodnotou `text`; vrací číslo objektu vzhledu."""
    turn = 0
    kind, val = doc.xref_get_key(widget.xref, "MK/R")
    if kind == "int":
        turn = int(val) % 360
    r = widget.rect
    w, h = (r.height, r.width) if turn in (90, 270) else (r.width, r.height)
    cv = Canvas(doc, w, h)
    line = float(widget.border_width or 0) if widget.border_color else 0.0
    if widget.fill_color:
        cv.rect((0, 0, w, h), fill=widget.fill_color)
    if line:
        cv.rect((line / 2, line / 2, w - line / 2, h - line / 2), stroke=widget.border_color, line=line)
    name, size, color = _da(widget)
    flags = int(widget.field_flags or 0)
    text_type = widget.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT
    multi = text_type and bool(flags & pymupdf.PDF_TX_FIELD_IS_MULTILINE)
    if text_type and flags & pymupdf.PDF_TX_FIELD_IS_PASSWORD:
        text = "*" * len(text)
    pad = max(2.0, line + 1)
    size = size or fit_size(text, w - 2 * pad, h - 2 * pad, name, multi)
    kind, val = doc.xref_get_key(widget.xref, "Q")
    align = int(val) if kind == "int" else 0
    cv.ops += ["/Tx BMC", "q", f"{line:.3g} {line:.3g} {w - 2 * line:.3f} {h - 2 * line:.3f} re W n"]
    comb = int(widget.text_maxlen or 0) if text_type and flags & pymupdf.PDF_TX_FIELD_IS_COMB else 0
    mid = (h - size * (font(name).ascender - font(name).descender) * 0.88) / 2 - font(name).descender * size * 0.88
    if comb:
        cell = w / comb
        for k, ch in enumerate(text[:comb]):
            cv.text(cell * (k + 0.5) - width(ch, size, name) / 2, mid, ch, size, color, name)
    elif multi:
        paragraph(cv, wrap(text, size, w - 2 * pad, name), size, color, name, pad, align)
    else:
        one = " ".join(text.splitlines())
        free = w - width(one, size, name)
        cv.text({0: pad, 1: free / 2, 2: free - pad}.get(align, pad), mid, one, size, color, name)
    cv.ops += ["Q", "EMC"]
    return cv.form(turn)


# ---------- štítek SIGN ----------
def _to_sign(page) -> list:
    """Nepodepsaná pole pro elektronický podpis na straně."""
    if not page.parent.is_pdf:
        return []
    get, up, name = mu.ll_pdf_dict_gets, mu.ll_pdf_dict_gets_inheritable, mu.ll_pdf_to_name
    try:
        items = get(page._pdf_page().obj().m_internal, "Annots")
        notes = [mu.ll_pdf_array_get(items, k) for k in range(mu.ll_pdf_array_len(items) if items else 0)]
        return [o for o in notes if name(get(o, "Subtype")) == "Widget" and name(up(o, "FT")) == "Sig" and not up(o, "V")]
    except mu.FzErrorBase:                                         # rozbitá poznámka: o ní se dozví ten, kdo s ní pracuje
        return []


@contextmanager
def plain(page):
    """Strana bez oranžového štítku „SIGN“, který MuPDF kreslí u nepodepsaného pole pro podpis. V dokumentu není a jiné
    programy ho neukazují, ale vytiskl by se i na úřední formulář. Po dobu kreslení je pole skryté, pak se vrátí jeho stav."""
    held = [(o, mu.ll_pdf_to_int(f) if (f := mu.ll_pdf_dict_gets(o, "F")) else None) for o in _to_sign(page)]
    for o, _flags in held:
        mu.ll_pdf_dict_put_int(o, FLAGS.m_internal, pymupdf.PDF_ANNOT_IS_HIDDEN)
    try:
        yield page
    finally:
        for o, flags in held:
            if flags is None:
                mu.ll_pdf_dict_dels(o, "F")
            else:
                mu.ll_pdf_dict_put_int(o, FLAGS.m_internal, flags)


def _mend() -> None:
    """Štítek nepatří ani do textu strany: přidal by se k tomu, co se hledá, kopíruje a převádí, a protože ho MuPDF po první úpravě
    strany přestane kreslit, oprava textu to brala jako zmizelé písmo a odmítla se (D-133)."""
    read = pymupdf.Page.get_textpage

    @functools.wraps(read)
    def get_textpage(self, *args, **kw):
        with plain(self):
            return read(self, *args, **kw)
    pymupdf.Page.get_textpage = get_textpage


_mend()
