# OCR: rozpoznání textu ve skenech

**Od 0.8.0 čte OCR-boy** (rozhodnutí 1a, D-047). Leží-li ve společné složce vedle PDF-boy OCR-boy 0.7.0 nebo novější
(`docs/SADA_BOY.md`), čte přes něj; vestavěné OCR popsané níže zůstává jako nouzové. Kdo četl, říká výsledek („četl: …“).

## Čtení přes OCR-boy (0.8.0)

| Krok | Co se stane |
|---|---|
| 1 | Okno pustí pracovní proces `PDFboy-cli ocr … --json` (jako dřív); ten najde OCR-boy (`core/ocrboy.locate`: proměnná `PDFBOY_OCRBOY`, cesta z nastavení, sada) |
| 2 | Pracovní proces pustí `OCRboy-cli prevod SOUBOR --proces MODEL.json --profil rychly` (v dialogu jde zvolit `plny`), jen pro strany, které text nemají. Zaheslovaný soubor, stránky s rozbitou vrstvou („Rozpoznat znovu“) a stránky s textem i obrázkem dostane OCR-boy jako dočasnou kopii stran bez hesla a bez textu |
| 3 | Události z výstupu OCR-boy (strana, řádky, přečtená slova) posouvají průběh a čtecí rámeček v okně; rámečky se přepočítávají z obrazu upravené stránky na body stránky PDF (`core/ocrboy_geo.py`) |
| 4 | Po skončení se z `MODEL.json` čte jen oddíl `pdf` (smlouva 1, OCR repo `docs/SMLOUVA.md`): slova s obaly v bodech stránky, stav slova, řádky, tabulky, značky, kontroly (`core/ocrboy_page.py`) |
| 5 | Z modelu vzniká neviditelná textová vrstva kopie, text, tabulky do CSV a zpráva (`core/ocrboy_out.py`); stránka, kterou OCR-boy otočil ke čtení, je otočená i v kopii |

Semafor stránky se přebírá od OCR-boy a jen zpřísňuje: červená při méně než 5 slovech, při víc než 15 % nejistých slov nebo
při víc než 30 % řádků s nesedícím počtem znaků; žlutá při jakémkoli nejistém slově, řádku s příznakem, razítku, rukopisu nebo
kontrole, která nesedí. Zelená znamená, že OCR-boy nic neoznačil – na skutečných dokumentech je vzácná.
K místům ke kontrole patří nejistá slova (s druhým čtením, když ho OCR-boy uvádí), slova „možná rukopis“ a celé řádky, kde
počet znaků nesedí s obrazem; text je vypisuje na konci strany (`--- ke kontrole:` a `--- řádky ke kontrole:`).

**Nouzový režim:** není-li OCR-boy vedle PDF-boy, nebo jeho běh selže (neznámá smlouva, pád, mlčí déle než 5 minut), čte
vestavěné OCR a výsledek nese důvod („nouzově: …“). V nastavení jde vynutit „jen OCR-boy“ nebo „jen vestavěné OCR“.
OCR-boy 0.6.x (bez smlouvy) funguje dál přes starší model s poznámkou, že je třeba ho aktualizovat.

**Zrušení a úklid** (D-049): „Zrušit“ i zavření okna ukončí pracovní proces i OCR-boy; pracovní složku běhu (kopie stran,
obrazy stran, model) maže okno, takže po zrušeném čtení v dočasné složce nic nezůstane.

### Naměřeno na skutečných dokumentech (2026-12-12)

Soukromá sada (obsah ani názvy sem nepatří): A = 22 fotek hustého textu z mobilu, B = 20 skenů asi 100 DPI (zprávy, doklady,
formuláře). Měřeno skriptem `cmp.py` soukromé sady proti ručně ověřené pravdě, přes PDF-boy 0.8.0 → OCR-boy 0.7.0, 2 jádra.

