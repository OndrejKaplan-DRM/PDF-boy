# Stav a předávka

Poslední sešna: **2026-12-17 až 12-18 (8. sešna)** – Ondřejovy volby „1a 2a 3a 4a 5a 6a 7a 8a“ (`docs/ZADANI.md` → poslední
oddíl, D-064) → **0.10.0**: víc souborů přetažených do okna nabídne Sloučit (D-062), strany mezi dokumenty schránkou i tažením
přes záložku (D-063).
Další sešna začíná oddílem **„Kde začít příště“** dole, pak `TODO.md`. Předávky na claude.ai číst netřeba.

- **Větev `vzhled-0.11` (0.11.0, D-065 – rozhodnutí je zapsané na větvi) čeká na Ondřejovo schválení:** jedno tlačítko
  „Přečíst sken“ místo OCR a převodu zvlášť – čte hned, po dočtení otevře pracovní kopii s kontrolou, samo se neuloží nic;
  v pracovní kopii nově „Uložit PDF s textem“. Místně 319 testů a 23 se skutečným OCR-boy 0.7.0, zkouška okna ze zdrojáku
  17 kroků. Snímky z Windows (běh 50234209477, `f2c6510`): větev `ci-nahled`, `nahled/moderni_125/modern_13_sken_nabidka.png`,
  `…_14_precist_sken_sipka.png`, `…_15_precist_sken_kopie.png`; Ondřej je dostal v chatu 2026-12-18. Do `main` až po jeho „ano“.

- **Vydaná verze je 0.10.0** (`main` `6181499`, sestavení 50181924928, 2026-12-17 23:53 UTC, Releases → „prubezne“, zip 110 MB
  (115 742 062 B), sha256 `74d0eab3ab7f09eceafde4e21e3660207ce0a3cfafac29583cad2ed1a1092bec`): 310 testů na Windows
  (919 s – pomalejší server než minule, nejpomalejší jsou testy vestavěného OCR), start 990 ms první a 674 ms teplý, zkouška
  sestavené aplikace 16 kroků (nově strany přes schránku systému – poznámka kroku: „schránka systému nese značku“ – a sloučení
  přetažených souborů; snímek `out/selftest/07_strany_ze_schranky.png`), převod v sestavené aplikaci docx 107 756 B
  a xlsx 2 730 B, složka 258 MB. Vestavěné (nouzové) OCR na 120 případech beze změny (tichá čísla 11, ke kontrole 489 slov
  = 3,5 %). **Sada ve Windows:** vydaný OCR-boy 0.7.0 vedle sestaveného PDF-boy, všech 22 zkoušek se skutečným OCR-boy (109 s).
  Skutečné tažení myší (strany přes záložku) ve Windows nikdo nezkusil – testy posílají napodobené události.
- Předchozí 0.9.0 (`main` `b17481f`, sestavení 49134359221, 2026-12-13 16:56 UTC, Releases → „prubezne“, zip 110 MB
  (115 723 194 B), sha256 `8cb63a5519078882689c49c240b27a2bbea21c5f2c1b5fb489523096136a361c`): 291 testů na Windows (602 s),
  start 903 ms první a 565 ms teplý, zkouška sestavené aplikace 14 kroků (nově převod do Wordu třikrát po sobě s kontrolou
  a Wordem se značkami; snímky `out/selftest/05_ocr_vysledek.png` a `06_prevod_kontrola.png`), převod v sestavené aplikaci
  docx 107 756 B a xlsx 2 730 B, složka 258 MB. Vestavěné (nouzové) OCR na 120 případech beze změny (tichá čísla 11,
  ke kontrole 489 slov = 3,5 %). **Sada ve Windows:** vydaný OCR-boy 0.7.0 vedle sestaveného PDF-boy, všech 22 zkoušek se
  skutečným OCR-boy (91 s), mezi nimi převod rovného, šikmého, otočeného a vyfoceného skenu do Wordu a Excelu.
  Cesta k vydání: první běh 49131838189 (`d4cf0dc`) nic nevydal – 1 test z 291 spadl na čtení výstupu podprocesu kódovou
  stránkou Windows (chyba testu, ne aplikace; `b17481f`).
- Předchozí 0.8.0 (`main` `07be50b`, sestavení 49014470246, 2026-12-12 19:38 UTC, Releases → „prubezne“, zip 110 MB,
  sha256 `3b916f63e55c0a5efea96c515dd1f8c9de1e798070eed86004fe094889e74791`): 268 testů na Windows (616 s), start 998 ms
  první a 596 ms teplý, zkouška sestavené aplikace 13 kroků (i `nastroj.json` vedle programu, nabídka „Otevřít v…“ a zástupci
  „Odeslat do“ vytvoření a odebrání sestaveným `PDFboy.exe`), převod docx 106 992 B a xlsx 2 709 B, složka 258 MB.
  Vestavěné (nouzové) OCR na 120 případech beze změny proti 0.7.0: znaky 97,6 %, čísla 99,0 %, tichá čísla 11, semafor 33/84/3.
  **Sada ve Windows:** vedle sestaveného PDF-boy rozbalený vydaný OCR-boy 0.7.0 se našel přes `nastroj.json`, sken i fotku
  přečetl („četl: OCR-boy 0.7.0, rychlý profil“) a prošlo všech 15 zkoušek se skutečným OCR-boy (73 s; `out/sada.txt`).
  Cesta k vydání: tři běhy s padlými testy nic nevydaly (zástupci a kódová stránka Windows, D-052); čtvrtý (49011318606,
  `e96d389`) vydal, se skutečným OCR-boy prošlo 14 z 15 (test čekal aspoň 4 hlášení řádků, ve Windows přišla 3); pátý je tento.

- **Vydaná verze je 0.7.0** (`main` `02a97db`, sestavení 48661824662, 2026-12-10 22:46 UTC, Releases → „prubezne“, zip 115 MB):
  162 testů na Windows (417 s), start 975 ms první a 626 ms teplý, samotest a převod (docx 106 992 B, xlsx 2 709 B) zelené,
  OCR na 120 případech beze změny proti 0.6.2 (znaky 97,6 %, čísla 99,0 %, tichá čísla 11, semafor 33/84/3).
