# Pravidla pro každou sešnu

Krátké schválně. Podrobnosti v `docs/`.

## Na začátku

1. Přečti `docs/STAV.md` (kde jsme skončili), `TODO.md`, `.std/lessons.md` a Varování v `.std/digest.md`.
2. `pip install --break-system-packages -r requirements.txt -r tests/requirements.txt` (PyMuPDF **1.28.2**, ne 2.x). Pak `python packaging/get_tessdata.py` (bez dat se testy OCR přeskočí).
3. `python3 <STANDARDS>/scripts/std.py session start "co dnes" --repo .` – jako první příkaz sešny, ne zpětně (jinak je trvání sešny v deníku nesmysl).
   Když STANDARDS nejde připojit, `std.py` je i v uloženém skillu `sw-standardy` (`scripts/std.py`).
4. `git config core.hooksPath packaging/hooks` – push se pak sám zastaví, když kontrola úniku nevyjde „čisté“ (2026-12-25 odešel
   commit dřív, než jsem si její výsledek přečetla; šlo naštěstí jen o obecná křestní jména z testu).

Paměť projektu je v repu, ne v předávkách na claude.ai: stav `docs/STAV.md` (oddíl „Kde začít příště“), rozhodnutí `docs/DECISIONS.md`,
průběh a slepé uličky `.std/journal.jsonl` (výtah `.std/digest.md`), ověřená pravidla `.std/lessons.md`. Dlouhé předávky číst netřeba.

## Kde co je

