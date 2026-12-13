"""Převod do Wordu a Excelu: model dokumentu (odstavce, tabulky, obrázky – nic na pevné pozici), čištění znaků
a čtení čísel. Bez Qt, bez závislostí. Proč struktura místo vzhledu: docs/ZADANI.md (2026-12-08 19:58), D-041."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


CONFIRMED, FIXED = "potvrzeno", "opraveno"      # co s nejistým místem udělal člověk při kontrole (Run.state, Cell.state)


@dataclass
class Run:
    text: str
    unsure: bool = False         # nejisté čtení (OCR) nebo nesedící součet → ve Wordu žlutě
    bold: bool = False
    state: str = ""              # "" | potvrzeno | opraveno: místo bylo nejisté a člověk ho při kontrole potvrdil / opravil
    alt: str = ""                # jiné čtení téhož místa (druhý motor, druhé čtení), když se lišilo
    why: str = ""                # proč je ke kontrole (lidsky)
    box: tuple | None = None     # (x0, y0, x1, y1) místa v bodech původní stránky – výřez obrazu při kontrole
    orig: str = ""               # co program přečetl, než to člověk opravil

    @property
    def marked(self) -> bool:
        return self.unsure or bool(self.state)


@dataclass
class Para:
    runs: list
    kind: str = "p"              # p | h1 | h2 | li | caption
    align: str = "left"          # left | center | right
    box: tuple | None = None     # (x0, y0, x1, y1) v bodech původní stránky – rámeček v okně převodu

    @property
    def text(self) -> str:
        return "".join(r.text for r in self.runs)


@dataclass
class Cell:
    text: str
    unsure: bool = False
    bold: bool = False
    state: str = ""              # jako Run
    alt: str = ""
    why: str = ""
    box: tuple | None = None
    orig: str = ""

    @property
    def marked(self) -> bool:
        return self.unsure or bool(self.state)


@dataclass
class Table:
    rows: list                   # [[Cell]] – všechny řádky stejně dlouhé
    ruled: bool = True
    notes: list = field(default_factory=list)
    group: str = ""              # oddíly jednoho formuláře (výplatní páska): v Excelu pod sebou na jednom listu
    box: tuple | None = None

    @property
    def ncols(self) -> int:
        return max((len(r) for r in self.rows), default=0)


@dataclass
class Picture:
    png: bytes
    width_pt: float
    height_pt: float
    alt: str = ""
    box: tuple | None = None


@dataclass
class Page:
    blocks: list = field(default_factory=list)
    source: str = "ocr"          # ocr | text (PDF s vlastním textem)
    warnings: list = field(default_factory=list)
    size: tuple = (0.0, 0.0)     # rozměr původní stránky v bodech


@dataclass
class Doc:
    pages: list = field(default_factory=list)
    title: str = ""

    def tables(self) -> list:
        return [b for p in self.pages for b in p.blocks if isinstance(b, Table)]

    def warnings(self) -> list:
        return [f"str. {i + 1}: {w}" for i, p in enumerate(self.pages) for w in p.warnings]


# ---------- JSON (proces převodu → okno) ----------
def _piece(x) -> list:
    """Běh textu nebo buňka → [text, nejisté, tučně] a jen u označených míst čtvrtý prvek s údaji pro kontrolu."""
    extra = {k: v for k, v in (("s", x.state), ("a", x.alt), ("w", x.why), ("b", list(x.box) if x.box else None), ("o", x.orig)) if v}
    return [x.text, x.unsure, x.bold] + ([extra] if extra else [])


def _unpiece(cls, item):
    text, unsure, bold = item[0], bool(item[1]), bool(item[2])
    e = item[3] if len(item) > 3 and isinstance(item[3], dict) else {}
    return cls(text, unsure, bold, str(e.get("s") or ""), str(e.get("a") or ""), str(e.get("w") or ""),
               tuple(e["b"]) if e.get("b") else None, str(e.get("o") or ""))


def to_dict(doc: Doc) -> dict:
    import base64

    def block(b) -> dict:
        if isinstance(b, Para):
            return {"t": "p", "kind": b.kind, "align": b.align, "box": b.box, "runs": [_piece(r) for r in b.runs]}
        if isinstance(b, Table):
            return {"t": "table", "ruled": b.ruled, "notes": b.notes, "group": b.group, "box": b.box,
                    "rows": [[_piece(c) for c in r] for r in b.rows]}
        return {"t": "pic", "png": base64.b64encode(b.png).decode("ascii"), "w": b.width_pt, "h": b.height_pt, "alt": b.alt, "box": b.box}
    return {"schema": 1, "title": doc.title,
            "pages": [{"source": p.source, "warnings": p.warnings, "size": list(p.size), "blocks": [block(b) for b in p.blocks]}
                      for p in doc.pages]}


def from_dict(d: dict) -> Doc:
    import base64

    def box(v):
        return tuple(v) if v else None

    def block(b):
        if b["t"] == "p":
            return Para([_unpiece(Run, r) for r in b["runs"]], b.get("kind", "p"), b.get("align", "left"), box(b.get("box")))
        if b["t"] == "table":
            return Table([[_unpiece(Cell, c) for c in r] for r in b["rows"]], b.get("ruled", True), list(b.get("notes", [])),
                         b.get("group", ""), box(b.get("box")))
        return Picture(base64.b64decode(b["png"]), b["w"], b["h"], b.get("alt", ""), box(b.get("box")))
    return Doc([Page([block(b) for b in p["blocks"]], p.get("source", "ocr"), list(p.get("warnings", [])),
                     tuple(p.get("size") or (0.0, 0.0))) for p in d.get("pages", [])], d.get("title", ""))


# ---------- znaky ----------
LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f￾￿\ud800-\udfff]")
_PUA = re.compile(r"[-]")
_SPACES = re.compile(r"[  -   　]")
_ZERO = re.compile(r"[​-‍⁠﻿­]")


def clean(s: str) -> str:
    """Text, se kterým si Word i Excel poradí: NFC (háčky jako jeden znak), bez řídicích znaků a znaků soukromé
    oblasti písem (neplatné v XML nebo nečitelné jinde), bez měkkých a nulových mezer, rozepsané ligatury
    („ﬁ“ → „fi“), všechny druhy mezer → obyčejná mezera (nezlomitelnou v číslech přidá až zápis)."""
    s = unicodedata.normalize("NFC", s)
    for a, b in LIGATURES.items():
        s = s.replace(a, b)
    s = _ZERO.sub("", _PUA.sub("", _CTRL.sub("", s)))
    return re.sub(r" {2,}", " ", _SPACES.sub(" ", s))


# ---------- čísla ----------
_NUM = re.compile(r"^[+\-−]?(?:\d{1,3}(?:[  ]\d{3})+|\d+)(?:[,.]\d+)?$")
# Text, ne číslo: nula na začátku, účet, rodné číslo, PSČ („405 02“ jen s mezerou: bez ní je to častěji částka, které OCR
# spolklo úzkou mezeru tisíců – „14049“ na výplatní pásce), telefon, měsíc a rok („10.2024“, „5.2025“).
_KEEP_TEXT = re.compile(r"^(0\d+|\d{5,}/\d{4}|\d{6}/\d{3,4}|\d{3} \d{2}|\+?\d{3} ?\d{3} ?\d{3} ?\d{3}|\d{1,2}\.(19|20)\d{2})$")
DATE = re.compile(r"^(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})$")
CURRENCY = re.compile(r"\s*(Kč|CZK|EUR|€|\$|USD|%)$")


def number(s: str) -> float | None:
    """„1 275,50“ → 1275.5; „26 985 Kč“ → 26985; „−4“ → −4. Hodnoty, které Excel nemá brát jako číslo (nuly na
    začátku, účty, rodná čísla, PSČ, telefony, „Z0001“), vrací None."""
    t = clean(s).strip()
    t = CURRENCY.sub("", t).strip()
    if not t or _KEEP_TEXT.match(t) or not _NUM.match(t):
        return None
    t = t.replace(" ", "").replace(" ", "").replace("−", "-")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") == 1 and len(t.split(".")[1]) == 3 and len(t.split(".")[0].lstrip("+-")) <= 3:
        t = t.replace(".", "")                                     # „13.956“: tečka jako oddělovač tisíců
    try:
        return float(t)
    except ValueError:
        return None


def decimals(s: str) -> int:
    t = CURRENCY.sub("", clean(s).strip())
    m = re.search(r"[,.](\d+)$", t)
    return len(m.group(1)) if m and number(s) is not None and not re.search(r"\d{1,3}\.\d{3}$", t) else 0
