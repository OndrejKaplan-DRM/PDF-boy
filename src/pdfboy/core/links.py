"""Odkazy na stranách: kam vedou, jak přežijí skládání dokumentu a jak se přidají, změní a odeberou (D-106).

MuPDF při skládání stran zahodí odkazy na místa ve starém slovníku jmen (Ghostscript) a PyMuPDF při vkládání stran nepřenese
odkazy na žádná pojmenovaná místa (LaTeX, InDesign) ani na strany mimo vkládaný kus. Cíl se proto čte přímo z objektů a do
složeného dokumentu se zapíše strana, na kterou odkaz vede. Odkaz na stranu, která v dokumentu není, zmizí; na vyměněnou
stranu vede dál.

Odkaz na stranu z jiného zdroje (sloučený dokument, zdvojené a zkopírované strany) nejde uvnitř zdroje zapsat jako obyčejný
cíl. Drží ho soukromý klíč PIN: značka dokumentu, zdroj, strana a místo na ní. Do uloženého souboru se nedostane."""
from __future__ import annotations

import re
from typing import NamedTuple
from urllib.parse import quote, urlsplit, urlunsplit

import pymupdf

from . import outline, paper, snap
from .source import COPY

mu = pymupdf.mupdf
PIN = "PdfBoyCil"
LOOKS = ("Rect", "QuadPoints", "Border", "BS", "C", "F", "H", "Contents", "NM", "M")       # co se z odkazu kopíruje kromě cíle
ACTS = {"URI": ("IsMap",), "GoToR": ("F", "D", "NewWindow"), "Launch": ("F", "NewWindow"), "Named": ("N",)}
GOALS = ("A", "AA", "PA", "Dest", PIN)                             # kde všude může být, kam odkaz vede


class Aim(NamedTuple):
    """Cíl odkazu uvnitř dokumentu."""
    page: tuple[int, int] | None                                   # (zdroj, strana v něm); None = nikam
    rest: list                                                     # co je v cíli za stranou (/XYZ, vlevo, nahoře, zvětšení)
    firm: bool                                                     # zapsaný tak, že skládání stran přežije


class Link(NamedTuple):
    rect: pymupdf.Rect                                             # na neotočené straně (jako poznámky)
    n: int                                                         # pořadí v seznamu poznámek strany; -1 = jen adresa v textu
    page: tuple[int, int] | None = None                            # (zdroj, strana v něm), na kterou vede
    spot: tuple[float | None, float | None] = (None, None)         # kde na ní, v zápisu PDF; None = neuvedeno
    web: str = ""
    file: str = ""                                                 # jiný soubor, jak je v odkazu zapsaný
    act: str = ""                                                  # příkaz prohlížeči (NextPage…) nebo jiná akce (JavaScript…)


# ---------- čtení ----------
def _pdf(doc):
    return pymupdf._as_pdf_document(doc)


def _root(pdf):
    return mu.pdf_dict_gets(mu.pdf_trailer(pdf), "Root")


def _word(o, key: str) -> str:
    return mu.pdf_to_name(mu.pdf_dict_gets(o, key))


def _items(pdf, n: int) -> list:
    """[(pořadí, odkaz)] na straně `n`."""
    notes = mu.pdf_dict_gets(mu.pdf_lookup_page_obj(pdf, n), "Annots")
    every = [(k, mu.pdf_array_get(notes, k)) for k in range(mu.pdf_array_len(notes))]
    return [(k, o) for k, o in every if _word(o, "Subtype") == "Link"]


def _named(pdf, name):
    """Místo uložené pod jménem: strom jmen (PDF 1.2), nebo starý slovník v kořeni."""
    old = mu.pdf_dict_gets(_root(pdf), "Dests")
    got = mu.pdf_dict_gets(old, mu.pdf_to_name(name) if mu.pdf_is_name(name) else mu.pdf_to_text_string(name))
    if not got.m_internal and mu.pdf_is_string(name):
        got = mu.pdf_lookup_name(pdf, mu.pdf_new_name("Dests"), name)
    return got


def _action(o):
    act = mu.pdf_dict_gets(o, "A")
    if not act.m_internal:                                         # některé programy píší jen akci při stisku nebo puštění myši
        more = mu.pdf_dict_gets(o, "AA")
        act = mu.pdf_dict_gets(more, "U")
        act = act if act.m_internal else mu.pdf_dict_gets(more, "D")
    return act


