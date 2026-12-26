# Změny

## 0.21.2 – 2026-12-26 (pruh z hledání, posunutá písmena)

- „Začernit všechny nálezy“ už nezakryje kus slova o řádek výš nebo níž. Stávalo se to v 0.21.0, když tam bylo spojené „fi“ nebo „fl“.
- Když má dokument kreslené a vložené písmo stejného jména, slova posunutá opravou textu si nechají svoje písmena.
- Zkopírovaný text, který čeká na začernění, schová i druhou polovinu spojeného „fi“.

## 0.21.1 – 2026-12-26 (pád při ukládání začerněného PDF)

- Program už nespadne při ukládání začerněného PDF, ve kterém je kreslené písmo bez vlastních zdrojů. Taková písma píše Chrome, pdfTeX
  a Ghostscript. Chyba byla jen v 0.21.0; originál se při ní nepoškodil, protože se ukládá přes dočasný soubor.

## 0.21.0 – 2026-12-26 (oprava celého odstavce, začernění na skenech a v těsném řádkování)

**Oprava textu zvládne celý odstavec.** Klávesa E nebo pravé tlačítko otevře odstavec, na který klikneš, a po změně délky se řádky
zalomí znovu. Slova, kterých se oprava netýká, zůstanou ve svém písmu a posunou se jen tam, kde musí. V tabulce, v adrese a v nadpisu
opravuje program dál jen řádek a u odstavce si můžeš vybrat obojí. Odkazy, zvýraznění, podtržení a přeškrtnutí jdou se slovy, ke kterým
patří; dřív odkaz nad opraveným řádkem zmizel a zvýraznění zůstalo nad cizím slovem. **Koho se to týká:** řádků opravených ve verzích
0.14.0 až 0.20.0, na kterých ležel odkaz nebo zvýraznění.

**Oprava textu se nikdy nevytiskne přes jiný text.** Delší znění se dřív vytisklo přes sousední sloupec nebo přes text pod sebou, bílý
nápis na barevné ploše pokračoval bíle na bílém papíru a na přečteném skenu se nové slovo vytisklo přes původní. Teď se delší řádek
nejdřív o něco stáhne. Když se ani tak nevejde, program to řekne, stranu nechá, jak byla, a napsaný text ti zůstane v okně. Text, který
je jen v obrázku (sken), zatím opravit nejde a program řekne proč.

**Opravený řádek vypadá jako předtím.** Posunutá slova si drží vlastní písmo, šířku i mezery; dřív dostala v souborech z CorelDRAW a
z některých tiskáren jen podobné písmo, slova se spojeným „fi“ se rozpadla („dif f erence“) a zúžený text byl po každé další opravě
o kus nižší. Opravený řádek se dá otevřít znovu celý, i s kusem, který oprava posunula. První oprava projde i na straně s prázdným polem
pro podpis a v odstavci, který má vedle sebe znění pro čtečky.

**Druhé začernění téhož skenu najde slovo tam, kde je.** Sken přečtený jiným programem (typicky Acrobatem) má pod obrázkem neviditelný
text, ve kterém se hledá. Začernění ho na zbytku řádku posunulo, někdy až za okraj strany. Když jsi pak v témž souboru začerňoval
podruhé, slovo na tom řádku se nenašlo, nebo černá plocha padla vedle něj a v obrázku zůstalo čitelné. Stejně se u některých
dokumentů po začernění nebo opravě posunul i viditelný konec řádku. **Koho se to týká:** všech starších verzí a hlavně skenů, které jsi
uložil začerněné a potom v nich začerňoval znovu. Otevři je a podívej se na ně očima, hledání v nich nestačí.

**Začernění na narovnaném skenu nesmaže kus sousedních řádků a soubor po něm nenaroste.** Když jiný program sken narovnal, obrázek v PDF
leží šikmo a s dlouhým pruhem mizel i proužek textu nad ním a pod ním. Barevný sken navíc po začernění narostl třeba z 1 na 5 MB. Teď
mizí jen to, co pruh zakrývá, a velikost zůstane. Papír těsně kolem pruhu se vyhladí, aby na něm nezůstal slabý otisk začerněných písmen.

**Začernění v těsném řádkování nebere písmena sousedního řádku.** Co pruh zakrývá, poznává program podle skutečného tvaru písmen. Pruh
z hledání a z výběru textu se navíc zúží, když by sahal přes vedlejší řádek; na skenu zůstává vysoký jako řádek. Strana se už celá
nepřevede na obrázek jen proto, že u pruhu stojí neviditelný prázdný znak nebo spojené „fi“.

**Skrytý obrázek zůstane skrytý.** Obrázek z vypnuté vrstvy se po začernění přes něj a po „Zmenšit velikost“ objevil na straně.
**Koho se to týká:** všech starších verzí a jen dokumentů s vrstvami (výkresy, mapy). Pozná se to na první pohled.

**Odkazy a záložky vedou i po změně velikosti strany na totéž místo.** Po „Sjednotit velikost stran“ skočil odkaz do jiné výšky strany
a po ořezu totéž udělala záložka. **Koho se to týká:** verzí 0.16.0 až 0.20.0; stačí stránky sjednotit znovu z originálu.

**Zkoušky.** Na 115 stranách veřejných PDF začernění jednoho slova čtyřmi způsoby a 394 oprav textu; po každé úpravě se porovnalo
každé písmeno i obraz celé strany. Návrhy a zkoušky pro skeny a cíle odkazů připravilo vlákno rešerše.

## 0.20.0 – 2026-12-26 (začernění na velkých výkresech, kopírování podpisu a razítka, začerněná schránka)

**Začernění sedí i na stranách s vlastní jednotkou.** PDF může mít strany zapsané v jiné jednotce než ostatní soubory, typicky velké
výkresy a výstup některých tiskáren. Když byla taková strana v souboru zároveň otočená, černá plocha padla vedle, slovo zůstalo čitelné
a program ohlásil, že je uloženo. Stejně vedle tam šel ořez, poznámky, dopsaný text i oprava textu. Teď všechny úpravy dopadnou na místo,
kde je vidíš. **Koho se to týká:** všech starších verzí a jen stran s jinou jednotkou a otočením uloženým v souboru (z 384 veřejných PDF
měla jinou jednotku dvě, otočené nebylo ani jedno). Pozná se to snadno: začerněný výkres otevři a podívej se, jestli černá plocha leží na
tom, co jsi označil. Když ne, začerni ho znovu z originálu.

**Ctrl+C a Ctrl+V na poznámce.** Klikni na podpis, razítko, komentář, text, kresbu nebo značku začernění, Ctrl+C, a na jiné straně, v jiném
dokumentu nebo v jiném okně Ctrl+V. Vloží se na totéž místo strany; z nabídky pod pravým tlačítkem tam, kam klikneš. Když v organizéru
(F4) nebo v náhledech označíš víc stran, vloží se na všechny naráz jedním krokem, takže podpis nebo parafa na každé straně jsou dvě
klávesy. Ctrl+X poznámku přesune. Na otočené straně stojí rovně, na menší se vejde celá. Do druhého souboru jde jen poznámka sama, ne
kus dokumentu, ze kterého je; odpovědi na komentář a jeho odškrtnutí zůstávají u originálu a program to řekne.

**Text zkopírovaný z místa označeného k začernění jde ven jako █.** Jméno je do uložení na straně pořád vidět a jde označit myší, takže
s ním šlo omylem i do mailu. Teď je v kopii místo něj █, i když pruh zakrývá jen kus slova, v pravé polovině okna i v seznamu rozdílů,
a program to řekne. Totéž dřív dostal tisk, obrázky, text a vytažené strany (0.19.2).

## 0.19.5 – 2026-12-25 (úpravy v poškozeném PDF, začernění a oprava textu na jedné straně, chyby se hlásí)

**Úpravy a začernění se v poškozeném PDF už neztratí.** Některá PDF mají uvnitř drobnou vadu, kterou při čtení není poznat. Knihovna na ni
narazila až při ukládání, soubor si poskládala znovu z původní podoby a všechny úpravy zahodila: poznámky, opravy textu i začernění.
Program přitom ohlásil, že je uloženo. Teď se takový soubor srovná dřív, než se v něm cokoli změní, a každý zápis se hlídá: kdyby úpravy
přesto nešly zapsat, uložení skončí chybou a soubor zůstane, jak byl. **Koho se to týká:** všech starších verzí a jen některých souborů
(z 392 veřejných PDF dva). Pozná se to snadno: začerněný soubor znovu otevři a zkus v něm vyhledat, co jsi začernil.

**Oprava textu už neprovede čekající začernění napůl.** Když jsi na straně označil místo k začernění a ještě před uložením na téže straně
opravil text, oprava značku spotřebovala: nakreslila se černá plocha, ale obrázek pod ní (podpis, razítko, sken) zůstal v souboru celý
a uložení se na začernění už neptalo. Když opravované slovo stálo na řádku před označeným jménem, jméno se posunulo vedle a zůstalo
čitelné. Teď značky počkají na uložení a slovo označené k začernění oprava neposune, řekne, že máš nejdřív uložit. **Koho se to týká:**
verzí 0.14.0 až 0.19.4 a stran, na kterých jsi před jedním uložením označil začernění a potom opravil text. Začerni je znovu z originálu.

