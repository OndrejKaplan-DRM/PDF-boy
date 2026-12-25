"""Seznam příkazů, nabídky a lišta funkčních kláves. Jediné místo, kde se příkazy zapisují."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QMenu

from . import (annot_ui, beside, convert_ui, glyphs, link_ui, mybar, ocr_ui, ops, ops_misc, ops_pages, ops_tabs, ops_view, outline_ui,
               printing, read_ui, sendto_ui, suite_ui, tools_ui, windows)

FKEYS = [("F2", "file.save_copy", "Uložit kopii"), ("F3", "edit.find_next", "Hledat další"),
         ("F4", "view.organizer", "Organizér"), ("F5", "page.insert", "Vložit soubor"),
         ("F6", "page.split", "Rozdělit"), ("F7", "page.extract", "Vytáhnout"),
         ("F8", "page.delete", "Smazat strany"), ("F9", "view.sidebar", "Panel"), ("F10", "tool.palette", "Příkazy")]

# Varianty „Přečíst sken“ (podnabídka v Nástrojích a šipka u tlačítka na liště)
READ_MORE = ["tool.read_page", "tool.read_full", None, "tool.ocr", "tool.ocr_trial"]

OUTLINE = ["outline.add", "outline.rename", "outline.aim", "outline.remove"]
WINDOWS = ["view.move_out", "view.move_other", "view.new_window"]

MENUS = [
    ("&Soubor", ["file.open", "file.explorer", "@recent", "file.merge", "file.merge_open", None, "file.save_over", "file.save_copy", "file.save_flat", None,
                 ("Exportovat", ["file.export_images", "file.export_text"]), "file.print", "file.print_preview", None,
                 "file.info", "file.attachments", "file.reveal", "file.copy_path", "@open_in", None, "file.close", "file.quit"]),
    ("Ú&pravy", ["edit.undo", "edit.redo", None, "edit.copy", "edit.copy_lines", "edit.cut", "edit.paste", "edit.select_all", "edit.copy_page_image", None,
                 "edit.fix_text", ("Odkazy", ["link.add", None, "link.from_text", "link.remove_all"]), ("Osnova (záložky)", OUTLINE), None, "edit.find", "edit.find_next", "edit.find_prev", "edit.find_folder", None,
                 "edit.settings", "edit.keys", "edit.sendto"]),
    ("&Zobrazení", ["view.zoom_in", "view.zoom_out", "view.actual", "view.fit_page", "view.fit_width", None,
                    "view.facing", "view.beside", ("Okna", WINDOWS), ("Barvy čtení", ["view.colors_normal", "view.colors_sepia", "view.colors_dark"]), None,
                    "view.organizer", "view.sidebar", "view.toolbar", "view.my_buttons", "view.bar_buttons", "view.fkeys", "view.menubar", "view.fullscreen"]),
    ("Pře&jít", ["go.first", "go.prev", "go.next", "go.last", "go.page", None, "go.back", "go.fwd", None,
                 "go.prev_file", "go.next_file", None, "go.next_tab", "go.prev_tab", None, "go.next_diff", "go.prev_diff"]),
    ("S&tránky", ["page.rot_r", "page.rot_l", "page.rot_180", None, "page.delete", "page.extract", "page.duplicate",
                  "page.reverse", None, "page.insert", "page.replace", None, "page.split", None,
                  "page.numbers", "page.watermark", "page.crop", "page.uncrop", "page.same_size"]),
    ("&Nástroje", ["tool.shrink", None, "tool.meta", "tool.meta_clean", None, "tool.password", "tool.unlock", None,
                   "tool.compare", "tool.compare_look", None, "tool.read", ("Čtení skenu: další možnosti", READ_MORE), "tool.convert", "@tools_more",
                   None, "tool.palette"]),
    ("Nápo&věda", ["help.keys", "help.about"]),
]

# „Všechny nástroje“ v levém pruhu moderního vzhledu: řazeno podle toho, co chci udělat
TASKS = [
    ("Uspořádat strany", ["view.organizer", None, "page.rot_r", "page.rot_l", "page.delete", "page.extract", "page.duplicate",
                          "page.reverse", None, "page.insert", "page.replace", "page.split", "file.merge"]),
    ("Osnova (záložky)", OUTLINE),
    ("Upravit obsah strany", ["edit.fix_text", "annot.typewriter", "annot.image", "link.add", None, "page.numbers", "page.watermark", None,
                              "page.crop", "page.uncrop", "page.same_size"]),
    ("Poznámky a kreslení", ["annot.highlight", "annot.underline", "annot.strike", "annot.comment_sel", None,
                             "annot.note", "annot.typewriter", "annot.image", "annot.stamp", None,
                             "annot.draw_pen", "annot.draw_line", "annot.draw_arrow", "annot.draw_rect", "annot.draw_ellipse", "annot.draw_style",
                             None, "annot.edit", "annot.done", "annot.panel"]),
    ("Vyplnit a podepsat", ["form.fill", "annot.typewriter", "annot.image", "annot.stamp", None, "file.save_flat", None, "sig.verify"]),
    ("Začernit citlivé údaje", ["redact.selection", "redact.area", "redact.hits"]),
    ("Text ze skenu", ["tool.read", "tool.read_page", "tool.read_full", None, "tool.ocr", "tool.ocr_trial", None, "tool.convert"]),
    ("Heslo a metadata", ["tool.password", "tool.unlock", None, "tool.meta", "tool.meta_clean"]),
    ("Exportovat", ["file.export_images", "file.export_text", "edit.copy_page_image"]),
    None, "tool.shrink", "view.beside", "view.move_out", "tool.compare", "file.open_in", None, "tool.palette",
]


def register(win):
    c = win.cmd.add
    def tabdo(fn):
        return lambda: win.tab() and fn(win.tab())

    def viewdo(fn):                                                # zvětšení a listování: ta polovina okna, ve které právě jsem
        return lambda: ops_view.active_view(win) and fn(ops_view.active_view(win))

    c("file.open", "&Otevřít…", win.open_dialog, "Ctrl+O", doc=False, group="Soubor").setIconText("Otevřít")
    c("file.explorer", "Průzkumník: složky a náhledy PDF", win.show_explorer, "Ctrl+Shift+O", doc=False, group="Soubor").setIconText("Průzkumník")
    c("file.merge", "Sloučit soubory do nového dokumentu…", lambda: ops.merge_new(win), "Ctrl+M", doc=False, group="Soubor")
    c("file.merge_open", "Sloučit otevřené dokumenty…", lambda: ops_tabs.merge_open(win), "Ctrl+Shift+M", doc=False, group="Soubor")
    c("file.save_copy", "Uložit &kopii…", lambda: ops.save_copy(win), ["Ctrl+Shift+S", "F2"], group="Soubor").setIconText("Uložit kopii")
    c("file.save_over", "&Uložit", lambda: ops.save_over(win), "Ctrl+S", group="Soubor")      # přepis až po potvrzení a se zálohou (D-037)
    c("file.export_images", "Strany jako obrázky…", lambda: ops_pages.export_images(win), group="Export")
    c("file.export_text", "Text do souboru…", lambda: ops_pages.export_text(win), group="Export")
    c("file.print", "&Tisk…", lambda: printing.print_dialog(win), "Ctrl+P", group="Soubor")
    c("file.print_preview", "Náhled tisku…", lambda: printing.preview(win), group="Soubor")
    c("file.info", "&Vlastnosti a technické info", lambda: ops_view.show_info(win), ["Alt+Return", "Ctrl+D"], group="Soubor")
    c("file.attachments", "Přílohy v PDF…", lambda: _attachments(win), group="Soubor")
    c("file.reveal", "Otevřít umístění souboru", lambda: ops_view.reveal(win), group="Soubor")
    c("file.copy_path", "Kopírovat cestu k souboru", lambda: ops_view.copy_path(win), group="Soubor")
    c("file.open_in", "Otevřít v jiném nástroji sady Boy…", lambda: suite_ui.popup(win), group="Soubor").setIconText("Otevřít v…")
    c("file.close", "&Zavřít záložku", lambda: win.close_tab(), ["Ctrl+W", "Ctrl+F4"], group="Soubor")
    c("file.quit", "&Konec", lambda: windows.quit_all(win), "Ctrl+Q", doc=False, group="Soubor")

    c("edit.undo", "Zpět", lambda: ops_pages.undo(win, 1), "Ctrl+Z", group="Úpravy")
    c("edit.redo", "Znovu", lambda: ops_pages.undo(win, -1), ["Ctrl+Y", "Ctrl+Shift+Z"], group="Úpravy")
    c("edit.copy", "&Kopírovat", lambda: ops_view.copy(win), "Ctrl+C", group="Úpravy")
    c("edit.copy_lines", "Kopírovat text po řádcích, jak je na straně", lambda: ops_view.copy(win, lines=True), "Ctrl+Shift+C", group="Úpravy")
    c("edit.cut", "Vy&jmout strany nebo poznámku", lambda: ops_tabs.cut_pages(win), "Ctrl+X", group="Úpravy")
    c("edit.paste", "V&ložit zkopírované strany nebo poznámku", lambda: ops_tabs.paste_pages(win), "Ctrl+V", doc=False, group="Úpravy")
    c("edit.select_all", "Vybrat vše", lambda: ops_view.select_all(win), "Ctrl+A", group="Úpravy")
    c("edit.copy_page_image", "Kopírovat stranu jako obrázek", lambda: ops_view.copy_page_image(win), group="Úpravy")
    c("edit.find", "&Hledat…", win.find_open, "Ctrl+F", group="Hledání").setIconText("Hledat")
    c("edit.find_next", "Hledat další", lambda: win.find_next(1), "F3", group="Hledání")
    c("edit.find_prev", "Hledat předchozí", lambda: win.find_next(-1), "Shift+F3", group="Hledání")
    c("edit.find_folder", "Hledat ve všech PDF ve složce…", lambda: ops_view.find_in_folder(win), "Ctrl+Shift+F", doc=False, group="Hledání")
    c("edit.settings", "Nastavení…", lambda: ops_misc.settings(win), doc=False, group="Nastavení")
    c("edit.keys", "Klávesové zkratky…", lambda: ops_misc.edit_keys(win), doc=False, group="Nastavení")
    c("edit.sendto", "Zástupci v „Odeslat do“ (Průzkumník)…", lambda: sendto_ui.manage(win), doc=False, group="Nastavení")

    c("view.zoom_in", "Zvětšit", viewdo(lambda v: v.zoom_step(1)), ["Ctrl++", "Ctrl+=", "+"], group="Zobrazení").setIconText("+")
    c("view.zoom_out", "Zmenšit", viewdo(lambda v: v.zoom_step(-1)), ["Ctrl+-", "-"], group="Zobrazení").setIconText("−")
    c("view.actual", "Skutečná velikost (100 %)", viewdo(lambda v: v.set_zoom(1.0)), "Ctrl+1", group="Zobrazení")
    c("view.fit_page", "Celá strana", viewdo(lambda v: v.set_fit("page")), "Ctrl+0", group="Zobrazení").setIconText("Strana")
    c("view.fit_width", "Na šířku okna", viewdo(lambda v: v.set_fit("width")), "Ctrl+2", group="Zobrazení").setIconText("Šířka")
    c("view.facing", "Dvě strany vedle sebe", lambda on: ops_view.set_facing(win, on), "Ctrl+3", checkable=True, group="Zobrazení")
    c("view.beside", "Dva dokumenty vedle sebe", lambda on: beside.toggle(win, on), "Ctrl+4", checkable=True, group="Zobrazení")
    c("view.move_out", "Dokument do vlastního okna", lambda: windows.move_out(win), doc=False, group="Zobrazení")
    c("view.move_other", "Dokument do druhého okna", lambda: windows.move_other(win), doc=False, group="Zobrazení")
    c("view.new_window", "Nové okno", lambda: windows.another(win), "Ctrl+N", doc=False, group="Zobrazení")
    for mode, label, key in (("normal", "Běžné", ""), ("sepia", "Sépie (šetří oči)", ""), ("dark", "Tmavé (fotky zůstanou)", "Ctrl+Shift+N")):
        c(f"view.colors_{mode}", label, lambda m=mode: ops_view.toggle_colors(win, m), key, doc=False, group="Barvy čtení")
    c("view.organizer", "Organizér stránek", lambda on: ops_view.set_organizer(win, on), "F4", checkable=True, group="Zobrazení").setIconText("Organizér")
    c("view.sidebar", "Boční panel", lambda: win.dock.setVisible(not win.dock.isVisible()), "F9", doc=False, group="Zobrazení")
    c("view.toolbar", "Panel nástrojů", lambda: ops_view.toggle_bar(win, "ui.toolbar", win.toolbar), doc=False, group="Zobrazení")
    c("view.my_buttons", "Přidat vlastní tlačítko…", lambda: mybar.ask(win), doc=False, group="Zobrazení")
    c("view.bar_buttons", "Skrýt nebo vrátit tlačítka…", lambda: mybar.drop(win), doc=False, group="Zobrazení")
    c("view.fkeys", "Lišta funkčních kláves", lambda: ops_view.toggle_bar(win, "ui.fkeys", win.fkeys), doc=False, group="Zobrazení")
    c("view.menubar", "Řádek nabídek", lambda: ops_view.toggle_menubar(win), doc=False, group="Zobrazení")
    c("view.fullscreen", "Celá obrazovka", lambda: win.showNormal() if win.isFullScreen() else win.showFullScreen(), "F11", doc=False, group="Zobrazení")

    c("go.first", "První strana", viewdo(lambda v: v.goto(0)), "Ctrl+Home", group="Přejít")
    c("go.last", "Poslední strana", viewdo(lambda v: v.goto(v.vdoc.page_count - 1)), "Ctrl+End", group="Přejít")
    c("go.next", "Další strana", viewdo(lambda v: v.goto(v.current + 1, record=False)), "Ctrl+Down", group="Přejít").setIconText("►")
    c("go.prev", "Předchozí strana", viewdo(lambda v: v.goto(v.current - 1, record=False)), "Ctrl+Up", group="Přejít").setIconText("◄")
    c("go.page", "Na stranu…", lambda: ops_view.goto_page(win), "Ctrl+G", group="Přejít")
    c("go.back", "Zpět v historii skoků", viewdo(lambda v: v.back()), "Alt+Left", group="Přejít")
    c("go.fwd", "Vpřed v historii skoků", viewdo(lambda v: v.forward()), "Alt+Right", group="Přejít")
    c("go.next_file", "Další PDF ve složce", lambda: win.open_neighbour(1), "Ctrl+PgDown", group="Přejít")
    c("go.prev_file", "Předchozí PDF ve složce", lambda: win.open_neighbour(-1), "Ctrl+PgUp", group="Přejít")
    c("go.next_tab", "Další záložka", lambda: win.tabs.setCurrentIndex((win.tabs.currentIndex() + 1) % max(1, win.tabs.count())), "Ctrl+Tab", group="Přejít")
    c("go.prev_tab", "Předchozí záložka", lambda: win.tabs.setCurrentIndex((win.tabs.currentIndex() - 1) % max(1, win.tabs.count())), "Ctrl+Shift+Tab", group="Přejít")
    c("go.next_diff", "Další rozdíl mezi dokumenty", lambda: win.tell_beside("step", 1), "Alt+Down", doc=False, group="Přejít")
    c("go.prev_diff", "Předchozí rozdíl mezi dokumenty", lambda: win.tell_beside("step", -1), "Alt+Up", doc=False, group="Přejít")

    c("page.rot_r", "Otočit doprava", lambda: ops_pages.rotate(win, 90), "R", group="Stránky").setIconText("Otočit")
    c("page.rot_l", "Otočit doleva", lambda: ops_pages.rotate(win, 270), "Shift+R", group="Stránky")
    c("page.rot_180", "Otočit o 180°", lambda: ops_pages.rotate(win, 180), group="Stránky")
    c("page.delete", "Smazat strany", lambda: ops_pages.delete_pages(win), "F8", group="Stránky").setIconText("Smazat")
    c("page.extract", "Vytáhnout strany do nového souboru…", lambda: ops_pages.extract(win), "F7", group="Stránky").setIconText("Vytáhnout")
    c("page.duplicate", "Zdvojit strany", lambda: ops_pages.duplicate(win), group="Stránky")
    c("page.reverse", "Obrátit pořadí stran", lambda: ops_pages.reverse(win), group="Stránky")
    c("page.insert", "Vložit soubor (PDF, obrázky)…", lambda: ops.insert_files(win), ["F5", "Ins"], group="Stránky").setIconText("Vložit")
    c("page.replace", "Vyměnit stranu za stranu z jiného souboru…", lambda: ops_pages.replace_page(win), "Shift+F5", group="Stránky")
    c("page.split", "Rozdělit dokument…", lambda: ops_pages.split(win), "F6", group="Stránky")

    c("tool.shrink", "Zmenšit velikost souboru…", lambda: tools_ui.shrink(win), group="Nástroje")
    c("tool.meta", "Metadata…", lambda: tools_ui.edit_meta(win), group="Nástroje")
    c("tool.meta_clean", "Vymazat všechna metadata", lambda: tools_ui.clean_meta(win), group="Nástroje")
    c("tool.password", "Heslo a oprávnění…", lambda: tools_ui.set_password(win), group="Nástroje")
    c("tool.unlock", "Odstranit heslo a omezení", lambda: tools_ui.remove_password(win), group="Nástroje")
    c("tool.compare", "Porovnat s jiným PDF…", lambda: win.guarded("Porovnání se nepodařilo", beside.show, win, None, True), group="Nástroje")
    c("tool.compare_look", "Porovnat vzhled stran s jiným PDF…", lambda: tools_ui.compare_look(win), group="Nástroje")
    # Jedno tlačítko místo OCR a převodu zvlášť (volba 6a, D-065): přečte, ukáže kontrolu, ukládá až pracovní kopie.
    c("tool.read", "Přečíst sken (OCR)", lambda: read_ui.start(win), "Ctrl+Shift+R", group="Nástroje")   # „OCR“ kvůli hledání v paletě
    c("tool.read_page", "Přečíst jen tuto stranu skenu", lambda: read_ui.start(win, scope="page"), group="Nástroje")
    c("tool.read_full", "Přečíst sken důkladně (asi 1,7× déle)", lambda: read_ui.start(win, profile="plny"), group="Nástroje")
    c("tool.ocr", "OCR s volbami: kopie PDF, text a tabulky do souborů…", lambda: ocr_ui.start(win), group="Nástroje")
    c("tool.ocr_trial", "Vyzkoušet OCR na tomto dokumentu…", lambda: ocr_ui.trial(win), group="Nástroje")
    c("tool.convert", "Převést do Wordu a Excelu…", lambda: convert_ui.start(win), "Ctrl+Shift+W", group="Nástroje")
    c("tool.palette", "Paleta příkazů…", win.show_palette, ["F10", "Ctrl+Shift+P"], doc=False, group="Nástroje").setIconText("Příkazy")
    c("help.keys", "Přehled klávesových zkratek", lambda: ops_misc.show_keys(win), "F1", doc=False, group="Nápověda")
    c("help.about", "O aplikaci", lambda: ops_misc.about(win), doc=False, group="Nápověda")
    outline_ui.register(win)
    tools_ui.register_extra(win)


def _attachments(win):
    from . import attach_ui                                        # až při použití: start okna ho neplatí
    attach_ui.show(win)


def _fill(win, menu: QMenu, items):
    for it in items:
        if it is None:
            menu.addSeparator()
        elif isinstance(it, tuple):
            _fill(win, menu.addMenu(it[0]), it[1])
        elif it == "@recent":
            win.recent_menu = sub = menu.addMenu("Otevřít znovu")
            sub.aboutToShow.connect(lambda m=sub: _fill_recent(win, m))
        elif it == "@open_in":                                # sourozenci ze sady Boy: skládá se až při rozbalení
            win.open_in_menu = sub = menu.addMenu("Otevřít v…")
            sub.aboutToShow.connect(lambda m=sub: suite_ui.fill(win, m))
        elif it == "@tools_more":
            _fill(win, menu, tools_ui.EXTRA_MENU)
        else:
            menu.addAction(win.cmd[it])


def _fill_recent(win, m=None):
    m = m or win.recent_menu
    m.clear()
    for p in win.cfg.state.get("recent", [])[:20]:
        if os.path.isfile(p):
            m.addAction(p, lambda _c=False, path=p: win.open_path(path))
    if m.isEmpty():
        m.addAction("(nic)").setEnabled(False)
    else:
        m.addSeparator()
        m.addAction("Vymazat seznam…", lambda: clear_recent(win))


def clear_recent(win, path: str | None = None):
    """Odebere jeden soubor ze seznamu naposledy otevřených, nebo po potvrzení celý seznam. Soubory na disku zůstávají."""
    from . import dialogs
    if path is None and not dialogs.confirm(win, "Naposledy otevřené", "Vymazat celý seznam naposledy otevřených souborů?\n"
                                            "Soubory na disku zůstanou; zapomene se jen seznam a zapamatované strany a zvětšení."):
        return
    win.cfg.remove_recent(path)
    win.cfg.save_state()
    win._fill_welcome()


def build_menus(win):
    bar = win.menuBar()
    for title, items in MENUS:
        _fill(win, bar.addMenu(title), items)


def page_menu(win) -> QMenu:
    m = QMenu(win)
    _fill(win, m, ["page.rot_r", "page.rot_l", "page.rot_180", None, "page.delete", "page.extract", "page.duplicate",
                   None, "edit.copy", "edit.cut", "edit.paste",
                   None, "page.insert", "page.replace", None, "file.export_images", "edit.copy_page_image"])
    return m


def tab_menu(win, index: int) -> QMenu:
    """Pravé tlačítko na záložce."""
    m, tab = QMenu(win), win.tabs.widget(index)
    docs = win.all_tabs()
    m.addAction("Zavřít", lambda: win.close_tab(win.tabs.indexOf(tab)))
    m.addAction("Zavřít ostatní", lambda: win.close_others(tab)).setEnabled(any(t is not tab for t in docs))
    if tab in docs:
        m.addSeparator()
        if tab is win.tab():
            m.addAction(win.cmd["view.beside"])
        else:
            m.addAction("Ukázat vedle dokumentu, který je vpředu", lambda: beside.show(win, tab=tab)).setEnabled(win.tab() is not None)
        m.addAction("Přesunout do vlastního okna", lambda: windows.move_out(win, tab)).setEnabled(win.tabs.count() > 1)
        for w in windows.others(win):
            m.addAction(f"Přesunout do okna „{windows.name(w)}“", lambda to=w: windows.move(tab, to))
        m.addSeparator()
        for text, fn in (("Otevřít umístění souboru", ops_view.reveal), ("Kopírovat cestu k souboru", ops_view.copy_path)):
            m.addAction(text, lambda f=fn: f(win, tab)).setEnabled(bool(tab.path))
    return m


def view_menu(win) -> QMenu:
    """Místní nabídka stránky (pravé tlačítko). S označeným textem je nahoře to, co se s textem dělá nejčastěji (jako
    v Acrobatu): kopírovat, zvýraznit, podtrhnout, přeškrtnout, komentář, začernit; bez označení komentář, psaní, obrázek
    nebo podpis na místo kliknutí. Pod tím strana, zobrazení, zpět a znovu, uložit a tisk; ikony jako v liště (D-038)."""
    m = QMenu(win)
    tab = win.tab()
    if tab and not tab.organizer() and tab.view.sel_range():
        _fill(win, m, ["edit.copy", None, "annot.highlight",
                       ("Zvýraznit jinou barvou", ["annot.highlight_zelená", "annot.highlight_růžová", "annot.highlight_modrá"]),
                       "annot.underline", "annot.strike", "annot.comment_sel", None, "edit.fix_text", "link.add", "redact.selection", "outline.add", "edit.find"])
    else:
        if tab and (hit := link_ui.at_cursor(win)):                             # na odkazu nejdřív to, co se dělá s ním
            _fill(win, m, ["link.open", "link.copy", "link.edit", *(["link.remove"] if hit[1].n >= 0 else []), None])
        if tab and not tab.organizer() and annot_ui.at_cursor(win):          # na poznámce nejdřív to, co se dělá s ní
            _fill(win, m, ["annot.edit", "annot.done", "edit.copy", "annot.delete", None])
        paste = ["edit.paste"] if "note" in (ops_tabs.clip(win) or {}) else []                    # zkopírovaná poznámka sem, na místo kliknutí
        _fill(win, m, ["annot.note", "annot.typewriter", "annot.image", "annot.stamp", *paste, None, "edit.fix_here", None,
                       "edit.select_all", "edit.find", "edit.copy_page_image"])
    _fill(win, m, [None, ("Strana", ["page.rot_r", "page.rot_l", "page.rot_180", None, "page.delete", "page.extract",
                                     "page.duplicate", "page.insert"]),
                   ("Zobrazení", ["view.zoom_in", "view.zoom_out", "view.actual", "view.fit_width", "view.fit_page", "view.facing"]),
                   None, "edit.undo", "edit.redo", None, "file.save_over", "file.save_copy", "file.print", None, "file.info"])
    for sub in m.actions():                                   # podnabídky s ikonou, ať jsou vidět stejně jako příkazy
        if sub.menu() is not None and sub.text() in ("Strana", "Zobrazení", "Zvýraznit jinou barvou"):
            sub.setIcon(glyphs.icon({"Strana": "pages", "Zobrazení": "fit_page", "Zvýraznit jinou barvou": "marker"}[sub.text()]))
    return m


def welcome_remove(win, item):
    path = item.data(0x0100) if item else None                     # Qt.UserRole
    if path:
        clear_recent(win, path)


def welcome_menu(win, item, pos):
    m = QMenu(win)
    path = item.data(0x0100) if item else None
    if path:
        m.addAction("Otevřít", lambda: win.open_path(path))
        m.addAction("Odebrat ze seznamu\tDel", lambda: clear_recent(win, path))
        m.addSeparator()
    m.addAction("Vymazat celý seznam…", lambda: clear_recent(win))
    m.exec(pos)
