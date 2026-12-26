# TODO

Seřazeno podle přínosu pro Ondřeje. Stav funkcí: `docs/FUNKCE.md`.

## Po noci 2026-12-25 (co proti placenému Acrobatu ještě chybí; pořadí podle toho, jak často si o to lidé píšou)

- [x] Dva dokumenty vedle sebe se společným posunem a seznamem rozdílů textu (0.15.0, D-093).
- [x] Vlastní tlačítka (0.14.2, levý pruh, D-082); výchozí tlačítka jdou po jednom skrýt (0.18.0, D-111).
- [x] Paměť podpisů a razítek s průhledným papírem (0.14.1, D-080), i vyfocené mobilem (0.14.2). Zbývá: parafa na všechny strany naráz.
- [ ] Přidat záložky z nadpisů dokumentu najednou. Úprava záložek (D-104) a odkazů (D-106) je hotová na větvi (0.17.0).
- [x] Oprava textu přes celý odstavec s novým zalomením (0.21.0, D-121).
- [ ] Prodloužený řádek ať se zastaví u svislé linky a u okraje rámečku. Dnes ho hlídá jen jiný text a barevná plocha, takže v orámované
      tabulce nebo ve formuláři přejede přes čáru (nic se neztratí, je to vidět a jde to vrátit; 0.22.0 spolu s `core/shift.py`).
- [ ] Odstavec, který po opravě naroste, ať posune text pod sebou (`core/shift.py`, 0.22.0). Dnes se oprava odmítne, když pod odstavcem
      není volný řádek: při hromadné zkoušce na veřejných PDF u 33 až 43 % oprav odstavce.
- [ ] Návrhy ze smlouvy OCR-boye (`radky[].slova[].navrhy`, od 0.12.0) nabídnout v pruhu kontroly pracovní kopie; dnes je zahazujeme.
- [ ] Kreslené písmo (Type3), jehož písmena jsou obrázek půjčený ze strany: po začernění ta písmena ze strany zmizí, protože MuPDF obrázek
      zahodí jako nepoužitý (platí i v 0.20.0, na veřejných PDF jsem ho nepotkala).
- [ ] **Vestavěné čtení ze složky s háčkem nebo čárkou v cestě** (`C:\Ondřej\…`): opravené na větvi pro 0.22.0 (`ocr._tess`), zkouška
      `test_reads_from_a_folder_with_czech_letters`. Ve Windows prošla 2026-12-26 (větev, bez vydání); zbývá vydat s 0.22.0.
- [ ] Obrázek 1×1 bod roztažený přes stranu (závoj, stín) po začernění zčerná nebo zmizí, i v 0.20.0; nic neuniká. Nevyzkoušený nápad vlákna
      rešerše: `repack` vrátí původní obrázek, když má všechny body stejné. Soubory `pymupdf_060`, `062`, `133`, `162` v jeho sbírce.
- [ ] Strana, která se sama dlouho kreslí (`pymupdf_139_test_4435`), se po začernění ukládá 20 s až přes minutu.
- [ ] Dlouhý text vložený do svislé buňky tabulky přeteče přes její okraj; text delší než řádek pod polem formuláře vede přes hodnotu pole
      (upozornění program ukáže, `SF424_page2` ze sady pypdf).
- [ ] Jedno společné čtení písmen strany (`ink`, `faces`, `redact`, `leftover`, `retype`): slitek „ﬁ“ má druhé písmeno bez šířky a každý modul si
      s ním radí sám. Za jednu noc z toho byly tři chyby (0.20.0 až 0.21.2), další přijde s prvním novým modulem.
- [ ] Oprava textu ve skenu (z přečteného textu; rozpoznání je hotové v `core/onscan.py`, návrh 24 vlákna rešerše).
- [ ] Soubor s kruhem v prostředcích strany nejde uložit a hláška je anglicky („cycle in resources“).
- [ ] Start pod 1 s i napoprvé po zapnutí počítače (dnes 1,0 s studený, 0,55 s teplý ve Windows na serveru; na T460 neměřeno).
- [ ] Nepřečtená místa z OCR-boy (`strany[].neprectene`, od 0.9.0) ukázat v kontrole „Přečíst sken“.
- [x] Stejná velikost všech stran (0.16.0, D-099). Zbývá nabídnout ji rovnou při slučování a tisku.
- [x] Záložka vytažená do vlastního okna (0.19.0, D-113).
- [x] Zdvojená strana skenu ukládá obrázek dvakrát (0.14.4, D-087).
- [ ] Tabulky ze skenů: sloučené buňky ve Wordu a Excelu opravdu sloučit (dnes text leží v první z nich).
- [ ] Vadná strana se ukáže jako prázdná a program neřekne proč (`render.py`, chyba kreslení se jen zapamatuje).
- [ ] Levý a pravý pruh mají okraj 8 bodů místo 5 (jméno prvku se nastaví až po prvním použití šablony stylů; našlo vlákno rešerše).
- [x] Mrtvý kód podle kontroly standardů (0.19.3): pět funkcí, které nikdo nevolal, je pryč (`glyphs.clone` se používá).

