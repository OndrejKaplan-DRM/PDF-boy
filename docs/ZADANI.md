# Zadání (doslova, 2026-12-07)

Zadání napsal Ondřej; níže je beze změny. Pod ním jeho odpovědi na čtyři upřesňující otázky.

```text
Ahoj Kristíno, štve mě, že nemám pořádný software na čtení a práci s PDF. Chci vlastní přenosnou appku pro Windows – takového „malého PDF ninju“: čte rychle jako SumatraPDF a z velkých programů (Acrobat, PDF-XChange, Foxit, PDFsam, PDF24, LibreOffice Draw) umí to, co se v praxi opravdu používá. Je to sourozenec PicsVieweru (https://github.com/OndrejKaplan-DRM/PicsViewer, staví ho souběžná sešna) – nakoukni do jeho repa a převezmi, co se osvědčilo (technika, sestavení pro Windows, vzhled, zkratky, formát nastavení). Neblokuj se na něm, appky musí běžet nezávisle.

REPO (plná kontrola a moc): https://github.com/OndrejKaplan-DRM/PDF-boy
Repo je veřejné → žádná skutečná PDF, jména ani cesty z mého počítače. Zkušební PDF si vygeneruj.

K ČEMU TO BUDE (use casy, od nejčastějších)
1. Rychle otevřít a číst PDF, víc dokumentů v záložkách, proklikat celou složku PDF (další/předchozí soubor, náhled 1. strany + info).
2. Sestavit balík dokumentace: sloučit, rozdělit, přeskládat, otočit, smazat a vytáhnout stránky; vyměnit stránku za sken podepsané strany; vložit obrázek jako stránku.
3. Zmenšit PDF pod limit velikosti (portály, e-mail) – volba cílové velikosti v MB, náhled kvality předem.
4. Zkontrolovat a vyčistit metadata před odesláním (autor, název, program, data).
5. Najít text v dokumentu i ve všech PDF ve složce.
6. Porovnat dvě verze dokumentu (rozdíl textu + vizuální překryv).
7. Dopsat text do formuláře, který není formulář („psací stroj“), vyplnit skutečný formulář, vložit obrázek podpisu nebo razítka, zvýraznit, okomentovat.
8. Ověřit elektronický podpis: kdo, kdy, platnost, zda se dokument po podpisu změnil.
9. Sken → prohledávatelné PDF (OCR česky + anglicky).
10. Začernit osobní údaje tak, aby nešly obnovit.
11. Převody: PDF ↔ obrázky, PDF → text; Word/Excel → PDF jen když je v počítači LibreOffice nebo MS Office (jinak funkci skryj).
12. Tisk: rozsah, měřítko, oboustranně, víc stran na list.

TVRDÉ ZÁSADY (bez výjimek)
- Přenosnost: jedna složka + pár podsložek, žádná instalace, žádná admin práva, nastavení v souborech ve složce appky. Přiřazení k .pdf jen volitelně, jen pro uživatele a vratně.
- Offline: žádná síť, telemetrie ani aktualizace. Dokumenty neopouštějí počítač.
- Originál je svatý: výchozí je „uložit jako kopii“; přepis jen po potvrzení, se zálohou a atomickým zápisem. Krok zpět u všech stránkových operací.
- Podepsané PDF: poznáš ho a před operací, která podpis zneplatní, varuješ. Poznámky ukládej přírůstkově, kde to jde.
- Začernění obsah opravdu odstraní; po uložení sama ověř, že text nejde vytáhnout. Bílý obdélník přes text není začernění – ať to appka uživateli říká.
- Rychlost je funkce, měř ji testem: start do 1 s (studený do 2 s), první stránka do 0,3 s, plynulé rolování 500 stran, 300MB sken appku neshodí. Vykreslování na pozadí, mezipaměť, líné načítání.
- Cílový stroj: Lenovo T460, 8 GB RAM, integrovaná grafika, 1920×1080 při měřítku 125 % → ostré písmo i při škálování.
- Odolnost: poškozené PDF, heslo, 5000 stran, formát A0, diakritika a dlouhé cesty, síťový disk, soubor otevřený jinde.

OVLÁDÁNÍ A VZHLED
- Konzervativní, hustý, technický vzhled ve stylu Total Commanderu / WinXP. Žádné pásy karet, žádné animace.
- Vlevo panel: Stránky (miniatury) / Záložky / Poznámky / Hledání / Složka. Dole stavový řádek: strana X/Y, zoom, rozměr strany v mm, velikost souboru, verze PDF, příznaky (podepsáno, zamčeno, sken).
- Organizér stránek: mřížka miniatur přes celé okno, výběr víc stran, přetažením přesun, Del smazat, R otočit; přetažení dalšího PDF = sloučit, obrázku = nová strana.
- Klávesnice především: šipky, PgUp/PgDn, Home/End, mezerník = další obrazovka, Ctrl+G strana, Ctrl+F / F3 hledání, +/− zoom, Ctrl+0/1/2 celá strana / 100 % / šířka, Alt+←/→ zpět a vpřed v historii skoků, Ctrl+PgUp/PgDn předchozí/další PDF ve složce, Alt+Enter vlastnosti, F11 celá obrazovka. Zkratky přemapovatelné a kde to jde shodné s PicsViewerem.
- Příkazová paleta (jedna zkratka, píšu název funkce) – tím zanoříš méně časté funkce, a přesto je najdu.
- Rozmazluj mě: pamatuj si u každého souboru stranu a zoom, obnov poslední relaci, oblíbené složky a nedávné soubory, soubor nezamykej a po změně na disku ho sama načti znovu, výřez oblasti do schránky jako obrázek, kopírování cesty, otevření umístění, přetahování souborů do okna, tmavý/sépiový režim čtení.
- Total Commander: appka bere cestu jako argument, startuje okamžitě a běží v jedné instanci (další soubor = nová záložka), aby šla nastavit jako prohlížeč na F3. K tomu příkazová řádka pro dávky (sloučit, rozdělit, zmenšit, OCR nad složkou).
- Konfigurace oken, panelů a zobrazení se ukládá; víc pojmenovaných rozložení zanoř.

INFO OKNO (technický rentgen dokumentu)
Cesta, velikost, atributy, verze PDF, počet a rozměry stran (i smíšené), tvůrce a program, data, zabezpečení a oprávnění, podpisy, fonty (vložené / nevložené), obrázky (počet, DPI, komprese), textová vrstva vs. sken, příznak PDF/A, přílohy, formulářová pole, JavaScript uvnitř a rozpad „co v souboru zabírá místo“.

PRIORITY
- P1 – musí být dokonalé: čtení a navigace, hledání, info okno, organizér stránek a stránkové operace, tisk, PDF ↔ obrázky, zmenšení, metadata, hesla (odemknout se znalostí hesla, zamknout).
- P2: poznámky a zvýraznění, psací stroj, formuláře, obrázek podpisu a razítka, úprava záložek, hledání ve složce, porovnání verzí, ověření podpisů.
- P3 – zanořené: OCR, začernění, vodoznak, číslování stran, záhlaví a zápatí, ořez stran, brožura, kontrola PDF/A, dávky.
- Mimo rozsah (neslibuj, nedělej napůl): plná úprava textu s přetékáním odstavců, PDF → Word se zachováním vzhledu, návrhář formulářů, podepisování certifikátem. Místo úpravy textu nabídni „malou opravu“: překrýt a přepsat, s jasným upozorněním, co to dělá.
Raději méně funkcí, které hrají perfektně, než všechno napůl.

TECHNIKA A TESTOVÁNÍ
- Techniku vyber sama podle měření (start, rychlost vykreslení, velikost složky) a zdůvodni. Výchozí kandidát: stejný základ jako PicsViewer + jádro MuPDF nebo PDFium. Pohlídej licence knihoven (MuPDF/PyMuPDF je AGPL) a zapiš je do repa.
- Ty běžíš na Linuxu, já na Windows: odděl jádro (operace nad PDF) od okna a jádro pokryj automatickými testy na vygenerovaných PDF (text, sken, formulář, podepsané, zaheslované, poškozené, 1000+ stran, A0, diakritika, přílohy). Přenosnou složku sestavuj a kouřově testuj na Windows přes GitHub Actions; výsledek chci jako zip, který jen rozbalím. Dej přednost rozbalené složce před jedním samorozbalovacím exe (pomalý start, dráždí antiviry).
- Každou operaci ověř: počet stran, zachovaný text, velikost, metadata, začernění nevytáhnutelné, varování u podpisu.
- Při předání napiš poctivě, co bylo ověřeno na Windows, co jen na Linuxu a co vůbec.

POSTUP
- Buď samostatná, rozhoduj a rozhodnutí zapisuj; ptej se jen na věci, které nejdou vrátit. Chci to sfouknout rychle.
- Nejdřív si udělej List funkcí, List operací a List use casů a podívej se, co uživatelé u PDF programů chválí a na co nadávají; co se dá převzít, převezmi a odzkoušej, že to dobře hraje.
- Etapy, každá končí sestavením, které si můžu pustit: E0 kostra + sestavení pro Windows, E1 čtečka, E2 organizér a operace P1, E3 P2, E4 P3.
- Paměť sešny do repa: toto zadání doslova, funkce, operace, use casy, rozhodnutí, stav a předávka, deník pokusů – ať se v tom vyznáme i za pět sešen.

Appka je jen pro mě, ne pro komerci. Moje preference znáš. Přemýšlej dopředu i za mě.

Aplikuj:
/sw-standardy
(standardy vznikly pro webové appky a hry – použij, co dává smysl pro desktopový nástroj, zbytek zapiš jako výjimku)
```

