# Synchronizace s OCR-boy (repo OndrejKaplan-DRM/OCR)

OCR-boy („OCR na steroidech“) je samostatný nástroj stejného autora se společným základem (narovnání fotky z PDF-boy, stejný vzhled).
Ondřej (2026-12-08): „Základ máte společný, občas se sesynchronizujte, ať neobjevujete kolo.“ Tady je, co se kdy porovnalo, co se
převzalo a co by mohlo jít opačným směrem. Čísla jsou ze společného měřítka na Ondřejových skutečných dokumentech (soukromé,
`tests/real_bench.py`, pravda ve formátu `.grid`), nic z dokumentů tu není.

## 2026-12-08 noc – první srovnání (PDF-boy 0.6.0 → 0.6.1, OCR-boy 0.1.0)

Dokumenty (Ondřejův balík RoughScans, 7 PDF): 3 výplatní pásky naskenované mobilní aplikací (jedna rozmazaná, jedna s vrstvou
Paper Capture), 3 fotky výplatních pásek jiného systému (Vema), notářský zápis (str. 1, pomlčkové výplně). Pravda přepsaná ručně
z obrazu: 1 336 slov, 329 čísel, 242 dvojic popisek → hodnota (hodnota ve stejném řádku za popiskem; ve Wordu v řádku tabulky
nebo v odstavci, v Excelu ve stejném řádku listu a čísla jako čísla).

| Nástroj | Slova F1 | Čísla | Falešná čísla | Dvojice v textu | Ve Wordu | V Excelu | Čas (sandbox) |
|---|---|---|---|---|---|---|---|
| PDF-boy 0.6.0 | 83,5 % | 88,8 % | 36 | 66,1 % | 70,7 % | 29,8 % | 75 s |
| OCR-boy 0.1.0 | 93,8 % | 88,1 % | 21 | 80,6 % | 80,2 % | 65,3 % | ~120 s |
| skill ocr-skeny (bez zápisu) | 93,1 % | 92,0 % | 27 | 82,2 % | – | – | ~60 s |
| **PDF-boy 0.6.1** | **93,0 %** | **88,8 %** | **26** | **77,7 %** | **77,7 %** | **69,0 %** | **41 s** |

Notářský zápis str. 1 zvlášť: PDF-boy 0.6.0 70,1 %, OCR-boy 95,7 %, vrstva Paper Capture 77,5 %, PDF-boy 0.6.1 97,3 %.

### Co PDF-boy převzal z OCR-boy
- **Tabulky bez linek z řádků s krátkými úseky** (`layout.unruled_tables` → u nás `ocr_layout.form_tables`): řádek s ≥ 3 úseky
  (nebo 2 s číslem a širokou mezerou), ≥ 3 takové řádky za sebou, sloupce z pruhů bez slov. Doplněno: přesné okraje místo dílků,
  oddíly formuláře podle mezery (relativní: > max(0,8 výšky písma, 1,8 × medián mezer)) jako samostatné tabulky na jednom
  listu Excelu; řádky těsně u linkované tabulky se jako formulář neberou (`near_grids`), patří k ní (`faded_rows`, vybledlé linky).
- Nepřevzato: dva motory (PP-OCRv5 přes onnxruntime, tesserocr) – na skutečných dokumentech nečetly lépe (F1 93,8 proti 93,0 %),
  zip 186 MB proti 110 MB a ~3× pomalejší.

### Co by mohl převzít OCR-boy z PDF-boy (k jejich rozhodnutí)
- **Maska barevného inkoustu z barevnosti (max − min > 90), ne ze sytosti HSV** (`core/ocr_img.color_mask`). OCR-boy má
  `checks.color_mask` se sytostí > 70; u PDF-boy to na tmavém textu s nádechem ze skenovací aplikace dělalo falešná razítka
  (notářský zápis 12 „razítek“ přes text, slova 82 → 97 % po změně).
- **Vymazání pomlčkových výplní** před čtením (`core/ocr_clean.dash_runs`): řada ≥ 5 krátkých vodorovných čárek ve výšce středu
  písma. Notářské zápisy a smlouvy je mají na každém řádku.
- **Výška znaků bez čárek výplní** (`ocr_clean.char_height`): medián výšky tahů na zápisu vyšel 8 bodů místo 22, protože čárek
  bylo víc než písmen.
- **Měřítko na skutečných dokumentech** (`tests/real_bench.py` a formát `.grid`) – OCR-boy má v „Kde začít příště“ bod 2
  „Ondřejovy dokumenty jako měřítko“. Pravdu pro 7 dokumentů z 2026-12-08 má Ondřej (soubor `pravda_RoughScans.zip` z chatu).

