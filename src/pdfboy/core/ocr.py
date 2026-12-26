"""OCR: rozpoznání textu ve skenech. Hlavní motor je Tesseract vestavěný v MuPDF – k běhu stačí jazyková
data (složka ocr/tessdata vedle aplikace), žádný další program. Druhý, volitelný motor je OCR z Windows
(core/ocr_win.py); když jsou k dispozici oba, čtou stránku nezávisle a slova, na kterých se neshodnou,
se označí. Originál se nemění: výsledkem je seznam slov s polohou a příznaky nejistoty; textovou vrstvu,
text a tabulky z něj dělá core/ocr_out.py. Modul (a Pillow) se při startu aplikace nenačítá."""
from __future__ import annotations

import contextlib
import math
import os
import re
import unicodedata
from dataclasses import dataclass, field

import pymupdf
from PIL import Image, ImageChops, ImageFilter, ImageOps

from .. import paths
from . import ocr_img as im
from . import ocr_lex
from .ocr_common import has_cv
from . import ocr_vote as vote
from .docinfo import page_kind  # noqa: F401  (stránka: text | sken | smíšená | prázdná)

DPI = 300                        # rozlišení, ve kterém se rozpoznává
NUM = re.compile(r"\d+(?:[.,/:\-]\d+)*")
ODD = re.compile(r"[|©®~^`_{}<>\\§¢£¥«»]")
LINEONLY = re.compile(r"^[\-—–_|=.·:;,'\"]+$")
MIXED_OK = re.compile(r"^\d+(?:[.,]\d+)?[-/]?[A-Za-zÀ-žµ°%]{1,6}(?:/[A-Za-zµ]{1,4})?$")
UNIT_1 = set("dhgmlsxtkKLMV%°")   # jednopísmenné jednotky a zkratky za číslem („8d“, „10h“, „5x“); „2026v“ je slité slovo
WORDLIKE = re.compile(r"^[A-Za-zÀ-ž]{2,}$")
VOWEL = re.compile(r"[aeiouyáéěíóúůýAEIOUYÁÉĚÍÓÚŮÝ]")
POWER = re.compile(r"10[°^*%\"'47]?(3|6|9|12)/[l1I|!\]]?")
KEEP = {"%", "+", "/", "=", "&", "§", "°", "€", "±", "×", "<", ">"}       # samostatné znaky, které nejsou smetí
PUNCT = ".,;:()[]|\"'„“"
UNSURE = {"nestabilní", "neshoda", "podezřelé", "opraveno", "mimo slovník", "bez diakritiky"}
LEX = os.environ.get("PDFBOY_LEX", "ano")    # slovník a trojice písmen z jazykových dat (ocr_lex); „ne“ = vypnuto
CROSS_LIMIT = float(os.environ.get("PDFBOY_CROSS_LIMIT", "0.30"))   # nad tento podíl neshod se druhému motoru nevěří
TRACE: list | None = None        # stopa čtení pro názornou ukázku postupu (tests/ocr_trace.py); None = nic se nezapisuje


PHASE = None                     # PHASE(text, **data): kroky rozpoznávání pro průběh v okně (CLI --json → událost „faze“)


def _trace(kind: str, **data) -> None:
    if TRACE is not None:
        TRACE.append((kind, data))


def phase(text: str, **data) -> None:
    """Ohlásí krok práce (okno ho ukáže v pruhu průběhu hned, ne až po celé straně)."""
    if PHASE is not None:
        PHASE(text, **data)


def tessdata_dir() -> str | None:
    """Složka s jazykovými daty: PDFBOY_TESSDATA → <aplikace>/ocr/tessdata → TESSDATA_PREFIX."""
    for cand in (os.environ.get("PDFBOY_TESSDATA"), os.path.join(paths.app_dir(), "ocr", "tessdata"),
                 os.environ.get("TESSDATA_PREFIX")):
        if cand and os.path.isdir(cand) and any(f.endswith(".traineddata") for f in os.listdir(cand)):
            return cand
    return None


def languages() -> list[str]:
    td = tessdata_dir()
    return sorted(f[:-12] for f in os.listdir(td) if f.endswith(".traineddata") and f != "osd.traineddata") if td else []


def default_lang() -> str:
    have = languages()
    return "+".join(x for x in ("ces", "eng") if x in have) or (have[0] if have else "")


