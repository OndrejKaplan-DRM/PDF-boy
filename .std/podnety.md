# Podněty ke STANDARDS z PDF-boy (k přenesení)

Patří do `STANDARDS/denik/podnety/pdf-boy.md` (spojením). Sešny 2026-12-08 večer nesměly připojit STANDARDS s právem push,
proto jsou tady; příští sešna s povolením je přenese a tento soubor smaže.

1. **I5 Integrita distribuce – falešně nesplněno.** Kontrola hledá `SHA256SUMS`, `*.sha256` nebo `BUILD.json` jen mezi soubory repa.
   PDF-boy otisky počítá v CI (`.github/workflows/build.yml` zapíše `out/SHA256SUMS` do větve `ci-results`, sha256 zipu je i v
   `docs/STAV.md`). Návrh: uznat i workflow, které otisky vyrábí (grep `sha256|Get-FileHash|SHA256SUMS` v `.github/workflows/`).
2. **Chybějící testovací závislost odhalí až CI.** 0.6.0: testy importovaly `docx` a `openpyxl`, v sandboxu byly, v `requirements-dev.txt`
   ne → sestavení 48151692632 spadlo. Návrh pro Python projekty (typ `tool`): kontrola „importy v `tests/` ⊆ requirements*.txt +
   standardní knihovna + vlastní balík“ (G1 nebo nový standard), levná a bez falešných poplachů.
3. **Rozpočet velikosti sestavení pro desktop.** A3 měří repo; sestavení aplikace (PyInstaller) rozpočet nemá. 0.5.0 přidala OpenCV
   a numpy: složka 146 → 257 MB, zip 71 → 115 MB, a nic nevarovalo. Návrh: `project.json` → `budgets.dist_mb` a kontrola z
   `dist/BUILD.json` nebo z výstupu CI (PDF-boy píše `out/velikost.txt`).
4. **Pravidlo „deníky do STANDARDS na konci každé sešny“ v sandboxu nejde vždy splnit:** automatické schvalování 2026-12-08 dvakrát
   odmítlo `add_repo` STANDARDS s push (i mazání větví). Návrh do SKILL.md: náhradní postup – deník zůstává v projektu, položka
   v `TODO.md`, podněty v `.std/podnety.md`, přenese další sešna.