| Sada | Kdo četl | Znaky | Slova | Čísla správně | Tichá čísla | Chybná slova označena | s na stranu |
|---|---|---|---|---|---|---|---|
| A fotky | vestavěné OCR 0.6.2 | 79,70 % | 69,16 % | 829 / 1197 (69,3 %) | 24 | 861 / 1428 (60 %) | – |
| A fotky | OCR-boy, rychlý | **98,71 %** | 94,80 % | 1141 / 1197 (95,3 %) | **3** | 321 / 390 (82 %) | 11,1 |
| A fotky | OCR-boy, plný | 98,55 % | 94,47 % | 1123 / 1197 (93,8 %) | 23 | 326 / 418 (78 %) | 18,0 |
| B skeny | vestavěné OCR 0.6.2 | 73,71 % | 53,99 % | 419 / 648 (64,7 %) | 76 | 1924 / 2567 (75 %) | – |
| B skeny | OCR-boy, rychlý | 82,95 % | 69,16 % | 455 / 648 (70,2 %) | 58 | 1336 / 1766 (76 %) | 8,7 |
| B skeny | OCR-boy, plný | **85,44 %** | 71,83 % | 499 / 648 (77,0 %) | **42** | 1230 / 1602 (77 %) | 16,0 |

Co z toho plyne:

- Rychlý profil je správná výchozí volba: na fotkách je stejně přesný jako plný (98,7 %) a 1,6× rychlejší.
- Plný profil pomáhá u nekvalitních skenů (znaky +2,5 bodu, čísla +6,8 bodu, méně tichých čísel) za 1,8× delší čas.
- Plný profil má na fotkách víc tichých falešných čísel než rychlý (23 proti 3). Není to chyba měření ani adaptéru:
  počet nezávislý na pořadí slov dává 22 proti 1 a přímo v modelu OCR-boy je 23 proti 6 čísel se stavem „ok“, která
  v pravdě nejsou. Podnět pro OCR-boy (`docs/SYNC_OCR.md`).
- Text PDF-boy neztrácí nic proti vlastnímu měření OCR-boy (plný profil na sadě B: 85,44 % tady, 85,30 % u nich).
- „Tichá čísla“ u OCR-boy počítají jako označená i všechna slova řádku s příznakem (stejně jako měření OCR-boy);
  čísla vestavěného OCR 0.6.2 jsou z 2026-12-10.

Poloha textové vrstvy (zkušební skeny vyrobené programem, pravda na bod přesně, `tests/test_ocrboy_real.py`): rovný,
šikmý (3° a −7°), otočený (90°, 180°, 270°), posunutý a vyfocený sken a čtyři stránky s /Rotate – chybí 0–1 slovo ze 42,
medián odchylky středu slova 0,25–0,53 bodu, nejvýš 1,32 bodu (řádek má 13 bodů).

### Po zkoušce 0.8.0 (0.9.0, D-058 až D-060)

- **Výsledek OCR** (`ui/ocr_result.py`) říká, které soubory vznikly a v které složce, a že originál je beze změny.
  „Otevřít kopii s textem“ otevře kopii v nové záložce a v okně to potvrdí (kopie vypadá stejně jako sken – 0.8.0 působilo,
  že se „neotevřelo nic“). Hlavní tlačítko **„Zkontrolovat a převést do Wordu a Excelu…“** otevře pracovní kopii převodu nad
  týmž čtením (`PDFboy-cli ocr --model`: z jednoho běhu OCR-boy vznikne kopie PDF i model převodu; nic se nečte podruhé).
  Potvrzovat a opravovat čtení jde tam (`docs/PREVOD.md` → Kontrola nejistých míst), ne v seznamu výsledku.
- **Obrázek** (JPG, PNG, TIFF…) se čte jako sken: po otevření se v pruhu nabídne převod do Wordu i OCR; kopie s textem je
  PDF vedle obrázku („fotka (ocr).pdf“). Příkazová řádka: `PDFboy-cli ocr fotka.jpg`.
