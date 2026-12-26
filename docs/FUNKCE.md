# Funkce, operace a use casy

Stav k 2026-12-12 (verze 0.8.0; tabulky níže vznikly pro 0.1.0 a doplňují se). ✔ hotovo a pokryto testem · ◐ hotovo, test jen částečný · ✘ není.
„Kde“ = příkaz v nabídce / zkratka. Všechny příkazy jsou i v paletě (F10).

## Use casy ze zadání

| # | Use case | Stav | Kde |
|---|---|---|---|
| 1 | Rychle číst, záložky dokumentů, proklikat složku | ✔ | Ctrl+O, Ctrl+Tab, Ctrl+PgUp/PgDn, panel Složka |
| 2 | Sestavit balík: sloučit, rozdělit, přeskládat, otočit, smazat, vytáhnout, vyměnit stranu za sken, vložit obrázek | ✔ | F4 organizér, F5, F6, F7, F8, R, Stránky → Vyměnit stranu |
| 3 | Zmenšit pod limit s cílovou velikostí a náhledem kvality | ✔ | Nástroje → Zmenšit velikost |
| 4 | Zkontrolovat a vyčistit metadata | ✔ | Alt+Enter, Nástroje → Metadata / Vymazat všechna metadata |
| 5 | Najít text v dokumentu i ve složce | ✔ | Ctrl+F, F3, Ctrl+Shift+F |
| 6 | Porovnat dvě verze (text + vizuálně) | ✔ | Nástroje → Porovnat s jiným PDF (vedle sebe, seznam rozdílů, Alt+↓/↑); Porovnat vzhled stran (◐ okno jen ručně) |
| 7 | Psací stroj, formulář, obrázek podpisu, zvýraznění, komentář | ✔ | T, kliknutí do pole na straně, I, H, N |
| 8 | Ověřit elektronický podpis | ✔ | Nástroje → Ověřit elektronické podpisy |
| 9 | OCR skenu (česky + anglicky): prohledávatelná kopie, text, tabulky do CSV, semafor spolehlivosti, místa ke kontrole | ✔ | tlačítko **Přečíst sken** (Ctrl+Shift+R; přečte, ukáže kontrolu, ukládá až pracovní kopie – D-065), `Nástroje → Čtení skenu: další možnosti → OCR s volbami…`, `PDFboy-cli ocr`; sken s rozbitou textovou vrstvou nebo s vrstvou z mobilní skenovací aplikace se pozná a nabídne „Rozpoznat znovu“ (kopie s novou vrstvou, D-039); fotka z mobilu se narovná (0.5.0, D-040); druhé čtení hlasuje a sporná slova a čísla rozhodne třetí čtení, slovo bez háčků dostane návrh s háčky (0.6.2, D-044); textová vrstva po řádcích (D-045); popis a meze `docs/OCR.md`, měření `docs/OCR_MERENI.md` |
| 10 | Začernit tak, aby to nešlo obnovit | ✔ | Nástroje → Začernění (i komentáře, pole a skryté kopie textu; ověřuje se po uložení, D-074) |
| 11 | PDF ↔ obrázky, PDF → text; Word/Excel → PDF přes LibreOffice | ◐ | Soubor → Exportovat; F5 vloží obrázky. Word/Excel: funkce v jádře je, příkaz v okně chybí |
| 12 | Tisk: rozsah, měřítko, oboustranně, víc stran na list | ◐ | Ctrl+P (rozsah a přizpůsobení ano; oboustranně a víc stran na list nechává na ovladači tiskárny) |

## Čtení

