"""Zkušební „skeny“ pro měření OCR: 5 druhů dokumentů × 2 písma × 12 způsobů poškození = 120 případů.
Všechno je vymyšlené a u všeho je znám přesný text (věty, buňky tabulek, razítko). Jen Pillow + numpy."""
from __future__ import annotations

import io
import math
from dataclasses import dataclass, field

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

BLUE, RED = (0.10, 0.20, 0.75), (0.80, 0.10, 0.15)
FONTS = {"patkové": "serif", "bezpatkové": "sans-serif"}


@dataclass
class Truth:
    lines: list = field(default_factory=list)      # text v pořadí čtení (řádky/odstavce)
    tables: list = field(default_factory=list)     # [(linkovaná?, [[buňky]])]
    stamp: str = ""

    def text(self) -> str:
        return "\n".join(self.lines)


class Sheet:
    """Stránka A4, na kterou se píše shora dolů a která si pamatuje, co na ní je."""

    def __init__(self, family: str, pt: float = 11):
        self.doc = pymupdf.open()
        self.page = self.doc.new_page()
        self.family, self.pt, self.y, self.truth = family, pt, 50.0, Truth()

    def _css(self, pt):
        return f"body{{font-family:{self.family};font-size:{pt}pt;margin:0}} p{{margin:0}}"

    def para(self, text: str, x0=55, x1=540, pt=None, bold=False, record=True) -> None:
        pt = pt or self.pt
        html = f"<p>{'<b>' if bold else ''}{text}{'</b>' if bold else ''}</p>"
        rect = pymupdf.Rect(x0, self.y, x1, 800)
        spare, _scale = self.page.insert_htmlbox(rect, html, css=self._css(pt), scale_low=1)
        self.y = 800 - spare + pt * 0.7
        if record:
            self.truth.lines.append(text)

    def cell(self, rect, text, pt=None) -> None:
        self.page.insert_htmlbox(pymupdf.Rect(rect), f"<p>{text}</p>", css=self._css(pt or self.pt), scale_low=1)

    def table(self, rows: list[list[str]], widths: list[float], ruled: bool, x0=55, row_h=None) -> None:
        row_h = row_h or self.pt * 1.75
        xs = [x0]
        for w in widths:
            xs.append(xs[-1] + w)
        top = self.y
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                self.cell((xs[c] + 4, top + r * row_h + 2.5, xs[c + 1] - 2, top + (r + 1) * row_h + 4), text)
        if ruled:
            for r in range(len(rows) + 1):
                self.page.draw_line((xs[0], top + r * row_h), (xs[-1], top + r * row_h), width=0.7)
            for x in xs:
                self.page.draw_line((x, top), (x, top + len(rows) * row_h), width=0.7)
        self.y = top + len(rows) * row_h + self.pt
        self.truth.tables.append((ruled, rows))
        self.truth.lines.extend(" ".join(row) for row in rows)

    def stamp(self, lines: list[str], at, angle: float, color=BLUE, frame=True) -> None:
        pivot = pymupdf.Point(at)
        m = pymupdf.Matrix(1, 1).prerotate(angle)
        tw = pymupdf.TextWriter(self.page.rect, color=color)
        font = pymupdf.Font("helv")
        for i, text in enumerate(lines):
            tw.append((at[0], at[1] + i * 13), text, font=font, fontsize=10)
        tw.write_text(self.page, morph=(pivot, m))
        if frame:
            width = max(font.text_length(t, 10) for t in lines)
            self.page.draw_rect(pymupdf.Rect(at[0] - 8, at[1] - 16, at[0] + width + 8, at[1] + 13 * len(lines) - 4),
                                color=color, width=1.3, morph=(pivot, m))
        self.truth.stamp = " ".join(lines)

    def scribble(self, at, color=BLUE) -> None:
        x, y = at
        pts = [(x + i * 9, y + (14 if i % 2 else -12) * math.sin(i * 1.3 + 0.5) - i) for i in range(12)]
        self.page.draw_polyline(pts, color=color, width=1.4)