- **Velikost písma** v kopii: řádky OCR-boy se sjednotí do několika tříd na dokument (rozdíl do 12 % = táž velikost,
  přitažení k běžným velikostem). Platí pro velikost písma zapsanou v PDF; šířku slova dál dorovnává vodorovné měřítko
  (text leží přesně na slovech), takže čtečka, která velikost počítá i z měřítka, může ukazovat drobné rozdíly.
- Text zkopírovaný z kopie do Wordu je prostý text po řádcích skenu (bez odstavců a tabulek) a nese chyby čtení;
  upravitelný text s odstavci, tabulkami a kontrolou dává převod do Wordu a Excelu.

## Vestavěné (nouzové) OCR

Verze 0.6.2, 2026-12-10 (kontrolní čtení hlasuje, slovník, D-044; textová vrstva po řádcích, D-045). Fotky z mobilu od 0.5.0 (D-040). Čísla v tomto oddílu jsou z měření na 120 zkušebních případech (`docs/OCR_MERENI.md`);
zkušební případy jsou vymyšlené a vyrobené programem, **ne skutečné skeny** – viz Meze. Od 0.8.0 se nevyvíjí.
Bez OpenCV a numpy (sestavení s `PDFBOY_BEZ_OPENCV=1`, D-054) čte dál, jen fotku bere jako sken (list nehledá a nerovná).

### Co to dělá

| Krok | Co se stane |
|---|---|
| Kdy se nabídne | Nikdy samo po otevření. Žlutý pruh nad lištou hledání se objeví, až když na skenu hledáš (Ctrl+F), kopíruješ (Ctrl+C bez výběru) nebo exportuješ text. Jinak `Nástroje → Rozpoznat text ve skenu (OCR)…`, Ctrl+Shift+R. Od 0.11.0 (D-065) má pruh jedno tlačítko **Přečíst sken**: čte hned a po dočtení otevře pracovní kopii s kontrolou; dialog s výstupy níže je pod `Nástroje → Čtení skenu: další možnosti → OCR s volbami…`. |
| Co se čte | Strany bez textu celé. Na stranách, které text mají, jen to, co je navíc v obrázcích (vložený sken, razítko). Strany jen s textem se přeskočí. |
| Fotka dokumentu (0.5.0) | Pozná se podle okraje, který není papír (stůl, stín). List se najde jako uzavřený obrys, nebo – když přesahuje záběr – ze čtyř hran (skrytý roh se dopočítá), narovná se perspektiva a rozlišení se odhadne z výšky písma. Fotka vložená do PDF pootočená (Acrobat ji vkládá na šířku otočenou o 90°) se čte z obrázku i s otočením. Textová vrstva kopie sedí na slovech i po narovnání. Skeny touto cestou nejdou. |
| Úprava obrazu | Vyrovnání světla a barvy papíru (foto mobilem, zažloutlý papír), sklon do ±20°, otočení o 90/180/270°, odstranění zrnění u černobílých kopií, vymazání linek tabulek (jinak se text v tabulce vynechává). |
| Razítka | Barevný inkoust se oddělí, z hlavního čtení se vymaže a přečte se zvlášť ve vlastním sklonu. Razítko je vždy „ke kontrole“. |
| Tabulky | S linkami podle mřížky, bez linek podle společných svislých mezer. Dva sloupce souvislého textu se čtou levý, pak pravý. |
| Jednotky | Opraví typické záměny: `mmol/1 → mmol/l`, `umol/l → µmol/l`, `1079/1 → 10^9/l` (poslední vždy označí ke kontrole). |
| Kontrolní čtení (0.6.2) | Každá strana se čte dvakrát (podruhé v měřítku 0,8, nebo druhým motorem). Slova se párují podle těsného obrysu inkoustu; když druhé čtení jen ztratí háčky, za neshodu se to nepočítá. Sporná slova a **všechna čísla** se přečtou potřetí („rozhodčí čtení“: výřezy slov zvětšené na výšku ~60 px pod sebou, sousední slova vybělená) a rozhodne většina: dvě shodná čtení platí, oprava čísla většinou se označí „opraveno“, tři různá čtení = „neshoda“. Dřív stačila jakákoli neshoda a slabé druhé čtení označilo skoro všechno (D-044). |
| Slovník (0.6.2) | Z jazykových dat Tesseractu (`ces.traineddata`, 290 431 tvarů; nic se nepřibaluje). Slovo, na kterém se čtení shodla, ale čeština ho zná jen s háčky, je „bez diakritiky“ s návrhem („snizeno“ → „sníženo“, „oznaceny“ → „označeny / označený“). Slovo s trojicí písmen, kterou čeština skoro nezná („vcrcjuus“, „Výpo&t“), je „mimo slovník“; odborná slova a jména s běžnými trojicemi („nekardiální“, „Koudelák“) projdou. Vypnout: proměnná `PDFBOY_LEX=ne`. |
| Výstupy | Prohledávatelná kopie `název (ocr).pdf` (obraz stránky se nemění, text je neviditelná vrstva; v klíčových slovech značka „OCR (neověřeno)“, stránka nese značku `PieceInfo/PDFboy`; strana, která ležela vzhůru nohama nebo na boku, je v kopii otočená správně; textová vrstva má na řádku jedno účaří a jednu velikost písma, velikosti stránky jsou sjednocené do tříd – D-045), text `.txt`, tabulky `.csv` (středník, pro Excel). Originál se nikdy nemění, existující soubor se nepřepíše. |
| Průběh (0.6.2) | Žlutý pruh hlásí stranu, krok a běžící čas: „OCR: strana 2 z 5 (v dokumentu 4) – rozhodčí čtení: 14 sporných slov a všechna čísla…   ⏱ 12 s“, po straně počet přečtených a nejistých slov. Zrušit jde kdykoli; nic se neuloží. |
| Výsledek | Okno se semaforem po stranách a seznamem míst ke kontrole: přečtený text, výřez obrazu, jiné čtení, důvod. Čísla jsou nahoře. Dvojklik skočí na místo v dokumentu. |

