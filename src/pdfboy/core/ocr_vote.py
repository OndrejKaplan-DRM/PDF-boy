"""Rozhodnutí mezi čteními OCR (D-044): slovo prvního čtení se porovná s druhým čtením (jiný motor nebo jiné měřítko)
a kde se neshodnou, rozhodne třetí, „rozhodčí“ čtení: sporná slova se vyříznou, zvětší a přečtou znovu na jednom
archu. Platí většina, ne „obě čtení musí souhlasit“.

Proč (Ondřejova kritika 2026-12-10, fotky výplatních pásek): Windows OCR četlo češtinu bez háčků („Hruby“, „Socální“,
„stew“ místo „slevy“) a jeho rámečky sahaly do sousedního řádku („Zdravotní Zdrav…“). Každá taková odchylka
označila správně přečtené slovo jako nejisté: 22–27 % slov žlutě, semafor červený, přestože první čtení bylo skoro
celé dobře.
Pravidla porovnání:
- slova se párují podle pruhu inkoustu (zúžené rámečky), ne podle celé výšky řádku;
- shoda je i tehdy, když slovo leží mezi slovy druhého čtení (jiné dělení, kus sousedního řádku);
- druhé čtení bez háčků a čárek („Hruby“ × „Hrubý“) slovo nezpochybní: ztráta diakritiky je typická chyba slabšího čtení;
- druhé čtení, které slovo vůbec nepřečetlo, je bez hlasu: rozhodne rozhodčí čtení;
- u čísel rozhoduje každá číslice i oddělovač (72,0 × 72.0)."""
from __future__ import annotations

import unicodedata

from PIL import Image

PUNCT = ".,;:()[]|\"'„“"
SHEET_W = 2400                     # nejširší arch rozhodčího čtení (body obrazu)
SHEET_ROWS = 60                    # nejvýš slov na jeden arch


def _key(t: str) -> str:
    return "".join(t.split()).strip(PUNCT)


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _marks(s: str) -> int:
    return sum(1 for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) == "Mn")


def _digits(s: str) -> bool:
    return any(c.isdigit() for c in s)


def same(a: str, b: str) -> bool:
    """Totéž slovo? Rozdíl jen v okolní interpunkci a velikosti písmen se nepočítá; u slov bez číslic ani to,
    že `b` ztratilo háčky a čárky (ne že je má navíc)."""
    ka, kb = _key(a), _key(b)
    if ka == kb or ka.casefold() == kb.casefold():
        return True
    if _digits(ka) or _digits(kb):
        return False
    return bool(ka) and _plain(ka).casefold() == _plain(kb).casefold() and _marks(kb) <= _marks(ka)


def align(first: list, second: list) -> list[list[int]]:
    """Ke každému slovu prvního čtení indexy slov druhého čtení, jejichž střed leží v jeho pruhu inkoustu
    (rámečky obou čtení musí být zúžené na řádek). Pořadí zleva doprava."""
    order = sorted(range(len(second)), key=lambda j: (second[j][2] + second[j][4]) / 2)
    mids = [(second[j][2] + second[j][4]) / 2 for j in order]
    out = []
    for _t, x0, y0, x1, y1 in first:
        h = max(1.0, y1 - y0)
        lo, hi = y0 + 0.1 * h, y1 - 0.1 * h
        a = next((k for k, m in enumerate(mids) if m >= lo), len(mids))
        got = []
        for k in range(a, len(mids)):
            if mids[k] > hi:
                break
            j = order[k]
            cx = (second[j][1] + second[j][3]) / 2
            if x0 - 0.3 * h <= cx <= x1 + 0.3 * h:
                got.append(j)
        out.append(sorted(got, key=lambda j: second[j][1]))
    return out


def compare(first: list, second: list, strict: bool = False) -> dict[int, str]:
    """Sporná slova prvního čtení: {index: jak je přečetlo druhé čtení ('' = nepřečetlo)}. `strict`: i ztracené háčky
    jsou neshoda (pro rozhodnutí, zda druhému motoru vůbec věřit: motor bez češtiny se má zahodit, ne přehlasovat)."""
    eq = (lambda a, b: _key(a).casefold() == _key(b).casefold()) if strict else same
    bad = {}
    for i, idx in enumerate(align(first, second)):
        t = first[i][0]
        toks = [second[j][0] for j in idx]
        if not _key(t):
            continue
        h = max(1.0, first[i][4] - first[i][2])
        tight = all(second[b][1] - second[a][3] < 0.25 * h or not any(c.isalnum() for c in second[a][0] + second[b][0])
                    or not any(c.isalnum() for c in second[a][0]) or not any(c.isalnum() for c in second[b][0])
                    for a, b in zip(idx, idx[1:]))
        joined = eq(t, "".join(toks)) and tight                    # jiné dělení: těsné kousky nebo interpunkce („138 / 84“), ne „2026 v“
        if toks and (joined or any(eq(t, s) for s in toks)):
            continue
        bad[i] = " ".join(toks)
    return bad


