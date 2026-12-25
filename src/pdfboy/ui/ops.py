"""Obsluha příkazů nad soubory: uložit, sloučit, vložit. Každá funkce bere hlavní okno.
Strany dokumentu: ops_pages.py; schránka, zobrazení a hledání ve složce: ops_view.py; víc záložek naráz: ops_tabs.py."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog

from ..core import catalog, safeio
from ..core.vdoc import IMAGE_EXT, NeedsPassword, VDoc, WrongPassword
from . import dialogs, windows

INSERT_FILTER = ("PDF a obrázky (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;PDF (*.pdf);;Vše (*)")


def _msg(win, text: str, ms: int = 6000):
    win.statusBar().showMessage(text, ms)


def _base(tab) -> tuple[str, str]:
    """(složka, jméno bez přípony) aktuálního dokumentu; u nového dokumentu poslední použitá složka."""
    if tab.path:
        return os.path.dirname(tab.path), os.path.splitext(os.path.basename(tab.path))[0]
    src = tab.vdoc.main
    folder = tab.vdoc.home or (os.path.dirname(src.path) if src else tab.win.cfg.state.get("last_dir", os.path.expanduser("~")))
    return folder, os.path.splitext(tab.vdoc.label)[0] or "sloučeno"


# ---------- ukládání ----------
def _sign_ok(win, tab) -> bool:
    if tab.vdoc.dirty and tab.vdoc.has_signatures():
        return dialogs.confirm(win, "Podepsaný dokument",
                               "Dokument obsahuje elektronický podpis.\n\nV uložené upravené verzi už podpis nebude platný "
                               "(každá změna obsahu ho zneplatní). Originál na disku zůstane beze změny, pokud ho nepřepíšeš.\n\nPokračovat?",
                               "Uložit bez platného podpisu", "Storno", danger=True)
    return True


def plural(n: int, one: str = "strana", few: str = "strany", many: str = "stran") -> str:
    return f"{n} {one if n == 1 else few if 2 <= n <= 4 else many}"


def shortened(lines: list[str], most: int = 12) -> list[str]:
    """Řádky do dialogu, aby se vešel na obrazovku; kolik se jich nevešlo, se vždycky řekne."""
    return lines if len(lines) <= most else [*lines[:most], f"… a {plural(len(lines) - most, 'další', 'další', 'dalších')}"]


def _pages(rows: list[int], most: int = 8) -> str:
    """Čísla stran do věty: strana 3; strany 2, 5 a 9."""
    names = [str(r + 1) for r in rows]
    if len(names) > most:
        return f"strany {', '.join(names[:most])} a další ({len(names)} stran)"
    return f"strany {', '.join(names[:-1])} a {names[-1]}" if len(names) > 1 else f"strana {names[0]}"


def _quoted(items: list[str], most: int = 3) -> str:
    short = [f"„{t if len(t) <= 40 else t[:39] + '…'}“" for t in items]
    return ", ".join(short[:most]) + (f" a další ({len(short)})" if len(short) > most else "")


def _look_elsewhere(win, vdoc, texts: list[str], stop: str):
    """Hledání začerněného údaje jinde v dokumentu; u dlouhého je vidět průběh a tlačítkem `stop` jde ukončit."""
    from ..core import leftover
    prog = dialogs.Progress(win, "Hledám začerněný údaj i jinde v dokumentu…", stop=stop)
    try:
        return leftover.find(vdoc, texts, prog.step)
    finally:
        prog.close()


def _cut_short(vdoc, found) -> str:
    if found.done:
        return ""
    return f"prohledáno prvních {found.searched} z {vdoc.page_count} stran" if found.searched < vdoc.page_count else "strany prohledané, skryté údaje ne"


def _elsewhere(win, tab, path: str, said: str) -> bool:
    """Začerněný údaj je v souboru ještě jinde (další strany, název dokumentu, záložky, komentáře, skryté údaje): řekne kde a nabídne, co s tím.
    Vrací, jestli se má ukládat."""
    from ..core import annots, leftover
    from .annot_ui import _after_edit
    vdoc = tab.vdoc
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        texts = leftover.secrets(vdoc)
        found = _look_elsewhere(win, vdoc, texts, "Nehledat")
    except Exception as e:                                         # hledání je pomoc navíc, uložení kvůli němu nesmí uvíznout
        texts, found = [], leftover.Found(done=True)
        said += f"\n\nNepodařilo se zjistit, jestli stejný údaj není v dokumentu i jinde ({e}). Zkontroluj ho hledáním."
    finally:
        QGuiApplication.restoreOverrideCursor()
    vdoc.redact_clean = []
    named = leftover.mentions(texts, os.path.basename(path), login=True)
    rename = f"\n\nZačerněný údaj je i ve jménu souboru „{os.path.basename(path)}“. To neměním, ulož ho pod jiným." if named else ""
    if not found:
        rename += f"\n\nHledání jinde v dokumentu nedoběhlo ({short}), stejný údaj tam může být." if (short := _cut_short(vdoc, found)) else ""
        return dialogs.confirm(win, "Začernění", said + rename + "\n\nPokračovat?", "Začernit a uložit", "Storno", danger=True)
    where = [f"• {_pages(list(found.marks))}: {plural(found.places, 'místo', 'místa', 'míst')}"] if found.marks else []
    where += [f"• vlastnosti dokumentu: {', '.join(found.title)}"] if found.title else []
    where += [f"• {'záložka' if len(found.outline) == 1 else 'záložky'}: {_quoted(found.outline)}"] if found.outline else []
    where += [f"• komentář: {_pages(found.notes)}"] if found.notes else []
    where += [f"• adresa, na kterou vede odkaz: {_pages(found.links)}"] if found.links else []
    where += [f"• text, který na straně není vidět (za ořezem, ve vypnuté vrstvě): {_pages(found.behind)}"] if found.behind else []
    where += [f"• skryté údaje: {', '.join(found.unseen)}"] if found.unseen else []
    where += [f"({_cut_short(vdoc, found)})"] if not found.done else []
    every = ["Začernit i tam a uložit", "Nejdřív mi to ukaž"] if found.marks else ["Smazat i tam a uložit"]
    pick, _ = dialogs.choose(win, "Začerněný údaj je i jinde", f"{said}\n\nStejný údaj ({_quoted(found.what)}) je ale v dokumentu ještě jinde:\n"
                             + "\n".join(where) + rename, [*every, "Uložit jen s označenými"])
    if pick is None:
        return False
    if pick == len(every):
        return True
    if not found.done:
        found = win.guarded("Dokument nejde prohledat", _look_elsewhere, win, vdoc, texts, "Storno") or found
        if not found.done:
            return False
    if found.marks:
        annots.redact_many(vdoc, found.marks)
        _after_edit(win, tab)
    if pick == 1:
        row = min(found.marks)
        tab.set_organizer(False)
        tab.view.show_rect(row, found.marks[row][0])
        _msg(win, f"K začernění přidáno: {plural(found.places, 'místo', 'místa', 'míst')}. Projdi je a ulož znovu (F2). Ctrl+Z je vrátí.", 0)
        return False
    vdoc.redact_clean = texts
    return True


def _theirs(win, tab, n: int) -> bool | None:
    """Místa, která k začernění jen označil jiný program: provést, nechat být, nebo storno (None). Nechat být platí i pro další
    uložení dokumentu."""
    if n <= getattr(tab, "theirs_kept", 0):
        return False
    pick, _ = dialogs.choose(win, "Označeno, ale nezačerněno",
                             f"V dokumentu {'jsou' if 2 <= n <= 4 else 'je'} {plural(n, 'místo', 'místa', 'míst')}, "
                             f"{'které' if n == 1 else 'která'} k začernění jen označil jiný program. Text pod {'ním' if n == 1 else 'nimi'} "
                             "v souboru pořád je a dá se přečíst.", ["Začernit natrvalo", "Nechat jen označené"])
    if pick == 1:
        tab.theirs_kept = n
    return None if pick is None else pick == 0


def _redact_ok(win, tab, path: str = "", stays: str = "") -> bool:
    """Zeptá se na začernění, které se při uložení provede. Vrací, jestli se má ukládat. `stays` = kopie vedle s čitelnou verzí."""
    vdoc = tab.vdoc
    own, theirs = vdoc.marked()
    if theirs and not own and not vdoc.redact_theirs:
        go = _theirs(win, tab, theirs)
        if not go:
            return go is False
        vdoc.redact_theirs = True
    if not vdoc.redact_pending or _black_out(win, tab, path, own, theirs, stays):
        return True
    vdoc.redact_theirs = False
    return False


def _black_out(win, tab, path: str, own: int, theirs: int, stays: str) -> bool:
    from ..core import attach, redact
    fields, notes = redact.losses(tab.vdoc)
    text = f"V ukládaném souboru bude nevratně začerněno oblastí: {own + theirs}."
    if own and theirs:
        text += f" Z toho označených dřív v jiném programu: {theirs}."
    text += "\nObsah pod nimi (text i obraz) se odstraní a ověřím, že tam nic nezbylo."
    gone = [f"{what}: {k}" for what, k in (("poznámky", notes), ("pole formuláře", fields)) if k]
    if gone:
        text += f"\n\nS obsahem zmizí i to, co na něm leží ({', '.join(gone)})."
    if attached := attach.count(tab.vdoc):
        text += f"\n\nSoubor má v sobě přílohy ({attached}). Těch se začernění netýká, zkontroluj, co v nich je."
    if stays:
        text += f"\n\nPůvodní čitelná verze zůstane vedle jako „{stays}“. Dál posílej jen začerněný soubor."
    return _elsewhere(win, tab, path, text)


def _tell_pictures(win, rows: list[int]) -> None:
    """Po uložení řekne, které strany se při začernění musely nahradit svým obrazem a co to znamená."""
    where = ("Strana " if len(rows) == 1 else "Strany ") + ", ".join(str(r + 1) for r in rows)
    dialogs.info(win, "Začerněná strana je teď obrázek", f"{where}: pod pruhem byl obsah, který z PDF nejde vyjmout po částech (výplň "
                 "vzorkem nebo maska). Aby tam nic nezůstalo, je místo něj uložený obraz celé strany.\n\nVypadá stejně, ale text na ní "
                 "nejde označit ani hledat. Vrátí ho „Přečíst sken“.")


class SavedBeside(OSError):
    """Originál nešlo vyměnit, ale nová verze je celá uložená vedle (args[0] = cesta)."""


def _stamp(path: str) -> tuple | None:
    """Podle čeho se pozná, že soubor na disku je pořád ten, který jsme zapsali: (čas změny, velikost)."""
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def _own_locked(vdoc, path: str) -> bool:
    """Cíl je náš vlastní soubor, který kvůli velikosti čteme rovnou z disku (na disku je proto zamčený)."""
    here = os.path.abspath(path)
    return any(os.path.abspath(s.path) == here and s.data is None and s.kind == "pdf" for s in vdoc.sources)


def _write_locked(win, tab, path: str) -> None:
    """Uložení přes vlastní zamčený soubor: hotová kopie vedle, pustit originál, vyměnit a otevřít znovu."""
    tmp = safeio.unique_path(os.path.splitext(path)[0] + " (nová verze).pdf")
    tab.vdoc.save_as(tmp)
    for s in tab.vdoc.sources:
        s.doc.close()
    try:
        safeio.swap(tmp, path)
    except OSError as e:
        win.reload_tab(tab, tmp)                                   # práce je celá v kopii vedle, záložka jede dál nad ní
        raise SavedBeside(tmp) from e
    win.reload_tab(tab, path)


def _original(win, tab, path: str, keep: bool) -> str:
    """Jméno kopie vedle, ve které po přepsání vlastního souboru zůstane jeho původní verze: ta, která teď vznikne, nebo ta z dřívějška."""
    here = os.path.abspath(path)
    if not tab.path or os.path.normcase(os.path.abspath(tab.path)) != os.path.normcase(here):
        return ""
    copy = safeio.backup_name(here) if keep else win.shared.kept.get(here, "")
    return os.path.basename(copy) if keep or os.path.isfile(copy) else ""


def _write(win, tab, path: str, again: bool = True, keep: bool = False) -> bool:
    """Uloží dokument do souboru. Zapisuje se vedle a ověřuje před výměnou (VDoc.save_as), takže nepovedené uložení nechá
    cíl i práci v okně, jak byly. Záložka jede dál i s historií; znovu se načítá, jen když se uložením mění i dokument
    v paměti (začernění, heslo, metadata). `keep` = dosavadní soubor zůstane vedle jako očíslovaná kopie; vzniká až po
    všech otázkách, aby po zrušeném uložení nezbyla."""
    vdoc = tab.vdoc
    if not _redact_ok(win, tab, path, _original(win, tab, path, keep)):
        return False
    reload = bool(vdoc.redact_pending or vdoc.encrypt is not None or vdoc.meta_override is not None or vdoc.strip_xmp)
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        with safeio.keeping(path, keep) as kept:
            if _own_locked(vdoc, path):
                _write_locked(win, tab, path)
            else:
                vdoc.save_as(path, expect=vdoc.page_count)
                if reload:
                    win.reload_tab(tab, path)
                else:
                    win.tab_saved(tab, path)
    except Exception as e:
        QGuiApplication.restoreOverrideCursor()
        return _save_failed(win, tab, path, e, again)
    QGuiApplication.restoreOverrideCursor()
    if kept:
        win.shared.kept[os.path.abspath(path)] = kept
    _msg(win, f"Uloženo: {path} ({safeio.human_size(os.path.getsize(path))})", 8000)
    if vdoc.redact_pictures:
        _tell_pictures(win, vdoc.redact_pictures)
    return True


def _save_failed(win, tab, path: str, e: Exception, again: bool) -> bool:
    """Nepovedené uložení: řekne proč, že se nic neztratilo, a nabídne uložit jinam."""
    if isinstance(e, SavedBeside):
        dialogs.error(win, "Originál nejde přepsat", f"{path}\n\nSoubor má otevřený jiný program, nebo je jen pro čtení. Originál zůstal "
                      f"beze změny.\n\nNová verze je uložená vedle jako „{os.path.basename(e.args[0])}“ a okno teď pracuje s ní.")
        return False
    why = str(e) or type(e).__name__
    if isinstance(e, safeio.TargetBusy):
        why = "Soubor má otevřený jiný program (třeba Acrobat nebo Word), nebo je jen pro čtení."
    elif isinstance(e, OSError) and e.strerror:
        why = {13: "Do té složky nejde zapisovat.", 28: "Na disku není místo."}.get(e.errno, e.strerror)
    was = "Původní soubor už je vyměněný a nový na disku není celý. Tvoje úpravy jsou dál v okně, ulož je hned na jiný disk." \
        if isinstance(e, safeio.Incomplete) else "Originál zůstal beze změny a tvoje úpravy jsou dál v okně."
    text = f"{path}\n\n{why}\n\n{was}"
    beside = safeio.unique_path(path)
    if not again:
        dialogs.error(win, "Uložení se nepodařilo", text)
        return False
    pick, _ = dialogs.choose(win, "Uložení se nepodařilo", text,
                             [f"Uložit vedle jako „{os.path.basename(beside)}“", "Vybrat jiné místo…"], cancel="Zpět k dokumentu")
    if pick is None:
        return False
    if pick == 0:
        return _write(win, tab, beside, again=False)
    other = dialogs.save_path(win, "Uložit kopii", beside, "pdf")
    if not other:
        return False
    other += "" if other.lower().endswith(".pdf") else ".pdf"
    over = os.path.exists(other)
    if over and _open_elsewhere(win, other, tab) and not target_ok(win, other, keep=False):
        return False
    return _write(win, tab, other, again=False, keep=over)


def target_ok(win, path: str, what: str = "soubor", keep: bool = True) -> bool:
    """Smí se do cesty zapsat výstup příkazu (vytažené strany, text…)? Otevřený dokument se nepřepíše nikdy, jiný existující
    soubor jen po potvrzení; předchozí verze zůstane jako očíslovaná kopie (keep=False: udělá ji až zápis)."""
    if _open_elsewhere(win, path):
        dialogs.error(win, "Tenhle soubor je otevřený", f"{path}\n\nDokument otevřený v okně výstupem nepřepíšu. Zvol jiné jméno.")
        return False
    if not os.path.exists(path):
        return True
    if not dialogs.confirm(win, "Soubor už existuje", f"{path}\n\nPřepsat ho? Dosavadní {what} zůstane vedle jako "
                           f"„{os.path.basename(safeio.backup_name(path))}“.", "Přepsat", "Storno", danger=True):
        return False
    try:
        if keep:
            safeio.backup(path)
    except OSError as e:
        dialogs.error(win, "Zálohu nejde vytvořit", f"{e}\n\nSoubor nepřepisuji.")
        return False
    return True


def _open_elsewhere(win, path: str, tab=None) -> bool:
    here = os.path.normcase(os.path.abspath(path))
    return any(t is not tab and t.path and os.path.normcase(os.path.abspath(t.path)) == here for t in windows.tabs(win))


def save_copy(win, path: str | None = None) -> bool:
    tab = win.tab()
    if not tab or not _sign_ok(win, tab):
        return False
    asked = False
    if path is None:
        folder, base = _base(tab)
        default = safeio.copy_name(os.path.join(folder, base + ".pdf"), win.cfg.get("save.suffix")) if tab.path \
            else safeio.unique_path(os.path.join(folder, base + ".pdf"))
        path = dialogs.save_path(win, "Uložit kopii", default, "pdf")
        if not path:
            return False
        asked = True                                               # na existující jméno se zeptal už dialog systému
    if not path.lower().endswith(".pdf"):
        path, asked = path + ".pdf", False                         # …ale na jméno s doplněnou příponou ne
    path = os.path.abspath(path)
    if tab.path and os.path.normcase(path) == os.path.normcase(os.path.abspath(tab.path)):
        return save_over(win, asked=False)
    over = os.path.exists(path)
    if over and (not asked or _open_elsewhere(win, path, tab)) and not target_ok(win, path, keep=False):
        return False
    return _write(win, tab, path, keep=over)


def save_over(win, asked: bool = False) -> bool:
    tab = win.tab()
    if not tab:
        return False
    if not tab.path or not tab.path.lower().endswith(".pdf"):
        return save_copy(win)
    if not _sign_ok(win, tab):
        return False
    foreign = tab.changed_on_disk()                            # soubor mezitím přepsal jiný program
    if foreign:
        copy = safeio.copy_name(tab.path, win.cfg.get("save.suffix"))
        pick, _ = dialogs.choose(
            win, "Na disku je novější verze",
            f"„{tab.vdoc.name}“ se od otevření změnil na disku (uložil ho jiný program nebo někdo jiný).\n\n"
            f"Můžu tvoje úpravy uložit jako kopii vedle, nebo soubor přepsat. Verze, která je teď na disku, pak zůstane jako "
            f"„{os.path.basename(safeio.backup_name(tab.path))}“.",
            [f"Uložit jako kopii „{os.path.basename(copy)}“", "Přepsat, cizí verzi zazálohovat"])
        if pick is None:
            return False
        if pick == 0:
            return _write(win, tab, copy)
    bak = win.cfg.get("files.backup") or foreign
    done = win.shared.saved_over                              # soubory přepsané v této relaci: záloha originálu už existuje…
    key = os.path.abspath(tab.path)
    again = done.get(key) is not None and done[key] == _stamp(key) and not foreign      # …a na disku je pořád naše verze
    if not asked and not again and not foreign and not dialogs.confirm(
            win, "Uložit do původního souboru",
            f"Uložit změny do souboru?\n\n{tab.path}\n\n" +
            (f"Původní verzi nejdřív schovám vedle něj jako {os.path.basename(safeio.backup_name(tab.path))}." if bak
             else "Záloha je v nastavení vypnutá!"),
            "Uložit", "Storno", danger=not bak):
        return False
    path = tab.path
    ok = _write(win, tab, path, keep=bool(bak and not again))
    if ok and win.tab() and win.tab().path == path:
        done[key] = _stamp(key)                                 # další Ctrl+S už se neptá ani nezálohuje znovu (D-037)
    return ok


def merge_new(win, files: list[str] | None = None):
    if files is None:
        files, _ = QFileDialog.getOpenFileNames(win, "Vyber soubory ke sloučení (Ctrl+klik = víc souborů); "
                                                "uložíš je až potom – Uložit kopii (F2)",
                                                win.cfg.state.get("last_dir", ""), INSERT_FILTER)
    if not files:
        return None
    v = VDoc()
    trouble: list[str] = []
    done = sum(bool(_insert_one(win, v, v.page_count, p, False, trouble)) for p in files)
    tab = None
    if v.page_count == 0:
        v.close()
    else:
        v._undo.clear()
        tab = win.add_tab(v)
        tab.set_organizer(True)
        win.update_ui()
        _msg(win, f"Sloučeno: {plural(done, 'soubor', 'soubory', 'souborů')}" + (f" z {len(files)}" if done < len(files) else "") +
             f", {plural(v.page_count)}. Pořadí uprav tažením, pak Uložit kopii (F2).", 10000)
    _report(win, trouble, done, len(files))
    return tab


def _report(win, trouble: list[str], done: int, total: int) -> None:
    """Soubory, které se nevložily nebo se vložily z poškozeného originálu: vypsat jmenovitě (nic se nevynechá potichu)."""
    if trouble:
        dialogs.error(win, "Zkontroluj vložené soubory", f"Vloženo {done} z {total}.\n\n" + "\n".join(shortened(trouble)))


def _insert_one(win, vdoc, at: int, path: str, fit_a4: bool, trouble: list[str]) -> list[int]:
    """Vloží jeden soubor; co se nepovedlo nebo je podezřelé, připíše do `trouble` (ukáže se najednou až na konci)."""
    name = os.path.basename(path)
    pw, wrong = None, False
    while True:
        try:
            rows = vdoc.insert_file(at, path, pw, fit_a4)
        except (NeedsPassword, WrongPassword) as e:
            wrong = isinstance(e, WrongPassword)
            pw = win.password_hook(path, wrong) if win.password_hook else win._ask_password(path, wrong)
            if pw is None:
                trouble.append(f"• {name}: nevložen, je zaheslovaný")
                return []
            continue
        except Exception as e:
            trouble.append(f"• {name}: nejde otevřít ({e})")
            return []
        if not rows:
            trouble.append(f"• {name}: nevložen, soubor je poškozený a nemá žádnou stranu")
        elif (src := vdoc.sources[vdoc.pages[rows[0]].src]).damaged:
            gone = f"chybí v něm {plural(src.lost)}" if src.lost else "zkontroluj, jestli nějaká nechybí"
            trouble.append(f"• {name}: soubor je poškozený, podařilo se z něj načíst {plural(len(rows))}; {gone}")
        elif catalog.reader_only(vdoc.sources[vdoc.pages[rows[0]].src].doc):
            trouble.append(f"• {name}: formulář Adobe XFA, vložila se z něj jen strana se zprávou „Please wait…“. Otevři ho v Adobe "
                           "Readeru, vytiskni do PDF a vlož výsledek.")
        return rows


def insert_files(win, files: list[str] | None = None, at: int | None = None, fit_a4: bool | None = None):
    tab = win.tab()
    if not tab:
        return merge_new(win, files)
    if files is None:
        folder, _b = _base(tab)
        files, _ = QFileDialog.getOpenFileNames(win, "Vložit soubory", folder, INSERT_FILTER)
    if not files:
        return None
    if at is None:
        rows = tab.target_rows()
        at = (max(rows) + 1) if rows else tab.vdoc.page_count
    has_img = any(os.path.splitext(f)[1].lower().lstrip(".") in IMAGE_EXT for f in files)
    if has_img and fit_a4 is None:
        ans = dialogs.ask(win, "Vložit obrázky", [{"key": "a4", "label": "Velikost stránky", "kind": "choice", "default": False,
                                                   "choices": [(False, "podle obrázku"), (True, "A4, obrázek vepsaný s okrajem")]}])
        if ans is None:
            return None
        fit_a4 = ans["a4"]
    new: list[int] = []
    trouble: list[str] = []
    done = 0
    for p in files:
        rows = _insert_one(win, tab.vdoc, at, p, bool(fit_a4), trouble)
        new += rows
        at += len(rows)
        done += bool(rows)
    if new:
        tab.refresh(new)
        _msg(win, f"Vloženo: {plural(len(new))} (Ctrl+Z vrátí).")
    _report(win, trouble, done, len(files))
    return new