## Učesat podle standardů (zbytek auditu 2026-12-24; U1–U8 hotové v 0.11.1, D-066)

- [ ] U9 Klasický vzhled nemá tlačítko „Přečíst sken“ na liště (jen nabídka a žlutý pruh dole) – rozhodnout s Ondřejem.
- [ ] `tests/test_ui.py` a `tests/test_core.py` (kolem 500 řádků) dělit, až se do nich bude přidávat.
- [ ] `tests/` má 65 souborů (standard A4 je 50): měření (`*_bench.py`, `shots.py`, případy) dát do podsložky, zkoušky začernění spojit.

## Prověřit z minulé práce (stav 2026-12-24)

- [ ] P1 Skutečná myš ve Windows (0.10.0): strany tažené nad jinou záložku a soubory z Průzkumníka na otázku „Sloučit do
      jednoho / Otevřít každý zvlášť“ – testy posílají jen napodobené události.
- [ ] P2 0.9.0 a 0.10.0 na Ondřejově stroji vůbec (úkoly a–d v `docs/STAV.md` → Kde začít příště, bod 4).
- [x] P3 Celá sada 0.11.0 ve Windows: 321 testů, 17 kroků zkoušky, snímky 07–09 prohlédnuté (2026-12-24).
- [ ] P4 „Přečíst sken“ přes okno se skutečným OCR-boy ve Windows: úloha „sada“ ověřila čtení a převod z příkazové řádky
      (23 zkoušek, 2026-12-24), okno samotné tam čte vestavěným OCR.
- [ ] P5 Odhad zbývajícího času („zbývá asi 3 min“) na dlouhém skenu: ověřen jen výpočet na umělých časech.
- [ ] P6 „Uložit PDF s textem“ po úpravách v pracovní kopii: text v PDF je čtení před úpravami (do 7a); zeptat se Ondřeje,
      jestli upozornění stačí.
- [ ] P7 Word se značkami ve skutečném Wordu (barvy, komentáře): testy ověřují jen stavbu souboru.
- [ ] P8 Výklad „Vyslovne ANO“ (2026-12-17): vzato jako potvrzení voleb 1a–8a, ne jako pokyn zapisovat do repa OCR.
- [ ] P9 Start na T460 (CI: 990 ms poprvé, 674 ms podruhé; cíl do 2 s) a písmo o 50 % hustší než Acrobat na jeho displeji.
- [ ] P10 Viditelnost rep: 2026-12-24 12:40 stále veřejná (PDF-boy, STANDARDS, OCR).

## Po zkoušce 0.8.0 (2026-12-12, tři hlasové zprávy; doslova v `docs/ZADANI.md` → poslední oddíl)

Zbývá (pořadí podle Ondřejových voleb z 2026-12-17 „1a–8a“, `docs/ZADANI.md` → poslední oddíl, D-064):
- [ ] „Přečíst sken“ (vydáno v 0.11.0): v klasickém vzhledu tlačítko na liště není (U9; jen nabídka, klávesa a žlutý pruh);
      ukládat kopii PDF s textem rovnou vedle originálu – zeptat se Ondřeje.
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

