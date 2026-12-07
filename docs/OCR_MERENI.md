# OCR: měření na zkušebních případech

Případů: 100. Motory: tess. Kontrolní čtení: ano. Doba celého měření: 416 s. Medián doby na stranu: 3,4 s.

Soubor generuje `python tests/ocr_bench.py --out docs/OCR_MERENI.md`; ručně se neupravuje. Výklad je v `docs/OCR.md`.

## Souhrn

| Vše | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| všech případů | 100 | 98,1 | 64,1 | 98,8 | 11 | 10 | 3040 | 91,8 | 78,9 | 36/62/2 | 4,6 |

| Poškození | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| čistý sken 300 DPI | 10 | 99,6 | 98,5 | 100,0 | 0 | 0 | 304 | 98,5 | 100,0 | 3/7/0 | 3,5 |
| 150 DPI, JPEG | 10 | 99,3 | 98,2 | 99,5 | 0 | 0 | 304 | 94,6 | 100,0 | 4/6/0 | 3,0 |
| 100 DPI šedě | 10 | 94,7 | 67,5 | 96,9 | 0 | 4 | 304 | 96,0 | 0,0 | 4/5/1 | 2,9 |
| sklon 3° a šum | 10 | 99,4 | 98,5 | 99,0 | 0 | 1 | 304 | 94,4 | 100,0 | 3/7/0 | 3,4 |
| sklon 11° | 10 | 99,5 | 99,0 | 99,4 | 0 | 0 | 304 | 90,8 | 100,0 | 4/6/0 | 3,8 |
| na boku (90°) | 10 | 99,7 | 99,3 | 100,0 | 0 | 0 | 304 | 96,7 | 100,0 | 4/6/0 | 7,7 |
| foto mobilem | 10 | 94,1 | 64,1 | 97,2 | 0 | 4 | 304 | 82,4 | 100,0 | 3/7/0 | 3,4 |
| kopie kopie (černobílá) | 10 | 97,2 | 94,0 | 96,7 | 11 | 0 | 304 | 79,4 | 0,0 | 3/6/1 | 3,2 |
| vybledlé na zažloutlém papíře | 10 | 97,1 | 75,7 | 99,4 | 0 | 1 | 304 | 90,4 | 89,3 | 4/6/0 | 3,1 |
| vzhůru nohama | 10 | 99,8 | 99,4 | 99,8 | 0 | 0 | 304 | 95,1 | 100,0 | 4/6/0 | 11,5 |

| Druh dokumentu | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| zpráva s tabulkou a razítkem | 20 | 98,7 | 94,7 | 98,6 | 0 | 2 | 720 | 89,4 | 77,9 | 0/20/0 | 5,1 |
| laboratorní list (velká tabulka) | 20 | 97,4 | 75,7 | 98,0 | 9 | 0 | 1000 | 85,0 | – | 0/19/1 | 4,9 |
| vyúčtování (tabulka bez linek) | 20 | 100,0 | 99,7 | 100,0 | 0 | 0 | 800 | 99,3 | – | 19/1/0 | 3,9 |
| leták ve dvou sloupcích | 20 | 98,8 | 90,8 | 100,0 | 0 | 0 | 180 | – | – | 17/3/0 | 5,2 |
| potvrzení (pole, razítko, podpis) | 20 | 95,3 | 64,1 | 97,4 | 2 | 8 | 340 | 93,6 | 80,0 | 0/19/1 | 3,7 |

| Písmo | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| patkové | 50 | 97,3 | 64,1 | 98,8 | 1 | 8 | 1520 | 92,6 | 80,0 | 17/33/0 | 4,6 |
| bezpatkové | 50 | 98,8 | 90,3 | 98,8 | 10 | 2 | 1520 | 91,0 | 77,9 | 19/29/2 | 4,5 |

| Semafor | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % (průměr) | Čísla správně % (nejhorší) | Tiché chyby čísel | Vynechaná čísla | Čísel celkem |
|---|---|---|---|---|---|---|---|---|
| zelená | 36 | 99,7 | 97,9 | 100,0 | 100,0 | 0 | 0 | 913 |
| žlutá | 62 | 97,3 | 64,1 | 98,6 | 76,5 | 2 | 10 | 2060 |
| červená | 2 | 92,3 | 90,3 | 82,1 | 70,0 | 9 | 0 | 67 |

