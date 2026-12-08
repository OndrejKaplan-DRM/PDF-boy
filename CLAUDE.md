# Pravidla pro každou sešnu

Krátké schválně. Podrobnosti v `docs/`.

## Na začátku

1. Přečti `docs/STAV.md` (kde jsme skončili), `TODO.md`, `.std/lessons.md` a Varování v `.std/digest.md`.
2. `pip install --break-system-packages -r requirements.txt -r requirements-dev.txt` (PyMuPDF **1.28.2**, ne 2.x). Pak `python packaging/get_tessdata.py` (bez dat se testy OCR přeskočí).
3. `python3 <STANDARDS>/scripts/std.py session start "co dnes" --repo .` – jako první příkaz sešny, ne zpětně (jinak je trvání sešny v deníku nesmysl).

## Kde co je

| Otázka | Soubor |
|---|---|
| Zadání doslova a Ondřejova upřesnění | `docs/ZADANI.md` |
| Co je hotové, co ne, co bylo ověřeno kde | `docs/STAV.md` |
| Seznam funkcí, operací a use casů | `docs/FUNKCE.md` |
| Proč je to takhle | `docs/DECISIONS.md`, `.std/journal.jsonl` |
| Kde je který modul | `docs/MAP.md` (generuje `std.py map`) |
| Příkazy, zkratky, nabídky | `src/pdfboy/ui/menus.py` (jediné místo) |
| OCR: jak funguje, meze, jak číst semafor | `docs/OCR.md`; měření na 100 případech `docs/OCR_MERENI.md` (generuje `tests/ocr_bench.py`) |
| Nastavení a jeho meze | `src/pdfboy/config.py` → `SCHEMA` (jediné místo) |
| Vzhled: barvy, šablona stylů, ikony, rozložení moderního okna | `ui/theme.py`, `ui/style.py`, `ui/glyphs.py`, `ui/chrome_modern.py` (klasický: `ui/chrome.py`) |
| Snímky okna k posouzení vzhledu | `python tests/shots.py SLOŽKA`; z Windows push větve `vzhled-…` → workflow `nahled.yml` → větev `ci-nahled` |

## Stavba

- `src/pdfboy/core/` – operace nad PDF, **bez Qt**. Vše tu jde testovat bez okna.
- `src/pdfboy/ui/` – okno (Qt). Dialogy v testech nahrazují `dialogs.ask_hook` a `dialogs.confirm_hook`.
- `VDoc` (`core/vdoc.py`) je seznam odkazů na strany zdrojů. Stránkové operace mění jen seznam; PDF vzniká v `build()`.

## Pravidla

- Originál je svatý: nic nezapisuj jinak než přes `safeio.atomic_write`; přepis jen po potvrzení a se zálohou.
- Po `doc.authenticate()` **nikdy nevolej `doc.needs_pass`** (MuPDF zahodí klíč, uložení s KEEP vyrobí nečitelný soubor).
- PyMuPDF neumí více vláken: vykreslování jen v hlavním vlákně, po dlaždicích (`ui/render.py`).
- Nový příkaz = jeden řádek v `menus.register` (+ případně v `MENUS`); nová nastavitelná hodnota = řádek v `SCHEMA`.
- Repo je veřejné: žádná skutečná PDF, jména ani cesty z Ondřejova počítače. Zkušební PDF vyrábí `tests/gen_pdfs.py`.
- Aplikace nesmí použít síť.
- OCR (`core/ocr*.py`) a Pillow se do okna nenačítají: okno pouští `PDFboy-cli ocr --json` jako proces (`ui/ocr_ui.py`). Hlídá to test
  `test_window_start_does_not_load_ocr`. Jazyková data stahuje `python packaging/get_tessdata.py` (při sestavení a před testy), do gitu nepatří.
- Změna v rozpoznávání → znovu `python tests/ocr_bench.py --out docs/OCR_MERENI.md` (7 minut) a porovnat souhrn; meze semaforu jsou v `core/ocr_out.py`.
- Test okna nesmí otevřít skutečný modální dialog (visel by): hooky zruš až po zavření okna.
- Změnu vzhledu dělej na větvi `vzhled-…` a nech ji Ondřeje posoudit na snímcích z Windows; do `main` (a tím do vydání) až po schválení.
  Oba vzhledy (moderní výchozí, klasický volbou) staví týž kód a musí projít testy; barvy jen z `ui/theme.py`, ikony jen z `ui/glyphs.py`.
- Deník piš při události: `std.py log dec|bug|exp|warn|win` hned po rozhodnutí, nalezené příčině nebo skončeném pokusu (i neúspěšném, s čísly
  mezikroků), ne dávkou před commitem.
- Před commitem: `python -m pytest tests -q` a `std.py check . --ratchet`.
- Sestavení pro Windows a zkoušku tam dělá CI po pushi do `main`; výsledek čti z větve `ci-results`
  (`git fetch --depth=1 origin ci-results && git show FETCH_HEAD:out/stav.txt`).

## Standardy

Projekt je připojen ke [STANDARDS](https://github.com/OndrejKaplan-DRM/STANDARDS) (skill `sw-standardy`), etapa v `project.json`.
`std.py session start` / `session end`; na konci každé sešny zkopíruj `.std/journal.jsonl` do
`STANDARDS/denik/journal/pdf-boy.jsonl` (spojením, ne přepsáním), vygeneruj `denik/global.md`, commit a push.
Katalog je psaný pro webové aplikace v JS: s typem `tool` se z 50 standardů týká 27 (do křivky etapy se počítá 25), zbylých 23 nástroj hlásí jako „netýká se“ (výjimky ve `.std/waivers.json` nejsou žádné). Co nástroj neměří, a přesto platí: schéma nastavení, registr příkazů, úklid záložky. Podněty ke katalogu: `STANDARDS/denik/podnety/pdf-boy.md`.

## Na konci

Aktualizuj `docs/STAV.md` a `TODO.md`, `std.py session end "shrnutí"`, deník do STANDARDS, commit, push.
