# OCR: měření na zkušebních případech

Případů: 120. Motory: tess. Kontrolní čtení: ano. Doba celého měření: 875 s. Medián doby na stranu: 3,5 s.

Soubor generuje `python tests/ocr_bench.py --out docs/OCR_MERENI.md`; ručně se neupravuje. Výklad je v `docs/OCR.md`.

## Souhrn

| Vše | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| všech případů | 120 | 97,6 | 54,9 | 98,9 | 12 | 11 | 3648 | 92,2 | 81,5 | 41/72/7 | 4,7 |

| Poškození | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| čistý sken 300 DPI | 10 | 99,6 | 98,5 | 100,0 | 0 | 0 | 304 | 98,5 | 100,0 | 3/7/0 | 3,9 |
| 150 DPI, JPEG | 10 | 99,3 | 98,2 | 99,5 | 0 | 0 | 304 | 94,6 | 100,0 | 4/6/0 | 3,2 |
| 100 DPI šedě | 10 | 94,6 | 67,5 | 96,9 | 0 | 4 | 304 | 96,0 | 0,0 | 4/5/1 | 3,1 |
| sklon 3° a šum | 10 | 99,4 | 98,5 | 99,0 | 0 | 1 | 304 | 94,4 | 100,0 | 3/7/0 | 3,8 |
| sklon 11° | 10 | 99,6 | 99,0 | 99,4 | 0 | 0 | 304 | 90,8 | 100,0 | 4/6/0 | 4,3 |
| na boku (90°) | 10 | 99,7 | 99,3 | 100,0 | 0 | 0 | 304 | 96,7 | 100,0 | 4/6/0 | 8,4 |
| foto mobilem | 10 | 98,7 | 96,2 | 99,1 | 0 | 0 | 304 | 95,4 | 100,0 | 4/6/0 | 3,3 |
| kopie kopie (černobílá) | 10 | 97,2 | 94,0 | 96,4 | 11 | 0 | 304 | 79,4 | 0,0 | 3/6/1 | 3,5 |
| vybledlé na zažloutlém papíře | 10 | 99,5 | 98,8 | 99,4 | 0 | 1 | 304 | 94,0 | 89,3 | 4/6/0 | 3,4 |
| vzhůru nohama | 10 | 99,8 | 99,4 | 99,8 | 0 | 0 | 304 | 95,1 | 100,0 | 4/6/0 | 12,9 |
| foto na stole přes okraj | 10 | 95,5 | 88,1 | 99,0 | 1 | 0 | 304 | 89,1 | 92,9 | 2/5/3 | 3,0 |
| foto vložené na šířku (Acrobat) | 10 | 87,9 | 54,9 | 97,7 | 0 | 5 | 304 | 82,1 | 96,4 | 2/6/2 | 3,3 |

| Druh dokumentu | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| zpráva s tabulkou a razítkem | 24 | 98,8 | 94,7 | 98,6 | 0 | 2 | 864 | 92,1 | 79,8 | 0/24/0 | 5,4 |
| laboratorní list (velká tabulka) | 24 | 95,9 | 54,9 | 97,7 | 10 | 4 | 1200 | 84,3 | – | 0/22/2 | 4,8 |
| vyúčtování (tabulka bez linek) | 24 | 99,9 | 99,4 | 100,0 | 0 | 0 | 960 | 99,4 | – | 23/1/0 | 4,2 |
| leták ve dvou sloupcích | 24 | 97,1 | 68,2 | 100,0 | 0 | 0 | 216 | – | – | 18/5/1 | 5,3 |
| potvrzení (pole, razítko, podpis) | 24 | 96,0 | 67,5 | 98,0 | 2 | 5 | 408 | 92,9 | 83,3 | 0/20/4 | 3,7 |

