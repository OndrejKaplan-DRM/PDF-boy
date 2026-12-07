# Lekce projektu PDF-boy

Max 40 řádků. Formát: `- [rozsah] pravidlo. (důkaz, datum)`.

- [PyMuPDF, zaheslovaná PDF] Po `doc.authenticate()` nevolat `doc.needs_pass`: MuPDF při něm zkusí prázdné heslo, zahodí klíč a uložení s `PDF_ENCRYPT_KEEP` vyrobí nečitelný soubor; šifrování zjišťovat z `doc.is_encrypted` a `doc.metadata["encryption"]`. (9 izolovaných pokusů, `tests/test_core.py::test_passwords`, 2026-12-07)
- [PyMuPDF, velikost sestavení] Řada 2.x má tvrdé závislosti onnxruntime, numpy, networkx, pandas (stovky MB); pro čtečku a úpravy připnout 1.28.x, která nemá žádné. (`pip show pymupdf` 2.2 vs. METADATA 1.28.2, 2026-12-07)
- [testy okna Qt bez obrazovky] Skutečný modální dialog (`QMessageBox.exec`) v testu visí navždy; náhrady dialogů rušit až po zavření okna a pouštět testy s `faulthandler_timeout`. (test visel 10 minut, 2026-12-07)
- [testy úklidu v Qt] Bez běžící smyčky událostí se neprovedou odložená smazání (`deleteLater`); test cyklu musí volat `sendPostedEvents(None, DeferredDelete)`, jinak hlásí falešný únik. (30 „přeživších“ záložek → 0, `tests/test_cycle.py`, 2026-12-07)
- [desktopové aplikace vyvíjené v linuxovém sandboxu] Sestavení a zkoušku na Windows dělat v GitHub Actions a výsledky (protokoly, snímky okna, časy startu) posílat do větve `ci-results`; hned první běh našel chybu, kterou Linux nevidí (výstup CLI v cp1252). (běhy 47723630284 a 47724481904, 2026-12-07)
- [PyInstaller] Sestavení bere vše, co je v prostředí nainstalované a knihovna to volitelně importuje (pandas, scipy přes PyMuPDF: 409 MB místo 239 MB); nežádoucí balíky vyjmenovat v `excludes` a stavět v čistém prostředí. (místní sestavení před a po, 2026-12-07)
