# Stav a předávka

Poslední sešna: **2026-12-08 večer** – 0.4.0 schválena a vydána, pak **0.5.0 „OCR fotek z mobilu“** (Ondřejova volba 1b: numpy a OpenCV).
Další sešna začíná oddílem **„Kde začít příště“** dole, pak `TODO.md`. Předávky na claude.ai číst netřeba: pravda je v repu.

- **Vydaná verze je 0.5.0** (`main` `376fdfc`, sestavení 48137009852, 2026-12-08 19:17 UTC): 109 testů na Windows (227 s), zkouška
  sestavené aplikace v okně 10 kroků v pořádku (okno 859 ms, první strana 52 ms), start 0,77 s první a 0,51 s další (v rozpočtu),
  sestavená aplikace fotku narovná („foto: list narovnán“ v `out/ocr_cli.txt`). Zip 115 134 216 bajtů (dřív 71 MB), složka 257 MB
  (dřív 146 MB): OpenCV `cv2.pyd` 86 MB a OpenBLAS z numpy 21 MB. Start okna se nezměnil (okno je nenačítá).
  sha256 `f10881a90cfad94f9debc45b3ddd0e0834d113c6a6985c836c16bb169eec9c08`.
- OCR na 120 případech (Windows CI): znaky 97,6 %, čísla 98,9 %, řádky tabulek 91,4 %; nové fotky na stole 93,6 % (bez narovnání 71,7 %),
  fotka vložená na šířku 93,8 % (77,8 %); skeny beze změny (fotka se pozná jen u fotek: 0 z 90 skenů, 30 z 30 fotek).

## Verze 0.5.0 – OCR fotek z mobilu (D-040)

Fotka listu na stole se pozná podle okraje, list se najde jako uzavřený obrys z hran, nebo ze čtyř přímek proložených světlou plochou,
když přesahuje záběr (skrytý roh se dopočítá), narovná se perspektiva, rozlišení se odhadne z výšky písma (`core/ocr_photo.py`). Fotka
vložená do PDF pootočená se čte z obrázku i s maticí umístění. Textová vrstva kopie sedí na slovech i po narovnání (afinní přiblížení
pro každé slovo). Vrstva z mobilní skenovací aplikace (Adobe Scan…) se nabídne k „Rozpoznat znovu“ vždy; formuláře se posuzují
po řádcích podle polohy. Měřeno na 6 skutečných dokumentech od Ondřeje (smazány) a na 30 umělých fotkách v `tests/ocr_cases.py`.

## Verze 0.4.0 – nic důležitého není schované (schváleno a vydáno 2026-12-08)

Co je postaveno (D-035 až D-039 v `docs/DECISIONS.md`):
- řádek nabídek Soubor, Úpravy… vidět, ☰ jen když ho uživatel schová; k nabídkám se jde dostat vždy (`chrome.ensure_reachable`);
  nastavení verze 4 jednou vrátí lištu, nabídky a F2–F10 (`config.RESETS`);
- horní lišta s popisky: Otevřít, Uložit, Tisk, Zpět, Znovu, Export ▾ (obrázky, text, kopie), Strany, OCR; lišta F2–F10 vidět;
  hlavička panelu modrý pruh, oddělená pole stavového řádku (vzhled o 30 % k PicsVieweru a Total Commanderu);
- Ctrl+S = Uložit do originálu (poprvé potvrzení a záloha `.bak`), kopie Ctrl+Shift+S a F2; zavření se změnami Uložit / Neukládat / Zrušit;
- pravé tlačítko s ikonami a 17 volbami; 14 nových čárových ikon (vlastní, styl jako Acrobat);
- stavový řádek: „N komentářů“ (klik otevře seznam) a trvale „start X s · otevření Y s“;
- sken s rozbitou textovou vrstvou od skeneru (Ondřejův sken „Morabeza“) se pozná po řádcích a nabídne „Rozpoznat znovu“ (OCR v kopii).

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
Zip má 68 MB, složka 146 MB (OCR přidalo 24 MB: Pillow, jazyková data, vazby na OCR z Windows) (otisky: `out/SHA256SUMS` ve větvi `ci-results`). Sestavuje ho CI po každém pushi do `main` (vydání „prubezne“ se přepisuje).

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
- Nepodepsaný `PDFboy.exe`: Windows SmartScreen může při prvním spuštění varovat.
- OCR: nečte ruční písmo; šikmé razítko na šedém nebo černobílém skenu; drobné písmo pod 100 DPI; u fotek mobilem může pomíchat pořadí sloupců;
  háčky a čárky se občas ztratí bez označení. Měřeno jen na vymyšlených dokumentech. Úplný seznam: `docs/OCR.md` → Meze.
- OCR z okna u rozdělaného (neuloženého) dokumentu čte dočasnou kopii; u zaheslovaného rozdělaného dokumentu vznikne kopie bez hesla.

## Kde začít příště

0. **Ondřejovy volby k převodu do Wordu/Excelu a k Průzkumníku** (návrh v konverzaci 2026-12-08 20:0x, zadání doslova v `docs/ZADANI.md`,
   úkoly v `TODO.md` → Nové velké funkce). Pak podle volby 1: jádro převodu s měřením, nebo Průzkumník.
1. **0.5.0 je vydaná.** Od Ondřeje čekat (neúkolovat ho technicky, ptát se na to, co vidí): co ukazuje stavový řádek vpravo dole
   („start … s · otevření … s“), zda našel všechno, co potřebuje, zda „Rozpoznat znovu“ dalo na jeho skenu čitelný text, co mu chybí.
2. **OCR, co zbývá** (zvlněný list, kontrolní čtení jiným rozvržením, tessdata_best): Ondřej 2026-12-08 dodal skutečné fotky a skeny k testu
   (do repa nepatří – osobní údaje; po sešně smazány). PDF-boy 0.4 na nich: slova 71 %, čísla 74 %, 83 falešných čísel; postup
   ze skillu `ocr-skeny` 92 % / 91 % / 27 (26 z nich označí). Narovnání fotek je v 0.5.0; zbytek v `TODO.md`.
3. Chytré načítání do 2 s podle čísla z jeho stroje (`TODO.md`).
4. Další funkce podle Acrobatu (`TODO.md` → Další funkce); změny vzhledu na větvi `vzhled-…` se snímky z Windows (D-033).
5. Dluhy: velikost sestavení s OpenCV (257 MB složka – zvážit menší náhradu); krok instalace českého OCR do Windows v `build.yml` (4 min, nikdy nedoběhne); smazat sloučené větve `vzhled-0.3`, `vzhled-0.4`.

Startovní prompt další sešny: „Navazujeme na PDF-boy (repo OndrejKaplan-DRM/PDF-boy). Přečti CLAUDE.md a pokračuj podle docs/STAV.md
→ Kde začít příště. /sw-standardy“ + co Ondřej viděl na svém stroji.