## Upřesnění od Ondřeje (2026-12-07)

1. Use casy 1–12: **OK**.
2. Cílový stroj: **Lenovo T460, Windows, s administrátorskými právy** (aplikace je přesto přenosná a admin práva nepotřebuje).
3. Podepisování certifikátem: **(a) stačí ověřování**, podepisovat se nebude.
4. Repo `PDF-boy` **zůstává veřejné**; aplikace je pro nepracovní věci. Do repa nepatří žádná skutečná PDF.

## Upřesnění od Ondřeje (2026-12-08 večer, snímky Acrobat Readeru „Všechny nástroje“, „Nabídka“, úvodní stránka)

Doslova (výběr): „Co u mě rezonuje je nabídka a náhledy posledních souborů a možnost je vymazat. Co u mě nerezonuje jsou reklamy,
příliš odsazené řádky textu, které působí na displeji Lenovo T460 bizarně – Chci o 50% vyšší kompaktnost textu… Dál u mě nerezonuje,
jak Adobe pořád nástroje podbízí. Mám rád pár panelů ikon, ale nemám rád vlezlou nabídku takovýchto widgetů, pokud se sám nepídím.
… takové widgety dej buď do nějaké záložky či panelu – panely si mile rád proklikám. Na očích chci mít jen to „urgentní“ a OCR…“