Chybných slov celkem 232, z toho označených 150 (64,7 %). Chybných čísel 42, z toho označených 31 (73,8 %), tichých 11. Slov přečteno 11709, označeno ke kontrole 388 (3,3 %).

## Všechny případy

| # | Případ | Znaky % | Slova % | Čísla % | Tiché | Vynech. | Tab. řádky % | Razítko % | Ke kontrole (slov) | Semafor | Úhel | s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | zpráva s tabulkou a razítkem / patkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 4,0 |
| 2 | zpráva s tabulkou a razítkem / patkové / 150 DPI, JPEG | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 0,0 | 3,6 |
| 3 | zpráva s tabulkou a razítkem / patkové / 100 DPI šedě | 96,2 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 6 z 143 | žlutá | 0,0 | 3,4 |
| 4 | zpráva s tabulkou a razítkem / patkové / sklon 3° a šum | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | -3,0 | 3,9 |
| 5 | zpráva s tabulkou a razítkem / patkové / sklon 11° | 99,5 | 97,8 | 97,2 | 0 | 0 | 77,8 | 100,0 | 2 z 138 | žlutá | 11,0 | 4,1 |
| 6 | zpráva s tabulkou a razítkem / patkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 138 | žlutá | 268,6 | 7,9 |
| 7 | zpráva s tabulkou a razítkem / patkové / foto mobilem | 99,3 | 97,8 | 97,2 | 0 | 0 | 66,7 | 100,0 | 4 z 138 | žlutá | 2,6 | 3,6 |
| 8 | zpráva s tabulkou a razítkem / patkové / kopie kopie (černobílá) | 95,9 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 4 z 142 | žlutá | 0,0 | 3,5 |
| 9 | zpráva s tabulkou a razítkem / patkové / vybledlé na zažloutlém papíře | 99,6 | 98,6 | 100,0 | 0 | 0 | 88,9 | 100,0 | 1 z 138 | žlutá | 0,0 | 3,6 |
| 10 | zpráva s tabulkou a razítkem / patkové / vzhůru nohama | 99,4 | 98,6 | 100,0 | 0 | 0 | 66,7 | 100,0 | 1 z 138 | žlutá | 182,0 | 12,8 |
| 11 | zpráva s tabulkou a razítkem / bezpatkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 4,0 |
| 12 | zpráva s tabulkou a razítkem / bezpatkové / 150 DPI, JPEG | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 4 z 138 | žlutá | 0,0 | 3,6 |
| 13 | zpráva s tabulkou a razítkem / bezpatkové / 100 DPI šedě | 96,1 | 98,6 | 100,0 | 0 | 0 | 100,0 | 0,0 | 10 z 144 | žlutá | 0,0 | 3,4 |
| 14 | zpráva s tabulkou a razítkem / bezpatkové / sklon 3° a šum | 99,1 | 97,1 | 94,4 | 0 | 1 | 77,8 | 100,0 | 5 z 138 | žlutá | -3,0 | 3,9 |
| 15 | zpráva s tabulkou a razítkem / bezpatkové / sklon 11° | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 2 z 138 | žlutá | 11,0 | 4,4 |
| 16 | zpráva s tabulkou a razítkem / bezpatkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 268,6 | 7,9 |
| 17 | zpráva s tabulkou a razítkem / bezpatkové / foto mobilem | 99,5 | 98,6 | 100,0 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | 2,6 | 3,7 |
| 18 | zpráva s tabulkou a razítkem / bezpatkové / kopie kopie (černobílá) | 94,7 | 97,1 | 97,2 | 0 | 0 | 77,8 | 0,0 | 10 z 144 | žlutá | 0,0 | 4,0 |
| 19 | zpráva s tabulkou a razítkem / bezpatkové / vybledlé na zažloutlém papíře | 99,3 | 97,8 | 94,4 | 0 | 1 | 77,8 | 57,1 | 3 z 138 | žlutá | 0,0 | 3,6 |
| 20 | zpráva s tabulkou a razítkem / bezpatkové / vzhůru nohama | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 182,0 | 12,6 |
| 21 | laboratorní list (velká tabulka) / patkové / čistý sken 300 DPI | 99,2 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 3,8 |
| 22 | laboratorní list (velká tabulka) / patkové / 150 DPI, JPEG | 99,1 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 3,3 |
| 23 | laboratorní list (velká tabulka) / patkové / 100 DPI šedě | 99,5 | 97,7 | 100,0 | 0 | 0 | 100,0 | – | 7 z 128 | žlutá | 0,0 | 3,3 |
| 24 | laboratorní list (velká tabulka) / patkové / sklon 3° a šum | 99,1 | 96,1 | 98,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | -3,0 | 3,8 |
| 25 | laboratorní list (velká tabulka) / patkové / sklon 11° | 99,0 | 95,3 | 100,0 | 0 | 0 | 94,1 | – | 8 z 128 | žlutá | 11,0 | 4,1 |
| 26 | laboratorní list (velká tabulka) / patkové / na boku (90°) | 99,4 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 5 z 128 | žlutá | 268,6 | 8,0 |
| 27 | laboratorní list (velká tabulka) / patkové / foto mobilem | 98,7 | 94,6 | 98,0 | 0 | 0 | 52,9 | – | 11 z 129 | žlutá | 2,6 | 3,7 |
| 28 | laboratorní list (velká tabulka) / patkové / kopie kopie (černobílá) | 99,0 | 93,8 | 100,0 | 0 | 0 | 82,4 | – | 12 z 128 | žlutá | 0,0 | 3,6 |
| 29 | laboratorní list (velká tabulka) / patkové / vybledlé na zažloutlém papíře | 75,7 | 85,3 | 100,0 | 0 | 0 | 82,4 | – | 7 z 128 | žlutá | 0,0 | 3,3 |
| 30 | laboratorní list (velká tabulka) / patkové / vzhůru nohama | 99,7 | 98,4 | 98,0 | 0 | 0 | 100,0 | – | 5 z 128 | žlutá | 182,0 | 11,8 |
| 31 | laboratorní list (velká tabulka) / bezpatkové / čistý sken 300 DPI | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | 0,0 | 3,7 |
| 32 | laboratorní list (velká tabulka) / bezpatkové / 150 DPI, JPEG | 98,9 | 95,3 | 98,0 | 0 | 0 | 88,2 | – | 6 z 128 | žlutá | 0,0 | 3,2 |
| 33 | laboratorní list (velká tabulka) / bezpatkové / 100 DPI šedě | 98,2 | 93,8 | 98,0 | 0 | 0 | 82,4 | – | 14 z 128 | žlutá | 0,0 | 3,2 |
| 34 | laboratorní list (velká tabulka) / bezpatkové / sklon 3° a šum | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | -3,0 | 3,6 |
| 35 | laboratorní list (velká tabulka) / bezpatkové / sklon 11° | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | 11,0 | 4,0 |
| 36 | laboratorní list (velká tabulka) / bezpatkové / na boku (90°) | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 268,6 | 7,8 |
| 37 | laboratorní list (velká tabulka) / bezpatkové / foto mobilem | 92,5 | 93,8 | 100,0 | 0 | 0 | 64,7 | – | 7 z 128 | žlutá | 2,6 | 3,4 |
| 38 | laboratorní list (velká tabulka) / bezpatkové / kopie kopie (černobílá) | 94,4 | 75,2 | 70,0 | 9 | 0 | 17,6 | – | 25 z 129 | červená | 0,0 | 3,7 |
| 39 | laboratorní list (velká tabulka) / bezpatkové / vybledlé na zažloutlém papíře | 99,5 | 97,7 | 100,0 | 0 | 0 | 88,2 | – | 5 z 128 | žlutá | 0,0 | 3,6 |
| 40 | laboratorní list (velká tabulka) / bezpatkové / vzhůru nohama | 99,4 | 98,4 | 100,0 | 0 | 0 | 94,1 | – | 3 z 128 | žlutá | 182,0 | 12,5 |
| 41 | vyúčtování (tabulka bez linek) / patkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,3 |
| 42 | vyúčtování (tabulka bez linek) / patkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,8 |
| 43 | vyúčtování (tabulka bez linek) / patkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,9 |
| 44 | vyúčtování (tabulka bez linek) / patkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -3,0 | 3,2 |
| 45 | vyúčtování (tabulka bez linek) / patkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 11,0 | 3,9 |
| 46 | vyúčtování (tabulka bez linek) / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 5,0 |
| 47 | vyúčtování (tabulka bez linek) / patkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 2,6 | 2,9 |
| 48 | vyúčtování (tabulka bez linek) / patkové / kopie kopie (černobílá) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,0 |
| 49 | vyúčtování (tabulka bez linek) / patkové / vybledlé na zažloutlém papíře | 99,7 | 98,3 | 100,0 | 0 | 0 | 85,7 | – | 0 z 121 | zelená | 0,0 | 3,0 |
| 50 | vyúčtování (tabulka bez linek) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 8,2 |
| 51 | vyúčtování (tabulka bez linek) / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,6 |
| 52 | vyúčtování (tabulka bez linek) / bezpatkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,8 |
| 53 | vyúčtování (tabulka bez linek) / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,9 |
| 54 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -3,0 | 3,5 |
| 55 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 1 z 121 | zelená | 11,0 | 4,1 |
| 56 | vyúčtování (tabulka bez linek) / bezpatkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 5,2 |
| 57 | vyúčtování (tabulka bez linek) / bezpatkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 2,6 | 3,1 |
| 58 | vyúčtování (tabulka bez linek) / bezpatkové / kopie kopie (černobílá) | 99,7 | 99,2 | 100,0 | 0 | 0 | 100,0 | – | 3 z 121 | žlutá | 0,0 | 3,4 |
| 59 | vyúčtování (tabulka bez linek) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,1 |
| 60 | vyúčtování (tabulka bez linek) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 8,3 |
| 61 | leták ve dvou sloupcích / patkové / čistý sken 300 DPI | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | 0,0 | 3,0 |
| 62 | leták ve dvou sloupcích / patkové / 150 DPI, JPEG | 98,2 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 114 | zelená | 0,0 | 2,7 |
| 63 | leták ve dvou sloupcích / patkové / 100 DPI šedě | 99,4 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 112 | zelená | 0,0 | 2,6 |
| 64 | leták ve dvou sloupcích / patkové / sklon 3° a šum | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | -3,0 | 3,0 |
| 65 | leták ve dvou sloupcích / patkové / sklon 11° | 99,5 | 99,1 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 11,0 | 3,4 |
| 66 | leták ve dvou sloupcích / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 268,4 | 13,3 |
| 67 | leták ve dvou sloupcích / patkové / foto mobilem | 90,8 | 93,6 | 100,0 | 0 | 0 | – | – | 14 z 115 | žlutá | 2,6 | 5,0 |
| 68 | leták ve dvou sloupcích / patkové / kopie kopie (černobílá) | 99,2 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 111 | zelená | 0,0 | 3,0 |
| 69 | leták ve dvou sloupcích / patkové / vybledlé na zažloutlém papíře | 98,8 | 98,2 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 0,0 | 2,9 |
| 70 | leták ve dvou sloupcích / patkové / vzhůru nohama | 99,8 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | 182,0 | 15,8 |
| 71 | leták ve dvou sloupcích / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 0,0 | 3,3 |
| 72 | leták ve dvou sloupcích / bezpatkové / 150 DPI, JPEG | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 3 z 110 | zelená | 0,0 | 2,6 |
| 73 | leták ve dvou sloupcích / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 2,7 |
| 74 | leták ve dvou sloupcích / bezpatkové / sklon 3° a šum | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | -3,0 | 3,1 |
| 75 | leták ve dvou sloupcích / bezpatkové / sklon 11° | 99,5 | 98,2 | 100,0 | 0 | 0 | – | – | 3 z 110 | zelená | 11,0 | 3,4 |
| 76 | leták ve dvou sloupcích / bezpatkové / na boku (90°) | 99,4 | 99,1 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 268,4 | 11,3 |
| 77 | leták ve dvou sloupcích / bezpatkové / foto mobilem | 97,9 | 97,3 | 100,0 | 0 | 0 | – | – | 0 z 109 | zelená | 2,6 | 2,7 |
| 78 | leták ve dvou sloupcích / bezpatkové / kopie kopie (černobílá) | 99,8 | 99,1 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 3,0 |
| 79 | leták ve dvou sloupcích / bezpatkové / vybledlé na zažloutlém papíře | 99,2 | 97,3 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 3,0 |
| 80 | leták ve dvou sloupcích / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 182,0 | 14,9 |
| 81 | potvrzení (pole, razítko, podpis) / patkové / čistý sken 300 DPI | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 88 | žlutá | 0,0 | 3,1 |
| 82 | potvrzení (pole, razítko, podpis) / patkové / 150 DPI, JPEG | 99,3 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 88 | žlutá | 0,0 | 2,6 |
| 83 | potvrzení (pole, razítko, podpis) / patkové / 100 DPI šedě | 67,5 | 65,2 | 76,5 | 0 | 4 | 100,0 | 0,0 | 5 z 66 | žlutá | 0,0 | 2,2 |
| 84 | potvrzení (pole, razítko, podpis) / patkové / sklon 3° a šum | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | -3,0 | 3,1 |
| 85 | potvrzení (pole, razítko, podpis) / patkové / sklon 11° | 99,3 | 94,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 2 z 87 | žlutá | 11,0 | 3,5 |
| 86 | potvrzení (pole, razítko, podpis) / patkové / na boku (90°) | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | 268,4 | 5,3 |
| 87 | potvrzení (pole, razítko, podpis) / patkové / foto mobilem | 64,1 | 62,9 | 76,5 | 0 | 4 | 85,7 | 100,0 | 5 z 63 | žlutá | 2,6 | 3,4 |
| 88 | potvrzení (pole, razítko, podpis) / patkové / kopie kopie (černobílá) | 94,9 | 95,5 | 100,0 | 1 | 0 | 71,4 | 0,0 | 13 z 93 | žlutá | 0,0 | 2,6 |
| 89 | potvrzení (pole, razítko, podpis) / patkové / vybledlé na zažloutlém papíře | 99,6 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 4 z 88 | žlutá | 0,0 | 2,6 |
| 90 | potvrzení (pole, razítko, podpis) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 89 | žlutá | 182,0 | 9,1 |
| 91 | potvrzení (pole, razítko, podpis) / bezpatkové / čistý sken 300 DPI | 99,6 | 95,5 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 87 | žlutá | 0,0 | 2,9 |
| 92 | potvrzení (pole, razítko, podpis) / bezpatkové / 150 DPI, JPEG | 99,6 | 95,5 | 100,0 | 0 | 0 | 85,7 | 100,0 | 1 z 87 | žlutá | 0,0 | 2,5 |
| 93 | potvrzení (pole, razítko, podpis) / bezpatkové / 100 DPI šedě | 90,3 | 92,1 | 94,1 | 0 | 0 | 85,7 | 0,0 | 24 z 96 | červená | 0,0 | 2,4 |
| 94 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 7 z 89 | žlutá | -3,0 | 2,9 |
| 95 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 11° | 99,8 | 97,8 | 100,0 | 0 | 0 | 85,7 | 100,0 | 4 z 88 | žlutá | 11,0 | 3,4 |
| 96 | potvrzení (pole, razítko, podpis) / bezpatkové / na boku (90°) | 99,5 | 93,3 | 100,0 | 0 | 0 | 85,7 | 100,0 | 4 z 86 | žlutá | 268,4 | 5,7 |
| 97 | potvrzení (pole, razítko, podpis) / bezpatkové / foto mobilem | 98,4 | 95,5 | 100,0 | 0 | 0 | 100,0 | 100,0 | 7 z 88 | žlutá | 2,6 | 2,7 |
| 98 | potvrzení (pole, razítko, podpis) / bezpatkové / kopie kopie (černobílá) | 94,0 | 94,4 | 100,0 | 1 | 0 | 85,7 | 0,0 | 9 z 92 | žlutá | 0,0 | 2,6 |
| 99 | potvrzení (pole, razítko, podpis) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 5 z 89 | žlutá | 0,0 | 2,6 |
| 100 | potvrzení (pole, razítko, podpis) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 6 z 89 | žlutá | 182,0 | 8,6 |
