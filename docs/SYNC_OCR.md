# Synchronizace s OCR-boy (repo OndrejKaplan-DRM/OCR)

OCR-boy („OCR na steroidech“) je samostatný nástroj stejného autora se společným základem (narovnání fotky z PDF-boy, stejný vzhled).
Ondřej (2026-12-08): „Základ máte společný, občas se sesynchronizujte, ať neobjevujete kolo.“ Tady je, co se kdy porovnalo, co se
převzalo a co by mohlo jít opačným směrem. Čísla jsou ze společného měřítka na Ondřejových skutečných dokumentech (soukromé,
`tests/real_bench.py`, pravda ve formátu `.grid`), nic z dokumentů tu není.

## 2026-12-08 noc – první srovnání (PDF-boy 0.6.0 → 0.6.1, OCR-boy 0.1.0)

Dokumenty (Ondřejův balík RoughScans, 7 PDF): 3 výplatní pásky naskenované mobilní aplikací (jedna rozmazaná, jedna s vrstvou
Paper Capture), 3 fotky výplatních pásek jiného systému (Vema), notářský zápis (str. 1, pomlčkové výplně). Pravda přepsaná ručně
z obrazu: 1 336 slov, 329 čísel, 242 dvojic popisek → hodnota (hodnota ve stejném řádku za popiskem; ve Wordu v řádku tabulky
nebo v odstavci, v Excelu ve stejném řádku listu a čísla jako čísla).

| Nástroj | Slova F1 | Čísla | Falešná čísla | Dvojice v textu | Ve Wordu | V Excelu | Čas (sandbox) |
|---|---|---|---|---|---|---|---|
| PDF-boy 0.6.0 | 83,5 % | 88,8 % | 36 | 66,1 % | 70,7 % | 29,8 % | 75 s |
| OCR-boy 0.1.0 | 93,8 % | 88,1 % | 21 | 80,6 % | 80,2 % | 65,3 % | ~120 s |
| skill ocr-skeny (bez zápisu) | 93,1 % | 92,0 % | 27 | 82,2 % | – | – | ~60 s |
| **PDF-boy 0.6.1** | **93,0 %** | **88,8 %** | **26** | **77,7 %** | **77,7 %** | **69,0 %** | **41 s** |

Notářský zápis str. 1 zvlášť: PDF-boy 0.6.0 70,1 %, OCR-boy 95,7 %, vrstva Paper Capture 77,5 %, PDF-boy 0.6.1 97,3 %.

### Co PDF-boy převzal z OCR-boy
- **Tabulky bez linek z řádků s krátkými úseky** (`layout.unruled_tables` → u nás `ocr_layout.form_tables`): řádek s ≥ 3 úseky
  (nebo 2 s číslem a širokou mezerou), ≥ 3 takové řádky za sebou, sloupce z pruhů bez slov. Doplněno: přesné okraje místo dílků,
  oddíly formuláře podle mezery (relativní: > max(0,8 výšky písma, 1,8 × medián mezer)) jako samostatné tabulky na jednom
  listu Excelu; řádky těsně u linkované tabulky se jako formulář neberou (`near_grids`), patří k ní (`faded_rows`, vybledlé linky).
- Nepřevzato: dva motory (PP-OCRv5 přes onnxruntime, tesserocr) – na skutečných dokumentech nečetly lépe (F1 93,8 proti 93,0 %),
  zip 186 MB proti 110 MB a ~3× pomalejší.

### Co by mohl převzít OCR-boy z PDF-boy (k jejich rozhodnutí)
- **Maska barevného inkoustu z barevnosti (max − min > 90), ne ze sytosti HSV** (`core/ocr_img.color_mask`). OCR-boy má
  `checks.color_mask` se sytostí > 70; u PDF-boy to na tmavém textu s nádechem ze skenovací aplikace dělalo falešná razítka
  (notářský zápis 12 „razítek“ přes text, slova 82 → 97 % po změně).
- **Vymazání pomlčkových výplní** před čtením (`core/ocr_clean.dash_runs`): řada ≥ 5 krátkých vodorovných čárek ve výšce středu
  písma. Notářské zápisy a smlouvy je mají na každém řádku.
- **Výška znaků bez čárek výplní** (`ocr_clean.char_height`): medián výšky tahů na zápisu vyšel 8 bodů místo 22, protože čárek
  bylo víc než písmen.
- **Měřítko na skutečných dokumentech** (`tests/real_bench.py` a formát `.grid`) – OCR-boy má v „Kde začít příště“ bod 2
  „Ondřejovy dokumenty jako měřítko“. Pravdu pro 7 dokumentů z 2026-12-08 má Ondřej (soubor `pravda_RoughScans.zip` z chatu).

### Co ještě chybí oběma
- Oddíly formuláře vedle sebe s vlastním řádkováním (rámečky Vema: „Tarif 15 700“ leží mezi dvěma řádky sousedního rámečku).
- Kontrolní čtení čísel jiným rozvržením (skill: psm 11 odhalil 26 z 27 chybných čísel); MuPDF rozvržení nastavit nedovolí.
- `tessdata_best`: u PDF-boy +2 až +9 bodů na páskách, 3× pomalejší (čeká na Ondřejovu volbu).