- Předchozí 0.6.2 (`main` `f51372b`, sestavení 48462574610, 2026-12-10 03:32 UTC, Releases → „prubezne“): 151 testů
  na Windows (295 s), start 799 ms první a 528 ms teplý, samotest OCR zelený, převod docx 106 992 B, xlsx 2 709 B; zip 110 MB,
  sha256 `748c3be88b343ab9a11ae485e1d4530a218c3757c733580cb7b5089d810636af`. OCR na 120 případech (Windows): znaky 97,6 %,
  čísla 99,0 %, chybná slova označena 194 z 344 (56 %), ke kontrole 489 slov (3,5 %), tichá čísla 11, semafor 33/84/3.
- Větev `vzhled-0.7` `920aa1d` (main 0.6.2 + 0.7): snímky z Windows běh 48463446367, větev `ci-nahled`, čeká na schválení.
- Předchozí 0.6.1 (`main` `53b9507`, sestavení 48191590081, 2026-12-09 00:18 UTC, Releases → „prubezne“): 144 testů
  na Windows (323 s), start 872 ms první a 565 ms teplý, sestavená aplikace narovná fotku a převede sken (docx 107 001 B, xlsx 2 714 B).
- Předchozí 0.6.0 (`main` `ccd5d4c`, sestavení 48154058421, 2026-12-08 20:50 UTC): 129 testů na Windows (398 s), start 1,04 s
  první a 0,68 s další (v rozpočtu), sestavená aplikace fotku narovná a převede sken (`out/ocr_cli.txt`: „převod: docx 106798 B,
  xlsx 2714 B“; soubory `out/prevod.docx`, `out/prevod.xlsx` ve větvi `ci-results`). Zip 110 MB,
  sha256 `7a980d056ea10677431fd37ede7ce65660968f1f3f6d31d7c66829ab9b8b839d`.
  První běh 48151692632 spadl: testy převodu potřebují `python-docx` a `openpyxl` (jen k ověření souborů), v `requirements-dev.txt` chyběly.
- OCR na 120 případech (Windows CI): znaky 97,6 %, čísla 98,9 %, řádky tabulek 91,4 %; fotky na stole 93,6 % (bez narovnání 71,7 %).

## Verze 0.10.0 – volba 8a: nejdřív 3b (D-062 až D-064)

| Co | Stav | Kde |
|---|---|---|
| Víc souborů přetažených do okna: Sloučit do jednoho (podle jména) / Otevřít každý zvlášť / Storno; „Příště se neptat“ → nastavení `files.drop_many` | ✔ 5 testů (opakovaně, s obrázkem, se špatným souborem, složka) + krok zkoušky sestavené aplikace | `ui/ops_tabs.py` → `dropped`, `ui/dialogs.py` → `choose`, `ui/mainwin.py` → `dropEvent` |
| Strany přes schránku: Ctrl+C a Ctrl+X v organizéru a v náhledech stran, Ctrl+V za označenou nebo aktuální stranu; bez dokumentu nový; zdroj jde zavřít; jiné kopírování strany zruší a pustí z paměti; schránka, která značku nevezme, nevadí | ✔ 7 testů (i že textová pole si Ctrl+C, Ctrl+X a Ctrl+V nechávají pro sebe) + krok zkoušky sestavené aplikace (schránka systému, dvakrát po sobě) | `ui/ops_tabs.py` → `copy_pages`, `cut_pages`, `paste_pages`, `clip` |
| Strany tažením: záložka pod taženými stranami se přepne (`QTabBar.changeCurrentOnDrag`), puštěné strany se zkopírují (do mřížky na místo puštění, na stránku za aktuální stranu); z náhledů do organizéru téhož dokumentu přesun; soubor puštěný na pruh záložek se otevře jako dřív | ✔ 3 testy napodobenými událostmi; **skutečné tažení myší ve Windows nikdo nezkusil** | `ui/ops_tabs.py` → `drop_pages`, `ui/pagegrid.py` → `pagesDropped`, `ui/chrome.py` → `TabMarks` |
| Rozpočet kroků: sloučení přetažením 2 (s „Příště se neptat“ 1); strany do jiného dokumentu tažením 3, schránkou 5 (z organizéru 4) | ✔ `tests/test_steps.py` v obou vzhledech | `tests/steps.py` (počítá i otázku se třemi tlačítky) |
| Nová tlačítka na liště nepřibyla; příkazy jsou v nabídce Úpravy, pod pravým tlačítkem na straně a na klávesách Ctrl+C, Ctrl+X, Ctrl+V | ✔ dosažitelnost a kolize kláves hlídají `tests/test_reach.py` a `tests/test_steps.py` | `ui/menus.py` |

Místně (Linux, 2026-12-18): 308 testů prošlo (24 přeskočeno: 22 se skutečným OCR-boy bez cesty, 2 jen pro Windows), 22 z 22
se skutečným OCR-boy 0.7.0 (122 s), zkouška okna ze zdrojáku 16 kroků.

## Verze 0.9.0 – po zkoušce 0.8.0 (D-055 až D-061)

