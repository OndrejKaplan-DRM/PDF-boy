# Stav verzí 0.11.0 až 0.17.0 (archiv)

Číst jen při dohledávání: čísla sestavení a popisy verzí, které už nahradily novější. Současný stav je v `docs/STAV.md`.

## Vydané verze

- **0.11.0** (`main` `350d198`, sestavení 51666095252, 2026-12-24 21:26 UTC, Releases → „prubezne“, zip 110 MB (115 764 893 B),
  sha256 `f0741efe315e4ba02b0b11bdac68e6c8f03e3f63980a793e4d684fd48c2782bf`): „Přečíst sken“ (D-065). 321 testů na Windows
  (647 s), start 695 ms první a 442 ms teplý, zkouška sestavené aplikace 17 kroků (snímky `08_sken_nabidka.png`,
  `09_precist_sken.png`; 07 už má vykreslené náhledy), složka 258 MB. Sada ve Windows: vydaný OCR-boy 0.7.0, 23 zkoušek (73 s).
- **0.14.0** (`b85652d`, běh 51711755768, 2026-12-25 02:54 UTC, zip 111 MB, sha256
  `a3c908255fdab4791402b4af433b31b1efd123d6474faaf03fdf50ce3c18b121`): 480 testů ve Windows (236 s ve čtyřech procesech),
  start 984 ms první, další 714 / 665 / 686 ms.
- **0.14.1** (`4760a5b`, běh 51713564927): oprava nálezů nezávislé zkoušky, níže.
- **0.14.2** (`9019ae1`, běh 51715084474): 534 testů ve Windows, start 737 ms první, další 476 až 496 ms, zip 111 MB.
- **0.14.3** (`e043352`, běh 51745826984, 2026-12-25 07:23 UTC, zip 111 MB (116 228 078 B), sha256
  `2067060bce1e04e7ad2eb186a557138c4cdc2f11b16b2f89d6c8b7a05f61ec4b`): 552 testů ve Windows (236 s), start 1021 ms první, další 662 až 672 ms.
- **0.14.4** (`a4319a7`, běh 51748872371, zip 111 MB, sha256 `4610651616b5fda35148fa0c081cdb1ae8ae50fe38d52355dbaceb33218c6d86`):
  571 testů ve Windows, start 873 ms první, další 537 až 554 ms.
- **0.14.5** (`ab28658`, běh 51753647784, 2026-12-25 08:23 UTC, zip 111 MB (116 286 081 B), sha256
  `6ae802f13470f935c9f8805521371233fb45f16d8456e361fc473f69bd4e7fb0`): 662 testů ve Windows (254 s), start 973 ms první, další
  645 až 649 ms. Čísla posledního sestavení jsou ve větvi `ci-results` („prubezne“ se přepisuje).
- **0.14.6** (`af085bd`, běh 51757227669, 2026-12-25 08:51 UTC, zip 111 MB, sha256
  `6d274dd8f555211ddca4cc56ec9cc6e386e3d2b823c3af6944fe8aa65d158aca`): začerněné pole formuláře (D-092), 674 testů ve Windows (256 s),
  start 1005 ms první, další 655 až 680 ms.
- **0.15.0** (`91d8326`, běh 51759537215, 2026-12-25 09:10 UTC, zip 111 MB (116 402 878 B), sha256
  `e3684cc11da135f9292f35786882bcb413a87a97d362dd8d4da13d0721f99bee`): dva dokumenty vedle sebe. 712 testů ve Windows (284 s), start 1008 ms
  první, další 656 až 689 ms, zkouška sestavené aplikace 20 kroků (snímek `11_vedle_sebe.png` prohlédnutý). Napoprvé (4bcb69b) spadl krok
  „vedle sebe“ této zkoušky: byl otevřený ještě jiný dokument z předchozích kroků; od té doby pouštím před pushem celý `--selftest`.
- **0.15.1** (`14e80e6`, běh 51760904625, 2026-12-25 09:18 UTC, zip 111 MB, sha256
  `37405d908da45e65a2a6cfb5d3e1f326f803dbe3f75647632826d99adf37cf84`): začernění nechá okolí pruhu, WebP. 746 testů ve Windows (205 s), start
  835 ms první, další 524 až 537 ms.
- **0.16.0** (`f7f84bc`, běh 51784639853, 2026-12-25 12:33 UTC, zip 111 MB (116 500 656 B), sha256
  `f62130ae6c8adb2946912fe783aa1901b945bf24b9f4493749df15fdc5aa0546`): odpovědi na komentáře se neztratí, tmavé čtení, půl obrazovky, stejná
  velikost stran. 829 testů ve Windows (300 s), start 1080 ms první, další 657 až 663 ms, zkouška sestavené aplikace 21 kroků (snímky
  `12_pul_obrazovky_*.png` prohlédnuté, hledání v nich ale nebylo otevřené: krok běžel bez dokumentu).
