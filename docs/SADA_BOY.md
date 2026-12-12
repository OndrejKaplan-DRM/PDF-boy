# Sada Boy: jak se nástroje najdou a zavolají (PDF-boy 0.8.0)

Pro sešny PDF-boy, OCR-boy, PicsViewer a Paint-Boy. Popisuje, co PDF-boy **skutečně dělá** (kód `src/pdfboy/core/suite.py`,
`core/sendto.py`, `ui/suite_ui.py`; testy `tests/test_suite*.py`, `tests/test_sendto.py`). Role nástrojů a dohoda: projekt
claude.ai `claude/Sada_Boy_spoluprace_2026-12-10.md`.

## 1. Společná složka

```text
Boy\
  PDFboy\      PDFboy.exe, PDFboy-cli.exe, nastroj.json
  OCRboy\      OCRboy.exe, OCRboy-cli.exe, nastroj.json   (od OCR-boy 0.7.0)
  PicsViewer\  PicsViewer.exe
  PaintBoy\    PaintBoy.exe
```

Nic se neinstaluje a nic se nezapisuje do registru: nástroj je v sadě, když leží ve vedlejší složce. Na jménu složky
`Boy` nezáleží.

**Kde PDF-boy hledá:** ve složce nad svou složkou a o patro výš. Průzkumník při „Extrahovat vše“ zabalí zip do složky navíc
(`OCRboy-win64\OCRboy\…`), proto se do podsložek, jejichž jméno obsahuje `boy`, `ocr`, `pics`, `paint` nebo `pdf`, dívá ještě
o úroveň hlouběji. Nejvýš 300 složek na jedno hledání (složky se jménem nástroje mají přednost), výsledek se pamatuje 5 s.
Hledá se až při použití (nabídka „Otevřít v…“, spuštění OCR), nikdy při startu okna.
Proměnná `PDFBOY_SADA` určí jedinou prohledávanou složku (testy, vlastní umístění).
Co PDF-boy vidí, vypíše `PDFboy-cli sada` (strojově `--json`) a v okně Soubor → Otevřít v… → „Kde se nástroje hledají…“.

## 2. `nastroj.json`

Tvar zavedl OCR-boy 0.7.0 (kdo vydá první, určuje tvar); PDF-boy ho čte a sám vydává stejný. Kódování UTF-8, do 256 kB.

```json
{
 "sada": 1,
 "id": "pdf-boy", "nazev": "PDF-boy", "verze": "0.8.0", "osa": "rychly",
 "popis": "Rychlé stránkové operace s PDF – sloučit, vyměnit, vložit, otočit, vytáhnout – a čtení",
 "okno": "PDFboy.exe", "cli": "PDFboy-cli.exe",
 "cte_smlouvu": 1,
 "slovesa": [
  {"id": "otevrit", "popis": "Otevřít a prohlížet", "pripony": [".pdf", ".png", "…"], "okno": true, "argumenty": ["{soubor}"]},
  {"id": "sloucit", "popis": "Sloučit do jednoho PDF", "pripony": [".pdf", ".png", "…"], "okno": true, "min": 2,
   "argumenty": ["--sloucit", "{soubory}"]},
  {"id": "ocr", "popis": "Prohledávatelná kopie skenu bez okna", "pripony": [".pdf"], "argumenty": ["ocr", "{soubor}"]}
 ]
}
```

| Klíč | Povinný | Význam |
|---|---|---|
| `id` | ano | stálé jméno nástroje malými písmeny (`pdf-boy`, `ocr-boy`, `picsviewer`, `paint-boy`) |
| `nazev`, `verze` | ne | jak se nástroj jmenuje v nabídce a jeho verze |
| `osa` | ne | `rychly` nebo `dobry` (Ondřej 2026-12-10: zvlášť rychlé a zvlášť přesné nástroje) |
| `okno`, `cli` | aspoň jeden | jméno spustitelného souboru ve složce nástroje (okno, příkazová řádka) |
| `smlouva` | ne | verze smlouvy modelu, kterou nástroj **dává** (OCR-boy: 1) |
| `slovesa[]` | ne | co nástroj umí se souborem: `id`, `popis` (text do nabídky), `pripony`, `okno` (běží v okně), `argumenty` |
| `sada` | ne | verze tohoto formátu; chybí = 1. Vyšší číslo PDF-boy nečte a nástroj ukáže jako „novější“ |
| `popis`, `prijima`, `min`, `cte_smlouvu` | ne | rozšíření PDF-boy: popis nástroje, přípony nástroje, nejmenší počet souborů slovesa, smlouva, kterou nástroj **čte** |

Pravidla: neznámé klíče se přeskakují (nástroj je smí přidávat); rozšiřuje se jen nepovinnými klíči. V `argumenty` jsou
zástupné symboly `{soubor}` (první soubor), `{soubory}` (všechny) a `{vystup}` (kam má nástroj zapsat výsledek). Sloveso
s `"okno": true` se objeví v nabídce „Otevřít v…“; sloveso bez okna je pro volání z jiného nástroje.
Poškozený `nastroj.json` nabídku nerozbije: složka se zkusí poznat podle jména programu.