# ---------- pět druhů dokumentů ----------
def zprava(family: str) -> Sheet:
    s = Sheet(family)
    s.para("Propouštěcí zpráva (ukázka)", pt=15, bold=True)
    s.para("Pacient: Vzorový Jan, ročník 1970. Přijat 12. 3. 2026 pro bolesti na hrudi trvající přibližně čtyři hodiny, "
           "bez propagace, s nauzeou. Při přijetí oběhově stabilní, TK 138/84 mmHg, tep 76/min, saturace 97 %. "
           "EKG: sinusový rytmus, bez čerstvých ložiskových změn. Opakovaně troponin v normě.")
    s.para("Doporučení: pokračovat v zavedené léčbě, kontrola u praktického lékaře do 14 dnů, při obtížích dříve. "
           "Užívá: lék A 5 mg 1-0-0, lék B 20 mg 0-0-1, lék C 100 mg 1-0-0. Dieta šetřící, dostatek tekutin.")
    s.table([["Vyšetření", "Výsledek", "Jednotka", "Referenční mez"], ["Glukóza", "5,4", "mmol/l", "3,9-5,6"],
             ["Kreatinin", "88", "µmol/l", "64-104"], ["Draslík", "4,31", "mmol/l", "3,5-5,1"],
             ["Sodík", "141", "mmol/l", "136-145"], ["CRP", "2,7", "mg/l", "0-5"], ["Hemoglobin", "147", "g/l", "135-175"],
             ["Leukocyty", "6,82", "10^9/l", "4,0-10,0"], ["Cholesterol", "5,13", "mmol/l", "2,9-5,0"]],
            [120, 80, 80, 110], ruled=True)
    s.para("Závěr: nekardiální bolest na hrudi, příčina nejspíše vertebrogenní. Zvýrazněné hodnoty zkontrolovat. "
           "Číslo jednací 2026/004718, pojišťovna 111, telefon 555 123 111.")
    s.stamp(["MUDr. Jana Zkušební", "interní oddělení", "IČP 12345678"], (350, s.y + 40), -8)
    return s


def laborator(family: str) -> Sheet:
    s = Sheet(family, 10)
    s.para("Laboratorní výsledky – biochemie a krevní obraz", pt=13, bold=True)
    s.para("Vzorek č. 26-118 407, odběr 3. 11. 2026 v 7:45, přijato 8:20, vydáno 3. 11. 2026 v 13:10.")
    rows = [["Analyt", "Výsledek", "Jednotka", "Meze", "Hodnocení"]]
    data = [("Urea", "5,8", "mmol/l", "2,8-8,1", ""), ("Kyselina močová", "412", "µmol/l", "202-417", ""),
            ("Bilirubin celkový", "14,2", "µmol/l", "3-21", ""), ("ALT", "0,71", "µkat/l", "0,17-0,83", ""),
            ("AST", "0,52", "µkat/l", "0,17-0,85", ""), ("GGT", "1,34", "µkat/l", "0,14-1,10", "zvýšeno"),
            ("ALP", "1,18", "µkat/l", "0,66-2,20", ""), ("Triacylglyceroly", "2,06", "mmol/l", "0,45-1,70", "zvýšeno"),
            ("HDL cholesterol", "1,09", "mmol/l", "1,00-2,10", ""), ("LDL cholesterol", "3,47", "mmol/l", "1,20-3,00", "zvýšeno"),
            ("Erytrocyty", "4,96", "10^12/l", "4,00-5,80", ""), ("Hematokrit", "0,438", "1", "0,400-0,500", ""),
            ("Trombocyty", "231", "10^9/l", "150-400", ""), ("Glykovaný hemoglobin", "39", "mmol/mol", "20-42", ""),
            ("TSH", "1,870", "mIU/l", "0,270-4,200", ""), ("Vitamin D", "48,3", "nmol/l", "75-250", "sníženo")]
    rows += [list(r) for r in data]
    s.table(rows, [140, 70, 75, 95, 85], ruled=True)
    s.para("Hodnoty mimo referenční meze jsou označeny ve sloupci Hodnocení. Výsledky se vztahují pouze k dodanému vzorku. "
           "Laboratoř je vymyšlená; kontakt 800 123 456, linka 27.", pt=7.5)
    return s