| Funkce | Stav |
|---|---|
| Souvislé rolování, dvě strany vedle sebe (Ctrl+3) | ✔ |
| Dva dokumenty vedle sebe (Ctrl+4 nebo pravé tlačítko na záložce), společný posun a zvětšení, prohození polovin, vyznačené rozdíly textu | ✔ (0.15.0, D-093; `tests/test_beside.py`, `tests/test_textdiff.py`) |
| Zoom: Ctrl+kolečko v místě kurzoru, +/−, 100 % (Ctrl+1), celá strana (Ctrl+0), šířka (Ctrl+2), 5–6400 % | ✔ |
| Ostré vykreslení při měřítku Windows 125 % (kreslí se v pixelech obrazovky) | ◐ – ověřeno jen při 100 % v CI, 125 % ověří až T460 |
| Výběr textu tažením, dvojklik = slovo, Ctrl+C, Ctrl+A | ✔ |
| Tažení mimo text posouvá stránku | ✔ |
| Ctrl+tažení = výřez oblasti do schránky jako obrázek | ✔ |
| Odkazy: skok v dokumentu, web po potvrzení, adresy napsané v textu; přidat, změnit, odebrat, udělat z adres v textu (Ctrl+K, Úpravy → Odkazy) | ✔ (0.17.0, D-106; `tests/test_links.py`) |
| Historie skoků Alt+← / Alt+→ | ✔ |
| Osnova (záložky) dokumentu, i u sloučených; přidat (Ctrl+B), přejmenovat, přesunout, smazat | ✔ (úpravy 0.17.0, D-104; `tests/test_outline_edit.py`, `test_outline_ui.py`) |
| Pamatuje stranu, zoom a rozložení každého souboru; obnoví poslední relaci | ✔ |
| Soubor do 256 MB se čte do paměti a na disku se nezamyká; po změně na disku se načte znovu | ✔ |
| Barvy čtení: běžné, sépie, tmavé (Ctrl+Shift+N; tmavě šedý papír, fotky a odstíny zůstanou) | ✔ (0.16.0, D-097; `tests/test_night.py`) |
| Okno na půl obrazovky (768 bodů): lišta schová popisky, hledání a příkazy zůstanou | ✔ (0.16.0, D-098; `tests/test_narrow.py`) |
| Formulář Adobe XFA („Please wait…“): vysvětlení a tlačítko do Adobe Readeru | ✔ (0.16.0, D-096; `tests/test_xfa.py`); vykreslit ho neumí |
| Otevře i XPS, EPUB, CBZ a obrázky JPG, PNG, TIFF, BMP, GIF a WebP, natočené rovně (převede na PDF v paměti) | ◐ – obrázky testovány (`tests/test_images.py`), ostatní ne |

## Průzkumník (0.12.0, D-067)

| Funkce | Stav |
|---|---|
| Strom složek, náhledy prvních stran PDF (volitelně i obrázků), počet stran a velikost, filtr, řazení, místa a oblíbené | ✔ (`tests/test_explorer.py`) |
| Otevřít dvojklikem, sloučit označené, přetáhnout soubory do otevřeného dokumentu, složka přetažená do okna | ✔ (skutečné tažení myší ◐) |

## Organizér a stránkové operace

