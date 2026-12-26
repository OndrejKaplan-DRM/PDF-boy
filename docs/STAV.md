# Stav a předávka

Další sešna začíná oddílem **„Kde začít příště“** dole, pak `TODO.md`. Starší verze (0.3.0 až 0.10.0), jejich čísla a dřívější
předávka: `docs/archiv/STAV_do_0.10.md`; verze 0.11 až 0.17: `docs/archiv/STAV_0.11_az_0.17.md`; hotové položky TODO:
`docs/archiv/TODO_hotovo.md` (vše číst jen při dohledávání).

## Vydané verze

- **0.18.0** (`49c49f3`, běh 51821021387, 2026-12-25 17:27 UTC, zip 111 MB, sha256
  `2a5fea2314c152419249753f3d055acf76e063c5d70eade98e2562baceacb914`): skrytí výchozích tlačítek, vzhled polí vyplněných webem, šetrné
  zmenšení černobílých skenů, začerněné jméno v adresách odkazů. 1 111 testů ve Windows (208 s), start 775 ms první, další 489 až 493 ms,
  zkouška sestavené aplikace 21 kroků.
- **0.18.1** (`dae8346`, běh 51824938782, 2026-12-25 18:01 UTC, zip 111 MB (116 799 786 B), sha256
  `ae53b04d04b1422f71643cb825ce904d41b4d7a3919560c285180698498488b9`): začerněné jméno přilepené k jinému slovu a v názvu dokumentu.
  1 161 testů ve Windows (266 s; jeden napoprvé spadl pod zátěží: po zavření okna zůstala chvíli dočasná složka čtení, spraveno v 0.19.0),
  start 823 ms první, další 538 až 554 ms, zkouška sestavené aplikace 21 kroků.
- **0.19.0** (`e1b7370`, běh 51827020934, 2026-12-25 18:18 UTC, zip 111 MB, sha256
  `adae625e0faeeea2f654445c6582060cf3bb27313228cbbc23d9b78ee325c7ee`): dokument ve vlastním okně (D-113). 1 188 testů ve Windows (285 s),
  start 864 ms první, další 547 až 561 ms, zkouška sestavené aplikace 22 kroků (snímek `13_vlastni_okno.png` prohlédnutý).
- **0.19.1** (`f3b3077`, běh 51829761921, 2026-12-25 18:40 UTC, zip 111 MB, sha256
  `8e746ee59ec8aa9c48a4b40735966097c0db1d44c4b7c83d30b524eebcdb9e11`): začerněný údaj na skrytých místech (D-115, D-116). 1 252 testů ve
  Windows (268 s), start 851 ms první, další 563 až 595 ms, zkouška sestavené aplikace 22 kroků.
- **0.19.2** (`d4d8e67`, běh 51837628300, 2026-12-25 19:45 UTC, zip 111 MB (116 908 774 B), sha256
  `29814a16b7862dcfa5f9d67fdd7caf34227c94a553a6aef5053987ae7f2fbef4`): označené k začernění nejde ven čitelné žádnou cestou (D-119),
  poškozené PDF, záchrana práce, hledání. 1 377 testů ve Windows (314 s), start 885 ms první, další 576 až 590 ms, zkouška sestavené
  aplikace 22 kroků. Vlákno rešerše ji prošlo nezávisle: 132 příkazů nad dokumentem s neprovedenými značkami, jméno nikde čitelné nebylo.
- **0.21.2** (`b232907`, běh 51891812973): 2026-12-26 03:57 UTC, zip 117 212 630 B, sha256
  `55fbc64a05030f0add93ba7d6d1b16fee59d97021e059750da6b6b10a53f183e`. Ve Windows 2 005 prošlo, 25 přeskočeno (693 s), zkouška okna 23 kroků,
  první start 1,12 s, další 0,73 až 0,77 s. Vlákno rešerše ji zkusilo na 378 skutečných PDF bez vážné chyby.
  Opravuje čtyři chyby z 0.21.0 (`3dd7f4c`, 2026-12-26 03:34 UTC, venku asi 20 minut): pád při ukládání začerněného PDF s kresleným písmem,
  pruh z hledání přes kus slova o řádek níž, jiná písmena po opravě textu a „i“ ze spojeného „fi“ ve zkopírovaném textu. 0.21.1 (`eb762be`)
  se nesestavila, nahradila ji hned 0.21.2.
