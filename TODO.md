# TODO

Seřazeno podle přínosu pro Ondřeje. Stav funkcí: `docs/FUNKCE.md`.

## Učesat podle standardů (audit 2026-12-24; Ondřej: „držet kód a jeho design kvalitní“)

`std check`: ✓ S2, 25 z 25 počítaných standardů na 100 %, ráčna bez regresí, základna přijata 2026-12-24. Co nástroj u Pythonu
neměří, změřeno ručně (`ast`, pyflakes, `grep`). Před každým dělením otisk chování (testy opakovaného použití,
`tests/steps.py`, zkouška sestavené aplikace, souhrny `conv_bench` a `ocr_bench`), po dělení stejný výsledek. Pořadí podle
poměru přínos / riziko:

- [ ] U1 **Moduly u meze 600 řádků:** `ui/ops.py` 562 → rozdělit podle témat (soubor, strany, zobrazení);
      `ui/convert_win.py` 483 (na větvi `vzhled-0.11` 518) → stavbu lišty, pruhu a panelů do vlastního modulu;
      `ui/ocr_ui.py` 493 (na větvi 508) → viz U2; `core/vdoc.py` 501 hlídat; `core/ocr.py` 598 je zmrazené (D-047): nedělit,
      jen nic nepřidávat.
- [ ] U2 **Jeden životní cyklus pracovního procesu:** `ui/ocr_ui.py` a `ui/convert_ui.py` mají každý svůj `QProcess`
      (spuštění 94 a 85 ř., čtení řádků JSON, průběh a odhad času, zrušení, hlášení chyb; shoda textu jen 0,30 až 0,55,
      tedy dvě ruční provedení téhož). Společná třída (např. `ui/job.py`); chyba 0.8.0 „jde jen poprvé“ byla právě tady.
- [ ] U3 **Funkce od 90 řádků:** `cli.py:main` 122 → tabulka sloves; `convert_win.py:_build` 122; `ocr_ui.py:start` 94;
      `conv_layout.py:page_blocks` 93; `selftest.py:run` 91; `ocrboy_out.py:_read` 90; `tests/shots.py:main` 134.
      `core/ocr.py:_one` 135 nechat (zmrazené).
- [ ] U4 **Pomocníci testů na jedno místo** (`tests/conftest.py` nebo `tests/uihelp.py`): `make_win`, `settle`, `pump`
      a `wait` jsou ve dvou souborech (`wait` s mezí 60 a 90 s), přípravky ve 16 souborech; 33 ze 41 hlášení pyflakes
      v `tests/` je důsledek importu přípravků z jiného testu. `tests/test_ui.py` 562 a `tests/test_core.py` 486 ř.
      rozdělit podle oblastí.
- [ ] U5 **Meze v CI:** sada ve Windows trvá 919 s při mezi kroku 25 min (komentář v `build.yml` říká „obvykle do
      4 minut“); 8 nejpomalejších testů dá 303 s a všech 8 je vestavěné (zmrazené) OCR → značka `slow` a vlastní krok,
      mez na jeden test (pytest-timeout) a `faulthandler_timeout` i v `build.yml` (je jen v `nahled.yml`); `[cela-sada]`
      na větvi vzhledu má mez 12 min, celá sada se do ní nevejde.
- [ ] U6 **Nepoužité importy:** 4 v `src` (`core/ocr.py:22`, `core/ocr_out.py:9`, `core/convert.py:15` a `:236`);
      pyflakes přidat mezi kontroly před commitem.
- [ ] U7 **Dokumenty pro čtenáře s omezeným kontextem:** `docs/STAV.md` má přes 330 řádků a čte se na začátku každé sešny
      → oddíly verzí 0.3.0 až 0.6.2 do `docs/archiv/`, cíl do 200 řádků; `TODO.md` přes 220 řádků → hotové oddíly ven;
      `.std/lessons.md` je na stropu 40 řádků → sloučit příbuzné lekce (OCR, testy Qt), nechat rezervu aspoň 5 řádků.