### Hlasování na fotkách (0.6.2)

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

### Jak číst semafor

| Barva | Kdy | Co naměřeno na 100 případech | Co s tím |
|---|---|---|---|
| zelená | nejvýš 4 % nejistých slov, žádné nejisté číslo, žádné razítko, nic nepřečteného | 36 případů: znaky 99,7 % (nejhůř 97,9 %), **všech 913 čísel správně** | číst a hledat; čísla ověřit namátkou |
| žlutá | cokoli z toho neplatí | 62 případů: znaky 97,3 % (nejhůř 64 %), čísla 98,6 % správně; z 2 060 čísel 10 chybělo úplně a 2 „tiché“ chyby byly ve skutečnosti „IČ“ přečtené jako „1Č“ | projít označená místa, čísla všechna |
| červená | přes 15 % nejistých slov, nebo se nepřečetla třetina plochy s textem, nebo text nevypadá jako slova | 2 případy (černobílá kopie laboratorního listu, drobné písmo při 100 DPI): čísla 82 % správně, 9 neoznačených chyb (desetinná čárka přečtená jako tečka) | nespoléhat; opsat z obrazu |

Celá sada 120 případů (0.6.2, `docs/OCR_MERENI.md`): z 47 špatně přečtených čísel program 37 sám označil (79 %), 10 zůstalo tichých; z 350 špatných slov 206 (59 %); ke kontrole označil 498 slov (3,6 %). Verze 0.6.1 na téže sadě: čísla 43 z 55 (78 %, tichých 12), slova 240 z 358 (67 %), označeno 579 slov – hlasování ubralo 81 označení, z toho 47 planých, ale i 34 správně označených chyb.
**Semafor tedy říká, kam se dívat nejdřív, ne že zbytek je zaručeně správně.** Vynechané číslo (řádek, který se nepřečetl vůbec) označit nejde;
hlídá ho jen údaj „nepřečtená část stránky“.

### Co vyšlo podle druhu poškození