def _sheet(gray: Image.Image, boxes: list[tuple], others: list[tuple]) -> tuple[Image.Image, list[tuple]]:
    """Arch rozhodčího čtení: každé sporné slovo zvlášť na řádku, zvětšené na výšku písma ~60 bodů, okolní slova
    vybělená (aby se nečetl kus sousedního řádku). Vrací (arch, [(y0, y1) řádku každého slova])."""
    crops, rows = [], []
    for x0, y0, x1, y1 in boxes:
        h = max(1.0, y1 - y0)
        bx = (int(max(0, x0 - 0.35 * h)), int(max(0, y0 - 0.25 * h)),
              int(min(gray.width, x1 + 0.35 * h)), int(min(gray.height, y1 + 0.25 * h)))
        if bx[2] - bx[0] < 2 or bx[3] - bx[1] < 2:
            crops.append(None)
            continue
        c = gray.crop(bx).copy()
        for o in others:                                           # vybělit cizí slova, která do výřezu zasahují
            if o == (x0, y0, x1, y1):
                continue
            ox0, oy0, ox1, oy1 = (max(o[0], bx[0]) - bx[0], max(o[1], bx[1]) - bx[1],
                                  min(o[2], bx[2]) - bx[0], min(o[3], bx[3]) - bx[1])
            if ox1 > ox0 and oy1 > oy0 and not (o[0] < x1 and o[2] > x0 and o[1] < y1 and o[3] > y0):
                c.paste(255, (int(ox0), int(oy0), int(ox1) + 1, int(oy1) + 1))
        zoom = min(4.0, max(1.0, 60.0 / h))
        if zoom > 1.01:
            c = c.resize((max(1, round(c.width * zoom)), max(1, round(c.height * zoom))), Image.Resampling.BICUBIC)
        if c.width > SHEET_W - 80:
            c = c.resize((SHEET_W - 80, max(1, round(c.height * (SHEET_W - 80) / c.width))), Image.Resampling.BICUBIC)
        crops.append(c)
    width = max([c.width for c in crops if c is not None] + [200]) + 80
    y = 40
    for c in crops:
        if c is None:
            rows.append(None)
            continue
        rows.append((y, y + c.height))
        y += c.height + max(40, c.height)
    sheet = Image.new("L", (width, y + 40), 255)
    for c, r in zip(crops, rows):
        if c is not None:
            sheet.paste(c, (40, r[0]))
    return sheet, rows


def referee(gray: Image.Image, words: list, picks: list[int], read, others: list[tuple]) -> dict[int, str]:
    """Rozhodčí čtení sporných slov: {index: text}. `read(obrázek) → [(text, x0, y0, x1, y1)]`,
    `words` jsou zúžené rámečky v bodech `gray`. Čte se po archách nejvýš SHEET_ROWS slov."""
    out = {}
    for start in range(0, len(picks), SHEET_ROWS):
        part = picks[start:start + SHEET_ROWS]
        sheet, rows = _sheet(gray, [tuple(words[i][1:5]) for i in part], others)
        got = read(sheet)
        for i, r in zip(part, rows):
            if r is None:
                continue
            band = sorted((g for g in got if r[0] - 10 <= (g[2] + g[4]) / 2 <= r[1] + 10), key=lambda g: g[1])
            out[i] = " ".join(g[0] for g in band)
    return out


def decide(first: list, second: list, gray: Image.Image, read, bad: dict | None = None,
           always: set | None = None) -> dict[int, tuple[str, str, str]]:
    """Celé rozhodnutí: {index: (výsledek, text, jiné čtení)} jen pro slova, kde se čtení neshodla, a pro slova
    z `always` (čísla: ta musí potvrdit i rozhodčí čtení, protože dvě čtení se na číslici mýlí stejně – měření D-044).
    Výsledek: „ok“ (rozhodčí potvrdil první čtení), „oprava“ (druhé a rozhodčí čtení se shodla proti prvnímu:
    platí jejich text) nebo „sporné“. Slova, která tu nejsou, čtení potvrdila."""
    bad = compare(first, second) if bad is None else bad
    picks = sorted(set(bad) | set(always or ()))
    if not picks:
        return {}
    others = [tuple(w[1:5]) for w in first]
    third = referee(gray, first, picks, read, others)
    out = {}
    for i in picks:
        t, ref = first[i][0], third.get(i, "")
        alt = bad.get(i, t)                                        # nesporné číslo: druhé čtení se shodlo s prvním
        if i not in bad and not _key(ref):                         # rozhodčí nepřečetl nic: dvě shodná čtení platí
            continue
        if ref and same(t, ref):
            out[i] = ("ok", t, "" if alt == t else alt)
        elif ref and same(ref, t):                                 # stejná písmena, rozhodčí má háčky, které první ztratilo
            out[i] = ("ok", ref.strip(), alt)
        elif alt and ref and (same(alt, ref) or same(ref, alt)):
            out[i] = ("oprava", (alt if _marks(alt) >= _marks(ref) else ref).strip(), t)
        else:
            out[i] = ("sporné", t, (alt if alt != t else "") or ref)
    return out