- [ ] Zbytek z měření na 6 skutečných dokumentech (2026-12-08, deník): PDF-boy 0.4 slova 71 %, čísla 74 %,
  83 falešných čísel; postup ze skillu `ocr-skeny` 92 % / 91 % / 27 (26 označeno). K přenesení (návrh, čeká na Ondřeje):
  1. obrázek z PDF i s maticí umístění (pootočené fotky), narovnání listu i přes okraj záběru, vyrovnání světla, zvětšení na ~32 px –
     Pillow umí perspektivu (`Image.transform(PERSPECTIVE)`), hledání rohů listu bez numpy je práce navíc (D-017);
  2. kontrolní čtení jiným rozvržením místo druhého měřítka (odhalilo 26 z 27 chybných čísel);
  3. `tessdata_best` místo `_fast` (+4 body, ces +7 MB, pomalejší);
  4. do `tests/ocr_bench.py` umělé fotky: perspektiva, list přes okraj, stín, 110 DPI, vybledlý tenký tisk (vzor `selftest.py` skillu).
- [ ] Zvlněné skeny (zakřivené řádky): zatím jen vyrovnání sklonu; změřit na umělých zvlněných skenech, pak případně rovnat po řádcích.
- [ ] Chytré načítání do 2 s: počkat na čísla ze stavového řádku z Ondřejova stroje (vpravo dole „start … s · otevření … s“).
- [ ] Od Ondřeje po vydání 0.4.0: zda „Rozpoznat znovu“ dalo na jeho skenu čitelný text a co mu ještě chybí. Ptát se na to, co vidí,
      ne na technické parametry.

## Kritika 2026-12-10 (snímky, převedený .docx a hlasová zpráva)

- [ ] Hezčí ikona aplikace – Ondřej zmínil v hlasové zprávě; návrh až po schválení 0.7 (otázka v odpovědi 2026-12-10).
- [ ] OCR, co hlasování nespraví: chyby, které motor udělá pokaždé stejně (rozhodčí čtení dělá tentýž Tesseract) – zkusit rozhodčí
      čtení s `tessdata_best` jen pro sporná slova (+26 MB, ale jen pár desítek slov na stranu) a změřit; slova bez háčků, která jsou
      ve slovníku Tesseractu i bez háčků („vysledky“).
- [ ] Ověřit hlasování na Ondřejových skutečných dokumentech (`tests/real_bench.py`, chybí `pravda_RoughScans.zip`).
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
- [ ] Nastavit jako prohlížeč F3 v Total Commanderu a vyzkoušet otevření druhého souboru do běžícího okna.

## Další funkce

- [ ] OCR, co zbývá: ověřit na Ondřejových skutečných skenech (příkaz „Vyzkoušet OCR“ a ruční kontrola několika zpráv); šikmá razítka na šedých
      a černobílých skenech; pořadí textu u fotek dvousloupcových stránek; ruční písmo se nečte vůbec (jen se nahlásí jako nepřečtená plocha);
      nabídka OCR při hledání ve složce, které přeskočilo skeny; oprava rozpoznaného slova přímo v okně výsledku.
- [ ] Word/Excel → PDF: příkaz v okně (jádro `tools.office_to_pdf` existuje, hledá LibreOffice).
- [ ] Vodoznak, číslování stran, záhlaví a zápatí, ořez stran.
- [ ] Tisk: brožura a víc stran na list vlastním kódem (teď to umí jen ovladač tiskárny).
- [ ] Vyplňování formuláře kliknutím přímo na pole ve stránce; přepínače (radio).
- [ ] Přiřazení k .pdf z aplikace (jen pro uživatele, vratně).
- [ ] Přesun a změna velikosti vložené poznámky myší.

## Dluhy

- [ ] Testy pro: okno porovnání, režimy barev, jednu instanci, EPUB/XPS.
- [ ] Krok instalace českého OCR do Windows v `build.yml` nedoběhl v žádném ze čtyř sestavení, u kterých jsem čas kroku ověřila
      (47935530419, 47940952403, 48029587473, 48038929199: pokaždé 4 min 10 s až 4 min 57 s do vypršení limitu), a podle předávky ani dřív:
      vyhodit, nebo nechat jen na ruční spuštění; druhý motor česky stejně ověří až Ondřej (`PDFboy-cli ocr-stav`).
- [ ] Podnět pro STANDARDS: katalog nemá typ „desktopová aplikace v Pythonu“ (viz `denik/podnety/pdf-boy.md`).
- [ ] Smazat sloučené větve `vzhled-0.3`, `vzhled-0.4`, `vzhled-0.7` (celé v `main`, ověřeno po `git fetch --unshallow`). Ondřej povolil 2026-12-11, ale proxy sandboxu `git push --delete` odmítá (HTTP 403) – smaže Ondřej na GitHubu v Branches (ikona koše).