- **0.20.0** (`0ddd5f4`, běh 51861313750, 2026-12-25 23:13 UTC, zip 112 MB (116 990 785 B), sha256
  `9cfb4d0157298b5cbd86b99d497c1f565bac71eac988de84c0e0d941a2878dea`): kopírování poznámek a podpisu (D-128), začerněná schránka (D-129),
  strany s vlastní jednotkou (D-130). 1 654 prošlo, 25 přeskočeno (425 s), zkouška okna 23 kroků, první start 1,03 s, další 0,68 až 0,69 s.
- **0.19.5** (`9a5292c`, běh 51856992613, 2026-12-25 22:34 UTC, zip 112 MB (116 952 094 B), sha256
  `1f19902e4cd66883ce07ab4e6f0cd138d890a475d212d043b4d6826feebd0d88`): úpravy v poškozeném PDF (D-124), hlášení nečekaných chyb (D-125),
  čekající značky začernění (D-126, D-127). 1 573 prošlo, 25 přeskočeno (434 s), zkouška okna 23 kroků, první start 1,05 s, další 0,70 až
  0,71 s. Vlákno rešerše ji prošlo na 409 veřejných PDF: poznámka i začernění jsou v uloženém souboru u všech 378, které jde otevřít.
- **0.19.4** (`ff7a827`, běh 51842120771, 2026-12-25 20:27 UTC, zip 112 MB (116 934 415 B), sha256
  `411acc09759d2f4da892d57d7ba795f2707a8f1750ce2126ac7d7b1075fb7062`): 1 429 prošlo, 25 přeskočeno, zkouška okna 23 kroků, první start
  1,06 s, další 0,73 až 0,75 s. Čitelné kopie po zrušeném začernění, prázdné písmeno po opravě textu, pravý klik na poznámku.
- **0.19.3** (`1462c15`, běh 51840064202, 2026-12-25 20:09 UTC, zip 111 MB (116 914 881 B), sha256
  `f950c169446a6a685e8cca1d3fdbbd40f0ffc8fff0a58d989695e6b98b692279`): cizí programy se spouštějí bez knihoven PDF-boye (D-120). 1 398 testů
  ve Windows (402 s, pomalejší stroj), start 1,02 s první, další 0,66 až 0,68 s, zkouška sestavené aplikace 23 kroků; nový krok potvrdil,
  že cizí program složku našich knihoven nedostane.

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

0. `git fetch`, poslední běh CI, `git show origin/ci-results:out/stav.txt` (po `git fetch --depth=1 origin ci-results`).
0a. **Stav k 2026-12-26 04:00 UTC:** vydaná je **0.21.2** (`b232907`, čísla nahoře; 0.21.0 uměla spadnout při ukládání začerněného PDF). **`main` je zmrazený**, dokud Ondřej neprojde ruční zkoušku
   (rozhodnutí v deníku, `docs/ROZBOR_DENIKU.md`): do `main` jen oprava toho, co ta zkouška najde. Co má zkusit a co je neověřené, je
   v `/mnt/project-files/k-testu-2026-12-26/pdf-boy.md`. Začni tím, co k ní napsal.
   Známé a neopravené: soubor otevřený přes symbolický odkaz se bere jako jiný a uložení odkaz nahradí souborem; tmavé čtení přepnuté
   klávesou platí jen pro jedno okno, po příštím spuštění pro všechna; nepojmenovaný dokument z druhého okna se po obnově vrátí do prvního;
   soubor s kruhem v prostředcích strany nejde uložit (hláška je anglicky); začerněná čárka nebo tečka těsně u slova zmizí s ním;
   delší řádek v rámečku může přejet přes svislou čáru; vestavěné čtení nefunguje ze složky s háčkem v cestě (TODO).