def _aim(vdoc, s: int, pdf, o) -> Aim | None:
    """Kam v dokumentu odkaz `o` ze zdroje `s` vede; None = není to odkaz na stranu (web, jiný soubor, příkaz)."""
    pin = mu.pdf_dict_gets(o, PIN)
    if mu.pdf_is_array(pin):
        mine = mu.pdf_to_text_string(mu.pdf_array_get(pin, 0)) == vdoc.uid
        page = (mu.pdf_to_int(mu.pdf_array_get(pin, 1)), mu.pdf_to_int(mu.pdf_array_get(pin, 2))) if mine else None
        return Aim(page, [mu.pdf_array_get(pin, k) for k in range(3, mu.pdf_array_len(pin))], False)
    act, to = _action(o), mu.pdf_dict_gets(o, "Dest")
    if not to.m_internal and _word(act, "S") == "GoTo":
        to = mu.pdf_dict_gets(act, "D")
    if not to.m_internal:
        return None if act.m_internal else Aim(None, [], True)
    old = mu.pdf_dict_gets(_root(pdf), "Dests").m_internal
    firm = mu.pdf_is_array(to) or mu.pdf_is_string(to) and not old
    for _ in range(4):                                             # jméno → slovník s klíčem D → pole
        if mu.pdf_is_name(to) or mu.pdf_is_string(to):
            to = _named(pdf, to)
        elif mu.pdf_is_dict(to):
            to = mu.pdf_dict_gets(to, "D")
        else:
            break
    if not mu.pdf_is_array(to):
        return Aim(None, [], True)
    where = mu.pdf_array_get(to, 0)
    try:
        n = mu.pdf_to_int(where) if mu.pdf_is_int(where) else mu.pdf_lookup_page_number(pdf, where)
    except Exception:                                              # cíl míří na objekt, který stranou není
        n = -1
    rest = [mu.pdf_resolve_indirect(mu.pdf_array_get(to, k)) for k in range(1, mu.pdf_array_len(to))]
    return Aim((s, n) if 0 <= n < mu.pdf_count_pages(pdf) else None, rest, firm)


def _spot(rest: list) -> tuple[float | None, float | None]:
    """(vlevo, nahoře) z cíle odkazu, v zápisu PDF."""
    kind = mu.pdf_to_name(rest[0]) if rest else ""
    num = [mu.pdf_to_real(v) if mu.pdf_is_number(v) else None for v in rest[1:]] + [None] * 4
    return {"XYZ": (num[0], num[1]), "FitH": (None, num[0]), "FitBH": (None, num[0]), "FitV": (num[0], None),
            "FitBV": (num[0], None), "FitR": (num[0], num[3])}.get(kind, (None, None))


def _address(pdf, act) -> str:
    """Webová adresa akce; neúplná se doplní o základ uvedený v dokumentu."""
    web = mu.pdf_to_text_string(mu.pdf_dict_gets(act, "URI")).strip()
    if web and not re.match(r"[a-zA-Z][\w+.-]*:", web):
        web = mu.pdf_to_text_string(mu.pdf_dict_getp(_root(pdf), "URI/Base")) + web
    return web


def _file(act) -> str:
    f = mu.pdf_dict_gets(act, "F")
    if mu.pdf_is_dict(f):
        f = next((v for k in ("UF", "F") if (v := mu.pdf_dict_gets(f, k)).m_internal), f)
    return mu.pdf_to_text_string(f) if mu.pdf_is_string(f) else ""


def on_page(vdoc, row: int) -> list[Link]:
    """Odkazy na straně `row` dokumentu v pořadí, v jakém jsou v souboru."""
    ref = vdoc.pages[row]
    doc = vdoc.sources[ref.src].doc
    pdf, out = _pdf(doc), []
    back = None
    for k, o in _items(pdf, ref.index):
        back = back or ~paper.to_pdf(doc[ref.index])
        r = mu.pdf_dict_get_rect(o, mu.pdf_new_name("Rect"))
        rect = (pymupdf.Rect(r.x0, r.y0, r.x1, r.y1) * back).normalize()
        aim, act = _aim(vdoc, ref.src, pdf, o), _action(o)
        if aim:
            if aim.page:
                out.append(Link(rect, k, aim.page, _spot(aim.rest)))
        elif _word(act, "S") == "URI":
            out.append(Link(rect, k, web=_address(pdf, act)))
        elif _word(act, "S") in ("GoToR", "Launch"):
            out.append(Link(rect, k, file=_file(act), act=_word(act, "S")))
        else:
            out.append(Link(rect, k, act=_word(act, "N") or _word(act, "S")))
    return out


