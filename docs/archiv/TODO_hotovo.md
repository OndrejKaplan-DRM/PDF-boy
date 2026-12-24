# Hotové položky z TODO (odloženo 2026-12-24)

## Po zkoušce 0.8.0 (2026-12-12, tři hlasové zprávy; doslova v `docs/ZADANI.md` → poslední oddíl)

- [x] Převod do Wordu a Excelu jde opakovat (0.8.0 jen poprvé); samostatná okna pracovních kopií; dotaz u stejného dokumentu
      a při zavření hlavního okna (D-055).
- [x] Kontrola nejistých míst: výřez originálu, jiné čtení, důvod; potvrdit / použít jiné čtení / přepsat; tři barvy; Word se
      zvýrazněním a komentáři, Excel s výplní (D-056).
- [x] Volba 1a: převod skenů a fotek čte OCR-boy, když je vedle (D-057).
- [x] Výsledek OCR říká, co se uložilo; „Otevřít kopii s textem“ je vidět; tlačítko „Zkontrolovat a převést do Wordu
      a Excelu…“ nad týmž čtením (D-058).
- [x] Obrázek s textem: nabídka po otevření, OCR i převod (D-059). Pár velikostí písma v kopii po OCR-boy (D-060).
- [x] Kontrola před pushem proti soukromým zkušebním dokumentům, zkušební hodnoty jako vymyšlená sada (D-061).
- [x] **3b – 0.10.0** (D-062, D-063): víc souborů přetažených do okna nabídne Sloučit; strany mezi dokumenty schránkou
      (Ctrl+C, Ctrl+X, Ctrl+V) i tažením přes záložku.

## Podněty od Ondřeje po první zkoušce (2026-12-07, snímky z jeho Windows)

- [x] Z historie naposledy otevřených jde mazat (Delete, pravé tlačítko, Soubor → Otevřít znovu → Vymazat seznam).
- [x] „Kódování“: text z PDF se špatnou mapou znaků se opravuje (`core/textfix.py`). Ověřeno na jeho návodu k myčce: 6 493 slov, žádné zbylé.
- [x] Zpět a Znovu na liště se seznamem kroků a údajem „jsi na kroku 5 z 12“; odložená větev místo zahození.
- [x] Pravé tlačítko: komentář, zvýraznění (i barvy), podtržení, přeškrtnutí, komentář k označenému textu.
- [x] Zvýraznění jako od fixy (nepravidelný tah, proměnlivá sytost); nastavení `annot.highlight`.
- [x] Aktivní záložka dokumentu je výrazná (bílá, tučně, modrý pruh).
- [x] Měření startu: stavový řádek po startu a Nápověda → O aplikaci (poslední, medián, nejdelší).
- [x] Vzhled blíž Acrobat Readeru (verze 0.3.0, Ondřej schválil 2026-12-08 na snímcích z Windows): světlé ploché okno, 28 čárových ikon
      kreslených kódem, jedna horní lišta, vlevo pruh šesti nástrojů, vpravo pruh pěti panelů, úvodní list, lišta hledání nahoře;
      klasický vzhled volbou v nastavení. Snímky: `python tests/shots.py SLOŽKA`; z Windows workflow `nahled.yml` (větev `ci-nahled`).
- [x] Méně harampádí: v liště jen to nejčastější; zbytek v paletě (pole „Co chceš udělat?“, F10), pod ☰ a ve „Všech nástrojích“ řazených
      podle úkolu (levý pruh dole).

## Po zkoušce 0.3.0 (2026-12-08 14:49) – hotovo ve verzi 0.4.0 (Ondřej schválil 2026-12-08 18:23, vydáno)

- [x] Lišta a nabídky vždy dostupné, Soubor/Úpravy vidět (D-035); [x] lišta s popisky, Export, Zpět/Znovu, Uložit (D-037);
  [x] pravé tlačítko s ikonami a víc voleb (D-038); [x] dotaz Uložit / Neukládat / Zrušit; [x] komentáře a časy ve stavovém řádku;
  [x] vzhled 30 % k PicsVieweru / Total Commanderu (D-036); [x] rozbitá vrstva skenu → Rozpoznat znovu (D-039).