| Otázka | Soubor |
|---|---|
| Zadání doslova a Ondřejova upřesnění | `docs/ZADANI.md` |
| Co je hotové, co ne, co bylo ověřeno kde | `docs/STAV.md` |
| Seznam funkcí, operací a use casů | `docs/FUNKCE.md` |
| Proč je to takhle | `docs/DECISIONS.md`, `.std/journal.jsonl` |
| Kde je který modul | `docs/MAP.md` (generuje `std.py map`) |
| Dlouhé předávky sešn (mapa chatu; čti jen při nejasnostech) | `docs/predavky/RRRR-MM-DD.md` |
| Příkazy, zkratky, nabídky | `src/pdfboy/ui/menus.py` (jediné místo) |
| Převod do Wordu a Excelu: jak funguje, meze, měření | `docs/PREVOD.md`, `docs/PREVOD_MERENI.md` (generuje `tests/conv_bench.py`) |
| Kontrola nejistých míst (pruh, tři barvy, značky ve Wordu a Excelu), převod přes OCR-boy, okno výsledku OCR | `docs/PREVOD.md` → Kontrola; `ui/convert_review.py`, `core/conv_boy.py`, `ui/ocr_result.py` |
| Sada Boy: hledání sourozenců, `nastroj.json`, „Otevřít v…“, `--sloucit`, „Odeslat do“ | `docs/SADA_BOY.md` (`core/suite.py`, `core/sendto.py`, `ui/suite_ui.py`, `ui/sendto_ui.py`) |
| OCR přes OCR-boy: volání, smlouva, co čteme, podněty pro ně | `docs/OCR.md` (nahoře), `docs/SYNC_OCR.md` (dole); kód `core/ocrboy*.py` |
| Rozpočet „běžný úkol ≤ 3 kroky“ | `tests/steps.py` (počítadlo), `tests/test_steps.py`, tabulka v `docs/FUNKCE.md` |
| Strany mezi dokumenty (schránka, tažení přes záložku) a víc souborů přetažených do okna | `ui/ops_tabs.py`, `tests/test_pages_clip.py` (D-062, D-063) |
| „Přečíst sken“: jedno tlačítko → čtení → pracovní kopie → Uložit Word / Excel / PDF s textem | `ui/read_ui.py`, `tests/test_read_ui.py` (D-065); běh čtení `ui/ocr_ui.py`, okno `ui/convert_win.py` (stavba `ui/convert_build.py`) |
| Spuštění cizího programu, otevření souboru, složky a odkazu (čisté prostředí, D-120) | `core/outside.py`, `ui/opener.py` (jediná místa) |
| Práce na pozadí (spuštění procesu, průběh, zrušení, úklid) pro čtení i převod | `ui/job.py` (jediné místo, D-066) |
| Operace z okna: uložit a sloučit / strany / zobrazení a hledání / strany mezi dokumenty | `ui/ops.py` / `ops_pages.py` / `ops_view.py` / `ops_tabs.py` |
| Víc oken programu: přesun dokumentu, co mají okna společné, zavírání a konec programu | `ui/windows.py`, `tests/test_windows.py` (D-113) |
| Průzkumník: záložka, strom, dlaždice / obsah složky a fronta náhledů / pracovní proces | `ui/explorer.py` / `ui/explorer_model.py` / `core/thumbs.py` (D-067) |
| Příkazová řádka | `cli.py` → `VERBS` (OCR a převod `ocr_cli.py`) |
| Pomocníci testů okna a přípravky `app`, `win`, `owin`, `work` | `tests/uihelp.py`, `tests/conftest.py` (mezi testy se nic neimportuje) |
| Co se v chybách opakuje a co s tím (rozbor deníku) | `docs/ROZBOR_DENIKU.md` |
| Starší verze a hotové úkoly | `docs/archiv/` (číst jen při dohledávání) |
| Co je označené k začernění a že to nejde ven čitelné (tisk, obrázky, text, výtah) | `core/vdoc.py` → `marked`, `outgoing`; `tests/test_marked_stays_in.py` (D-119); čekající značky při jiné úpravě `core/owners.py` → `aside` (D-126), náhodné sledy úprav `tests/test_random_marks.py` (D-127) |
| Začerněný údaj jinde v dokumentu: jména a čísla / skrytá místa (ořez, vrstvy, pole, podpis) / dialog | `core/leftover.py` / `core/unseen.py` (D-102, D-114, D-116) / `ui/ops.py` → `_elsewhere` |
| Poškozený soubor: seznam stran (D-117) / poznámky bez vlastního objektu (D-115) / úpravy a zápis, aby se neztratily (D-124) | `core/pagetree.py` / `core/owners.py` → `settle`; obojí volá `vdoc.open_source` / `core/steady.py` (dokument se zapisuje jen přes něj) |
| Chyba, kterou nikdo nezachytil (dialog, D-125) | `ui/alarm.py` |
| Schránka: strany / poznámka, podpis, razítko (co z ní smí do druhého souboru) / text z místa k začernění jako █ | `ui/ops_tabs.py` → `hold` / `core/noteclip.py` → `KEYS`, `ui/note_clip.py` (D-128) / `core/leftover.py` → `veiled` (D-129) |
| OCR: jak funguje, meze, jak číst semafor | `docs/OCR.md`; měření na 120 případech `docs/OCR_MERENI.md` (generuje `tests/ocr_bench.py`, `--poskozeni foto` jen fotky) |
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
  Ani hodnoty opsané z jeho dokumentů (jména, čísla, data, částky): napodobenina má od první verze vše vymyšlené.
- Aplikace nesmí použít síť.
- OCR čte OCR-boy (D-047); vestavěné OCR (`core/ocr*.py`) je zmrazené nouzové – neladit, chyby čtení hlásit jako podnět
  sešně OCR-boy (`docs/SYNC_OCR.md`, repo OCR jen číst). Sourozence v testech hrají napodobeniny `tests/fake_ocrboy.py`
  a `tests/fake_tool.py`; skutečný OCR-boy: `PDFBOY_TEST_OCRBOY=cesta/OCRboy-cli python -m pytest tests/test_ocrboy_real.py`.
- Sada (`core/suite.py`) a zástupci (`core/sendto.py`) se při startu okna nenačítají; do profilu uživatele se nezapisuje nic
  bez výslovného potvrzení.
- OCR (`core/ocr*.py`), Pillow, numpy a OpenCV (fotky, D-040) se do okna nenačítají: okno pouští `PDFboy-cli ocr --json` jako proces (`ui/ocr_ui.py`). Hlídá to test
  `test_window_start_does_not_load_ocr`. Jazyková data stahuje `python packaging/get_tessdata.py` (při sestavení a před testy), do gitu nepatří.
