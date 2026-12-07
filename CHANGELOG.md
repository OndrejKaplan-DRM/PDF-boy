# Změny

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
