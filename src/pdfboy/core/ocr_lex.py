"""Slovník z jazykových dat Tesseractu: seznam slov (lstm-word-dawg) uložený přímo v ces.traineddata a eng.traineddata
(licence Apache-2.0, nic se nestahuje ani nepřibaluje). Čeština má 290 431 tvarů, načtení trvá asi 0,3 s a jen
v procesu OCR.

Proč (Ondřejova kritika 2026-12-10 a měření D-044): když se obě čtení shodnou na nesmyslu („Purvrzeni“, „rozsahua“
z rozmazané fotky), většinové rozhodnutí ho pustí jako jisté. Slovník je nezávislý hlas: slovo z písmen, které
v něm není, se označí ke kontrole. Formát slovníku je „squished DAWG“ Tesseractu (dawg.h): hlavička (magic 42,
velikost znakové sady, počet hran) a hrany po 64 bitech: písmeno | příznaky (konec uzlu, zpětná hrana, konec slova)
| další uzel. Výsledek ověřen proti nástroji dawg2wordlist (shoda všech 290 431 slov)."""
from __future__ import annotations

import math
import os
import struct
import unicodedata
from collections import Counter

_cache: dict[str, frozenset | None] = {}
_plain: dict = {}
_tri: dict[int, Counter] = {}
RARE = 1                              # trojice písmen, kterou slovník nezná vůbec, je „nečeská“ (3 označilo i „žluťoučký“)
WORD_DAWG, UNICHARSET = 19, 21        # pořadí položek v souboru .traineddata (tessdatamanager.h)


def _entries(blob: bytes) -> dict[int, bytes]:
    n = struct.unpack_from("<i", blob, 0)[0]
    offs = struct.unpack_from(f"<{n}q", blob, 4)
    valid = sorted((o, i) for i, o in enumerate(offs) if o >= 0)
    out = {}
    for k, (o, i) in enumerate(valid):
        end = valid[k + 1][0] if k + 1 < len(valid) else len(blob)
        out[i] = blob[o:end]
    return out


def decode(dawg: bytes, unicharset: bytes) -> list[str]:
    """Všechna slova squished DAWG (jako dawg2wordlist)."""
    lines = unicharset.decode("utf-8").split("\n")
    chars = [ln.split(" ")[0] for ln in lines[1:int(lines[0]) + 1]]
    _magic, usize, nedges = struct.unpack_from("<hii", dawg, 0)
    edges = struct.unpack_from(f"<{nedges}Q", dawg, 10)
    fsb = math.ceil(math.log(usize) / math.log(2.0))
    mask = (1 << fsb) - 1
    out, stack = [], [(0, "")]
    while stack:
        e, prefix = stack.pop()
        while e < nedges:
            rec = edges[e]
            flags = (rec >> fsb) & 7
            if not flags & 2:                                      # zpětné hrany přeskočit
                letter = rec & mask
                w = prefix + (chars[letter] if letter < len(chars) else "")
                if flags & 4:
                    out.append(w)
                nxt = rec >> (fsb + 3)
                if nxt:
                    stack.append((nxt, w))
            if flags & 1:                                          # poslední hrana uzlu
                break
            e += 1
    return out


def words(lang: str, tessdata: str | None) -> frozenset | None:
    """Slova všech jazyků ze zápisu „ces+eng“; None, když data chybí nebo nejdou přečíst."""
    key = f"{lang}|{tessdata}"
    if key not in _cache:
        found: set[str] = set()
        for code in (lang or "").split("+"):
            path = os.path.join(tessdata or "", f"{code}.traineddata")
            try:
                with open(path, "rb") as f:
                    ent = _entries(f.read())
                found.update(decode(ent[WORD_DAWG], ent[UNICHARSET]))
            except (OSError, KeyError, struct.error, ValueError, UnicodeDecodeError, IndexError):
                continue
        _cache[key] = frozenset(found) if found else None
    return _cache[key]


def known(word: str, lex: frozenset) -> bool:
    """Je slovo ve slovníku? Bere i tvar s malým písmenem na začátku a slovo psané velkými písmeny."""
    w = word.strip(".,;:()[]|\"'„“!?–-")
    return w in lex or w.lower() in lex or w[:1].upper() + w[1:].lower() in lex


def plain(word: str) -> str:
    """Slovo malými písmeny bez háčků a čárek („Draslík“ → „draslik“)."""
    return "".join(c for c in unicodedata.normalize("NFD", word.lower()) if not unicodedata.combining(c))


def accented(word: str, lex: frozenset) -> list[str]:
    """Tvary s diakritikou, když slovo ve slovníku není, ale bez háčků a čárek se shoduje se slovem slovníku
    („snizeno“ → [„sníženo“], „oznaceny“ → [„označeny“, „označený“]). Jinak []. Velká písmena se přenesou ze čtení."""
    w = word.strip(".,;:()[]|\"'„“!?–-")
    if len(w) < 3 or not w.isalpha() or plain(w) != w.lower() or known(w, lex):
        return []                                                  # slovo s háčky je nemá „ztracené“ („oběhově“)
    if id(lex) not in _plain:
        idx: dict = {}
        for x in lex:
            if x.isalpha() and plain(x) != x.lower():
                idx.setdefault(plain(x), set()).add(x.lower())
        _plain.clear()
        _plain[id(lex)] = idx
    out = []
    for c in sorted(_plain[id(lex)].get(plain(w), ())):
        if w.isupper() and len(w) > 1:
            c = c.upper()
        elif w[0].isupper():
            c = c[0].upper() + c[1:]
        out.append(word.replace(w, c, 1))
    return out


def trigrams(lex: frozenset) -> Counter:
    """Četnost trojic písmen ve slovníku (se značkami začátku a konce slova)."""
    if id(lex) not in _tri:
        c: Counter = Counter()
        for w in lex:
            s = "^" + w.lower() + "$"
            for i in range(len(s) - 2):
                c[s[i:i + 3]] += 1
        _tri.clear()
        _tri[id(lex)] = c
    return _tri[id(lex)]


def garbled(word: str, lex: frozenset, main: frozenset | None = None) -> bool:
    """Vypadá slovo jako zkomolené čtení? Ve slovníku není A obsahuje trojici písmen, kterou čeština (ani angličtina
    ze slovníku) skoro nezná („vcrcjuus“, „přůem“, „Výpo&t“). Odborná slova a jména, která ve slovníku nejsou
    („nekardiální“, „Koudelák“), mají běžné trojice, takže se neoznačí: samotné „není ve slovníku“ dávalo
    na lékařských zprávách plané poplachy (měření D-044). Trojice se berou z hlavního jazyka (`main`, čeština):
    s angličtinou navíc by prošlo i „savcicmuy“."""
    w = word.strip(".,;:()[]|\"'„“!?–-")
    if len(w) < 4 or "/" in w or known(w, lex):
        return False                                               # jednotky („µmol/l“, „mIU/l“) slovník nezná
    tri = trigrams(main or lex)
    s = "^" + w.lower() + "$"
    return any(tri[s[i:i + 3]] < RARE for i in range(len(s) - 2))


def check(word: str, lex: frozenset, main: frozenset | None) -> tuple[str, str]:
    """Příznak a návrh pro slovo, na kterém se čtení shodla: („bez diakritiky“, „sníženo“) když čeština zná jen tvar
    s háčky, („mimo slovník“, "") když slovo obsahuje trojici písmen, kterou čeština nezná, jinak ("", "")."""
    acc = accented(word, main or lex)
    if acc:
        return "bez diakritiky", " / ".join(acc[:3])
    return ("mimo slovník", "") if garbled(word, lex, main) else ("", "")