- Změna v rozpoznávání → znovu `python tests/ocr_bench.py --out docs/OCR_MERENI.md` (asi 10 minut) a porovnat souhrn; meze semaforu jsou v `core/ocr_out.py`.
- Nová operace nad PDF = řádek v `tests/all_edits.py` (zkusí se sama v poškozeném souboru a mezi označením k začernění a uložením)
  a patří i do náhodné práce v `tests/test_second_reader.py` (model a druhý čtenář pypdf: v souboru je přesně to, co má), nový příkaz okna do `tests/test_random_window.py`; co smí změnit, patří do tabulky `MAY` v `tests/test_commands_keep.py`. Volání knihovny, po kterých data mizí potichu, smějí být jen tam, kde to
  dovolí `tests/test_guards.py`. Před vydáním delší běh: `NAHODA=20:26 NAHODA_KROKU=900 python -m pytest tests/test_random_window.py`
  a `NAHODA=20:220 python -m pytest tests/test_second_reader.py` (asi 5 minut); po změně úprav nebo začernění i `NAHODA=0:1200 … tests/test_random_marks.py`.
- Číslo objektu platí jen ve svém souboru, dokument jich mívá víc: množiny a slovníky čísel vést podle zdroje (D-127).
- Test okna nesmí otevřít skutečný modální dialog (visel by): hooky zruš až po zavření okna.
- Příkaz, který z hlavního okna spouští práci nebo otevírá okno, má test **opakovaného použití z hlavního okna** (dvakrát až
  třikrát, s jiným souborem, se zavřením výsledku mezi tím) – 0.8.0: převod šel jen poprvé a jednorázové testy to neviděly.
  Otevírání okna ve slotu obal a chybu ukaž dialogem (výjimka ve slotu je v okenní aplikaci neviditelná).
- Změnu vzhledu dělej na větvi `vzhled-…` a nech ji Ondřeje posoudit na snímcích z Windows; do `main` (a tím do vydání) až po schválení.
  Oba vzhledy (moderní výchozí, klasický volbou) staví týž kód a musí projít testy; barvy jen z `ui/theme.py`, ikony jen z `ui/glyphs.py`.
- Deník piš při události: `std.py log dec|bug|exp|warn|win` hned po rozhodnutí, nalezené příčině nebo skončeném pokusu (i neúspěšném, s čísly
  mezikroků), ne dávkou před commitem.
- Před commitem: `ruff check src tests packaging build.py spustit.py`, `python -m pytest tests -q` (rychlá část `-m "not slow"`) a `std.py check . --ratchet`. Před pushem navíc
  `python3 <OCR-testdata>/nastroje/unik.py .` – musí vyjít „čisté“ (porovná repo se soukromými přepisy: jména, čísla, data,
  částky; neškodná slova se povolují v `unik_ok.txt` tamtéž). Totéž nad deníkem ve STANDARDS, je také veřejný.
- Sestavení pro Windows a zkoušku tam dělá CI po pushi do `main`; výsledek čti z větve `ci-results`
  (`git fetch --depth=1 origin ci-results && git show FETCH_HEAD:out/stav.txt`).

## Ondřej (zadavatel a jediný uživatel)

- Česky, tyká; vývojářka je Kristína (ženský rod). Rozhodnutí nabízet jako rychlé volby („1a 2b“) s doporučením. Nepochlebovat.
- Chce důležité „na ráně“, zbytek na 2–3 kliknutí, funkcí víc než míň, start do 2 s; vzhled mezi Acrobat Readerem, PicsViewerem (30 %)
  a Total Commanderem. Nic, co potřebuje, nesmí být schované (0.3.0: „Vše jsi až moc schovala“).
- Nesnáší podbízení (doporučené nástroje, dlaždice, výzvy, reklamy): přehledy nástrojů jen do záložky nebo panelu, na očích jen urgentní
  a OCR. Chce hustší text než Acrobat (o 50 %, displej T460). Výběr nástrojů Acrobatu: `docs/ZADANI.md` → poslední upřesnění.
- Nedávat mu technické úkoly (měřítko 125 %, čísla z dialogů, barvy semaforu): údaj ať ukáže aplikace sama; ptát se na to, co vidí.
- Chce mít kontrolu a orientaci (2026-12-12): vždy vidět, co program právě dělá, co přečetl nejistě a co kam uložil; výsledek,
  do kterého nejde zasáhnout, je pro něj „na prd“. Raději o 60 % déle a názorně. Konečný výsledek čtení skenu je Word se
  značkami, ne PDF s vrstvou. Zprávy posílá i hlasem (skill `prepis-hlasove-zpravy`); doslova jsou v `docs/ZADANI.md`.