**„Sjednotit velikost stran“ posune značky a pole i v dokumentu složeném z víc souborů.** Ve druhém a dalším vloženém souboru program
občas vynechal poznámku, pole, podpis nebo značku začernění: obsah strany se zmenšil, ona zůstala na starém místě. U značky to znamenalo,
že se začernilo vedle a údaj zůstal čitelný. **Koho se to týká:** verzí 0.16.0 až 0.19.4, a jen když jsi do dokumentu vložil jiný soubor,
označil v něm začernění a před uložením sjednotil velikost stran. Podívej se, jestli černá plocha sedí.

**Když se příkaz nepovede, dozvíš se to.** Nečekaná chyba dřív zmizela beze slova a vypadalo to, že tlačítko nic nedělá. Teď se ukáže
i s tlačítkem „Zkopírovat podrobnosti“.

**Zkoušky.** 25 druhů úprav nad poškozeným souborem a tytéž úpravy mezi označením k začernění a uložením, v jednom souboru i ve dvou
složených; každý příkaz, jehož úpravu soubor odmítne, to musí říct (vlákno rešerše a rozbor deníku).

## 0.19.4 – 2026-12-25 (čitelné kopie po stornu, prázdné písmeno po opravě textu, pravý klik na poznámku)

**Po zrušeném začernění nezůstane vedle další čitelná kopie.** Kopie původní verze („smlouva (1).pdf“) vznikala ještě před dotazem na
začernění. Po každém stornu, po „Nejdřív mi to ukaž“ i po každém nepovedeném zápisu tak přibyla další, všechny čitelné. Teď vznikne jedna,
až těsně před zápisem, a když se soubor nakonec nepřepíše, zmizí. **Koho se to týká:** složek, ve kterých jsi začernění při ukládání
rušil a zkoušel znovu; kopie „(1)“, „(2)“ … jsou tam čitelné.

**Dotaz na začernění řekne, ve kterém souboru čitelná verze zůstává.** „Původní čitelná verze zůstane vedle jako „smlouva (1).pdf“. Dál
posílej jen začerněný soubor.“

**Oprava textu nevytiskne místo písmene prázdné místo.** Písmo v dokumentu někdy písmeno jen slibuje a obrys k němu nemá. Program to
poznával podle toho, jestli na místě písmene něco přibylo, a přesah sousedního písmene ho spletl: z „však“ zbylo na straně „v ak“, v textu
přitom bylo celé. Teď se takové písmeno zkouší samo. **Koho se to týká:** řádků opravených ve verzích 0.14.0 až 0.19.3, do kterých přibylo
písmeno, které na téže straně jinde nebylo. Projdi je očima.

**Pravý klik na poznámku mění tu, na kterou jsi klikl.** Když byla na straně vybraná jiná poznámka, „Upravit“ a „Odškrtnout“ z nabídky
změnily ji. „Smazat poznámku pod kurzorem“ spuštěné z F10 mazalo, co se po posunu strany dostalo na místo dávného pravého kliku. Teď pravý
klik poznámku vybere, rámeček ukáže, čeho se nabídka týká, a zpráva po smazání řekne, co a na které straně zmizelo.

**Popisky tlačítek po skrytí v úzkém okně.** Kdo v okně na půl obrazovky skryl tlačítko a okno roztáhl, přišel o popisky lišty až do
nového spuštění. Vrácené „Zpět“ navíc zčernalo, i když nebylo co vracet.

## 0.19.3 – 2026-12-25 (spouštění jiných programů)

**Word, PicsViewer a další programy otevřené z PDF-boye už nedostanou jeho knihovny.** Hotový program si při startu nastaví vlastní složku
knihoven a každý program, který spustil, ji zdědil. Program postavený na stejném základě se pak nemusel otevřít a složku PDF-boye nemuselo
jít vyměnit za novější, dokud běžel Word otevřený z PDF-boye. Totéž platilo pro Průzkumníka, prohlížeč a Adobe Reader.

**„Otevřít umístění souboru“ najde i soubor s čárkou ve jménu.** Dřív se místo jeho složky otevřely Dokumenty.

**Zkoušky.** Každý ze 137 příkazů se spustí nad třemi dokumenty a porovná se, co změnil jinde, než měl, i když se dotaz zruší (vlákno rešerše).

## 0.19.2 – 2026-12-25 (začernění na každé cestě ven, poškozené PDF, záchrana práce, hledání)

**Co je označené k začernění, nejde ven čitelné žádnou cestou.** Začernění se provádělo jen při uložení, převodu a kopírování stran. Strany
vytažené v jiném pořadí („3, 1“) nebo dvakrát, tisk, strany jako obrázky, text do souboru a strana zkopírovaná jako obrázek proto obsahovaly
označený údaj čitelný. Teď je i v nich začerněný. **Koho se to týká:** tisků, obrázků, textů a takto vytažených stran z dokumentu, ve kterém
bylo začernění označené, ale ještě neuložené, ve všech starších verzích.

**Značky z jiného programu.** Když kolega místa k začernění jen označil a neprovedl to, text pod nimi v souboru je. Program to teď ukáže
dole („k začernění: 3“) a při uložení se zeptá, jestli je začernit natrvalo, nebo nechat být. Dřív o nich mlčel, a když jsi takovou značku
smazal, uložilo se bez dotazu čitelné i místo, které jsi označil sám.

**Komentář s odpovědí pod pruhem.** Dokument, ve kterém pruh zakryl komentář s odpovědí nebo odškrtnutý komentář, nešel uložit.

**Převod do Wordu a „Přečíst sken“ tě vrátí, kde jsi četl.** Okno za čtením dál listuje, po konci se ale vrátí, a když se mezitím pohneš
sám, už tě nikam netahá. Když dokument během čtení zavřeš, výsledek se neztratí.

**Soubor s poškozeným seznamem stran se otevře, jde upravit i uložit.** Vzniká přerušeným kopírováním a někdy při slučování jiným
programem. Dřív se takový soubor neotevřel („bad page number“), nebo se otevřel a skončil při ukládání chybou „cycle in page tree“. Když
byl v něm počet stran menší než skutečnost, strany navíc se nezobrazily a v uložené kopii chyběly bez jediného slova.

**Je vidět, kolik stran chybí.** Žlutý pruh nad dokumentem: „Soubor je poškozený, chybí v něm 1 strana z 6.“ Totéž řekne vložení takového
souboru do jiného dokumentu a okno Info. Když v souboru nic čitelného nezbylo, otevření to napíše česky. Soubor na disku se nemění.

**Celá začerněná strana.** Když pod pruhy leží víc než 80 údajů (tabulka jmen), hledalo se jinde v dokumentu jen prvních 80 a okno to
neřeklo. Teď se hledají všechny. **Koho se to týká:** dokumentů, ve kterých jsi začernil celé strany se seznamem a nechal hledat i jinde.

**Vytažené strany nenesou přílohy.** Když se vytáhly všechny strany jednoho souboru nebo strany v jiném pořadí, zůstaly v novém souboru
i jeho přílohy; na příkazové řádce pokaždé.

**Soubor vložený podruhé je čistý.** Vložil jsi formulář, vyplnil ho, smazal a vložil znovu: přišel vyplněný. Teď je takový, jaký je na disku.

**Dlouhé dokumenty do konce.** Komentáře se vypisovaly jen z prvních 3 000 stran, písma a obrázky v Info ze 400, podpisy ze 2 000 a u
zmenšení se „text zachován beze změny“ ověřovalo na 300. Teď vždycky všechny strany. Zkrácené seznamy v oknech řeknou, kolik řádků chybí.

**Záchrana neuložené práce po neúspěšném zápisu.** Když se průběžná kopie rozdělaného dokumentu jednou nepovedla zapsat (plný disk,
antivirus), program ji považoval za hotovou a znovu ji nezapsal. Teď zápis opakuje celý.

**Hledání.** Klik na nález v panelu funguje i po zavření lišty hledání a vrátí se k dokumentu, ve kterém se hledalo. Přepnutí záložky
s otevřenou lištou už neodskočí od čteného místa. Seznam z hledání ve složce po kliknutí zůstane, i když je v liště jiný text, a otevře
přesně tu stranu, na kterou jsi klikl. Nálezy jsou po řadě stran a Esc v dokumentu zhasne zvýraznění.

**Drobnosti.** Minimalizované okno už nevypne boční panel pro příští spuštění. Tentýž soubor se ve Windows neotevře dvakrát kvůli jiné
velikosti písmen v cestě. Počty jsou česky („1 nález“, „3 soubory“) a program na žádném místě nevyká.

## 0.19.1 – 2026-12-25 (začerněný údaj i tam, kde na straně není vidět)

**„Začerněný údaj je i jinde“ hledá i na skrytých místech.** V textu za ořezem strany nebo mimo papír, ve vypnuté vrstvě, ve skrytých a
výchozích hodnotách polí, v jejich jménech a nápovědě, v nabídkách se jmény, v adresách a skriptech za tlačítky, v popisech obrázků pro
čtečky, v údajích elektronického podpisu a ve jménech vrstev, příloh a cílů odkazů. „Smazat i tam“ je odstraní a vzhled stran nezmění.

**Dlouhý dokument se prohledá celý.** Dřív hledání po dvou vteřinách skončilo, a když se do té doby nic nenašlo, program to neřekl. Teď je
vidět průběh, jde ho ukončit a dialog pak napíše, kam se hledání dostalo.

**Poznámky, které jiné programy píšou přímo do seznamu strany.** V panelu Komentáře nebyly, po začernění jiné strany mohly v uloženém
souboru dostat cizí vzhled a formulář s nimi nešel uložit („bad xref“). Teď jsou to poznámky jako každé jiné: jde je číst, posunout i smazat.