- [ ] U8 **I5 Integrita distribuce** (0,00, neověřeno): `BUILD.json` (verze, commit, datum, SHA-256) do složky aplikace
      a SHA-256 zipu do popisu vydání; podnět ke kontrole je ve STANDARDS (`dist/` v repu není).
- [ ] U9 Klasický vzhled nemá tlačítko „Přečíst sken“ na liště (jen nabídka a žlutý pruh dole) – rozhodnout s Ondřejem.

## Prověřit z minulé práce (stav 2026-12-24)

- [ ] P1 Skutečná myš ve Windows (0.10.0): strany tažené nad jinou záložku a soubory z Průzkumníka na otázku „Sloučit do
      jednoho / Otevřít každý zvlášť“ – testy posílají jen napodobené události.
- [ ] P2 0.9.0 a 0.10.0 na Ondřejově stroji vůbec (úkoly a–d v `docs/STAV.md` → Kde začít příště, bod 4).
- [ ] P3 Větev `vzhled-0.11`: celá sada ve Windows na ní neběžela; po sloučení přečíst `out/pytest.txt`,
      `out/selftest/selftest.json` (17 kroků) a snímky 07–09 (snímek 07 měl v 0.10.0 prázdné náhledy, čekání 1,5 s je jen
      na větvi).
- [ ] P4 „Přečíst sken“ se skutečným OCR-boy ve Windows: ověřeno jen na Linuxu s vývojovým OCR-boy 0.7.0 (11,4 s, 2 místa
      ke kontrole); ve Windows to změří úloha „sada“ až po sloučení (`tests/test_ocrboy_real.py`, 23 testů).
- [ ] P5 Odhad zbývajícího času („zbývá asi 3 min“) na dlouhém skenu: ověřen jen výpočet na umělých časech.
- [ ] P6 „Uložit PDF s textem“ po úpravách v pracovní kopii: text v PDF je čtení před úpravami (do 7a); zeptat se Ondřeje,
      jestli upozornění stačí.
- [ ] P7 Word se značkami ve skutečném Wordu (barvy, komentáře): testy ověřují jen stavbu souboru.
- [ ] P8 Výklad „Vyslovne ANO“ (2026-12-17): vzato jako potvrzení voleb 1a–8a, ne jako pokyn zapisovat do repa OCR.
- [ ] P9 Start na T460 (CI: 990 ms poprvé, 674 ms podruhé; cíl do 2 s) a písmo o 50 % hustší než Acrobat na jeho displeji.
- [ ] P10 Viditelnost rep: 2026-12-24 12:40 stále veřejná (PDF-boy, STANDARDS, OCR).

## Po zkoušce 0.8.0 (2026-12-12, tři hlasové zprávy; doslova v `docs/ZADANI.md` → poslední oddíl)

Hotovo v 0.9.0:
- [x] Převod do Wordu a Excelu jde opakovat (0.8.0 jen poprvé); samostatná okna pracovních kopií; dotaz u stejného dokumentu
      a při zavření hlavního okna (D-055).
- [x] Kontrola nejistých míst: výřez originálu, jiné čtení, důvod; potvrdit / použít jiné čtení / přepsat; tři barvy; Word se
      zvýrazněním a komentáři, Excel s výplní (D-056).
- [x] Volba 1a: převod skenů a fotek čte OCR-boy, když je vedle (D-057).
- [x] Výsledek OCR říká, co se uložilo; „Otevřít kopii s textem“ je vidět; tlačítko „Zkontrolovat a převést do Wordu
      a Excelu…“ nad týmž čtením (D-058).
- [x] Obrázek s textem: nabídka po otevření, OCR i převod (D-059). Pár velikostí písma v kopii po OCR-boy (D-060).
- [x] Kontrola před pushem proti soukromým zkušebním dokumentům, zkušební hodnoty jako vymyšlená sada (D-061).