| Co | Stav | Kde |
|---|---|---|
| Převod do Wordu a Excelu jde opakovat (0.8.0 jen poprvé); samostatná okna; dotazy u stejného dokumentu a při zavření | ✔ 6 testů z hlavního okna + krok zkoušky sestavené aplikace (třikrát po sobě) | `ui/convert_ui.py`, `tests/test_convert_ui.py` |
| Kontrola nejistých míst: pruh s výřezem, jiné čtení, důvod; potvrdit / jiné čtení / přepsat; žlutě, zeleně, modře | ✔ 10 testů | `ui/convert_review.py`, `ui/convert_doc.py`, `tests/test_convert_review.py` |
| Značky ve Wordu (zvýraznění + komentáře s původním čtením, legenda v prvním komentáři) a v Excelu (výplň) | ✔ ověřeno python-docx, openpyxl a LibreOffice (6 komentářů → 6 anotací) | `core/conv_docx.py`, `core/conv_xlsx.py` |
| 1a: převod skenů a fotek čte OCR-boy bez okna, nouzově vestavěné OCR | ✔ napodobenina i skutečný OCR-boy 0.7.0: rovný, šikmý, otočený 90/180/270 a vyfocený sken | `core/conv_boy.py`, `core/convert.py` |
| Totéž na 9 soukromých dokumentech (55 stran, jen čísla) | ✔ žádná chyba; 1 145 odstavců, 45 tabulek, 31 razítek a podpisů, 2 359 nejistých slov, 341 nejistých buněk | soukromé OCR-testdata (nic neuloženo) |
| Výsledek OCR: co se uložilo a kde, viditelné otevření kopie, tlačítko ke kontrole nad týmž čtením | ✔ | `ui/ocr_result.py`, `core/ocrboy_out.py` (`--model`) |
| Obrázek (JPG, PNG…) v okně i na příkazové řádce: nabídka, OCR, převod | ✔ | `ui/ocr_ui.py`, `ocr_cli.py` |
| Pár velikostí písma v kopii po OCR-boy | ✔ | `core/ocrboy_page.py` → `unify_sizes` |
| Úklid: pracovní složky převodu, model kontroly, zapomenuté dočasné složky starší 2 dnů | ✔ | `core/safeio.py` → `sweep_temp` |
| Kontrola před pushem proti soukromým zkušebním dokumentům; zkušební hodnoty v testech a dokumentech jsou vymyšlená sada (D-061) | ✔ repo „čisté“ | `OCR-testdata/nastroje/unik.py` (soukromé repo), pravidlo v `CLAUDE.md` |

Co bylo ověřeno a kde:

| Co | Linux (sandbox) | Windows (GitHub Actions) | Ondřejův T460 |
|---|---|---|---|
| Automatické testy | ✔ 289 | ✔ 291 (2 jen Windows), 602 s | — |
| Převod třikrát po sobě, kontrola nejistého místa, Word se značkami | ✔ testy z hlavního okna a místní zkouška | ✔ krok zkoušky sestavené aplikace, snímek `06_prevod_kontrola.png` | **neověřeno** |
| Převod přes skutečný OCR-boy 0.7.0: rovný, šikmý, otočený a vyfocený sken | ✔ 22 zkoušek (106–118 s) | ✔ 22 zkoušek s vydaným OCR-boy vedle sestavené aplikace (91 s) | **neověřeno** |
| Word: zvýraznění, komentáře a legenda; Excel: výplně | ✔ python-docx, openpyxl, LibreOffice | ✔ python-docx a openpyxl v testech | **neověřeno ve skutečném Wordu a Excelu** |
| Okno výsledku OCR: co se uložilo, otevření kopie, tlačítko ke kontrole | ✔ testy | ✔ testy, snímek `05_ocr_vysledek.png` | **neověřeno** |
| Obrázek (JPG, PNG) v okně i na příkazové řádce | ✔ | ✔ | **neověřeno** |
| Rychlost převodu přes OCR-boy | 9–18 s na stranu (2 jádra) | neměřeno | **neověřeno** |

Co se nezměnilo: čtení samo (OCR-boy 0.7.0 i vestavěné OCR), hlavní okno a jeho nabídky (jen žlutý pruh má druhé tlačítko).
Co je nové na pohled a Ondřej to ještě neviděl: pruh kontroly v pracovní kopii, okno výsledku OCR, druhé tlačítko v pruhu.

## Verze 0.8.0 – sada Boy (rozhodnutí 1a–4a, D-047 až D-054)

| Co | Stav | Kde |
|---|---|---|
| 1a OCR přes OCR-boy 0.7.0 (smlouva 1), rychlý profil výchozí, plný volbou; nouzově vestavěné OCR | ✔ 33 + 6 testů s napodobeninou, 15 se skutečným OCR-boy | `core/ocrboy*.py`, `docs/OCR.md` |
| Textová vrstva z modelu OCR-boy na slovech (sklon, otočení, fotka, /Rotate) | ✔ odchylka ≤ 1,32 bodu se skutečným OCR-boy | `core/ocrboy_page.py`, `core/ocrboy_out.py` |
| Měření na skutečných sadách A a B, oba profily | ✔ tabulka v `docs/OCR.md` | soukromé OCR-testdata (jen čísla) |
| Zrušení ukončí i OCR-boy, úklid pracovní složky, heslo kopie zůstává | ✔ | `ui/ocr_ui.py`, `core/ocr_common.py` |
| 2a sada: hledání sourozenců, `nastroj.json`, „Otevřít v…“, `--sloucit`, `PDFboy-cli sada` | ✔ 16 testů | `core/suite.py`, `ui/suite_ui.py`, `docs/SADA_BOY.md` |
| 3a „Odeslat do“: přidat, opravit, odebrat | ✔ 5 testů; skutečné .lnk až ve Windows CI | `core/sendto.py`, `ui/sendto_ui.py` |
| 4a rozpočet kroků ≤ 3 pro osm úkolů, oba vzhledy | ✔ 16 testů | `tests/steps.py`, `tests/test_steps.py` |
| Vestavěné OCR bez OpenCV (příprava menšího sestavení) | ✔ umí běžet; sestavení zatím s OpenCV (D-054, čeká na Ondřeje) | `ocr_common.has_cv`, `packaging/pdfboy.spec` |

Chyby nalezené a opravené cestou (každá má test): vrstva mimo slova na stránkách s /Rotate; kopie z OCR ztrácela heslo a omezení
(i ve vestavěném OCR do 0.7.0); „Rozpoznat znovu“ by přes OCR-boy četlo starou vrstvu místo obrazu; zaheslovaný sken se předával
i s heslem; Vyměnit stranu stálo 4 kroky.

## Verze 0.6.2 – kritika 2026-12-10 (D-044 až D-046)

Ondřej: „jedno čtení má téměř vše dobře a druhé skoro všechno podělá a ty mezi nimi uvažuješ v logickém kontextu jako AND“;
„Lokace znaků by přece měla fitovat na určité konkrétní řádkování…“; v hlasové zprávě: žádná zpráva o průběhu OCR, neví, kam se
uložil převod, nechce .bak, gong u O aplikaci, splývající záložky, sloučení Ctrl/Shift+klikem na záložky.

