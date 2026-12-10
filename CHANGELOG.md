# Změny

## 0.7.0 – připravuje se (větev `vzhled-0.7`, čeká na schválení vzhledu)

Okno „Převod – pracovní kopie“ (D-043): po převodu skenu, fotky nebo PDF se výsledek otevře vedle originálu, jde upravit
(písmo, zarovnání, řádky tabulek, žlutá místa ke kontrole F3) a uložit do Wordu i Excelu; tabulku jde zkopírovat do Excelu.
V dialogu převodu volba „bez okna“ (uloží rovnou jako dřív).
Během OCR a převodu jede po stránce čtecí rámeček: paprsek, dokud se strana čte, pak červený rámeček po slovech, přečtená slova
zeleně, nejistá žlutě (`ui/ocr_live.py`). O aplikaci bez zvuku a uspořádané (tučný název a verze, údaje v tabulce). Záložky
dokumentů oddělené; Ctrl+klik a Shift+klik na záložky je označí a „Soubor → Sloučit otevřené dokumenty“ (Ctrl+Shift+M) je sloučí
i s neuloženými změnami. Uložený převod z pracovní kopie se otevře ve Wordu nebo Excelu.

## 0.6.2 – 2026-12-10

Podle Ondřejovy kritiky z 2026-12-10 (snímky a hlasová zpráva).

- **Kontrolní čtení OCR hlasuje** (D-044). Dosud stačila jakákoli neshoda dvou čtení a slovo bylo nejisté, takže slabé druhé
  čtení (např. OCR z Windows bez češtiny) označilo skoro všechno. Teď sporná slova a všechna čísla přečte potřetí rozhodčí čtení
  ze zvětšených výřezů a rozhodne většina; slabší čtení, které jen ztratí háčky, se nepočítá. Na 30 vymyšlených fotkách se slabým
  druhým čtením: v případech, kde ho dřívější pojistka nechala, nejistých 145 → 62, planých poplachů 117 → 32, červená 5 → 0.
  Na všech 30 se slabým druhým čtením plané poplachy 210 → 104, červená 9 → 2. Jen Tesseract: plané poplachy 127 → 103, chybná čísla označená 94 → 100 %, tichá čísla 1 → 0 (chybných slov označeno 72 → 65 %).
- **Slovník z jazykových dat** (bez nové přílohy): slovo bez háčků, které čeština zná jen s háčky, se označí s návrhem
  („snizeno“ → „sníženo“); slovo s trojicí písmen, kterou čeština nezná, je „mimo slovník“. Velké písmeno uvnitř slova
  („verteLrogenni“) je podezřelé.
- **Textová vrstva kopie po řádcích** (D-045): řádek má jedno účaří a jednu velikost písma, velikosti na stránce se sjednotí
  do tříd. Na zkušebních stránkách 22–37 různých velikostí → 4; výběr textu drží řádek.
- **Průběh**: pruh hlásí stranu, krok („rozhodčí čtení: 14 sporných slov a všechna čísla“, „zapisuji Word“) a běžící čas.
- **Výsledek převodu se hned otevře** ve Wordu a Excelu (aplikací přiřazenou k .docx a .xlsx; vypnout v nastavení) a stavový řádek
  řekne, kam se uložil (D-046).
- **Žádné .bak**: při uložení do originálu zůstane předchozí verze jako očíslovaná kopie „soubor (1).pdf“, „(2)“… (D-046).
- Kopie po OCR má stranu, která ležela vzhůru nohama nebo na boku, otočenou správně; vlastní textovou vrstvu už aplikace
  nehlásí jako „rozbitou“ (stránka nese značku PieceInfo).

## 0.6.1 – 2026-12-08

OCR a převod podle Ondřejových skutečných skenů (D-042). Na sedmi jeho dokumentech (výplatní pásky naskenované mobilem
i vyfocené na stole, notářský zápis) s ručně přepsanou pravdou: slova 83,5 → 93,0 %, dvojice popisek → hodnota ve Wordu
70,7 → 77,7 %, v Excelu 29,8 → 69,0 %, převod 2× rychlejší. Notářský zápis 70,1 → 97,3 %: pomlčkové výplně („Za druhé: ------“)
se před čtením mažou a tmavý text s barevným nádechem ze skenovací aplikace se už nebere jako razítko. Výplatní páska
a jiné formuláře bez linek jsou ve Wordu i Excelu tabulky (dřív se četly jako dva sloupce textu), oddíly formuláře jsou v Excelu
pod sebou na jednom listu. Záhlaví a první řádky linkované tabulky, jejichž linky vybledly, patří k tabulce i tehdy,
když jsou jen dva (vybledlý laboratorní list dřív skončil jako slova po odstavcích). Čísla „14718“ (OCR spolkne úzkou mezeru tisíců) jsou v Excelu čísla, „10.2024“ zůstane text.
Měřítko na skutečných dokumentech: `tests/real_bench.py` (dokumenty a pravda zůstávají soukromě mimo repo). Srovnání
s OCR-boy: `docs/SYNC_OCR.md`.

