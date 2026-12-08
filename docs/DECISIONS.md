# Rozhodnutí

Krátce a s důvodem. Podrobnosti a slepé uličky: `.std/journal.jsonl` (`std.py digest`).

| # | Datum | Rozhodnutí | Proč | Co jsme nevzali |
|---|---|---|---|---|
| D-001 | 2026-12-07 | Python 3.12 + Qt (PySide6-Essentials) + PyMuPDF, sestavení PyInstallerem do složky | jedna knihovna pokryje vykreslení i úpravy; Qt dá tisk, tažení, HiDPI a klasický vzhled; jde vyvíjet a testovat v Linuxu | Electron/Tauri + PDF.js (pomalejší, větší), C# + PDFium (nejde testovat v sandboxu) |
| D-002 | 2026-12-07 | PyMuPDF připnut na 1.28.2 | řada 2.x táhne onnxruntime, numpy a další stovky MB | 2.x s `--no-deps` |
| D-003 | 2026-12-07 | Virtuální dokument (`VDoc`): operace mění seznam odkazů na strany, zdroj ne | originál je svatý, krok zpět zadarmo, sloučení okamžité | úpravy přímo v dokumentu + žurnál MuPDF |
| D-004 | 2026-12-07 | Vykreslování v hlavním vlákně po dlaždicích 1024 px, jedna na průchod smyčkou | PyMuPDF neumí vlákna; okno zůstává živé i u A0 a 1GB skenu | vlákno (pád), pracovní proces (složité) |
| D-005 | 2026-12-07 | Souřadnice zobrazení v pixelech obrazovky, ne v logických bodech Qt | ostrý text při měřítku 125 % | spoléhat na škálování Qt |
| D-006 | 2026-12-07 | Soubory do 256 MB číst do paměti | soubor se nezamyká (jde přepsat i smazat jinde) a jde samočinně načíst znovu | vždy otevírat z disku |
| D-007 | 2026-12-07 | Po uložení se záložka přepne na uložený soubor a načte ho z disku | ověří se tím, že soubor jde otevřít; uživatel pokračuje v tom, co uložil | zůstat v původním dokumentu |
| D-008 | 2026-12-07 | Začernění se odstraní až v ukládané kopii a ověří se | nevratný krok nesmí proběhnout v paměti; obdélník přes text není začernění | okamžité použití |
| D-009 | 2026-12-07 | Podpisy jen ověřovat, vlastním kódem (asn1crypto + cryptography) | Ondřej podepisovat nechce; pyHanko táhne síťové knihovny | pyHanko v aplikaci |
| D-010 | 2026-12-07 | Licence repa AGPL-3.0 | PyMuPDF/MuPDF je AGPL a repo je veřejné | soukromé repo, PDFium |
| D-011 | 2026-12-07 | Ze sestavení vyhozeny knihovny TLS a softwarové OpenGL | aplikace nesmí na síť; −24 MB | nechat výchozí sadu Qt |
| D-012 | 2026-12-07 | Příkazy na jednom místě (`ui/menus.py`), nastavení ve schématu (`config.py`) | nabídky, zkratky, paleta a lišta kláves se nerozejdou | ruční stavba nabídek |
| D-013 | 2026-12-07 | Sestavení a zkouška na Windows v GitHub Actions; výsledky ve větvi `ci-results` | vývojová sešna běží v Linuxu a Windows nevidí | věřit testům z Linuxu |
| D-014 | 2026-12-07 | OCR: Tesseract vestavěný v MuPDF, přibalují se jen jazyková data (ces + eng, 8 MB) | žádný další program; na 100 případech čte stejně jako samostatný Tesseract; jiný jazyk = přikopírovat soubor | přibalit tesseract.exe (≈ 60 MB), spoléhat jen na OCR z Windows, cloud (aplikace nesmí na síť) |
| D-015 | 2026-12-07 | OCR běží v odděleném procesu (`PDFboy-cli ocr --json`), okno ho jen spouští a čte průběh | start aplikace se nezmění (rozpoznávání ani Pillow se do okna nenačítá – hlídá test), okno zůstává živé, zrušení = ukončení procesu | vlákno (PyMuPDF vlákna neumí), čtení v hlavním vlákně po kouscích |
| D-016 | 2026-12-07 | Semafor spolehlivosti z vlastních signálů: kontrolní čtení v jiném měřítku (nebo druhým motorem), podezřelý tvar slova, nepřečtená plocha | vestavěný motor jistotu slov nevydává a v pilotu jistota stránky s přesností skoro nesouvisela (r 0,16–0,46); meze nastaveny měřením na 100 případech | věřit jistotě motoru, slovník češtiny (velký, nepomůže u čísel) |
| D-017 | 2026-12-07 | Předúprava obrazu jen s Pillow (bez numpy a OpenCV) | +8 MB místo +80 MB; stačí na vyrovnání světla, sklon, otočení, čáry tabulek a barvu razítek | OpenCV, numpy |
| D-018 | 2026-12-07 | OCR se nikdy nespouští samo; nabídne se nemodálním pruhem, až když uživatel na skenu hledá, kopíruje nebo exportuje text | funkce nesmí zdržovat ani překvapovat; nabídka přichází ve chvíli, kdy vysvětluje, proč něco nejde | automaticky po otevření skenu, modální dotaz |
| D-019 | 2026-12-07 | Výstup OCR je vždy nový soubor: kopie s neviditelným textem nad nezměněným obrazem, značka „OCR (neověřeno)“ v klíčových slovech | originál je svatý; rozpoznaný text není ověřený a příjemce to má poznat | zapsat text do originálu, nahradit obraz vyčištěným |
| D-020 | 2026-12-08 | Text z písem se špatnou mapou znaků se opravuje podle statistiky znaků po písmech (`core/textfix.py`) | Ondřejův návod z PageMakeru 6.5 + Distilleru 4: bajty Windows-1250 vyložené jako MacRoman, kopírováním „MyËka“; stejně to dopadá v Acrobatu i v prohlížeči. Oprava je vratná jen v paměti, soubor se nemění; správně kódovaný text (čeština, němčina, francouzština, polština) se nemění – hlídá test | nechat být („je to chyba souboru“), OCR celé stránky (pomalé, s chybami) |
| D-021 | 2026-12-08 | Kroky „znovu“ se po nové úpravě nezahazují, odloží se jako jedna větev, ke které se jde vrátit | Ondřej: „abych se neztratil, když se vrátím 7 kroků a pak 4 vpřed“; běžný krok zpět by při první nové úpravě zbylé kroky tiše zahodil | plný strom historie (složité ovládání), potvrzovací dotaz před novou úpravou (zdržuje) |
| D-022 | 2026-12-08 | Výchozí zvýraznění je tah fixou (poznámka typu Ink, násobení barev, nepravidelnost odvozená z polohy) | Ondřej chce vzhled skutečného zvýrazňovače; odvození z polohy dává po kroku zpět a znovu stejný tah. Rovné zvýraznění PDF zůstává volbou (jiné prohlížeče ho umějí upravovat jako zvýraznění) | vlastní vzhled u poznámky Highlight (jiné prohlížeče ho přepíší) |
| D-023 | 2026-12-08 | Verze 0.3.0: moderní vzhled je výchozí, klasický (Total Commander / Windows XP) zůstává volbou v nastavení | Ondřej po zkoušce 0.1.0: „pojďme vizuál a UI více přizpůsobit moderním programům“; jeho volba (a) | klasický výchozí a moderní volbou (b), jen moderní (c) |
| D-024 | 2026-12-08 | Lišta F2–F10 dole je ve výchozím stavu skrytá; zkratky fungují dál a lištu jde zapnout | Ondřejova volba (b): méně harampádí, klávesnice zůstává | nechat zobrazenou (a), zrušit (c) |
| D-025 | 2026-12-08 | Levý pruh nástrojů má šest základních: výběr, komentář, fixa, text, obrázek/podpis, začernění | Ondřejova volba (a); ostatní nástroje do palety F10 a nabídek | navíc kreslení a tvary (b), navíc vyplnit a podepsat (c) – až po vzhledu |
| D-026 | 2026-12-08 | Pořadí 0.3.0: nejdřív vzhled, potom nové funkce | Ondřejova volba (a) | nejdřív funkce (b) |