| Operace | Stav |
|---|---|
| Přesun tažením (i víc stran), značka místa vložení | ✔ |
| Smazat (Del, F8), otočit (R, Shift+R, 180°), zdvojit, obrátit pořadí | ✔ |
| Vložit PDF a obrázky (F5 nebo přetažením z Průzkumníka), obrázek i na A4 | ✔ |
| Vyměnit stranu za stranu z jiného souboru | ✔ |
| Sjednotit velikost stran (A4, A3, A5, Letter, jako otevřená strana) bez ořezu, i s poznámkami, odkazy a poli; odkazy a záložky vedou dál na totéž místo | ✔ (0.16.0, D-099; cíle 0.21.0, D-135; `tests/test_resize_pages.py`, `test_goals.py`) |
| Vytáhnout strany (F7), i v přeházeném pořadí „3, 1“ | ✔ |
| Rozdělit (F6): po N, podle rozsahů, podle záložek | ✔ |
| Sloučit soubory do nového dokumentu; osnova se zachová a doplní jmény souborů | ✔ |
| Smazaná, vyměněná nebo nevytažená strana nezůstane v uloženém souboru ani skrytě (PDF se značkami z Wordu); soubor ze starší verze se vyčistí uložením | ✔ (0.16.1, D-107; `tests/test_dropped.py`) |
| Smazaný komentář, zvýraznění nebo odkaz nezůstane v uloženém souboru ani skrytě; s komentářem zmizí celé vlákno odpovědí, Zpět ho vrátí | ✔ (0.16.2, D-107; `tests/test_dropped.py`) |
| Záložky (osnova) po smazání, přesunu, výměně, zdvojení a vložení stran zůstanou celé, i s cílem na straně, barvou a písmem | ✔ (0.16.1, D-103; `tests/test_outline.py`) |
| Krok zpět a znovu pro všechny stránkové operace i poznámky (200 kroků); tlačítka na liště se seznamem kroků a údajem „krok 5 z 12“; nová úprava po kroku zpět kroky „znovu“ nezahodí, odloží je jako větev | ✔ |
| Strany mezi dokumenty přes schránku: Ctrl+C a Ctrl+X v organizéru nebo v náhledech stran, Ctrl+V za označenou nebo aktuální stranu (bez dokumentu vznikne nový); zdroj jde mezitím zavřít | ✔ (0.10.0, D-063; `tests/test_pages_clip.py`, krok zkoušky sestavené aplikace) |
| Strany mezi dokumenty tažením: nad pruhem záložek se záložka pod kurzorem přepne, puštěné strany se zkopírují (ve zdroji zůstanou) | ✔ (0.10.0, D-063) – v testech napodobenými událostmi; skutečné tažení myší ve Windows ještě nikdo nezkusil |
| Víc souborů přetažených do okna: Sloučit do jednoho (podle jména) / Otevřít každý zvlášť / Storno; „Příště se neptat“ | ✔ (0.10.0, D-062) |
| Poškozené PDF (přerušené kopírování, chybějící strana, špatný počet stran): otevře se, jde upravit i uložit, žlutý pruh řekne, kolik stran chybí; soubor na disku se nemění | ✔ `test_pagetree.py` (0.19.2, D-117) |

## Převod do Wordu a Excelu (0.6.0, D-041)

| Funkce | Stav |
|---|---|
| Sken, fotka (JPG, PNG…) nebo PDF → .docx: odstavce (ne řádky s Enterem), nadpisy, odrážky, tabulky s mřížkou, razítka jako obrázky | ✔ (`docs/PREVOD.md`) |
| Tabulky → .xlsx: list na tabulku, čísla jako čísla, data jako data, identifikátory (nuly na začátku, účty, RČ, PSČ) jako text | ✔ |
| Přepočet tabulek (a × b = c, řádek Celkem) a nejisté čtení žlutě ve Wordu i Excelu | ✔ |
| Kontroly: nesmyslná tabulka → text, víc než 8 tabulek na stránce → upozornění, vybledlá část tabulky se připojí | ✔ |
| Formulář bez linek (výplatní páska, výpis) jako tabulka popisek → hodnota, oddíly formuláře pod sebou na jednom listu Excelu | ✔ (0.6.1, D-042) |
| Notářské zápisy a smlouvy: pomlčkové výplně se před čtením smažou | ✔ (0.6.1) |
| Okno „pracovní kopie“ (originál s rámečky a upravitelný výsledek vedle sebe, písmo, zarovnání, řádky tabulek, kopie tabulky, F3 další ke kontrole, uložení do .docx a .xlsx) | ✔ (0.7.0, D-043) |
| Převod jde opakovat: víc pracovních kopií vedle sebe (samostatná okna), stejný dokument podruhé nabídne otevřenou kopii, zavření hlavního okna se zeptá na neuložené | ✔ (0.9.0, D-055) |
| Kontrola nejistých míst: výřez originálu, přečteno, jiné čtení, důvod; „Je to správně“ (Ctrl+Enter, zeleně), „Použít jiné čtení“ (Ctrl+J) a přepsání (modře), F3 / Shift+F3; počítadlo zbývajících | ✔ (0.9.0, D-056) |
| Značky stavu ve Wordu (zvýraznění žlutě / zeleně / modře a komentář s původním a jiným čtením) a v Excelu (výplň buňky) | ✔ (0.9.0, D-056) |
| Skeny a fotky v převodu čte OCR-boy, když je vedle (rychlý nebo důkladný profil), jinak nouzově vestavěné OCR | ✔ (0.9.0, D-057) |
| Z výsledku OCR rovnou „Zkontrolovat a převést do Wordu a Excelu…“ nad týmž čtením; u skenu a obrázku i tlačítko v žlutém pruhu | ✔ (0.9.0, D-058) |
| Obrázek (JPG, PNG, TIFF…) otevřený v okně: nabídka čtení hned po otevření, OCR i převod jako u skenu, kopie s textem je PDF vedle obrázku | ✔ (0.9.0, D-059) |
| Hotový .docx a .xlsx se hned otevře ve Wordu a Excelu (aplikací, která má v systému tyto přípony; lze vypnout); průběh hlásí stranu, krok a čas | ✔ (0.6.2, D-046) |
| ODT/ODS, sloučené buňky, tvary, ruční písmo | ✘ |

