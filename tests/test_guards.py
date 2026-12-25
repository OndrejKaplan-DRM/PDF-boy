"""Hlídač volání, po kterých data mizí potichu. Kontroluje zdrojový kód, nic nespouští.

Rozbor deníku 2026-12-25: 19 ze 47 chyb za den měla stejnou příčinu, knihovna PDF něco mlčky zahodila, změnila nebo vrátila jinak.
Každá z těch pastí je ošetřená na jednom místě a nové volání jinde by ji otevřelo znovu. Když test spadne, použij, co radí třetí
sloupec. Teprve když to opravdu nejde, doplň modul do tabulky, a s ním test, že data přežijí (`second_reader.py` čte i to, co MuPDF
neukáže)."""
import ast
import os

import pytest

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "pdfboy")
PDF_SAVE = {"garbage", "deflate", "deflate_images", "clean", "use_objstms", "incremental"}

# volání: (moduly, které ho smějí mít, co se při něm ztratí, co použít místo něj)
TRAPS = {
    "insert_pdf": ({"core/catalog.py", "core/redact.py", "core/conv_boy.py", "core/convert.py", "core/ocrboy_out.py"},
                   "odpovědi na komentáře, poznámky bez vlastního objektu, odkazy na pojmenovaná místa, vrstvy", "catalog.insert_pages"),
    "set_toc": ({"core/vdoc.py"}, "pojmenovaná místa v dokumentu a cíle, které neumí zapsat", "outline.write, outline_edit"),
    "delete_page": (set(), "nic nesmaže, strana v souboru zůstane skrytá", "VDoc.delete"),
    "delete_pages": (set(), "nic nesmaže, strany v souboru zůstanou skryté", "VDoc.delete"),
    "delete_annot": ({"core/annots.py", "core/redact.py"}, "poznámka v souboru zůstane, když na ni vede ještě něco jiného", "annots.delete_annot"),
    "delete_widget": ({"core/redact.py"}, "pole zmizí ze strany, ale ne ze seznamu polí formuláře", "redact"),
    "delete_link": ({"core/redact.py"}, "odkaz zapsaný přímo na straně nesmaže", "links.wipe"),
    "apply_redactions": ({"core/redact.py", "core/retype.py", "core/ocr_common.py"},
                         "text za ořezem, ve vypnuté vrstvě, ve vzorcích a maskách zůstane", "redact.finalize_redactions"),
    "show_pdf_page": ({"core/edits.py", "core/source.py"}, "komentáře, pole a odkazy vložené strany", "VDoc.insert_file"),
    "rewrite_images": ({"core/tools.py"}, "černobílé skeny převede na šedou", "tools.optimize"),
    "scrub": (set(), "neřekne, co smazal, a začernění provede po svém", "leftover.clean, redact"),
    "embfile_names": (set(), "vynechá přílohy ve vnořeném seznamu", "attach.items"),
    "embfile_del": (set(), "obsah přílohy v souboru zůstane", "attach.remove"),
    "saveIncr": (set(), "smazané zůstane v souboru jako předchozí verze", "VDoc.save_as"),
}


def _modules() -> list[tuple[str, ast.Module]]:
    out = []
    for folder, _dirs, files in os.walk(ROOT):
        for name in files:
            if name.endswith(".py") and name != "selftest.py":     # ten si jen vyrábí zkušební soubory
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    out.append((os.path.relpath(path, ROOT).replace(os.sep, "/"), ast.parse(f.read())))
    return out


MODULES = _modules()


def _calls(tree) -> list[tuple[str, ast.Call]]:
    return [(n.func.attr, n) for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]


@pytest.mark.parametrize("name", TRAPS)
def test_risky_call_stays_where_it_is_handled(name):
    allowed, lost, instead = TRAPS[name]
    found = {module: call.lineno for module, tree in MODULES for attr, call in _calls(tree)
             if attr == name and not (isinstance(call.func.value, ast.Name) and call.func.value.id in ("annots", "ops_pages"))}      # naše funkce téhož jména
    new = {m: line for m, line in found.items() if m not in allowed}
    assert not new, f"{name}: {lost}. Použij {instead}. Nové volání: {new}"
    assert allowed <= set(found), f"{name}: v tabulce je navíc {sorted(allowed - set(found))}"


def test_document_pages_are_picked_only_while_assembling():
    """Document.select zahodí větve osnovy a klíče dokumentu; vrací je jen assemble.build (v okně má select i seznam nebo kurzor)."""
    assert {m for m, tree in MODULES if m.startswith("core/") for attr, _c in _calls(tree) if attr == "select"} == {"core/assemble.py"}


def test_keys_are_removed_not_emptied():
    """xref_set_key(…, "null") zapíše prázdný klíč, na kterém jiné programy padají; maže catalog.unset."""
    bad = [f"{m}:{c.lineno}" for m, tree in MODULES for attr, c in _calls(tree)
           if attr == "xref_set_key" and any(isinstance(a, ast.Constant) and a.value == "null" for a in c.args)]
    assert not bad, bad


