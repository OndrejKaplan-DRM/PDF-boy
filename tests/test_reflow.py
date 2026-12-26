"""Oprava celého odstavce: řádky se po změně textu zalomí znovu, okraje, zarovnání a řádkování zůstanou a nic jiného se nehne (D-121)."""
import re

import pymupdf
import pytest
from uihelp import settle

from pdfboy.core import retype
from pdfboy.core.vdoc import VDoc
from pdfboy.ui import annot_ui, fix_ui

S = "font-family:serif;font-size:12px;margin:0;"
TERMS = ("Kupující se zavazuje zaplatit prodávajícímu kupní cenu nejpozději do deseti dnů ode dne podpisu této smlouvy, a to bezhotovostním "
         "převodem na účet uvedený v záhlaví. V případě prodlení s úhradou je kupující povinen zaplatit smluvní pokutu ve výši 0,05 % "
         "z dlužné částky za každý započatý den prodlení.")
NEXT = "Smlouva nabývá účinnosti dnem podpisu oběma stranami a uzavírá se na dobu neurčitou s výpovědní lhůtou tří měsíců."
MIXED = ("Tato smlouva se uzavírá mezi společností <b>Příkladná, s. r. o.</b>, jako <i>pronajímatelem</i>, a panem Řehořem Příkladným jako "
         "nájemcem na dobu určitou do konce roku.")
HEIR = ("prodávajícímu", "prodávajícímu i jeho právním nástupcům")
CASES = {
    "vlevo": (f'<p style="{S}">{TERMS}</p>', *HEIR),
    "do bloku": (f'<p style="{S}text-align:justify">{TERMS}</p>', *HEIR),
    "odsazený první řádek": (f'<p style="{S}text-indent:20px">{TERMS}</p><p style="{S}text-indent:20px">{NEXT}</p>', *HEIR),
    "bod seznamu": (f'<ol style="{S}"><li>{TERMS}</li><li style="margin-top:24px">{NEXT}</li></ol>', *HEIR),
    "víc písem": (f'<p style="{S}">{MIXED}</p>', "na dobu určitou", "nejdříve na dobu neurčitou"),
    "kratší": (f'<p style="{S}text-align:justify">{TERMS}</p>', ", a to bezhotovostním převodem na účet uvedený v záhlaví", ""),
    "nadpis nad ním": (f'<p style="{S}font-size:18px;font-weight:bold">Čl. 3 Kupní cena</p><p style="{S}">{TERMS}</p>', "zaplatit prodávajícímu",
                       "řádně a včas uhradit prodávajícímu"),
}


def _make(path, html, turned=0, high=300, more=None) -> VDoc:
    """Strana s textem od bodu (40, 60) v rámečku širokém 330 bodů; `turned` = na otočené straně, ale stejně vypadající."""
    t = pymupdf.open()
    p = t.new_page(width=410, height=60 + high)
    p.insert_htmlbox(pymupdf.Rect(40, 60, 370, 50 + high), html)
    if more:
        more(p)
    t.subset_fonts()
    if turned:
        d = pymupdf.open()
        w, h = (60 + high, 410) if turned in (90, 270) else (410, 60 + high)
        page = d.new_page(width=w, height=h)
        page.show_pdf_page(page.rect, t, 0, rotate=turned)
        page.set_rotation(turned)
        t = d
    t.save(path)
    return VDoc.open(str(path))


def _words(v) -> list[tuple]:
    """Slova strany, jak jsou vidět: (účaří, zleva, zprava, text) v pořadí čtení."""
    page = v.load(0)
    out = []
    for block in page.get_text("rawdict", flags=retype.FLAGS)["blocks"]:
        for ln in block.get("lines", ()):
            word = []
            for c in [c for s in ln["spans"] for c in s["chars"]] + [None]:
                if c and not c["c"].isspace():
                    word.append(c)
                elif word:
                    at, end = pymupdf.Point(word[0]["origin"]) * page.rotation_matrix, pymupdf.Rect(word[-1]["bbox"]) * page.rotation_matrix
                    out.append((round(at.y, 1), round(at.x, 1), round(end.x1, 1), "".join(c["c"] for c in word)))
                    word = []
    return sorted(out)


