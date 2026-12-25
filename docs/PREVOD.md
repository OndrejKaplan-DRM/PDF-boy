# Převod do Wordu a Excelu

Verze 0.6.0, 2026-12-08 (D-041); 0.6.1 úpravy podle Ondřejových skutečných skenů (D-042). Zadání doslova: `docs/ZADANI.md` → poslední oddíl. Měření: `docs/PREVOD_MERENI.md`.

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
| Tabulky ze skenů (OCR-boy) | Slova se usazují do buněk podle textu, který k nim dal OCR-boy; poloha rozhoduje jen mezi stejnými čísly (`conv_boy.seats`, D-088). Funguje i u skenu do 8° nakřivo a u čísel nalepených na lince. Měření na 13 těžkých veřejných skenech (782 řádků tabulek, shoda s tabulkou OCR-boy): 0.14.3 42 %, 0.14.4 95 %. |
| Tabulky | Linkované podle mřížky (u PDF s textem z PyMuPDF), bez linek podle společných svislých mezer. **Formulář bez linek** (výplatní páska, výpis: řádky z krátkých úseků popisek → hodnota, 0.6.1 podle OCR-boy) je tabulka dřív, než se hledají sloupce textu; oddíly formuláře oddělené větší mezerou jsou samostatné tabulky. Část tabulky s vybledlými linkami nad nebo pod linkovanou se k ní připojí (i jediný řádek záhlaví, když má úseky ve sloupcích mřížky; věta přes celou šířku zůstane textem). Řádky těsně u linkované tabulky se nehledají jako formulář. Tabulka přes konec stránky se spojí. |
| Kontroly | Tabulka s jedním řádkem či sloupcem, z většiny prázdná nebo se dvěma sloupci souvislého textu → text. Víc než 8 tabulek na stránce → upozornění. **Přepočet:** vztah ve sloupcích řádku (a × b = c, a + b = c), platí-li pro většinu řádků, a řádek „Celkem/Součet/K úhradě“ proti součtu sloupce; co nesedí, je žlutě a v souhrnu. |
| Znaky | NFC (háčky jako jeden znak), bez řídicích a neplatných znaků, bez znaků soukromé oblasti písem, ligatury rozepsané („ﬁ“ → „fi“), měkké a nulové mezery pryč, v číslech nezlomitelná mezera. |
| Word (.docx) | Styly Nadpis 1/2, Odrážka, Popisek; tabulky s mřížkou, čísla vpravo, první řádek jako záhlaví (opakuje se na další stránce); razítka jako obrázek v řádku s popiskem „razítko (přečteno: …)“; nejisté čtení zvýrazněné žlutě. |
| Excel (.xlsx) | Každá tabulka na vlastním listu (oddíly jednoho formuláře pod sebou na jednom listu), ukotvené záhlaví. Čísla jako čísla („1 275,50“ → 1275,5 s oddělovači, „26 985 Kč“ s formátem Kč, „3,5 %“ → procento), data jako data. **Jako text** zůstane, co by Excel pokazil: nuly na začátku, účty, rodná čísla, PSČ s mezerou („405 02“), telefony, „Z0001“, „1/2“, měsíc a rok („10.2024“). Pětimístné číslo bez mezery („14049“, OCR spolkne úzkou mezeru tisíců) je číslo. Nejisté buňky žlutě, výsledky přepočtu pod tabulkou. |

Z okna: u skenu a obrázku tlačítko **Přečíst sken** (Ctrl+Shift+R, D-065: čte hned, pak pracovní kopie); u dokumentu s textem `Nástroje → Převést do Wordu a Excelu…` (Ctrl+Shift+W) nebo `Export ▾`. Běží na pozadí jako proces, výstupy se uloží vedle
originálu („název (převod).docx/.xlsx“, existující soubor se nepřepíše). Z příkazové řádky: `PDFboy-cli prevod soubor.pdf|.jpg [--docx …] [--xlsx …] [--strany 1-3] [--json] [--model model.json]` (`--model`: model dokumentu jako JSON pro okno pracovní kopie).

## Kontrola nejistých míst a opakování (0.9.0, D-055 až D-058)

Po Ondřejově zkoušce 0.8.0 (2026-12-12): „aby ten člověk měl vždycky perfektní kontrolu a orientaci“.

| Co | Jak |
|---|---|
| Kdo čte skeny a fotky | OCR-boy bez okna, když leží vedle PDF-boy (`core/conv_boy.py`; rychlý profil, v dialogu jde zvolit důkladný); jinak nouzově vestavěné OCR. Stránka v pracovní kopii říká „četl OCR-boy“ / „rozpoznáno vestavěným OCR“ / „text z PDF“. |
| Nejisté místo | Každé nejisté slovo (a nejistá buňka tabulky) je vlastní úsek se značkou: nese jiné čtení (druhý motor), důvod a místo na stránce. Model: `conv_model.Run/Cell` – `unsure`, `state`, `alt`, `why`, `box`, `orig`. |
| Pruh kontroly | Výřez originálu u slova, „Přečteno“, „jiné čtení“, „Proč“; slovo je na originálu vlevo v červeném rámečku. Po otevření je vybrané první nejisté místo. |
| Co s místem | **Je to správně** (Ctrl+Enter) → zeleně; **Použít jiné čtení** (Ctrl+J) → modře; **přepsat** v textu → zmodrá samo (vrácení na původní text nebo Zpět vrátí žlutou); **Další** F3, předchozí Shift+F3. „Je to správně“ mimo žluté místo nic nepotvrdí naslepo, jen na další skočí. |
| Word | Zvýraznění žlutě (nejisté), zeleně (potvrzeno), modře (opraveno); komentář u místa říká, co program přečetl, jiné čtení a důvod; první komentář nese legendu a návod, jak značky smazat. Nad 150 nezkontrolovaných míst mají komentář jen čísla (žlutá zůstává všem). |
| Excel | Výplň buňky žlutě / zeleně / modře. |
| Opakování | Každý převod má vlastní okno (samostatné, hlavní okno jde dát před něj); stejný dokument podruhé nabídne otevřenou kopii nebo nový převod; zavření hlavního okna se zeptá na neuložené kopie. Dočasné soubory mizí se zavřením okna. |
| Z výsledku OCR | Tlačítko „Zkontrolovat a převést do Wordu a Excelu…“ otevře pracovní kopii nad týmž čtením (pracovní proces `ocr --model`), nečte se podruhé. |
| Obrázky | JPG, PNG, TIFF… jdou převést i z okna (dřív jen z příkazové řádky); okno ukazuje vlevo totéž PDF, které převod četl. |