## 0.6.0 – 2026-12-08

Převod skenu, fotky nebo PDF do Wordu a Excelu (D-041): `Nástroje → Převést do Wordu a Excelu…` (Ctrl+Shift+W, také v Export ▾)
a `PDFboy-cli prevod`. Výsledek je upravitelná struktura, ne kopie vzhledu: odstavce místo řádků s Enterem, nadpisy, tabulky
s mřížkou, razítka jako obrázky v řádku. Čísla v Excelu jako čísla, účty a rodná čísla jako text. Tabulky se přepočítají
(a × b = c, řádek Celkem) a co nesedí, je žlutě; žlutě je i nejisté čtení OCR. Zápis .docx a .xlsx vlastní, bez knihoven.
Měření na 60 vymyšlených dokumentech: tabulky se správným tvarem 100 % u PDF s textem i skenů, čísla v Excelu 98,6 %,
všechny soubory otevře Word (python-docx), Excel (openpyxl) i LibreOffice. Okno „pracovní kopie“ přijde v další verzi.

## 0.5.0 – 2026-12-08

OCR fotek z mobilu (D-040). Fotka dokumentu na stole se pozná podle okraje, který není papír; list se najde (i když přesahuje
záběr – skrytý roh se dopočítá z hran), narovná se perspektiva a rozlišení se odhadne z výšky písma. Fotka vložená do PDF
pootočená (Acrobat ji při převodu obrázku vkládá na šířku otočenou o 90°) se čte z obrázku i s otočením. Textová vrstva
kopie sedí na slovech i po narovnání. Na umělých fotkách: list přes okraj záběru znaky 71,7 → 93,6 %, čísla 72,4 → 98,6 %,
tiché chyby čísel 22 → 0; fotka vložená na šířku 77,8 → 93,9 %; dosavadní „foto mobilem“ 94,1 → 97,0 %. Skeny beze změny.
Textová vrstva z mobilní skenovací aplikace (Adobe Scan, CamScanner, Microsoft Lens…) se nabídne k „Rozpoznat znovu“ vždy:
na Ondřejově formuláři měla 37 % slov správně. Semafor u stránky, která už text má, nepíše „nepodařilo se přečíst skoro nic“.
Měření má 120 případů (2 nové druhy fotek). Nové závislosti numpy a OpenCV jen v procesu OCR, okno je nenačítá.

## 0.4.0 – 2026-12-08

Nic důležitého není schované (Ondřejova zkouška 0.3.0: „Vše jsi až moc schovala“). Řádek nabídek Soubor, Úpravy… je vidět;
☰ zůstává jen pro toho, kdo řádek schová, a k nabídkám se jde dostat vždy (v 0.3.0 schovalo staré nastavení lištu i s ☰).
Horní lišta má popisky u nejčastějších příkazů: Otevřít, Uložit, Tisk, Zpět, Znovu, Export (obrázky, text, kopie), Strany, OCR.
Ctrl+S ukládá do původního souboru (poprvé se zeptá a udělá zálohu .bak), kopie je Ctrl+Shift+S a F2. Zavření s neuloženými
změnami nabízí Uložit / Neukládat / Zrušit. Pravé tlačítko má ikony a víc voleb (podtrhnout, přeškrtnout, začernit, strana,
zobrazení, uložit, tisk). Vzhled se přiblížil PicsVieweru a Total Commanderu: lišta F2–F10 je zase vidět, hlavička panelu je modrý
pruh, pole stavového řádku jsou oddělená. Stavový řádek ukazuje počet komentářů (klik otevře jejich seznam) a dobu startu
a otevření dokumentu. Sken s rozbitou textovou vrstvou od skeneru PDF-boy pozná a nabídne „Rozpoznat znovu“: OCR v kopii starou
vrstvu nahradí. Nastavení se jednou převede (verze 4). 14 nových ikon. Ondřej schválil podle snímků z Windows 2026-12-08
(lišta F2–F10 zůstává vidět). 103 testů.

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