## Bezpečí dat

| Zásada | Jak je splněna | Stav |
|---|---|---|
| Originál se nepřepíše bez dotazu | Uložit (Ctrl+S) přepíše originál poprvé až po potvrzení a se zálohou, další uložení téhož souboru v relaci už bez ptaní; Uložit kopii Ctrl+Shift+S a F2 (od 0.4.0, D-037) | ✔ |
| Zavření s neuloženými změnami | dotaz Uložit / Neukládat / Zrušit na všech cestách (✕ záložky, Ctrl+W, zavření okna, Ctrl+Q; vše přes `close_tab` a `closeEvent` → `dialogs.save_changes`) | ✔ (test zavření záložky v `tests/test_reach.py`) |
| Záloha při přepisu | předchozí verze jako očíslovaná kopie `soubor (1).pdf`, `(2)`… vedle originálu (lze vypnout, D-046) | ✔ |
| Atomický zápis | dočasný soubor vedle cíle → přejmenování; nezdařený zápis originál nepoškodí | ✔ |
| Kontrola po uložení | uložený soubor se otevře a spočítají se strany | ✔ |
| Podepsané PDF | příznak „podepsáno“; před uložením úprav varování, že podpis přestane platit | ✔ |
| Začernění | značka → při uložení se obsah odstraní a ověří se, že pod značkou nezbyl text; barvy, čáry a rámečky vedle pruhu zůstanou (0.15.1); při uložení upozorní, kde všude údaj v dokumentu ještě je (0.17.0, D-102, D-114), i když není vidět: za ořezem, ve vypnuté vrstvě, ve skrytých hodnotách formuláře, v údajích podpisu (0.19.1, D-116). Označené místo je začerněné i v tisku, v obrázcích, v textu do souboru, ve vytažených stranách a v textu zkopírovaném do schránky (0.20.0, D-129), i když dokument ještě není uložený; značky z jiného programu ukáže a při uložení se na ně zeptá (0.19.2, D-119). Co pruh zakrývá, rozhoduje skutečný tvar písmen; zbytek řádku, sousední řádky, vrstvy obrázků ani velikost skenu se nezmění (0.21.0, D-139 až D-142) | ✔ |
| Zaheslované PDF | heslo se zachová i po úpravách; odstranit ho jde jen výslovně | ✔ |
| Žádná síť | aplikace nemá síťový kód; ze sestavení jsou vyhozeny knihovny TLS | ✔ (kód), ◐ (měření provozu na Windows neproběhlo) |