Zbývá (pořadí podle Ondřejových voleb z 2026-12-17 „1a–8a“, `docs/ZADANI.md` → poslední oddíl, D-064):
- [x] **3b – 0.10.0** (D-062, D-063): víc souborů přetažených do okna nabídne Sloučit; strany mezi dokumenty schránkou
      (Ctrl+C, Ctrl+X, Ctrl+V) i tažením přes záložku.
- [ ] **6a: jedno tlačítko „Přečíst sken“ – hotovo na větvi `vzhled-0.11` (D-065 je na větvi), čeká na Ondřejovo schválení**
      na snímcích z Windows (větev `ci-nahled`, `nahled/moderni_125/modern_13…15`; dostal je 2026-12-18); po „ano“ sloučit
      do `main` → vydání 0.11.0.
      Zbývá pak: pracovní kopii otevřít hned a plnit po stranách (teď až po dočtení); v klasickém vzhledu tlačítko na liště
      není (jen nabídka, klávesa a žlutý pruh).
- [ ] **Viditelnost rep (1a–3a):** OCR, PDF-boy a STANDARDS mají být soukromá; přepíná Ondřej na GitHubu (sandbox nastavení
      repa měnit nesmí). Stav k 2026-12-17 23:36: všechna tři ještě veřejná. Po přepnutí ověřit a zapsat sem; stažení
      z Releases pak chce přihlášení a sestavení ve Windows čerpá minuty Actions. Do té doby `unik.py` před každým pushem.
- [ ] **7a (později):** opravy z kontroly zapsat i do textové vrstvy kopie PDF.
- [ ] 3b, co zbylo: strany přetažené na pruh záložek pustit rovnou na záložku (teď se záložka přepne a pouští se do
      dokumentu); složka přetažená do okna (teď zpráva; vyřeší Průzkumník 3d); zkopírované strany vložit jinde jako soubor
      PDF (e-mail, Průzkumník); tlačítka Kopírovat / Vložit strany v organizéru (jen na Ondřejovo přání – nová tlačítka).
- [ ] **3d Průzkumník** („určitě ano“): strom složek + náhledy PDF s filtrem, ikona v levém pruhu; změna vzhledu → větev
      `vzhled-…` a snímky z Windows k posouzení. Vzor: PicsViewer `ui/panels.py` (jen číst).
- [ ] 2a: OpenCV a numpy ven ze sestavení (−110 MB), až Ondřej vyzkouší převod přes OCR-boy na svém stroji (D-054).
- [ ] Průběh čtení v pracovní kopii: „klidně to může trvat déle, když budu přesně vidět, co dělá“ – teď je vidět čtecí rámeček
      v hlavním okně a pruh s krokem a časem; pracovní kopie se otevře až po dočtení. Zvážit otevřít ji hned a plnit po stranách.
- [ ] Text vepsaný těsně před žluté slovo se nepočítá jako oprava (místo zůstane žluté); nejistá buňka tabulky je jedno místo
      (ne slovo po slovu).
- [ ] Zkopírování textu z kopie po OCR: nabídnout ve stavovém řádku převod do Wordu (prostý text je „rozsypaný“).
- [ ] Vnořit okno OCR-boy do PDF-boy („třeba ve vnořeném okně“) – neděláme: cizí okno ve Windows spolehlivě vnořit nejde;
      místo toho čte OCR-boy bez okna a kontrola je v pracovní kopii PDF-boy. Kdyby Ondřej chtěl okno OCR-boy: Soubor → Otevřít v….

## Podněty od Ondřeje po první zkoušce (2026-12-07, snímky z jeho Windows)