def _rows(words) -> list[list[tuple]]:
    rows: list[list] = []
    for w in words:
        if rows and abs(rows[-1][-1][0] - w[0]) < 1:
            rows[-1].append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w[1]) for r in rows]


def _steps(words, top: float, ends: float) -> list[float]:
    """Rozestupy řádků odstavce, který začíná na účaří `top` a končí nad účařím `ends`."""
    at = [r[0][0] for r in _rows(words) if top - 1 < r[0][0] < ends - 1]
    return [b - a for a, b in zip(at, at[1:])]


def _found(v, near: str, whole=True) -> dict:
    page = v.load(0)
    spot = next(w for w in _words(v) if w[3].startswith(near))
    return retype.text_at(v, 0, [(pymupdf.Rect(spot[1] + 1, spot[0] - 6, spot[2] - 1, spot[0] - 1) * page.derotation_matrix).normalize()], whole)


def _repair(v, old: str, new: str) -> tuple[dict, dict]:
    found = _found(v, re.split(r"\s", old.lstrip(", a"))[0])
    assert found["whole"] and "\n" not in found["text"] and old in found["text"]
    return found, retype.replace_text(v, found, found["text"].replace(old, new, 1))


@pytest.mark.parametrize("turned", [0, 90, 180, 270])
@pytest.mark.parametrize("name", CASES)
def test_paragraph_wraps_again(tmp_path, name, turned):
    html, old, new = CASES[name]
    v = _make(tmp_path / "a.pdf", html, turned)
    before, look = _words(v), v.load(0).get_pixmap().samples
    found, res = _repair(v, old, new)
    after, want = _words(v), found["text"].replace(old, new, 1)
    assert res == {"pozn": "", "zmena": True}
    right, left = max(w[2] for w in before), min(w[1] for w in before)
    first = next(k for k, (a, b) in enumerate(zip(found["text"].split(), want.split())) if a != b)
    start = before.index(next(w for w in before if w[3] == found["text"].split()[0]))
    still = [w for w in before[:start + first] if "justify" not in html or w[0] < before[start + first][0] - 1]
    assert all(w in after for w in still)                          # co je před opravou, se nehne (řádek do bloku se srovná celý)
    rows = _rows(after)
    assert all(left - 0.5 <= r[0][1] and r[-1][2] <= right + 1.3 for r in rows)
    ends = next((r[0][0] for r in rows if any(w[3] == "Smlouva" for w in r)), 1e9)
    usual, mine = _steps(before, before[start][0], ends), _steps(after, before[start][0], ends)
    assert max(abs(s - usual[0]) for s in usual + mine) < 0.3      # řádkování je jako předtím
    if "justify" in html:
        assert all(abs(r[-1][2] - right) < 0.7 for r in rows[:-1])
    again = _found(v, want.split()[first + 1])
    assert again["whole"] and again["text"] == want                # opravený odstavec se dá otevřít znovu celý
    v.undo()
    assert v.load(0).get_pixmap().samples == look


def test_the_next_paragraph_stays_where_it_is(tmp_path):
    """Kratší odstavec nechá pod sebou mezeru, delší využije volné místo; sousední text se nehne."""
    v = _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p><p style="{S}margin-top:40px">{NEXT}</p>')
    other = [w for w in _words(v) if w[0] > next(x[0] for x in _words(v) if x[3] == "Smlouva") - 1]
    _repair(v, *HEIR)
    assert [w for w in _words(v) if w[0] > other[0][0] - 1] == other


def test_word_cut_at_the_line_break_is_whole_in_the_field(tmp_path):
    """„nemovi-/tosti“ se opravuje jako jedno slovo; když už konec řádku nedělí, spojovník zmizí."""
    d = pymupdf.open()
    page = d.new_page(width=420, height=300)
    tw = pymupdf.TextWriter(page.rect)
    for k, line in enumerate(("Prodávající prohlašuje, že je výlučným vlastníkem nemovi-", "tosti zapsané na listu vlastnictví číslo 1234 pro kata-",
                              "strální území Horní Lhota a že na ní neváznou dluhy.")):
        tw.append((40, 80 + 15 * k), line, font=pymupdf.Font("tiro"), fontsize=12)
    tw.write_text(page)
    d.save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    found = _found(v, "výlučným")
    assert "vlastníkem nemovitosti zapsané" in found["text"] and "pro katastrální území" in found["text"]
    want = found["text"].replace("výlučným", "jediným a výlučným")
    retype.replace_text(v, found, want)
    assert "nemovi-" not in [w[3] for w in _words(v)] and _found(v, "jediným")["text"] == want