def engines() -> list[str]:
    """Motory, které jdou použít na tomto počítači: „tess“ (vestavěný), „win“ (OCR z Windows)."""
    out = ["tess"] if languages() else []
    if os.name == "nt" or os.environ.get("PDFBOY_WIN_SIM"):
        from . import ocr_win
        if ocr_win.available():
            out.append("win")
    return out


@dataclass
class Word:
    text: str
    x0: float                    # poloha v bodech (1/72") v narovnaném rámci stránky
    y0: float
    x1: float
    y1: float
    kind: str = "text"           # text | razítko
    flags: set = field(default_factory=set)   # nestabilní | neshoda | podezřelé | opraveno | číslo | tabulka
    alt: str = ""                # jak slovo přečetlo druhé čtení (když se liší), nebo původní tvar před opravou

    @property
    def uncertain(self) -> bool:
        return bool(self.flags & UNSURE) or self.kind == "razítko"


@dataclass
class PageResult:
    words: list
    size: tuple                  # rozměr narovnaného rámce v bodech
    turns: list = field(default_factory=list)   # provedená otočení [(úhel, w1, h1, w2, h2)] v bodech obrazu
    scale: float = 1.0           # bod obrazu → bod stránky
    tables: list = field(default_factory=list)  # [{"ys": [...], "xs": [...]}] mřížky linkovaných tabulek (body)
    stamps: int = 0
    notes: list = field(default_factory=list)
    engines: tuple = ("tess",)
    unread: float = 0.0          # podíl plochy, která vypadá jako text, ale nic se v ní nepřečetlo
    unwarp: object = None        # fotka (D-040): bod narovnaného listu (body obrazu) → bod stránky; None = obyčejný sken

    @property
    def angle(self) -> float:
        return sum(t[0] for t in self.turns)

    def to_page(self, x: float, y: float) -> tuple[float, float]:
        """Bod narovnaného rámce (body) → bod stránky tak, jak je zobrazena."""
        x, y = x / self.scale, y / self.scale
        for a, w1, h1, w2, h2 in reversed(self.turns):
            r = math.radians(a)
            dx, dy = x - w2 / 2, y - h2 / 2
            x, y = dx * math.cos(r) - dy * math.sin(r) + w1 / 2, dx * math.sin(r) + dy * math.cos(r) + h1 / 2
        if self.unwarp is not None:
            return self.unwarp(x * self.scale, y * self.scale)
        return x * self.scale, y * self.scale


# ---------- čtení ----------
def _tess(gray: Image.Image, lang: str) -> list[tuple]:
    """Obrázek → [(text, x0, y0, x1, y1)] v bodech obrazu. Vestavěný Tesseract z MuPDF."""
    w, h = gray.size
    if w < 40 or h < 40:
        return []
    pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, gray.convert("RGB").tobytes(), False)   # šedý Pixmap MuPDF nepřečte (vrátí prázdno)
    pix.set_dpi(DPI, DPI)
    # Tesseract otevírá data v kódové stránce Windows, cestu ale dostane v UTF-8: složku s háčkem („C:\\Ondřej“) by nenašel
    with contextlib.chdir(tessdata_dir()):
        data = pix.pdfocr_tobytes(compress=False, language=lang, tessdata="./")
    doc = pymupdf.open("pdf", data)
    k = w / doc[0].rect.width
    out = [(wd[4], wd[0] * k, wd[1] * k, wd[2] * k, wd[3] * k) for wd in doc[0].get_text("words") if wd[4].strip()]
    doc.close()
    return out