| Písmo | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |
|---|---|---|---|---|---|---|---|---|---|---|---|
| patkové | 60 | 97,0 | 54,9 | 99,2 | 1 | 4 | 1824 | 92,6 | 82,1 | 20/38/2 | 4,6 |
| bezpatkové | 60 | 98,1 | 79,6 | 98,6 | 11 | 7 | 1824 | 91,8 | 81,0 | 21/34/5 | 4,8 |

| Semafor | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % (průměr) | Čísla správně % (nejhorší) | Tiché chyby čísel | Vynechaná čísla | Čísel celkem |
|---|---|---|---|---|---|---|---|---|
| zelená | 41 | 99,7 | 97,1 | 100,0 | 100,0 | 0 | 0 | 1082 |
| žlutá | 72 | 96,9 | 54,9 | 98,8 | 76,5 | 2 | 10 | 2389 |
| červená | 7 | 91,8 | 88,1 | 92,6 | 70,0 | 10 | 1 | 177 |

Chybných slov celkem 358, z toho označených 240 (67,0 %). Chybných čísel 55, z toho označených 43 (78,2 %), tichých 12. Slov přečteno 14026, označeno ke kontrole 579 (4,1 %); z toho čísel 154 (čísel v dokumentech je 3648).

## Všechny případy