**Koho se to týká:** dokumentů začerněných ve verzi 0.19.0 a starší, které mají oříznuté strany, vypnuté vrstvy, formulář nebo elektronický
podpis. Začerni je znovu z originálu; v už začerněném souboru se jméno, které v něm zbylo skrytě, tímhle hledáním nenajde.

## 0.19.0 – 2026-12-25 (dokument ve vlastním okně, i na druhém monitoru)

**Záložku jde vytáhnout myší do vlastního okna.** Chyť ji a pusť mimo pruh záložek, třeba na druhém monitoru. Popisek u myši předem řekne,
co se stane; nad jiným oknem programu do něj dokument přejde a návrat na pruh tažení zruší. Bez tažení: pravé tlačítko na záložce →
Přesunout do vlastního okna, Zobrazení → Okna, nebo F10 a napsat „monitor“. Nové prázdné okno je Ctrl+N.

**Nic se přitom neuloží ani neztratí.** Dokument přejde i s neuloženými úpravami, kroky zpět, místem čtení a přiblížením. Strany jde mezi
okny kopírovat i táhnout. Tentýž soubor se neotevře dvakrát, program ukáže okno, ve kterém už je. Zavření jednoho okna se ptá jen na jeho
dokumenty, konec programu (Ctrl+Q) jednou na všechny a Zrušit nechá otevřené všechno. Po příštím spuštění se okna vrátí na svá místa.

**Zavření okna během čtení skenu po sobě uklidí hned.** Ve Windows mohla v dočasné složce zůstat kopie čteného dokumentu, dokud ji některé
z dalších spuštění nesmazalo.

Omezení: skeny se čtou a převádějí po jednom, i když je oken víc, a dokument, který se právě čte, přesunout nejde.

## 0.18.1 – 2026-12-25 (začerněné jméno přilepené k jinému slovu a v názvu dokumentu)

**Jméno se pozná i bez mezery za titulem.** Upozornění „Začerněný údaj je i jinde“ hledalo jen samostatná slova a přešlo „MUDr.Pihovatý“,
„Pihovatý,CSc.“, „Dvorek/Pihovatý“, „RČ:800101/1234“ nebo „IČ12345678“. Teď je najde na dalších stranách i přímo pod pruhem a začerní jen
jméno nebo číslo, zbytek slova zůstane. Najde i jméno rozdělené na konci řádku.

**Jméno v názvu dokumentu.** Word ukládá do vlastností PDF jméno souboru („Microsoft Word - Pihovatý.docx“), Outlook jméno a e-mail
odesílatele. Obojí se teď při začernění hledá, stejně jako záložky pojmenované podle souboru a přihlašovací jména typu jpihovaty.

**Koho se to týká:** dokumentů začerněných ve verzi 0.17.0 a 0.18.0, ve kterých jméno stálo hned za titulem nebo čárkou bez mezery nebo bylo
v názvu dokumentu. Starší verze na údaj jinde neupozorňovaly vůbec.

## 0.18.0 – 2026-12-25 (lišta podle tebe, vyplněný formulář není prázdný, zmenšení nerozbije skeny)

**Tlačítka, která nepoužíváš, jdou skrýt.** Pravé tlačítko na horní liště nebo v levém pruhu → Skrýt „Tisk“; pod „Výchozí tlačítka“ je
seznam všech k zaškrtnutí a „Vrátit všechna“ je vrátí na původní místa. Totéž je v Zobrazení → Skrýt nebo vrátit tlačítka… a pod F10.
Funkce zůstává v nabídkách, pod F10 a na klávese. Skrýt nejde ☰, „Co chceš udělat?“ a „Všechny nástroje“, tudy se najde všechno.

**Vyplněný formulář už jinde nevypadá prázdný.** Webové formuláře a skripty často uloží jen hodnotu pole a vykreslení nechají na prohlížeči;
některé programy a tiskárny pak pole ukážou prázdné. Při uložení teď takové pole dostane stejný vzhled, jako když ho vyplníš tady.
Hodnoty, prázdná pole, zaškrtávátka ani podpisy se nemění. Částka nebo datum se ukáže tak, jak jsou v poli zapsané.

**Zmenšení souboru nerozbije písmena v černobílých skenech.** „E-mail“ a „Obrazovka“ je převáděly z 300 na 150 DPI a z písmen mizely tahy.
Teď neklesnou pod 300 DPI a místo toho se beze ztráty přebalí do faxové komprese: strana 300 DPI má 53 kB místo 83 kB a nezmění se ani bod.
Níž jdou jen tehdy, když zadáš cílovou velikost a jinak se tam soubor nevejde. Kopie, která by nebyla menší než originál, se neuloží
a program to řekne.

**Uložené soubory snesou i přísnější programy.** Po zrušení ořezu, sjednocení velikosti stran, začernění nebo kroku zpět zůstávaly v souboru
zapsané prázdné údaje (třeba prázdný rozměr strany) a některé jiné programy na nich při další úpravě spadly. Teď se mažou celé.

**Začerněné jméno se hledá i v e-mailech a pod odkazy.** Text „Napište nám“ může vést na adresu se jménem člověka, kterého jsi začernil,
a na straně to vidět není. Upozornění teď takové odkazy najde (i jnovak@…, /lide/novak-jan nebo tel:+420…) a na přání je smaže, text zůstane.
E-mail se jménem, který je na straně vidět, nabídne začernit jako každé jiné místo.

Opraveno: Alt+↓ na další rozdíl mezi dvěma dokumenty hned po smazání stran nic neudělal.

## 0.17.0 – 2026-12-25 (záložky, odkazy, přílohy, vyřízené komentáře, co zůstává po začernění)

**Začerněný údaj, který je v dokumentu ještě jinde.** Pruh odstraní jen to, co je pod ním, jméno ale bývá i v názvu dokumentu, v záložce,
v komentáři nebo na další straně, třeba skloňované (Nováka, Novákem). Při ukládání program řekne, kde všude údaj zůstává, a nabídne:
začernit i tam, nejdřív ta místa ukázat, nebo uložit jen s označenými. V záložkách a komentářích dá místo údaje čtverečky, název dokumentu
smaže. Hledají se jména, čísla a e-maily; celé věty ne. Upozorní i na údaj ve jménu souboru.

**Komentář jde odškrtnout jako hotový a dvojklikem přepsat.** Odškrtnutí se do souboru zapíše tak, jak ho zná Acrobat („Dokončeno“),
a ukáže se i to, co odškrtl kolega. Odpovědi jsou v panelu pod svým komentářem, hotové jde skrýt, text komentáře se ukáže pod myší.

**Přílohy v PDF** (Soubor → Přílohy v PDF…, nebo klik na „1 příloha“ dole). Soubory uložené uvnitř, třeba ISDOC u elektronické faktury, jdou
otevřít, uložit po jedné i všechny najednou, přidat (i přetažením) a odebrat. PDF se otevře v nové záložce, soubor připnutý na stranu
otevře dvojklik na jeho ikonku. Co umí spustit program nebo makro, se neotevře, jen uloží, a program řekne proč. U „portfolia“, kde je na
straně jen zpráva o Acrobatu, nabídne žlutý pruh soubory uvnitř. Dřív se přílohy některých fakturačních programů při slučování ztratily.

**Záložky (osnova) jdou upravovat.** Panel Osnova má dole Přidat, Upravit a Smazat, přesouvá se myší, název se přepisuje rovnou v řádku.
Ctrl+B (i v nabídce nad označeným textem) přidá záložku přesně na to místo a pojmenuje ji podle označeného textu. Klik na záložku skočí
na místo, kam vede, ne jen na začátek strany. Každou úpravu vrátí Ctrl+Z a po pádu programu se obnoví.

**Odkazy jdou přidat, změnit i odebrat** (Úpravy → Odkazy, Ctrl+K, nebo pravé tlačítko na odkazu). Označený text se stane odkazem na web,
e-mail nebo stranu dokumentu; bez označení natáhneš místo odkazu myší a kliknutím na orámovaný odkaz změníš, kam vede. Webová adresa
a e-mail, které jsou v PDF jen napsané, fungují jako odkaz hned (jde vypnout v Nastavení) a jedním příkazem z nich uděláš skutečné
odkazy i pro ostatní programy. Tažením přes odkaz se dá označit jeho text.

**Odkazy vydrží práci se stranami** (opravená ztráta údajů). Po sloučení, vložení, zdvojení nebo výměně stran mizely odkazy z obsahu,
hlavně v dokumentech z LaTeXu a InDesignu. Teď vedou dál na tutéž stranu, i když se přesunula; odkaz na smazanou stranu zmizí.

**Dvě stejná razítka jsou zase dvě** (opravená tichá ztráta práce). Když se složily soubory, které měly na stejném místě stejné razítko,
podpis nebo psaný text, uložení z nich udělalo jedno společné: posunutí na jedné straně posunulo i druhé a začernění ho smazalo i tam,
kde mělo zůstat, a okno to neukázalo. Teď patří každé jen své straně, i v souborech, které takhle uložila starší verze.

**Odkaz v cizím PDF nic nespustí.** Otevře se jen web, e-mail a jiné PDF na tomhle počítači, programy, příkazy a síťové cesty ne.

## 0.16.2 – 2026-12-25 (smazané komentáře nezůstanou v souboru skrytě)

