"""Barvy vzhledu na jednom místě. Čte je style.py (paleta a šablona stylů), glyphs.py (ikony) a kreslení stránek.

Dva vzhledy: „modern“ (výchozí od 0.3.0) a „classic“ (Windows XP / Total Commander). Jediná akcentní barva je
inkoustová modrá; žlutá, oranžová, zelená a červená mají v aplikaci význam (fixa, nález, semafor OCR, nebezpečí)."""
from __future__ import annotations

MODERN = {
    "chrome": "#F4F5F7",        # lišty a pruhy
    "desk": "#E3E6EB",          # plocha pod stránkami
    "paper": "#FFFFFF",         # stránka, pole, aktivní záložka
    "ink": "#1E2329",           # text
    "ink2": "#56606D",          # vedlejší text a ikony
    "ink3": "#9AA2AD",          # vypnuté prvky
    "line": "#D4D8DE",          # vlasové linky
    "hover": "#E6E9EE",
    "press": "#D9DDE4",
    "accent": "#2459C0",        # inkoustová modrá: aktivní záložka, zapnutý nástroj, výběr
    "accent_soft": "#DBE5F8",
    "marker": "#FFD740",        # fixa
    "page_edge": "#C2C7CF",
    "tip": "#262B33",
    "work_desk": "#C9CDD3",     # okno převodu: plocha pod pracovní kopií (tmavší než desk, list je jasně ohraničený)
    "work_bar": "#5B6472",      # pruh „PRACOVNÍ KOPIE“ (bílé písmo)
    "unsure": "#FFF59D",        # místo ke kontrole (stejně jako výplň v Excelu, core/conv_xlsx)
    "confirmed": "#C8E6C9",     # místo, které člověk při kontrole potvrdil (zeleně; stejně ve Wordu a Excelu)
    "corrected": "#BBDEFB",     # místo, které člověk při kontrole opravil (modře)
    "focus": "#D9342B",         # rámeček právě kontrolovaného slova na originálu
    "stamp": "#8E44AD",         # rámeček razítka nebo obrázku na originálu
    "only_left": "#E53935",     # porovnání dvou dokumentů: text je jen vlevo / jen vpravo / v každém jiný
    "only_right": "#2E9E44",
    "differs": "#F59300",
    "moved": "#8A5CD6",         # týž text, jen na jiném místě
}
CLASSIC = {
    "chrome": "#ECE9D8", "desk": "#808080", "paper": "#FFFFFF", "ink": "#000000", "ink2": "#404040", "ink3": "#ACA899",
    "line": "#ACA899", "hover": "#E4E1D3", "press": "#D6D2C2", "accent": "#316AC5", "accent_soft": "#C1D2EE",
    "marker": "#FFD740", "page_edge": "#404040", "tip": "#FFFFE1",
    "work_desk": "#808080", "work_bar": "#0A246A", "unsure": "#FFF59D", "stamp": "#800080",
    "confirmed": "#C8E6C9", "corrected": "#BBDEFB", "focus": "#D9342B",
    "only_left": "#E53935", "only_right": "#2E9E44", "differs": "#F59300", "moved": "#8A5CD6",
}
SETS = {"modern": MODERN, "classic": CLASSIC}

name = "classic"
c: dict[str, str] = dict(CLASSIC)       # platné barvy; ostatní moduly čtou theme.c["desk"] až při kreslení


def use(style: str) -> None:
    """Zapne barvy vzhledu. Neznámý název (system, fusion) bere klasické barvy stránek."""
    global name
    name = style if style in SETS else "classic"
    c.clear()
    c.update(SETS[name])


def modern() -> bool:
    return name == "modern"


def desk(reading: str = "normal") -> str:
    """Plocha pod stránkami; v moderním vzhledu se řídí barvami čtení, aby tmavé stránky neležely na světlé ploše."""
    if name == "modern":
        return {"sepia": "#E4DDCC", "dark": "#2A2E35"}.get(reading, c["desk"])
    return c["desk"]


def page_edge(reading: str = "normal") -> str:
    return "#4A505A" if name == "modern" and reading == "dark" else c["page_edge"]