## Ostatní

| Funkce | Stav |
|---|---|
| Přílohy uvnitř PDF (ISDOC u faktur, portfolio): otevřít, uložit, přidat, odebrat; připnutou na stranu otevře dvojklik | ✔ (0.17.0, D-105; `tests/test_attach.py`) |
| Info okno: soubor, dokument, metadata, zabezpečení, podpisy, písma, obrázky a DPI, JavaScript, přílohy, co zabírá místo | ✔ |
| Heslo AES-256 a oprávnění; odstranění hesla a omezení | ✔ |
| Poznámky: zvýraznění (4 barvy), podtržení, přeškrtnutí, psací stroj, komentář, obrázek; panel se seznamem a mazáním | ✔ |
| Poznámky a razítka myší na straně: posunout, zvětšit (podpis, razítko a kresba drží poměr stran, Shift = volně), Delete smaže | ✔ (0.14.0, poměr 0.16.0) |
| Poznámka, podpis, razítko, kresba nebo značka začernění přes schránku (Ctrl+C, Ctrl+X, Ctrl+V): na jinou stranu, do jiného dokumentu i okna, v organizéru na všechny označené strany jedním krokem | ✔ (0.20.0, D-128; `tests/test_note_clip.py`; zvýraznění textu ne, patří k textu pod sebou) |
| Formulář: vyplnění kliknutím přímo na straně (Tab na další pole), nebo tabulka polí; přepínače jako jedna otázka s popisky ze strany; krok zpět | ✔ (0.14.0; návrhář formulářů ne) |
| Opravit text na straně (klávesa E, pravé tlačítko): celý odstavec se zalomí znovu, nebo jen řádek; písmem dokumentu, nedotčená slova beze změny, odkazy a zvýraznění jdou se slovy | ✔ (0.14.0, D-073; celý odstavec 0.21.0, D-121, D-131 až D-138; `tests/test_reflow.py`, `test_atop.py`, `test_faces.py`; text ve skenu ne, a když se nové znění nevejde, oprava se odmítne) |
| Razítka (schváleno, zaplaceno, kopie, vlastní, s datem), kreslení (pero, čára, šipka, obdélník, elipsa) | ✔ (0.14.0) |
| Vodoznak, čísla stran, záhlaví a pata, ořez a zrušení ořezu | ✔ (0.14.0) |
| Hledání bez háčků a čárek, přes konec řádku, proložený text, částky s mezerami; kopírování po odstavcích, Ctrl+Shift+C po řádcích | ✔ (0.14.0, D-075) |
| Začernit všechny nálezy hledání | ✔ (0.14.0) |
| Podpis a razítko z obrázku: poslední obrázky po ruce (I), bílý papír průhledný; uložit kopii s podpisem, poznámkami a poli napevno | ✔ (0.14.1, D-080) |
| Vlastní tlačítka: připnout kterýkoli příkaz do levého pruhu, přesunout, odebrat; výchozí tlačítka po jednom skrýt a vrátit (pravé tlačítko na liště) | ✔ (0.14.2, D-082; skrytí 0.18.0, D-111) |
| Pole formuláře a vzhled podpisů přežijí vytažení, schránku a sloučení | ✔ (0.14.1, D-079) |
| Záchrana neuložené práce po pádu programu nebo počítače | ✔ (0.13.0, D-071) |
| Průzkumník: strom složek a náhledy PDF | ✔ (0.12.0, D-067) |
| Tisk a náhled tisku; samočinné otočení na šířku; strop rozlišení pro obří formáty; pamatuje si tiskárnu, papír a oboustranný tisk (0.14.1) | ◐ – cesta testována tiskem do PDF, skutečná tiskárna ne |
| Paleta příkazů (F10), přemapování zkratek, lišta funkčních kláves, klasický vzhled | ✔ |
| Moderní vzhled (výchozí od 0.3.0, od 0.4.0 o 30 % k PicsVieweru a Total Commanderu): řádek nabídek Soubor, Úpravy… vždy dostupný (☰ jen když ho uživatel schová), horní lišta s popisky (Otevřít, Uložit, Tisk, Zpět, Znovu, Export ▾, Strany, OCR), lišta F2–F10 vidět, pole „Co chceš udělat?“ | ✔ – na Windows ověřeno snímky z CI, Ondřej schválil 2026-12-08 |
| Levý pruh nástrojů: výběr, komentář, fixa (tažením, klávesa H), text, obrázek nebo podpis, začernění; „Všechny nástroje“ podle úkolu | ✔ |
| Pravý pruh panelů: strany, osnova, komentáře, nálezy, složka (klik otevře, druhý klik zavře; F9) | ✔ |
| Úvodní list se seznamem naposledy otevřených; převod starého nastavení na nový vzhled (jednou) | ✔ |
| Lišta hledání a žlutý pruh s nabídkou „Přečíst sken“ nahoře pod horní lištou (moderní vzhled; klasický je má dole) | ✔ |
| Text z PDF se špatnou mapou znaků (kopírováním „MyËka“ místo „Myčka“) se opraví pro kopírování, hledání i export | ✔ (`core/textfix.py`; Acrobat ani prohlížeč to neumí) |
| Pravé tlačítko podle situace, s ikonami (od 0.4.0, 17 voleb): s označeným textem kopírovat, zvýraznit (4 barvy), podtrhnout, přeškrtnout, komentář, začernit, hledat; jinak komentář, psaní na stránku, obrázek, strana, zobrazení, uložit, tisk | ✔ |
| Zvýraznění jako tah fixou (nepravidelné, proměnlivě syté); rovné zvýraznění volbou v nastavení | ✔ |
| Mazání ze seznamu naposledy otevřených (jeden soubor i celý seznam) | ✔ |
| Stavový řádek: „start X s · otevření Y s“ trvale vpravo dole, počet komentářů (klik otevře seznam); O aplikaci s mediánem a nejdelším startem | ✔ |
| Dokument ve vlastním okně: vytáhnout záložku myší (i na druhý monitor), vrátit, Ctrl+N nové okno; neuložené úpravy a kroky zpět přejdou s ním, okna se po spuštění vrátí | ✔ (0.19.0, D-113; `tests/test_windows.py`) |
| Jedna instance: další soubor = nová záložka v naposled použitém okně (pro F3 v Total Commanderu) | ✔ (`tests/test_windows.py`) |
| Příkazová řádka `PDFboy-cli.exe`: info, sloucit, rozdelit, vytahnout, otocit, zmensit, obrazky, text, bez-metadat | ✔ |
| Přiřazení k příponě .pdf z aplikace | ✘ (ručně: Otevřít v programu → PDFboy.exe) |
| Brožura, víc stran na list, kontrola shody PDF/A | ✘ (PDF/A se jen čte z metadat) |

