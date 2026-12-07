# TODO

Seřazeno podle přínosu pro Ondřeje. Stav funkcí: `docs/FUNKCE.md`.

## Nejdřív ověřit na T460 (nejde z CI)

- [ ] Ostrost textu při měřítku Windows 125 % (CI běží při 100 %).
- [ ] Start na T460: cíl do 1 s teplý, do 2 s studený (CI: 0,6 s / 1,2 s na rychlejším stroji).
- [ ] Tisk na skutečné tiskárně (otestován jen tisk do PDF).
- [ ] Reakce antiviru na nepodepsaný PDFboy.exe.
- [ ] Nastavit jako prohlížeč F3 v Total Commanderu a vyzkoušet otevření druhého souboru do běžícího okna.

## Další funkce

- [x] OCR (use case 9) – hotovo ve verzi 0.2.0, viz `docs/OCR.md`.
- [ ] OCR, co zbývá: ověřit na Ondřejových skutečných skenech (příkaz „Vyzkoušet OCR“ a ruční kontrola několika zpráv); šikmá razítka na šedých
      a černobílých skenech; pořadí textu u fotek dvousloupcových stránek; ruční písmo se nečte vůbec (jen se nahlásí jako nepřečtená plocha);
      nabídka OCR při hledání ve složce, které přeskočilo skeny; oprava rozpoznaného slova přímo v okně výsledku.
- [ ] Word/Excel → PDF: příkaz v okně (jádro `tools.office_to_pdf` existuje, hledá LibreOffice).
- [ ] Kopírování stran mezi záložkami (Ctrl+C / Ctrl+V v organizéru).
- [ ] Vodoznak, číslování stran, záhlaví a zápatí, ořez stran.
- [ ] Tisk: brožura a víc stran na list vlastním kódem (teď to umí jen ovladač tiskárny).
- [ ] Vyplňování formuláře kliknutím přímo na pole ve stránce; přepínače (radio).
- [ ] Přiřazení k .pdf z aplikace (jen pro uživatele, vratně).
- [ ] Přesun a změna velikosti vložené poznámky myší.

## Dluhy

- [ ] Testy pro: okno porovnání, režimy barev, jednu instanci, EPUB/XPS.
- [ ] `ui/view.py` a `ui/mainwin.py` jsou těsně pod 600 řádky – při dalším růstu dělit.
- [ ] Podnět pro STANDARDS: katalog nemá typ „desktopová aplikace v Pythonu“ (viz `denik/podnety/pdf-boy.md`).