def dopis(family: str) -> Sheet:
    s = Sheet(family)
    s.para("Vyúčtování služeb č. 2026-0931", pt=14, bold=True)
    s.para("Odběratel: Zkušební družstvo Lípa, Dlouhá 17, 110 00 Praha 1. Datum vystavení 28. 10. 2026, "
           "splatnost 11. 11. 2026, variabilní symbol 20260931.")
    s.para("Vážení, zasíláme vyúčtování za říjen. Částky jsou uvedeny v korunách včetně daně. Případné nesrovnalosti "
           "nám prosím sdělte do deseti dnů, jinak budeme vyúčtování považovat za odsouhlasené.")
    s.table([["Položka", "Množství", "Cena", "Celkem"], ["Úklid společných prostor", "4", "1 250,00", "5 000,00"],
             ["Odvoz odpadu", "2", "890,50", "1 781,00"], ["Revize hasicích přístrojů", "6", "145,00", "870,00"],
             ["Výměna žárovek", "12", "38,90", "466,80"], ["Zimní údržba chodníku", "1", "2 300,00", "2 300,00"],
             ["Drobný materiál", "1", "317,40", "317,40"]], [210, 80, 90, 90], ruled=False)
    s.para("Celkem k úhradě: 10 735,20 Kč. Úhradu proveďte na účet uvedený ve smlouvě. Děkujeme za spolupráci.")
    s.para("S pozdravem Zkušební správa domů, provozovna Žižkov, telefon 222 333 444.")
    return s


def letak(family: str) -> Sheet:
    s = Sheet(family, 10)
    s.para("Poučení před vyšetřením", pt=15, bold=True)
    top = s.y
    left = ["Vyšetření probíhá nalačno. Večer před ním snězte jen lehké jídlo a po půlnoci už nejezte.",
            "Ráno smíte vypít nejvýše 200 ml neslazené vody. Pravidelné léky užijte až po vyšetření, pokud lékař neurčí jinak.",
            "S sebou vezměte průkaz pojištěnce, seznam léků a zprávy z posledních dvou let."]
    right = ["Samotné vyšetření trvá 20 až 30 minut. Poté zůstanete asi hodinu pod dohledem sestry.",
             "V den vyšetření neřiďte auto ani kolo. Domů vás musí doprovodit dospělá osoba.",
             "Při teplotě nad 38 °C, zvracení nebo silné bolesti volejte ihned oddělení na čísle 555 000 111."]
    for t in left:
        s.para(t, 55, 285)
    bottom, s.y = s.y, top
    for t in right:
        s.para(t, 310, 540, record=False)
    s.truth.lines.extend(right)
    s.y = max(bottom, s.y) + 6
    s.para("Dotazy zodpovíme v pracovní dny od 7:00 do 15:30. Tento leták je pouze ukázka pro zkoušku čtení.")
    return s


def formular(family: str) -> Sheet:
    s = Sheet(family)
    s.para("Potvrzení o účasti na kurzu", pt=15, bold=True)
    s.table([["Jméno a příjmení:", "Vzorová Marie"], ["Datum narození:", "5. 9. 1984"], ["Číslo průkazu:", "4471 0092 3318"],
             ["Název kurzu:", "První pomoc pro veřejnost"], ["Rozsah:", "16 hodin"], ["Termín:", "14.-15. 11. 2026"],
             ["Výsledek testu:", "47 bodů z 50"]], [150, 300], ruled=False, row_h=21)
    s.para("Účastnice absolvovala kurz v plném rozsahu a složila závěrečný test. Potvrzení se vydává na vlastní žádost "
           "a platí 24 měsíců ode dne vystavení.")
    s.para("Organizátor neodpovídá za použití potvrzení k jiným účelům. Údaje jsou vymyšlené a slouží jen ke zkoušce "
           "rozpoznávání textu; evidenční číslo 77/2026/K, vystaveno 16. 11. 2026 v Praze.", pt=8)
    s.stamp(["VZOROVÉ ŠKOLICÍ STŘEDISKO", "Praha 3, IČ 87654321"], (300, s.y + 45), 6, color=RED)
    s.scribble((120, s.y + 50))
    return s