| # | Případ | Znaky % | Slova % | Čísla % | Tiché | Vynech. | Tab. řádky % | Razítko % | Ke kontrole (slov) | Semafor | Úhel | s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | zpráva s tabulkou a razítkem / patkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 4,8 |
| 2 | zpráva s tabulkou a razítkem / patkové / 150 DPI, JPEG | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 0,0 | 4,4 |
| 3 | zpráva s tabulkou a razítkem / patkové / 100 DPI šedě | 96,2 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 6 z 143 | žlutá | 0,0 | 3,5 |
| 4 | zpráva s tabulkou a razítkem / patkové / sklon 3° a šum | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | -3,0 | 4,6 |
| 5 | zpráva s tabulkou a razítkem / patkové / sklon 11° | 99,5 | 97,8 | 97,2 | 0 | 0 | 77,8 | 100,0 | 2 z 138 | žlutá | 11,0 | 4,7 |
| 6 | zpráva s tabulkou a razítkem / patkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 138 | žlutá | 268,6 | 8,5 |
| 7 | zpráva s tabulkou a razítkem / patkové / foto mobilem | 99,3 | 97,8 | 97,2 | 0 | 0 | 88,9 | 100,0 | 3 z 138 | žlutá | 0,0 | 4,0 |
| 8 | zpráva s tabulkou a razítkem / patkové / kopie kopie (černobílá) | 96,2 | 99,3 | 100,0 | 0 | 0 | 100,0 | 0,0 | 4 z 142 | žlutá | 0,0 | 4,0 |
| 9 | zpráva s tabulkou a razítkem / patkové / vybledlé na zažloutlém papíře | 99,6 | 98,6 | 100,0 | 0 | 0 | 88,9 | 100,0 | 1 z 138 | žlutá | 0,0 | 3,7 |
| 10 | zpráva s tabulkou a razítkem / patkové / vzhůru nohama | 99,4 | 98,6 | 100,0 | 0 | 0 | 66,7 | 100,0 | 1 z 138 | žlutá | 182,0 | 14,3 |
| 11 | zpráva s tabulkou a razítkem / patkové / foto na stole přes okraj | 99,6 | 98,6 | 100,0 | 0 | 0 | 100,0 | 85,7 | 3 z 138 | žlutá | 0,0 | 3,5 |
| 12 | zpráva s tabulkou a razítkem / patkové / foto vložené na šířku (Acrobat) | 98,7 | 95,0 | 97,2 | 0 | 0 | 88,9 | 85,7 | 5 z 138 | žlutá | 0,8 | 3,7 |
| 13 | zpráva s tabulkou a razítkem / bezpatkové / čistý sken 300 DPI | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 4,6 |
| 14 | zpráva s tabulkou a razítkem / bezpatkové / 150 DPI, JPEG | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 4 z 138 | žlutá | 0,0 | 4,0 |
| 15 | zpráva s tabulkou a razítkem / bezpatkové / 100 DPI šedě | 94,7 | 98,6 | 100,0 | 0 | 0 | 100,0 | 0,0 | 10 z 146 | žlutá | 0,0 | 4,1 |
| 16 | zpráva s tabulkou a razítkem / bezpatkové / sklon 3° a šum | 99,1 | 97,1 | 94,4 | 0 | 1 | 77,8 | 100,0 | 5 z 138 | žlutá | -3,0 | 4,6 |
| 17 | zpráva s tabulkou a razítkem / bezpatkové / sklon 11° | 99,5 | 98,6 | 97,2 | 0 | 0 | 88,9 | 100,0 | 2 z 138 | žlutá | 11,0 | 4,9 |
| 18 | zpráva s tabulkou a razítkem / bezpatkové / na boku (90°) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 268,6 | 8,5 |
| 19 | zpráva s tabulkou a razítkem / bezpatkové / foto mobilem | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 0,0 | 4,0 |
| 20 | zpráva s tabulkou a razítkem / bezpatkové / kopie kopie (černobílá) | 94,9 | 97,1 | 94,4 | 0 | 0 | 77,8 | 0,0 | 10 z 143 | žlutá | 0,0 | 4,2 |
| 21 | zpráva s tabulkou a razítkem / bezpatkové / vybledlé na zažloutlém papíře | 99,3 | 97,8 | 94,4 | 0 | 1 | 77,8 | 57,1 | 3 z 138 | žlutá | 0,0 | 4,1 |
| 22 | zpráva s tabulkou a razítkem / bezpatkové / vzhůru nohama | 99,6 | 98,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 138 | žlutá | 182,0 | 15,3 |
| 23 | zpráva s tabulkou a razítkem / bezpatkové / foto na stole přes okraj | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 85,7 | 7 z 138 | žlutá | 0,0 | 3,6 |
| 24 | zpráva s tabulkou a razítkem / bezpatkové / foto vložené na šířku (Acrobat) | 99,7 | 99,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 138 | žlutá | 0,0 | 3,6 |
| 25 | laboratorní list (velká tabulka) / patkové / čistý sken 300 DPI | 99,2 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 4,1 |
| 26 | laboratorní list (velká tabulka) / patkové / 150 DPI, JPEG | 99,1 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 0,0 | 3,4 |
| 27 | laboratorní list (velká tabulka) / patkové / 100 DPI šedě | 99,5 | 97,7 | 100,0 | 0 | 0 | 100,0 | – | 7 z 128 | žlutá | 0,0 | 3,5 |
| 28 | laboratorní list (velká tabulka) / patkové / sklon 3° a šum | 99,1 | 96,1 | 98,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | -3,0 | 4,4 |
| 29 | laboratorní list (velká tabulka) / patkové / sklon 11° | 99,0 | 95,3 | 100,0 | 0 | 0 | 94,1 | – | 8 z 128 | žlutá | 11,0 | 4,6 |
| 30 | laboratorní list (velká tabulka) / patkové / na boku (90°) | 99,4 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 5 z 128 | žlutá | 268,6 | 7,9 |
| 31 | laboratorní list (velká tabulka) / patkové / foto mobilem | 99,3 | 96,9 | 94,0 | 0 | 0 | 94,1 | – | 9 z 128 | žlutá | 0,0 | 3,4 |
| 32 | laboratorní list (velká tabulka) / patkové / kopie kopie (černobílá) | 99,0 | 93,8 | 100,0 | 0 | 0 | 82,4 | – | 12 z 128 | žlutá | 0,0 | 3,7 |
| 33 | laboratorní list (velká tabulka) / patkové / vybledlé na zažloutlém papíře | 99,3 | 96,9 | 100,0 | 0 | 0 | 100,0 | – | 7 z 128 | žlutá | 0,0 | 3,5 |
| 34 | laboratorní list (velká tabulka) / patkové / vzhůru nohama | 99,7 | 98,4 | 98,0 | 0 | 0 | 100,0 | – | 5 z 128 | žlutá | 182,0 | 12,4 |
| 35 | laboratorní list (velká tabulka) / patkové / foto na stole přes okraj | 95,7 | 89,9 | 100,0 | 0 | 0 | 82,4 | – | 17 z 127 | žlutá | 0,0 | 3,1 |
| 36 | laboratorní list (velká tabulka) / patkové / foto vložené na šířku (Acrobat) | 54,9 | 71,3 | 100,0 | 0 | 0 | 0,0 | – | 14 z 127 | žlutá | 0,6 | 3,5 |
| 37 | laboratorní list (velká tabulka) / bezpatkové / čistý sken 300 DPI | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | 0,0 | 4,4 |
| 38 | laboratorní list (velká tabulka) / bezpatkové / 150 DPI, JPEG | 98,9 | 95,3 | 98,0 | 0 | 0 | 88,2 | – | 6 z 128 | žlutá | 0,0 | 3,4 |
| 39 | laboratorní list (velká tabulka) / bezpatkové / 100 DPI šedě | 98,2 | 93,8 | 98,0 | 0 | 0 | 82,4 | – | 14 z 128 | žlutá | 0,0 | 3,3 |
| 40 | laboratorní list (velká tabulka) / bezpatkové / sklon 3° a šum | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | -3,0 | 3,8 |
| 41 | laboratorní list (velká tabulka) / bezpatkové / sklon 11° | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 4 z 128 | žlutá | 11,0 | 4,8 |
| 42 | laboratorní list (velká tabulka) / bezpatkové / na boku (90°) | 99,3 | 96,9 | 100,0 | 0 | 0 | 94,1 | – | 6 z 128 | žlutá | 268,6 | 8,0 |
| 43 | laboratorní list (velká tabulka) / bezpatkové / foto mobilem | 98,4 | 96,1 | 100,0 | 0 | 0 | 94,1 | – | 9 z 128 | žlutá | 0,0 | 3,4 |
| 44 | laboratorní list (velká tabulka) / bezpatkové / kopie kopie (černobílá) | 94,4 | 75,2 | 70,0 | 9 | 0 | 17,6 | – | 25 z 129 | červená | 0,0 | 3,8 |
| 45 | laboratorní list (velká tabulka) / bezpatkové / vybledlé na zažloutlém papíře | 99,5 | 97,7 | 100,0 | 0 | 0 | 100,0 | – | 5 z 128 | žlutá | 0,0 | 3,5 |
| 46 | laboratorní list (velká tabulka) / bezpatkové / vzhůru nohama | 99,4 | 98,4 | 100,0 | 0 | 0 | 94,1 | – | 3 z 128 | žlutá | 182,0 | 12,5 |
| 47 | laboratorní list (velká tabulka) / bezpatkové / foto na stole přes okraj | 93,2 | 87,6 | 96,0 | 1 | 0 | 58,8 | – | 21 z 127 | červená | 0,0 | 2,9 |
| 48 | laboratorní list (velká tabulka) / bezpatkové / foto vložené na šířku (Acrobat) | 79,6 | 76,7 | 92,0 | 0 | 4 | 82,4 | – | 11 z 103 | žlutá | -0,4 | 3,4 |
| 49 | vyúčtování (tabulka bez linek) / patkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,8 |
| 50 | vyúčtování (tabulka bez linek) / patkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,2 |
| 51 | vyúčtování (tabulka bez linek) / patkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,8 |
| 52 | vyúčtování (tabulka bez linek) / patkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -3,0 | 3,5 |
| 53 | vyúčtování (tabulka bez linek) / patkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 11,0 | 4,1 |
| 54 | vyúčtování (tabulka bez linek) / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 5,2 |
| 55 | vyúčtování (tabulka bez linek) / patkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,3 |
| 56 | vyúčtování (tabulka bez linek) / patkové / kopie kopie (černobílá) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,4 |
| 57 | vyúčtování (tabulka bez linek) / patkové / vybledlé na zažloutlém papíře | 99,7 | 98,3 | 100,0 | 0 | 0 | 85,7 | – | 0 z 121 | zelená | 0,0 | 3,5 |
| 58 | vyúčtování (tabulka bez linek) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 9,3 |
| 59 | vyúčtování (tabulka bez linek) / patkové / foto na stole přes okraj | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,6 |
| 60 | vyúčtování (tabulka bez linek) / patkové / foto vložené na šířku (Acrobat) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,6 | 3,2 |
| 61 | vyúčtování (tabulka bez linek) / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,8 |
| 62 | vyúčtování (tabulka bez linek) / bezpatkové / 150 DPI, JPEG | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,1 |
| 63 | vyúčtování (tabulka bez linek) / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,0 |
| 64 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -3,0 | 4,0 |
| 65 | vyúčtování (tabulka bez linek) / bezpatkové / sklon 11° | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 1 z 121 | zelená | 11,0 | 4,7 |
| 66 | vyúčtování (tabulka bez linek) / bezpatkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 268,6 | 6,0 |
| 67 | vyúčtování (tabulka bez linek) / bezpatkové / foto mobilem | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,2 |
| 68 | vyúčtování (tabulka bez linek) / bezpatkové / kopie kopie (černobílá) | 99,6 | 99,2 | 100,0 | 0 | 0 | 100,0 | – | 3 z 121 | žlutá | 0,0 | 3,7 |
| 69 | vyúčtování (tabulka bez linek) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 3,5 |
| 70 | vyúčtování (tabulka bez linek) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 182,0 | 10,5 |
| 71 | vyúčtování (tabulka bez linek) / bezpatkové / foto na stole přes okraj | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | 0,0 | 2,8 |
| 72 | vyúčtování (tabulka bez linek) / bezpatkové / foto vložené na šířku (Acrobat) | 99,4 | 99,2 | 100,0 | 0 | 0 | 100,0 | – | 0 z 121 | zelená | -0,6 | 3,8 |
| 73 | leták ve dvou sloupcích / patkové / čistý sken 300 DPI | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | 0,0 | 3,2 |
| 74 | leták ve dvou sloupcích / patkové / 150 DPI, JPEG | 98,2 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 114 | zelená | 0,0 | 2,7 |
| 75 | leták ve dvou sloupcích / patkové / 100 DPI šedě | 99,4 | 100,0 | 100,0 | 0 | 0 | – | – | 2 z 112 | zelená | 0,0 | 2,7 |
| 76 | leták ve dvou sloupcích / patkové / sklon 3° a šum | 98,5 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 114 | žlutá | -3,0 | 3,5 |
| 77 | leták ve dvou sloupcích / patkové / sklon 11° | 99,5 | 99,1 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 11,0 | 3,9 |
| 78 | leták ve dvou sloupcích / patkové / na boku (90°) | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 0 z 110 | zelená | 268,4 | 15,0 |
| 79 | leták ve dvou sloupcích / patkové / foto mobilem | 97,1 | 94,5 | 100,0 | 0 | 0 | – | – | 3 z 109 | zelená | 0,0 | 3,1 |
| 80 | leták ve dvou sloupcích / patkové / kopie kopie (černobílá) | 99,2 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 111 | zelená | 0,0 | 3,0 |
| 81 | leták ve dvou sloupcích / patkové / vybledlé na zažloutlém papíře | 98,8 | 98,2 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 0,0 | 3,3 |
| 82 | leták ve dvou sloupcích / patkové / vzhůru nohama | 99,7 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | 182,0 | 16,6 |
| 83 | leták ve dvou sloupcích / patkové / foto na stole přes okraj | 91,3 | 88,2 | 100,0 | 0 | 0 | – | – | 20 z 108 | červená | 0,0 | 2,7 |
| 84 | leták ve dvou sloupcích / patkové / foto vložené na šířku (Acrobat) | 68,2 | 76,4 | 100,0 | 0 | 0 | – | – | 8 z 109 | žlutá | 0,0 | 2,9 |
| 85 | leták ve dvou sloupcích / bezpatkové / čistý sken 300 DPI | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 0,0 | 3,6 |
| 86 | leták ve dvou sloupcích / bezpatkové / 150 DPI, JPEG | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 3 z 110 | zelená | 0,0 | 2,6 |
| 87 | leták ve dvou sloupcích / bezpatkové / 100 DPI šedě | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 3,0 |
| 88 | leták ve dvou sloupcích / bezpatkové / sklon 3° a šum | 99,1 | 98,2 | 100,0 | 0 | 0 | – | – | 1 z 109 | zelená | -3,0 | 3,5 |
| 89 | leták ve dvou sloupcích / bezpatkové / sklon 11° | 99,7 | 99,1 | 100,0 | 0 | 0 | – | – | 2 z 110 | zelená | 11,0 | 4,5 |
| 90 | leták ve dvou sloupcích / bezpatkové / na boku (90°) | 99,4 | 99,1 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 268,4 | 13,1 |
| 91 | leták ve dvou sloupcích / bezpatkové / foto mobilem | 98,2 | 98,2 | 100,0 | 0 | 0 | – | – | 2 z 109 | zelená | 0,0 | 2,7 |
| 92 | leták ve dvou sloupcích / bezpatkové / kopie kopie (černobílá) | 99,8 | 99,1 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 3,3 |
| 93 | leták ve dvou sloupcích / bezpatkové / vybledlé na zažloutlém papíře | 99,2 | 97,3 | 100,0 | 0 | 0 | – | – | 4 z 110 | zelená | 0,0 | 3,3 |
| 94 | leták ve dvou sloupcích / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | – | – | 1 z 110 | zelená | 182,0 | 19,4 |
| 95 | leták ve dvou sloupcích / bezpatkové / foto na stole přes okraj | 94,0 | 90,0 | 100,0 | 0 | 0 | – | – | 8 z 108 | žlutá | 0,0 | 3,0 |
| 96 | leták ve dvou sloupcích / bezpatkové / foto vložené na šířku (Acrobat) | 93,2 | 90,9 | 100,0 | 0 | 0 | – | – | 11 z 108 | žlutá | 0,0 | 3,3 |
| 97 | potvrzení (pole, razítko, podpis) / patkové / čistý sken 300 DPI | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 88 | žlutá | 0,0 | 3,3 |
| 98 | potvrzení (pole, razítko, podpis) / patkové / 150 DPI, JPEG | 99,3 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 88 | žlutá | 0,0 | 2,6 |
| 99 | potvrzení (pole, razítko, podpis) / patkové / 100 DPI šedě | 67,5 | 65,2 | 76,5 | 0 | 4 | 100,0 | 0,0 | 5 z 66 | žlutá | 0,0 | 2,1 |
| 100 | potvrzení (pole, razítko, podpis) / patkové / sklon 3° a šum | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | -3,0 | 3,0 |
| 101 | potvrzení (pole, razítko, podpis) / patkové / sklon 11° | 99,3 | 94,4 | 100,0 | 0 | 0 | 85,7 | 100,0 | 2 z 87 | žlutá | 11,0 | 3,6 |
| 102 | potvrzení (pole, razítko, podpis) / patkové / na boku (90°) | 99,8 | 97,8 | 100,0 | 0 | 0 | 100,0 | 100,0 | 1 z 88 | žlutá | 268,4 | 5,6 |
| 103 | potvrzení (pole, razítko, podpis) / patkové / foto mobilem | 96,2 | 93,3 | 100,0 | 0 | 0 | 100,0 | 100,0 | 5 z 87 | žlutá | 0,0 | 3,0 |
| 104 | potvrzení (pole, razítko, podpis) / patkové / kopie kopie (černobílá) | 94,9 | 95,5 | 100,0 | 1 | 0 | 71,4 | 0,0 | 13 z 93 | žlutá | 0,0 | 2,9 |
| 105 | potvrzení (pole, razítko, podpis) / patkové / vybledlé na zažloutlém papíře | 99,6 | 96,6 | 100,0 | 0 | 0 | 100,0 | 100,0 | 4 z 88 | žlutá | 0,0 | 2,6 |
| 106 | potvrzení (pole, razítko, podpis) / patkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 3 z 89 | žlutá | 182,0 | 9,6 |
| 107 | potvrzení (pole, razítko, podpis) / patkové / foto na stole přes okraj | 93,7 | 88,8 | 94,1 | 0 | 0 | 85,7 | 100,0 | 9 z 87 | žlutá | 0,0 | 2,9 |
| 108 | potvrzení (pole, razítko, podpis) / patkové / foto vložené na šířku (Acrobat) | 93,5 | 86,5 | 100,0 | 0 | 0 | 85,7 | 100,0 | 25 z 87 | červená | 0,0 | 2,6 |
| 109 | potvrzení (pole, razítko, podpis) / bezpatkové / čistý sken 300 DPI | 99,6 | 95,5 | 100,0 | 0 | 0 | 100,0 | 100,0 | 2 z 87 | žlutá | 0,0 | 3,5 |
| 110 | potvrzení (pole, razítko, podpis) / bezpatkové / 150 DPI, JPEG | 99,6 | 95,5 | 100,0 | 0 | 0 | 85,7 | 100,0 | 1 z 87 | žlutá | 0,0 | 2,8 |
| 111 | potvrzení (pole, razítko, podpis) / bezpatkové / 100 DPI šedě | 90,3 | 92,1 | 94,1 | 0 | 0 | 85,7 | 0,0 | 24 z 96 | červená | 0,0 | 2,6 |
| 112 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 3° a šum | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 7 z 89 | žlutá | -3,0 | 3,1 |
| 113 | potvrzení (pole, razítko, podpis) / bezpatkové / sklon 11° | 99,8 | 97,8 | 100,0 | 0 | 0 | 85,7 | 100,0 | 4 z 88 | žlutá | 11,0 | 3,6 |
| 114 | potvrzení (pole, razítko, podpis) / bezpatkové / na boku (90°) | 99,5 | 93,3 | 100,0 | 0 | 0 | 85,7 | 100,0 | 4 z 86 | žlutá | 268,4 | 6,2 |
| 115 | potvrzení (pole, razítko, podpis) / bezpatkové / foto mobilem | 98,7 | 92,1 | 100,0 | 0 | 0 | 85,7 | 100,0 | 6 z 86 | žlutá | 0,0 | 2,9 |
| 116 | potvrzení (pole, razítko, podpis) / bezpatkové / kopie kopie (černobílá) | 94,0 | 94,4 | 100,0 | 1 | 0 | 85,7 | 0,0 | 9 z 92 | žlutá | 0,0 | 2,8 |
| 117 | potvrzení (pole, razítko, podpis) / bezpatkové / vybledlé na zažloutlém papíře | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 5 z 89 | žlutá | 0,0 | 2,8 |
| 118 | potvrzení (pole, razítko, podpis) / bezpatkové / vzhůru nohama | 100,0 | 100,0 | 100,0 | 0 | 0 | 100,0 | 100,0 | 6 z 89 | žlutá | 182,0 | 9,0 |
| 119 | potvrzení (pole, razítko, podpis) / bezpatkové / foto na stole přes okraj | 88,1 | 82,0 | 100,0 | 0 | 0 | 85,7 | 100,0 | 15 z 87 | červená | 0,0 | 3,2 |
| 120 | potvrzení (pole, razítko, podpis) / bezpatkové / foto vložené na šířku (Acrobat) | 91,7 | 84,3 | 88,2 | 0 | 1 | 100,0 | 100,0 | 26 z 87 | červená | 0,0 | 3,3 |
