"""Umělý sken s textovou vrstvou, jakou přidávají skenery a cizí programy: čistou, nebo rozbitou (slova rozsekaná
na kousky, zaměněné znaky). Text je vymyšlený; skutečné dokumenty do repa nepatří."""
import random

import pymupdf

TEXT = [
    "Článek I: Firma a sídlo společnosti",
    "Firma společnosti zní: Lipová alej s.r.o. a sídlem společnosti je obec Horní Bříza.",
    "Článek II: Předmět podnikání společnosti",
    "Předmětem podnikání společnosti jsou výroba, obchod a služby neuvedené v přílohách živnostenského zákona,",
    "zprostředkování obchodu a služeb, velkoobchod a maloobchod, ubytovací služby a pronájem věcí movitých,",
    "poradenská a konzultační činnost, zpracování odborných studií a posudků, reklamní činnost a marketing,",
    "fotografické služby, překladatelská a tlumočnická činnost, mimoškolní výchova a vzdělávání,",
    "pořádání kurzů a školení včetně lektorské činnosti, provozování kulturních a vzdělávacích zařízení.",
    "Článek III: Společníci společnosti",
    "Jediným společníkem společnosti je fyzická osoba uvedená v obchodním rejstříku.",
    "Článek IV: Vklady a podíly",
    "Ve společnosti existuje jediný druh podílu, a to podíl základní, se kterým nejsou spojena zvláštní práva.",
    "Každý společník může vlastnit pouze jeden podíl. Podíl je převoditelný bez jakýchkoliv omezení.",
]


def _rot(word: str, rnd: random.Random) -> str:
    """Rozbije slovo jako špatné OCR skeneru: mezery uvnitř, l → I, tu a tam vlnovka nebo tečka uprostřed."""
    w = word
    if len(w) > 3 and rnd.random() < 0.55:
        cut = sorted(rnd.sample(range(1, len(w)), min(2, len(w) - 1)))
        w = " ".join(w[a:b] for a, b in zip([0] + cut, cut + [len(w)]))
    if "l" in w and rnd.random() < 0.5:
        w = w.replace("l", "I", 1)
    if rnd.random() < 0.08:
        w = w[:-1] + rnd.choice("~·°")
    return w


def make(path: str, broken: bool, seed: int = 7):
    src = pymupdf.open()
    sp = src.new_page(width=595, height=842)
    tw = pymupdf.TextWriter(sp.rect)
    serif = pymupdf.Font("tiro")
    for k, line in enumerate(TEXT):
        tw.append((60, 90 + 26 * k), line, font=serif, fontsize=10.5)
    tw.write_text(sp)
    pix = sp.get_pixmap(dpi=150, alpha=False)
    out = pymupdf.open()
    page = out.new_page(width=595, height=842)
    page.insert_image(page.rect, pixmap=pix)
    rnd = random.Random(seed)
    layer = pymupdf.TextWriter(page.rect)
    sans = pymupdf.Font("helv")
    for k, line in enumerate(TEXT):                    # neviditelná vrstva po řádcích, jako ji píšou skenery
        text = " ".join(_rot(w, rnd) for w in line.split()) if broken else line
        layer.append((60, 90 + 26 * k), text, font=sans, fontsize=10.5)
    layer.write_text(page, render_mode=3)
    out.save(path)
    out.close()
    src.close()
