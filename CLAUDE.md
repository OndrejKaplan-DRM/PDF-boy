# Pravidla pro každou sešnu

Krátké schválně. Podrobnosti v `docs/`.

## Na začátku

1. Přečti `docs/STAV.md` (kde jsme skončili), `TODO.md`, `.std/lessons.md` a Varování v `.std/digest.md`.
2. `pip install --break-system-packages -r requirements.txt -r requirements-dev.txt` (PyMuPDF **1.28.2**, ne 2.x).
3. `python3 <STANDARDS>/scripts/std.py session start "co dnes" --repo .`

## Kde co je

| Otázka | Soubor |
|---|---|
| Zadání doslova a Ondřejova upřesnění | `docs/ZADANI.md` |
| Co je hotové, co ne, co bylo ověřeno kde | `docs/STAV.md` |
| Seznam funkcí, operací a use casů | `docs/FUNKCE.md` |
| Proč je to takhle | `docs/DECISIONS.md`, `.std/journal.jsonl` |
| Kde je který modul | `docs/MAP.md` (generuje `std.py map`) |
| Příkazy, zkratky, nabídky | `src/pdfboy/ui/menus.py` (jediné místo) |
| Nastavení a jeho meze | `src/pdfboy/config.py` → `SCHEMA` (jediné místo) |

## Stavba

- `src/pdfboy/core/` – operace nad PDF, **bez Qt**. Vše tu jde testovat bez okna.
- `src/pdfboy/ui/` – okno (Qt). Dialogy v testech nahrazují `dialogs.ask_hook` a `dialogs.confirm_hook`.
- `VDoc` (`core/vdoc.py`) je seznam odkazů na strany zdrojů. Stránkové operace mění jen seznam; PDF vzniká v `build()`.

## Pravidla

- Originál je svatý: nic nezapisuj jinak než přes `safeio.atomic_write`; přepis jen po potvrzení a se zálohou.
- Po `doc.authenticate()` **nikdy nevolej `doc.needs_pass`** (MuPDF zahodí klíč, uložení s KEEP vyrobí nečitelný soubor).
- PyMuPDF neumí více vláken: vykreslování jen v hlavním vlákně, po dlaždicích (`ui/render.py`).
- Nový příkaz = jeden řádek v `menus.register` (+ případně v `MENUS`); nová nastavitelná hodnota = řádek v `SCHEMA`.
- Repo je veřejné: žádná skutečná PDF, jména ani cesty z Ondřejova počítače. Zkušební PDF vyrábí `tests/gen_pdfs.py`.
- Aplikace nesmí použít síť.
- Test okna nesmí otevřít skutečný modální dialog (visel by): hooky zruš až po zavření okna.
- Před commitem: `python -m pytest tests -q` a `std.py check . --ratchet`.
- Sestavení pro Windows a zkoušku tam dělá CI po pushi do `main`; výsledek čti z větve `ci-results`
  (`git fetch --depth=1 origin ci-results && git show FETCH_HEAD:out/stav.txt`).

## Standardy

Projekt je připojen ke [STANDARDS](https://github.com/OndrejKaplan-DRM/STANDARDS) (skill `sw-standardy`), etapa v `project.json`.
`std.py session start` / `session end`; na konci každé sešny zkopíruj `.std/journal.jsonl` do
`STANDARDS/denik/journal/pdf-boy.jsonl` (spojením, ne přepsáním), vygeneruj `denik/global.md`, commit a push.
Katalog je psaný pro webové aplikace v JS: s typem `tool` se z 50 standardů počítá 24, zbytek nástroj hlásí jako „netýká se“ (výjimky ve `.std/waivers.json` nejsou žádné). Co nástroj neměří, a přesto platí: schéma nastavení, registr příkazů, úklid záložky. Podněty ke katalogu: `STANDARDS/denik/podnety/pdf-boy.md`.

## Na konci

Aktualizuj `docs/STAV.md` a `TODO.md`, `std.py session end "shrnutí"`, deník do STANDARDS, commit, push.