| Poškození | Znaky % | Čísla % | Řádky tabulek přesně % | Razítko % |
|---|---|---|---|---|
| čistý sken 300 DPI | 99,6 | 100,0 | 98,5 | 100 |
| 150 DPI, JPEG | 99,3 | 99,5 | 94,6 | 100 |
| sklon 3° / 11° | 99,4 / 99,5 | 99,0 / 99,4 | 94,4 / 90,8 | 100 |
| na boku / vzhůru nohama | 99,7 / 99,8 | 100,0 / 99,8 | 96,7 / 95,1 | 100 |
| vybledlé na zažloutlém papíře | 97,1 | 99,4 | 90,4 | 89 |
| kopie kopie (černobílá) | 97,2 | 96,7 | 79,4 | 0 |
| foto mobilem | 97,0 (dřív 94,1) | 99,6 | 93,8 | 100 |
| foto na stole, list přes okraj záběru (0.5.0) | 93,6 (bez narovnání 71,7) | 98,6 | 84,8 | — |
| foto vložené do PDF na šířku, jako z Acrobatu (0.5.0) | 93,9 (bez 77,8) | 97,9 | 80,8 | — |
| 100 DPI šedě | 94,7 | 96,9 | 96,0 | 0 |

Doba: 3,4 s na stranu s kontrolním čtením (medián, sandbox se 2 jádry), asi polovina bez něj; špatně otočená strana 8–12 s. Na T460 počítej zhruba dvojnásobek.

### Meze (poctivě)

- **Měřeno na vymyšlených dokumentech**: 5 druhů × 2 písma × 10 poškození napodobených programem. Skutečné skeny mají jiná písma, razítka přes text,
  ruční poznámky, přehyby. Skutečné zprávy do veřejného repa nepatří, takže ověření na nich musíš udělat ty: `Nástroje → Vyzkoušet OCR na tomto dokumentu…`
  (u PDF, které text má, vykreslí strany jako sken, přečte je a porovná s pravým textem – bez odeslání kamkoli) a ruční kontrola několika skenů proti oknu výsledku.
- **Ruční písmo se nečte.** Podpis nebo rukou psaná poznámka se buď nahlásí jako nepřečtená plocha, nebo dá nesmyslná slova (označená).
- **Razítko na šedém nebo černobílém skenu** nejde oddělit podle barvy: je-li šikmo, přečte se špatně nebo vůbec (v měření 0 %).
- **Drobné písmo pod 100 DPI** (8 bodů a méně) je za hranicí čitelnosti; strana vyjde žlutá nebo červená.
- **Foto mobilem**: list se narovná, ale **zvlněný nebo přeložený papír ne** (jen perspektiva); silně zvlněný řádek se může přečíst špatně. List musí mít aspoň dvě protější hrany v záběru.
- **Textová vrstva z mobilní skenovací aplikace** (Adobe Scan, CamScanner, Microsoft Lens…) se nebere za pravdu: na skutečném formuláři měla 37 % slov správně a 13 chybných čísel z 39. Nabídne se „Rozpoznat znovu“.
- **Háčky a čárky** se občas ztratí („snizeno“). Od 0.6.2 se takové slovo označí „bez diakritiky“ s návrhem, ale jen když ho čeština bez háčků nezná: některé tvary bez háčků jsou ve slovníku Tesseractu taky („vysledky“) a ty projdou.
- **Stejné chyby obou čtení**: kontrolní i rozhodčí čtení dělá tentýž motor, takže chybu, kterou udělá pokaždé stejně, přehlasuje (v měření „11.2026“ místo „11. 2026“ u slabého druhého motoru). Proto se na fotkách označí asi dvě třetiny chybných slov, ne všechna.
- **Desetinná čárka jako tečka** u slitého tisku (kopie kopie) se neoznačí; strana ale bývá červená.
- Prohledávatelná kopie má text přesně pod obrazem slov, ale s chybami čtení: hledání přesné hodnoty tak může minout. Proto značka „OCR (neověřeno)“.

### Motory