### Co ještě chybí oběma
- Oddíly formuláře vedle sebe s vlastním řádkováním (rámečky Vema: „Tarif 15 700“ leží mezi dvěma řádky sousedního rámečku).
- Kontrolní čtení čísel jiným rozvržením (skill: psm 11 odhalil 26 z 27 chybných čísel); MuPDF rozvržení nastavit nedovolí.
- `tessdata_best`: u PDF-boy +2 až +9 bodů na páskách, 3× pomalejší (čeká na Ondřejovu volbu).

## 2026-12-09 – OCR-boy 0.2.0 (z jejich deníku ve STANDARDS, `denik/journal/ocr.jsonl`), k převzetí příště

- **Razítko proti zabarvenému textu:** OCR-boy došel ke stejné chybě (sytost HSV) a k barevnosti max − min, ale našel i její mez:
  **vyfocené razítko má barevnost jen ~65**, pevný práh (u nás 90, u nich zkoušen 70) ho mine. Jejich řešení: sousedství
  barevných bodů s tmavými tahy (zabarvený text 0,4–1,0, razítko 0,0) + barevnost tmavých bodů proti nádechu stránky; formulář
  na fotce znaky 97,2 → 98,1 %. U nás tomu odpovídá pokles „Razítko %“ u fotek na stole 100 → 92,9 % (`docs/OCR_MERENI.md`).
  → převzít do `ocr_img.color_mask` / hledání razítek a změřit `ocr_bench.py --poskozeni foto` + `real_bench.py`.
- **Kontrolní součty:** nejistou číslici potvrdí jen souvislá řada čísel ve sloupci (1 998 = 598 + 140 + 1 260); součty 2–3 čísel
  jen jako informace (náhodná shoda ~1 % na částku). U nás `conv_layout.check_numbers` (a × b = c, řádek Celkem) – porovnat.
- **Datum „20. 4. 2025“:** pravidlo pro desetinnou čárku mazalo i mezeru za tečkou; u tečky rozhoduje mezera v obraze ≥ 0,35 šířky
  znaku. U nás ověřit, zda podobné spojování nemáme (`conv_model.clean`).
- **Průchod rozpoznáváním naživo** (Ondřejův nápad s červenými čtecími rámečky): OCR-boy 0.2.0 ho má v okně (proces hlásí
  události do stdout a `prubeh.jsonl`, okno kreslí rámečky a umí přehrání). PDF-boy má zatím jen záznam `ocr.TRACE`
  a prototyp `tests/ocr_trace.html`; když ho Ondřej bude chtít i v PDF-boy, vzít formát událostí od OCR-boy, ať je jeden.

## 2026-12-10 večer – rozhodnutí 1a a návrh smlouvy

Ondřej („1a“, „Ohledně OCR – to řeší jiné sešny“): **PDF-boy OCR sám nevyvíjí, převezme jádro OCR-boy.** Důvod z měření
(soukromé OCR-testdata, jen čísla): na 22 fotkách hustého textu PDF-boy 0.6.2 79,7 % znaků, OCR-boy 0.5.0 98,7 %; na 20 skenech
100 DPI PDF-boy 73,7 % (zprávy 95,2 %, doklady s ochranným tiskem 36,5 %).

Návrh smlouvy (OCR-boy to už předpokládá v D-022: „rychlý se vkládá do dalších aplikací bez Qt, proces `OCRboy-cli … --json`“):

| Kdo | Dělá | Nedělá |
|---|---|---|
| OCR-boy | rozpoznání: obraz → model dokumentu (slova s rámečky v bodech stránky, stav jistoty, bloky, tabulky, značky razítek); profil `rychly` pro PDF-boy, `plny` pro sebe; Word a Excel | nezapisuje do PDF |
| PDF-boy | stránky, kopie s textovou vrstvou z modelu (po řádcích, D-045), hledání, export, okno a průběh | nerozpoznává (jen nouzové OCR MuPDF, když OCR-boy chybí) |

- Volání: `OCRboy-cli prevod SOUBOR --strany … --proces MODEL.json --profil rychly`; průběh po řádcích JSON na stdout (už teď
  pro okno OCR-boy), PDF-boy z něj kreslí čtecí rámeček (`ui/ocr_live.py`).