Z toho pravidla pro další vývoj vzhledu:
1. **Hustota:** řádky nabídek, seznamů a panelů o polovinu hustší než v Acrobatu (výška položky ≈ 2/3 Acrobatu); měřit na snímku
   1920 × 1080 při 125 % (T460), ne odhadem.
2. **Nic se nepodbízí:** žádné „doporučené nástroje“, dlaždice ani výzvy na úvodní stránce či v okně. Přehled nástrojů jen v záložce
   nebo panelu, který si otevře sám („Všechny nástroje“ v levém pruhu).
3. **Na očích jen urgentní a OCR:** horní lišta (Otevřít, Uložit, Tisk, Zpět/Znovu, Export, OCR), lišta F2–F10, stavový řádek.
4. **Úvodní stránka:** poslední soubory s náhledy (mřížka i seznam), mazání jednoho i všech; bez reklam a nabídek.

Výběr z nástrojů Acrobatu (rozhodla Kristína za Ondřeje, 2026-12-08) – podle use casů 1–12, bez práce s certifikáty a bez tiskové produkce:

| Nástroj Acrobatu | PDF-boy | Rozhodnutí |
|---|---|---|
| Přidávat poznámky, Uspořádat stránky, Sloučit, Redigovat (začernit), Ochrana (heslo), Komprimovat, Skenování a OCR, Porovnání souborů, Exportovat (text, obrázky) | má | nechat, jen sjednotit vzhled |
| Vyplnit a podepsat (text, křížek, fajfka, tečka, uložený podpis jako obrázek – bez certifikátu) | částečně | **ano**, další verze |
| Přidat razítko (Schváleno, Koncept, datum, vlastní obrázek) | ne | **ano** |
| Upravit PDF – jen přidat text, obrázek, odkaz, vodoznak, záhlaví/zápatí, číslování stran | částečně | **ano** (bez přetékání odstavců) |
| Vytvořit PDF (z obrázků, Word/Excel přes LibreOffice, pokud je nainstalovaný) | jádro má | **ano**, příkaz v okně |
| Úvodní stránka s náhledy posledních souborů | seznam bez náhledů | **ano**, priorita |
| Použít certifikát, Připravit formulář, Měření objektů, Tisková produkce, Standardy PDF/A, Akce s průvodcem, Usnadnění přístupu, Přidat média, Index vyhledávání, JavaScript, Vlastní nástroj | — | **ne** (mimo jeho use casy; PDF/A jen čtení v Info) |

