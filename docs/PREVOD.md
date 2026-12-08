# Převod do Wordu a Excelu

Verze 0.6.0, 2026-12-08 (D-041). Zadání doslova: `docs/ZADANI.md` → poslední oddíl. Měření: `docs/PREVOD_MERENI.md`.

## Myšlenka

Word i LibreOffice převádějí PDF tak, aby výsledek **vypadal** jako originál: textová pole na pevných pozicích, Enter na konci
každého řádku, zarovnání mezerami. Vypadá to dobře, ale nejde to upravovat. PDF-boy převádí **strukturu**: odstavce, nadpisy,
tabulky a obrázky v řádku textu. Méně hezké, ale upravitelné – a co si program nebyl jistý, je žlutě.

## Co dělá

| Krok | Co se stane |
|---|---|
| Vstup | PDF (i s více stranami) nebo obrázek: JPG, PNG, TIFF, BMP, WebP (fotka se otočí podle EXIF). |
| Text | Strana s vlastním textem se čte z PDF (bez chyb čtení, s tučností a velikostí písma). Sken, fotka a strana s nespolehlivým textem ze skenovací aplikace jdou přes OCR (fotky se narovnají, D-040). |
| Odstavce | Řádky se spojí do odstavců (nový odstavec: mezera navíc, krátký řádek s tečkou nebo bez tečky před velkým písmenem, odrážka, odsazení, jiná velikost písma). Slovo rozdělené na konci řádku se spojí („do-/hoda“ → „dohoda“; „Rakousko-/-Uhersko“ zůstane se spojovníkem). Nadpisy podle velikosti a tučnosti, zarovnání na střed a vpravo. |
| Sloupce | Dva sloupce souvislého textu: celý levý, pak pravý. Blok textu vedle bloku údajů (odstavec vlevo, údaje vpravo): každý zvlášť. |
| Tabulky | Linkované podle mřížky (u PDF s textem z PyMuPDF), bez linek podle společných svislých mezer. Část tabulky s vybledlými linkami nad nebo pod linkovanou se k ní připojí. Tabulka přes konec stránky se spojí. |
| Kontroly | Tabulka s jedním řádkem či sloupcem, z většiny prázdná nebo se dvěma sloupci souvislého textu → text. Víc než 8 tabulek na stránce → upozornění. **Přepočet:** vztah ve sloupcích řádku (a × b = c, a + b = c), platí-li pro většinu řádků, a řádek „Celkem/Součet/K úhradě“ proti součtu sloupce; co nesedí, je žlutě a v souhrnu. |
| Znaky | NFC (háčky jako jeden znak), bez řídicích a neplatných znaků, bez znaků soukromé oblasti písem, ligatury rozepsané („ﬁ“ → „fi“), měkké a nulové mezery pryč, v číslech nezlomitelná mezera. |
| Word (.docx) | Styly Nadpis 1/2, Odrážka, Popisek; tabulky s mřížkou, čísla vpravo, první řádek jako záhlaví (opakuje se na další stránce); razítka jako obrázek v řádku s popiskem „razítko (přečteno: …)“; nejisté čtení zvýrazněné žlutě. |
| Excel (.xlsx) | Každá tabulka na vlastním listu, ukotvené záhlaví. Čísla jako čísla („1 275,50“ → 1275,5 s oddělovači, „15 987 Kč“ s formátem Kč, „3,5 %“ → procento), data jako data. **Jako text** zůstane, co by Excel pokazil: nuly na začátku, účty, rodná čísla, PSČ, telefony, „Z0001“, „1/2“. Nejisté buňky žlutě, výsledky přepočtu pod tabulkou. |

Z okna: `Nástroje → Převést do Wordu a Excelu…` (Ctrl+Shift+W) nebo `Export ▾`. Běží na pozadí jako proces, výstupy se uloží vedle
originálu („název (převod).docx/.xlsx“, existující soubor se nepřepíše). Z příkazové řádky: `PDFboy-cli prevod soubor.pdf|.jpg [--docx …] [--xlsx …] [--strany 1-3] [--json]`.

## Meze

- Vzhled se nekopíruje: písmo, barvy a přesné pozice ne; jen nadpisy, tučné písmo a zarovnání.
- Ruční písmo, podpisy bez barvy, grafy a rovnice se nepřevádějí (barevné razítko a podpis jdou jako obrázek, jen když v nich OCR něco přečetlo).
- Sloučené buňky tabulky se nepoznají (každá buňka mřížky zvlášť); šipky a jiné tvary se vynechají.
- Časopisová sazba s obtékáním a víc než dvěma sloupci může mít pomíchané pořadí.
- Čísla po OCR: přepočet chybu najde jen tam, kde tabulka nějaký vztah má. Ostatní čísla zkontrolujte podle originálu.

## Plán

Okno „Převod – pracovní kopie“ (D-041, volba 4a): vlevo originál s barevnými rámečky (text, tabulka, razítko), vpravo upravitelný
výsledek, šedé pozadí, pruh „pracovní kopie“, pár písem, zarovnání a práce s tabulkami, uložení do .docx a .xlsx a kopie tabulky
do schránky. Vzhled se nejdřív posoudí na snímcích z Windows (větev `vzhled-…`, D-033).

## Stavba

| Soubor | Co |
|---|---|
| `core/conv_model.py` | model (odstavec, tabulka, obrázek), čištění znaků, čtení čísel |
| `core/conv_layout.py` | slova → odstavce a tabulky v pořadí čtení, kontroly a přepočet |
| `core/conv_docx.py`, `core/conv_xlsx.py` | zápis .docx a .xlsx (zip + XML, bez knihoven) |
| `core/convert.py` | vstup (PDF, obrázek), text z PDF nebo OCR, razítka jako obrázky, `run()` |
| `ui/convert_ui.py` | příkaz v okně (proces `PDFboy-cli prevod --json`, průběh v pruhu, souhrn) |
| `tests/test_convert.py`, `tests/conv_bench.py` | testy a měření na `tests/ocr_cases.py` (s `--libreoffice` i kontrola, že soubory otevře LibreOffice) |