- Verze smlouvy v modelu (`"smlouva": 1`); PDF-boy odmítne neznámou hlavní verzi s hláškou, ne pádem.
- Hledání OCR-boy: vedlejší složka sady (`..\OCR-boy\OCRboy-cli.exe`), pak cesta z nastavení. Bez OCR-boy PDF-boy nabídne
  nouzové OCR a řekne, co chybí. Velikost PDF-boy po odebrání OpenCV a vlastního OCR odhadem pod polovinu.
- Měřítko obou: `OCR-testdata` (`nastroje/cmp.py`, `tests/bench_real.py`), konvence pravdy 4a (nerozlišitelné l/I/1 a 0/O
  a čísla řádků formulářů se nepočítají).

## 2026-12-10 – „detektivka“ z kalibrace: vazby, které skenu chybí (pro OCR-boy, bez obsahu dokumentů)

Ondřej: OCR je intelektuální sudoku – k pravdě vede frekvence slov, znalost tématu, kontext a souvislosti, v krajním případě
i kontext z důvěrných dat. Co se na dvou skutečných dokumentech (22 fotek, 20 skenů) ukázalo jako vazby navíc:

1. **Opakování:** šablonové texty (hlavička nemocnice, popisky polí) se opakují na mnoha stranách; přeskenovaná stejná strana
   je v balíku dvakrát. Hlasovat napříč stranami a mezi skeny téhož – zvlášť u í/i, které při 100 DPI zrak ani OCR nerozliší
   (na zprávách 52 z 372 chyb).
2. **Identifikátory s vnitřní stavbou:** rodné číslo (datum + dělitelnost 11) proti datu narození na téže straně; IČO
   (váhy, mod 11); číslo účtu (mod 11); VIN (17 znaků bez I, O, Q, shodný napříč doklady); kódy MKN-10 (písmeno + číslice,
   uzavřený seznam); data (platná, pořadí událostí).
3. **Aritmetika:** součty a rozdíly (dědické řízení: aktiva, pasiva, podíly sedí na haléř); laboratorní vztahy
   (MCHC = HGB / HCT, INR a poměry). Tichá chybná čísla jsou nejdražší chyba – vazba je umí najít i opravit.
4. **Znalost tématu:** úřední formulář (technický průkaz, osvědčení o emisích, zápis pojišťovny) má pevné tištěné popisky –
   poznat druh formuláře a popisky vzít ze šablony, rozpoznávat jen vyplněné hodnoty (na formulářích dnes 36,5 % znaků).
   Slovník oboru: latinské diagnózy, zkratky zpráv, místní jména (RÚIAN, offline).
5. **Tiskové překlepy zůstávají:** zprávy mají skutečné překlepy; jazykový model je nesmí „opravit“ potichu – návrh ano,
   přepis ne (jinak OCR „vyhraje“ proti pravdě).
6. **Důvěrný kontext (krajní případ):** místní slovník z Ondřejových už ověřených dokumentů (jména, adresy, VIN) jen v jeho
   počítači, nikdy v repu; vazba „stejná osoba / vozidlo jako v dokumentu X“.
7. **Co oba nástroje dělají špatně:** otočení stránky podle výřezu ze středu (sken s průkazem otočen o 180° chybně); slévání
   sousedních řádků pod ochranným tiskem; rukopis a razítka čtená jako slova.

## 2026-12-12 – PDF-boy 0.8.0 čte přes OCR-boy 0.7.0 (smlouva 1)

Rozhodnutí 1a je hotové. Co PDF-boy z OCR-boy skutečně používá (kód `core/ocrboy*.py`, popis `docs/OCR.md`):

| Co | Jak |
|---|---|
| Volání | `OCRboy-cli prevod SOUBOR --proces MODEL.json --profil rychly|plny [--strany 1-3,7]`, bez okna konzole, pracovní složka v dočasné složce běhu |
| Události (stdout, řádky JSON) | `motory`, `nacteno`, `strana`, `puvodni`, `upraveno`, `radky`, `hlas`, `strana_hotova`, `hotovo`, `chyba` – jen pro průběh a čtecí rámeček v okně |
| Model | z `MODEL.json` jen kořenové `smlouva` a oddíl `pdf` (čte se z konce souboru, zbytek modelu se neparsuje): `strany[]` s `strana`, `rozmer`, `zdroj`, `otoceni`, `semafor`, `radky[]` (`box`, `velikost`, `slova[]` s `text`, `box`, `stav`, `proc`, a `priznaky`), `tabulky[]`, `znacky[]`, `kontroly[]`, `kroky[]` |
| Verze smlouvy | hlavní číslo jiné než 1 → srozumitelná chyba („Aktualizuj PDF-boy“) a nouzové vestavěné OCR |
| Starší OCR-boy 0.6.x | bez smlouvy: vnitřní model stránky a zpětná rekonstrukce geometrie (`core/ocrboy_geo.py`), s poznámkou „aktualizuj OCR-boy“ |
| `nastroj.json` | PDF-boy z něj čte `id`, `verze`, `cli`, `okno`, `smlouva`, `slovesa` (`docs/SADA_BOY.md`) |

