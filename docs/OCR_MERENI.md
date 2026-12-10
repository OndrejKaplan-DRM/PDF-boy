# OCR: měření na zkušebních případech

Případů: 120. Motory: tess. Kontrolní čtení: ano. Doba celého měření: 732 s. Medián doby na stranu: 5,5 s.

Soubor generuje `python tests/ocr_bench.py --out docs/OCR_MERENI.md`; ručně se neupravuje. Výklad je v `docs/OCR.md`.

## Souhrn

| Vše | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| všech případů | 120 | 97,6 | 54,6 | 99,0 | 10 | 10 | 3648 | 92,3 | 81,5 | 33/84/3 | 7,1 |

| Poškození | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| čistý sken 300 DPI | 10 | 99,5 | 98,0 | 100,0 | 0 | 0 | 304 | 97,1 | 100,0 | 2/8/0 | 6,3 |
| 150 DPI, JPEG | 10 | 99,3 | 98,2 | 99,5 | 0 | 0 | 304 | 94,6 | 100,0 | 3/7/0 | 4,9 |
| 100 DPI šedě | 10 | 94,5 | 67,5 | 96,7 | 1 | 4 | 304 | 96,0 | 0,0 | 3/7/0 | 4,7 |
| sklon 3° a šum | 10 | 99,4 | 98,5 | 99,2 | 0 | 1 | 304 | 94,4 | 100,0 | 0/10/0 | 5,4 |
| sklon 11° | 10 | 99,6 | 99,0 | 99,4 | 1 | 0 | 304 | 90,8 | 100,0 | 4/6/0 | 6,1 |
| na boku (90°) | 10 | 99,7 | 99,1 | 100,0 | 0 | 0 | 304 | 96,7 | 100,0 | 3/7/0 | 11,9 |
| foto mobilem | 10 | 98,5 | 96,2 | 99,8 | 0 | 0 | 304 | 96,1 | 100,0 | 4/6/0 | 4,9 |
| kopie kopie (černobílá) | 10 | 97,2 | 94,0 | 97,0 | 8 | 0 | 304 | 84,5 | 0,0 | 4/5/1 | 5,2 |
| vybledlé na zažloutlém papíře | 10 | 99,7 | 99,1 | 99,8 | 0 | 0 | 304 | 95,4 | 89,3 | 2/8/0 | 5,0 |
| vzhůru nohama | 10 | 99,7 | 99,4 | 99,8 | 0 | 0 | 304 | 93,6 | 100,0 | 4/6/0 | 20,2 |
| foto na stole přes okraj | 10 | 95,5 | 88,1 | 98,8 | 0 | 0 | 304 | 88,3 | 92,9 | 2/8/0 | 4,9 |
| foto vložené na šířku (Acrobat) | 10 | 87,9 | 54,6 | 97,7 | 0 | 5 | 304 | 80,0 | 96,4 | 2/6/2 | 5,0 |

| Druh dokumentu | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| zpráva s tabulkou a razítkem | 24 | 98,8 | 94,7 | 99,1 | 1 | 1 | 864 | 91,7 | 79,8 | 0/24/0 | 8,1 |
| laboratorní list (velká tabulka) | 24 | 95,9 | 54,6 | 97,8 | 8 | 4 | 1200 | 84,1 | – | 0/23/1 | 8,2 |
| vyúčtování (tabulka bez linek) | 24 | 100,0 | 99,4 | 100,0 | 0 | 0 | 960 | 99,4 | – | 17/7/0 | 6,1 |
| leták ve dvou sloupcích | 24 | 97,1 | 68,2 | 100,0 | 0 | 0 | 216 | – | – | 16/8/0 | 7,3 |
| potvrzení (pole, razítko, podpis) | 24 | 96,0 | 67,5 | 98,0 | 1 | 5 | 408 | 94,0 | 83,3 | 0/22/2 | 5,6 |

| Písmo | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| patkové | 60 | 97,0 | 54,6 | 99,2 | 0 | 4 | 1824 | 92,6 | 82,1 | 18/41/1 | 7,1 |
| bezpatkové | 60 | 98,1 | 79,6 | 98,8 | 10 | 6 | 1824 | 92,0 | 81,0 | 15/43/2 | 7,0 |

