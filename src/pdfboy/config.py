"""Nastavení se schématem (jediný zdroj výchozích hodnot a mezí) a stav okna/relace."""
from __future__ import annotations

import json
import os

from . import paths
from .core import safeio

VERSION = 4                # verze souboru nastavení; starší soubor se při načtení jednou převede, viz Config.load
# co se při převodu ze starší verze vrací na nové výchozí hodnoty: verze → klíče (D-031, D-035)
RESETS = {3: ("ui.style", "ui.fkeys", "ui.sidebar"),
          4: ("ui.toolbar", "ui.menubar", "ui.fkeys")}       # 0.4: lišta, nabídky a F2–F10 zase vidět (0.3.0 je schovala)
RESET_FROM_OLD = tuple(dict.fromkeys(k for keys in RESETS.values() for k in keys))

# klíč: (výchozí, popis, volby | (min, max) | None)
SCHEMA: dict[str, tuple] = {
    "view.fit": ("width", "Výchozí přizpůsobení", ["width", "page", "none"]),
    "view.mode": ("single", "Rozložení stran", ["single", "facing"]),
    "view.colors": ("normal", "Barvy čtení", ["normal", "sepia", "dark"]),
    "view.cache_mb": (192, "Mezipaměť vykreslených stran (MB)", (32, 2048)),
    "ui.style": ("modern", "Vzhled", ["modern", "classic", "system", "fusion"]),
    "ui.font_pt": (0, "Velikost písma (0 = podle vzhledu)", (0, 24)),
    "ui.toolbar": (True, "Zobrazit horní lištu", None),
    "ui.fkeys": (True, "Zobrazit lištu funkčních kláves F2–F10 (zkratky fungují i bez ní)", None),
    "ui.menubar": (True, "Zobrazit řádek nabídek (Soubor, Úpravy…); bez něj jsou nabídky pod tlačítkem ☰", None),
    "ui.sidebar": (False, "Zobrazit boční panel", None),
    "ui.single_instance": (True, "Jedna instance (další soubor = nová záložka)", None),
    "ui.restore_session": (True, "Po spuštění obnovit otevřené dokumenty", None),
    "ui.thumb_size": (150, "Velikost miniatur v organizéru", (110, 220)),
    "files.mem_limit_mb": (256, "Soubory do této velikosti číst do paměti (nezamykat)", (0, 4096)),
    "files.autoreload": (True, "Znovu načíst soubor změněný na disku", None),
    "files.backup": (True, "Při přepisu originálu nechat předchozí verzi jako očíslovanou kopii (soubor (1).pdf)", None),
    "files.recovery": (True, "Průběžně schovávat neuložené změny pro případ pádu (složka config/obnova; po uložení se mažou)", None),
    "files.recent_max": (30, "Počet pamatovaných souborů", (0, 200)),
    "files.drop_many": ("zeptat", "Když přetáhnu do okna víc souborů najednou (PDF a obrázky)", ["zeptat", "sloucit", "zvlast"]),
    "convert.open": (True, "Po převodu otevřít výsledek ve Wordu a Excelu (aplikací, která má v systému .docx a .xlsx)", None),
    "ocr.engine": ("auto", "Kdo čte text ve skenech (auto = OCR-boy, když je vedle PDF-boy; jinak nouzově vestavěné OCR)",
                   ["auto", "ocrboy", "vlastni"]),
    "ocr.ocrboy_path": ("", "Cesta k OCR-boy (jeho složka nebo OCRboy-cli.exe), když neleží ve společné složce sady", None),
    "links.text": (True, "Webová adresa a e-mail napsané v textu fungují jako odkaz", None),
    "links.confirm": (True, "Před otevřením webového odkazu se zeptat", None),
    "print.dpi": (300, "Rozlišení tisku (DPI)", (72, 1200)),
    "save.suffix": ("upraveno", "Přípona jména kopie", None),
    "annot.font_pt": (11, "Velikost písma psacího stroje (body)", (6, 48)),
    "annot.highlight": ("fixa", "Vzhled zvýraznění (fixa = tah jako od zvýrazňovače)", ["fixa", "rovné"]),
}


class Config:
    def __init__(self, folder: str | None = None):
        self.folder = folder or paths.config_dir()
        self.values = {k: v[0] for k, v in SCHEMA.items()}
        self.state: dict = {"recent": [], "favorites": [], "files": {}, "session": [], "keys": {}}
        self.load()

    def _path(self, name: str) -> str:
        return os.path.join(self.folder, name)

    @staticmethod
    def _read(path: str) -> dict:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except ValueError:                                         # poškozený soubor nepřepsat: odložit ho vedle
            try:
                os.replace(path, os.path.splitext(path)[0] + ".vadny.json")
            except OSError:
                pass
            return {}
        except OSError:
            return {}

    def load(self):
        data = self._read(self._path("nastaveni.json"))
        was = int(data.get("_verze", 0) or 0) if data else VERSION
        old = was < VERSION
        reset = {k for v, keys in RESETS.items() if v > was for k in keys}
        for k, v in data.items():
            if k in SCHEMA and k not in reset:
                self.set(k, v, save=False)
        self.migrated = old            # okno to jednou oznámí; vlastní volby po převodu už platí napořád
        self.migrated_from = was
        if old:
            self.save()
        st = self._read(self._path("stav.json"))
        for k, v in st.items():
            self.state[k] = v

    def get(self, key: str):
        return self.values[key]

    def set(self, key: str, value, save: bool = True):
        """Hodnotu ověří proti schématu; neplatná se zahodí (zůstane předchozí)."""
        default, _label, rule = SCHEMA[key]
        try:
            if isinstance(default, bool):
                value = bool(value)
            elif isinstance(default, int):
                value = int(value)
                if isinstance(rule, tuple):
                    value = max(rule[0], min(rule[1], value))
            else:
                value = str(value)
                if isinstance(rule, list) and value not in rule:
                    return
        except (TypeError, ValueError):
            return
        self.values[key] = value
        if save:
            self.save()

    def save(self):
        try:
            safeio.atomic_write_bytes(self._path("nastaveni.json"),
                                      json.dumps({"_verze": VERSION, **self.values}, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError:
            pass

    def save_state(self):
        try:
            safeio.atomic_write_bytes(self._path("stav.json"),
                                      json.dumps(self.state, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError:
            pass

    # ---------- pomocníci stavu ----------
    def add_recent(self, path: str):
        rec = [p for p in self.state.get("recent", []) if p != path]
        rec.insert(0, path)
        self.state["recent"] = rec[: self.get("files.recent_max")]

    def remove_recent(self, path: str | None = None):
        """Odebere soubor ze seznamu naposledy otevřených (None = vymaže celý seznam). Souboru se nedotkne."""
        self.state["recent"] = [] if path is None else [p for p in self.state.get("recent", []) if p != path]
        if path is None:
            self.state["files"] = {}
        else:
            self.state.get("files", {}).pop(path, None)

    def file_state(self, path: str) -> dict:
        return self.state.setdefault("files", {}).get(path, {})

    def set_file_state(self, path: str, data: dict):
        files = self.state.setdefault("files", {})
        files.pop(path, None)
        files[path] = data
        while len(files) > 500:
            files.pop(next(iter(files)))