Měření na společných sadách (soukromé `OCR-testdata`, sem jen čísla; tabulka v `docs/OCR.md`): fotky 98,71 % znaků v rychlém
profilu (vestavěné OCR 79,70 %), skeny 100 DPI 82,95 % rychle a 85,44 % důkladně (73,71 %).

### Podněty pro sešnu OCR-boy (k jejich rozhodnutí; repo OCR jen čteme)

1. **Plný profil má na fotkách víc tichých falešných čísel než rychlý.** Sada A (22 fotek), přímo z oddílu `pdf`: čísel se stavem
   `ok`, která v pravdě nejsou, je 23 v plném a 6 v rychlém profilu (na řádku bez příznaku); čtyři z nich nesou stopu
   úspěšné kontroly bez čtení písmen (kontrolní součet prošel, číslo přesto v pravdě není – ověřit). Správně přečtených čísel 93,8 % proti 95,3 %, znaky 98,55 % proti 98,71 %, čas 1,6×. Strany 2, 10, 13, 17–21
   pořadí sady A. Na skenech 100 DPI (sada B) plný profil naopak pomáhá (čísla 77,0 % proti 70,2 %).
2. Tištěné „1.“ na čisté stránce vyrobené programem dostalo stav `rukou` (stopa „rukopis?“).
3. `--proces` zapisuje ke každé straně obrazy (`strana_N.png`, `puvodni_N.jpg`, `nahled_N.jpg`), které PDF-boy nepotřebuje a po
   každé straně maže. Přepínač, který je vynechá, by ušetřil čas i místo.
4. Smlouva nemá druhé čtení nejistého slova. PDF-boy ho skládá ze stopy `proc` („„c“: motory a / b“), což je křehké; pole
   `jinak` u slova by bylo čistší.
5. Oddíl `pdf` vzniká až na konci běhu, takže okno PDF-boy během čtení nezná semafor hotové strany. Událost `strana_hotova` by
   mohla nést semafor a počty.
6. `MODEL.json` nese vedle oddílu `pdf` celý vnitřní model (9,8 MB na 20 stran); PDF-boy z něj čte jen konec souboru.
7. `nastroj.json` nemá číslo verze formátu. PDF-boy čte chybějící jako 1 a sám vydává `"sada": 1`; stálo by za to sjednotit.

## 2026-12-25 – podněty z převodu tabulek (PDF-boy 0.14.4, OCR-boy 0.9.1, 13 těžkých veřejných skenů)

PDF-boy teď rozděluje slova do buněk podle textu z `tabulky[].bunky[].text` a s tabulkou OCR-boy souhlasí 747 z 782 řádků (95,5 %).
Co by pomohlo na straně OCR-boy:

1. **Obal slova sražený k lince tabulky:** `radky[].slova[].box` má u některých čísel výšku asi 2 body a leží na lince pod řádkem,
   přitom `radky[].box` téhož řádku je správně. Stejně špatně vychází `velikost` (kolem 2,0). PDF-boy to opravuje podle obalu řádku.
2. **Buňka přes celou tabulku:** u jedné tabulky bez linek má jedna buňka posledního řádku obal celé tabulky, hranice řádků pak nerostou.
3. **Dvě tabulky přes sebe:** na jedné straně se obaly dvou tabulek překrývají a část slov patří do obou.
4. U skenu nakřivo by místo obalu rovnoběžného se stranou stačil čtyřúhelník buňky (nebo úhel strany ve smlouvě).

## 2026-12-26 – OCR-boy 0.13.0 (`026086a`)

Smlouva zůstává 1. Pole `jistota` je nově skutečný odhad, že je slovo přečtené správně (ke kontrole jde slovo pod 0,90). PDF-boy ho nečte:
řídí se jen polem `stav` a semafor strany bere hotový, proto se u nás nic neměnilo. PDF-boy 0.21.2 s OCR-boyem 0.13.0 ze zdrojáků prošel
všemi 23 zkouškami `tests/test_ocrboy_real.py` (Linux; sestavený zip ve Windows s ním ještě nikdo nezkusil).
Nevyužité zůstává pole `navrhy` (od 0.12.0), viz `TODO.md`.
