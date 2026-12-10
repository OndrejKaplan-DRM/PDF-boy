"""Druhý motor OCR: rozpoznávání vestavěné ve Windows 10/11 (Windows.Media.Ocr), přes balíčky winrt.
Je volitelný: použije se jen na Windows, když jsou balíčky přibalené a ve Windows je nainstalované rozpoznávání
pro jazyk dokumentu (čeština: Nastavení → Čas a jazyk → Jazyk → čeština → Optické rozpoznávání znaků).
Pracuje jen v tomto počítači, nic nikam neposílá. Slouží jako nezávislé druhé čtení pro porovnání."""
from __future__ import annotations

import os

TAGS = {"ces": "cs", "eng": "en", "slk": "sk", "deu": "de", "pol": "pl", "fra": "fr"}
_cache: dict = {}


def _mods():
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    return OcrEngine, Language, SoftwareBitmap, BitmapPixelFormat


def languages() -> list[str]:
    """Značky jazyků (např. cs-CZ), pro které má tento počítač rozpoznávání nainstalované."""
    if os.name != "nt":
        return []
    try:
        return [lang.language_tag for lang in _mods()[0].available_recognizer_languages]
    except Exception:
        return []


def _engine(lang: str):
    """Motor pro první jazyk ze zápisu „ces+eng“. Jiný jazyk se nebere: čeština čtená anglickým
    rozpoznáváním by hlásila neshodu u každého háčku."""
    first = (lang or "ces").split("+")[0]
    if first not in _cache:
        _cache[first] = None
        want = TAGS.get(first, first[:2])
        forced = os.environ.get("PDFBOY_WIN_LANG")                 # jen pro zkoušky: vnutit jazyk rozpoznávání Windows
        if forced:
            want = forced.lower().split("-")[0]
        try:
            engine_cls, language_cls = _mods()[:2]
            for tag in languages():
                if tag.lower().split("-")[0] == want:
                    _cache[first] = engine_cls.try_create_from_language(language_cls(tag))
                    break
        except Exception:
            _cache[first] = None
    return _cache[first]


SIM = os.environ.get("PDFBOY_WIN_SIM", "")   # jen pro měření mimo Windows: místo Windows OCR Tesseract s tímto jazykem
                                            # („eng“ = slabší druhé čtení bez háčků, jako Windows OCR na fotkách pásek)


def available(lang: str = "ces") -> bool:
    return bool(SIM) or os.name == "nt" and _engine(lang) is not None


def read(gray, lang: str) -> list[tuple]:
    """Šedý obrázek (Pillow) → [(text, x0, y0, x1, y1)] v bodech obrazu."""
    if SIM:
        from . import ocr
        return ocr._tess(gray, SIM)
    engine = _engine(lang)
    if engine is None:
        return []
    engine_cls, _lang, bitmap_cls, fmt = _mods()
    k, img = 1.0, gray
    limit = int(engine_cls.max_image_dimension)
    if max(img.size) > limit:
        k = limit / max(img.size)
        img = img.resize((int(img.width * k), int(img.height * k)))
    bitmap = bitmap_cls.create_copy_from_buffer(img.convert("RGBA").tobytes(), fmt.BGRA8, img.width, img.height)
    result = engine.recognize_async(bitmap).get()
    out = []
    for line in result.lines:
        for w in line.words:
            r = w.bounding_rect
            out.append((w.text, r.x / k, r.y / k, (r.x + r.width) / k, (r.y + r.height) / k))
    return out