def test_enter_in_the_field_starts_a_new_line(tmp_path):
    v = _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p>')
    found = _found(v, "případě")
    retype.replace_text(v, found, found["text"].replace("V případě", "\nV každém případě"))
    rows = [" ".join(w[3] for w in r) for r in _rows(_words(v))]
    k = next(k for k, r in enumerate(rows) if r.startswith("V každém případě"))
    assert rows[k - 1].endswith("záhlaví.") and " ".join(rows) == TERMS.replace("V případě", "V každém případě")


def test_small_words_do_not_stay_at_the_end_of_a_line(tmp_path):
    """Předložka, číslo s jednotkou a datum se na konci řádku netrhají; zlomy, které v dokumentu byly a oprava se jich netýká, zůstanou."""
    v = _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p>')
    found = _found(v, "prodávajícímu")
    own = {(a[-1][3], b[0][3]) for a, b in zip(_rows(_words(v)), _rows(_words(v))[1:])}
    for n in range(1, 9):                                          # různě dlouhá vsuvka posune zlom na každé místo věty
        add = "nájemné " + "za dům " * n + "ve výši 12 500 Kč splatné 24. prosince a "
        retype.replace_text(v, found, found["text"].replace("kupní", add + "kupní"))
        ends = {(a[-1][3], b[0][3]) for a, b in zip(_rows(_words(v)), _rows(_words(v))[1:])}
        assert not [e for e in ends - own if re.fullmatch(r"(?i)[kosuvzai]", e[0]) or e in (("12", "500"), ("500", "Kč"), ("24.", "prosince"), ("0,05", "%"))], n
        v.undo()


# ---------- co odstavec není ----------
def test_what_is_not_a_paragraph_stays_line_by_line(tmp_path):
    cells = "".join(f'<tr><td style="border:1px solid black;width:180px">{a}</td><td style="border:1px solid black">{b}</td></tr>'
                    for a, b in (("Dlouhodobý nehmotný majetek", "1 250"), ("Dlouhodobý hmotný majetek", "18 400"), ("Oběžná aktiva celkem", "7 310")))
    v = _make(tmp_path / "a.pdf", f'<table style="{S}border-collapse:collapse">{cells}</table><p style="{S}margin-top:30px">Příkladná, s. r. o.<br>'
              f'Dlouhá ulice 1234/56<br>110 00 Praha 1</p><p style="{S}font-size:18px;margin-top:30px">Čl. 3 Kupní cena</p>')
    for near, text in (("hmotný", "Dlouhodobý hmotný majetek"), ("Dlouhá", "Dlouhá ulice 1234/56"), ("Kupní", "Čl. 3 Kupní cena")):
        found = _found(v, near)
        assert (found["whole"], found["text"]) == (False, text)


def test_columns_are_separate(tmp_path):
    v = _make(tmp_path / "a.pdf", "", more=lambda p: [p.insert_htmlbox(pymupdf.Rect(x, 60, x + 170, 340), f'<p style="{S}font-size:9px;text-align:justify">'
              f'{t}</p>') for x, t in ((30, TERMS), (215, NEXT + " " + NEXT))])
    other = [w for w in _words(v) if w[1] > 210]
    _repair(v, *HEIR)
    assert [w for w in _words(v) if w[1] > 210] == other and max(w[2] for w in _words(v) if w not in other) < 202