- Jeho snímky a skeny obsahují osobní údaje třetích osob: nic z nich do repa, testů ani dokumentů (napodobeniny `tests/gen_pdfs.py`,
  `tests/layer_sample.py`). PicsViewer (`OndrejKaplan-DRM/PicsViewer`) staví jiná sešna: jen číst.

## Pasti (ověřené; důkazy v `.std/lessons.md` a deníku)

- Klon sešny bývá mělký: „commity mimo `main`“ ověřuj až po `git fetch --unshallow` (2026-12-11: sloučené větve vypadaly jako 27 a 31
  commitů napřed). Mazání vzdálených větví proxy sandboxu odmítá (HTTP 403) i se souhlasem – maže Ondřej na GitHubu.

- Převod nastavení (`config.RESETS`) musí vrátit všechny klíče viditelnosti; jediná cesta k funkci nesmí ležet v prvku, který jde
  schovat (`chrome.ensure_reachable`, `tests/test_reach.py`). Snímky z CI startují s čistým nastavením – starý soubor nastavení neukážou.
- Výchozí místní nabídka `QMainWindow` schová lišty natrvalo přes uložené rozložení → v moderním vzhledu je vypnutá.
- Snímky z Windows jen ve skutečném okně (offscreen tam nemá písma); tučné písmo `bold`, ne 600; ikony kreslit `velikost × měřítko`.
- `--selftest` běží v CI jen nad sestavenou aplikací: před sloučením do `main` ho pusť místně (`python spustit.py --selftest SLOŽKA`).
- Testy okna běží ve Windows bez písem (každý znak je široký jako vysoký). Změna rozložení nebo popisků → před pushem i
  `python packaging/testy.py --bez-pisem [soubory]`; skutečné šířky ve Windows ověřuje jen `--selftest`.
- Stav běhů CI: `curl https://api.github.com/repos/OndrejKaplan-DRM/PDF-boy/actions/runs` (token `gh` v sandboxu neplatí). Push jen
  dokumentů (`docs/`, `*.md`, `.std/`) sestavení nespustí (filtr `paths` v `build.yml`). Konflikt v `docs/MAP.md` → znovu `std.py map`.
- Výjimka nesmí utéct z `closeEvent` (ani z jiné události Qt) při `close()` volaném z Pythonu: PySide si nechá neplatnou obálku a pozdější
  nesouvisející volání spadne. Úklid proto v `try` a chyba do `self.trouble` (`MainWindow.closeEvent`, D-113).
- Ikony Acrobatu nekopírovat (patří Adobe, repo je veřejné): vlastní tahy v `ui/glyphs.py` v podobném stylu.

## Standardy

Projekt je připojen ke [STANDARDS](https://github.com/OndrejKaplan-DRM/STANDARDS) (skill `sw-standardy`), etapa v `project.json`.
`std.py session start` / `session end`; na konci každé sešny zkopíruj `.std/journal.jsonl` do
`STANDARDS/denik/journal/pdf-boy.jsonl` (spojením, ne přepsáním), vygeneruj `denik/global.md`, commit a push.
Katalog je psaný pro webové aplikace v JS: s typem `tool` se z 50 standardů týká 27 (do křivky etapy se počítá 25), zbylých 23 nástroj hlásí jako „netýká se“ (výjimky ve `.std/waivers.json` nejsou žádné). Co nástroj neměří, a přesto platí: schéma nastavení, registr příkazů, úklid záložky. Podněty ke katalogu: `STANDARDS/denik/podnety/pdf-boy.md`.

## Na konci

Aktualizuj `docs/STAV.md` (hlavně „Kde začít příště“) a `TODO.md`, `std.py session end "shrnutí"`, deník do STANDARDS, commit, push.
Předávka = tyto soubory v repu; do projektu na claude.ai stačí krátký startovní prompt, který na ně odkáže. Dlouhou předávku
(skill `session-handoff`) ulož i do `docs/predavky/RRRR-MM-DD.md` – bez názvů Ondřejových dokumentů a příloh (repo je veřejné).