Hotovo ve verzi 0.2.1:
- [x] Z historie naposledy otevřených jde mazat (Delete, pravé tlačítko, Soubor → Otevřít znovu → Vymazat seznam).
- [x] „Kódování“: text z PDF se špatnou mapou znaků se opravuje (`core/textfix.py`). Ověřeno na jeho návodu k myčce: 6 493 slov, žádné zbylé.
- [x] Zpět a Znovu na liště se seznamem kroků a údajem „jsi na kroku 5 z 12“; odložená větev místo zahození.
- [x] Pravé tlačítko: komentář, zvýraznění (i barvy), podtržení, přeškrtnutí, komentář k označenému textu.
- [x] Zvýraznění jako od fixy (nepravidelný tah, proměnlivá sytost); nastavení `annot.highlight`.
- [x] Aktivní záložka dokumentu je výrazná (bílá, tučně, modrý pruh).
- [x] Měření startu: stavový řádek po startu a Nápověda → O aplikaci (poslední, medián, nejdelší).

Verze 0.3.0 „moderní vzhled“ (D-023 až D-026; lišta F2–F10 skrytá podle D-024 platila jen do 0.4.0, teď je vidět – D-036):
- [x] Vzhled blíž Acrobat Readeru (verze 0.3.0, Ondřej schválil 2026-12-08 na snímcích z Windows): světlé ploché okno, 28 čárových ikon
      kreslených kódem, jedna horní lišta, vlevo pruh šesti nástrojů, vpravo pruh pěti panelů, úvodní list, lišta hledání nahoře;
      klasický vzhled volbou v nastavení. Snímky: `python tests/shots.py SLOŽKA`; z Windows workflow `nahled.yml` (větev `ci-nahled`).
- [x] Méně harampádí: v liště jen to nejčastější; zbytek v paletě (pole „Co chceš udělat?“, F10), pod ☰ a ve „Všech nástrojích“ řazených
      podle úkolu (levý pruh dole).
- [ ] Vzhled, co zbývá: tmavý vzhled okna k tmavým barvám čtení; tlačítka v dialozích a v nabídce OCR jsou ještě ve výchozím stylu Fusion.
      (Ikony v místní nabídce stránky jsou hotové v 0.4.0.)
- [ ] Chytré načítání: okno a první strana hned; nástroje (tisk, porovnání, poznámky, formuláře) načíst ve volné chvíli po startu; OCR až při použití
      (to už platí). Nejdřív změřit na T460 (O aplikaci → Start), cíl do 2000 ms; pak teprve odkládat importy – v sandboxu dělají importy vlastního
      kódu jen ~50 ms z 200, zbytek je Qt a MuPDF.
- [ ] Další funkce podle Acrobatu, které dávají smysl: volné kreslení (tužka), tvary a šipky, razítka „Schváleno/Koncept“, vyplnit a podepsat
      (křížek, fajfka, tečka, čára, uložený podpis), vodoznak, záhlaví a zápatí, číslování stran, odkazy, snímek výřezu do schránky.
- [ ] Písmena prostrkaného nadpisu („M y č k a“) spojovat do slov při kopírování.
- [ ] Oznámit ve stavovém řádku, že text dokumentu byl opraven (špatná mapa znaků), a nabídnout uložení kopie s opravenou mapou.

## Po zkoušce 0.3.0 (2026-12-08 14:49) – hotovo ve verzi 0.4.0 (Ondřej schválil 2026-12-08 18:23, vydáno)

- [x] Lišta a nabídky vždy dostupné, Soubor/Úpravy vidět (D-035); [x] lišta s popisky, Export, Zpět/Znovu, Uložit (D-037);
  [x] pravé tlačítko s ikonami a víc voleb (D-038); [x] dotaz Uložit / Neukládat / Zrušit; [x] komentáře a časy ve stavovém řádku;
  [x] vzhled 30 % k PicsVieweru / Total Commanderu (D-036); [x] rozbitá vrstva skenu → Rozpoznat znovu (D-039).