- **0.16.1** (`b0a0a6c`, běh 51792290038, 2026-12-25 13:34 UTC, zip 111 MB (116 536 545 B), sha256
  `a33f0ae438567d49bcd2b06f555cad9d31a0990b4fec01e24ab4a9cf2e844a05`): smazané strany nezůstanou v souboru skrytě, záložky nezmizí. 868 testů
  ve Windows (237 s), start 847 ms první, další 529 až 553 ms, zkouška sestavené aplikace 21 kroků.
- **0.16.2** (`a819343`, běh 51793351481, 2026-12-25 13:43 UTC, zip 111 MB (116 539 498 B), sha256
  `2375a779f189648f54d39c8eaeb10fc33ef9e54f7b6fe50bf874f604e27f9bef`): smazané komentáře a odkazy nezůstanou v souboru skrytě. 872 testů ve
  Windows (251 s), start 949 ms první, další 630 až 648 ms, zkouška sestavené aplikace 21 kroků.
- **0.17.0** (`cb1bce2`, běh 51802109267, 2026-12-25 14:58 UTC, zip 111 MB (116 760 147 B), sha256
  `a90bf62807a9b0ab5c59a14356830c7fb78caf5619849e5ac64664c234ccf1bc`): záložky, odkazy, přílohy, vyřízené komentáře, začerněný údaj jinde,
  stejná razítka zvlášť. 1 049 testů ve Windows (325 s), start 1448 ms první, další 760 až 931 ms (pomalejší stroj: testy trvaly o třetinu
  déle než u 0.16.2), zkouška sestavené aplikace 21 kroků. První pokus (`e8368a0`) se zastavil na výpadku serveru s jazykovými daty.

## Verze 0.15.0 – dva dokumenty vedle sebe (2026-12-25)

Pravá polovina okna je v `ui/beside/` (`pane.py` polovina a společný posun, `diffs.py` seznam a značky), porovnání slov v
`core/textdiff.py`. Hlavní okno o polovině ví jen přes `tell_beside(…)`; přání dlaždic jsou v `ui/render.py` pro každé zobrazení
zvlášť. **Meze:** porovnává se jen text (skeny je třeba napřed přečíst); záhlaví, které na jedné straně chybí, se pozná jen u
dokumentů se stejným počtem stran; text v tabulkách a sloupcích se porovnává v pořadí, v jakém ho má soubor zapsaný; přesun kratší
než deset znaků se ukáže jako dva rozdíly.

## Verze 0.14.6 – začerněné pole formuláře (2026-12-25)

Začerněné pole nebo psaný text zůstaly v souboru i s hodnotou, když na ně vedl odkaz odjinud než ze strany: strom značek (přístupné
PDF z Acrobatu), pořadí výpočtů, pole s více políčky pod sebou. Našlo a opravilo vlákno rešerše (D-092, `tests/test_redact_forms.py`).
**Soubory k novému začernění z originálu:** přístupné nebo počítané formuláře začerněné ve verzi do 0.14.5.

## Verze 0.14.5 – začernění až do posledního tahu, zaheslované dokumenty (2026-12-25)

Co se změnilo: `CHANGELOG.md`, proč takhle: D-089 až D-091. Nálezy a část kódu přišly z vláken rešerše (čáry, vrstvy, XFA, oříznuté
strany) a standardů (zaheslovaný dokument, poznámky na vedlejším řádku). Nový modul `core/paper.py` (umístění na stranu), testy
`test_redact_strokes.py`, `test_redact_leftovers.py`, `test_paper.py`, `test_second_round.py` a náhodná práce `test_random_work.py`
(`NAHODA=0:300` pro delší běh). Měřeno na 173 skutečných veřejných souborech, 435 začerněných stran: žádná se nepřevedla na obraz,
vedle pruhů vypadají všechny stejně jako dřív, uložit jde i 5 souborů, které 0.14.4 odmítla.

**Meze začernění:** přílohy, záložky, název a XMP souboru se nemění (dialog na přílohy upozorní); mezera ořezaná z písma pod pruhem zůstane
jako neviditelný kód, takže jde poznat, kde bylo mezi slovy; délku smazaného textu prozradí i poloha textu za pruhem (jako u Acrobatu).

## Verze 0.14.3 a 0.14.4 – začernění nálezů, samostatné kopie, tabulky ze skenů (2026-12-25)

Proč takhle: D-085 až D-088, co se změnilo: `CHANGELOG.md`. 0.14.3 opravila dva závažné nálezy vlákna rešerše („Začernit všechny
nálezy“ nechalo krajní písmeno, dva stejné formuláře se vyplnily do jednoho). 0.14.4: zdvojená strana už nesdílí obsah s původní,
slova tabulek ze skenů sedí v buňkách podle OCR-boy. Nový modul `core/assemble.py` (sestavení souboru, vyňaté z `core/vdoc.py`),
nové testy `tests/test_copies.py` a `tests/test_conv_boy.py`. Všech 23 zkoušek se skutečným OCR-boyem 0.9.1 prošlo v sandboxu.
Měření tabulek (veřejné skeny, jen souhrn): 782 řádků na 13 skenech, shoda s tabulkou OCR-boy 332 → 747. Není to shoda s pravdou:
co OCR-boy přečte nebo složí špatně, je špatně i ve Wordu.