| Motor | Stav | Poznámka |
|---|---|---|
| Tesseract vestavěný v MuPDF (`tess`) | hlavní, vždy | potřebuje jen `ocr/tessdata/*.traineddata` (čeština a angličtina, 8 MB, sada „fast“). Jiný jazyk nebo přesnější sadu „best“ stačí do složky přikopírovat. |
| OCR z Windows (`win`) | volitelný druhý | použije se, jen když má Windows nainstalované rozpoznávání pro češtinu (Nastavení → Čas a jazyk → Jazyk a oblast → čeština → Možnosti → Optické rozpoznávání znaků). Pak čte stranu nezávisle a o neshodách rozhodne rozhodčí čtení (0.6.2). Co je k dispozici, vypíše `PDFboy-cli ocr-stav`. **Stav ověření:** volání z aplikace funguje (test na Windows v CI, anglicky). Česky ověřeno není – do serveru v CI se čeština doinstalovat nepodařila. Pokus, kdy Windows četl česká slova anglickým rozpoznáváním, označil 41 % slov a u čísel odhalil 32 chyb ze 42 (samotný Tesseract s kontrolním čtením 31), tedy bez užitku. Proto pojistka: rozchází-li se motory u více než 30 % slov (ztracené háčky se od 0.6.2 nepočítají), druhý se pro tu stranu zahodí a napíše se to do poznámky. Jestli český motor Windows pomáhá, ukáže `PDFboy-cli ocr-zkouska` (zkusí každý motor zvlášť i oba spolu na tvém dokumentu). |

### Příkazová řádka

```text
PDFboy-cli ocr sken.pdf                       # kopie „sken (ocr).pdf“ vedle originálu
PDFboy-cli ocr sken.pdf --text t.txt --tabulky slozka --bez-pdf
PDFboy-cli ocr sken.pdf --strany "1-3" --rychle
PDFboy-cli ocr-zkouska dokument-s-textem.pdf  # kolik by OCR přečetlo správně; s OCR z Windows porovná oba motory
PDFboy-cli ocr-stav                           # jazyky a motory
```

### Stavba

| Soubor | Co |
|---|---|
| `core/ocr_img.py` | úprava obrazu: světlo, sklon, barevný inkoust, čáry, nepřečtená plocha (jen Pillow) |
| `core/ocr_photo.py` | fotky (D-040): obrázek i s umístěním, poznání fotky, nalezení listu, narovnání perspektivy (numpy, OpenCV) |
| `core/ocr.py` | čtení, otočení stránky, kontrolní čtení, příznaky slov, opravy jednotek, kroky průběhu (`PHASE`) |
| `core/ocr_vote.py` | párování dvou čtení, rozhodčí čtení z kontaktního archu, většina (D-044) |
| `core/ocr_lex.py` | slovník z `*.traineddata` (rozbalení DAWG), návrh háčků, trojice písmen (D-044) |
| `core/ocr_layout.py` | řádky, sloupce, tabulky, pořadí čtení |
| `core/ocr_out.py` | semafor (meze nahoře v souboru), textová vrstva po řádcích (`line_metrics`, D-045), text, CSV, `run()` |
| `core/ocr_win.py` | OCR z Windows |
| `ocr_cli.py`, `ui/ocr_ui.py` | příkazy a okno; okno pouští `PDFboy-cli ocr --json` jako proces |
| `tests/ocr_cases.py`, `tests/ocr_bench.py`, `tests/ocr_report.py` | 120 případů, měření (`--poskozeni foto` jen fotky), zpráva |
| `tests/test_ocr_photo.py`, `tests/test_ocr_layer.py` | fotky (narovnání, skrytý roh, vrstva na slovech); rozbitá vrstva a vrstva ze skenovací aplikace |
| `tests/test_ocr.py`, `tests/test_ocr_lex.py` | geometrie textové vrstvy, rozvržení, semafor, čtení, hlasování a rozhodčí čtení, druhý motor, okno; slovník, háčky, trojice |
