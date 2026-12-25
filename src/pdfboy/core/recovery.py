"""Záchrana neuložené práce: průběžné otisky otevřených dokumentů pro případ pádu programu nebo počítače (D-071).

Každé běžící okno má složku <nastavení>/obnova/<relace>/ se zamčeným souborem „zivy“. Zámek pustí systém sám, i když
program spadne, takže další start pozná opuštěnou složku. Otisk dokumentu = kopie zdrojových souborů (jednou) a popis
pořadí stran; znovu se zapisuje jen to, co se změnilo. Zaheslovaný zdroj zůstane v otisku zaheslovaný, místa označená
k začernění jsou jen označená. Po uložení nebo zavření dokumentu se jeho otisk smaže."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import time
import uuid

import pymupdf

from . import outline_edit, safeio, steady
from .vdoc import PageRef, Source, VDoc

LOCK, NOTE = "zivy", "popis.json"
KEEP_DAYS = 60                     # nabídka, na kterou nikdo dva měsíce nesáhl, se uklidí


def _try_lock(path: str):
    """Otevře a zamkne soubor; None = zámek drží jiný běžící program."""
    f = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def root(config_folder: str) -> str:
    return os.path.join(config_folder, "obnova")


class Session:
    """Otisky dokumentů jednoho běžícího okna. Zápis souborů běží mimo okno (job = funkce k provedení ve vlákně)."""

    def __init__(self, config_folder: str):
        self.folder = os.path.join(root(config_folder), f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}")
        self._lock = None
        self.docs: dict[str, dict] = {}            # klíč záložky → {"state": …, "files": {zdroj: (verze, jméno)}}

    def _open(self) -> None:
        if self._lock is None:
            os.makedirs(self.folder, exist_ok=True)
            self._lock = _try_lock(os.path.join(self.folder, LOCK))

    def stale(self, key: str, vdoc: VDoc) -> bool:
        """Změnil se dokument od posledního otisku?"""
        return self.docs.get(key, {}).get("state") != vdoc.state_key()

    def snapshot(self, key: str, vdoc: VDoc, mtime: float):
        """Připraví otisk (rychlá část v okně) a vrátí funkci, která ho zapíše (může běžet ve vlákně)."""
        self._open()
        folder = os.path.join(self.folder, key)
        rec = self.docs.setdefault(key, {"state": None, "files": {}})
        used = sorted({p.src for p in vdoc.pages} | {0})  # hlavní soubor vždycky: nese přílohy, formulář a heslo
        write: list[tuple[str, object]] = []
        sources = []
        for s in used:
            src = vdoc.sources[s]
            have = rec["files"].get(s)
            if have is None or have[0] != src.ver:
                if src.modified or src.synthetic:
                    keep = pymupdf.PDF_ENCRYPT_KEEP if src.encrypted else pymupdf.PDF_ENCRYPT_NONE
                    data = steady.tobytes(src.doc, garbage=0, deflate=False, encryption=keep)
                else:
                    data = src.data                                # None = velký soubor čtený z disku: stačí odkaz na něj
                name = f"zdroj-{s}-{src.ver}.pdf" if data is not None else ""
                if data is not None:
                    write.append((name, data))
                have = rec["files"][s] = (src.ver, name)
            sources.append({"cislo": s, "soubor": have[1], "cesta": src.path, "druh": src.kind, "cas": src.mtime,
                            "zmeneno": src.modified})
        note = {"verze": 1, "jmeno": vdoc.name, "cesta": vdoc.path, "cas_souboru": mtime, "ulozeno": time.time(),
                "otevreny": vdoc.opened, "strany": [list(p) for p in vdoc.pages], "zdroje": sources,
                "zacerneni": vdoc.redact_pending, "vymeny": [[*old, *new] for old, new in vdoc.instead.items()], "znacka": vdoc.uid,
                "osnova": outline_edit.packed(vdoc.marks)}
        rec["state"] = vdoc.state_key()
        keep_names = {name for _v, name in rec["files"].values()} | {NOTE}

        def job():
            os.makedirs(folder, exist_ok=True)
            for name, data in write:
                safeio.atomic_write_bytes(os.path.join(folder, name), data)
            safeio.atomic_write_bytes(os.path.join(folder, NOTE), json.dumps(note, ensure_ascii=False).encode("utf-8"))
            for f in os.listdir(folder):                           # starší verze zdrojů až po zapsaném popisu
                if f not in keep_names:
                    with contextlib.suppress(OSError):             # drží ji antivirus: smaže se příště, otisk je platný i s ní
                        os.remove(os.path.join(folder, f))
        return job

    def unwritten(self, key: str) -> None:
        """Zápis otisku se nepovedl: příště se zapíše celý znovu, i když se v dokumentu mezitím nic nezměnilo."""
        if key in self.docs:
            self.docs[key] = {"state": None, "files": {}}

    def drop(self, key: str) -> None:
        """Dokument je uložený nebo zavřený: otisk už není potřeba."""
        if self.docs.pop(key, None) is not None:
            shutil.rmtree(os.path.join(self.folder, key), ignore_errors=True)

    def close(self) -> None:
        """Konec okna: vše je uložené nebo vědomě zahozené."""
        if self._lock is not None:
            self._lock.close()
            self._lock = None
            shutil.rmtree(self.folder, ignore_errors=True)
        self.docs.clear()


# ---------- po startu ----------
def _newest(paths: list[str]) -> float:
    """Čas poslední změny nejnovějšího ze souborů; co nejde zjistit, se bere jako čerstvé."""
    times = []
    for p in paths:
        try:
            times.append(os.path.getmtime(p))
        except OSError:
            return time.time()
    return max(times)


def found(config_folder: str) -> list[dict]:
    """Otisky, které zbyly po spadlém okně: [{"slozka", "jmeno", "cesta", "ulozeno"}], nejnovější první. Prázdné a hodně
    staré složky rovnou uklidí; složky běžících oken nechá být."""
    top = root(config_folder)
    out: list[dict] = []
    try:
        sessions = [e.path for e in os.scandir(top) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return out
    for folder in sessions:
        lock = _try_lock(os.path.join(folder, LOCK))
        if lock is None:
            continue                                               # okno běží
        lock.close()
        notes = []
        for name in os.listdir(folder):
            try:
                with open(os.path.join(folder, name, NOTE), encoding="utf-8") as f:
                    d = json.load(f)
                notes.append({"slozka": os.path.join(folder, name), "jmeno": d["jmeno"], "cesta": d["cesta"], "ulozeno": d["ulozeno"]})
            except (OSError, ValueError, KeyError):
                continue
        # Uklidit jen složku, ve které nic není, nebo na kterou dva měsíce nikdo nesáhl. Nečitelný popis (soubor zrovna drží
        # antivirus, počítač se vypnul při zápisu) není důvod zachráněnou práci smazat: příště už přečíst jít může.
        left = [os.path.join(a, f) for a, _dirs, files in os.walk(folder) for f in files if f != LOCK]
        last = max(n["ulozeno"] for n in notes) if notes else _newest(left) if left else 0
        if not left or time.time() - last > KEEP_DAYS * 86400:
            shutil.rmtree(folder, ignore_errors=True)
            continue
        out += notes
    return sorted(out, key=lambda n: -n["ulozeno"])


def load(folder: str, ask_password=None) -> tuple[VDoc, dict]:
    """Dokument z otisku: strany, úpravy i značky začernění jsou zpátky, historie kroků ne.
    ask_password(jméno, špatně) → heslo zaheslovaného dokumentu, nebo None (vyhodí PermissionError)."""
    with open(os.path.join(folder, NOTE), encoding="utf-8") as f:
        d = json.load(f)
    v = VDoc()
    v.sources = [None] * (max(s["cislo"] for s in d["zdroje"]) + 1)
    for s in d["zdroje"]:
        data = None
        if s["soubor"]:
            with open(os.path.join(folder, s["soubor"]), "rb") as f:
                data = f.read()
        doc = pymupdf.open("pdf", data) if data is not None else pymupdf.open(s["cesta"])
        password, wrong = None, False
        while doc.needs_pass if password is None else wrong:
            password = ask_password(d["jmeno"], wrong) if ask_password else None
            if password is None:
                raise PermissionError("dokument je zaheslovaný")
            wrong = not doc.authenticate(password)
        src = Source(s["cesta"], doc, data=data, password=password, kind=s["druh"])
        src.mtime = s["cas"]
        src.modified = bool(s["zmeneno"])
        src.pinned = src.pinned or src.modified
        v.sources[s["cislo"]] = src
    for k, src in enumerate(v.sources):                            # čísla zdrojů, které už žádná strana nepoužívala
        if src is None:
            v.sources[k] = Source("", pymupdf.open(), kind="prázdný")
    v.pages = [PageRef(*p) for p in d["strany"]]
    v.path, v.opened = d["cesta"], bool(d["otevreny"])
    v.redact_theirs = bool(d["zacerneni"]) and not v.redact_pending        # i otisk z 0.19.1 a starší, kde vlastní značky ještě neměly jméno
    v.label = "" if v.path or d["jmeno"] == v.name else d["jmeno"]       # příloha otevřená z PDF: jméno, pod kterým se nabídne k uložení
    v.instead = {(a, b): (c, e) for a, b, c, e in d.get("vymeny", [])}
    v.uid = d.get("znacka", v.uid)
    v.marks = outline_edit.unpacked(d.get("osnova"))
    v._clean = ("obnoveno",)                                       # nic z toho ještě není na disku
    return v, d


def discard(folder: str) -> None:
    """Zahodí jeden otisk; prázdnou složku relace uklidí příští start."""
    shutil.rmtree(folder, ignore_errors=True)