**Smazaný komentář, zvýraznění ani odkaz už v uloženém souboru nezůstane skrytě** (opravený únik údajů, měly ho všechny starší verze).
Zůstával tam celý i s textem ve dvou případech: v PDF se značkami pro přístupnost, jaké ukládá Word a Acrobat, a v každém PDF, když na
komentář byla odpověď a na ni další odpověď. **I takový soubor stačí otevřít v téhle verzi a uložit.** Platí to i pro kopii „napevno“.

Smazání komentáře teď vezme celé vlákno odpovědí, Zpět ho celé vrátí.

## 0.16.1 – 2026-12-25 (smazané strany nezůstanou v souboru skrytě, záložky se neztratí)

**Smazaná, vyměněná ani nevytažená strana už v uloženém souboru nezůstane ani skrytě** (opravený únik údajů, měly ho všechny starší
verze). U PDF se značkami pro přístupnost, jaké ukládá Word, zůstávaly vyřazené strany v souboru celé: vidět nebyly, ale přečíst z něj
šly. Výtah jedné strany z dokumentu o 49 stranách tak skrytě nesl i zbylých 48. Týkalo se to mazání, výměny, vytažení i rozdělení.
**Takový soubor stačí otevřít v téhle verzi a uložit, skryté strany z něj zmizí. Co už odešlo jiným, skryté strany obsahuje dál.**

**Záložky (osnova) zůstanou celé, ať se stranami děláš cokoli** (opravená ztráta údajů všech starších verzí). Když jsi smazal nebo
vyměnil titulní stranu, zmizely v uloženém souboru i všechny záložky, které byly v osnově pod ní, třeba celá smlouva po článcích. Po
vložení jiného souboru přestaly fungovat záložky dokumentů z LaTeXu. **Soubory, kde jsi ve starší verzi mazal, vyměňoval nebo vkládal
strany a záložky v nich chybí, slož znovu z originálů.**

Nově záložka bez strany vede na první stranu, která pod ní zbyla. Vyměněná strana (sken podepsané) převezme záložky té původní, stejně
tak zdvojená, když originál smažeš. Zůstane i barva, tučné písmo a rozbalení záložek, sloučeným souborům i místo na straně. Osnova v
bočním panelu a rozdělení podle záložek ukazují přesně to, co bude v uloženém souboru.

**Vyjmutí a vložení stran v jednom dokumentu (Ctrl+X, Ctrl+V) je opravdu přesun.** Stranám zůstanou záložky, odkazy i políčka
formuláře a v osnově už nevznikne oddíl se jménem téhož souboru.

Soubor s poškozenou osnovou jde po přesunu strany uložit, dřív uložení skončilo chybou.

## 0.16.0 – 2026-12-25 (pohodlné čtení a úzké okno, stejná velikost stran)

**Odpovědi na komentáře se při skládání dokumentu neztratí** (opravená závažná chyba všech starších verzí). Z vložených, sloučených,
vyměněných a zdvojených stran mizely v uloženém souboru odpovědi, stavy („Dokončeno“) a z „Nahradit text“ z Acrobatu přeškrtnutí; v okně
přitom ještě vidět byly. **Dokumenty s odpověďmi na komentáře, které jsi skládal ve starší verzi, slož znovu z originálů.** Když se
začerní přeškrtnutý text, zmizí s ním i jeho nové znění.

**Tmavé čtení je na čtení, ne negativ** (Zobrazení → Barvy čtení → Tmavé, Ctrl+Shift+N zapne i vypne). Papír je tmavě šedý, písmo světlé,
červená zůstane červenou a fotky se nemění. Naskenovaná strana se bere jako papír, i když je zažloutlá; strana, která je tmavá sama,
zůstane, jak je. Soubor, tisk ani vyexportované obrázky se nemění.

**Okno jde zúžit na půl obrazovky.** Lišta postupně schová popisky, zúží pole příkazů a vynechá mezery, hledání a příkazy zůstanou
vidět pořád; po roztažení se všechno vrátí. Platí to i s otevřeným hledáním (volby se schovají pod tlačítko) a s bočním panelem. Údaje
dole ustoupí, když program něco píše, aby se zpráva vešla celá. Dřív řádek kláves dole držel okno na 951 bodech a hledání mizelo pod šipkou.

**Sjednotit velikost stran** (Stránky → Sjednotit velikost stran): všechny strany na A4, A3, A5, Letter nebo jako otevřená strana.
Obsah se zmenší nebo zvětší, nic se neořízne, text jde dál hledat a poznámky, odkazy i pole formuláře sedí. Strany na šířku zůstanou
na šířku, menší strany se dají nechat ve skutečné velikosti uprostřed listu.

**Formulář, který ukazuje jen „Please wait…“**, dostane ve žlutém pruhu vysvětlení: je to formulář Adobe XFA, ukázat ho umí jen Adobe
Reader, čekat není na co. Když je Adobe Reader v počítači, je vedle tlačítko, které v něm původní soubor otevře. Při slučování program
řekne, že se z takového souboru vložila jen ta zpráva.

**Podpis, razítko a kresba se tažením za rožek nezkreslí**; se Shiftem jde poměr stran změnit. **Částka s úzkou mezerou se najde**
(Word a sazba ji píšou jinak než mezerník). **Boční panel se příště otevře na stejné kartě.**

## 0.15.1 – 2026-12-25 (začernění nechá okolí na pokoji, obrázky WebP)

**Začernění přes víc políček, sloupců grafu nebo barevnou tabulku už nesmaže barvy, čáry a rámečky vedle pruhu.** Dřív zmizela celá
barevná plocha, na kterou pruh sahal, i s podkladem pod bílým písmem; u barevné obálky klidně pozadí celé strany. Křivky, kterých se pruh
dotkne (podpis, logo), se dál mažou celé, z kusu by šlo něco vyčíst.

**Háčky a čárky z Wordu 2010 (písmo Cambria) zmizí i s písmenem.** Word je do PDF píše jako samostatné znaky bez šířky a ty po začernění
v souboru zůstaly; slovo z nich přečíst nešlo.

**Obrázky WebP jdou otevřít, vložit, převést i použít jako podpis** (dialogy je nabízely, ale skončilo to chybou), i když se soubor
stažený z webu jmenuje .jpg. **PNG a TIFF s poznámkou o natočení** (skener, mobil) stojí rovně, u vícestránkového TIFF každá strana
zvlášť; dřív to platilo jen pro JPEG.

## 0.15.0 – 2026-12-25 (dva dokumenty vedle sebe)

**Dva dokumenty vedle sebe** (Zobrazení → Dva dokumenty vedle sebe, Ctrl+4; nebo pravé tlačítko na záložce → Ukázat vedle dokumentu,
který je vpředu). Obě poloviny se posouvají a zvětšují zároveň; když nesedí, vypni „Posouvat společně“, jednu posuň a zase zapni.
Vlevo je dokument se vším, co jde upravovat, vpravo se jen čte; „Prohodit“ je vymění. Druhý soubor jde do pravé poloviny i přetáhnout.
Boční panel se na tu dobu schová a po zavření zase vrátí.

**Rozdíly textu** (tlačítko „Rozdíly“, nebo rovnou Nástroje → Porovnat s jiným PDF): co je jen vlevo, jen vpravo, jinak a co je
přesunuté, se v obou polovinách vyznačí barvou a vypíše do seznamu; Alt+↓ a Alt+↑ skáčou po rozdílech, seznam jde zkopírovat do Excelu.
Nezáleží na tom, jak je text zalomený: vložený odstavec je jeden rozdíl, i když posune všechny další strany, a společný posun jde
podle textu. Záhlaví a zápatí jsou v seznamu jednou, čísla stran se nepočítají. Obrázky, podpisy a skeny dál porovná „Porovnat vzhled“.

**Pravé tlačítko na záložce dokumentu**: zavřít, zavřít ostatní, ukázat vedle, otevřít umístění souboru, kopírovat cestu.

## 0.14.6 – 2026-12-25 (začerněné pole formuláře nezůstane nikde)

**Začerněné pole formuláře zmizí ze souboru i tehdy, když na něj vede odkaz odjinud než ze strany** (závažná chyba 0.14.5 a starších).
Týká se přístupných PDF z Acrobatu (strom značek), formulářů s vlastními výpočty a polí s víc políčky: na straně nebylo nic vidět, ale
hodnota v souboru zůstala. Totéž platí pro psaný text a poznámky. **Takové soubory začerni znovu z originálu.**

Začernění přes zaoblený roh políčka daňového tiskopisu už nesmaže barevné pozadí celé strany a velké písmeno šikmého vodoznaku nevezme
s sebou slovo, které leží vedle pruhu.

## 0.14.5 – 2026-12-25 (začernění až do posledního tahu, zaheslované dokumenty)

**Začernění odstraní i to, co pod pruhem dřív zůstávalo v souboru** (opravené závažné chyby 0.14.4 a starších). Na straně nebylo nic
vidět, ale ze souboru to šlo vytáhnout: podpis a písmo nakreslené z čar těsně pod úzkým pruhem, obsah ve vypnuté vrstvě nebo ve vrstvě
jen pro tisk, text a obrázek ve výplni vzorkem a v masce průhlednosti, druhá kopie vyplněných hodnot ve formulářích z Adobe LiveCycle
(XFA). **Soubory, které něco z toho měly pod pruhem, začerni znovu z originálu.** Co z PDF nejde vyjmout po částech, nahradí se obrazem
celé strany a program to po uložení řekne.