## Mimo rozsah (schválně)

Plná úprava textu s přetékáním odstavců, PDF → Word se zachováním vzhledu, návrhář formulářů, podepisování certifikátem.

## Přečíst sken (0.11.0, vydáno 2026-12-24)

| Funkce | Stav | Kde |
|---|---|---|
| Jedno tlačítko „Přečíst sken“: čte hned (bez dialogu), po dočtení otevře pracovní kopii s kontrolou; samo se neuloží nic | ✔ `tests/test_read_ui.py` (třikrát po sobě, zrušení, už otevřená kopie), krok zkoušky sestavené aplikace | lišta, žlutý pruh, Ctrl+Shift+R |
| Uložit PDF s textem z pracovní kopie (kopie z téhož čtení); po úpravách v kontrole upozorní, že opravy v PDF zatím nejsou | ✔ | okno „Převod – pracovní kopie“, Ctrl+Shift+S |
| Jen tato strana; důkladné čtení (asi 1,7× déle); OCR s volbami (kopie PDF, text, tabulky CSV rovnou do souborů) | ✔ | šipka u tlačítka, Nástroje → Čtení skenu: další možnosti |
| Bez OCR-boy čte vestavěné OCR (pracovní kopie bez kopie PDF); dokument s textem dostane nabídku převodu do Wordu a Excelu | ✔ | – |
| Odhad zbývajícího času ve žlutém pruhu („zbývá asi 3 min“), u čtení i převodu | ✔ | – |
| Celou cestou se skutečným OCR-boy: okno → pracovní proces → OCR-boy 0.7.0 → pracovní kopie → PDF s textem | ✔ `tests/test_ocrboy_real.py` (místně; ve Windows až po sloučení do `main`) | – |

