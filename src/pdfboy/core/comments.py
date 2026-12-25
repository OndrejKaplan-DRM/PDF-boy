"""Hotové poznámky: odškrtnout, že je komentář vyřízený, a přepsat, co v něm stojí (D-101).

Odškrtnutí se zapisuje tak, jak ho zná norma PDF i Acrobat: ke komentáři přibude skrytá odpověď se stavem (StateModel Review, State
Completed). Kolega v Acrobatu tedy uvidí „Dokončeno“, a co odškrtl on, ukáže i tenhle program."""
from __future__ import annotations

import re

import pymupdf

from . import catalog, look, paper, snap

DONE = {"Review": "Completed", "Marked": "Marked"}                  # druh stavu → hodnota, která znamená hotovo
WORDS = {"Accepted": "přijato", "Rejected": "zamítnuto", "Cancelled": "zrušeno"}
NAME = "pdfboy-stav"                                                # podle jména se pozná stav zapsaný odsud
FIXED = ("Stamp", "Redact", "FileAttachment", "Sound", "Movie", "Screen", "3D", "RichMedia")      # nemají text, který by šlo přepsat


def _key(doc, xref: int, key: str) -> str:
    kind, val = doc.xref_get_key(xref, key)
    return "" if kind == "null" else val


def _num(val: str) -> int:
    return int(val.split()[0]) if val.endswith(" R") else 0


def is_state(a) -> bool:
    """Skrytá odpověď, která nenese text, jen stav komentáře („Dokončeno“)."""
    doc = a.parent.parent
    return a.type[0] == pymupdf.PDF_ANNOT_TEXT and bool(_key(doc, a.xref, "StateModel"))


def shown(page) -> list:
    """Poznámky strany bez odkazů, polí formuláře, okének a skrytých odpovědí, které nesou jen stav."""
    return [a for a in page.annots() if not is_state(a)]


def replies(page) -> dict[int, int]:
    """{odpověď nebo stav: poznámka, ke které patří}, u odpovědi na odpověď ta první. Seskupené značky (RT Group) odpovědi nejsou."""
    doc = page.parent
    up = {a.xref: _num(_key(doc, a.xref, "IRT")) for a in page.annots() if _key(doc, a.xref, "RT") != "/Group"}
    out = {}
    for x, root in up.items():
        for _ in range(len(up)):                                    # řetěz může být v poškozeném souboru i v kruhu
            if not up.get(root):
                break
            root = up[root]
        if root and root != x:
            out[x] = root
    return out


def answers(page) -> dict[int, int]:
    """{odpověď, stav nebo člen skupiny: poznámka, na kterou vede} přesně tak, jak je to v souboru."""
    up = {a.xref: _num(_key(page.parent, a.xref, "IRT")) for a in page.annots()}
    return {x: to for x, to in up.items() if to}


def thread(up: dict[int, int], roots: list[int]) -> list[int]:
    """Poznámky a všechno, co na ně odpovídá, i odpovědi na odpovědi, poslední první. Kdyby jediná zbyla, držela by v souboru
    i smazaný text. Mazat se musí podle čísla: MuPDF smaže s poznámkou i přímé odpovědi a na smazané by další mazání spadlo."""
    out = list(roots)
    for x in out:                                                  # seznam přitom roste
        out += [y for y, to in up.items() if to == x and y not in out]
    return out[::-1]


def states(page) -> dict[int, dict[str, tuple[str, int]]]:
    """{poznámka: {druh stavu: (poslední stav, objekt, který ho nese)}}"""
    doc, roots, out = page.parent, replies(page), {}
    found = [(_key(doc, a.xref, "M"), n, a.xref) for n, a in enumerate(page.annots()) if is_state(a) and a.xref in roots]
    for _when, _n, x in sorted(found):
        out.setdefault(roots[x], {})[_key(doc, x, "StateModel")] = (_key(doc, x, "State"), x)
    return out


def done(states_: dict[str, tuple[str, int]]) -> bool:
    return any(DONE.get(model) == state for model, (state, _x) in states_.items())


def verdict(states_: dict[str, tuple[str, int]]) -> str:
    """Co s komentářem udělal kolega v Acrobatu („zamítnuto“); hotovo a žádný stav se slovem nepíše."""
    return WORDS.get(states_.get("Review", ("", 0))[0], "")


def talk(page) -> list[tuple[pymupdf.Rect, str]]:
    """Co komentáře na straně říkají, i s odpověďmi, pro bublinu pod myší: [(místo, text)]. Text psaný na stránku je vidět i bez ní."""
    up, said = replies(page), {}
    notes = [a for a in shown(page) if a.info.get("content")]
    for a in notes:
        who, text = a.info.get("title"), a.info["content"].replace("\r", "\n")
        said.setdefault(up.get(a.xref, a.xref), []).append(("↳ " if a.xref in up else "") + (f"{who}: " if who else "") + text)
    return [(pymupdf.Rect(a.rect), "\n".join(said[a.xref])) for a in notes if a.xref in said and a.type[0] != pymupdf.PDF_ANNOT_FREE_TEXT]