**Začernění nebere, co pod pruhem není.** Zvýraznění a podtržení na vedlejším řádku a poznámka vedle pruhu na otočené straně zůstanou.
Dialog předem řekne, kolik poznámek a polí formuláře zmizí s obsahem, a upozorní na přílohy, kterých se začernění netýká.

**Velké začernění je rychlé**: 500 míst na 100 stranách se uloží za 4 s místo 57 s, čtvrtina hustě popsané strany za vteřinu místo 23 s.
Písmo s ořezanou mezerou už uložení nezablokuje (dřív 5 ze 173 skutečných souborů).

**Zaheslovaný dokument přežije pád i uložení** (opravená závažná chyba 0.14.4 a starších). Po uložení nebo tisku s úpravou ztratil otevřený
dokument klíč, takže záchranná kopie po pádu nešla přečíst, a uložený soubor přišel o heslo majitele i o omezení. Strany vložené z jiného
souboru jdou vytáhnout, i když je zaheslovaný jen jeden z nich.

**Oříznuté strany**: opravené slovo, textová vrstva po přečtení, pruh začernění, razítko i obrázek leží přesně na svém místě, i když je strana
zároveň otočená (dřív posunuté o šířku ořezu).

Když síťový disk selže až po výměně souboru, program už netvrdí, že originál zůstal beze změny, a poradí uložit jinam.

## 0.14.4 – 2026-12-25 (tabulky ze skenů, samostatné kopie stran)

**Tabulky ze skenů ve Wordu a Excelu mají čísla ve správných řádcích** (závažná chyba 0.14.3 a starších). U skenu nakřivo a u čísel
nalepených na lince padala část hodnot do sousedního řádku, prořídlé tiskopisy se rozpadly na text. Teď se slova usazují do buněk,
jak tabulku složil OCR-boy. Na 13 těžkých veřejných skenech s ním souhlasí 95 % řádků tabulek místo 42 %. **Tabulky převedené ze
skenů ve starších verzích zkontroluj**, hlavně ze skenů nakřivo. Platí to pro čtení přes OCR-boy, vestavěné OCR se nemění.

**Zdvojená strana je opravdu samostatná** (závažná chyba 0.14.3 a starších). Poznámka, vyplněné pole i začernění na jedné kopii se dřív
objevily i na druhé; totéž platilo pro stranu vloženou znovu z téhož souboru. Soubory uložené dřív se zdvojenou stranou se při
otevření samy rozdělí. Vodoznak a číslo strany nepřejdou na jinou stranu, ani když mají v souboru společný obsah.

**Zdvojené a sloučené strany nezabírají místo dvakrát**: stejný obrázek nebo písmo je v uloženém souboru jednou. Zdvojení všech stran
u 177 skutečných souborů je zvětšilo dohromady ze 64 na 66 MB.

## 0.14.3 – 2026-12-25 („Začernit všechny nálezy“ podle skutečných písmen)

**„Začernit všechny nálezy“ už nenechá čitelné písmeno** (opravená závažná chyba 0.14.0 až 0.14.2). Když byl hledaný text jen částí
slova nebo za ním stála tečka či závorka, odhadl program šířku pruhu podle počtu znaků. Vedle úzkých a širokých písmen tak mohlo z
hledaného textu zůstat krajní písmeno nebo číslice, na straně uložené vzhůru nohama dokonce začátek slova. Teď se pruh měří podle
skutečných písmen v pořadí čtení, na všech natočeních strany; kde to nejde, začerní se celé slovo.
**Soubory, ve kterých jsi tenhle příkaz použil, zkontroluj.** Začernění označeného textu a začernění oblasti se to netýká.

**Dva exempláře téhož formuláře v jednom dokumentu** (třeba dvě sloučené žádosti) jsou v tabulce polí dvě sady otázek (opravená
závažná chyba 0.14.2 a starších). Dřív se jejich přepínače spojily do jedné otázky a volba pro druhý formulář se bez hlášení zapsala
do prvního; u dvou různých formulářů se někdy ztratilo všechno napsané v tabulce. Vyplňování přímo na straně bylo v pořádku.

Na otočených stranách sedí i žluté podbarvení nálezů (dřív u části slova ukazovalo na opačný konec).

## 0.14.2 – 2026-12-25 (vlastní tlačítka, podpis vyfocený mobilem)

**Vlastní tlačítka v levém pruhu**: Zobrazení → Přidat vlastní tlačítko, nebo pravým tlačítkem na lištu či pruh. Připnout jde kterýkoli
příkaz (třeba Sloučit soubory, Otočit, Vodoznak), pravým tlačítkem se přesune nebo odebere. Výchozí vzhled se nemění, dokud si nic nepřipneš.

**Text rozepsaný v poli formuláře se už neztratí** (opravená závažná chyba 0.14.0 a 0.14.1). Když jsi po dopsání neklikl jinam a dal
rovnou Uložit, soubor se uložil bez něj, a zavření okna nebo záložky se na nic nezeptalo. Teď rozepsané pole napřed zapíše každý
příkaz i zavření, Ctrl+S funguje i uvnitř pole a políčko drží na svém místě při posunu a zvětšení.

**Vymazané pole formuláře je opravdu prázdné** (opravená závažná chyba 0.14.1 a starších). Program ohlásil změnu, ale smazaná hodnota
zůstala v souboru i na straně. **Formuláře, ve kterých jsi něco mazal, zkontroluj.**

**Podpis vyfocený mobilem** se vloží správně otočený a bez šedého obdélníku: papír se dotáhne na bílou i přes stín, tah zůstane.

Opraveno: šipka na konci lišty, která se do užšího okna nevejde, byla neviditelná (zbyla z ní tečka) a tlačítka za ní vypadala
jako ztracená; vodorovný vodoznak byl širší než strana a krajní písmena chyběla. Když OCR-boy jednu stranu nepřečte, výsledek řekne proč
a ostatní strany se dokončí.

## 0.14.1 – 2026-12-25 (podpis po ruce, nic se neztratí ani cestou přes schránku)

**Vyplněná pole přežijí i vytažení a schránku** (opravená závažná chyba 0.14.0 a starších). Strana vytažená z formuláře měla pole na
sobě, ale dokument o nich nevěděl; po vložení do jiného dokumentu se v uloženém souboru **tiše ztratila i s vyplněnými hodnotami**.
Opraví se i soubory, které takhle vytáhla starší verze nebo jiný program. **Výtahy z vyplněných formulářů vložené jinam zkontroluj.**

**Podpis a razítko z obrázku po ruce**: klávesa I nabídne naposledy použité obrázky s náhledem. Bílý papír naskenovaného podpisu je
průhledný, takže text pod ním zůstane vidět (v nabídce to jde vypnout).

**Uložit kopii s podpisem napevno** (Soubor, i Nástroje → Vyplnit a podepsat): poznámky, razítka, podpis a vyplněná pole se stanou
součástí strany, takže je příjemce uvidí v každém programu a nejdou posunout ani smazat. Lístky s komentářem zůstanou lístky.

**Elektronický podpis ve výtahu a ve sloučeném dokumentu** zůstane jako obrázek. Platit tam stejně nemůže a Acrobat dřív hlásil
neplatný podpis, jako by s dokumentem někdo hýbal. Celý dokument uložený z okna si podpisové pole nechá a program na ztrátu
platnosti upozorní jako dřív.

**Tisk si pamatuje** tiskárnu, papír, oboustranný a černobílý tisk. Oranžový štítek „SIGN“ u prázdného pole pro podpis se už
nekreslí ani netiskne. Po vyplnění formuláře z Adobe LiveCycle neukáže Acrobat staré hodnoty.

**Začernění a oprava textu nepohnou ničím jiným na straně** (opravená chyba 0.14.0 a starších). U souborů z Ghostscriptu (běžné
výstupy tiskáren do PDF) se po uložení posunuly řádky, kterých se začernění netýkalo, až o 8 bodů. Oprava textu si teď před zápisem
ověří, že ze strany zmizela jen opravovaná slova; když by ubrala třeba z vodoznaku přes stranu, nic nezmění a řekne proč.

**Tabulka „Vyplnit formulář“ zapisuje jen to, čeho ses dotkl.** Dřív po OK vyplnila i nevybrané rozbalovací seznamy jejich první
možností. Seznamy, které ukazují „Česko“ a ukládají „CZ“, teď ukládají správně kód.

Opraveno: slovo přidané na začátek řádku; začernění šlo zastavit chybou u souborů s dírou v číslování objektů; pád stavového řádku po kroku zpět přes zdvojení strany.

## 0.14.0 – 2026-12-25 (úpravy přímo v PDF)

**Začernění odstraní i skryté kopie** (D-074, opravená závažná chyba verzí do 0.13.0). Pod pruhem zůstával v souboru text a autor
komentáře ke zvýraznění, u značkovaných PDF náhradní text pro předčítání a uložený náhled strany. Teď zmizí všechno, i vyplněné pole
a odkaz pod pruhem. Naopak pozadí strany, rámečky tabulek a řádek pod pruhem zůstanou, dřív mizely s ním. Nově jde
**začernit všechny nálezy hledání** najednou. **Co jsi začerňoval přes zvýrazněný text s komentářem, zkontroluj.**