Měřeno na 30 vymyšlených fotkách (`tests/ocr_bench.py --poskozeni foto`, sandbox se 2 jádry). „Slabý druhý motor“ = druhé
čtení anglickým Tesseractem, které ztrácí háčky (`PDFBOY_WIN_SIM=eng`) – tak čte OCR z Windows bez českého balíčku.

| Varianta | Chybná slova | Z nich označeno | Označeno celkem | Plané poplachy | Chybná čísla označená | Tichá čísla | Semafor Z/Ž/Č | Čas |
|---|---|---|---|---|---|---|---|---|
| 0.6.1, jen Tesseract | 159 | 115 (72 %) | 242 | 127 | 16 ze 17 | 1 | 8/17/5 | 180 s |
| **0.6.2, jen Tesseract** | 158 | 102 (65 %) | **205** | **103** | **14 ze 14** | **0** | 8/20/2 | 172 s |
| 0.6.1, slabý druhý motor | 165 | 105 (64 %) | 315 | 210 | 17 ze 17 | 0 | 8/13/9 | 180 s |
| **0.6.2, slabý druhý motor** | 164 | 102 (62 %) | **206** | **104** | 14 ze 14 | 0 | 8/20/2 | 176 s |
| 0.6.1, 5 fotek, kde slabý motor prošel pojistkou („AND“) | 54 | 28 | 145 | 117 | | | 0/0/5 | |
| **0.6.2, týchž 5 fotek** | 52 | 30 | **62** | **32** | | | **0/5/0** | |

Plané poplachy jsou správně přečtená slova označená ke kontrole. Hlasování ubralo hlavně je; chybných slov se označí o něco méně
(72 → 65 %), protože rozhodčí čtení dělá tentýž motor a chybu, kterou dělá pokaždé stejně, přehlasuje. Řádek se slabým motorem je změřený
ještě s mezí trojic písmen 3 (pak snížena na 1 – „žluťoučký“ už není „mimo slovník“; jen Tesseract to změnilo o jedno slovo).

- **Hlasování** (`core/ocr_vote.py`): párování podle těsného obrysu inkoustu; ztracené háčky nejsou neshoda; sporná slova a všechna
  čísla potřetí z kontaktního archu výřezů (zvětšení na ~60 px), většina rozhoduje; prázdné rozhodčí čtení shodu dvou čtení neruší.
- **Slovník** (`core/ocr_lex.py`): rozbalení `lstm-word-dawg` z `ces.traineddata` vlastním kódem (290 431 tvarů, shoda
  s `dawg2wordlist`), `ces+eng` 582 020 tvarů za 0,87 s (jen v procesu OCR). „bez diakritiky“ s návrhem, „mimo slovník“ podle
  trojic písmen (z češtiny; s angličtinou by prošlo i „savcicmuy“). Samotné „není ve slovníku“ dávalo plané poplachy (lékařská slova).
- **Slabý druhý motor se simuluje** proměnnou `PDFBOY_WIN_SIM=eng` (druhé čtení anglickým Tesseractem, bez háčků) – tak vypadá OCR
  z Windows bez českého balíčku. Měření: `tests/ocr_bench.py --poskozeni foto [--engines tess,win]`, starý kód v pracovní kopii.
- **Textová vrstva** (`ocr_out.line_metrics`): 22–37 velikostí písma na stránku → 4 (čistý sken 8,0 / 10,0 / 11,9 / 13,7 bodu).
- **Průběh**: událost `faze` z `PDFboy-cli ocr|prevod --json` (strana, krok, rámečky slov), pruh s časem. **Otevření výsledku**:
  `convert.open` (QDesktopServices; v testech `PDFBOY_NO_OPEN`). **Zálohy**: `safeio.backup_name` → „soubor (N).pdf“.
- **Vlastní vrstva**: stránka z OCR nese `PieceInfo/PDFboy`; `docinfo.layer_quality` ji nehlásí jako rozbitou (kopie z 0.6.1:
  klíčové slovo + veškerý text stránky v Helvetice MuPDF). `insert_pdf` značku nepřenese (sloučený dokument ji ztratí).
- Zamítnuto: pravidlo velkého písmena uvnitř slova přes `[A-ZÀ-Ž]` (rozsah obsahuje i malá písmena s háčky – označilo by vše);
  „bez diakritiky“ i u slov, která háčky mají („oběhově“ → „oběhové“); slovníková kontrola jednotek („µmol/l“); slabý motor
  ponechat vždy (pojistka bez háčků: +7 chybných slov, tiché číslo „11.2026“, většina občas vzala jeho „pmol/|“).

## Verze 0.6.1 – OCR a převod podle skutečných skenů (D-042)

Ondřej poslal 7 skutečných PDF „lidové kvality“ (výplatní pásky: 3 skeny z Adobe Scan, z toho jeden rozmazaný a jeden s vrstvou
Paper Capture, 3 fotky na stole jiného mzdového systému; notářský zápis 7 stran s pomlčkovými výplněmi a razítky). Leží jen
v soukromé složce sešny (`/home/claude/ocr-private/`), pravda přepsaná ručně z obrazu (`.grid`, 1 336 slov, 329 čísel,
242 dvojic popisek → hodnota). Měří `python tests/real_bench.py SLOŽKA --dev` (v procesu, s mezipamětí OCR).

| Verze | Slova F1 | Čísla | Falešná čísla | Dvojice v textu | Ve Wordu | V Excelu | Čas |
|---|---|---|---|---|---|---|---|
| 0.6.0 | 83,5 % | 88,8 % | 36 | 66,1 % | 70,7 % | 29,8 % | 75 s |
| **0.6.1** | **93,0 %** | **88,8 %** | **26** | **77,7 %** | **77,7 %** | **69,0 %** | **41 s** |
| OCR-boy 0.1.0 (pro srovnání) | 93,8 % | 88,1 % | 21 | 80,6 % | 80,2 % | 65,3 % | ~120 s |