## Zadání od Ondřeje (2026-12-08 19:58): převod skenu do Wordu a Excelu, Průzkumník

Doslova (výběr): „umožnit otevřít špatně ofocený scan *.pdf nebo *.jpg a udělat z něj *.docx … a být připraven na nejčastější prvky:
tabulky, automatické tvary, razítka, podpisy… Většina programů to nějak podělá. Word to umí tak nějak napůl, stejně tak LibreOffice…
Nemuselo by to být dokonalé, ale funkční. Stačilo by se zaměřit na to, v čem tradiční software chybuje. Bývají to často tabulky a velké
množství nepřesných znaků… zaměřit se na správné rozložení sloupců a řádků, správné odsazení (počet tabelátorů) a možnost kompatibilní
úpravy následně ve Wordu tak, aby se tam nevyskytovaly nějaké invalidní znaky, s kterými Word nebo případně Excel bojuje. Udělat takovou
primitivní dokonalost… vyfotím si tabulku a ty mi jí hodíš z obrázku nebo PDFka s možností exportu do Wordu a Excelu.“

„PDF-boy by měl speciální okno, u kterého by bylo zřejmé, že se jedná o jakési ‚provizórium‘ … nadstavbou… Jiné pozadí, třeba lehce šedé,
okno s výrazně odlišným layoutem … Bylo by umožněno základní formátování, pár druhů písma, zarovnání a práce s tabulkami. Bylo by jasné,
kde je text a kde už začíná nějaká tabulka… Proběhla by automatická kontrola (například, pokud by systém detekoval 30 tabulek na jedné
stránce, asi je něco špatně; pokud by sloupce a řádky nedávaly žádný smysl … možná se nejedná o tabulku, ale jen oddělení dvou paragrafů
textu vodorovnou linií). Obsahuje text sloupečky? Jak by interpretoval vědecký článek? Konverze textu z PDF do Docx často naráží třeba
na to, že řádky textu končí znakem ‚enter‘ a ruší spojitý text…“

„A PDF-boy by měl umět zobrazovat také strom souborů a náhledy všech (s filtrem PDF), podobně jako to máme u PicsVieweru. Tato funkce by
měla ikonku v hlavním panelu… Byl by to takový ‚Průzkumník‘ – funkci můžeš hodně okopírovat z PicsVieweru… Snaž se ale držet ten čistý
design, který máš teď.“

## Upřesnění od Ondřeje po zkoušce 0.8.0 (2026-12-12 23:26–23:57, tři hlasové zprávy a volby „1a 2a 3abd 4a“)

Celkově: „smíšené pocity, ale naděje… teď by to chtělo správně dotáhnout“. Volby: 1a převod skenů a fotek přes OCR-boy bez okna,
2a OpenCV a numpy nechat, dokud to nebude vyzkoušené, 3b dál v sadě ano, 3c vzhled je v pořádku, 3d Průzkumník „určitě ano“,
4a předávka v repu a navíc do sešny.

Co se líbí: červená čára při rozpoznávání („v tu chvíli já vím, že se něco děje“); okno převodu do Wordu a Excelu („velmi hezký,
takový simple instrument, takhle přesně se mi to líbí… jak tam potom i máš označení“); text po OCR jde označovat.

Co vytkl (pořadí podle jeho důrazu):

1. **Převod jde jen poprvé** – „to je to hlavní… ono se to okno neotevře vždycky. Mě to nechá v podstatě jenom při prvním spuštění
   udělat ten export do toho Excelu a Wordu. S druhým souborem už to nejde… měla bys počítat s tím, že ten uživatel tu akci zopakuje
   několikrát. Vyzkoušej to i opakovaně… jestli se tam ty věci budou hromadit, nebo jestli ho vybídneš, aby ten soubor laskavě uložil,
   je mi to jedno, ale musíš to mít ošetřené.“