**Opravit text na straně** (D-073, klávesa E, nebo pravé tlačítko na řádku). Ukáže se celý řádek, přepíšeš, co je potřeba. Program píše
písmem dokumentu; slova, kterých ses nedotkl, se nezmění, a když se oprava vejde na místo starého slova, zbytek řádku se ani nehne.
Když písmo dokumentu potřebné písmeno nemá, použije podobné a řekne to. Starý text ze souboru opravdu zmizí.

**Razítka** (schváleno, zaplaceno, kopie, vlastní text, s datem), **kreslení** (pero, čára, šipka, obdélník, elipsa, barva a tloušťka),
**vodoznak**, **čísla stran, záhlaví a pata**, **ořez** a jeho zrušení (D-072). Najdeš je v nabídkách Stránky a Nástroje, ve Všech nástrojích
a pod F10; úvodní obrazovka zůstala, jak byla. Poznámky a razítka jde **myší posunout, zvětšit a klávesou Delete smazat**.

**Formulář se vyplňuje přímo na straně**: klikneš do pole a píšeš, Tab skočí na další, zaškrtávátka a přepínače reagují na kliknutí.
V tabulce polí jsou přepínače jako jedna otázka s popisky ze strany („1 měsíc / 3 měsíce“), dřív to byly čtyři stejné řádky.

**Hledání** (D-075) nehledí na háčky a čárky (jde zapnout), najde slovo rozdělené na konci řádku, text s proloženými písmeny i částku
s mezerami. **Kopírování** spojí řádky zpátky do odstavců; po řádcích, jak jsou na straně, kopíruje Ctrl+Shift+C.

**F10 rozumí běžným slovům** (D-076): „spojit“, „vytisknout“, „zaheslovat“, „tmavý režim“, „podepsat“. Bez otevřeného dokumentu ukáže,
že funkce existuje a že je nejdřív potřeba otevřít PDF.

**Porovnání skenů** pozná i jednu změněnou číslici, dřív u skenů s drobnou změnou tvrdilo „shodné“. **Záchrana po pádu** už nesmaže
zachráněnou práci, když se její popis zrovna nedá přečíst.

**Vložený formulář se neztratí** (opravená závažná chyba 0.13.0 a starších). Když jsi do dokumentu bez formuláře vložil vyplněný
formulář, bylo v pořádku jen první uložení, od druhého pole ze souboru tiše zmizela. Zdvojená strana s přepínači má teď vlastní
sadu a jde znovu vkládat; soubory, kterým se to stalo dřív, program při vkládání opraví.

**Zmenšení velikosti a příkazová řádka** nechají předchozí verzi přepsaného souboru vedle, jako „soubor (1).pdf“.

**Uložení, které selhalo**, po sobě už ve Windows nenechá vedle dokumentu dočasný soubor (našla to zkouška 0.13.0, která proto
nevyšla samostatně; její změny jsou poprvé v této verzi).

Vyzkoušeno na 180 skutečných veřejných PDF (otevřít, upravit, vrátit, uložit, znovu otevřít): bez chyby.

## 0.13.0 – 2026-12-24 (nic se neztratí: ukládání, začernění, záchrana po pádu; vyšlo až v 0.14.0)

**Začernění na otočených stranách** (opravená závažná chyba, všechny verze do 0.12.0). U strany, která měla v souboru uložené
otočení (skeny naležato, strany otočené a uložené), se obdélník začernění položil jinam, než kam jsi ho nakreslil, a údaj pod ním
**v souboru zůstal**. Totéž dělalo zvýraznění, podtržení, psaní a obrázky. Teď sedí všechno tam, kde to vidíš, u všech osmi
kombinací otočení. **Co jsi začerňoval na otočených stranách ve starší verzi, zkontroluj.**

**Ukládání** (D-068). Soubor se napřed zapíše vedle, na disk, otevře se a zkontroluje (počet stran, začernění, čitelnost) a teprve
potom vystřídá původní. Když to nejde (soubor drží jiný program, plný disk, odpojený disk), původní zůstane beze změny a okno nabídne
uložit vedle. Když soubor mezitím změnil někdo jiný, zeptá se a jeho verzi nepřepíše bez zálohy. Po uložení zůstává krok zpět
i historie. Velké soubory se ukládají rychleji (5 000 stran: 15,8 s → 1,5 s).

**Záchrana po pádu** (D-071). Neuložené úpravy se samy odkládají stranou (nejčastěji po 15 s, mimo tvé soubory). Když program nebo
počítač spadne, po dalším startu nahoře uvidíš pruh s tím, co se zachránilo: Obnovit, Zahodit, nebo × a rozhodneš se příště.
Po uložení se odložená data smažou. Vypnout jde v Nastavení.

**Přesun, mazání a slučování stran nic neztratí** (D-069). Dřív po takovém uložení zmizely přílohy, vlastní číslování stran,
formulář přestal být vyplnitelný a ztratil se jazyk a nastavení zobrazení dokumentu. Vložené a sloučené soubory si nechají záložky.
Pole ze smazaných stran se ze souboru odstraní i s tím, co v nich bylo vyplněné.

**Čeština v polích a v psaní na stranu** (D-070). Písmena ě, č, ř, ů, ť, ď, ň se v uloženém souboru zobrazovala posunutá nebo uříznutá.
Teď má text vlastní písmo uložené v souboru a vypadá všude stejně. Text psaný na stranu se zalomí, aby z ní nevypadl.

Vložení souboru, který nejde přečíst: okno řekne, který to byl a proč, ostatní se vloží. Program už nespadne při ukončení po
kopírování stran. Poškozený soubor s nastavením se odloží stranou a program se spustí s výchozím.

## 0.12.0 – 2026-12-24 (volba 3d: Průzkumník)

**Průzkumník** (D-067). Tlačítko na liště vedle Otevřít, Ctrl+Shift+O, „Procházet složky“ na úvodní stránce, nebo složka
přetažená do okna. Otevře se jako první záložka: vlevo strom složek, vpravo náhledy prvních stran s počtem stran a velikostí,
nahoře cesta, místa (Plocha, Dokumenty, Stažené, oblíbené), filtr jména bez háčků, volitelně i obrázky, řazení podle jména nebo
od nejnovějších. Dvojklik otevře dokument vedle, Backspace jde o složku výš. Označíš víc souborů (Ctrl+klik) a „Sloučit
označené“ z nich udělá nový dokument; soubory jdou i přetáhnout nad záložku dokumentu a pustit mezi strany. Průzkumník nic na
disku nemaže ani nepřejmenovává. Náhledy dělá samostatný proces, vadný nebo obří soubor okno nezastaví.

## 0.11.1 – 2026-12-24 (učesání kódu, D-066)

Program se chová stejně. Uvnitř: čtení skenu a převod mají jeden společný běh na pozadí, velké moduly a příkazová řádka jsou
rozdělené, testy mají společné pomocníky a časové meze. Ve složce aplikace je nově `BUILD.json` (verze, commit, čas, otisk exe).

## 0.11.0 – 2026-12-24 (volba 6a: jedno tlačítko „Přečíst sken“)

**Přečíst sken** (D-065). Na liště, ve žlutém pruhu nad skenem a na Ctrl+Shift+R je jedno tlačítko místo dvou („OCR“
a „Převést do Wordu a Excelu“). Klikneš a program čte – na nic se předem neptá; žlutý pruh ukazuje stranu, krok, čas
a odhad, kolik zbývá. Po dočtení se sama otevře pracovní kopie: vlevo originál, vpravo přečtený text, nahoře nejistá místa
jedno po druhém. **Samo se neuloží nic.** Ukládáš v pracovní kopii: Uložit Word, Uložit Excel a nově Uložit PDF s textem
(prohledávatelná kopie skenu). Když jsi v kontrole něco opravil, okno při ukládání PDF řekne, že opravy jsou zatím jen
ve Wordu a Excelu (zápis oprav do PDF je volba 7a, později).

Šipka vedle tlačítka: Přečíst jen tuto stranu, Přečíst důkladně (asi 1,7× déle), OCR s volbami (kopie PDF, text a tabulky
CSV rovnou do souborů, jako dřív), Převést do Wordu a Excelu (pro dokumenty, které text už mají). U dokumentu s textem
tlačítko řekne, že číst není co, a nabídne převod. Bez OCR-boy čte nouzově vestavěné OCR (bez kopie PDF).

Testy: 319 (dřív 308) a 23 proti skutečnému OCR-boy; zkouška sestavené aplikace má 17 kroků. Rozpočet kroků:
sken do Wordu 3 kroky.

## 0.10.0 – 2026-12-18 (volby Ondřeje 2026-12-17 „1a–8a“: nejdřív 3b)

**Sloučení přetažením** (D-062). Když do okna přetáhneš víc souborů najednou (PDF a obrázky), okno se zeptá: „Sloučit do
jednoho“ (v pořadí podle jména, vznikne nový neuložený dokument v organizéru), „Otevřít každý zvlášť“, nebo Storno.
Zaškrtnutí „Příště se neptat“ si volbu zapamatuje; vrátit jde v Nastavení („Když přetáhnu do okna víc souborů najednou“).
Jeden soubor se otevře jako dřív, soubor puštěný do organizéru se dál vloží do otevřeného dokumentu.

