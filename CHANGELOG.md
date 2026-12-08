# Změny

## 0.3.0 – 2026-12-08

Moderní vzhled jako výchozí, klasický zůstává volbou (Nastavení → Vzhled). Jedna horní lišta s čárovými ikonami kreslenými kódem,
vlevo pruh šesti nástrojů na stránku (výběr, komentář, fixa, text, obrázek nebo podpis, začernění) a „Všechny nástroje“ řazené podle
úkolu, vpravo pruh panelů (strany, osnova, komentáře, nálezy, složka). Řádek nabídek je pod tlačítkem ☰, lišta F2–F10 je ve výchozím
stavu skrytá; zkratky fungují dál a obojí jde zapnout v Zobrazení. Fixa je nástroj: tažením přes text zvýrazní (klávesa H). Pole
„Co chceš udělat?“ otevírá paletu příkazů. Lišta hledání a nabídka OCR jsou nahoře pod horní lištou. Úvodní stránka je list papíru
se seznamem naposledy otevřených. Staré nastavení se jednou převede na nový vzhled. CI porovnává změřený start s rozpočtem
a varuje. Návrh Ondřej posoudil na snímcích z Windows a schválil 2026-12-08. 87 testů.

## 0.2.1 – 2026-12-08

Podněty po první zkoušce na Ondřejově počítači. Text z PDF se špatnou mapou znaků (staré české dokumenty z PageMakeru a Distilleru:
kopírováním vycházelo „MyËka n·dobÌ“) se pozná a opraví – kopírování, hledání i export dávají češtinu, i když Acrobat a prohlížeč ne.
Kroky zpět a znovu jsou na liště se seznamem kroků; nová úprava po kroku zpět už kroky „znovu“ nezahodí, odloží je jako větev.
Pravé tlačítko: s označeným textem kopírovat, zvýraznit, komentář k textu; bez označení komentář a psaní na stránku.
Zvýraznění vypadá jako tah fixou (jde přepnout na rovné). Aktivní záložka dokumentu je výrazná. Ze seznamu naposledy otevřených jde
mazat (Delete, pravé tlačítko, „Vymazat seznam“). Aplikace si měří start a ukazuje ho v O aplikaci. 78 testů.

## 0.2.0 – 2026-12-07

OCR: rozpoznání textu ve skenech (čeština + angličtina) vestavěným Tesseractem z MuPDF. Narovnání sklonu a otočení stránky,
vyrovnání světla u fotek, razítka čtená zvlášť podle barvy inkoustu, tabulky s linkami i bez nich. Výstupy: prohledávatelná kopie
(obraz se nemění), text, tabulky do CSV. Semafor spolehlivosti po stranách a seznam míst ke kontrole s výřezy obrazu. Běží na pozadí
v odděleném procesu, start aplikace se nezměnil. Nabídka se objeví, jen když na skenu hledáš, kopíruješ nebo exportuješ text.
Volitelný druhý motor: OCR z Windows (česky neověřeno). Měření na 100 případech v `docs/OCR_MERENI.md`. 75 testů.

## 0.1.0 – 2026-12-07

První verze. Čtečka s dlaždicovým vykreslováním, organizér stránek, sloučení, rozdělení, vytažení, zmenšení s náhledem,
metadata, hesla, porovnání verzí, poznámky (zvýraznění, psací stroj, komentář, obrázek), začernění s ověřením,
formuláře, ověření elektronických podpisů, tisk, hledání v dokumentu i ve složce, paleta příkazů, příkazová řádka.
Přenosná složka pro Windows se staví a zkouší v GitHub Actions. 44 testů.