KINDS = {"zpráva s tabulkou a razítkem": zprava, "laboratorní list (velká tabulka)": laborator,
         "vyúčtování (tabulka bez linek)": dopis, "leták ve dvou sloupcích": letak, "potvrzení (pole, razítko, podpis)": formular}


# ---------- poškození ----------
def _render(doc, dpi: int) -> Image.Image:
    pix = doc[0].get_pixmap(dpi=dpi, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _rot(img: Image.Image, deg: float, fill=(255, 255, 255)) -> Image.Image:
    return img.rotate(deg, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=fill)


def _noise(img: Image.Image, sigma: float, rng) -> Image.Image:
    a = np.asarray(img).astype(np.int16)
    return Image.fromarray(np.clip(a + rng.normal(0, sigma, a.shape), 0, 255).astype(np.uint8))


def _jpeg(img: Image.Image, q: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=q)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def d_clean(doc, rng):
    return _render(doc, 300), 300


def d_150(doc, rng):
    return _jpeg(_render(doc, 150), 55), 150


def d_100(doc, rng):
    return _render(doc, 100).convert("L").convert("RGB"), 100


def d_skew3(doc, rng):
    return _noise(_rot(_render(doc, 200), 3), 6, rng), 200


def d_skew11(doc, rng):
    return _rot(_render(doc, 200), -11), 200


def d_side(doc, rng):
    return _rot(_rot(_render(doc, 200), 1.5), 90), 200


def d_photo(doc, rng):
    """Focení mobilem: perspektiva, nerovnoměrné světlo, lehké rozostření, stůl kolem papíru."""
    img = _render(doc, 200)
    w, h = img.size
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    dst = [(w * .04, h * .02), (w * .97, h * .05), (w * .93, h * .98), (w * .02, h * .95)]
    rows = []
    for (x, y), (u, v) in zip(dst, src):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    coef = np.linalg.solve(np.array(rows, float), np.array([c for p in src for c in p], float))
    out = img.transform((w, h), Image.Transform.PERSPECTIVE, tuple(coef), Image.Resampling.BICUBIC, fillcolor=(190, 185, 175))
    yy, xx = np.mgrid[0:h, 0:w]
    light = 0.62 + 0.38 * (xx / w * 0.6 + yy / h * 0.4)
    out = Image.fromarray(np.clip(np.asarray(out) * light[..., None], 0, 255).astype(np.uint8))
    return out.filter(ImageFilter.GaussianBlur(1.1)), 200


def d_copy(doc, rng):
    """Kopie kopie: rozostřit, tvrdě prahovat (písmo ztuční a slévá se), zrnění „sůl a pepř“."""
    g = np.asarray(_render(doc, 200).convert("L").filter(ImageFilter.GaussianBlur(0.9))).copy()
    bw = np.where(g < 175, 0, 255).astype(np.uint8)
    salt = rng.random(bw.shape)
    bw[salt < 0.004] = 0
    bw[salt > 0.997] = 255
    return Image.fromarray(bw).convert("RGB"), 200


def d_faded(doc, rng):
    """Vybledlý tisk na zažloutlém papíře, zrnění, silná komprese."""
    a = np.asarray(_render(doc, 200)).astype(np.float32) * 0.38
    a += np.array([150, 142, 118], np.float32)
    img = _noise(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), 7, rng)
    return _jpeg(img, 40), 200


def _perspective(img: Image.Image, size, dst, fill):
    """Obraz → čtyřúhelník dst (levý horní, pravý horní, pravý dolní, levý dolní) v plátně size."""
    w, h = img.size
    rows = []
    for (x, y), (u, v) in zip(dst, [(0, 0), (w, 0), (w, h), (0, h)]):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    coef = np.linalg.solve(np.array(rows, float), np.array([c for p in [(0, 0), (w, 0), (w, h), (0, h)] for c in p], float))
    return img.transform(size, Image.Transform.PERSPECTIVE, tuple(coef), Image.Resampling.BICUBIC, fillcolor=fill)