**Soubory z dřívějších verzí, které stojí za kontrolu:** začerněné příkazem „Začernit všechny nálezy“ (0.14.0 až 0.14.2), dva
exempláře formuláře vyplněné přes tabulku polí (do 0.14.2), dokumenty se zdvojenou stranou, ve kterých se pak na jedné z kopií
něco měnilo (do 0.14.3), tabulky převedené ze skenů do Wordu nebo Excelu (do 0.14.3).

## Verze 0.14.1 a 0.14.2 – opravy ztrát dat a vlastní tlačítka (2026-12-25)

Proč takhle: D-079 až D-084, co se změnilo: `CHANGELOG.md`. Všechny závažné nálezy přišly z nezávislé zkoušky vlákna rešerše
na 50 skutečných souborech, ne z vlastních testů: pole formuláře se při vložení strany jinam tiše ztratila, začernění a oprava
textu posunuly cizí řádky (PDF z Ghostscriptu), tabulka formuláře zapsala i nedotčená pole a vymazané pole zůstalo vyplněné,
text rozepsaný v poli se bez kliknutí jinam neuložil (D-084).
Nové moduly: `core/catalog.py` (formulář a katalog při skládání souboru), `core/leading.py` (řádkování po smazání textu),
`ui/sign_ui.py` (paměť podpisů, kopie „napevno“), `ui/mybar.py` (vlastní tlačítka v levém pruhu).

**Soubory z dřívějších verzí, které stojí za kontrolu:** začerněné na otočené straně nebo s poznámkami a poli pod pruhem (do 0.12),
s vytaženými nebo jinam vloženými stranami formuláře (do 0.14.0), formuláře vyplněné přes tabulku polí (do 0.14.1).

## Verze 0.14.0 – úpravy přímo v PDF (2026-12-25, noční zadání Ondřeje)

Obsahuje i 0.13.0 (bezpečné ukládání, záchrana po pádu, začernění na otočených stranách), která samostatně nevyšla: test ve
Windows našel dočasný soubor zapomenutý po nepovedeném uložení. Co přibylo: `CHANGELOG.md`; proč takhle: D-068 až D-078.
Moduly: `core/edits.py` (vodoznak, čísla, ořez, razítka, tvary), `core/retype.py` a `core/faces.py` (oprava textu), `core/redact.py`
(začernění), `core/search.py` a `core/flow.py` (hledání, kopírování, pořadí čtení), `core/savecheck.py`, `core/source.py`,
`ui/edit_ui.py`, `ui/view_objects.py` (poznámky a pole myší), `ui/words.py` (slovník palety).
Zkoušky: 480 testů, hromadná zkouška na 180 skutečných veřejných PDF (0 chyb), oprava textu na 20 z 20 listin, únik po začernění 32 z 32.
Nezávisle zkoušelo vlákno rešerše (skripty a návrhy ve sdílené složce projektu `reserse/zkousky_pdfboy`).

**Známé meze 0.14.0:** oprava textu pracuje po řádcích (delší text může přejít přes linku tabulky a odstavec se znovu nezalomí);
text v obrázku skenu opravit nejde; certifikátem podepisovat neumí (záměr, Ondřej 2026-12-07); dva dokumenty vedle sebe a úprava
záložek chybí; na T460 nic z toho neběželo.

## Verze 0.12.0 – Průzkumník (D-067), 2026-12-24

Vydaná bez čekání na schválení snímků (Ondřej 2026-12-24 22:32: „rozhoduj ve všem za mě“). Testy `tests/test_explorer.py`,
krok zkoušky sestavené aplikace, snímek `16_pruzkumnik` z `ci-nahled`. Verdikt ke vzhledu dá Ondřej dodatečně.

## Verze 0.11.1 – učesání kódu (2026-12-24, D-066)

Chování programu se nemění. U1 až U8 z auditu: společný běh pracovního procesu `ui/job.py` (čtení i převod), `ui/ops.py`
rozdělené na `ops.py`, `ops_pages.py`, `ops_view.py`, stavba okna převodu v `ui/convert_build.py`, příkazová řádka jako tabulka
`cli.VERBS`, pomocníci testů v `tests/uihelp.py` a přípravky v `tests/conftest.py`, značka `slow` a meze testů v `pyproject.toml`,
`ruff check` před testy v CI, `BUILD.json` ve složce aplikace, zkrácený stav, TODO a lekce. Pád zkoušky okna v Linuxu při
ukončení (kód 139, i u 0.10.0) byla schránka naplněná z Pythonu; opraveno jen ve zkoušce, běžné aplikace se to netýkalo.
Záměrně nedělené: `conv_layout.page_blocks` 93 ř., `selftest.run` 91, `ocrboy_out._read` 90, `tests/shots.main` 134 (lineární
postup, dělení by nic nezpřehlednilo), `core/ocr*.py` (zmrazené), `tests/test_ui.py` a `tests/test_core.py`.