- [x] **OCR fotek z mobilu – 0.5.0 (D-040):** body 1 a 4 hotové (narovnání listu i přes okraj, obrázek s umístěním, 2 nové druhy fotek v měření); body 2 a 3 zbývají.
- [x] (0.5.0) Textová vrstva z mobilní skenovací aplikace (Paper Capture): `docinfo.layer_quality` ji u formuláře nepozná (vrací None,
  řádky podle bloků MuPDF jsou krátké) → řádky podle polohy; producent „Paper Capture“/„Adobe Scan“ → vždy nabídnout „Rozpoznat znovu“.
  Semafor u stránky s vrstvou nesmí psát „nepodařilo se přečíst skoro nic“.

## Kritika 2026-12-10 (snímky, převedený .docx a hlasová zpráva)

- [x] OCR: druhé čtení hlasuje místo veta, rozhodčí čtení sporných slov a čísel, slovník z jazykových dat – 0.6.2 (D-044).
- [x] Textová vrstva po řádcích, třídy velikostí písma – 0.6.2 (D-045).
- [x] Průběh OCR a převodu po krocích s časem; výsledek převodu se otevře ve Wordu a Excelu; očíslované kopie místo .bak;
      otočená strana v kopii po OCR – 0.6.2 (D-046).
- [x] Větev `vzhled-0.7` schválena 2026-12-10 („2a“) a vydána jako 0.7.0 (D-033): čtecí rámeček během OCR a převodu (`ui/ocr_live.py`),
      O aplikaci bez gongu a uspořádané, oddělené záložky, Ctrl/Shift+klik na záložky + „Sloučit otevřené dokumenty“ (Ctrl+Shift+M),
      jasnější titulek dialogu sloučení souborů („Vyber soubory ke sloučení… uložíš je až potom“), okno „Převod – pracovní kopie“.
- [x] **Sada Boy (Ondřej 2026-12-11, 1a–4a) – hotovo v 0.8.0** (D-047 až D-053): OCR přes OCR-boy, vlastní OCR zmrazené
      jako nouzové; složka `Boy\`, `nastroj.json`, „Otevřít v…“; „Odeslat do“; test rozpočtu kroků ≤ 3 pro 8 běžných úkolů.

## Skutečné skeny (Ondřejův balík RoughScans, 2026-12-08 noc; měřítko `tests/real_bench.py`, D-042)

- [x] 0.6.1: pomlčkové výplně, maska razítek z barevnosti, formuláře bez linek jako tabulky, rámečky přes dva řádky, čísla bez
      mezery tisíců; slova 83,5 → 93,0 %, Excel 29,8 → 69,0 % (`docs/STAV.md` → 0.6.1).

## Nové velké funkce (Ondřej 2026-12-08 19:58, `docs/ZADANI.md` → poslední oddíl; návrh v odpovědi téže sešny, čeká na volby)

- [x] **Jádro převodu do Wordu a Excelu – 0.6.0 (D-041)**, příkaz v Nástrojích a v Export ▾; měření `docs/PREVOD_MERENI.md`.

## Nejdřív ověřit na T460 (nejde z CI)

- [x] Reakce antiviru na nepodepsaný PDFboy.exe: SmartScreen varuje (Ondřejovy snímky 2026-12-08) → Odblokovat zip, nebo podpis (výše).

## Další funkce

- [x] OCR (use case 9) – hotovo ve verzi 0.2.0, viz `docs/OCR.md`.
- [x] Kopírování stran mezi záložkami (Ctrl+C / Ctrl+V v organizéru) – 0.10.0 (D-063).

## Dluhy

- [x] `ui/view.py` (563 → 364) a `ui/mainwin.py` (576 → 394) rozděleny 2026-12-08: stavba okna je v `ui/chrome.py`, úvodní seznam
      v `ui/welcome.py`, text a výběr ve `ui/view_text.py`, kreslení ve `ui/view_paint.py`.
- [x] CI hlídá rozpočet startu z `project.json` → `budgets` varováním (`packaging/start_budget.py`, test `tests/test_ci_tools.py`):
      věta jde do `out/start.txt`, `out/stav.txt` a k běhu v GitHubu; tvrdá brána to není, první start na serveru kolísá.
- [x] Sestavení `main` 6e41ac1 (běh 48029587473) bylo po 50 minutách zrušeno: celý běh 3–7× pomalejší (testy 1147 s místo 161 s, teplý
      start sestavené aplikace 3,2–3,5 s místo 0,65 s, měření OCR nedoběhlo). Byl to pomalý server: další sestavení téhož kódu
      (99316ae, běh 48038929199) mělo testy za 164 s a start 0,50 s. Krok testů má teď `--durations=8` a limit 25 minut.