Meze kontroly: oprava v pracovní kopii se nepropíše zpět do textové vrstvy kopie PDF (ta vzniká při OCR); text vepsaný těsně
před žluté slovo se za opravu nepočítá (místo zůstane žluté, jde potvrdit); u stránky, která má vlastní text i obrázky
s textem, je text z obrázků jen v kopii PDF.

## Meze

- Vzhled se nekopíruje: písmo, barvy a přesné pozice ne; jen nadpisy, tučné písmo a zarovnání.
- Ruční písmo, podpisy bez barvy, grafy a rovnice se nepřevádějí (barevné razítko a podpis jdou jako obrázek, jen když v nich OCR něco přečetlo).
- Sloučené buňky tabulky se ve výstupu nesloučí: text leží v první z nich, ostatní jsou prázdné; šipky a jiné tvary se vynechají.
- Časopisová sazba s obtékáním a víc než dvěma sloupci může mít pomíchané pořadí.
- Čísla po OCR: přepočet chybu najde jen tam, kde tabulka nějaký vztah má. Ostatní čísla zkontrolujte podle originálu.
- Formulář z rámečků vedle sebe s vlastním řádkováním (fotky výplatních pásek Vema) se může v řádcích posunout o jeden řádek.
- Měřeno na 60 vymyšlených dokumentech (`docs/PREVOD_MERENI.md`) a od 0.6.1 i na 7 Ondřejových skutečných (`docs/STAV.md` → 0.6.1, `tests/real_bench.py`).

## Okno „Převod – pracovní kopie“ (D-043, větev `vzhled-0.7`, čeká na schválení vzhledu)

Po převodu z okna (výchozí; v dialogu jde zvolit „bez okna“ = uložit rovnou jako 0.6.0) se otevře samostatné okno:
vlevo stránka originálu s rámečky bloků (odstavce šedě čárkovaně, tabulky modře, razítka fialově; vybraný blok silněji, klik
na rámeček přesune kurzor), vpravo upravitelný výsledek jako bílý list na tmavší šedé ploše s pruhem „PRACOVNÍ KOPIE – převod z …“.
Lišta: Uložit Word (Ctrl+S), Uložit Excel (Ctrl+E), Zpět/Znovu, písmo, velikost, tučně, zarovnání, řádek tabulky přidat
a smazat, Kopírovat tabulku (Ctrl+Shift+C, pro vložení do Excelu), Další ke kontrole (F3, žlutá místa), Je to správně
(Ctrl+Enter, zruší žlutou). Nic se neukládá samo: zavření s neuloženými úpravami se zeptá. Model přichází z procesu
`PDFboy-cli prevod --model` jako JSON, okno nenačítá OCR, Pillow, numpy ani OpenCV.

## Stavba

| Soubor | Co |
|---|---|
| `core/conv_model.py` | model (odstavec, tabulka, obrázek), čištění znaků, čtení čísel |
| `core/conv_layout.py` | slova → odstavce a tabulky v pořadí čtení, kontroly a přepočet |
| `core/conv_docx.py`, `core/conv_xlsx.py` | zápis .docx a .xlsx (zip + XML, bez knihoven) |
| `core/convert.py` | vstup (PDF, obrázek), text z PDF nebo OCR, razítka jako obrázky, `run()` |
| `ui/convert_ui.py` | příkaz v okně (proces `PDFboy-cli prevod --json --model`, průběh v pruhu, otevře okno pracovní kopie) |
| `ui/convert_win.py`, `ui/convert_doc.py` | okno pracovní kopie (originál s rámečky, úpravy, uložení); model ↔ QTextDocument |
| `ui/convert_review.py` | kontrola nejistých míst: pruh s výřezem, stavy a barvy, potvrzení, jiné čtení, přepsání |
| `core/conv_boy.py` | stránka přečtená OCR-boy → slova v rámci čtení → bloky převodu; čtení přes OCR-boy pro převod |
| `tests/test_convert_ui.py`, `tests/test_convert_review.py` | převod z hlavního okna opakovaně, přes OCR-boy, z obrázku; kontrola a značky ve Wordu a Excelu |
| `tests/test_convert.py`, `tests/conv_bench.py` | testy a měření na `tests/ocr_cases.py` (s `--libreoffice` i kontrola, že soubory otevře LibreOffice) |
