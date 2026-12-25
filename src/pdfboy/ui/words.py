"""Hledání příkazů slovy, jak je říkají lidé: „spojit pdf“, „vytisknout“, „zaheslovat“, „tmavý režim“, „podepsat“.

Názvy v nabídkách zůstávají krátké, tady jsou k nim slova navíc. Hledá se bez háčků a snese jiný tvar slova
(„smazání stránky“ najde „Smazat strany“). Nejdřív jdou příkazy, kde sedí název, potom ty podle slov navíc."""
from __future__ import annotations

from ..core.search import fold

PAGE = "stránka stránku stránky stránek stránkami list listy listů"
WORDS = {
    "file.open": "načíst otevření open",
    "file.explorer": "procházet složky strom adresář soubory náhledy explorer",
    "file.merge": "dát spojování spojit spojení sloučení sloučit dohromady kombinovat pdf merge combine join přidat více souborů",
    "file.merge_open": "spojování spojit spojení sloučení otevřené záložky dohromady pdf merge combine",
    "file.save_copy": "uložit jako save as kopie jiný název jinam",
    "file.save_flat": "podpis natrvalo sloučit poznámky se stránkou zploštit zamknout nesmazatelné flatten uložit jako formulář needitovatelný",
    "file.save_over": "uložení save přepsat původní",
    "file.export_images": "uložit jako jpg jpeg png tiff obrázek obrázky fotka převést převod export image",
    "file.export_text": "uložit jako txt převést převod vytáhnout text export",
    "file.print": "vytisknout tisknout tiskárna oboustranně brožura print",
    "file.print_preview": "vytisknout tisknout před tiskem preview",
    "file.attachments": "příloha přiložit přidat soubor sponka vložený isdoc faktura xml elektronická fakturace portfolio zfo attachment",
    "file.info": "kolik stran informace vlastnosti velikost autor počet stran verze písma fonty podrobnosti properties",
    "file.reveal": "uložený přejmenovat složka průzkumník kde je soubor ukázat adresář",
    "file.copy_path": "umístění adresa schránka",
    "file.open_in": "upravit obrázek paint pics ocr jiný program",
    "file.close": "close",
    "file.quit": "ukončit vypnout zavřít program exit",
    "edit.undo": "vrátit krok zpět odvolat undo",
    "edit.redo": "zopakovat vpřed redo",
    "edit.copy": "copy schránka text komentář poznámka podpis razítko",
    "edit.cut": "cut přesunout komentář podpis razítko " + PAGE,
    "edit.paste": "paste přidat ze schránky komentář podpis razítko na všechny strany " + PAGE,
    "edit.select_all": "výběr označit všechno select all",
    "edit.copy_page_image": "snímek výřez jpg png schránka fotka " + PAGE,
    "edit.find": "najít vyhledat hledání search find lupa slovo text",
    "edit.find_next": "najít vyhledat",
    "edit.find_prev": "najít vyhledat",
    "edit.find_folder": "najít vyhledat ve více souborech všech dokumentech složka fulltext",
    "edit.settings": "možnosti předvolby volby konfigurace options settings",
    "edit.keys": "klávesy změnit zkratku přemapovat shortcuts",
    "edit.sendto": "pravé tlačítko kontextová nabídka windows",
    "view.zoom_in": "lupa přiblížit větší zoom",
    "view.zoom_out": "lupa oddálit menší zoom",
    "view.actual": "původní velikost měřítko sto procent zoom",
    "view.fit_page": "přizpůsobit celou stránku oknu zoom",
    "view.fit_width": "přizpůsobit šířce zoom",
    "view.facing": "dvoustrana dvojstrana kniha two pages dvě stránky",
    "view.move_out": "druhý monitor nové samostatné okno záložka záložku vytáhnout odtrhnout oddělit přesunout detach tab new window",
    "view.move_other": "vrátit záložku zpátky spojit okna přesunout do jiného okna hlavní okno monitor move tab window",
    "view.new_window": "otevřít další prázdné druhé okno monitor new window",
    "view.colors_normal": "světlý režim bílé pozadí barvy light",
    "view.colors_sepia": "teplé barvy oči šetrné pozadí",
    "view.colors_dark": "temný tmavý režim noční noc černé pozadí inverze dark night mode",
    "view.organizer": "prohodit přesunout posunout strany změnit vybrat přeuspořádat seřadit pořadí přeházet přehled miniatury náhledy organize " + PAGE,
    "view.sidebar": "záložky osnova obsah náhledy miniatury přílohy poznámky postranní levý",
    "view.toolbar": "ikony tlačítka lišta horní",
    "view.my_buttons": "přizpůsobit upravit lištu vlastní tlačítka připnout oblíbené příkazy customize toolbar pin",
    "view.bar_buttons": "přizpůsobit upravit lištu skrýt tlačítko odebrat ubrat ikony výchozí obnovit customize toolbar hide",
    "view.fkeys": "spodní lišta",
    "view.menubar": "menu nabídka",
    "view.fullscreen": "prezentace promítat fullscreen přes celou obrazovku",
    "go.first": "začátek stránka",
    "go.last": "konec stránka",
    "go.next": "listovat stránka",
    "go.prev": "listovat stránka",
    "go.page": "přejít číslo skočit " + PAGE,
    "go.back": "návrat odkaz",
    "go.next_file": "listovat soubory",
    "go.prev_file": "listovat soubory",
    "page.rot_r": "naležato nastojato otočení pootočit natočit narovnat rotace na šířku na výšku rotate vzhůru nohama " + PAGE,
    "page.rot_l": "naležato nastojato otočení pootočit natočit rotace na šířku na výšku rotate " + PAGE,
    "page.rot_180": "překlopit otočení vzhůru nohama převrátit rotate " + PAGE,
    "page.delete": "odstranit vymazat vyhodit odebrat smazání delete remove " + PAGE,
    "page.extract": "vyjmout oddělit vybrat uložit jen některé extrahovat extract " + PAGE,
    "page.duplicate": "duplikovat kopie kopírovat " + PAGE,
    "page.reverse": "převrátit opačné obráceně pozpátku " + PAGE,
    "page.insert": "naskenovat naskenovaná přidat doplnit připojit vložení sken fotka insert pdf " + PAGE,
    "page.replace": "nahradit vyměnit výměna podepsaná strana replace " + PAGE,
    "page.split": "rozsekat rozpůlit rozdělení rozpojit rozstříhat po stránkách oddělit split " + PAGE,
    "tool.shrink": "velký velikost mail komprese komprimovat zmenšení menší pdf do mailu příloha optimalizovat dpi megabajty compress reduce",
    "tool.meta": "autor název titul vlastnosti upravit skryté údaje",
    "tool.meta_clean": "anonymizovat autor skryté údaje soukromí odstranit",
    "tool.password": "zamknout zaheslovat zabezpečit šifrovat zakázat tisk kopírování ochrana encrypt protect",
    "tool.unlock": "odemknout odheslovat zrušit heslo povolit tisk kopírování odstranit ochranu unlock",
    "tool.compare": "srovnání porovnání rozdíly verze změny srovnat diff compare",
    "tool.compare_look": "srovnání porovnání rozdíly obrázky skeny podpis verze srovnat vizuálně diff compare",
    "view.beside": "rozdělit okno polovina zároveň současně synchronní posouvání rolování druhý dokument vedle split side by side",
    "go.next_diff": "porovnání změna rozdíly next",
    "go.prev_diff": "porovnání změna rozdíly zpět",
    "tool.read": "rozpoznat text naskenovaný přepsat vytáhnout text z obrázku fotka prohledávatelné kopírovat scan",
    "tool.read_page": "rozpoznat text naskenovaná ocr",
    "tool.read_full": "rozpoznat text naskenovaný ocr přesně kvalita",
    "tool.ocr": "rozpoznat text prohledávatelné pdf csv tabulky",
    "tool.convert": "editace uložit jako docx xlsx doc xls převod upravit tabulka převést export convert editovat",
    "tool.palette": "hledat funkci příkaz",
    "annot.highlight": "zvýraznění zvýrazňovač podbarvit žlutě označit highlight marker",
    "annot.comment_sel": "poznámka komentovat připomínka",
    "annot.underline": "podtržení underline",
    "annot.strike": "přeškrtnutí škrtnout strikethrough",
    "annot.typewriter": "psaní napsat dopsat psát přidat text vepsat vyplnit textové pole popisek křížek fajfka datum",
    "annot.note": "poznámka lísteček bublina připomínka comment note",
    "annot.image": "podepsat vložit podpis fajfka logo fotka naskenovaný sign signature stamp",
    "annot.delete": "odstranit komentář zvýraznění",
    "annot.edit": "přepsat změnit opravit komentář text psaný editovat úprava popisek",
    "annot.done": "vyřízeno hotovo dokončeno splněno zaškrtnout odškrtnutí komentář fajfka resolve done checkmark",
    "outline.add": "nová záložka obsah kapitola bookmark outline",
    "outline.rename": "přejmenovat záložku přepsat název kapitoly obsah bookmark",
    "outline.aim": "změnit cíl záložky kam vede strana bookmark destination",
    "outline.remove": "odstranit záložku kapitolu obsah bookmark",
    "annot.panel": "komentáře přehled poznámka",
    "form.fill": "vyplnění formuláře políčka kolonky zaškrtnout žádost form",
    "sig.verify": "podpis podepsaný certifikát platnost ověření elektronický digitální",
    "redact.selection": "schovat začernění zakrýt skrýt anonymizovat cenzura vymazat citlivé osobní údaje rodné číslo gdpr redact",
    "redact.area": "schovat začernění zakrýt skrýt anonymizovat cenzura vymazat citlivé osobní údaje rodné číslo gdpr redact",
    "redact.hits": "začernit všude všechna slova najednou hledání anonymizovat jméno rodné číslo gdpr redact search",
    "link.add": "hypertext proklik klikací webová adresa url mail přejít na stranu vložit odkaz link hyperlink",
    "link.open": "kliknout web url stránka link",
    "link.copy": "url web mail link",
    "link.edit": "upravit přepsat opravit adresu jinam url link",
    "link.remove": "zrušit smazat vymazat hypertext link",
    "link.from_text": "automaticky vytvořit rozpoznat klikací webové adresy url maily link",
    "link.remove_all": "zrušit smazat vymazat vyčistit hypertext link",
    "edit.fix_text": "upravit přepsat změnit text editovat editace oprava překlep pravopis edit",
    "annot.stamp": "schváleno zaplaceno kopie vzor koncept důvěrné neplatné datum stamp otisk",
    "annot.draw_pen": "kreslit malovat tužka pero podpis rukou freehand draw",
    "annot.draw_line": "kreslit linka přímka line",
    "annot.draw_arrow": "kreslit ukázat arrow",
    "annot.draw_rect": "kreslit rámeček zarámovat box čtverec",
    "annot.draw_ellipse": "kreslit kolečko kruh zakroužkovat ovál",
    "annot.draw_style": "barva čáry tloušťka kreslení",
    "page.numbers": "číslování očíslovat stránky číslo strany záhlaví zápatí pata hlavička bates header footer",
    "page.watermark": "vodotisk podtisk kopie koncept watermark",
    "page.crop": "ořezat ořez oříznutí okraje výřez crop margins",
    "page.uncrop": "vrátit okraje celá strana",
    "page.same_size": "sjednocení formát papíru rozměr a3 a5 zmenšit zvětšit stejné stejná měřítko přizpůsobit resize scale",
    "help.keys": "klávesy shortcuts nápověda návod",
    "help.about": "verze programu licence nápověda",
}