def d_desk(doc, rng):
    """Fotka mobilem na stole (podle skutečných fotek 2026-12-08): dřevěný stůl kolem, list přesahuje horní okraj
    záběru, perspektiva a natočení o 2°, stín, nízké rozlišení (~120 DPI na list), JPEG."""
    img = _render(doc, 125)
    w, h = img.size
    W, H = int(w * 1.4), int(h * 0.98)
    yy, xx = np.mgrid[0:H, 0:W]
    grain = 16 * np.sin(yy / 6.0 + 2.5 * np.sin(xx / 80.0)) + rng.normal(0, 7, (H, W))
    wood = np.clip(np.array([172, 118, 70], np.float32) + grain[..., None] * np.array([1.0, 0.8, 0.6]), 0, 255).astype(np.uint8)
    x0 = W * 0.18
    dst = [(x0 + w * 0.03, -h * 0.05), (x0 + w * 1.0, h * 0.02), (x0 + w * 1.03, H * 0.985), (x0 - w * 0.01, H * 0.955)]
    paper = _perspective(img, (W, H), dst, (0, 0, 0))
    mask = _perspective(Image.new("L", img.size, 255), (W, H), dst, 0)
    out = np.where(np.asarray(mask)[..., None] > 128, np.asarray(paper), wood).astype(np.float32)
    out *= (0.72 + 0.28 * (xx / W))[..., None]
    out = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    return _jpeg(out, 70), 125


def d_acrobat(doc, rng):
    """Totéž foto vložené do PDF tak, jak to dělá Acrobat při převodu obrázku: stránka na šířku, obrázek uložený
    na výšku a otočený maticí umístění o 90° (vykreslení stránky ho ukáže správně, pixely v PDF ale leží na boku)."""
    img, dpi = d_desk(doc, rng)
    raw = img.rotate(90, expand=True)
    buf = io.BytesIO()
    raw.save(buf, "JPEG", quality=85)
    out = pymupdf.open()
    page = out.new_page(width=img.width * 72 / dpi, height=img.height * 72 / dpi)
    page.insert_image(page.rect, stream=buf.getvalue(), rotate=270)
    return out


def d_flip(doc, rng):
    return _rot(_rot(_render(doc, 200), -2), 180), 200


DAMAGE = {"čistý sken 300 DPI": d_clean, "150 DPI, JPEG": d_150, "100 DPI šedě": d_100, "sklon 3° a šum": d_skew3,
          "sklon 11°": d_skew11, "na boku (90°)": d_side, "foto mobilem": d_photo, "kopie kopie (černobílá)": d_copy,
          "vybledlé na zažloutlém papíře": d_faded, "vzhůru nohama": d_flip,
          "foto na stole přes okraj": d_desk, "foto vložené na šířku (Acrobat)": d_acrobat}


def cases():
    """Generátor: (název, druh, písmo, poškození, pravda, PDF se „skenem“ jako obrázkem)."""
    for kind, make in KINDS.items():
        for fname, family in FONTS.items():
            sheet = make(family)
            for dname, fn in DAMAGE.items():
                rng = np.random.default_rng(len(kind) * 1000 + len(dname) * 7 + len(fname))
                made = fn(sheet.doc, rng)
                pdf = made if isinstance(made, pymupdf.Document) else scan_pdf(*made)
                yield f"{kind} / {fname} / {dname}", kind, fname, dname, sheet.truth, pdf


def scan_pdf(img: Image.Image, dpi: int) -> pymupdf.Document:
    """Obrázek → jednostránkové PDF, jak ho vyrobí skener (stránka = obrázek v daném rozlišení)."""
    buf = io.BytesIO()
    img.save(buf, "PNG")
    doc = pymupdf.open()
    page = doc.new_page(width=img.width * 72 / dpi, height=img.height * 72 / dpi)
    page.insert_image(page.rect, stream=buf.getvalue())
    return doc
