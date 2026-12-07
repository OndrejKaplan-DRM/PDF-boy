# Stav a předávka

Poslední sešna: **2026-12-07** (první). Verze **0.1.0**. Další sešna začíná tady, pak `TODO.md`.

## Co je hotové

Etapy E0–E3 ze zadání a z E4 začernění a příkazová řádka. Úplná tabulka funkcí se stavem: `docs/FUNKCE.md`.
Nehotové z use casů: **OCR (9)**, příkaz v okně pro Word/Excel → PDF (11), vlastní brožura a víc stran na list (12).

## Jak to získat

`https://github.com/OndrejKaplan-DRM/PDF-boy/releases/latest/download/PDFboy-win64.zip` → rozbalit → `PDFboy.exe`.
Zip má 55 MB, složka 122 MB. Sestavuje ho CI po každém pushi do `main` (vydání „prubezne“ se přepisuje).

## Co bylo ověřeno a kde

| Co | Linux (sandbox) | Windows (GitHub Actions, Server 2025) | Ondřejův T460 |
|---|---|---|---|
| 43 automatických testů (jádro, okno bez obrazovky, skutečné události myši, tažení, CLI, cyklus) | ✔ | ✔ (bez testu cyklu a CLI z poslední várky – doběhnou v dalším běhu) | — |
| Sestavená aplikace: start, otevření, hledání, organizér, uložení kopie, zmenšení, tisk do PDF, info, nastavení ve vlastní složce | ✔ | ✔ ve skutečném okně (`--selftest`), snímky ve větvi `ci-results` | **neověřeno** |
| Vzhled (klasický styl, Tahoma 8) | podle snímků | ✔ podle snímků z Windows | **neověřeno** |
| Ostrost při měřítku 125 % | ✔ napodobeno (`QT_SCALE_FACTOR=1.25`) | běželo při 100 % | **neověřeno** |
| Tisk na tiskárně, antivirus, F3 v Total Commanderu, jedna instance | — | — | **neověřeno** |
| Provoz bez sítě | kód síť nepoužívá, TLS knihovny nejsou v sestavení | totéž | provoz neměřen |

## Naměřeno

| Měření | Hodnota | Kde |
|---|---|---|
| Start: proces → první strana → konec | 0,59 s teplý; 1,2 s druhé spuštění; 3,4 s úplně první po sestavení | Windows CI (rychlejší než T460) |
| První strana po otevření souboru | 93 ms | Windows CI |
| 5000 stran: otevření + první strana | 0,16 s | sandbox |
| 5000 stran: přesun 1000 stran | 0,2 s | sandbox |
| Sken 1 GB (40 stran, 26 MB na stranu): otevření | 0,46 s, paměť do 520 MB | sandbox |
| A0 při 3200 %: 30 posunů | 0,31 s | sandbox |
| Cyklus 25× otevřít–upravit–zavřít | přírůstek objektů 0 % | sandbox |

Cíle ze zadání (start do 1 s / 2 s, první strana do 0,3 s) jsou v CI splněny; na T460 to musí potvrdit Ondřej.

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

## Kde začít příště

1. Zeptat se Ondřeje na výsledek z T460 (viz TODO, první oddíl) a opravit, co najde.
2. OCR – jediný neodevzdaný use case.
3. Zbytek TODO podle jeho priorit.