**Nástroj bez `nastroj.json`** (stav 2026-12-12: PicsViewer 1.2, Paint-Boy 0.9) PDF-boy pozná podle spustitelného souboru:
`OCRboy(-cli).exe`, `PicsViewer.exe`, `PaintBoy.exe` (tabulka `suite.KNOWN`). Až si nástroj popis přidá, má přednost.

PDF-boy svůj `nastroj.json` nepíše ručně: vyrobí ho sestavení (`build.py` → `suite.write_own_manifest`), obsah vypíše
`PDFboy-cli nastroj` a zkouška `--selftest` ověří, že soubor vedle programu odpovídá.

## 3. Jak zavolat PDF-boy

| Chci | Příkaz |
|---|---|
| otevřít soubory v okně | `PDFboy.exe soubor…` (běží-li už okno, soubory se předají jemu) |
| sloučit soubory do nového dokumentu v okně | `PDFboy.exe --sloucit soubor…` (pořadí podle argumentů; `--seradit` řadí podle jména 1, 2, 10) |
| prohledávatelnou kopii skenu bez okna | `PDFboy-cli.exe ocr soubor.pdf [--pdf kopie.pdf] [--json]` |
| stránky jako obrázky, sloučení, rozdělení… bez okna | `PDFboy-cli.exe obrazky | sloucit | rozdelit | vytahnout | otocit …` (`--help`) |

Sloučený dokument se ukládá až v okně (uživatel může strany přeskládat). Originály se nikdy nepřepisují bez potvrzení.

## 4. „Otevřít v…“ (Soubor → Otevřít v…, příkaz „Otevřít v jiném nástroji sady Boy…“ v paletě)

- Nabídka se skládá při každém rozbalení ze sloves s oknem, která berou příponu otevřeného souboru.
- Sourozenec dostane **uložený soubor** jako cestu na příkazové řádce. Dokument s neuloženými změnami se nepředává potichu
  ve staré podobě: PDF-boy se zeptá; neuložený dokument je třeba nejdřív uložit.
- Nástroj, který bere jen obrázky (Paint-Boy), dostane **aktuální stranu jako PNG** (200 DPI) uloženou vedle dokumentu
  (`jméno_strana_003.png`, existující soubor se nepřepíše). PDF se nemění.
- Sourozenec se spouští odděleně: zavření PDF-boy ho neukončí.

## 5. „Odeslat do“ v Průzkumníku

Úpravy → Zástupci v „Odeslat do“ (Průzkumník)… nebo tlačítko v Nastavení. Po potvrzení vzniknou ve složce
`%APPDATA%\Microsoft\Windows\SendTo` dva zástupci:

| Zástupce | Co udělá |
|---|---|
| `PDF-boy – sloučit do jednoho PDF` | `PDFboy.exe --sloucit --seradit soubory…` |
| `PDF-boy – otevřít` | `PDFboy.exe soubory…` |

Stejné okno je zase odebere (jen soubory s těmito jmény). Když se složka PDF-boy přesune (jiné písmeno flashky), okno to pozná
(„nevedou na tento program“) a nabídne opravu. Zástupce vyrábí Windows (`WScript.Shell` přes PowerShell v odděleném procesu –
žádné COM v procesu aplikace, hodnoty se předávají proměnnými prostředí); PDF-boy pak soubor přečte a ověří, že vede na něj.
Zástupce vzniká pod dočasným jménem z písmen ASCII a pak se přejmenuje: `WScript.Shell` převádí jméno souboru přes kódovou
stránku Windows a mimo středoevropskou by z „sloučit“ udělal „sloucit“ (zjištěno ve Windows CI). Cesta k programu se znaky,
které kódová stránka neumí, skončí srozumitelnou chybou s ručním postupem, ne vadným zástupcem.
Ostatní nástroje mohou postup převzít z `core/sendto.py` (dohoda: každý nástroj spravuje jen své zástupce).

Mez: Průzkumník předá nejvýš asi 32 000 znaků cest; stovky souborů najednou je lepší přetáhnout do okna.

## 6. OCR přes OCR-boy

PDF-boy sám nečte: volá `OCRboy-cli prevod SOUBOR --proces MODEL.json --profil rychly|plny [--strany 1-3,7]`, čte události
z jeho výstupu a z modelu jen oddíl `pdf` (smlouva 1, OCR repo `docs/SMLOUVA.md`). Podrobně `docs/SYNC_OCR.md` a `docs/OCR.md`.

## 7. Zkoušky

- `tests/fake_ocrboy.py` – napodobenina `OCRboy-cli` (mluví stejným protokolem, slova bere z pravdy na bod přesně).
- `tests/fake_tool.py` – napodobenina okna sourozence (zapíše, s čím byla spuštěna).
- `tests/test_ocrboy_real.py` – skutečný OCR-boy; běží s `PDFBOY_TEST_OCRBOY=cesta\OCRboy-cli.exe`.
- CI (Windows): vedle sestaveného PDF-boy se rozbalí vydaný OCR-boy a pustí se čtení i tyto zkoušky (krok „sada Boy“, nezávazný).
