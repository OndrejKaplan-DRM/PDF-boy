# OCR: měření na zkušebních případech

Případů: 120. Motory: tess. Kontrolní čtení: ano. Doba celého měření: 333 s. Medián doby na stranu: 2,8 s.

Soubor generuje `python tests/ocr_bench.py --out docs/OCR_MERENI.md`; ručně se neupravuje. Výklad je v `docs/OCR.md`.

## Souhrn

| Vše | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| všech případů | 120 | 97,6 | 67,5 | 98,9 | 12 | 14 | 3648 | 91,4 | 82,4 | 37/79/4 | 3,1 |

| Poškození | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| čistý sken 300 DPI | 10 | 99,6 | 98,5 | 100,0 | 0 | 0 | 304 | 98,5 | 100,0 | 3/7/0 | 2,8 |
| 150 DPI, JPEG | 10 | 99,3 | 98,2 | 99,5 | 0 | 0 | 304 | 94,6 | 100,0 | 4/6/0 | 2,3 |
| 100 DPI šedě | 10 | 94,9 | 67,5 | 96,9 | 0 | 4 | 304 | 96,0 | 0,0 | 4/5/1 | 2,2 |
| sklon 3° a šum | 10 | 99,4 | 98,3 | 99,2 | 0 | 1 | 304 | 95,8 | 100,0 | 3/7/0 | 2,9 |
| sklon 11° | 10 | 99,6 | 99,0 | 99,4 | 0 | 0 | 304 | 90,8 | 100,0 | 4/6/0 | 3,1 |
| na boku (90°) | 10 | 99,7 | 99,3 | 100,0 | 0 | 0 | 304 | 96,7 | 100,0 | 4/6/0 | 4,6 |
| foto mobilem | 10 | 97,0 | 82,9 | 99,6 | 0 | 0 | 304 | 93,8 | 100,0 | 4/6/0 | 2,5 |
| kopie kopie (černobílá) | 10 | 97,2 | 94,0 | 96,4 | 11 | 0 | 304 | 79,4 | 0,0 | 3/6/1 | 2,4 |
| vybledlé na zažloutlém papíře | 10 | 97,1 | 75,7 | 99,4 | 0 | 1 | 304 | 90,4 | 89,3 | 4/6/0 | 2,5 |
| vzhůru nohama | 10 | 99,8 | 99,4 | 99,8 | 0 | 0 | 304 | 95,1 | 100,0 | 4/6/0 | 6,5 |
| foto na stole přes okraj | 10 | 93,6 | 80,1 | 98,6 | 0 | 4 | 304 | 84,8 | 100,0 | 0/9/1 | 2,9 |
| foto vložené na šířku (Acrobat) | 10 | 93,8 | 74,4 | 97,9 | 1 | 4 | 304 | 80,8 | 100,0 | 0/9/1 | 3,1 |

| Druh dokumentu | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| zpráva s tabulkou a razítkem | 24 | 98,9 | 94,9 | 98,6 | 0 | 2 | 864 | 91,7 | 81,5 | 0/24/0 | 3,4 |
| laboratorní list (velká tabulka) | 24 | 96,5 | 75,7 | 97,4 | 10 | 8 | 1200 | 82,8 | – | 0/23/1 | 3,2 |
| vyúčtování (tabulka bez linek) | 24 | 99,2 | 82,9 | 100,0 | 0 | 0 | 960 | 98,2 | – | 19/5/0 | 2,8 |
| leták ve dvou sloupcích | 24 | 97,9 | 88,3 | 100,0 | 0 | 0 | 216 | – | – | 18/6/0 | 3,5 |
| potvrzení (pole, razítko, podpis) | 24 | 95,4 | 67,5 | 98,5 | 2 | 4 | 408 | 92,9 | 83,3 | 0/21/3 | 2,7 |

| Písmo | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| patkové | 60 | 97,1 | 67,5 | 99,1 | 1 | 8 | 1824 | 92,7 | 83,3 | 18/42/0 | 3,3 |
| bezpatkové | 60 | 98,0 | 74,4 | 98,7 | 11 | 6 | 1824 | 90,1 | 81,5 | 19/37/4 | 3,0 |