## Sada Boy a běžné úkoly (0.8.0, dva úkoly navíc v 0.10.0)

| Funkce | Stav | Kde |
|---|---|---|
| OCR čte OCR-boy ze společné složky (rychlý profil, důkladný volbou); bez něj nouzově vestavěné OCR; výsledek říká, kdo četl | ✔ `tests/test_ocrboy*.py`; skutečný OCR-boy `test_ocrboy_real.py` | Ctrl+Shift+R |
| Zrušení OCR ukončí i OCR-boy a v dočasné složce nic nezůstane; kopie z OCR si drží heslo a omezení | ✔ `test_ocrboy_ui.py`, `test_ocrboy.py` | Zrušit, zavření okna |
| Otevřít dokument v jiném nástroji sady (OCR-boy, PicsViewer); strana jako obrázek do Paint-Boy | ✔ `test_suite_ui.py` | Soubor → Otevřít v… |
| Sloučení souborů z příkazové řádky a z jiného nástroje i přes běžící okno | ✔ `test_suite_ui.py` | `PDFboy.exe --sloucit [--seradit] soubory…` |
| Co PDF-boy vedle sebe vidí; vlastní popis pro ostatní nástroje | ✔ `test_suite.py` | `PDFboy-cli sada`, `PDFboy-cli nastroj`, `nastroj.json` |
| Zástupci v nabídce Průzkumníka „Odeslat do“: přidat, opravit po přesunu, odebrat | ✔ `test_sendto.py` (skutečné .lnk jen ve Windows CI) | Úpravy → Zástupci v „Odeslat do“…, tlačítko v Nastavení |

Rozpočet kroků (D-053, `tests/test_steps.py`, oba vzhledy; krok = příkaz klávesou nebo tlačítkem, okno, gesto):

| Úkol | Kroky | Jak |
|---|---|---|
| Sloučit soubory | 2 (z Průzkumníka 1) | Ctrl+M, výběr souborů; nebo Odeslat do → PDF-boy – sloučit |
| Vyměnit stranu | 2–3 | Shift+F5, výběr souboru, u vícestránkového ještě číslo strany |
| Vložit soubor | 2–3 | F5, výběr souboru, u obrázku ještě velikost stránky |
| Otočit | 1 | R |
| Smazat stranu | 1 | F8 (vrací Ctrl+Z) |
| Vytáhnout strany | 2 | F7, potvrzení rozsahu a jména |
| Přeskládat | 2 | F4, přetažení strany |
| Sken do Wordu | 3 | Přečíst sken (Ctrl+Shift+R), po dočtení Uložit Word, jméno souboru |
| Sloučit soubory přetažením | 2 (s „Příště se neptat“ 1) | přetáhnout soubory do okna, Sloučit do jednoho |
| Strany do jiného dokumentu | 3 tažením; schránkou 5 (z organizéru 4) | F4, označit strany, přetáhnout přes záložku do dokumentu; nebo Ctrl+C, klik na záložku, Ctrl+V |
| Uložit | 1–2 | Ctrl+S (poprvé s dotazem a zálohou); F2 a jméno kopie |