def hidden(doc, n: int) -> list[tuple[int, str, str]]:
    """[(pořadí v seznamu poznámek, adresa nebo soubor, popis pro čtečky)] odkazů strany `n`: co v odkazu je a na straně vidět není."""
    pdf, out = _pdf(doc), []
    for k, o in _items(pdf, n):
        act = _action(o)
        out.append((k, _address(pdf, act) or _file(act), mu.pdf_to_text_string(mu.pdf_dict_gets(o, "Contents"))))
    return out


def wipe(doc, picks: dict[int, list[int]]) -> None:
    """Z hotového dokumentu odebere odkazy {strana: [pořadí]} i s jejich objekty; vede na ně také strom značek (přístupné PDF)."""
    pdf, gone = _pdf(doc), set()
    for n, order in picks.items():
        notes = mu.pdf_dict_gets(mu.pdf_lookup_page_obj(pdf, n), "Annots")
        for k in sorted(order, reverse=True):
            gone.add(mu.pdf_to_num(mu.pdf_array_get(notes, k)))    # 0 = odkaz zapsaný přímo v seznamu, bez vlastního objektu
            mu.pdf_array_delete(notes, k)
    for x in gone - {0}:                                           # až nakonec: tentýž objekt může mít víc stran
        doc.update_object(x, "<<>>")


def landing(vdoc, link: Link) -> tuple[int, float] | None:
    """(řádek dokumentu, výška na straně, jak je vidět), kam odkaz vede; None = strana v dokumentu není."""
    first = outline.places(vdoc.pages)
    page = outline.alive(vdoc, link.page, first)
    if page is None:
        return None
    row, (x, y) = first[page], link.spot
    turn = vdoc.turn(row)
    if (y if turn in (0, 180) else x) is None or not _same_sheet(vdoc, link.page, page):
        return row, 0.0
    p = pymupdf.Point(x or 0.0, y or 0.0) * ~paper.to_pdf(vdoc.load(row)) * vdoc.to_view(row)
    return row, max(0.0, p.y)


def describe(vdoc, link: Link) -> str:
    """Kam odkaz vede, slovy (stavový řádek a nabídky)."""
    if link.web:
        return link.web
    if link.file:
        return f"Soubor {link.file}"
    if link.page:
        to = landing(vdoc, link)
        return f"Přejít na stranu {to[0] + 1}" if to else "Strana, na kterou odkaz vedl, v dokumentu není"
    return f"Příkaz prohlížeči ({link.act})"