Co se změnilo: pomlčkové výplně se před čtením mažou (`core/ocr_clean.py`); maska barevného inkoustu z barevnosti místo
sytosti (tmavý text s nádechem ze skenovací aplikace byl „razítko“ a vypadl z textu: notářský zápis 70,1 → 97,3 %, 36 → 8 s);
formuláře bez linek jsou tabulky (`ocr_layout.form_tables`, převzato z OCR-boy; výplatní páska se dřív četla jako dva sloupce
textu), oddíly formuláře na jednom listu Excelu; slova s rámečkem přes dva řádky se posadí do řádku, kde mají inkoust a ten nepřetéká přes okraj rámečku (fotky pásek; na Windows s písmem Arial dřív vybralo souseda – test v CI);
„14049“ je v Excelu číslo, „10.2024“ text. Zkoušeno a zamítnuto: zvětšení obrazu podle výšky písma (vždy horší), jen čeština.
Záhlaví a první řádky linkované tabulky s vybledlými linkami patří k tabulce i jako jediný řádek (`ocr_layout.faded_rows`),
řádky u linkované tabulky se jako formulář neberou (`near_grids`).
Otevřené: `tessdata_best` (+2 až +9 bodů na páskách, 3× pomalejší – Ondřejova volba), oddíly formuláře vedle sebe s vlastním
řádkováním (fotky Vema: „Tarif 15 700“ mezi dvěma řádky sousedního rámečku), rozmazaný sken (F1 76 %).

Vymyšlené dokumenty (sandbox, 2 jádra): převod (`docs/PREVOD_MERENI.md`) buňky 93,5 → **97,1 %**, tabulky se správným tvarem
97,9 → **100 %** (48/48), vybledlý papír buňky 77,0 → 98,8 %, čísla v Excelu 98,6 → 98,8 %, odstavce 91,7 → 91,3 % (nadpis
jedné fotky přečten jinak). OCR (`docs/OCR_MERENI.md`): znaky 97,6 %, čísla 98,9 %, řádky tabulek 92,2 %, razítko 81,5 %.
Předchozí `OCR_MERENI.md` byl nejspíš z 0.5.0 (nejhorší případ „foto vložené na šířku“ tam 97,7 %; 0.6.0 i 0.6.1 na témže
stroji 54,9 %, Windows CI 0.6.1 totéž) – otevřené v `TODO.md`. Windows CI (běh 48191590081, `53b9507`): 144 testů prošlo,
start 872 ms první a 565 ms teplý, OCR 120 případů shodně se sandboxem (znaky 97,6 %, čísla 98,9 %, řádky tabulek 92,1 %).

## Verze 0.6.0 – převod do Wordu a Excelu (D-041)

Nástroje → „Převést do Wordu a Excelu…“ (Ctrl+Shift+W, i v Export ▾) z PDF nebo obrázku (.jpg, .png…) vyrobí vedle originálu
„název (převod).docx“ a „název (převod).xlsx“. Převádí strukturu, ne polohu: řádky spojí do odstavců (konec řádku nerozdělí větu,
rozdělená slova spojí), nadpisy, odrážky, sloupce v pořadí čtení, tabulky s mřížkou i bez ní, vybledlou část tabulky přilepí k celé.
Neplatné znaky čistí, nejistá slova jsou žlutá, u tabulek kontroluje součty a násobky (a × b = c, řádek „Celkem“) a do Excelu dá čísla,
data a měny jako hodnoty (rodná čísla a kódy zůstanou textem). Razítka a podpisy jako obrázky. Okno převodu (původní vlevo,
upravitelný výsledek vpravo) ještě není – jde na větev `vzhled-0.7`. Zápis vlastní (zip + XML), knihovny `python-docx` a `openpyxl`
jen v testech. Měření na 60 případech (`docs/PREVOD_MERENI.md`): tabulky se správným tvarem 97,9 %, buňky 93,5 %, čísla v Excelu 98,6 %,
odstavce 91,7 %, všechny soubory otevře LibreOffice; nejslabší je vybledlý papír (buňky 77 %). Jak to funguje a meze: `docs/PREVOD.md`.

## Verze 0.5.0 – OCR fotek z mobilu (D-040)

Fotka listu na stole se pozná podle okraje, list se najde jako uzavřený obrys z hran, nebo ze čtyř přímek proložených světlou plochou,
když přesahuje záběr (skrytý roh se dopočítá), narovná se perspektiva, rozlišení se odhadne z výšky písma (`core/ocr_photo.py`). Fotka
vložená do PDF pootočená se čte z obrázku i s maticí umístění. Textová vrstva kopie sedí na slovech i po narovnání (afinní přiblížení
pro každé slovo). Vrstva z mobilní skenovací aplikace (Adobe Scan…) se nabídne k „Rozpoznat znovu“ vždy; formuláře se posuzují
po řádcích podle polohy. Potřebu ukázalo měření 0.4.0 a skillu `ocr-skeny` na 6 skutečných dokumentech od Ondřeje (deník 19:08;
smazány před stavbou 0.5.0); samotná 0.5.0 je měřená jen na 30 umělých fotkách v `tests/ocr_cases.py` – na skutečných fotkách neověřena.

## Verze 0.4.0 – nic důležitého není schované (schváleno a vydáno 2026-12-08)

Co je postaveno (D-035 až D-039 v `docs/DECISIONS.md`):
- řádek nabídek Soubor, Úpravy… vidět, ☰ jen když ho uživatel schová; k nabídkám se jde dostat vždy (`chrome.ensure_reachable`);
  nastavení verze 4 jednou vrátí lištu, nabídky a F2–F10 (`config.RESETS`);
- horní lišta s popisky: Otevřít, Uložit, Tisk, Zpět, Znovu, Export ▾ (obrázky, text, kopie), Strany, OCR; lišta F2–F10 vidět;
  hlavička panelu modrý pruh, oddělená pole stavového řádku (vzhled o 30 % k PicsVieweru a Total Commanderu);
