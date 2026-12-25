# PDF-boy

Přenosná čtečka a sada nástrojů pro PDF pro Windows. Čte rychle, strany skládá tažením, originál nikdy nepřepíše bez dotazu
a nepoužívá síť. Moderní světlý vzhled s ikonami kreslenými kódem, řádkem nabídek, lištou s popisky a lištou F2–F10; klasický ve stylu Total Commanderu / Windows XP je volbou v nastavení. Vpravo dole ukazuje, jak dlouho trval start a otevření dokumentu. Jen pro vlastní použití (Ondřej Kaplan), ne pro komerci.

## Stažení a spuštění

1. Stáhni **[PDFboy-win64.zip](https://github.com/OndrejKaplan-DRM/PDF-boy/releases/latest/download/PDFboy-win64.zip)**.
2. Rozbal kamkoli (třeba `C:\Nastroje\PDFboy`) a spusť `PDFboy.exe`. Nic se neinstaluje.
3. Nastavení se ukládá do podsložky `config` vedle programu.

## Co umí

| Oblast | Funkce |
|---|---|
| Čtení | souvislé rolování, zoom v místě kurzoru, dvě strany vedle sebe, záložky dokumentů, osnova, historie skoků, sépiový a tmavý režim, pamatuje si stranu a zoom každého souboru, soubor nezamyká a po změně na disku ho načte znovu |
| Průzkumník (Ctrl+Shift+O) | strom složek a náhledy PDF, filtr jména, sloučení označených souborů |
| Hledání | v dokumentu při psaní, bez ohledu na háčky a čárky, i slova rozdělená na konci řádku; ve všech PDF ve složce; kopírování spojuje řádky do odstavců |
| Organizér (F4) | přesun stran tažením, mazání, otáčení, zdvojení, vložení PDF a obrázků (i přetažením z Průzkumníka), výměna strany za sken, krok zpět |
| Úpravy strany | oprava textu písmem dokumentu (E), psací stroj, razítka, kreslení, zvýraznění a komentáře, vodoznak, čísla stran, záhlaví a pata, ořez, začernění, které jde ze souboru opravdu pryč (i všechny nálezy hledání najednou) |
| Formuláře | vyplnění kliknutím přímo do pole, Tab na další; přepínače s popisky ze strany |
| Soubory | sloučení, rozdělení (po N, rozsahy, záložky), vytažení stran, zmenšení s náhledem kvality a cílovou velikostí, strany jako obrázky, text do souboru |
| Bezpečí dat | Ctrl+S uloží do originálu (poprvé po potvrzení; předchozí verze zůstane jako očíslovaná kopie `soubor (1).pdf`), kopie Ctrl+Shift+S / F2; zavření s neuloženými změnami se vždy zeptá Uložit / Neukládat / Zrušit; zápis přes dočasný soubor, varování u podepsaných PDF, kontrola uloženého souboru ještě před výměnou; po pádu programu nebo počítače nabídne neuloženou práci |
| Info | technický rentgen: rozměry, písma, obrázky a DPI, šifrování a oprávnění, podpisy, JavaScript, přílohy, co zabírá místo |
| Převod do Wordu a Excelu | sken, fotka nebo PDF → .docx (odstavce, tabulky, razítka) a .xlsx (tabulky, čísla jako čísla); přepočet tabulek a nejistá místa žlutě – `docs/PREVOD.md` |
| OCR skenů | rozpoznání textu česky a anglicky bez internetu: prohledávatelná kopie (obraz se nemění), text, tabulky do CSV; narovná sklon i otočení, razítka čte zvlášť; semafor spolehlivosti a seznam míst ke kontrole s výřezy obrazu; běží na pozadí – popis a meze v `docs/OCR.md` |
| Ostatní | metadata (úprava, vymazání včetně XMP), heslo AES-256 a oprávnění, odstranění hesla, porovnání dvou verzí, tisk a náhled tisku, paleta příkazů (F10), přemapování zkratek, příkazová řádka `PDFboy-cli.exe` |

Přehled kláves: `F1` v aplikaci nebo `packaging/CTI-ME.txt`. Úplný seznam funkcí a stav: `docs/FUNKCE.md`, `docs/STAV.md`.

## Vývoj

```text
pip install -r requirements.txt -r tests/requirements.txt
python packaging/get_tessdata.py         # jazyková data pro OCR (8 MB, do složky ocr/tessdata)
python spustit.py soubor.pdf            # spuštění ze zdrojů
python -m pytest tests -q                # testy jádra i okna (bez obrazovky)
python build.py                          # sestavení: přenosná složka dist/PDFboy + otisky SHA256SUMS
```

Sestavení a zkoušky na Windows běží v GitHub Actions (`.github/workflows/build.yml`); protokoly a snímky okna z Windows
jsou ve větvi `ci-results`. Pravidla pro vývojové sešny: `CLAUDE.md`.

## Paměť projektu (pro další vývojové sešny)

| Co | Soubor |
|---|---|
| Pravidla pro každou sešnu, jak pracovat s Ondřejem, pasti | [`CLAUDE.md`](CLAUDE.md) |
| Kde jsme skončili a čím začít příště | [`docs/STAV.md`](docs/STAV.md) |
| Co zbývá udělat | [`TODO.md`](TODO.md) |
| Zadání doslova a Ondřejova upřesnění (i přání k dalšímu vzhledu) | [`docs/ZADANI.md`](docs/ZADANI.md) |
| Rozhodnutí a proč | [`docs/DECISIONS.md`](docs/DECISIONS.md) |
| Co se změnilo ve verzích | [`CHANGELOG.md`](CHANGELOG.md) |
| Deník pokusů a ověřené lekce | [`.std/journal.jsonl`](.std/journal.jsonl), výtah [`.std/digest.md`](.std/digest.md), [`.std/lessons.md`](.std/lessons.md) |

## Licence

AGPL-3.0 (soubor `LICENSE`), protože aplikace stojí na PyMuPDF/MuPDF (AGPL-3.0, Artifex). Qt for Python je pod LGPL-3.0.
Podrobnosti v `credits.json`. Vyvíjeno s Claude (Anthropic) podle zadání v `docs/ZADANI.md`.