# ---------- adresy napsané v textu ----------
_ADDRESS = re.compile(r"(?:https?://|www\.)[^\s<>\"„“”«»]+|[\w.+%-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)
_MORE = re.compile(r"(?=.*[\d/.=&?%_-])[\w./=&?%#~+:-]+", re.ASCII)


def written(words: list, have: list[Link] = ()) -> list[Link]:
    """Webové adresy a e-maily v textu strany, které odkazem nejsou (`have` = skutečné odkazy). Adresa zlomená na konci řádku za
    lomítkem nebo spojovníkem pokračuje prvním slovem dalšího řádku."""
    out: list[Link] = []
    for k, w in enumerate(words):
        m = _ADDRESS.search(w[4])
        if not m:
            continue
        web, spots = m[0], [pymupdf.Rect(w[:4])]
        after = words[k + 1] if k + 1 < len(words) else None
        if after and after[5] == w[5] and after[6] == w[6] + 1 and w[4].endswith(web) and web[-1] in "/-_=&?%" and "@" not in web \
                and _MORE.fullmatch(after[4]):
            web += after[4]
            spots.append(pymupdf.Rect(after[:4]))
        web = web.rstrip(".,;:!?'\"…")
        while web.endswith((")", "]")) and web.count(web[-1]) > web.count({")": "(", "]": "["}[web[-1]]):
            web = web[:-1].rstrip(".,;:!?")
        try:
            web = parse(web, 0)[0]
        except ValueError:
            continue
        out += [Link(r, -1, web=web) for r in spots if not any((r.tl + r.br) / 2 in ln.rect for ln in have)]
    return out


def _same_sheet(vdoc, was: tuple[int, int], now: tuple[int, int]) -> bool:
    """Platí místo na straně i na té, která ji nahradila? Na kopii ano, na skenu vyměněném za původní stranu ne."""
    return was == now or vdoc.sources[now[0]].kind == COPY


# ---------- skládání dokumentu ----------
def carry(vdoc, out, refs: list, order: list[int], base: int, moved: bool, pins: bool) -> None:
    """Odkazy ve složeném dokumentu: `out` má všechny strany, ještě nesrovnané (`order` = kde která je, `moved` = srovnávat se
    budou). Vloženým stranám se odkazy doplní, stranám základu opraví, co by skládání nepřežilo. pins=True: cíl mimo `refs` si
    odkaz zapamatuje (kopie stran pro tentýž dokument)."""
    pdf, first = _pdf(out), outline.places(refs)
    seat = {page: order[n] for page, n in first.items()}
    turn = {page: refs[n].rot for page, n in first.items()}
    here = outline.places(vdoc.pages) if pins else {}
    sheets: dict = {}
    check = pins or vdoc.sources[base].pinned or moved and (vdoc.instead or mu.pdf_dict_gets(_root(pdf), "Dests").m_internal)

    def goal(aim: Aim):
        """Cíl zapsaný pro složený dokument; None = strana v něm není."""
        if pins and aim.page:                                      # kopíruje se stav dokumentu: platí, kam odkaz vede v něm
            aim = aim._replace(page=outline.alive(vdoc, aim.page, here) or aim.page)
            if aim.page not in seat:
                return _pin(vdoc, pdf, aim)
        page = outline.alive(vdoc, aim.page, seat)
        if page is None:
            return None
        if page not in sheets:                                     # hledání strany je v dlouhém dokumentu drahé
            sheets[page] = mu.pdf_lookup_page_obj(pdf, seat[page])
        same = aim.rest and _same_sheet(vdoc, aim.page, page)
        return _dest(pdf, sheets[page], aim.rest if same else _corner(out, seat[page], turn[page]))

    for n, r in enumerate(refs):
        mine = r.src == base and order[n] == r.index               # strana základu: odkazy na ní už jsou
        if mine and not check:
            continue
        home = pdf if mine else _pdf(vdoc.sources[r.src].doc)
        page = mu.pdf_lookup_page_obj(pdf, order[n])
        for k, o in reversed(_items(home, r.index)) if mine else _items(home, r.index):
            aim = _aim(vdoc, r.src, home, o)
            to = goal(aim) if aim and not (mine and aim.firm and aim.page in seat) else None
            if not mine:
                act = None if aim else _outside(pdf, home, o)
                if to is not None or act is not None:
                    _add(pdf, page, _bare(pdf, o), to, act)
            elif to is not None:
                _set_goal(o, to)
            elif aim and not aim.firm:
                mu.pdf_array_delete(mu.pdf_dict_gets(page, "Annots"), k)


def _dest(pdf, sheet, rest: list):
    """Cíl na straně `sheet` (objekt strany skládaného dokumentu)."""
    to = mu.pdf_new_array(pdf, 5)
    mu.pdf_array_push(to, sheet)
    for v in rest:
        mu.pdf_array_push(to, v)
    return to


def _corner(doc, n: int, rot: int) -> list:
    """Místo na straně: její levý horní roh, jak bude vidět po otočení o `rot`."""
    page = doc[n]
    r = (page.rect * page.derotation_matrix).normalize()
    p = (r.tl, r.bl, r.br, r.tr)[(page.rotation + rot) // 90 % 4] * paper.to_pdf(page)
    return [mu.pdf_new_name("XYZ"), mu.pdf_new_real(p.x), mu.pdf_new_real(p.y), pymupdf.JM_pdf_obj_from_str(_pdf(doc), "null")]


def _pin(vdoc, pdf, aim: Aim):
    """Zápis cíle, který v dokumentu teď není (nebo nemůže být), do soukromého klíče."""
    pin = mu.pdf_new_array(pdf, 7)
    mu.pdf_array_push(pin, mu.pdf_new_text_string(vdoc.uid))
    for v in aim.page:
        mu.pdf_array_push(pin, mu.pdf_new_int(v))
    for v in aim.rest:
        mu.pdf_array_push(pin, v)
    return pin


def _set_goal(o, to) -> None:
    """Zapíše odkazu `o` cíl uvnitř dokumentu: obyčejný (první je strana), nebo soukromý (první je značka dokumentu)."""
    for key in GOALS:
        mu.pdf_dict_dels(o, key)
    mu.pdf_dict_puts(o, PIN if mu.pdf_is_string(mu.pdf_array_get(to, 0)) else "Dest", to)


def _bare(pdf, o):
    """Nový odkaz se stejným místem a vzhledem jako `o`, bez cíle a bez vazeb na stranu, ze které je."""
    new = mu.pdf_new_dict(pdf, 12)
    mu.pdf_dict_puts(new, "Type", mu.pdf_new_name("Annot"))
    mu.pdf_dict_puts(new, "Subtype", mu.pdf_new_name("Link"))
    for key in LOOKS:
        v = mu.pdf_dict_gets(o, key)
        if v.m_internal:
            mu.pdf_dict_puts(new, key, mu.pdf_graft_object(pdf, v))
    return new


def _outside(pdf, home, o):
    """Kopie akce, která vede z dokumentu ven (web, jiný soubor), nebo příkazu prohlížeči; skripty se do cizího dokumentu neberou."""
    act = _action(o)
    kind = _word(act, "S")
    if kind not in ACTS:
        return None
    new = mu.pdf_new_dict(pdf, 4)
    mu.pdf_dict_puts(new, "S", mu.pdf_new_name(kind))
    for key in ACTS[kind]:
        v = mu.pdf_dict_gets(act, key)
        if key == "F":
            v = mu.pdf_new_text_string(_file(act))
        if v.m_internal and _plain(v):
            mu.pdf_dict_puts(new, key, mu.pdf_graft_object(pdf, v))
    if kind == "URI":
        web = _address(home, act)
        mu.pdf_dict_puts(new, "URI", mu.pdf_new_string(web, len(web.encode("utf-8"))))
    return new


def _plain(v) -> bool:
    """Hodnota, která s sebou nemůže vzít kus cizího dokumentu (stranu, vložený soubor)."""
    return not mu.pdf_is_dict(v) and not any(mu.pdf_is_dict(mu.pdf_array_get(v, k)) for k in range(mu.pdf_array_len(v)))


def _add(pdf, page, o, to, act) -> None:
    """Připíše na stranu odkaz `o` s cílem `to`, nebo s akcí `act`."""
    if to is not None:
        _set_goal(o, to)
    else:
        mu.pdf_dict_puts(o, "A", act)
    _push(pdf, page, o)


def _push(pdf, page, o) -> None:
    notes = mu.pdf_dict_gets(page, "Annots")
    if not mu.pdf_is_array(notes):
        notes = mu.pdf_new_array(pdf, 4)
        mu.pdf_dict_puts(page, "Annots", notes)
    mu.pdf_array_push(notes, mu.pdf_add_object(pdf, o))


# ---------- úpravy ----------
def parse(text: str, pages: int) -> tuple[str, int]:
    """Co člověk napsal, kam má odkaz vést → (webová adresa, -1), nebo ("", řádek dokumentu). Nesmysl vyhodí ValueError."""
    text = text.strip()
    if m := re.fullmatch(r"(?:strana|stránka|str\.?|s\.)?\s*(\d+)\.?", text, re.I):
        row = int(m[1]) - 1
        if not 0 <= row < pages:
            raise ValueError(f"Dokument má jen {pages} stran, strana {row + 1} v něm není." if pages > 4 else
                             f"Strana {row + 1} v dokumentu není.")
        return "", row
    if re.fullmatch(r"(?:mailto:)?[^\s@/]+@[^\s@/]+\.[^\s@/.]{2,}", text, re.I):
        return "mailto:" + re.sub("^mailto:", "", text, flags=re.I), -1
    if re.match(r"(https?|ftp|mailto|tel):\S+$", text, re.I):
        return clean(text), -1
    if re.fullmatch(r"[^\s:/?#@]+\.[^\s:/?#@.\d]{2,}(?:[:/?#]\S*)?", text):
        return clean("https://" + text), -1
    raise ValueError("Napiš webovou adresu (www.example.cz), e-mail, nebo číslo strany.")


def clean(web: str) -> str:
    """Adresa bez háčků a mezer, jak ji PDF smí nést: doména převedená do xn--, zbytek přes procenta."""
    if web.isascii() and " " not in web:
        return web
    u = urlsplit(web)
    try:
        host = u.netloc.encode("idna").decode("ascii")
    except UnicodeError:
        host = quote(u.netloc, safe=":@[]")
    return urlunsplit((u.scheme, host, quote(u.path, safe="/%:@!$&'()*+,;=~-._"), quote(u.query, safe="/%:@!$&'()*+,;=~-._?"),
                       quote(u.fragment, safe="/%:@!$&'()*+,;=~-._?")))


def _to(vdoc, src: int, target: tuple[str, int]) -> str:
    """Zápis cíle pro odkaz ve zdroji `src`: ("adresa", -1), nebo ("", řádek dokumentu)."""
    web, row = target
    if web:
        return "/A<</S/URI/URI" + pymupdf.get_pdf_str(web) + ">>"
    ref = vdoc.pages[row]
    doc = vdoc.sources[ref.src].doc
    x, y = (mu.pdf_to_real(v) for v in _corner(doc, ref.index, ref.rot)[1:3])
    place = f"/XYZ {x:.2f} {y:.2f} null]"
    if ref.src == src:
        return f"/Dest[{doc.page_xref(ref.index)} 0 R{place}"
    vdoc.sources[src].pinned = True
    return f"/{PIN}[({vdoc.uid}) {ref.src} {ref.index}{place}"


def add(vdoc, spots: dict[int, list], target: tuple[str, int], label: str = "Přidání odkazu") -> None:
    """Odkaz na místech {řádek: [obdélníky neotočené strany]}, každý řádek textu jeden. `target` viz parse()."""
    add_many(vdoc, [(spots, target)], label)


def add_many(vdoc, links: list[tuple[dict[int, list], tuple[str, int]]], label: str) -> int:
    rows = sorted({r for spots, _t in links for r in spots})
    done = 0
    with snap.edit(vdoc, label, rows, content=False) as ed:
        for row, page in ed.rows():
            src, there = vdoc.pages[row].src, paper.to_pdf(page)
            pdf = _pdf(page.parent)
            for spots, target in links:
                for r in spots.get(row, ()):
                    b = (pymupdf.Rect(r) * there).normalize()
                    _push(pdf, mu.pdf_lookup_page_obj(pdf, page.number), pymupdf.JM_pdf_obj_from_str(
                        pdf, f"<</Type/Annot/Subtype/Link/Rect[{b.x0:.2f} {b.y0:.2f} {b.x1:.2f} {b.y1:.2f}]"
                             f"/F 4/H/I/Border[0 0 0]{_to(vdoc, src, target)}>>"))
                    done += 1
    return done


def change(vdoc, row: int, n: int, target: tuple[str, int]) -> None:
    """Odkaz povede jinam; místo na straně i vzhled mu zůstanou."""
    with snap.edit(vdoc, "Změna odkazu", [row], content=False) as ed:
        for page in ed.pages():
            pdf = _pdf(page.parent)
            o = mu.pdf_array_get(mu.pdf_dict_gets(mu.pdf_lookup_page_obj(pdf, page.number), "Annots"), n)
            new = pymupdf.JM_pdf_obj_from_str(pdf, "<<" + _to(vdoc, vdoc.pages[row].src, target) + ">>")
            for key in GOALS:
                v = mu.pdf_dict_gets(new, key)
                mu.pdf_dict_puts(o, key, v) if v.m_internal else mu.pdf_dict_dels(o, key)


def remove(vdoc, picks: dict[int, list[int]], label: str = "Odebrání odkazu") -> int:
    """Odebere odkazy {řádek: [pořadí v seznamu poznámek strany]}. Text pod nimi zůstane."""
    with snap.edit(vdoc, label, sorted(picks), content=False) as ed:
        for row, page in ed.rows():
            notes = mu.pdf_dict_gets(mu.pdf_lookup_page_obj(_pdf(page.parent), page.number), "Annots")
            for k in sorted(picks[row], reverse=True):
                mu.pdf_array_delete(notes, k)
    return sum(len(v) for v in picks.values())


def everywhere(vdoc) -> dict[int, list[int]]:
    """Všechny odkazy dokumentu {řádek: [pořadí]}, každý jednou (i když je tatáž strana v dokumentu víckrát)."""
    out: dict[int, list[int]] = {}
    seen: set[tuple[int, int]] = set()
    for row, ref in enumerate(vdoc.pages):
        if ref[:2] not in seen:
            seen.add(ref[:2])
            if got := [k for k, _o in _items(_pdf(vdoc.sources[ref.src].doc), ref.index)]:
                out[row] = got
    return out