def read(gray: Image.Image, lang: str, engine: str = "tess") -> list[tuple]:
    if engine == "win":
        from . import ocr_win
        raw = ocr_win.read(gray, lang)
    else:
        raw = _tess(gray, lang)
    raw = [w for w in raw if not LINEONLY.match(w[0]) and (any(c.isalnum() for c in w[0]) or w[0] in KEEP)]
    if len(raw) >= 5:                                              # obří „písmena“ jsou zbytky okrajů a čar, ne text
        tall = 3.5 * sorted(w[4] - w[2] for w in raw)[len(raw) // 2]
        raw = [w for w in raw if w[4] - w[2] <= tall or len(w[0]) > 3]
    return raw


def _clean(raw: list[tuple], vert: list[tuple], k: float = 1.0) -> list[tuple]:
    """Odklidí zbytky svislých čar: osamělý znak ležící na čáře zahodí, u slova hned za čárou uřízne
    úvodní uvozovku nebo závorku."""
    if not vert:
        return raw
    out = []
    for t, x0, y0, x1, y1 in raw:
        ux0, ux1, mid = x0 / k, x1 / k, (y0 + y1) / 2 / k
        near = [v[0] for v in vert if v[1] <= mid <= v[2] and ux0 - 14 <= v[0] <= ux1 + 6]
        if near and len(t.strip(PUNCT)) <= 1 and any(ux0 - 3 <= x <= ux1 + 3 for x in near):
            continue                                               # znak leží přímo na čáře
        if near and any(x <= ux0 + 10 for x in near):
            t = t.lstrip("“‘'\"([|!¦") or t
        out.append((t, x0, y0, x1, y1))
    return out


def fix_units(tok: str) -> tuple[str, bool]:
    """Opraví typické chyby čtení jednotek: mmol/1 → mmol/l, umol → µmol, 1079/1 → 10^9/l.
    Vrací (text, je oprava nejistá?). První dvě jsou jednoznačné, třetí se označí ke kontrole."""
    core = tok.rstrip(".,;:)")
    tail = tok[len(core):]
    m = POWER.fullmatch(core)
    if m:
        return f"10^{m.group(1)}/l" + tail, True
    new = re.sub(r"^((?:[A-Za-zµ]+)(?:/[A-Za-z]+)*)/[1|!\]I]$", r"\1/l", core)   # „l“ na konci jednotky čtené jako 1 | ! ] I
    new = re.sub(r"^u(mol|kat)(?=/|$)", r"µ\1", new)
    new = re.sub(r"^u([gl])/", r"µ\1/", new)
    new = re.sub(r"^m[l1|]U(?=/|$)", "mIU", new)
    if re.fullmatch(r"[mµnp]?(?:mol|kat|g|IU)/", new):             # utržené „l“: jednotka končí lomítkem
        return new + "l" + tail, True
    if re.fullmatch(r"[mµnp]?(?:mol|kat)!", new):                  # „/l“ slité do vykřičníku
        return new[:-1] + "/l" + tail, True
    return new + tail, False


def suspicious(tok: str) -> bool:
    """Tvar slova, který v běžném textu bývá chybou čtení (g/1 místo g/l, 1079/1., znaky z čar tabulky)."""
    t = tok.strip(PUNCT)
    if not t or re.fullmatch(r"10\^\d+/l", t):
        return False
    if ODD.search(t) or re.search(r"/1$", t) or re.search(r"[A-Za-zÀ-ž][0-9][A-Za-zÀ-ž]", t):
        return True
    if len(t) >= 6 and t[0].islower() and any(t[i].isupper() and t[i - 2:i].islower() and t[i + 1].islower()
                                               for i in range(2, len(t) - 1)):
        return True                                                # velké písmeno uvnitř slova („verteLrogenni“, ne „MultiSport“)
    has_d, has_a = any(c.isdigit() for c in t), any(c.isalpha() for c in t)
    if has_d and re.fullmatch(r"\d{3,}[a-zà-ž]", t) and t[-1] not in UNIT_1:
        return True                                                # rok nebo částka slitá s předložkou („2026v“)
    return has_d and has_a and not MIXED_OK.match(t)


def plausibility(texts: list[str]) -> int:
    """Počet slov, která vypadají jako slova (písmena se samohláskou) – pro volbu otočení a pro semafor."""
    return sum(1 for t in texts if WORDLIKE.match(t.strip(PUNCT)) and VOWEL.search(t))


def quality(texts: list[str]) -> int:
    """Kolik „skutečného čtení“ je v textu: délky slov od čtyř písmen a dobře utvořená čísla. Nesmysl ze špatně
    otočené stránky dává hlavně jedno- a dvoupísmenné útržky, takže skóre má nízké."""
    score = 0
    for t in texts:
        t = t.strip(PUNCT)
        if len(t) >= 4 and WORDLIKE.match(t) and VOWEL.search(t):
            score += len(t)
        elif re.fullmatch(r"\d+[.,]\d+(?:-\d+[.,]\d+)?|\d{2,}(?:-\d{2,})?", t):
            score += 3
    return score


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _stamp_words(gray: Image.Image, mask: Image.Image, box, lang: str, eng: str, place) -> list:
    """Přečte jedno razítko: jen body s barevným inkoustem, vlastní sklon, drobné písmo zvětšit."""
    wide = mask.crop(box).filter(ImageFilter.MaxFilter(5))
    crop = ImageOps.autocontrast(Image.composite(gray.crop(box), Image.new("L", wide.size, 255), wide), cutoff=(1, 0))
    a = im.skew_angle(ImageOps.invert(mask.crop(box)), limit=30.0)[0]
    if a:
        crop = crop.rotate(a, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    zoom = 2 if crop.height < 240 else 1
    if zoom > 1:
        crop = crop.resize((crop.width * zoom, crop.height * zoom), Image.Resampling.BICUBIC)
    cx, cy = place((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    ox, oy = cx - crop.width / zoom / 2, cy - crop.height / zoom / 2
    out = []
    for t, x0, y0, x1, y1 in read(crop, lang, eng):
        if len(t) > 1:
            fl = {"číslo"} if NUM.search(t) else set()
            out.append(Word(t, ox + x0 / zoom, oy + y0 / zoom, ox + x1 / zoom, oy + y1 / zoom, "razítko", fl))
    return out


def _one(rgb: Image.Image, gray: Image.Image, work_dpi: float, lang: str, careful: bool, engs: tuple,
         quarter: int, angle: float) -> PageResult:
    """Jedno přečtení vyrovnané stránky v daném otočení (čtvrtotáčky + sklon)."""
    turns, notes = [], []
    if quarter:
        w1, h1 = gray.size
        rgb, gray = im.quarter(rgb, quarter), im.quarter(gray, quarter)
        turns.append((float(quarter), w1, h1, *gray.size))
        notes.append(f"stránka byla otočená o {quarter}°")
    strict = im.color_mask(rgb)                                    # kde razítka jsou (barevnost; tmavý text s nádechem ne)
    mask = im.ink_mask(rgb)                                        # čím jsou nakreslená: i bledé a rozmazané tahy
    stamp_boxes = []
    frac = sum(strict.resize((64, 64), im.BOX).tobytes()) / (64 * 64 * 255)
    flat = gray
    if 0.0005 < frac < 0.12:
        stamp_boxes = [b for b in im.blobs(strict) if (b[2] - b[0]) * (b[3] - b[1]) < 0.25 * gray.width * gray.height]
        if stamp_boxes:
            flat = gray.copy()                                     # barevný inkoust z hlavního čtení vymazat
            for b in stamp_boxes:
                part = mask.crop(b).filter(ImageFilter.MaxFilter(3))
                flat.paste(ImageChops.lighter(gray.crop(b), part), b[:2])
    _trace("razitka", boxes=list(stamp_boxes), mask=mask.copy(), img=flat.copy())
    w1, h1 = flat.size
    if angle:
        flat = flat.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
        turns.append((angle, w1, h1, *flat.size))
        notes.append(f"sken byl nakloněný o {abs(angle):.1f}°".replace(".", ","))
    elif flat is gray:
        flat = gray.copy()
    _trace("sklon", angle=angle, quarter=quarter, img=flat.copy())
    grids = im.table_grids(flat)
    before = flat.copy() if TRACE is not None else None
    vert = im.erase_rules(flat)
    if TRACE is not None:
        _trace("linky", before=before, img=flat.copy(), grids=grids)
    fillers = _erase_fillers(flat)
    if fillers:
        notes.append(f"pomlčkové výplně vymazány před čtením: {fillers}")
    phase("čtu text")
    raw = _tighten(_clean(read(flat, lang, engs[0]), vert), flat)   # rámečky zúžené na pruh inkoustu: podle nich se páruje
    _trace("cteni1", words=list(raw), engine=engs[0], img=flat.copy())
    votes: dict[int, tuple] = {}
    flag = "nestabilní"
    if careful and raw:
        second = None
        phase("kontrolní čtení" + (" (Windows OCR)" if len(engs) > 1 and engs[1] == "win" else ""))
        if len(engs) > 1:                                          # druhý motor čte nezávisle; když selže, kontroluje se měřítkem
            try:
                second = _clean(read(flat, lang, engs[1]), vert)
            except Exception as e:
                notes.append(f"druhý motor ({engs[1]}) selhal: {str(e)[:80]}")
            if not second:
                second, engs = None, engs[:1]
        if second is not None:
            off = len(vote.compare(raw, second, strict=True))
            if off > CROSS_LIMIT * len(raw):                       # motory se rozcházejí plošně: jiný jazyk nebo dělení slov
                notes.append(f"druhý motor ({engs[1]}) se s prvním rozchází u {off / len(raw):.0%} slov – nepoužit")
                second, engs = None, engs[:1]
            else:
                flag = "neshoda"
                _trace("cteni2", words=list(second), engine=engs[1], scale=1.0)
        if second is None:
            k2 = 0.8
            small = flat.resize((round(flat.width * k2), round(flat.height * k2)), Image.Resampling.LANCZOS)
            second = [(t, x0 / k2, y0 / k2, x1 / k2, y1 / k2)
                      for t, x0, y0, x1, y1 in _tighten(_clean(read(small, lang, engs[0]), vert, k2), small)]
            _trace("cteni2", words=list(second), scale=k2)
        pre = vote.compare(raw, second)
        phase(f"rozhodčí čtení: {len(pre)} sporných slov a všechna čísla")
        nums = {i for i, w in enumerate(raw) if NUM.search(w[0])}
        votes = vote.decide(raw, second, flat, lambda img: read(img, lang, engs[0]), bad=pre, always=nums)
        _trace("neshody", bad={i: v[2] for i, v in votes.items() if v[0] == "sporné"}, votes=dict(votes))
    pt = 72.0 / work_dpi
    words = []
    lex = ocr_lex.words(lang, tessdata_dir()) if careful and LEX != "ne" else None
    main_lex = ocr_lex.words(lang.split("+")[0], tessdata_dir()) if lex else None
    for i, (t, x0, y0, x1, y1) in enumerate(raw):
        fl, alt = set(), ""
        if i in votes:                                             # rozhodlo třetí čtení (ocr_vote, D-044)
            verdict, new, other = votes[i]
            if verdict == "ok":
                t = new
            elif verdict == "oprava":
                t, alt = new, other
                if NUM.search(new):
                    fl.add("opraveno")                             # číslo opravené většinou čtení: ke kontrole
            else:
                fl.add(flag)
                alt = other
        fixed, unsure = fix_units(t)
        if alt and fix_units(alt)[0].strip(PUNCT) == fixed.strip(PUNCT):
            fl.discard(flag)                                       # po opravě jednotek se obě čtení shodují
            alt = ""
        if fixed != t:
            alt, t = alt or t, fixed
            if unsure:
                fl.add("opraveno")
        if suspicious(t):
            fl.add("podezřelé")
        if NUM.search(t):
            fl.add("číslo")
        if lex and not fl & UNSURE and not NUM.search(t):
            why, other = ocr_lex.check(t, lex, main_lex)           # čtení se shodla, ale takové slovo čeština nezná
            fl.update([why] if why else [])
            alt = other or alt
        words.append(Word(t, x0 * pt, y0 * pt, x1 * pt, y1 * pt, "text", fl, alt))
    res = PageResult(words, (flat.width * pt, flat.height * pt), turns, pt, [], 0, notes, engs if careful else engs[:1])
    res.tables = [{"ys": [y * pt for y in ys], "xs": [x * pt for x in xs]} for ys, xs in grids]

    def place(x, y):                                              # bod před narovnáním → bod narovnaného rámce
        if not angle:
            return x, y
        r = math.radians(angle)
        dx, dy = x - w1 / 2, y - h1 / 2
        return dx * math.cos(r) + dy * math.sin(r) + flat.width / 2, -dx * math.sin(r) + dy * math.cos(r) + flat.height / 2

    seen = [w[1:] for w in raw]
    for box in stamp_boxes:
        cx, cy = place((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        hw, hh = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
        seen.append((cx - hw, cy - hh, cx + hw, cy + hh))
    res.unread = im.unread_share(flat, seen)
    if res.unread > 0.015:
        notes.append(f"část stránky ({res.unread:.0%}) vypadá jako text, ale nepřečetla se")
    for box in stamp_boxes:
        res.stamps += 1
        sw = _stamp_words(gray, mask, box, lang, engs[0], place)
        _trace("razitko_text", box=box, words=[(w.text, w.x0, w.y0, w.x1, w.y1) for w in sw])
        for w in sw:
            w.x0, w.y0, w.x1, w.y1 = w.x0 * pt, w.y0 * pt, w.x1 * pt, w.y1 * pt
            words.append(w)
    _trace("hotovo", pt=pt, words=[(w.text, w.x0 / pt, w.y0 / pt, w.x1 / pt, w.y1 / pt, w.kind, w.uncertain, w.alt) for w in words])
    if res.stamps:
        notes.append(f"barevná razítka nebo podpisy: {res.stamps} (čteno zvlášť, vždy ke kontrole)")
    return res


def _tighten(raw: list[tuple], gray: Image.Image) -> list[tuple]:
    """Slova s rámečkem přes dva řádky (Tesseract spojil řádky formuláře s velkými mezerami, MuPDF dává slovům výšku
    celého spojeného řádku) posadí do řádku, kde mají inkoust: ze svislých pruhů inkoustu v rámečku vybere ten, jehož
    inkoust nepřetéká přes okraj rámečku (to je delší slovo souseda) a pokrývá nejvíc šířky slova, a rámeček slova vystředí
    na něj (výška zůstane běžná). Na fotkách výplatních pásek takových slov bylo 14–28 na stranu a řádky se míchaly
    („Tarif“ s „Příplatek“); samotné pokrytí na Windows (Arial) vybralo souseda, který šířku slova pokryl celou."""
    if len(raw) < 5:
        return raw
    hs = sorted(w[4] - w[2] for w in raw)
    med = hs[len(hs) // 2]
    out = []
    for t, x0, y0, x1, y1 in raw:
        if y1 - y0 <= 1.4 * med or x1 - x0 < 3:
            out.append((t, x0, y0, x1, y1))
            continue
        box = (int(x0), int(y0), int(x1) + 1, int(y1) + 1)
        ink = gray.crop(box).point(lambda v: 255 if v < 128 else 0)
        w, h = ink.size
        rows = ink.resize((1, h), im.BOX).tobytes()
        bands, start = [], None
        for y in range(h + 1):
            on = y < h and rows[y] > 3
            if on and start is None:
                start = y
            elif not on and start is not None:
                if y - start >= 0.3 * med:
                    bands.append((start, y))
                start = None
        if len(bands) < 2:
            out.append((t, x0, y0, x1, y1))
            continue
        edge = max(2, int(0.15 * med))
        left = gray.crop((max(0, int(x0) - edge - 2), box[1], max(0, int(x0) - 2), box[3])).point(lambda v: 255 if v < 128 else 0)
        right = gray.crop((min(gray.width, box[2] + 2), box[1], min(gray.width, box[2] + edge + 2), box[3])).point(
            lambda v: 255 if v < 128 else 0)

        def spills(b):                                             # inkoust těsně za okrajem rámečku v řádcích pruhu
            return any(side.width and side.crop((0, b[0], side.width, b[1])).getbbox() for side in (left, right))

        best = max(bands, key=lambda b: (not spills(b),
                                         sum(1 for c in ink.crop((0, b[0], w, b[1])).resize((w, 1), im.BOX).tobytes() if c)))
        mid = y0 + (best[0] + best[1]) / 2
        out.append((t, x0, mid - med / 2, x1, mid + med / 2))
    return out


def _erase_fillers(gray: Image.Image) -> int:
    """Pomlčkové výplně notářských zápisů a smluv („Za druhé: ------“) pryč, jinak se čtou jako „mmm eeen“."""
    if not has_cv():                                               # bez numpy a OpenCV se čte jako dřív
        return 0
    from . import ocr_clean
    if TRACE is not None:
        _trace("vyplne", runs=ocr_clean.dash_runs(gray))
    return ocr_clean.erase_dash_runs(gray)


def looks_bad(res: PageResult) -> bool:
    """Vypadá čtení jako nesmysl (špatně otočená stránka)?"""
    words = [w for w in res.words if w.kind == "text"]
    alpha = [w.text.strip(PUNCT) for w in words if not any(c.isdigit() for c in w.text)]
    alpha = [t for t in alpha if t]
    if len(words) < 8 or len(alpha) < 4:
        return True
    if sum(len(t) for t in alpha) < 3.2 * len(alpha) or plausibility(alpha) < 0.5 * len(alpha):
        return True
    if sum(1 for t in alpha if any(x.islower() and y.isupper() for x, y in zip(t, t[1:]))) > 0.12 * len(alpha):   # „UOJeTo“
        return True
    return sum(w.uncertain for w in words) > 0.3 * len(words)


def _pick(rgb: Image.Image, gray: Image.Image, work_dpi: float, cands: list[tuple[int, float]], lang: str, eng: str) -> int:
    """Které otočení dává nejvíc skutečného čtení? Zkouší se na výřezu ze středu potištěné plochy (čtvrtina plochy)."""
    x0, y0, x1, y1 = im.ink_box(gray)
    if x1 - x0 > 1200 and y1 - y0 > 1200:
        dx, dy = (x1 - x0) // 4, (y1 - y0) // 4
        box = (x0 + dx, y0 + dy, x1 - dx, y1 - dy)
        rgb, gray = rgb.crop(box), gray.crop(box)
    best, best_score = cands[0][0], -1
    for q, a in cands:
        res = _one(rgb, gray, work_dpi, lang, False, (eng,), q, a)
        score = quality([w.text for w in res.words if w.kind == "text"])
        if score > best_score:
            best, best_score = q, score
    return best


def recognize_image(rgb: Image.Image, src_dpi: float, *, lang: str | None = None, careful: bool = True,
                    engs: tuple | None = None, fixed: bool = False) -> PageResult:
    """Rozpozná jednu stránku danou jako obrázek. careful=True čte dvakrát (jiným měřítkem, nebo druhým motorem,
    je-li k dispozici) a označí slova, na kterých se čtení neshodnou. fixed=True nehledá sklon ani otočení."""
    engs = tuple(engs or engines())
    if not engs:
        raise RuntimeError("Chybí jazyková data pro OCR (složka ocr/tessdata).")
    lang = lang or default_lang()
    rgb = rgb.convert("RGB")
    if im.bilevel(rgb.convert("L")):
        rgb = rgb.filter(ImageFilter.MedianFilter(3))             # černobílá kopie: odstranit zrnění
    k = DPI / max(src_dpi, 1.0) if src_dpi < 250 else 1.0
    if k > 1.0:
        rgb = rgb.resize((round(rgb.width * k), round(rgb.height * k)), Image.Resampling.BICUBIC)
    work_dpi = src_dpi * k
    _trace("vstup", img=rgb.copy())
    rgb, gray = im.normalize(rgb)
    _trace("svetlo", img=rgb.copy())
    if fixed:
        return _one(rgb, gray, work_dpi, lang, careful, engs, 0, 0.0)
    (a0, s0), (a90, s90) = im.skew_angle(gray), im.skew_angle(im.quarter(gray, 90))
    if s90 <= 1.3 * s0:                                            # řádky nejspíš běží vodorovně
        res = _one(rgb, gray, work_dpi, lang, careful, engs, 0, a0)
        if not looks_bad(res):
            return res
        phase("text nedává smysl: zkouším stránku otočit")
        q = _pick(rgb, gray, work_dpi, [(0, a0), (180, a0), (90, a90), (270, a90)], lang, engs[0])
        return res if q == 0 else _one(rgb, gray, work_dpi, lang, careful, engs, q, a0 if q == 180 else a90)
    phase("stránka leží na boku: hledám, kterým směrem ji otočit")
    q = _pick(rgb, gray, work_dpi, [(90, a90), (270, a90), (0, a0), (180, a0)], lang, engs[0])   # stránka nejspíš leží na boku
    return _one(rgb, gray, work_dpi, lang, careful, engs, q, a0 if q in (0, 180) else a90)


def recognize_page(page: pymupdf.Page, *, lang: str | None = None, careful: bool = True, engs: tuple | None = None) -> PageResult:
    """Vykreslí stránku ve 300 DPI (velké formáty méně) a rozpozná ji. Na stránce, která už text má,
    čte jen to, co je navíc v obrázcích (slova překrývající existující text zahodí). Přečtená slova ohlásí
    (událost „slova“: rámečky na zobrazené stránce a nejistota) pro čtecí rámeček v okně."""
    res = _recognize_page(page, lang=lang, careful=careful, engs=engs)
    if PHASE is not None:
        PHASE("slova", boxy=[[*word_box(res, w), int(w.uncertain)] for w in res.words])
    return res


def word_box(res: PageResult, w: Word) -> list[float]:
    """Obdélník slova v souřadnicích zobrazené stránky (pro skok na místo, výřez obrazu a čtecí rámeček)."""
    pts = [res.to_page(x, y) for x, y in ((w.x0, w.y0), (w.x1, w.y0), (w.x1, w.y1), (w.x0, w.y1))]
    return [round(v, 1) for v in (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))]


def _recognize_page(page: pymupdf.Page, *, lang, careful, engs) -> PageResult:
    w_in, h_in = page.rect.width / 72, page.rect.height / 72
    dpi = DPI if w_in * h_in * DPI * DPI <= 40e6 else int((40e6 / (w_in * h_in)) ** 0.5)
    have = [pymupdf.Rect(w[:4]) for w in page.get_text("words")]
    if len(have) < 5 and has_cv():                                 # fotka dokumentu (D-040) potřebuje OpenCV
        photo = _photo(page, lang=lang, careful=careful, engs=engs)
        if photo is not None:
            return photo
    src = _scan_dpi(page) or dpi
    pix = page.get_pixmap(dpi=round(min(dpi, src)) if src < 250 else dpi, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    res = recognize_image(img, pix.width / w_in, lang=lang, careful=careful, engs=engs, fixed=len(have) >= 5)
    if len(have) >= 5:
        keep = []
        for w in res.words:
            c = pymupdf.Point((w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2)
            if not any(r.contains(c) for r in have):
                keep.append(w)
        res.words = keep
        res.notes.append("stránka už text má; přečteno jen to, co je navíc v obrázcích")
    return res


def _photo(page: pymupdf.Page, *, lang, careful, engs) -> PageResult | None:
    """Fotka dokumentu (D-040): obrázek i s otočením, jak je na stránce, narovnaný list. Obyčejný sken → None."""
    from . import ocr_photo
    canvas = ocr_photo.page_canvas(page)
    if canvas is not None:
        img, src_dpi, canvas_to_page = canvas
    else:
        src = _scan_dpi(page)
        if not src:
            return None
        thumb = page.get_pixmap(dpi=24, alpha=False)                   # nejdřív levně: je to vůbec fotka?
        if not ocr_photo.looks_like_photo(Image.frombytes("RGB", (thumb.width, thumb.height), thumb.samples)):
            return None
        pix = page.get_pixmap(dpi=round(min(src, 600)), alpha=False)
        img, src_dpi = Image.frombytes("RGB", (pix.width, pix.height), pix.samples), pix.width / (page.rect.width / 72)
        k0 = 72 / src_dpi

        def canvas_to_page(x, y):
            return page.rect.x0 + x * k0, page.rect.y0 + y * k0
    phase("hledám list na fotce a rovnám ho")
    sheet = ocr_photo.straighten(img)
    if sheet is None:
        if canvas is None:
            return None
        sheet_img, sheet_dpi, back = img, src_dpi, (lambda x, y: (x, y))   # pootočený sken: jen umístění
    else:
        sheet_img, sheet_dpi, back = sheet
    res = recognize_image(sheet_img, sheet_dpi, lang=lang, careful=careful, engs=engs)
    k = sheet_dpi / 72

    def unwarp(x: float, y: float) -> tuple[float, float]:
        return canvas_to_page(*back(x * k, y * k))
    res.unwarp = unwarp
    if sheet is not None:
        res.notes.insert(0, "fotka: list nalezen a narovnán (perspektiva)")
    return res


def _scan_dpi(page: pymupdf.Page) -> float | None:
    """Rozlišení skenu, když stránku tvoří jeden obrázek přes celou plochu (jinak None).
    Takový sken se čte ve vlastním rozlišení a zvětšuje se až po vyčištění – dvojí převzorkování by ho rozmazalo."""
    imgs = page.get_images(full=True)
    if len(imgs) != 1:
        return None
    try:
        rects = page.get_image_rects(imgs[0][0])
    except Exception:
        return None
    if len(rects) != 1 or abs(rects[0] & page.rect) < 0.9 * abs(page.rect):
        return None
    return 72 * math.sqrt(imgs[0][2] * imgs[0][3] / abs(rects[0])) if abs(rects[0]) > 0 else None
