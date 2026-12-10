# OCR: rozpoznání textu ve skenech

Verze 0.6.2, 2026-12-10 (kontrolní čtení hlasuje, slovník, D-044; textová vrstva po řádcích, D-045). Fotky z mobilu od 0.5.0 (D-040). Čísla v tomto souboru jsou z měření na 120 zkušebních případech (`docs/OCR_MERENI.md`);
zkušební případy jsou vymyšlené a vyrobené programem, **ne skutečné skeny** – viz Meze.

## Co to dělá

| Krok | Co se stane |
|---|---|
| Kdy se nabídne | Nikdy samo po otevření. Žlutý pruh nad lištou hledání se objeví, až když na skenu hledáš (Ctrl+F), kopíruješ (Ctrl+C bez výběru) nebo exportuješ text. Jinak `Nástroje → Rozpoznat text ve skenu (OCR)…`, Ctrl+Shift+R. |
| Co se čte | Strany bez textu celé. Na stranách, které text mají, jen to, co je navíc v obrázcích (vložený sken, razítko). Strany jen s textem se přeskočí. |
| Fotka dokumentu (0.5.0) | Pozná se podle okraje, který není papír (stůl, stín). List se najde jako uzavřený obrys, nebo – když přesahuje záběr – ze čtyř hran (skrytý roh se dopočítá), narovná se perspektiva a rozlišení se odhadne z výšky písma. Fotka vložená do PDF pootočená (Acrobat ji vkládá na šířku otočenou o 90°) se čte z obrázku i s otočením. Textová vrstva kopie sedí na slovech i po narovnání. Skeny touto cestou nejdou. |
| Úprava obrazu | Vyrovnání světla a barvy papíru (foto mobilem, zažloutlý papír), sklon do ±20°, otočení o 90/180/270°, odstranění zrnění u černobílých kopií, vymazání linek tabulek (jinak se text v tabulce vynechává). |
| Razítka | Barevný inkoust se oddělí, z hlavního čtení se vymaže a přečte se zvlášť ve vlastním sklonu. Razítko je vždy „ke kontrole“. |
| Tabulky | S linkami podle mřížky, bez linek podle společných svislých mezer. Dva sloupce souvislého textu se čtou levý, pak pravý. |
| Jednotky | Opraví typické záměny: `mmol/1 → mmol/l`, `umol/l → µmol/l`, `1079/1 → 10^9/l` (poslední vždy označí ke kontrole). |
| Kontrolní čtení (0.6.2) | Každá strana se čte dvakrát (podruhé v měřítku 0,8, nebo druhým motorem). Slova se párují podle těsného obrysu inkoustu; když druhé čtení jen ztratí háčky, za neshodu se to nepočítá. Sporná slova a **všechna čísla** se přečtou potřetí („rozhodčí čtení“: výřezy slov zvětšené na výšku ~60 px pod sebou, sousední slova vybělená) a rozhodne většina: dvě shodná čtení platí, oprava čísla většinou se označí „opraveno“, tři různá čtení = „neshoda“. Dřív stačila jakákoli neshoda a slabé druhé čtení označilo skoro všechno (D-044). |
| Slovník (0.6.2) | Z jazykových dat Tesseractu (`ces.traineddata`, 290 431 tvarů; nic se nepřibaluje). Slovo, na kterém se čtení shodla, ale čeština ho zná jen s háčky, je „bez diakritiky“ s návrhem („snizeno“ → „sníženo“, „oznaceny“ → „označeny / označený“). Slovo s trojicí písmen, kterou čeština skoro nezná („vcrcjuus“, „Výpo&t“), je „mimo slovník“; odborná slova a jména s běžnými trojicemi („nekardiální“, „Habart“) projdou. Vypnout: proměnná `PDFBOY_LEX=ne`. |
| Výstupy | Prohledávatelná kopie `název (ocr).pdf` (obraz stránky se nemění, text je neviditelná vrstva; v klíčových slovech značka „OCR (neověřeno)“, stránka nese značku `PieceInfo/PDFboy`; strana, která ležela vzhůru nohama nebo na boku, je v kopii otočená správně; textová vrstva má na řádku jedno účaří a jednu velikost písma, velikosti stránky jsou sjednocené do tříd – D-045), text `.txt`, tabulky `.csv` (středník, pro Excel). Originál se nikdy nemění, existující soubor se nepřepíše. |
| Průběh (0.6.2) | Žlutý pruh hlásí stranu, krok a běžící čas: „OCR: strana 2 z 5 (v dokumentu 4) – rozhodčí čtení: 14 sporných slov a všechna čísla…   ⏱ 12 s“, po straně počet přečtených a nejistých slov. Zrušit jde kdykoli; nic se neuloží. |
| Výsledek | Okno se semaforem po stranách a seznamem míst ke kontrole: přečtený text, výřez obrazu, jiné čtení, důvod. Čísla jsou nahoře. Dvojklik skočí na místo v dokumentu. |