**Strany mezi dokumenty** (D-063). V organizéru (F4) nebo v náhledech stran: Ctrl+C strany zkopíruje, Ctrl+X vyjme, Ctrl+V
je vloží za označenou stranu v tomtéž nebo v jiném dokumentu; bez otevřeného dokumentu z nich vznikne nový. Zdrojový dokument
jde mezitím zavřít. Při čtení zůstává Ctrl+C kopírováním textu. Myší: strany táhni nad záložku jiného dokumentu, ta se po
chvilce přepne, a pusť je do dokumentu – zkopírují se tam a ve zdroji zůstanou. Vložení i vyjmutí vrací Ctrl+Z.
Příkazy jsou v nabídce Úpravy a pod pravým tlačítkem na straně; nová tlačítka na liště nepřibyla.

Testy: 308 (dřív 289) a 22 proti skutečnému OCR-boy; zkouška sestavené aplikace má 16 kroků (nově strany přes schránku
systému a sloučení přetažených souborů). Rozpočet kroků: sloučení přetažením 2 kroky, strany do jiného dokumentu tažením 3.

## 0.9.0 – 2026-12-13 (po Ondřejově zkoušce 0.8.0: tři hlasové zprávy a volby 1a 2a 3abd 4a)

**Opravy.** Převod do Wordu a Excelu šel jen poprvé: po zavření okna pracovní kopie se další už neotevřelo (až do restartu
aplikace). Teď jde opakovat libovolně, okna pracovních kopií jsou samostatná (hlavní okno jde dát před ně), stejný dokument
podruhé nabídne otevřenou kopii, a zavření hlavního okna se zeptá na neuložené pracovní kopie (D-055). Převod zamčeného PDF
z okna dostal heslo. OCR nad obrázkem (JPG, PNG…) otevřeným v okně čte – dřív „nebylo co rozpoznat“ (D-059).

**Kontrola nejistých míst** (D-056). V pracovní kopii je každé nejisté slovo zvlášť: pruh nahoře ukáže výřez originálu, co
program přečetl, jiné čtení a důvod; slovo je na originálu v červeném rámečku. „Je to správně“ (Ctrl+Enter) ho označí zeleně,
„Použít jiné čtení“ (Ctrl+J) nebo přepsání modře; F3 a Shift+F3 skáčou po žlutých. Počítadlo říká, kolik zbývá. Ve Wordu jsou
tatáž místa zvýrazněná (žlutě, zeleně, modře) a komentář u nich říká, co program přečetl a jaké bylo jiné čtení; v Excelu
mají buňky stejné barvy.

**Převod skenů a fotek čte OCR-boy** (volba 1a, D-057), když leží vedle PDF-boy: bez okna, rychlý profil, volbou důkladný;
bez něj nouzově vestavěné OCR a okno to řekne. Odstavce a tabulky skládá dál PDF-boy.

**Výsledek OCR** (D-058) říká, které soubory vznikly a kde; „Otevřít kopii s textem“ potvrdí v okně, že kopie je v nové
záložce; nové hlavní tlačítko „Zkontrolovat a převést do Wordu a Excelu…“ otevře pracovní kopii nad týmž čtením (nečte se
podruhé). U skenu a u obrázku nabízí žlutý pruh vedle OCR rovnou i „Převést do Wordu a Excelu…“.

**Obrázky** (D-059): po otevření JPG, PNG, TIFF… pruh řekne, že to není PDF a že text jde přečíst; kopie s textem je PDF
vedle obrázku. **Písmo** (D-060): řádky kopie po OCR-boy mají pár velikostí písma na dokument, ne každý řádek jinou.
Po startu se uklízejí zapomenuté dočasné složky starší dvou dnů.

Testy: 289 (dřív 266) a 22 proti skutečnému OCR-boy; zkouška sestavené aplikace má 14 kroků (nově převod třikrát po sobě).
Převod přes skutečný OCR-boy na 9 soukromých dokumentech (55 stran, jen čísla): žádná chyba, 1 145 odstavců, 45 tabulek.
Zkušební hodnoty v testech a dokumentech jsou jedna vymyšlená sada; před pushem běží kontrola proti soukromým zkušebním
dokumentům (D-061).

## 0.8.0 – 2026-12-12 (sada Boy: rozhodnutí 1a–4a z 2026-12-11)

**OCR čte OCR-boy** (1a, D-047 až D-050). Leží-li vedle PDF-boy OCR-boy 0.7.0 nebo novější, „Rozpoznat text ve skenu“ čte přes
něj: výchozí rychlý profil, volbou důkladný (asi 1,7× déle, vyplatí se u nekvalitních skenů). Textová vrstva kopie vzniká z jeho
modelu (smlouva 1) a leží na slovech i u šikmého, otočeného a vyfoceného skenu (odchylka středu slova do 1,3 bodu). Výsledek
říká, kdo četl. Bez OCR-boy nebo při jeho selhání čte dál vestavěné OCR jako nouzové a výsledek to řekne i s důvodem.
Na skutečných dokumentech (soukromá sada, jen čísla): 22 fotek 79,7 → 98,7 % znaků, 20 skenů 100 DPI 73,7 → 83,0 % (důkladně
85,4 %). „Zrušit“ i zavření okna ukončí i OCR-boy a po čtení nezůstane v dočasné složce kopie dokumentu.
Kopie z OCR si drží heslo a omezení chráněného PDF (dřív je tiše ztrácela – oprava platí i pro vestavěné OCR).

**Sada Boy** (2a, D-051): Soubor → **Otevřít v…** nabídne nástroje ze společné složky (OCR-boy, PicsViewer, Paint-Boy); Paint-Boy
dostane aktuální stranu jako obrázek. `PDFboy.exe --sloucit soubory…` složí soubory do nového dokumentu (i přes běžící okno),
`PDFboy-cli sada` vypíše, co vedle sebe PDF-boy vidí, sestavení přibalí `nastroj.json`. Popis pro ostatní nástroje: `docs/SADA_BOY.md`.

**Odeslat do** (3a, D-052): Úpravy → Zástupci v „Odeslat do“ (i tlačítko v Nastavení) přidá do nabídky Průzkumníka „PDF-boy –
sloučit do jednoho PDF“ a „PDF-boy – otevřít“; stejné okno je odebere nebo opraví po přesunu složky. Bez instalace a registru.

**Běžný úkol do tří kroků** (4a, D-053): test počítá kroky osmi běžných úkolů na skutečném okně. Vyměnit stranu má nově
klávesu Shift+F5 a Sloučit soubory Ctrl+M (dřív jen v nabídce, 4 a 3 kroky).

Testy: 266 (dřív 162) a 15 dalších proti skutečnému OCR-boy; zkouška sestavené aplikace má 13 kroků (dřív 10).
Ve Windows (sestavení 49014470246): 268 testů, všech 15 se skutečným OCR-boy 0.7.0 rozbaleným vedle sestavené aplikace.

## 0.7.0 – 2026-12-10 (vzhled schválen Ondřejem, 2a)

Okno „Převod – pracovní kopie“ (D-043): po převodu skenu, fotky nebo PDF se výsledek otevře vedle originálu, jde upravit
(písmo, zarovnání, řádky tabulek, žlutá místa ke kontrole F3) a uložit do Wordu i Excelu; tabulku jde zkopírovat do Excelu.
V dialogu převodu volba „bez okna“ (uloží rovnou jako dřív).
Během OCR a převodu jede po stránce čtecí rámeček: paprsek, dokud se strana čte, pak červený rámeček po slovech, přečtená slova
zeleně, nejistá žlutě (`ui/ocr_live.py`). O aplikaci bez zvuku a uspořádané (tučný název a verze, údaje v tabulce). Záložky
dokumentů oddělené; Ctrl+klik a Shift+klik na záložky je označí a „Soubor → Sloučit otevřené dokumenty“ (Ctrl+Shift+M) je sloučí
i s neuloženými změnami. Uložený převod z pracovní kopie se otevře ve Wordu nebo Excelu.

## 0.6.2 – 2026-12-10

Podle Ondřejovy kritiky z 2026-12-10 (snímky a hlasová zpráva).

- **Kontrolní čtení OCR hlasuje** (D-044). Dosud stačila jakákoli neshoda dvou čtení a slovo bylo nejisté, takže slabé druhé
  čtení (např. OCR z Windows bez češtiny) označilo skoro všechno. Teď sporná slova a všechna čísla přečte potřetí rozhodčí čtení
  ze zvětšených výřezů a rozhodne většina; slabší čtení, které jen ztratí háčky, se nepočítá. Na 30 vymyšlených fotkách se slabým
  druhým čtením: v případech, kde ho dřívější pojistka nechala, nejistých 145 → 62, planých poplachů 117 → 32, červená 5 → 0.
  Na všech 30 se slabým druhým čtením plané poplachy 210 → 104, červená 9 → 2. Jen Tesseract: plané poplachy 127 → 103, chybná čísla označená 94 → 100 %, tichá čísla 1 → 0 (chybných slov označeno 72 → 65 %).
- **Slovník z jazykových dat** (bez nové přílohy): slovo bez háčků, které čeština zná jen s háčky, se označí s návrhem
  („snizeno“ → „sníženo“); slovo s trojicí písmen, kterou čeština nezná, je „mimo slovník“. Velké písmeno uvnitř slova
  („verteLrogenni“) je podezřelé.
- **Textová vrstva kopie po řádcích** (D-045): řádek má jedno účaří a jednu velikost písma, velikosti na stránce se sjednotí
  do tříd. Na zkušebních stránkách 22–37 různých velikostí → 4; výběr textu drží řádek.