- Ctrl+S = Uložit do originálu (poprvé potvrzení a záloha `.bak`), kopie Ctrl+Shift+S a F2; zavření se změnami Uložit / Neukládat / Zrušit;
- pravé tlačítko s ikonami a 17 volbami; 14 nových čárových ikon (vlastní, styl jako Acrobat);
- stavový řádek: „N komentářů“ (klik otevře seznam) a trvale „start X s · otevření Y s“;
- sken s rozbitou textovou vrstvou od skeneru (Ondřejův sken z 2026-12-08) se pozná po řádcích a nabídne „Rozpoznat znovu“ (OCR v kopii).

Co bylo ověřeno a kde:

| Co | Linux (sandbox) | Windows (GitHub Actions) | Ondřejův T460 |
|---|---|---|---|
| 103 testů (87 z 0.3.0 a 16 nových: dostupnost nabídek se starým nastavením, ukládání, místní nabídka, stavový řádek, rozbitá vrstva skenu, vzhled) | ✔ 102 + 1 jen Windows, 134 s | ✔ náhled 48081309605 (159 s), sestavení 48118591953 (194 s) | — |
| Vzhled podle snímků skutečného okna 125 % a 100 % | ✔ | ✔ větev `ci-nahled` | schváleno podle snímků; na stroji **neověřeno** |
| Starý soubor nastavení se vším vypnutým → nabídky a lišta vidět | ✔ test | ✔ test | **neověřeno** (on má ten starý soubor) |
| Zkouška aplikace v okně (`--selftest`, 10 kroků) | ✔ místně před sloučením | ✔ sestavená aplikace | — |
| „Rozpoznat znovu“ u rozbité vrstvy | ✔ umělý sken (0 % čistá vrstva, 92–100 % rozbitá; práh 10 %) | ✔ test | **neověřeno** (sken jen u něj) |

## Verze 0.3.0 – moderní vzhled (2026-12-08)

Moderní vzhled jako výchozí, klasický volbou (D-027 až D-034). Vydání 48051391675: 87 testů, start 1,05 / 0,65 s. Podrobnosti `CHANGELOG.md`.

## Co je hotové

Etapy E0–E3 ze zadání a z E4 začernění a příkazová řádka. Úplná tabulka funkcí se stavem: `docs/FUNKCE.md`.
Ve verzi 0.2.0 přibylo **OCR** (use case 9): popis, meze a jak číst semafor v `docs/OCR.md`, měření na 100 případech v `docs/OCR_MERENI.md`.
Nehotové z use casů: příkaz v okně pro Word/Excel → PDF (11), vlastní brožura a víc stran na list (12).

## Jak to získat

`https://github.com/OndrejKaplan-DRM/PDF-boy/releases/latest/download/PDFboy-win64.zip` → rozbalit → `PDFboy.exe`.
Zip má 110 MB, složka asi 257 MB (OCR 24 MB: Pillow, jazyková data; fotky 111 MB: OpenCV a numpy) (otisky: `out/SHA256SUMS` ve větvi `ci-results`). Sestavuje ho CI po každém pushi do `main` (vydání „prubezne“ se přepisuje).

## Co bylo ověřeno a kde

| Co | Linux (sandbox) | Windows (GitHub Actions, Server 2025) | Ondřejův T460 |
|---|---|---|---|
| 103 automatických testů (jádro, okno bez obrazovky v obou vzhledech, skutečné události myši, tažení, CLI, cyklus, OCR, dostupnost nabídek, ukládání, skript rozpočtu) | ✔ (1 přeskočen: jen Windows) | ✔ běh 48118591953, 194 s | — |
| OCR: čtení, prohledávatelná kopie, text, CSV, semafor; v sestavené aplikaci spuštěné z okna jako proces na pozadí | ✔ | ✔ ve skutečném okně (`--selftest`, snímek `05_ocr_vysledek.png`) | **neověřeno** |
| OCR: měření na 100 vymyšlených případech | ✔ znaky 98,1 %, čísla 98,8 % | ✔ stejná čísla (`out/OCR_MERENI_tess.md`) | — |
| OCR na skutečných skenech (lékařské zprávy) | — (do veřejného repa nepatří) | — | **neověřeno – může jen Ondřej** |
| Druhý motor (OCR z Windows): volání z nebalené aplikace | — | ✔ čte (test `test_windows_engine_reads_a_page`, anglicky – češtinu se do serveru nepodařilo doinstalovat). Pokus se dvěma motory, kde Windows četl česká slova anglickým rozpoznáváním: označil 41 % slov a z chyb čísel odhalil 32 ze 42 (jeden motor 31), takže v té podobě nepomáhá; proto pojistka, která druhý motor zahodí, když se rozchází u více než 30 % slov | **neověřeno** (česky jen s nainstalovaným českým OCR ve Windows) |
| Sestavená aplikace: start, otevření, hledání, organizér, uložení kopie, zmenšení, tisk do PDF, info, nastavení ve vlastní složce | ✔ | ✔ ve skutečném okně (`--selftest`), snímky ve větvi `ci-results` | **neověřeno** |
| Vzhled: moderní (výchozí, Segoe UI 9) i klasický (Tahoma 8) | podle snímků | ✔ podle snímků skutečného okna z Windows (`ci-nahled`, `ci-results`) | moderní schválen podle snímků; na stroji **neověřeno** |
| Ostrost při měřítku 125 % | ✔ napodobeno (`QT_SCALE_FACTOR=1.25`) | běželo při 100 % | **neověřeno** |
| Tisk na tiskárně, antivirus, F3 v Total Commanderu, jedna instance | — | — | **neověřeno** |
| Provoz bez sítě | kód síť nepoužívá, TLS knihovny nejsou v sestavení | totéž | provoz neměřen |

Ondřej verzi 0.1.0 spustil na svém počítači (Windows 10, 1920×1080; snímky v konverzaci 2026-12-07): otevírání, záložky, kopírování textu,
místní nabídka fungují. Co mu vadilo, je v `TODO.md` → Podněty; sedm drobnějších věcí je hotovo ve verzi 0.2.1, přestavba vzhledu je plán na 0.3.0.
Čísla startu z jeho stroje zatím nejsou – od 0.4.0 je trvale ukazuje stavový řádek vpravo dole („start … s · otevření … s“).

## Naměřeno