0b. **Rozdělaná 0.22.0** (jen větev `claude/project-thread-mrz4zj`, `core/shift.py`, D-143): když odstavec opravou naroste, posunou se
   celé řádky pod ním do nejbližšího volného místa. Funguje pro text zapsaný přímo na straně: na 67 narostlých odstavcích z veřejných PDF si
   místo udělalo 33, ostatní odmítne a stranu nechá beze změny (13 patička nebo pevná věc, 10 plná strana, 8 vedlejší buňka, 1 dělený
   sloupec, 2 obrázek na skenu). Zbývá:
   - **hotové na větvi:** pruh z hledání nezúžit u písma, které kreslí mimo svůj rámeček (`ink.slim` → `elsewhere`); v 0.21.2 pruh u takového
     souboru sedne o řádek vedle a slovo zůstane;
   - **hotové na větvi, ve Windows ověřené** (celá sada z `f6cc03f`, 2 009 prošlo)**:** vestavěné čtení ze složky s háčkem v cestě (`core/ocr.py` → `_tess`);
   - text zabalený ve vloženém formuláři (`Do`) se neposouvá; odkaz přes obrázek v posouvané části brát jako pevný a odmítnout;
   - zkoušky navíc: tabulka s čarami, odkazy a zvýraznění pod odstavcem, patička, dva sloupce, rámečky, otočená strana, `UserUnit`, ořez,
     výřez po řádcích, zúžené písmo (`Tz`) a posunuté účaří (`Ts`); dnes jsou v `tests/test_shift.py` dvě;
   - delší řádek zastavit o svislou čáru (`_layout` v `core/retype.py`: úzký vysoký tvar vpravo od řádku je mez);
   - celá sada, náhodná práce, hromadná zkouška s novým semínkem (`mass6.sh`, `massr.sh`), verze, CHANGELOG, FUNKCE.
   Potom oprava textu ve skenu (návrh 24 vlákna rešerše, rozpoznání je v `core/onscan.py`).
0c. Skripty hromadné zkoušky (opravy a začernění na veřejných PDF, porovnání každého písmene): `/mnt/project-files/reserse/zkousky_pdfboy/odstavce/`.
   Zkouška ve Windows bez vydání: posunout větev `vzhled-0.14` na nový stav a do zprávy commitu dát „[cela-sada]“, výsledek je ve větvi
   `ci-nahled` (`nahled/pytest_vse.txt`, snímky `nahled/moderni_125/`).
1. **Noční zadání 2026-12-24** (úroveň placeného Acrobatu): co zbývá, je v `TODO.md` → „Po noci 2026-12-25“, první je úprava
   záložek a odkazů. Zeptat se Ondřeje na vzhled Průzkumníka, vlastních tlačítek a nabídky podpisu.
   **Průzkumník (3d)** – vydaný v 0.12.0; Ondřejův verdikt ke vzhledu dodatečně (snímky `nahled.yml` → `ci-nahled`),
   další nápady: velikost dlaždic kolečkem, tažení souborů vyzkoušet skutečnou myší ve Windows.
2. **Volba k „Přečíst sken“:** vydáno tak, že se samo neuloží nic. Ondřej v jiném chatu týž den chtěl i ukládat kopii PDF
   s textem rovnou vedle originálu, na kartě pak zvolil vydání bez toho. Zeptat se, jestli to chce (nastavení, `read_ui.py`).
3. U9 (klasický vzhled nemá tlačítko „Přečíst sken“ na liště) a 7a (opravy z kontroly zapsat i do PDF).
4. **Ondřej má zkusit na svém stroji** (ptát se na to, co vidí): a) sken → Přečíst sken → projít žlutá místa → Uložit Word;
   b) přetáhnout dvě PDF najednou → Sloučit do jednoho; c) strany táhnout myší nad jinou záložku.
5. `TODO.md` → „Prověřit z minulé práce“ (P1–P10).
6. **Viditelnost rep:** PDF-boy a STANDARDS jsou k 2026-12-24 veřejná, OCR neověřeno; přepíná Ondřej. Před každým pushem `unik.py` (D-061).
7. Podněty pro OCR-boy: `docs/SYNC_OCR.md` dole. Repo OCR odsud jen číst. Vestavěné OCR je zmrazené (D-047).
8. Starší volby: OpenCV a numpy ven ze sestavení (2a), nová ikona, podpis exe, smazání sloučených větví `vzhled-…` (maže Ondřej).