- **Průběh**: pruh hlásí stranu, krok („rozhodčí čtení: 14 sporných slov a všechna čísla“, „zapisuji Word“) a běžící čas.
- **Výsledek převodu se hned otevře** ve Wordu a Excelu (aplikací přiřazenou k .docx a .xlsx; vypnout v nastavení) a stavový řádek
  řekne, kam se uložil (D-046).
- **Žádné .bak**: při uložení do originálu zůstane předchozí verze jako očíslovaná kopie „soubor (1).pdf“, „(2)“… (D-046).
- Kopie po OCR má stranu, která ležela vzhůru nohama nebo na boku, otočenou správně; vlastní textovou vrstvu už aplikace
  nehlásí jako „rozbitou“ (stránka nese značku PieceInfo).

## 0.6.1 – 2026-12-08

OCR a převod podle Ondřejových skutečných skenů (D-042). Na sedmi jeho dokumentech (výplatní pásky naskenované mobilem
i vyfocené na stole, notářský zápis) s ručně přepsanou pravdou: slova 83,5 → 93,0 %, dvojice popisek → hodnota ve Wordu
70,7 → 77,7 %, v Excelu 29,8 → 69,0 %, převod 2× rychlejší. Notářský zápis 70,1 → 97,3 %: pomlčkové výplně („Za druhé: ------“)
se před čtením mažou a tmavý text s barevným nádechem ze skenovací aplikace se už nebere jako razítko. Výplatní páska
a jiné formuláře bez linek jsou ve Wordu i Excelu tabulky (dřív se četly jako dva sloupce textu), oddíly formuláře jsou v Excelu
pod sebou na jednom listu. Záhlaví a první řádky linkované tabulky, jejichž linky vybledly, patří k tabulce i tehdy,
když jsou jen dva (vybledlý laboratorní list dřív skončil jako slova po odstavcích). Čísla „14049“ (OCR spolkne úzkou mezeru tisíců) jsou v Excelu čísla, „10.2024“ zůstane text.
Měřítko na skutečných dokumentech: `tests/real_bench.py` (dokumenty a pravda zůstávají soukromě mimo repo). Srovnání
s OCR-boy: `docs/SYNC_OCR.md`.

## 0.6.0 – 2026-12-08

Převod skenu, fotky nebo PDF do Wordu a Excelu (D-041): `Nástroje → Převést do Wordu a Excelu…` (Ctrl+Shift+W, také v Export ▾)
a `PDFboy-cli prevod`. Výsledek je upravitelná struktura, ne kopie vzhledu: odstavce místo řádků s Enterem, nadpisy, tabulky
s mřížkou, razítka jako obrázky v řádku. Čísla v Excelu jako čísla, účty a rodná čísla jako text. Tabulky se přepočítají
(a × b = c, řádek Celkem) a co nesedí, je žlutě; žlutě je i nejisté čtení OCR. Zápis .docx a .xlsx vlastní, bez knihoven.
Měření na 60 vymyšlených dokumentech: tabulky se správným tvarem 100 % u PDF s textem i skenů, čísla v Excelu 98,6 %,
všechny soubory otevře Word (python-docx), Excel (openpyxl) i LibreOffice. Okno „pracovní kopie“ přijde v další verzi.

## 0.5.0 – 2026-12-08

OCR fotek z mobilu (D-040). Fotka dokumentu na stole se pozná podle okraje, který není papír; list se najde (i když přesahuje
záběr – skrytý roh se dopočítá z hran), narovná se perspektiva a rozlišení se odhadne z výšky písma. Fotka vložená do PDF
pootočená (Acrobat ji při převodu obrázku vkládá na šířku otočenou o 90°) se čte z obrázku i s otočením. Textová vrstva
kopie sedí na slovech i po narovnání. Na umělých fotkách: list přes okraj záběru znaky 71,7 → 93,6 %, čísla 72,4 → 98,6 %,
tiché chyby čísel 22 → 0; fotka vložená na šířku 77,8 → 93,9 %; dosavadní „foto mobilem“ 94,1 → 97,0 %. Skeny beze změny.
Textová vrstva z mobilní skenovací aplikace (Adobe Scan, CamScanner, Microsoft Lens…) se nabídne k „Rozpoznat znovu“ vždy:
na Ondřejově formuláři měla 37 % slov správně. Semafor u stránky, která už text má, nepíše „nepodařilo se přečíst skoro nic“.
Měření má 120 případů (2 nové druhy fotek). Nové závislosti numpy a OpenCV jen v procesu OCR, okno je nenačítá.

## 0.4.0 – 2026-12-08

Nic důležitého není schované (Ondřejova zkouška 0.3.0: „Vše jsi až moc schovala“). Řádek nabídek Soubor, Úpravy… je vidět;
☰ zůstává jen pro toho, kdo řádek schová, a k nabídkám se jde dostat vždy (v 0.3.0 schovalo staré nastavení lištu i s ☰).
Horní lišta má popisky u nejčastějších příkazů: Otevřít, Uložit, Tisk, Zpět, Znovu, Export (obrázky, text, kopie), Strany, OCR.
Ctrl+S ukládá do původního souboru (poprvé se zeptá a udělá zálohu .bak), kopie je Ctrl+Shift+S a F2. Zavření s neuloženými
změnami nabízí Uložit / Neukládat / Zrušit. Pravé tlačítko má ikony a víc voleb (podtrhnout, přeškrtnout, začernit, strana,
zobrazení, uložit, tisk). Vzhled se přiblížil PicsVieweru a Total Commanderu: lišta F2–F10 je zase vidět, hlavička panelu je modrý
pruh, pole stavového řádku jsou oddělená. Stavový řádek ukazuje počet komentářů (klik otevře jejich seznam) a dobu startu
a otevření dokumentu. Sken s rozbitou textovou vrstvou od skeneru PDF-boy pozná a nabídne „Rozpoznat znovu“: OCR v kopii starou
vrstvu nahradí. Nastavení se jednou převede (verze 4). 14 nových ikon. Ondřej schválil podle snímků z Windows 2026-12-08
(lišta F2–F10 zůstává vidět). 103 testů.

## 0.3.0 – 2026-12-08

Moderní vzhled jako výchozí, klasický zůstává volbou (Nastavení → Vzhled). Jedna horní lišta s čárovými ikonami kreslenými kódem,
vlevo pruh šesti nástrojů na stránku (výběr, komentář, fixa, text, obrázek nebo podpis, začernění) a „Všechny nástroje“ řazené podle
úkolu, vpravo pruh panelů (strany, osnova, komentáře, nálezy, složka). Řádek nabídek je pod tlačítkem ☰, lišta F2–F10 je ve výchozím
stavu skrytá; zkratky fungují dál a obojí jde zapnout v Zobrazení. Fixa je nástroj: tažením přes text zvýrazní (klávesa H). Pole
„Co chceš udělat?“ otevírá paletu příkazů. Lišta hledání a nabídka OCR jsou nahoře pod horní lištou. Úvodní stránka je list papíru
se seznamem naposledy otevřených. Staré nastavení se jednou převede na nový vzhled. CI porovnává změřený start s rozpočtem
a varuje. Návrh Ondřej posoudil na snímcích z Windows a schválil 2026-12-08. 87 testů.

## 0.2.1 – 2026-12-08

Podněty po první zkoušce na Ondřejově počítači. Text z PDF se špatnou mapou znaků (staré české dokumenty z PageMakeru a Distilleru:
kopírováním vycházelo „MyËka n·dobÌ“) se pozná a opraví – kopírování, hledání i export dávají češtinu, i když Acrobat a prohlížeč ne.
Kroky zpět a znovu jsou na liště se seznamem kroků; nová úprava po kroku zpět už kroky „znovu“ nezahodí, odloží je jako větev.
Pravé tlačítko: s označeným textem kopírovat, zvýraznit, komentář k textu; bez označení komentář a psaní na stránku.
Zvýraznění vypadá jako tah fixou (jde přepnout na rovné). Aktivní záložka dokumentu je výrazná. Ze seznamu naposledy otevřených jde
mazat (Delete, pravé tlačítko, „Vymazat seznam“). Aplikace si měří start a ukazuje ho v O aplikaci. 78 testů.

## 0.2.0 – 2026-12-07

OCR: rozpoznání textu ve skenech (čeština + angličtina) vestavěným Tesseractem z MuPDF. Narovnání sklonu a otočení stránky,
vyrovnání světla u fotek, razítka čtená zvlášť podle barvy inkoustu, tabulky s linkami i bez nich. Výstupy: prohledávatelná kopie
(obraz se nemění), text, tabulky do CSV. Semafor spolehlivosti po stranách a seznam míst ke kontrole s výřezy obrazu. Běží na pozadí
v odděleném procesu, start aplikace se nezměnil. Nabídka se objeví, jen když na skenu hledáš, kopíruješ nebo exportuješ text.
Volitelný druhý motor: OCR z Windows (česky neověřeno). Měření na 100 případech v `docs/OCR_MERENI.md`. 75 testů.

## 0.1.0 – 2026-12-07

První verze. Čtečka s dlaždicovým vykreslováním, organizér stránek, sloučení, rozdělení, vytažení, zmenšení s náhledem,
metadata, hesla, porovnání verzí, poznámky (zvýraznění, psací stroj, komentář, obrázek), začernění s ověřením,
formuláře, ověření elektronických podpisů, tisk, hledání v dokumentu i ve složce, paleta příkazů, příkazová řádka.
Přenosná složka pro Windows se staví a zkouší v GitHub Actions. 44 testů.