| Měření | Hodnota | Kde |
|---|---|---|
| Start: proces → první strana → konec | **Verze 0.4.0 (běh 48118591953): první start po sestavení 0,83 s, další tři 0,51 / 0,52 / 0,52 s; v rozpočtu.** Verze 0.3.0 (běh 48051391675): první start po sestavení 1,05 s, další tři 0,65 / 0,65 / 0,65 s; v rozpočtu.** Teplý start je o 0,15 s delší než v předchozím běhu, ale na jiném serveru; ze zdrojů na jednom serveru vychází moderní a klasický vzhled stejně. Verze 0.2.1 po dělení modulů (běh 48038929199): první start po sestavení **1,07 s**, další tři 0,50 / 0,50 / 0,50 s; CI k tomu zapsala „v rozpočtu“. Týž kód o hodinu dřív (běh 48029587473, **pomalý server**: testy 1147 s místo 161 s): 5,68 s a 3,23 / 3,45 / 3,34 s – tentýž kód ze zdrojů startuje na jiných serverech za 0,48–0,52 s, číslo tedy neříká nic o kódu. Verze 0.2.1 (běh 47940952403): první start po sestavení **8,71 s**, další tři 0,66 / 0,65 / 0,64 s. Verze 0.2.0: 0,50 s teplý a 1,0 s první v jednom běhu, 0,80 s a 1,6 s v dalším. Verze 0.1.0: 0,59 s / 1,2 s. | Windows CI – teplý start se s OCR ani s 0.2.1 nezměnil; první start kolísá 1,0–8,7 s a příčina není ověřena (domněnka: antivirus na nové soubory, studený disk). Na T460 musí změřit Ondřej |
| OCR jedné strany s kontrolním čtením | 3,4 s medián (sandbox, 2 jádra), 3,8 s (Windows CI); špatně otočená strana 8–12 s | `docs/OCR_MERENI.md` |
| OCR: zelená strana (36 ze 100 případů) | všech 913 čísel správně, znaky 99,7 % | tamtéž |
| OCR: z chybně přečtených čísel program sám označil | 31 ze 42 (74 %) | tamtéž |
| První strana po otevření souboru | 93 ms | Windows CI |
| 5000 stran: otevření + první strana | 0,16 s | sandbox |
| 5000 stran: přesun 1000 stran | 0,2 s | sandbox |
| Sken 1 GB (40 stran, 26 MB na stranu): otevření | 0,46 s, paměť do 520 MB | sandbox |
| A0 při 3200 %: 30 posunů | 0,31 s | sandbox |
| Cyklus 25× otevřít–upravit–zavřít | přírůstek objektů 0 % | sandbox |

Cíle ze zadání: teplý start do 1 s a první strana do 0,3 s jsou v CI splněny. První start po sestavení do 2 s splněn spolehlivě není:
v sedmi bězích vyšel 1,0 / 1,6 / 8,71 / 5,68 (pomalý server) / 1,07 / 1,05 / 0,83 s. CI teď každé měření porovná s rozpočtem a varuje
(`out/start.txt`, `out/stav.txt`). Na T460 číslo ukazuje stavový řádek vpravo dole.

## Známé slabiny a pasti

- Formulář nemá krok zpět a neumí přepínače (radio).
- Smazání poznámky z panelu nebo z místní nabídky nejde vrátit krokem zpět (přidání ano).
- Vloženou poznámku nejde myší posunout; špatně umístěnou smaž a vlož znovu.
- Hledání „další“ (F3) v obřím dokumentu bez dalšího nálezu může okno na pár sekund zastavit (průběžné hledání při psaní běží po částech a neblokuje).
- Soubory nad 256 MB se otevírají z disku a jsou po dobu otevření zamčené (příznak ve stavovém řádku).
- Uložení kopie upraveného podepsaného PDF podpis zneplatní – aplikace varuje, ale zachovat ho neumí (přírůstkové uložení není).
- Ověření podpisu neposuzuje důvěryhodnost vydavatele certifikátu (bez sítě to nejde).
- Tisk kreslí strany jako obrázek v rozlišení z nastavení (výchozí 300 DPI) – spolehlivé, ale velké tiskové úlohy.
- Nepodepsaný `PDFboy.exe`: Windows SmartScreen při spuštění varuje („Systém Windows ochránil váš počítač“, Ondřej 2026-12-08).
  Obejití bez podpisu: zip po stažení Vlastnosti → **Odblokovat** a teprve pak rozbalit (`Unblock-File`). Podpis zdarma pro
  open-source: SignPath Foundation (vydavatel „SignPath Foundation“, žádost podává Ondřej, CI krok připravit); Microsoft Artifact
  Signing jednotlivcům jen v USA a Kanadě.
- OCR: nečte ruční písmo; šikmé razítko na šedém nebo černobílém skenu; drobné písmo pod 100 DPI; u fotek mobilem může pomíchat pořadí sloupců;
  háčky a čárky se občas ztratí (od 0.6.2 označeno „bez diakritiky“ s návrhem, jen když čeština tvar bez háčků nezná); chybu, kterou motor udělá pokaždé stejně, hlasování nepozná. Měřeno na 120 vymyšlených případech a od 0.6.1 i na 7 Ondřejových skutečných
  dokumentech (výše). Úplný seznam: `docs/OCR.md` → Meze.
- OCR z okna u rozdělaného (neuloženého) dokumentu čte dočasnou kopii; u zaheslovaného rozdělaného dokumentu vznikne kopie bez hesla.

## Kde začít příště

Stav k 2026-12-24 12:40 (uzavření sešny, která běžela od 2026-12-11): od 2026-12-18 se v repu nic nezměnilo; závěrečný
commit z 2026-12-24 mění jen dokumenty a deník (`main` 4cd7397 + tento commit, `vzhled-0.11` 9a1d342 + jeho sloučení).
Poslední běhy CI jsou z 2026-12-18. Dlouhá předávka: `docs/predavky/2026-12-24.md` (číst jen při nejasnostech).