| Semafor | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % (průměr) | Čísla správně % (nejhorší) | Tiché chyby čísel | Vynechaná čísla | Čísel celkem |
|---|---|---|---|---|---|---|---|---|
| zelená | 37 | 99,2 | 82,9 | 100,0 | 100,0 | 0 | 0 | 922 |
| žlutá | 79 | 97,4 | 67,5 | 98,8 | 76,5 | 3 | 14 | 2625 |
| červená | 4 | 87,3 | 74,4 | 91,0 | 70,0 | 9 | 0 | 101 |

Chybných slov celkem 368, z toho označených 235 (63,9 %). Chybných čísel 47, z toho označených 35 (74,5 %), tichých 12. Slov přečteno 14004, označeno ke kontrole 544 (3,9 %); z toho čísel 141 (čísel v dokumentech je 3648).

## Všechny případy

| # | Případ | Znaky % | Slova % | Čísla % | Tiché | Vynech. | Tab. řádky % | Razítko % | Ke kontrole (slov) | Semafor | Úhel | s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | zpráva s tabulkou a razítkem / patkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 3,2 |
| 2 | zpráva s tabulkou a razítkem / patkové / 150 DPI, JPEG | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 0,0 | 2,8 |
| 3 | zpráva s tabulkou a razítkem / patkové / 100 DPI šedě | 96,2 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 6 z 143 | žlutá | 0,0 | 2,5 |
| 4 | zpráva s tabulkou a razítkem / patkové / sklon 3° a šum | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | -3,0 | 3,1 |
| 5 | zpráva s tabulkou a razítkem / patkové / sklon 11° | 99,5 | 97,8 | 97,2 | 0 | 0 | 77,8 | 100,0 | 2 z 138 | žlutá | 11,0 | 3,2 |
| 6 | zpráva s tabulkou a razítkem / patkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 138 | žlutá | 268,6 | 4,5 |
| 7 | zpráva s tabulkou a razítkem / patkové / foto mobilem | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 138 | žlutá | 0,0 | 2,8 |
| 8 | zpráva s tabulkou a razítkem / patkové / kopie kopie (černobílá) | 96,2 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 4 z 142 | žlutá | 0,0 | 2,7 |
| 9 | zpráva s tabulkou a razítkem / patkové / vybledlé na zažloutlém papíře | 99,6 | 98,6 | 100,0 | 0 | 0 | 88,9 | 100,0 | 1 z 138 | žlutá | 0,0 | 2,9 |
| 10 | zpráva s tabulkou a razítkem / patkové / vzhůru nohama | 99,4 | 98,6 | 100,0 | 0 | 0 | 66,7 | 100,0 | 1 z 138 | žlutá | 182,0 | 7,0 |
| 11 | zpráva s tabulkou a razítkem / patkové / foto na stole přes okraj | 99,4 | 97,8 | 97,2 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | 0,0 | 3,2 |
| 12 | zpráva s tabulkou a razítkem / patkové / foto vložené na šířku (Acrobat) | 98,5 | 94,2 | 97,2 | 0 | 0 | 77,8 | 100,0 | 4 z 138 | žlutá | 0,8 | 3,6 |
| 13 | zpráva s tabulkou a razítkem / bezpatkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 3,2 |
| 14 | zpráva s tabulkou a razítkem / bezpatkové / 150 DPI, JPEG | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 4 z 138 | žlutá | 0,0 | 2,7 |
| 15 | zpráva s tabulkou a razítkem / bezpatkové / 100 DPI šedě | 97,4 | 98,6 | 100,0 | 0 | 0 | 100,0 | 0,0 | 8 z 140 | žlutá | 0,0 | 2,5 |
| 16 | zpráva s tabulkou a razítkem / bezpatkové / sklon 3° a šum | 99,3 | 97,8 | 97,2 | 0 | 1 | 88,9 | 100,0 | 4 z 138 | žlutá | -3,0 | 3,1 |
| 17 | zpráva s tabulkou a razítkem / bezpatkové / sklon 11° | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 2 z 138 | žlutá | 11,0 | 3,4 |
| 18 | zpráva s tabulkou a razítkem / bezpatkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 268,6 | 4,5 |
| 19 | zpráva s tabulkou a razítkem / bezpatkové / foto mobilem | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 2,9 |
| 20 | zpráva s tabulkou a razítkem / bezpatkové / kopie kopie (černobílá) | 94,9 | 97,1 | 94,4 | 0 | 0 | 77,8 | 0,0 | 10 z 143 | žlutá | 0,0 | 2,8 |
| 21 | zpráva s tabulkou a razítkem / bezpatkové / vybledlé na zažloutlém papíře | 99,3 | 97,8 | 94,4 | 0 | 1 | 77,8 | 57,1 | 3 z 138 | žlutá | 0,0 | 3,1 |
| 22 | zpráva s tabulkou a razítkem / bezpatkové / vzhůru nohama | 99,6 | 98,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 182,0 | 7,2 |
| 23 | zpráva s tabulkou a razítkem / bezpatkové / foto na stole přes okraj | 99,1 | 97,8 | 97,2 | 0 | 0 | 88,9 | 100,0 | 5 z 138 | žlutá | 0,0 | 2,8 |
| 24 | zpráva s tabulkou a razítkem / bezpatkové / foto vložené na šířku (Acrobat) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 4 z 138 | žlutá | 0,0 | 2,8 |
| 25 | laboratorní list (velká tabulka) / patkové / čistý sken 300 DPI | 99,2 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 2,9 |
| 26 | laboratorní list (velká tabulka) / patkové / 150 DPI, JPEG | 99,1 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 2,4 |
| 27 | laboratorní list (velká tabulka) / patkové / 100 DPI šedě | 99,5 | 97,7 | 100,0 | 0 | 0 | 100,0 | – | 7 z 128 | žlutá | 0,0 | 2,3 |
| 28 | laboratorní list (velká tabulka) / patkové / sklon 3° a šum | 99,1 | 96,1 | 98,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | -3,0 | 3,1 |
| 29 | laboratorní list (velká tabulka) / patkové / sklon 11° | 99,0 | 95,3 | 100,0 | 0 | 0 | 94,1 | – | 8 z 128 | žlutá | 11,0 | 3,1 |
| 30 | laboratorní list (velká tabulka) / patkové / na boku (90°) | 99,4 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 5 z 128 | žlutá | 268,6 | 4,3 |
| 31 | laboratorní list (velká tabulka) / patkové / foto mobilem | 99,3 | 96,1 | 100,0 | 0 | 0 | 100,0 | – | 8 z 128 | žlutá | 0,0 | 2,7 |
| 32 | laboratorní list (velká tabulka) / patkové / kopie kopie (černobílá) | 99,0 | 93,8 | 100,0 | 0 | 0 | 82,4 | – | 12 z 128 | žlutá | 0,0 | 2,6 |
| 33 | laboratorní list (velká tabulka) / patkové / vybledlé na zažloutlém papíře | 75,7 | 85,3 | 100,0 | 0 | 0 | 82,4 | – | 7 z 128 | žlutá | 0,0 | 2,8 |
| 34 | laboratorní list (velká tabulka) / patkové / vzhůru nohama | 99,7 | 98,4 | 98,0 | 0 | 0 | 100,0 | – | 5 z 128 | žlutá | 182,0 | 6,6 |
| 35 | laboratorní list (velká tabulka) / patkové / foto na stole přes okraj | 80,1 | 76,0 | 92,0 | 0 | 4 | 70,6 | – | 7 z 103 | žlutá | 0,0 | 2,8 |
| 36 | laboratorní list (velká tabulka) / patkové / foto vložené na šířku (Acrobat) | 97,7 | 94,6 | 98,0 | 0 | 0 | 52,9 | – | 12 z 130 | žlutá | 0,6 | 3,1 |
| 37 | laboratorní list (velká tabulka) / bezpatkové / čistý sken 300 DPI | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 3 z 128 | žlutá | 0,0 | 2,8 |
| 38 | laboratorní list (velká tabulka) / bezpatkové / 150 DPI, JPEG | 98,9 | 95,3 | 98,0 | 0 | 0 | 88,2 | – | 6 z 128 | žlutá | 0,0 | 2,3 |
| 39 | laboratorní list (velká tabulka) / bezpatkové / 100 DPI šedě | 98,2 | 93,8 | 98,0 | 0 | 0 | 82,4 | – | 14 z 128 | žlutá | 0,0 | 2,6 |
| 40 | laboratorní list (velká tabulka) / bezpatkové / sklon 3° a šum | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | -3,0 | 3,0 |
| 41 | laboratorní list (velká tabulka) / bezpatkové / sklon 11° | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | 11,0 | 3,2 |
| 42 | laboratorní list (velká tabulka) / bezpatkové / na boku (90°) | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 268,6 | 4,2 |
| 43 | laboratorní list (velká tabulka) / bezpatkové / foto mobilem | 96,8 | 89,9 | 96,0 | 0 | 0 | 64,7 | – | 14 z 128 | žlutá | 0,0 | 2,4 |
| 44 | laboratorní list (velká tabulka) / bezpatkové / kopie kopie (černobílá) | 94,4 | 75,2 | 70,0 | 9 | 0 | 17,6 | – | 25 z 129 | červená | 0,0 | 2,4 |
| 45 | laboratorní list (velká tabulka) / bezpatkové / vybledlé na zažloutlém papíře | 99,5 | 97,7 | 100,0 | 0 | 0 | 88,2 | – | 5 z 128 | žlutá | 0,0 | 2,3 |
| 46 | laboratorní list (velká tabulka) / bezpatkové / vzhůru nohama | 99,4 | 98,4 | 100,0 | 0 | 0 | 94,1 | – | 3 z 128 | žlutá | 182,0 | 6,4 |
| 47 | laboratorní list (velká tabulka) / bezpatkové / foto na stole přes okraj | 95,8 | 90,7 | 100,0 | 0 | 0 | 58,8 | – | 14 z 130 | žlutá | 0,0 | 3,0 |
| 48 | laboratorní list (velká tabulka) / bezpatkové / foto vložené na šířku (Acrobat) | 87,9 | 79,8 | 90,0 | 1 | 4 | 58,8 | – | 16 z 122 | žlutá | -0,4 | 2,9 |
| 49 | vyúčtování (tabulka bez linek) / patkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,8 |
| 50 | vyúčtování (tabulka bez linek) / patkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,2 |
| 51 | vyúčtování (tabulka bez linek) / patkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,1 |
| 52 | vyúčtování (tabulka bez linek) / patkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -3,0 | 2,6 |
| 53 | vyúčtování (tabulka bez linek) / patkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 11,0 | 2,9 |
| 54 | vyúčtování (tabulka bez linek) / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 3,4 |
| 55 | vyúčtování (tabulka bez linek) / patkové / foto mobilem | 82,9 | 90,9 | 100,0 | 0 | 0 | 100,0 | – | 3 z 121 | zelená | 0,0 | 2,5 |
| 56 | vyúčtování (tabulka bez linek) / patkové / kopie kopie (černobílá) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,2 |
| 57 | vyúčtování (tabulka bez linek) / patkové / vybledlé na zažloutlém papíře | 99,7 | 98,3 | 100,0 | 0 | 0 | 85,7 | – | 0 z 121 | zelená | 0,0 | 2,4 |
| 58 | vyúčtování (tabulka bez linek) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 4,9 |
| 59 | vyúčtování (tabulka bez linek) / patkové / foto na stole přes okraj | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | žlutá | 0,0 | 2,6 |
| 60 | vyúčtování (tabulka bez linek) / patkové / foto vložené na šířku (Acrobat) | 99,7 | 98,3 | 100,0 | 0 | 0 | 85,7 | – | 2 z 121 | žlutá | 0,6 | 2,7 |
| 61 | vyúčtování (tabulka bez linek) / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,9 |
| 62 | vyúčtování (tabulka bez linek) / bezpatkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,2 |
| 63 | vyúčtování (tabulka bez linek) / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,3 |
| 64 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -3,0 | 2,9 |
| 65 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 1 z 121 | zelená | 11,0 | 3,2 |
| 66 | vyúčtování (tabulka bez linek) / bezpatkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 3,4 |
| 67 | vyúčtování (tabulka bez linek) / bezpatkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,3 |
| 68 | vyúčtování (tabulka bez linek) / bezpatkové / kopie kopie (černobílá) | 99,7 | 99,2 | 100,0 | 0 | 0 | 100,0 | – | 3 z 121 | žlutá | 0,0 | 2,5 |
| 69 | vyúčtování (tabulka bez linek) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,3 |
| 70 | vyúčtování (tabulka bez linek) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 5,1 |
| 71 | vyúčtování (tabulka bez linek) / bezpatkové / foto na stole přes okraj | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | žlutá | 0,0 | 2,6 |
| 72 | vyúčtování (tabulka bez linek) / bezpatkové / foto vložené na šířku (Acrobat) | 99,4 | 98,3 | 100,0 | 0 | 0 | 85,7 | – | 2 z 121 | žlutá | -0,6 | 2,7 |
| 73 | leták ve dvou sloupcích / patkové / čistý sken 300 DPI | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | 0,0 | 2,7 |
| 74 | leták ve dvou sloupcích / patkové / 150 DPI, JPEG | 98,2 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 114 | zelená | 0,0 | 2,3 |
| 75 | leták ve dvou sloupcích / patkové / 100 DPI šedě | 99,4 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 112 | zelená | 0,0 | 2,2 |
| 76 | leták ve dvou sloupcích / patkové / sklon 3° a šum | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | -3,0 | 2,8 |
| 77 | leták ve dvou sloupcích / patkové / sklon 11° | 99,5 | 99,1 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 11,0 | 3,0 |
| 78 | leták ve dvou sloupcích / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 268,4 | 7,3 |
| 79 | leták ve dvou sloupcích / patkové / foto mobilem | 97,3 | 95,5 | 100,0 | 0 | 0 | – | – | 2 z 109 | zelená | 0,0 | 2,6 |
| 80 | leták ve dvou sloupcích / patkové / kopie kopie (černobílá) | 99,2 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 111 | zelená | 0,0 | 2,3 |
| 81 | leták ve dvou sloupcích / patkové / vybledlé na zažloutlém papíře | 98,8 | 98,2 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 0,0 | 2,5 |
| 82 | leták ve dvou sloupcích / patkové / vzhůru nohama | 99,7 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | 182,0 | 9,0 |
| 83 | leták ve dvou sloupcích / patkové / foto na stole přes okraj | 88,3 | 80,9 | 100,0 | 0 | 0 | – | – | 15 z 109 | žlutá | 0,0 | 3,7 |
| 84 | leták ve dvou sloupcích / patkové / foto vložené na šířku (Acrobat) | 89,8 | 84,5 | 100,0 | 0 | 0 | – | – | 11 z 108 | žlutá | 0,0 | 3,2 |
| 85 | leták ve dvou sloupcích / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 0,0 | 2,5 |
| 86 | leták ve dvou sloupcích / bezpatkové / 150 DPI, JPEG | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 3 z 110 | zelená | 0,0 | 2,2 |
| 87 | leták ve dvou sloupcích / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 2,1 |
| 88 | leták ve dvou sloupcích / bezpatkové / sklon 3° a šum | 98,3 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | -3,0 | 2,8 |
| 89 | leták ve dvou sloupcích / bezpatkové / sklon 11° | 99,7 | 99,1 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 11,0 | 3,1 |
| 90 | leták ve dvou sloupcích / bezpatkové / na boku (90°) | 99,4 | 99,1 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 268,4 | 7,3 |
| 91 | leták ve dvou sloupcích / bezpatkové / foto mobilem | 98,5 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | 0,0 | 2,1 |
| 92 | leták ve dvou sloupcích / bezpatkové / kopie kopie (černobílá) | 99,8 | 99,1 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 2,2 |
| 93 | leták ve dvou sloupcích / bezpatkové / vybledlé na zažloutlém papíře | 99,2 | 97,3 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 2,6 |
| 94 | leták ve dvou sloupcích / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 182,0 | 8,4 |
| 95 | leták ve dvou sloupcích / bezpatkové / foto na stole přes okraj | 92,9 | 86,4 | 100,0 | 0 | 0 | – | – | 14 z 107 | žlutá | 0,0 | 2,1 |
| 96 | leták ve dvou sloupcích / bezpatkové / foto vložené na šířku (Acrobat) | 94,9 | 93,6 | 100,0 | 0 | 0 | – | – | 9 z 112 | žlutá | 0,0 | 3,7 |
| 97 | potvrzení (pole, razítko, podpis) / patkové / čistý sken 300 DPI | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 88 | žlutá | 0,0 | 2,5 |
| 98 | potvrzení (pole, razítko, podpis) / patkové / 150 DPI, JPEG | 99,3 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 88 | žlutá | 0,0 | 2,3 |
| 99 | potvrzení (pole, razítko, podpis) / patkové / 100 DPI šedě | 67,5 | 65,2 | 76,5 | 0 | 4 | 100,0 | 0,0 | 5 z 66 | žlutá | 0,0 | 1,6 |
| 100 | potvrzení (pole, razítko, podpis) / patkové / sklon 3° a šum | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | -3,0 | 3,0 |
| 101 | potvrzení (pole, razítko, podpis) / patkové / sklon 11° | 99,3 | 94,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 2 z 87 | žlutá | 11,0 | 3,2 |
| 102 | potvrzení (pole, razítko, podpis) / patkové / na boku (90°) | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | 268,4 | 4,0 |
| 103 | potvrzení (pole, razítko, podpis) / patkové / foto mobilem | 97,5 | 92,1 | 100,0 | 0 | 0 | 100,0 | 100,0 | 6 z 88 | žlutá | 0,0 | 2,8 |
| 104 | potvrzení (pole, razítko, podpis) / patkové / kopie kopie (černobílá) | 94,9 | 95,5 | 100,0 | 1 | 0 | 71,4 | 0,0 | 13 z 93 | žlutá | 0,0 | 2,5 |
| 105 | potvrzení (pole, razítko, podpis) / patkové / vybledlé na zažloutlém papíře | 99,6 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 4 z 88 | žlutá | 0,0 | 2,5 |
| 106 | potvrzení (pole, razítko, podpis) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 89 | žlutá | 182,0 | 6,3 |
| 107 | potvrzení (pole, razítko, podpis) / patkové / foto na stole přes okraj | 91,0 | 85,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 10 z 86 | žlutá | 0,0 | 3,6 |
| 108 | potvrzení (pole, razítko, podpis) / patkové / foto vložené na šířku (Acrobat) | 96,2 | 92,1 | 94,1 | 0 | 0 | 85,7 | 100,0 | 10 z 86 | žlutá | 0,0 | 4,0 |
| 109 | potvrzení (pole, razítko, podpis) / bezpatkové / čistý sken 300 DPI | 99,6 | 95,5 | 100,0 | 0 | 0 | 100,0 | 100,0 | 4 z 87 | žlutá | 0,0 | 2,0 |
| 110 | potvrzení (pole, razítko, podpis) / bezpatkové / 150 DPI, JPEG | 99,6 | 95,5 | 100,0 | 0 | 0 | 85,7 | 100,0 | 1 z 87 | žlutá | 0,0 | 1,6 |
| 111 | potvrzení (pole, razítko, podpis) / bezpatkové / 100 DPI šedě | 90,4 | 92,1 | 94,1 | 0 | 0 | 85,7 | 0,0 | 23 z 95 | červená | 0,0 | 1,4 |
| 112 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 7 z 89 | žlutá | -3,0 | 2,3 |
| 113 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 11° | 99,8 | 97,8 | 100,0 | 0 | 0 | 85,7 | 100,0 | 3 z 88 | žlutá | 11,0 | 2,4 |
| 114 | potvrzení (pole, razítko, podpis) / bezpatkové / na boku (90°) | 99,5 | 93,3 | 100,0 | 0 | 0 | 85,7 | 100,0 | 4 z 86 | žlutá | 268,4 | 2,8 |
| 115 | potvrzení (pole, razítko, podpis) / bezpatkové / foto mobilem | 98,4 | 92,1 | 100,0 | 0 | 0 | 85,7 | 100,0 | 5 z 86 | žlutá | 0,0 | 1,7 |
| 116 | potvrzení (pole, razítko, podpis) / bezpatkové / kopie kopie (černobílá) | 94,0 | 94,4 | 100,0 | 1 | 0 | 85,7 | 0,0 | 9 z 92 | žlutá | 0,0 | 1,7 |
| 117 | potvrzení (pole, razítko, podpis) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 5 z 89 | žlutá | 0,0 | 1,8 |
| 118 | potvrzení (pole, razítko, podpis) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 6 z 89 | žlutá | 182,0 | 4,5 |
| 119 | potvrzení (pole, razítko, podpis) / bezpatkové / foto na stole přes okraj | 89,9 | 85,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 17 z 87 | červená | 0,0 | 2,2 |
| 120 | potvrzení (pole, razítko, podpis) / bezpatkové / foto vložené na šířku (Acrobat) | 74,4 | 71,9 | 100,0 | 0 | 0 | 100,0 | 100,0 | 13 z 69 | červená | 0,0 | 1,8 |