## Hlasování na fotkách (0.6.2)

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

## Jak číst semafor

| Barva | Kdy | Co naměřeno na 100 případech | Co s tím |
|---|---|---|---|
| zelená | nejvýš 4 % nejistých slov, žádné nejisté číslo, žádné razítko, nic nepřečteného | 36 případů: znaky 99,7 % (nejhůř 97,9 %), **všech 913 čísel správně** | číst a hledat; čísla ověřit namátkou |
| žlutá | cokoli z toho neplatí | 62 případů: znaky 97,3 % (nejhůř 64 %), čísla 98,6 % správně; z 2 060 čísel 10 chybělo úplně a 2 „tiché“ chyby byly ve skutečnosti „IČ“ přečtené jako „1Č“ | projít označená místa, čísla všechna |
| červená | přes 15 % nejistých slov, nebo se nepřečetla třetina plochy s textem, nebo text nevypadá jako slova | 2 případy (černobílá kopie laboratorního listu, drobné písmo při 100 DPI): čísla 82 % správně, 9 neoznačených chyb (desetinná čárka přečtená jako tečka) | nespoléhat; opsat z obrazu |

Celá sada 120 případů (0.6.2, `docs/OCR_MERENI.md`): z 47 špatně přečtených čísel program 37 sám označil (79 %), 10 zůstalo tichých; z 350 špatných slov 206 (59 %); ke kontrole označil 498 slov (3,6 %). Verze 0.6.1 na téže sadě: čísla 43 z 55 (78 %, tichých 12), slova 240 z 358 (67 %), označeno 579 slov – hlasování ubralo 81 označení, z toho 47 planých, ale i 34 správně označených chyb.
**Semafor tedy říká, kam se dívat nejdřív, ne že zbytek je zaručeně správně.** Vynechané číslo (řádek, který se nepřečetl vůbec) označit nejde;
hlídá ho jen údaj „nepřečtená část stránky“.

## Co vyšlo podle druhu poškození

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

## Meze (poctivě)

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

## Motory

| Motor | Stav | Poznámka |
|---|---|---|
| Tesseract vestavěný v MuPDF (`tess`) | hlavní, vždy | potřebuje jen `ocr/tessdata/*.traineddata` (čeština a angličtina, 8 MB, sada „fast“). Jiný jazyk nebo přesnější sadu „best“ stačí do složky přikopírovat. |
| OCR z Windows (`win`) | volitelný druhý | použije se, jen když má Windows nainstalované rozpoznávání pro češtinu (Nastavení → Čas a jazyk → Jazyk a oblast → čeština → Možnosti → Optické rozpoznávání znaků). Pak čte stranu nezávisle a o neshodách rozhodne rozhodčí čtení (0.6.2). Co je k dispozici, vypíše `PDFboy-cli ocr-stav`. **Stav ověření:** volání z aplikace funguje (test na Windows v CI, anglicky). Česky ověřeno není – do serveru v CI se čeština doinstalovat nepodařila. Pokus, kdy Windows četl česká slova anglickým rozpoznáváním, označil 41 % slov a u čísel odhalil 32 chyb ze 42 (samotný Tesseract s kontrolním čtením 31), tedy bez užitku. Proto pojistka: rozchází-li se motory u více než 30 % slov (ztracené háčky se od 0.6.2 nepočítají), druhý se pro tu stranu zahodí a napíše se to do poznámky. Jestli český motor Windows pomáhá, ukáže `PDFboy-cli ocr-zkouska` (zkusí každý motor zvlášť i oba spolu na tvém dokumentu). |

## Příkazová řádka

```text
PDFboy-cli ocr sken.pdf                       # kopie „sken (ocr).pdf“ vedle originálu
PDFboy-cli ocr sken.pdf --text t.txt --tabulky slozka --bez-pdf
PDFboy-cli ocr sken.pdf --strany "1-3" --rychle
PDFboy-cli ocr-zkouska dokument-s-textem.pdf  # kolik by OCR přečetlo správně; s OCR z Windows porovná oba motory
PDFboy-cli ocr-stav                           # jazyky a motory
```

## Stavba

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