# ---------- když není kam růst ----------
@pytest.mark.parametrize("times, says", [(1, ""), (2, "není volné místo, písmo odstavce je proto o")])
def test_paragraph_without_room_is_squeezed(tmp_path, times, says):
    """Hned pod odstavcem je nadpis: napřed se stáhnou mezery, pak se zmenší písmo a řekne se to. Do vydání se málem dostalo, že se poslední
    řádek vytiskl přes nadpis: rámečky řádků se u písem s velkými přesahy překrývají a nadpis se kvůli tomu nenašel."""
    v = _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p><p style="{S}font-weight:bold">Nadpis hned pod odstavcem</p>')
    title = [w for w in _words(v) if w[3] in ("Nadpis", "hned", "pod", "odstavcem")]
    _f, res = _repair(v, "bezhotovostním převodem", "výhradně bezhotovostním převodem v české měně" + ", tedy v korunách," * times)
    after = _words(v)
    assert (says in res["pozn"] if says else not res["pozn"]) and all(w in after for w in title)
    assert max(w[0] for w in after if w not in title) < title[0][0] - 8


@pytest.mark.parametrize("whole, new, over", [
    (True, "převodem" + " a v hotovosti" * 14, "Nadpis"), (False, "převodem" + " a v hotovosti" * 5, "okraj strany"), (False, "převodem\nnebo jinak", "případě")])
def test_new_text_is_never_printed_over_another(tmp_path, whole, new, over):
    """Dva texty přes sebe nejde přečíst: oprava to odmítne a na straně nic nezmění. Do 0.20.0 se vytiskly a zpráva to jen oznámila."""
    v = _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p><p style="{S}font-weight:bold">Nadpis hned pod odstavcem</p>')
    before = v.load(0).get_pixmap().samples
    found = _found(v, "převodem", whole)
    with pytest.raises(ValueError, match=f"delší než volné místo.*{over}.*Nic se nezměnilo"):
        retype.replace_text(v, found, found["text"].replace("převodem", new))
    assert v.load(0).get_pixmap().samples == before and not v.dirty


def _banner(path, color):
    """Nápis na tmavé ploše, která končí uprostřed strany."""
    d = pymupdf.open()
    p = d.new_page(width=400, height=200)
    p.draw_rect(pymupdf.Rect(40, 60, 240, 110), color=None, fill=(0.2, 0.25, 0.3))
    p.insert_text((50, 90), "Priloha k ucetni zaverce", fontsize=11, color=color)
    d.save(path)
    return VDoc.open(str(path))


def _shade(v, x0, x1) -> set:
    pix = v.load(0).get_pixmap(clip=pymupdf.Rect(x0, 75, x1, 95))
    return {pix.pixel(x, y) for x in range(pix.width) for y in range(pix.height)}


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_white_text_never_leaves_the_dark_box(tmp_path, turn):
    """Bílý nápis na tmavé ploše: delší znění pokračovalo za plochou bíle na bílém papíru a kus textu nebyl vidět (do 0.20.0)."""
    v = _banner(tmp_path / "a.pdf", (1, 1, 1))
    v.rotate([0], turn)
    before = v.load(0).get_pixmap().samples
    found = _found(v, "zaverce", whole=False)
    with pytest.raises(ValueError, match="nebylo celé vidět.*Nic se nezměnilo"):
        retype.replace_text(v, found, found["text"] + " za rok 2025 a za rok 2026")
    assert v.load(0).get_pixmap().samples == before
    found = _found(v, "zaverce", whole=False)
    res = retype.replace_text(v, found, found["text"] + " za obdobi")
    assert res["zmena"] and _words(v)[-1][3] == "obdobi" and _words(v)[-1][2] < 242


def test_last_letter_out_of_the_box_is_noticed(tmp_path):
    """Nestačí, že je slovo vidět zčásti: za plochu smí přečnívat nejvýš prázdný okraj posledního písmene."""
    seen, refused = [], 0
    for extra in ("m", "mm", "mmm", "mmmm", "mmmmm", "mmmmmm", "mmmmmmm", "mmmmmmmm", "mmmmmmmmm", "mmmmmmmmmm", "mmmmmmmmmmm", "mmmmmmmmmmmm"):
        v = _banner(tmp_path / f"{extra}.pdf", (1, 1, 1))
        found = _found(v, "zaverce", whole=False)
        try:
            retype.replace_text(v, found, found["text"] + " " + extra)
            seen.append(_words(v)[-1][2])
        except ValueError:
            refused += 1
    assert len(seen) >= 6 and max(seen) < 243 and refused >= 3