PARTLY = 10
FILLER = set(fold("a do z ze na v ve s se k u pro pdf dokument dokumentu soubor souboru").split())     # samy nic neříkají


def _hit(token: str, words: list[str]) -> bool:
    """Sedí začátek slova? Koncovka smí být jiná: „smazání“ × „smazat“, „stránku“ × „strany“."""
    need = max(4, len(token) - 3)
    return any(w[:need] == token[:need] for w in words if len(w) >= need) if len(token) >= 4 else False


def rank(text: str, title: str, group: str, cid: str) -> int | None:
    """Jak dobře příkaz odpovídá napsanému textu (0 = nejlépe), None = vůbec."""
    tokens = fold(text).split()
    tokens = [t for t in tokens if t not in FILLER] or tokens
    if not tokens:
        return 0
    name = fold(title)
    if all(t in name for t in tokens):
        return 0
    more = f"{name} {fold(group)}"
    if all(t in more for t in tokens):
        return 1
    extra = fold(WORDS.get(cid, "")).split()
    if all(t in more or any(w.startswith(t) for w in extra) for t in tokens):
        return 2
    near = more.replace("(", " ").replace("/", " ").split() + extra
    miss = sum(not (t in more or any(w.startswith(t) for w in extra) or _hit(t, near)) for t in tokens)
    if not miss:
        return 3
    good = any(len(t) >= 4 and (t in name or any(w.startswith(t) for w in extra) or _hit(t, near)) for t in tokens)
    return PARTLY + miss if good else None                   # sedí jen část slov: ukázat, jen když nic lepšího není
