# Stav a předávka

Poslední sešna: **2026-12-08** (dopoledne dělení modulů a návrh vzhledu, v poledne schválení a vydání 0.3.0, odpoledne 0.4.0 podle Ondřejovy zkoušky). Další sešna začíná tady, pak `TODO.md`.

- **0.4.0 je na větvi `vzhled-0.4` a čeká na Ondřejovo posouzení na snímcích z Windows (D-033).** Ondřej 0.3.0 vyzkoušel 2026-12-08
  14:31–14:45 a napsal „Vše jsi až moc schovala“. Příčina: staré nastavení `ui.toolbar` schovalo lištu i s ☰, převod ho nevracel,
  takže se nedalo dostat k nabídkám (ani k O aplikaci). 0.4.0: nabídky a lišta vidět vždy (D-035), vzhled o 30 % k PicsVieweru
  a Total Commanderu (D-036), Ctrl+S = Uložit se zálohou a dotaz Uložit / Neukládat / Zrušit (D-037), místní nabídka s ikonami
  (D-038), „Rozpoznat znovu“ pro rozbitou textovou vrstvu skenu (D-039), stavový řádek s komentáři a dobou startu a otevření.
  Testy: Linux 102 prošlo + 1 jen pro Windows (132,99 s); Windows náhled 48081309605 (`280fcdb`) 103 prošlo za 159,26 s; start ze zdrojů
  moderní 377–390 ms. Snímky skutečného okna z Windows ve větvi `ci-nahled`. Průběžná předávka: `claude/PDFboy_predavka_2026-12-08_odpoledne_cast1.md` až `_cast3.md`.

- V `main` je verze **0.3.0 „moderní vzhled“**. Ondřej návrh posoudil na snímcích z Windows a 2026-12-08 schválil (sloučit a vydat;
  boční panel po startu zavřený; řádek nabídek pod ☰; lišta hledání nahoře – D-034). Větev `vzhled-0.3` je sloučená (zůstala na `3273a58`, jde smazat).
- Vydání „prubezne“ je **0.3.0** sestavené z `3273a58` (běh 48051391675, 2026-12-08 11:54 UTC): 87 testů na Windows, zkouška sestavené
  aplikace v okně v pořádku, start 1,05 s první a 0,65 s další (v rozpočtu). Zip 71 062 852 bajtů,
  sha256 `fcbb770bb17379b861c95642c784922c1d13a40815ec14296334638c25230b3c`.
- Sestavení commitu `6e41ac1` (běh 48029587473) bylo dopoledne po 50 minutách zrušeno: pomalý server (testy 1147 s místo 164 s);
  další sestavení běžela normálně. Podrobnosti v oddílu Naměřeno.
- Předávka sešny 2026-12-07/08: dokumenty projektu na claude.ai `claude/PDFboy_predavka_2026-12-08_cast1.md` až `_cast3.md`;
  stav po této sešně `claude/PDFboy_stav_2026-12-08_vzhled.md`.

## Verze 0.3.0 – moderní vzhled (schváleno a sloučeno 2026-12-08)

Co je postaveno (rozhodnutí D-027 až D-034 v `docs/DECISIONS.md`):
- moderní vzhled jako výchozí (`ui.style = modern`: Fusion + paleta + šablona stylů, barvy v `ui/theme.py`), klasický volbou v nastavení;
- 28 čárových ikon kreslených kódem (`ui/glyphs.py`), horní lišta, levý pruh šesti nástrojů a „Všechny nástroje“, pravý pruh pěti panelů
  (`ui/chrome_modern.py`), řádek nabídek pod ☰, lišta F2–F10 ve výchozím stavu skrytá;
- fixa jako nástroj (tažením; klávesa H), úvodní list se seznamem naposledy otevřených, vybraná strana v organizéru s rámečkem;
- lišta hledání a nabídka OCR nahoře pod horní lištou (v klasickém vzhledu zůstávají dole);
- starý soubor nastavení se jednou převede na nový vzhled (číslo verze v `nastaveni.json`).

Co bylo ověřeno a kde:

| Co | Linux (sandbox) | Windows (GitHub Actions) | Ondřejův T460 |
|---|---|---|---|
| 87 testů (78 dosavadních, 8 v `tests/test_look.py`, 1 v `tests/test_ci_tools.py`) | ✔ 86 prošlo, 1 přeskočen (jen Windows), 112 s | ✔ 87 prošlo: v sestavení 48051391675 za 212 s, před sloučením v náhledu 48050555955 za 154 s | — |
| Vzhled podle snímků (`tests/shots.py`) | ✔ měřítko 1,25 | ✔ skutečné okno, Segoe UI, 125 %, 1920 × 975 px (větev `ci-nahled`) | schváleno podle snímků 2026-12-08; na jeho počítači **neověřeno** |
| Klasický vzhled se staví a funguje dál | ✔ test + snímek | ✔ snímek | — |
| Start ze zdrojů, moderní proti klasickému (proces → první strana) | medián 294 ms proti 281 ms před změnou (8 běhů, rozptyl 270–404 ms) | na témže serveru vždy stejně: 480–516 proti 478–519 ms (dva běhy), 377–393 proti 382–413 ms (běh 48050555955) | **neměřeno** |
| Sestavená aplikace 0.3.0 (PyInstaller): zkouška v okně (`--selftest`, 10 kroků, snímky ve větvi `ci-results`), start | — | ✔ běh 48051391675: zkouška v pořádku (okno 904 ms, první strana 78 ms); start 1048 ms první, 648 / 653 / 648 ms další | **neověřeno** |

