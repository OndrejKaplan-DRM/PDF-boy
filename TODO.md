# TODO

Seřazeno podle přínosu pro Ondřeje. Stav funkcí: `docs/FUNKCE.md`.

## Podněty od Ondřeje po první zkoušce (2026-12-07, snímky z jeho Windows)

Hotovo ve verzi 0.2.1:
- [x] Z historie naposledy otevřených jde mazat (Delete, pravé tlačítko, Soubor → Otevřít znovu → Vymazat seznam).
- [x] „Kódování“: text z PDF se špatnou mapou znaků se opravuje (`core/textfix.py`). Ověřeno na jeho návodu k myčce: 6 493 slov, žádné zbylé.
- [x] Zpět a Znovu na liště se seznamem kroků a údajem „jsi na kroku 5 z 12“; odložená větev místo zahození.
- [x] Pravé tlačítko: komentář, zvýraznění (i barvy), podtržení, přeškrtnutí, komentář k označenému textu.
- [x] Zvýraznění jako od fixy (nepravidelný tah, proměnlivá sytost); nastavení `annot.highlight`.
- [x] Aktivní záložka dokumentu je výrazná (bílá, tučně, modrý pruh).
- [x] Měření startu: stavový řádek po startu a Nápověda → O aplikaci (poslední, medián, nejdelší).

Další krok – verze 0.3.0 „moderní vzhled“ (velká přestavba okna). Rozhodnuto 2026-12-08 (D-023 až D-026): moderní vzhled výchozí a klasický
volbou; lišta F2–F10 skrytá, zkratky fungují dál; levý pruh se šesti nástroji; pořadí vzhled → chytré načítání (až budou čísla startu
z Ondřejova počítače) → další funkce. Nejdřív návrh okna k posouzení (snímek z testu), potom stavba:
- [~] Vzhled blíž Acrobat Readeru: **postaveno na větvi `vzhled-0.3` (2026-12-08), čeká na Ondřejovo posouzení snímků**; do `main` až po něm.
      Světlé ploché okno, 28 čárových ikon kreslených kódem, jedna horní lišta, vlevo pruh šesti nástrojů, vpravo pruh pěti panelů,
      úvodní list, klasický vzhled volbou v nastavení. Snímky: `python tests/shots.py SLOŽKA`; z Windows je dělá workflow `nahled.yml`
      (větev `ci-nahled`). Po schválení: sloučit do `main`, přečíst `ci-results`, doplnit `docs/STAV.md`.
- [~] Méně harampádí: v liště jen to nejčastější; zbytek v paletě (pole „Co chceš udělat?“, F10), pod ☰ a ve „Všech nástrojích“ řazených
      podle úkolu (levý pruh dole). Čeká na posouzení spolu se vzhledem.
- [ ] Po posouzení doladit: lišta hledání nahoře místo dole?; ikony v místních nabídkách; tmavý vzhled okna k tmavým barvám čtení.
- [ ] Chytré načítání: okno a první strana hned; nástroje (tisk, porovnání, poznámky, formuláře) načíst ve volné chvíli po startu; OCR až při použití
      (to už platí). Nejdřív změřit na T460 (O aplikaci → Start), cíl do 2000 ms; pak teprve odkládat importy – v sandboxu dělají importy vlastního
      kódu jen ~50 ms z 200, zbytek je Qt a MuPDF.
- [ ] Další funkce podle Acrobatu, které dávají smysl: volné kreslení (tužka), tvary a šipky, razítka „Schváleno/Koncept“, vyplnit a podepsat
      (křížek, fajfka, tečka, čára, uložený podpis), vodoznak, záhlaví a zápatí, číslování stran, odkazy, snímek výřezu do schránky.
- [ ] Písmena prostrkaného nadpisu („M y č k a“) spojovat do slov při kopírování.
- [ ] Oznámit ve stavovém řádku, že text dokumentu byl opraven (špatná mapa znaků), a nabídnout uložení kopie s opravenou mapou.

## Nejdřív ověřit na T460 (nejde z CI)

- [ ] Ostrost textu při měřítku Windows 125 % (CI běží při 100 %).
- [ ] Start na T460: cíl do 1 s teplý, do 2 s studený (CI: 0,6 s / 1,2 s na rychlejším stroji).
- [ ] Tisk na skutečné tiskárně (otestován jen tisk do PDF).
- [ ] Reakce antiviru na nepodepsaný PDFboy.exe.
- [ ] Nastavit jako prohlížeč F3 v Total Commanderu a vyzkoušet otevření druhého souboru do běžícího okna.

## Další funkce

- [x] OCR (use case 9) – hotovo ve verzi 0.2.0, viz `docs/OCR.md`.
- [ ] OCR, co zbývá: ověřit na Ondřejových skutečných skenech (příkaz „Vyzkoušet OCR“ a ruční kontrola několika zpráv); šikmá razítka na šedých
      a černobílých skenech; pořadí textu u fotek dvousloupcových stránek; ruční písmo se nečte vůbec (jen se nahlásí jako nepřečtená plocha);
      nabídka OCR při hledání ve složce, které přeskočilo skeny; oprava rozpoznaného slova přímo v okně výsledku.
- [ ] Word/Excel → PDF: příkaz v okně (jádro `tools.office_to_pdf` existuje, hledá LibreOffice).
- [ ] Kopírování stran mezi záložkami (Ctrl+C / Ctrl+V v organizéru).
- [ ] Vodoznak, číslování stran, záhlaví a zápatí, ořez stran.
- [ ] Tisk: brožura a víc stran na list vlastním kódem (teď to umí jen ovladač tiskárny).
- [ ] Vyplňování formuláře kliknutím přímo na pole ve stránce; přepínače (radio).
- [ ] Přiřazení k .pdf z aplikace (jen pro uživatele, vratně).
- [ ] Přesun a změna velikosti vložené poznámky myší.

## Dluhy

- [ ] Testy pro: okno porovnání, režimy barev, jednu instanci, EPUB/XPS.
- [x] `ui/view.py` (563 → 364) a `ui/mainwin.py` (576 → 394) rozděleny 2026-12-08: stavba okna je v `ui/chrome.py`, úvodní seznam
      v `ui/welcome.py`, text a výběr ve `ui/view_text.py`, kreslení ve `ui/view_paint.py`.
- [~] CI hlídá rozpočet startu z `project.json` → `budgets` varováním (`packaging/start_budget.py`, test `tests/test_ci_tools.py`):
      věta jde do `out/start.txt`, `out/stav.txt` a k běhu v GitHubu; tvrdá brána to není, první start na serveru kolísá. Zatím jen na větvi
      `vzhled-0.3` – v CI se poprvé pustí po sloučení do `main` (krok workflow na Windows neověřen).
- [ ] Sestavení `main` 6e41ac1 (běh 48029587473): testy na Windows trvaly 19 min 14 s místo asi 3 minut a prošly; příčina neznámá
      (podezření: čekání OCR z Windows po násilně ukončené instalaci češtiny). Na větvi přidán `--durations=8` a limit kroku 25 minut;
      po příštím sestavení přečíst nejpomalejší testy v `out/pytest.txt`. Zvážit vyhození kroku instalace českého OCR (nikdy nedoběhl).
- [ ] Podnět pro STANDARDS: katalog nemá typ „desktopová aplikace v Pythonu“ (viz `denik/podnety/pdf-boy.md`).