- [x] **OCR fotek z mobilu – 0.5.0 (D-040):** body 1 a 4 hotové (narovnání listu i přes okraj, obrázek s umístěním, 2 nové druhy fotek v měření); body 2 a 3 zbývají.
- [ ] Zbytek z měření na 6 skutečných dokumentech (2026-12-08, deník): PDF-boy 0.4 slova 71 %, čísla 74 %,
  83 falešných čísel; postup ze skillu `ocr-skeny` 92 % / 91 % / 27 (26 označeno). K přenesení (návrh, čeká na Ondřeje):
  1. obrázek z PDF i s maticí umístění (pootočené fotky), narovnání listu i přes okraj záběru, vyrovnání světla, zvětšení na ~32 px –
     Pillow umí perspektivu (`Image.transform(PERSPECTIVE)`), hledání rohů listu bez numpy je práce navíc (D-017);
  2. kontrolní čtení jiným rozvržením místo druhého měřítka (odhalilo 26 z 27 chybných čísel);
  3. `tessdata_best` místo `_fast` (+4 body, ces +7 MB, pomalejší);
  4. do `tests/ocr_bench.py` umělé fotky: perspektiva, list přes okraj, stín, 110 DPI, vybledlý tenký tisk (vzor `selftest.py` skillu).
- [x] (0.5.0) Textová vrstva z mobilní skenovací aplikace (Paper Capture): `docinfo.layer_quality` ji u formuláře nepozná (vrací None,
  řádky podle bloků MuPDF jsou krátké) → řádky podle polohy; producent „Paper Capture“/„Adobe Scan“ → vždy nabídnout „Rozpoznat znovu“.
  Semafor u stránky s vrstvou nesmí psát „nepodařilo se přečíst skoro nic“.
- [ ] Zvlněné skeny (zakřivené řádky): zatím jen vyrovnání sklonu; změřit na umělých zvlněných skenech, pak případně rovnat po řádcích.
- [ ] Chytré načítání do 2 s: počkat na čísla ze stavového řádku z Ondřejova stroje (vpravo dole „start … s · otevření … s“).
- [ ] Od Ondřeje po vydání 0.4.0: zda „Rozpoznat znovu“ dalo na jeho skenu čitelný text a co mu ještě chybí. Ptát se na to, co vidí,
      ne na technické parametry.

## Kritika 2026-12-10 (snímky, převedený .docx a hlasová zpráva)

- [x] OCR: druhé čtení hlasuje místo veta, rozhodčí čtení sporných slov a čísel, slovník z jazykových dat – 0.6.2 (D-044).
- [x] Textová vrstva po řádcích, třídy velikostí písma – 0.6.2 (D-045).
- [x] Průběh OCR a převodu po krocích s časem; výsledek převodu se otevře ve Wordu a Excelu; očíslované kopie místo .bak;
      otočená strana v kopii po OCR – 0.6.2 (D-046).
- [x] Větev `vzhled-0.7` schválena 2026-12-10 („2a“) a vydána jako 0.7.0 (D-033): čtecí rámeček během OCR a převodu (`ui/ocr_live.py`),
      O aplikaci bez gongu a uspořádané, oddělené záložky, Ctrl/Shift+klik na záložky + „Sloučit otevřené dokumenty“ (Ctrl+Shift+M),
      jasnější titulek dialogu sloučení souborů („Vyber soubory ke sloučení… uložíš je až potom“), okno „Převod – pracovní kopie“.
- [ ] Hezčí ikona aplikace – Ondřej zmínil v hlasové zprávě; návrh až po schválení 0.7 (otázka v odpovědi 2026-12-10).
- [ ] OCR, co hlasování nespraví: chyby, které motor udělá pokaždé stejně (rozhodčí čtení dělá tentýž Tesseract) – zkusit rozhodčí
      čtení s `tessdata_best` jen pro sporná slova (+26 MB, ale jen pár desítek slov na stranu) a změřit; slova bez háčků, která jsou
      ve slovníku Tesseractu i bez háčků („vysledky“).