| Semafor | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % (průměr) | Čísla správně % (nejhorší) | Tiché chyby čísel | Vynechaná čísla | Čísel celkem |
|---|---|---|---|---|---|---|---|---|
| zelená | 33 | 99,7 | 97,1 | 100,0 | 100,0 | 0 | 0 | 824 |
| žlutá | 84 | 96,9 | 54,6 | 99,0 | 76,5 | 2 | 9 | 2740 |
| červená | 3 | 93,4 | 91,9 | 88,1 | 76,0 | 8 | 1 | 84 |

Chybných slov celkem 350, z toho označených 206 (58,9 %). Chybných čísel 47, z toho označených 37 (78,7 %), tichých 10. Slov přečteno 14026, označeno ke kontrole 498 (3,6 %); z toho čísel 219 (čísel v dokumentech je 3648).

## Všechny případy

| # | Případ | Znaky % | Slova % | Čísla % | Tiché | Vynech. | Tab. řádky % | Razítko % | Ke kontrole (slov) | Semafor | Úhel | s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | zpráva s tabulkou a razítkem / patkové / čistý sken 300 DPI | 99,6 | 98,6 | 100,0 | 0 | 0 | 88,9 | 100,0 | 5 z 138 | žlutá | 0,0 | 10,6 |
| 2 | zpráva s tabulkou a razítkem / patkové / 150 DPI, JPEG | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 138 | žlutá | 0,0 | 6,2 |
| 3 | zpráva s tabulkou a razítkem / patkové / 100 DPI šedě | 95,8 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 2 z 143 | žlutá | 0,0 | 5,2 |
| 4 | zpráva s tabulkou a razítkem / patkové / sklon 3° a šum | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 5 z 138 | žlutá | -3,0 | 6,7 |
| 5 | zpráva s tabulkou a razítkem / patkové / sklon 11° | 99,5 | 97,8 | 97,2 | 0 | 0 | 77,8 | 100,0 | 3 z 138 | žlutá | 11,0 | 7,2 |
| 6 | zpráva s tabulkou a razítkem / patkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 268,6 | 12,8 |
| 7 | zpráva s tabulkou a razítkem / patkové / foto mobilem | 99,4 | 97,8 | 100,0 | 0 | 0 | 88,9 | 100,0 | 4 z 138 | žlutá | 0,0 | 5,7 |
| 8 | zpráva s tabulkou a razítkem / patkové / kopie kopie (černobílá) | 96,2 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 3 z 142 | žlutá | 0,0 | 5,6 |
| 9 | zpráva s tabulkou a razítkem / patkové / vybledlé na zažloutlém papíře | 99,6 | 98,6 | 100,0 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | 0,0 | 5,3 |
| 10 | zpráva s tabulkou a razítkem / patkové / vzhůru nohama | 99,4 | 98,6 | 100,0 | 0 | 0 | 66,7 | 100,0 | 3 z 138 | žlutá | 182,0 | 21,4 |
| 11 | zpráva s tabulkou a razítkem / patkové / foto na stole přes okraj | 99,6 | 98,6 | 100,0 | 0 | 0 | 100,0 | 85,7 | 2 z 138 | žlutá | 0,0 | 5,3 |
| 12 | zpráva s tabulkou a razítkem / patkové / foto vložené na šířku (Acrobat) | 98,6 | 94,2 | 97,2 | 0 | 0 | 77,8 | 85,7 | 6 z 138 | žlutá | 0,8 | 5,5 |
| 13 | zpráva s tabulkou a razítkem / bezpatkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 138 | žlutá | 0,0 | 6,8 |
| 14 | zpráva s tabulkou a razítkem / bezpatkové / 150 DPI, JPEG | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 5 z 138 | žlutá | 0,0 | 5,9 |
| 15 | zpráva s tabulkou a razítkem / bezpatkové / 100 DPI šedě | 94,7 | 98,6 | 100,0 | 0 | 0 | 100,0 | 0,0 | 5 z 146 | žlutá | 0,0 | 6,0 |
| 16 | zpráva s tabulkou a razítkem / bezpatkové / sklon 3° a šum | 99,1 | 97,1 | 97,2 | 0 | 1 | 77,8 | 100,0 | 5 z 138 | žlutá | -3,0 | 5,8 |
| 17 | zpráva s tabulkou a razítkem / bezpatkové / sklon 11° | 99,5 | 98,6 | 97,2 | 1 | 0 | 88,9 | 100,0 | 0 z 138 | žlutá | 11,0 | 6,5 |
| 18 | zpráva s tabulkou a razítkem / bezpatkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 268,6 | 12,0 |
| 19 | zpráva s tabulkou a razítkem / bezpatkové / foto mobilem | 99,6 | 98,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 0,0 | 6,3 |
| 20 | zpráva s tabulkou a razítkem / bezpatkové / kopie kopie (černobílá) | 94,9 | 97,1 | 94,4 | 0 | 0 | 66,7 | 0,0 | 9 z 143 | žlutá | 0,0 | 6,3 |
| 21 | zpráva s tabulkou a razítkem / bezpatkové / vybledlé na zažloutlém papíře | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 57,1 | 4 z 138 | žlutá | 0,0 | 6,3 |
| 22 | zpráva s tabulkou a razítkem / bezpatkové / vzhůru nohama | 99,6 | 98,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 182,0 | 22,6 |
| 23 | zpráva s tabulkou a razítkem / bezpatkové / foto na stole přes okraj | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 85,7 | 3 z 138 | žlutá | 0,0 | 5,8 |
| 24 | zpráva s tabulkou a razítkem / bezpatkové / foto vložené na šířku (Acrobat) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 6,0 |
| 25 | laboratorní list (velká tabulka) / patkové / čistý sken 300 DPI | 99,2 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 5 z 128 | žlutá | 0,0 | 9,4 |
| 26 | laboratorní list (velká tabulka) / patkové / 150 DPI, JPEG | 99,1 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 9 z 128 | žlutá | 0,0 | 6,2 |
| 27 | laboratorní list (velká tabulka) / patkové / 100 DPI šedě | 99,1 | 96,1 | 98,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | 0,0 | 6,7 |
| 28 | laboratorní list (velká tabulka) / patkové / sklon 3° a šum | 99,1 | 96,1 | 98,0 | 0 | 0 | 94,1 | – | 5 z 128 | žlutá | -3,0 | 6,8 |
| 29 | laboratorní list (velká tabulka) / patkové / sklon 11° | 99,0 | 95,3 | 100,0 | 0 | 0 | 94,1 | – | 9 z 128 | žlutá | 11,0 | 7,0 |
| 30 | laboratorní list (velká tabulka) / patkové / na boku (90°) | 99,1 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 8 z 128 | žlutá | 268,6 | 12,1 |
| 31 | laboratorní list (velká tabulka) / patkové / foto mobilem | 99,7 | 98,4 | 98,0 | 0 | 0 | 100,0 | – | 8 z 128 | žlutá | 0,0 | 5,9 |
| 32 | laboratorní list (velká tabulka) / patkové / kopie kopie (černobílá) | 99,1 | 94,6 | 100,0 | 0 | 0 | 88,2 | – | 8 z 128 | žlutá | 0,0 | 6,0 |
| 33 | laboratorní list (velká tabulka) / patkové / vybledlé na zažloutlém papíře | 99,1 | 96,1 | 98,0 | 0 | 0 | 94,1 | – | 7 z 128 | žlutá | 0,0 | 5,7 |
| 34 | laboratorní list (velká tabulka) / patkové / vzhůru nohama | 99,4 | 96,9 | 98,0 | 0 | 0 | 88,2 | – | 7 z 128 | žlutá | 182,0 | 22,7 |
| 35 | laboratorní list (velká tabulka) / patkové / foto na stole přes okraj | 96,0 | 91,5 | 98,0 | 0 | 0 | 88,2 | – | 16 z 127 | žlutá | 0,0 | 5,7 |
| 36 | laboratorní list (velká tabulka) / patkové / foto vložené na šířku (Acrobat) | 54,6 | 71,3 | 100,0 | 0 | 0 | 0,0 | – | 14 z 127 | žlutá | 0,6 | 5,8 |
| 37 | laboratorní list (velká tabulka) / bezpatkové / čistý sken 300 DPI | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 6,3 |
| 38 | laboratorní list (velká tabulka) / bezpatkové / 150 DPI, JPEG | 98,9 | 95,3 | 98,0 | 0 | 0 | 88,2 | – | 7 z 128 | žlutá | 0,0 | 5,3 |
| 39 | laboratorní list (velká tabulka) / bezpatkové / 100 DPI šedě | 98,4 | 94,6 | 98,0 | 0 | 0 | 88,2 | – | 11 z 128 | žlutá | 0,0 | 5,6 |
| 40 | laboratorní list (velká tabulka) / bezpatkové / sklon 3° a šum | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 10 z 128 | žlutá | -3,0 | 6,1 |
| 41 | laboratorní list (velká tabulka) / bezpatkové / sklon 11° | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 11,0 | 7,2 |
| 42 | laboratorní list (velká tabulka) / bezpatkové / na boku (90°) | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 8 z 128 | žlutá | 268,6 | 12,9 |
| 43 | laboratorní list (velká tabulka) / bezpatkové / foto mobilem | 98,4 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 10 z 128 | žlutá | 0,0 | 5,7 |
| 44 | laboratorní list (velká tabulka) / bezpatkové / kopie kopie (černobílá) | 94,5 | 79,1 | 76,0 | 8 | 0 | 35,3 | – | 21 z 129 | červená | 0,0 | 6,3 |
| 45 | laboratorní list (velká tabulka) / bezpatkové / vybledlé na zažloutlém papíře | 99,4 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 8 z 128 | žlutá | 0,0 | 5,9 |
| 46 | laboratorní list (velká tabulka) / bezpatkové / vzhůru nohama | 99,4 | 98,4 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 182,0 | 23,7 |
| 47 | laboratorní list (velká tabulka) / bezpatkové / foto na stole přes okraj | 92,9 | 86,0 | 96,0 | 0 | 0 | 47,1 | – | 16 z 127 | žlutá | 0,0 | 5,1 |
| 48 | laboratorní list (velká tabulka) / bezpatkové / foto vložené na šířku (Acrobat) | 79,6 | 76,7 | 92,0 | 0 | 4 | 76,5 | – | 10 z 103 | žlutá | -0,4 | 5,9 |
| 49 | vyúčtování (tabulka bez linek) / patkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 5,7 |
| 50 | vyúčtování (tabulka bez linek) / patkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 5,1 |
| 51 | vyúčtování (tabulka bez linek) / patkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 4,3 |
| 52 | vyúčtování (tabulka bez linek) / patkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 5 z 121 | žlutá | -3,0 | 5,0 |
| 53 | vyúčtování (tabulka bez linek) / patkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 11,0 | 5,9 |
| 54 | vyúčtování (tabulka bez linek) / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 2 z 121 | žlutá | 268,6 | 7,8 |
| 55 | vyúčtování (tabulka bez linek) / patkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 4,6 |
| 56 | vyúčtování (tabulka bez linek) / patkové / kopie kopie (černobílá) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 5,6 |
| 57 | vyúčtování (tabulka bez linek) / patkové / vybledlé na zažloutlém papíře | 99,7 | 98,3 | 100,0 | 0 | 0 | 85,7 | – | 1 z 121 | zelená | 0,0 | 4,7 |
| 58 | vyúčtování (tabulka bez linek) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 15,8 |
| 59 | vyúčtování (tabulka bez linek) / patkové / foto na stole přes okraj | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 4,0 |
| 60 | vyúčtování (tabulka bez linek) / patkové / foto vložené na šířku (Acrobat) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,6 | 4,1 |
| 61 | vyúčtování (tabulka bez linek) / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 1 z 121 | žlutá | 0,0 | 5,5 |
| 62 | vyúčtování (tabulka bez linek) / bezpatkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 2 z 121 | žlutá | 0,0 | 4,3 |
| 63 | vyúčtování (tabulka bez linek) / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 1 z 121 | žlutá | 0,0 | 4,4 |
| 64 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 3 z 121 | žlutá | -3,0 | 5,4 |
| 65 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 11,0 | 6,0 |
| 66 | vyúčtování (tabulka bez linek) / bezpatkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 8,0 |
| 67 | vyúčtování (tabulka bez linek) / bezpatkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 4,7 |
| 68 | vyúčtování (tabulka bez linek) / bezpatkové / kopie kopie (černobílá) | 99,7 | 99,2 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 5,2 |
| 69 | vyúčtování (tabulka bez linek) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 2 z 121 | žlutá | 0,0 | 5,1 |
| 70 | vyúčtování (tabulka bez linek) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 15,5 |
| 71 | vyúčtování (tabulka bez linek) / bezpatkové / foto na stole přes okraj | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 4,4 |
| 72 | vyúčtování (tabulka bez linek) / bezpatkové / foto vložené na šířku (Acrobat) | 99,4 | 99,2 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -0,6 | 4,8 |
| 73 | leták ve dvou sloupcích / patkové / čistý sken 300 DPI | 98,0 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | 0,0 | 4,8 |
| 74 | leták ve dvou sloupcích / patkové / 150 DPI, JPEG | 98,2 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 114 | zelená | 0,0 | 4,0 |
| 75 | leták ve dvou sloupcích / patkové / 100 DPI šedě | 99,4 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 112 | zelená | 0,0 | 3,8 |
| 76 | leták ve dvou sloupcích / patkové / sklon 3° a šum | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | -3,0 | 4,8 |
| 77 | leták ve dvou sloupcích / patkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 11,0 | 5,1 |
| 78 | leták ve dvou sloupcích / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 268,4 | 20,0 |
| 79 | leták ve dvou sloupcích / patkové / foto mobilem | 97,1 | 94,5 | 100,0 | 0 | 0 | – | – | 3 z 109 | zelená | 0,0 | 4,7 |
| 80 | leták ve dvou sloupcích / patkové / kopie kopie (černobílá) | 99,2 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 111 | zelená | 0,0 | 4,4 |
| 81 | leták ve dvou sloupcích / patkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 0,0 | 4,2 |
| 82 | leták ve dvou sloupcích / patkové / vzhůru nohama | 99,7 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | 182,0 | 24,9 |
| 83 | leták ve dvou sloupcích / patkové / foto na stole přes okraj | 91,3 | 88,2 | 100,0 | 0 | 0 | – | – | 10 z 108 | žlutá | 0,0 | 5,1 |
| 84 | leták ve dvou sloupcích / patkové / foto vložené na šířku (Acrobat) | 68,2 | 76,4 | 100,0 | 0 | 0 | – | – | 14 z 109 | žlutá | 0,0 | 5,2 |
| 85 | leták ve dvou sloupcích / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 0,0 | 4,7 |
| 86 | leták ve dvou sloupcích / bezpatkové / 150 DPI, JPEG | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 0,0 | 3,8 |
| 87 | leták ve dvou sloupcích / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 0,0 | 3,7 |
| 88 | leták ve dvou sloupcích / bezpatkové / sklon 3° a šum | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 3 z 109 | žlutá | -3,0 | 4,5 |
| 89 | leták ve dvou sloupcích / bezpatkové / sklon 11° | 99,7 | 99,1 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 11,0 | 5,2 |
| 90 | leták ve dvou sloupcích / bezpatkové / na boku (90°) | 99,8 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 268,4 | 17,0 |
| 91 | leták ve dvou sloupcích / bezpatkové / foto mobilem | 98,2 | 98,2 | 100,0 | 0 | 0 | – | – | 2 z 109 | zelená | 0,0 | 3,9 |
| 92 | leták ve dvou sloupcích / bezpatkové / kopie kopie (černobílá) | 99,4 | 97,3 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 0,0 | 4,6 |
| 93 | leták ve dvou sloupcích / bezpatkové / vybledlé na zažloutlém papíře | 99,2 | 97,3 | 100,0 | 0 | 0 | – | – | 3 z 110 | žlutá | 0,0 | 4,3 |
| 94 | leták ve dvou sloupcích / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 182,0 | 24,2 |
| 95 | leták ve dvou sloupcích / bezpatkové / foto na stole přes okraj | 94,0 | 90,0 | 100,0 | 0 | 0 | – | – | 9 z 108 | žlutá | 0,0 | 4,0 |
| 96 | leták ve dvou sloupcích / bezpatkové / foto vložené na šířku (Acrobat) | 93,2 | 90,9 | 100,0 | 0 | 0 | – | – | 9 z 108 | žlutá | 0,0 | 4,1 |
| 97 | potvrzení (pole, razítko, podpis) / patkové / čistý sken 300 DPI | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | 0,0 | 4,5 |
| 98 | potvrzení (pole, razítko, podpis) / patkové / 150 DPI, JPEG | 99,3 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 88 | žlutá | 0,0 | 3,9 |
| 99 | potvrzení (pole, razítko, podpis) / patkové / 100 DPI šedě | 67,5 | 65,2 | 76,5 | 0 | 4 | 100,0 | 0,0 | 2 z 66 | žlutá | 0,0 | 3,1 |
| 100 | potvrzení (pole, razítko, podpis) / patkové / sklon 3° a šum | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 88 | žlutá | -3,0 | 4,5 |
| 101 | potvrzení (pole, razítko, podpis) / patkové / sklon 11° | 99,3 | 94,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 2 z 87 | žlutá | 11,0 | 5,0 |
| 102 | potvrzení (pole, razítko, podpis) / patkové / na boku (90°) | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | 268,4 | 7,7 |
| 103 | potvrzení (pole, razítko, podpis) / patkové / foto mobilem | 96,2 | 93,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 87 | žlutá | 0,0 | 4,0 |
| 104 | potvrzení (pole, razítko, podpis) / patkové / kopie kopie (černobílá) | 95,3 | 97,8 | 100,0 | 0 | 0 | 100,0 | 0,0 | 3 z 93 | žlutá | 0,0 | 4,1 |
| 105 | potvrzení (pole, razítko, podpis) / patkové / vybledlé na zažloutlém papíře | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 88 | žlutá | 0,0 | 3,8 |
| 106 | potvrzení (pole, razítko, podpis) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 89 | žlutá | 182,0 | 15,1 |
| 107 | potvrzení (pole, razítko, podpis) / patkové / foto na stole přes okraj | 93,7 | 88,8 | 94,1 | 0 | 0 | 85,7 | 100,0 | 6 z 87 | žlutá | 0,0 | 4,4 |
| 108 | potvrzení (pole, razítko, podpis) / patkové / foto vložené na šířku (Acrobat) | 93,7 | 87,6 | 100,0 | 0 | 0 | 85,7 | 100,0 | 20 z 87 | červená | 0,0 | 4,2 |
| 109 | potvrzení (pole, razítko, podpis) / bezpatkové / čistý sken 300 DPI | 99,6 | 95,5 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 87 | žlutá | 0,0 | 4,7 |
| 110 | potvrzení (pole, razítko, podpis) / bezpatkové / 150 DPI, JPEG | 99,6 | 95,5 | 100,0 | 0 | 0 | 85,7 | 100,0 | 1 z 87 | žlutá | 0,0 | 4,5 |
| 111 | potvrzení (pole, razítko, podpis) / bezpatkové / 100 DPI šedě | 90,3 | 92,1 | 94,1 | 1 | 0 | 85,7 | 0,0 | 7 z 96 | žlutá | 0,0 | 4,3 |
| 112 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 5 z 89 | žlutá | -3,0 | 4,6 |
| 113 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 11° | 99,8 | 97,8 | 100,0 | 0 | 0 | 85,7 | 100,0 | 2 z 88 | žlutá | 11,0 | 5,5 |
| 114 | potvrzení (pole, razítko, podpis) / bezpatkové / na boku (90°) | 99,5 | 93,3 | 100,0 | 0 | 0 | 85,7 | 100,0 | 2 z 86 | žlutá | 268,4 | 8,6 |
| 115 | potvrzení (pole, razítko, podpis) / bezpatkové / foto mobilem | 96,6 | 94,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 3 z 86 | žlutá | 0,0 | 4,0 |
| 116 | potvrzení (pole, razítko, podpis) / bezpatkové / kopie kopie (černobílá) | 94,0 | 94,4 | 100,0 | 0 | 0 | 85,7 | 0,0 | 5 z 92 | žlutá | 0,0 | 4,2 |
| 117 | potvrzení (pole, razítko, podpis) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 89 | žlutá | 0,0 | 4,5 |
| 118 | potvrzení (pole, razítko, podpis) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 89 | žlutá | 182,0 | 15,6 |
| 119 | potvrzení (pole, razítko, podpis) / bezpatkové / foto na stole přes okraj | 88,1 | 82,0 | 100,0 | 0 | 0 | 85,7 | 100,0 | 12 z 87 | žlutá | 0,0 | 5,7 |
| 120 | potvrzení (pole, razítko, podpis) / bezpatkové / foto vložené na šířku (Acrobat) | 91,9 | 84,3 | 88,2 | 0 | 1 | 100,0 | 100,0 | 21 z 87 | červená | 0,0 | 4,2 |