def set_done(vdoc, row: int, xref: int, on: bool = True) -> bool:
    with snap.edit(vdoc, "Označení za hotové" if on else "Zrušení hotového", [row], content=False) as ed:
        for page in ed.pages():
            root, now = next((a for a in shown(page) if a.xref == xref), None), states(page).get(xref, {})
            if root is None or done(now) == on:
                return False
            if on:
                _say(page, xref, now, "Review", "Completed")
                continue
            for model, off in (("Review", "None"), ("Marked", "Unmarked")):
                if now.get(model, ("", 0))[0] == DONE[model]:
                    _say(page, xref, now, model, off)
    return ed.result is not None


def _say(page, xref: int, now: dict, model: str, word: str) -> None:
    """Zapíše poznámce stav. Vlastní poslední stav se přepíše, cizí zůstane a nový se přidá za něj, jako v Acrobatu."""
    doc, by = page.parent, now.get(model, ("", 0))[1]
    if not by or not _key(doc, by, "NM").startswith(NAME):
        by = page.add_text_annot((0, 0), word).xref
        for key, val in (("NM", f"({NAME}-{by})"), ("IRT", f"{xref} 0 R"), ("StateModel", f"({model})"), ("F", "30"),      # 30 = skrytá
                         ("Rect", _key(doc, xref, "Rect"))):
            doc.xref_set_key(by, key, val)
    for key, val in (("State", word), ("Contents", word), ("M", pymupdf.get_pdf_now())):
        doc.xref_set_key(by, key, f"({val})")


# ---------- přepsání textu ----------
def rewrite(vdoc, row: int, xref: int, text: str) -> bool:
    """Přepíše text poznámky; u textu psaného na stránku i to, co je na ní vidět."""
    with snap.edit(vdoc, "Přepsání poznámky", [row], content=False) as ed:
        for page in ed.pages():
            a, doc = next((a for a in shown(page) if a.xref == xref), None), page.parent
            if a is None or a.type[1] in FIXED or (a.info.get("content") or "").replace("\r", "\n") == text:
                return False
            if a.type[0] == pymupdf.PDF_ANNOT_FREE_TEXT:
                _retype(vdoc, row, page, a, text)
            catalog.unset(doc, xref, "RC", "DS")                     # naformátovaná kopie textu: Acrobat by dál ukazoval tu starou
            doc.xref_set_key(xref, "Contents", pymupdf.get_pdf_str(text))         # přes set_info by MuPDF poznámku i překreslilo po svém
            doc.xref_set_key(xref, "M", f"({pymupdf.get_pdf_now()})")
    return ed.result is not None


def _floats(val: str) -> list[float]:
    return [float(v) for v in re.findall(r"-?\d*\.?\d+", val)]


def _colour(nums: list[float]) -> tuple:
    if len(nums) == 4:
        c, m, y, k = nums
        return tuple((1 - v) * (1 - k) for v in (c, m, y))
    return tuple(nums) if len(nums) == 3 else (nums[0],) * 3 if nums else (0, 0, 0)


def _retype(vdoc, row: int, page, a, text: str) -> None:
    """Text psaný na stránku: zůstane na svém místě, stejně velký a barevný. Rámeček a podklad z jiného programu drží šířku."""
    doc, view, turn = page.parent, vdoc.to_view(row), vdoc.turn(row)
    if _key(doc, a.xref, "IT") == "/FreeTextCallout":
        raise ValueError("Popisek s odkazovou čárou přepsat neumím. Smaž ho a napiš znovu.")
    style = _key(doc, a.xref, "DA")                                  # např. „0 0 1 rg /Helv 12 Tf“
    face = re.search(r"/(\S+)\s+(\d*\.?\d+)\s+Tf\b", style)
    name, size = look.base_font(face[1] if face else "Helv"), float(face[2] if face else 0) or 11.0
    ink = [m[1] for m in re.finditer(r"((?:\d*\.?\d+\s+){1,4})(?:rg|g|k)\b", style)]
    color, align = _colour(_floats(ink[-1])) if ink else (0, 0, 0), int(_key(doc, a.xref, "Q") or 0)
    back, width = _floats(_key(doc, a.xref, "C")), next(iter(_floats(_key(doc, a.xref, "BS/W"))), 0.0)
    box, (pw, ph) = (a.rect * view).normalize(), vdoc.page_size(row)
    lines = text.split("\n")
    if back or width or align:
        lines = look.wrap(text, size, box.width - 4 - 2 * width, name)
        w, h = box.width, max(box.height, look.box_for(lines, size, name)[1] + 2 * width)
    else:
        if box.x0 + look.box_for(lines, size, name)[0] > pw - 2:     # jako při psaní: u pravého okraje se zalomí
            lines = look.wrap(text, size, max(pw - 2 - box.x0, min(160.0, pw - 8)) - 4, name)
        w, h = look.box_for(lines, size, name)
    x, y = max(2.0, min(box.x0, pw - 2 - w)), max(2.0, min(box.y0, ph - 2 - h))
    cv = look.Canvas(doc, w, h)
    if back or width:
        edge = width / 2
        cv.rect((edge, edge, w - edge, h - edge), fill=_colour(back) if back else None, stroke=color if width else None, line=width)
    look.paragraph(cv, lines, size, color, name, pad=2 + width, align=align)
    look.set_look(doc, a.xref, cv.form(turn))
    r = ((pymupdf.Rect(x, y, x + w, y + h) * ~view).normalize() * paper.to_pdf(page)).normalize()
    doc.xref_set_key(a.xref, "Rect", f"[{r.x0:.3f} {r.y0:.3f} {r.x1:.3f} {r.y1:.3f}]")
    catalog.unset(doc, a.xref, "RD")