2. **Výsledek OCR nedává kontrolu** – okno „přečteno, obraz, jiné čtení, proč… není žádná možnost pro uživatele do toho zasáhnout.
   Já bych si tady doplnil, že tam je desetinná čárka místo tečky, nebo potvrdil nějakou tu variantu“. Chce projít nejistá místa jako
   při nahrazování ve Wordu: „je to 22 míst k opravení… uživatel si to odkliká, buď ty změny přijme, nepřijme, nebo si to opraví“.
3. **Tlačítka výsledku OCR matou** – „dám Otevřít kopii s textem, tak to se mi neotevře nic… Zobrazit soubory ve složce: tady není
   ani žádná notifikace, že sis ty soubory uložila“.
4. **Konečný výsledek má být Word**, ne PDF s vrstvou – „když v ní jsou chyby, tak to mi je vlastně na prd… finální výsledek by měl
   být Word se stejným textem, stejným rozložením textu i formátováním“; nejistá místa v něm označená, „měj tam několik různých barev
   jako značek podle těch nejistot, co už odsouhlasil uživatel“, a „aby bylo možné dotrekovat, jaká úroveň té jistoty to byla předtím“.
5. **Obrázek s textem** – „dal jsem tam obrázek s vyfoceným textem a ten text to nerozpoznalo, pak jsem dal ten stejný obrázek ve formě
   PDF a ten text to identifikovalo… abys přemýšlela za něho: hází grafiku, není to grafika s textem? a automaticky spustila to OCR“,
   s hláškou, že to není PDF, ale že ho načte i tak.
6. **Vždy ukázat, co se děje** – „aby ten člověk měl vždycky perfektní kontrolu a orientaci, viděl přesně, co se děje a proč… klidně
   to může trvat déle… i kdyby ten tool trval o 60 procent déle, mně to nevadí, když budu přesně vidět, co dělá“. Řada Boy má být
   „poměrně blbuvzdorná“.
7. **Písmo ve výstupu** – „vrací se různé velikosti textu, různé typy fontu. Lidi používají jenom několik málo typů fontu a řádkování
   (10, 12), tohle předvídej… nechytej se délky slov, koukej, jak vysoké jsou řádky a písmena; kolik znaků se vejde na řádek, to ti
   napoví o velikosti písma mnohem víc“.
8. **Převod je schovaný** – „ty to tam máš, akorát to máš schovaný: Nástroje → Převést do Wordu a Excelu… to OCR nebo export možná
   někam schovej, nebo to s tím sluč“ (export spojeného PDF může zůstat).
9. Text zkopírovaný z kopie po OCR do Wordu „vypadá úplně rozsypaně… ani správný formát, ani správný text“; něco nejde označit.
10. Klidně pustit „ten další program z té řady Boy… třeba ve vnořeném okně“.

Nejisté místo přepisu (i s větším modelem): „může se [opravovat?] v tabulce“ u procházení nejistot.

## Volby od Ondřeje (2026-12-17 13:13): „1a 2a 3a 4a 5a 6a 7a 8a / Vyslovne ANO“

Odpověď na osm voleb ze závěrečné zprávy 2026-12-13 (doslova výše v nadpisu). Co která znamená:

| Volba | Otázka | Co vybral |
|---|---|---|
| 1a | viditelnost repa OCR | hned soukromé |
| 2a | viditelnost repa PDF-boy | soukromé (ne nové repo s vyčištěnou historií) |
| 3a | viditelnost repa STANDARDS | soukromé |
| 4a | kdo opraví repo OCR | sešna OCR-boy podle soukromého seznamu (ne tato sešna; repo OCR tu zůstává jen ke čtení) |
| 5a | okna převodu | samostatná okna jako teď (ne záložky v jednom okně) |
| 6a | jedno tlačítko „Přečíst sken“ (přečte, ukáže kontrolu, uloží Word) | ano |
| 7a | opravy z kontroly zapsat i do textu kopie PDF | ano, později |
| 8a | pořadí dalších kroků | nejdřív sloučení přetažením a kopírování stran mezi záložkami (3b), pak Průzkumník (3d) |

„Vyslovne ANO“: výslovný souhlas jsem žádala jen pro varianty 2b a 4b (zápis do repa OCR, nové repo s vyčištěnou historií).
Vybral 2a a 4a, takže ANO beru jako potvrzení voleb, ne jako pokyn zapisovat do repa OCR. Viditelnost rep přepíná Ondřej
na GitHubu (Settings → General → Danger Zone → Change visibility): sandbox nastavení repa měnit nesmí.