0. **Nejdřív ověř, co se změnilo:** `git fetch`, `git ls-remote origin main vzhled-0.11`, viditelnost rep (bod 6), poslední
   běh CI. Pak se zeptej Ondřeje na volby, které čekají: verdikt k „Přečíst sken“ (bod 2, od 2026-12-18), co potom
   (Průzkumník 3d, nebo opravy z kontroly do PDF 7a; od 2026-12-18) a kdy učesat kód (bod 3, nově).
1. **0.10.0 je vydaná** (sestavení 50181924928, čísla nahoře). Stav z Windows: `git fetch --depth=1 origin ci-results &&
   git show FETCH_HEAD:out/stav.txt`; zkouška sestavené aplikace má 16 kroků, schránka systému ve Windows značku stran nese.
   Na Ondřejově stroji 0.9.0 ani 0.10.0 ještě neběžela.
2. **6a „Přečíst sken“ je hotové na větvi `vzhled-0.11` a čeká na schválení** (snímky dostal 2026-12-18; volby: a) sloučit
   a vydat 0.11.0, b) kopii PDF s textem ukládat rovnou vedle originálu jako dřív, c) před čtením okno s volbami, d) jinak).
   Po Ondřejově „ano“: `git checkout main && git merge vzhled-0.11`, místně `python spustit.py --selftest SLOŽKA` (17 kroků),
   `unik.py`, push → sestavení a vydání 0.11.0. Po „ne“ nebo připomínkách upravit na větvi a poslat nové snímky. Kód:
   `ui/read_ui.py`, běh čtení `ui/ocr_ui.py` (`read`), okno `ui/convert_win.py` (`save_pdf`, `reading`). Celá sada ve Windows
   na větvi neběžela (jen 32 testů okna a vzhledu; `[cela-sada]` má mez 12 min a sada trvá 919 s): po sloučení přečíst
   `out/pytest.txt`, `out/selftest/selftest.json` a snímky 07–09. Pak 3d Průzkumník (stejnou cestou přes větev `vzhled-…`;
   staví na týchž souborech lišty a nabídek, proto až po verdiktu k 6a), 7a později.
3. **Učesat podle standardů** (Ondřej 2026-12-24: „dodržovat SW STANDARDS a držet kód a jeho design kvalitní a zapisovat
   zkušenosti do logu“): `std check` je na 100 % (25 z 25, základna přijata 2026-12-24), ale co nástroj u Pythonu neměří,
   je v `TODO.md` → „Učesat podle standardů“ (U1–U9: moduly u meze 600 řádků, dva životní cykly pracovního procesu, dlouhé
   funkce, pomocníci testů, meze v CI, délka tohoto souboru). Doporučené pořadí: po verdiktu k 0.11 (aby se dělil už
   sloučený kód) a před Průzkumníkem (ten přidá stovky řádků do `ui/`). Před každým dělením otisk chování (testy
   opakovaného použití, `tests/steps.py`, zkouška sestavené aplikace, souhrny `conv_bench` a `ocr_bench`); po dělení
   musí vyjít stejně. Nejvýš třetina sešny, pokud Ondřej neřekne jinak.
4. **Ondřej má zkusit na svém stroji** (ptát se na to, co vidí; 0.9.0 u něj ještě neběžela): a) přetáhnout dvě PDF najednou
   do okna → otázka → Sloučit do jednoho; b) F4, označit strany, Ctrl+C, klik na jinou záložku, Ctrl+V; c) strany táhnout
   myší nad jinou záložku, počkat, až se přepne, a pustit do dokumentu; d) z 0.9.0: sken → Ctrl+Shift+R → „Zkontrolovat
   a převést do Wordu a Excelu…“ → projít žlutá místa → Uložit Word → barvy a komentáře ve Wordu.
5. **Prověřit z minulé práce:** `TODO.md` → „Prověřit z minulé práce“ (P1–P10: co ověřily jen napodobené události,
   jen Linux nebo jen výpočet).
6. **Viditelnost rep (volby 1a–3a):** OCR, PDF-boy a STANDARDS mají být soukromá; k 2026-12-24 12:40 jsou všechna stále
   veřejná. Přepíná Ondřej (sandbox nastavení repa měnit nesmí). Ověření: `gh api repos/OndrejKaplan-DRM/PDF-boy --jq .private`.
   Po přepnutí: stažení z Releases chce přihlášení, sestavení ve Windows čerpá minuty Actions. Repo OCR opraví sešna OCR-boy
   (volba 4a; podrobnosti jen v soukromém `OCR-testdata/UNIK.md`). **Před každým pushem dál `unik.py`** (D-061).
7. **Podněty pro sešnu OCR-boy** (`docs/SYNC_OCR.md` dole, STANDARDS `denik/podnety/pdf-boy.md`): beze změny z 0.8.0; nově by
   pomohlo `tucne` u slov (převod podle něj pozná nadpisy) a vývoz `.docx` z hotového modelu s opravami – zatím nepotřebujeme.
8. Vestavěné OCR je zmrazené (D-047): neladit. Měření na sadách A a B: soukromé `OCR-testdata` → `MANIFEST.md`.
9. Starší volby: OpenCV a numpy ven ze sestavení (2a: až po vyzkoušení převodu přes OCR-boy), nová ikona, podpis exe, smazání
   větví `vzhled-0.3`, `-0.4`, `-0.7` na GitHubu (maže Ondřej).
10. Dluhy: `ui/ops.py` 562 řádků (mez 600; nové věci dávat do `ops_tabs.py`, `ops_misc.py`; dělení viz U1); zkouška sestavené
    aplikace jednou místně spadla na kroku „hledání“ (při zátěži stroje; hlídat v CI); krok instalace českého OCR do Windows
    v `build.yml`.

Startovní prompt další sešny: „Navazujeme na PDF-boy (repo OndrejKaplan-DRM/PDF-boy; `main` = 0.10.0, větev `vzhled-0.11` =
0.11.0 „Přečíst sken“ čeká na můj verdikt). Přečti CLAUDE.md a pokračuj podle docs/STAV.md → Kde začít příště. Připoj
STANDARDS (deník), OCR-testdata (kontrola úniku před pushem), OCR a PicsViewer (jen číst). Moje volby: 1… 2… 3…
/sw-standardy“ + co Ondřej viděl na svém stroji.
