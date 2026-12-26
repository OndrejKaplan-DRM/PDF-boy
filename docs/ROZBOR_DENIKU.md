# Rozbor deníku chyb (26. 12. 2026)

Přečetla jsem celý deník od 7. 12.: 122 chyb, 62 pokusů a 40 varování. Prvních 83 chyb rozebralo 25. 12. vlákno rešerše
(`reserse/zkousky_pdfboy/ROZBOR_DENIKU.md` ve sdílené složce projektu). Tady je 42 chyb, které přibyly od té doby, a co ukazují staré
záznamy. Zařazení k příčinám je můj úsudek z popisu chyby, ne měření.

## Co z toho plyne

1. **Dvě funkce dělají dvě pětiny chyb.** Začernění 37 a oprava textu 12 ze 122. Obě mění cizí obsah strany, ostatní ho jen skládají.
   Při ruční zkoušce začít u nich, a to na kopii dokumentu.
2. **Jedno volání knihovny stálo devět chyb.** `apply_redactions` kromě textu tiše mění i věci okolo: posune zbytek řádku, provede
   všechny čekající značky, smaže odpovědi na komentáře, přepíše znění pro čtečky, vrstvu a kvalitu obrázku. Každý vedlejší účinek jsme
   objevili zvlášť. Proto má mít jedno místo, které po něm porovná všechno mimo pruh, ne sadu záplat.
3. **Opakovaná příčina klesla ze čtyř chyb z deseti na čtvrtinu** (11 ze 42). Pravidlo „po opravě hledej tutéž příčinu jinde“ tedy
   pomáhá, ale jen když se opravdu dodrží. Spojené „fi“ jsem opravila v opravě textu a na začernění nepomyslela; o čtyři hodiny později ho tam našla
   hromadná zkouška.
4. **Zkouška, která čte jen text, nevidí stranu.** Posunuté slovo se rozpadlo, písmeno chybělo a bílý text zmizel na bílém papíře,
   a přitom text strany seděl. Od 0.21.0 se proto po každé úpravě porovnává i obraz.
5. **Vydávala jsem moc rychle.** Od 0.11.0 do 0.21.0 je to 27 verzí za 30 hodin a většina opravovala i něco z předchozích. Kdo má
   program zkoušet, potřebuje jednu verzi, která se pod ním nemění.

## Druhy nových chyb

| Příčina | Počet | Příklad | Co ji hlídá teď |
|---|---|---|---|
| Knihovna MuPDF potichu udělá něco navíc nebo jinak | 17 | úpravy v poškozeném PDF se při uložení zahodily | druhý čtenář souboru, `test_guards.py`, `core/steady.py` |
| Vlastní úvaha neplatí vždy | 10 | nový text na skenu se vytiskl přes původní slovo v obrázku | hromadná zkouška na veřejných PDF |
| Stav okna a pořadí událostí | 5 | pravý klik smazal jinou, dřív vybranou poznámku | náhodná práce s oknem |
| Cesta, kterou jde označené jméno ven | 4 | schránka, tisk, obrázky, vytažené strany | jeden seznam cest v `test_marked_stays_in.py` |
| Windows | 3 | cesta s čárkou otevřela jinou složku | běh ve Windows před vydáním |
| Tichá mez | 2 | hledalo se jen prvních 80 začerněných údajů | `test_limits.py` |
| Písma | 1 | posunutá slova z CorelDRAW v podobném písmu | `test_faces.py` |

## Co je ve starých záznamech pořád otevřené

- Skutečné tažení myší (strany na jinou záložku, soubory z Průzkumníka) ve Windows nikdo nezkusil, zkoušky posílají jen napodobené události.
- Start, tisk na skutečné tiskárně, Word se značkami ve skutečném Wordu a dva monitory: od verze 0.9 nic z toho neběželo na T460.
- Textová vrstva z mobilních skenovacích aplikací bývá špatná (na zkušebním formuláři sedělo 37 % slov) a program na to neupozornil. Záznam
  je z 8. 12., od té doby to nikdo znovu neměřil.
- Knihovna OpenCV přidala sestavení 111 MB kvůli fotkám. Menší náhradu nikdo nehledal.

## Co se mění

1. Po vydání určeném k ruční zkoušce jde do `main` jen oprava toho, co ta zkouška najde. Nové funkce čekají na větvi.
2. Před každým vydáním hromadná zkouška s novým semínkem (115 stran a asi 400 oprav za dvě minuty). Tuhle noc třikrát našla to, co 1 994 zkoušek
   nevidělo.
3. Každá nová chyba v `apply_redactions` patří do jednoho porovnání strany před a po, ne jen do zkoušky toho jednoho případu.
4. U příčiny z knihovny hned `grep` všech míst, kde se stejná věc čte: slitky, znak bez šířky, jednotka strany, znění pro čtečky.

## Dodatek ve 4:45: rozbor hned potvrdila vydaná verze

Sotva byl rozbor hotový, našly se ve vydané 0.21.0 další čtyři chyby. Dvě vlákno rešerše, jednu hromadná zkouška s novým
semínkem a jednu hledání stejné příčiny jinde:

- program spadl při ukládání začerněného PDF s kresleným písmem (0.21.1);
- pruh z hledání zakryl i kus slova o řádek níž, posunutá slova se vytiskla jinými písmeny a ze zakrytého slova šlo zkopírovat „i“ (0.21.2).

Dvě z nich mají příčinu, kterou jsem téhož večera už dvakrát opravila jinde: druhé písmeno spojeného „fi“ nemá šířku. Hledat stejnou příčinu
„jinde“ tedy nestačí, dokud si písmena strany čte pět modulů každý po svém. Proto je v `TODO.md` jedno společné čtení písmen.
Moje sbírka veřejných PDF navíc neměla jediný soubor s kresleným písmem bez vlastních zdrojů, vlákno rešerše jich má devět. Sbírky spojit.