Co chybí nebo je jinak, než by Ondřej mohl čekat:
- místní nabídky stránky ikony nemají; tmavý vzhled okna není (jen tmavé barvy čtení); dialogy mají tlačítka ve výchozím stylu;
- tlačítka „Zpět“ a „Znovu“ mají v moderním vzhledu jen ikonu a šipku se seznamem kroků;
- převod nastavení zavře boční panel i tomu, kdo ho měl otevřený (jednou; pak platí jeho volba).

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
| 87 automatických testů (jádro, okno bez obrazovky v obou vzhledech, skutečné události myši, tažení, CLI, cyklus, OCR, skript rozpočtu) | ✔ (1 přeskočen: jen Windows) | ✔ běh 48051391675, 211,9 s | — |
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
Čísla startu z jeho stroje zatím nejsou – od 0.2.1 je ukáže Nápověda → O aplikaci.

## Naměřeno

| Měření | Hodnota | Kde |
|---|---|---|
| Start: proces → první strana → konec | **Verze 0.3.0 (běh 48051391675): první start po sestavení 1,05 s, další tři 0,65 / 0,65 / 0,65 s; v rozpočtu.** Teplý start je o 0,15 s delší než v předchozím běhu, ale na jiném serveru; ze zdrojů na jednom serveru vychází moderní a klasický vzhled stejně. Verze 0.2.1 po dělení modulů (běh 48038929199): první start po sestavení **1,07 s**, další tři 0,50 / 0,50 / 0,50 s; CI k tomu zapsala „v rozpočtu“. Týž kód o hodinu dřív (běh 48029587473, **pomalý server**: testy 1147 s místo 161 s): 5,68 s a 3,23 / 3,45 / 3,34 s – tentýž kód ze zdrojů startuje na jiných serverech za 0,48–0,52 s, číslo tedy neříká nic o kódu. Verze 0.2.1 (běh 47940952403): první start po sestavení **8,71 s**, další tři 0,66 / 0,65 / 0,64 s. Verze 0.2.0: 0,50 s teplý a 1,0 s první v jednom běhu, 0,80 s a 1,6 s v dalším. Verze 0.1.0: 0,59 s / 1,2 s. | Windows CI – teplý start se s OCR ani s 0.2.1 nezměnil; první start kolísá 1,0–8,7 s a příčina není ověřena (domněnka: antivirus na nové soubory, studený disk). Na T460 musí změřit Ondřej |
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
v šesti bězích vyšel 1,0 / 1,6 / 8,71 / 5,68 (pomalý server) / 1,07 / 1,05 s. CI teď každé měření porovná s rozpočtem a varuje
(`out/start.txt`, `out/stav.txt`). Na T460 to musí změřit Ondřej: Nápověda → O aplikaci.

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

0. **Ondřejovo posouzení 0.4.0** na snímcích z Windows (větev `ci-nahled`). Po schválení sloučit do `main` a vydat.
   Od něj: číslo „start … s“ a „otevření … s“ ze stavového řádku (vpravo dole) na jeho stroji; zda „Rozpoznat znovu“ na jeho skenu
   dalo čitelný text. Bez těch čísel se chytré načítání ladí naslepo.
0. **Verze 0.3.0 je vydaná.** Zeptat se Ondřeje, jak vypadá na jeho počítači: ostrost ikon a písma při 125 %, pole „Co chceš udělat?“,
   fixa tažením, lišta hledání nahoře; a co mu chybí. Další změny vzhledu zase na větvi `vzhled-…` se snímky z Windows (`nahled.yml`).
   Potom podle D-026 nové funkce (TODO → Další funkce podle Acrobatu) a chytré načítání, až budou čísla startu z jeho stroje.
1. Zeptat se Ondřeje na výsledek z T460 (viz TODO, první oddíl; start teď ukazuje O aplikaci) a na OCR na jeho skutečných skenech: co vyšlo zeleně/žlutě/červeně, jestli seznam
   „ke kontrole“ sedí s tím, co sám najde, a co vypsal `PDFboy-cli ocr-stav` (je tam motor `win`?).
2. Podle toho doladit OCR (TODO → „OCR, co zbývá“). Každá změna rozpoznávání = znovu `tests/ocr_bench.py` a porovnat souhrn.
3. Zbytek TODO podle jeho priorit.
