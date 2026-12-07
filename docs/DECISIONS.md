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