- [ ] Ověřit hlasování na Ondřejových skutečných dokumentech (`tests/real_bench.py`, chybí `pravda_RoughScans.zip`).
- [x] **Sada Boy (Ondřej 2026-12-11, 1a–4a) – hotovo v 0.8.0** (D-047 až D-053): OCR přes OCR-boy, vlastní OCR zmrazené
      jako nouzové; složka `Boy\`, `nastroj.json`, „Otevřít v…“; „Odeslat do“; test rozpočtu kroků ≤ 3 pro 8 běžných úkolů.
- [ ] **Sada Boy – dál:** OpenCV a numpy ze sestavení (−110 MB; čeká na volbu k převodu skenů, D-054); převod skenů a fotek
      do Wordu a Excelu přes OCR-boy (nabídnout „Otevřít v OCR-boy“, nebo číst jeho model); upravený obrázek z Paint-Boy zpět do PDF jedním krokem (teď Shift+F5 a výběr);
      zdvořilé zrušení OCR (teď se strom procesů ukončuje natvrdo); semafor strany už během čtení (až ho OCR-boy pošle
      v události `strana_hotova`). Popis sady: `docs/SADA_BOY.md`.
- [ ] Skutečné dokumenty 2026-12-10 (soukromé OCR-testdata, jen čísla): převzít jádro OCR-boy 0.5.0 (na 22 fotkách 98,7 % proti
      našim 79,7 %; pojistky hledání listu, `core/dewarp.py`, sklon); `_pick` otočí sken s průkazem o 180° chybně (výřez ze středu
      – chtít náskok proti 0° a víc výřezů); `lines_of` slévá řádky pod ochranným tiskem (TP, emise); rukopis a razítka se čtou jako
      slova (formuláře 50 % znaků); na zprávách 52 chyb jen í/i a označeno jen 40 % chybných slov.
- [ ] `core/ocr.py` má 598 řádků (mez 600): příští změna = vyčlenit pravidla tvaru slova (`suspicious`, `fix_units`, `plausibility`).
- [ ] Převod: nadpis z šumu záhlaví stránky („Page [o;]“ jako Nadpis 1 v Ondřejově .docx) – nadpis jen z řádku, který je slovy.

## Skutečné skeny (Ondřejův balík RoughScans, 2026-12-08 noc; měřítko `tests/real_bench.py`, D-042)

- [x] 0.6.1: pomlčkové výplně, maska razítek z barevnosti, formuláře bez linek jako tabulky, rámečky přes dva řádky, čísla bez
      mezery tisíců; slova 83,5 → 93,0 %, Excel 29,8 → 69,0 % (`docs/STAV.md` → 0.6.1).
- [ ] `tessdata_best` místo fast (pásky +2 až +9 bodů slov, d1 čísla 32 → 38 ze 40; 3× pomalejší, +26 MB) – **čeká na Ondřejovu volbu**.
- [ ] Oddíly formuláře vedle sebe s vlastním řádkováním (fotky pásek Vema: rámečky Odměňování / Odpracovaná doba / … mají jiné
      řádky; „Tarif 15 700“ padne mezi dva řádky souseda) → rozdělit oddíl na svislé pruhy, když se řádky pruhů nekryjí.
- [ ] Jednořádkový oddíl formuláře („Informace o výpočtu … Chyby 0 Hlášení 0“) do Excelu (teď jen odstavec ve Wordu).
- [ ] Rozmazaný sken z mobilu (páska d2: slova 76 %, čísla 30 ze 40); skill s best + psm 6 má 83 %.
- [ ] Kontrolní čtení čísel jiným rozvržením (skill: psm 11 odhalil 26 z 27 chybných čísel) – MuPDF rozvržení nastavit nedovolí;
      zkusit čtení po řádcích (výřez řádku = psm 7).
- [ ] Laboratorní list „foto vložené na šířku (Acrobat)“ (OCR bench případ 36): mřížka nalezena jen pro 3 z 5 sloupců, zbytek
      jako text pod tabulkou → znaky 54,9 % (0.6.0 i 0.6.1 v sandboxu, 0.6.1 i na Windows v CI); starý soubor měření (nejspíš
      z 0.5.0) měl 97,7 % → změna vznikla v 0.6.0 nebo dřív. Hledat v hledání linek na fotce (`ocr_img`) a v `ocr_layout.blocks`.
- [ ] Vyfocené razítko (barevnost ~65) pod prahem 90 → převzít od OCR-boy sousedství barevných bodů s tmavými tahy
      (`docs/SYNC_OCR.md` → 2026-12-09); u nás „Razítko %“ fotek na stole 100 → 92,9 %.
- [ ] Pravdu pro skutečné dokumenty má Ondřej (`pravda_RoughScans.zip` z chatu 2026-12-08); v další sešně ji přiloží s PDF.
- [ ] Podpis exe (SmartScreen): SignPath Foundation – připravit `CODE_SIGNING.md` a krok v `build.yml`, až Ondřej řekne a podá žádost.

## Nové velké funkce (Ondřej 2026-12-08 19:58, `docs/ZADANI.md` → poslední oddíl; návrh v odpovědi téže sešny, čeká na volby)

- [x] **Jádro převodu do Wordu a Excelu – 0.6.0 (D-041)**, příkaz v Nástrojích a v Export ▾; měření `docs/PREVOD_MERENI.md`.
- [ ] **Okno „Převod – pracovní kopie“** (volba 4a) na větvi `vzhled-0.7` se snímky z Windows; původní popis: struktura místo polohy (odstavce, tabulky,
      obrázky razítek a podpisů, žádná textová pole), spojování řádků do odstavců, sloupce textu, čisté znaky, čísla v Excelu jako čísla
      (ale nuly na začátku a účty jako text), kontrola součtů a nesmyslných tabulek, nejistá slova žlutě; měření na `tests/ocr_cases.py`.
- [ ] **Průzkumník:** strom složek + náhledy PDF (filtr), ikona v levém pruhu; převzít z PicsVieweru (MIT, stejný autor) `ui/panels.py`
      FolderTree, `ui/browser.py`, `ui/filemodel.py`; náhledy ale jen v hlavním vlákně (PyMuPDF) a cache bez Pillow a sqlite (okno je nenačítá).

## Další verze vzhledu (Ondřej 2026-12-08 večer, `docs/ZADANI.md` → poslední upřesnění)

- [ ] Úvodní stránka: poslední soubory s náhledy (mřížka / seznam), mazání jednoho i všech, bez reklam a doporučení.
- [ ] Hustota: položky nabídek, seznamů a panelů o polovinu hustší než v Acrobatu (dnes `QMenu::item` 5 px nahoře i dole,
      lišta 2 px); ověřit snímkem 1920 × 1080 při 125 %.
- [ ] Nic se nepodbízí: přehled nástrojů jen v panelu „Všechny nástroje“; na očích jen urgentní (lišta, F2–F10, stavový řádek) a OCR.
- [ ] Vyplnit a podepsat (bez certifikátu), razítka, vodoznak / záhlaví / číslování, Vytvořit PDF v okně – výběr v `docs/ZADANI.md`.

## Nejdřív ověřit na T460 (nejde z CI)

- [ ] Ostrost textu při měřítku Windows 125 % (snímky z CI při 125 % jsou ostré; na jeho stroji neověřeno – neptat se na „měřítko“, ale zda
      je písmo a ikony ostré).
- [ ] Start na T460: cíl do 1 s teplý, do 2 s studený (CI: 0,65 s / 1,05 s na rychlejším stroji). Číslo je od 0.4.0 trvale ve stavovém řádku.
- [ ] Tisk na skutečné tiskárně (otestován jen tisk do PDF).
- [x] Reakce antiviru na nepodepsaný PDFboy.exe: SmartScreen varuje (Ondřejovy snímky 2026-12-08) → Odblokovat zip, nebo podpis (výše).
- [ ] Nastavit jako prohlížeč F3 v Total Commanderu a vyzkoušet otevření druhého souboru do běžícího okna.

## Další funkce

- [x] OCR (use case 9) – hotovo ve verzi 0.2.0, viz `docs/OCR.md`.
- [ ] OCR, co zbývá: ověřit na Ondřejových skutečných skenech (příkaz „Vyzkoušet OCR“ a ruční kontrola několika zpráv); šikmá razítka na šedých
      a černobílých skenech; pořadí textu u fotek dvousloupcových stránek; ruční písmo se nečte vůbec (jen se nahlásí jako nepřečtená plocha);
      nabídka OCR při hledání ve složce, které přeskočilo skeny; oprava rozpoznaného slova přímo v okně výsledku.
- [ ] Word/Excel → PDF: příkaz v okně (jádro `tools.office_to_pdf` existuje, hledá LibreOffice).
- [x] Kopírování stran mezi záložkami (Ctrl+C / Ctrl+V v organizéru) – 0.10.0 (D-063).
- [ ] Vodoznak, číslování stran, záhlaví a zápatí, ořez stran.
- [ ] Tisk: brožura a víc stran na list vlastním kódem (teď to umí jen ovladač tiskárny).
- [ ] Vyplňování formuláře kliknutím přímo na pole ve stránce; přepínače (radio).
- [ ] Přiřazení k .pdf z aplikace (jen pro uživatele, vratně).
- [ ] Přesun a změna velikosti vložené poznámky myší.

## Dluhy

- [ ] Testy pro: okno porovnání, režimy barev, jednu instanci, EPUB/XPS.
- [x] `ui/view.py` (563 → 364) a `ui/mainwin.py` (576 → 394) rozděleny 2026-12-08: stavba okna je v `ui/chrome.py`, úvodní seznam
      v `ui/welcome.py`, text a výběr ve `ui/view_text.py`, kreslení ve `ui/view_paint.py`.
- [x] CI hlídá rozpočet startu z `project.json` → `budgets` varováním (`packaging/start_budget.py`, test `tests/test_ci_tools.py`):
      věta jde do `out/start.txt`, `out/stav.txt` a k běhu v GitHubu; tvrdá brána to není, první start na serveru kolísá.
- [x] Sestavení `main` 6e41ac1 (běh 48029587473) bylo po 50 minutách zrušeno: celý běh 3–7× pomalejší (testy 1147 s místo 161 s, teplý
      start sestavené aplikace 3,2–3,5 s místo 0,65 s, měření OCR nedoběhlo). Byl to pomalý server: další sestavení téhož kódu
      (99316ae, běh 48038929199) mělo testy za 164 s a start 0,50 s. Krok testů má teď `--durations=8` a limit 25 minut.
- [ ] Krok instalace českého OCR do Windows v `build.yml` nedoběhl v žádném ze čtyř sestavení, u kterých jsem čas kroku ověřila
      (47935530419, 47940952403, 48029587473, 48038929199: pokaždé 4 min 10 s až 4 min 57 s do vypršení limitu), a podle předávky ani dřív:
      vyhodit, nebo nechat jen na ruční spuštění; druhý motor česky stejně ověří až Ondřej (`PDFboy-cli ocr-stav`).
- [ ] Podnět pro STANDARDS: katalog nemá typ „desktopová aplikace v Pythonu“ (viz `denik/podnety/pdf-boy.md`).
- [ ] Smazat sloučené větve `vzhled-0.3`, `vzhled-0.4`, `vzhled-0.7` (celé v `main`, ověřeno po `git fetch --unshallow`). Ondřej povolil 2026-12-11, ale proxy sandboxu `git push --delete` odmítá (HTTP 403) – smaže Ondřej na GitHubu v Branches (ikona koše).