def test_locked_documents_are_never_saved_without_saying_so():
    """save a tobytes mají výchozí „bez hesla“ a smažou klíč i v otevřeném dokumentu. Bez `encryption` smí jen dokument, který
    PDF-boy právě složil (kopie bez hesla)."""
    built = {"core/vdoc.py", "ui/ops_tabs.py"}
    bad = [f"{m}:{c.lineno}" for m, tree in MODULES for attr, c in _calls(tree) if attr in ("save", "tobytes", "ez_save", "write")
           and PDF_SAVE & {k.arg for k in c.keywords} and "encryption" not in {k.arg for k in c.keywords} and m not in built]
    assert not bad, bad


def test_documents_are_written_only_through_steady():
    """Document.save a tobytes v lehce poškozeném souboru mlčky zapíšou původní stav bez úprav a bez začernění (D-124). core/steady.py
    to pozná a skončí chybou."""
    def document(call) -> bool:
        of = call.func.value
        return bool((PDF_SAVE | {"encryption"}) & {k.arg for k in call.keywords}) or isinstance(of, ast.Call) and getattr(of.func, "attr", "") == "build"
    found = [(m, c) for m, tree in MODULES for attr, c in _calls(tree) if attr in ("save", "tobytes", "ez_save") and m != "core/steady.py" and document(c)]
    bad = [f"{m}:{c.lineno}" for m, c in found if not (isinstance(c.func.value, ast.Name) and c.func.value.id == "steady")]
    assert len(found) > 5 and not bad, bad


def test_waiting_marks_are_put_aside_before_text_is_removed():
    """apply_redactions provede i značky, které na straně čekají na uložení, a to s volbami své úpravy, tedy bez mazání obrázků (D-126)."""
    bad = []
    for m, tree in MODULES:
        safe = {id(c) for w in ast.walk(tree) if isinstance(w, ast.With) and any(getattr(getattr(i.context_expr, "func", None), "attr", "") == "aside"
                                                                                  for i in w.items) for c in ast.walk(w)}
        bad += [f"{m}:{c.lineno}" for attr, c in _calls(tree) if attr == "apply_redactions" and m != "core/redact.py" and id(c) not in safe]
    assert not bad, bad


def test_password_is_not_asked_again_after_unlocking():
    """Po authenticate() zkusí doc.needs_pass prázdné heslo a zahodí klíč: uložený soubor by pak nikdo nepřečetl."""
    bad = []
    for m, tree in MODULES:
        for fn in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            unlocked = {}
            for n in ast.walk(fn):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "authenticate":
                    who = ast.dump(n.func.value)
                    unlocked[who] = min(n.lineno, unlocked.get(who, n.lineno))
            bad += [f"{m}:{n.lineno}" for n in ast.walk(fn) if isinstance(n, ast.Attribute) and n.attr == "needs_pass"
                    and n.lineno > unlocked.get(ast.dump(n.value), n.lineno)]
    assert not bad, bad


# přepsat nebo smazat soubor: (modul, funkce) a proč to smí
FILES = {
    "core/safeio.py": "přepis přes dočasný soubor se zálohou",
    "core/recovery.py": "vlastní záchranné otisky", "core/sendto.py": "zástupce, které založil PDF-boy",
    "core/ocrboy.py": "vlastní pracovní složka", "core/ocrboy_out.py": "vlastní pracovní složka", "core/conv_boy.py": "vlastní pracovní složka",
    "ocr_cli.py": "vlastní pracovní složka", "ui/job.py": "vlastní pracovní složka", "ui/ocr_ui.py": "vlastní pracovní složka",
    "ui/attach_ui.py": "vlastní pracovní složka", "config.py": "vadné nastavení se odloží stranou", "paths.py": "zkouška, jestli jde do složky psát"}


def test_files_are_replaced_and_deleted_only_in_known_places():
    """Nic omylem nepřepsat ani nesmazat: soubor uživatele se mění jen přes safeio."""
    found = {m for m, tree in MODULES for attr, c in _calls(tree) if isinstance(c.func.value, ast.Name)
             and (c.func.value.id, attr) in {("os", "remove"), ("os", "unlink"), ("os", "replace"), ("os", "rename"), ("shutil", "rmtree"), ("shutil", "move")}}
    assert found == set(FILES), f"nové {sorted(found - set(FILES))}, navíc v tabulce {sorted(set(FILES) - found)}"


def test_other_programs_start_only_from_one_place():
    """Cizí program by zdědil naše knihovny a heslo dokumentu; prostředí mu čistí core/outside.py (ui/opener.py volá přes něj Windows)."""
    launch = {("subprocess", n) for n in ("Popen", "run", "call", "check_call", "check_output")} | {("os", "startfile"), ("os", "system"), ("QDesktopServices", "openUrl")}
    found = {m for m, tree in MODULES for attr, c in _calls(tree) if isinstance(c.func.value, ast.Name) and (c.func.value.id, attr) in launch}
    assert found == {"core/outside.py", "ui/opener.py"}


def test_application_never_touches_the_network():
    names = {"socket", "ssl", "http", "urllib.request", "ftplib", "smtplib", "requests", "PySide6.QtNetwork"}
    bad = []
    for m, tree in MODULES:
        for n in ast.walk(tree):
            got = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            bad += [f"{m}:{n.lineno} {g}" for g in got if any(g == x or g.startswith(x + ".") for x in names)]
    assert all("QtNetwork" in b for b in bad) and {b.split(":")[0] for b in bad} <= {"app.py"}, bad      # QLocalSocket: jen dvě spuštění téhož programu mezi sebou