def test_dark_text_may_leave_the_box(tmp_path):
    """Co je vidět, to se neodmítá: tmavé písmo na světlém papíru pokračuje za plochou."""
    v = _banner(tmp_path / "a.pdf", (1, 0.4, 0))
    found = _found(v, "zaverce", whole=False)
    res = retype.replace_text(v, found, found["text"] + " za rok 2025 a za rok 2026")
    assert "menší" in res["pozn"] and _words(v)[-1][3] == "2026" and _words(v)[-1][2] > 250


@pytest.mark.parametrize("extra, says", [("na dva dny", ""), ("spotrebitele", "o 6 % menší")])
def test_longer_line_stays_in_its_frame(tmp_path, extra, says):
    """Text v rámečku (buňka tabulky, tiskopis) se napřed stáhne a zmenší, než by přešel přes jeho okraj. Zmenšení se řekne."""
    d = pymupdf.open()
    p = d.new_page(width=400, height=200)
    p.draw_rect(pymupdf.Rect(40, 70, 205, 100))
    p.insert_text((50, 90), "Smlouva se uzavira na dobu", fontsize=11)
    d.save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    found = _found(v, "dobu", whole=False)
    res = retype.replace_text(v, found, found["text"].replace("na dobu", extra))
    assert _words(v)[-1][2] <= 205.5 and (says in res["pozn"] if says else not res["pozn"])


def test_line_reaching_the_edge_of_the_sheet_can_be_shortened(tmp_path):
    """Text, který sahá až k okraji strany, už tam byl: kratší znění se nesmí odmítnout ani zmenšit."""
    d = pymupdf.open()
    d.new_page(width=300, height=200).insert_text((60, 100), "Doklad o zaplaceni kupni ceny za dodane zbozi", fontsize=11)
    d.save(tmp_path / "a.pdf")
    v = VDoc.open(str(tmp_path / "a.pdf"))
    assert _words(v)[-1][2] > 290
    found = _found(v, "zaplaceni", whole=False)
    assert retype.replace_text(v, found, found["text"].replace("zaplaceni", "uhrade")) == {"pozn": "", "zmena": True}
    assert {round(sp["size"], 1) for sp in v.load(0).get_texttrace() if len(sp["chars"]) > 1} == {11.0}


def test_paragraph_longer_than_the_sheet_is_refused(tmp_path):
    v = _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p>', high=120)
    before = v.load(0).get_pixmap().samples
    found = _found(v, "prodávajícímu")
    with pytest.raises(ValueError, match="na stranu nevejde"):
        retype.replace_text(v, found, found["text"] + " " + TERMS * 3)
    assert v.load(0).get_pixmap().samples == before and not v.dirty


# ---------- okno ----------
@pytest.mark.parametrize("line", [False, True])
def test_window_remembers_line_or_paragraph(win, app, tmp_path, monkeypatch, line):
    """Napoprvé se nabízí celý odstavec; kdo opravuje raději po řádcích, tomu volba zůstane."""
    _make(tmp_path / "a.pdf", f'<p style="{S}">{TERMS}</p>').close()
    win.open_path(str(tmp_path / "a.pdf"))
    settle(win, app)
    win.cfg.state["fix_line"] = line
    seen, tab = [], win.tab()

    def take(_win, _tab, options, pick, _text):
        seen.append(options[pick]["text"])
        return pick, options[pick]["text"].replace("prodávajícímu", "bance")
    monkeypatch.setattr(annot_ui, "text_hook", None)
    monkeypatch.setattr(fix_ui, "_ask", take)
    spot = [pymupdf.Rect(w[:4]) for w in tab.vdoc.load(0).get_text("words") if w[4] == "prodávajícímu"]
    fix_ui.fix(win, tab, 0, spot)
    assert (seen[0] == TERMS) != line and "bance" in tab.vdoc.load(0).get_text() and tab.vdoc.dirty
