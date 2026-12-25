"""Příkazová řádka pro dávky: PDFboy-cli.exe sloucit vystup.pdf a.pdf b.pdf …"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

from .core import docinfo, ranges, safeio, tools
from .core.vdoc import NeedsPassword, VDoc, WrongPassword, open_source


def _expand(items: list[str]) -> list[str]:
    out: list[str] = []
    for it in items:
        if os.path.isdir(it):
            out += sorted(glob.glob(os.path.join(it, "*.pdf")))
        elif any(c in it for c in "*?"):
            out += sorted(glob.glob(it))
        else:
            out.append(it)
    return out


def _stem(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def _keep(path: str) -> str:
    """Než se výstup zapíše přes existující soubor, zůstane jeho verze vedle jako „soubor (1).pdf“. Stačí zapomenout jméno
    výstupu u `sloucit` a přepsal by se první ze slučovaných dokumentů."""
    kept = safeio.backup(path)
    if kept:
        print(f"{path} už existoval, předchozí verze: {kept}", file=sys.stderr)
    return path


# ---------- slovesa: každé má svou funkci; vrací kód ukončení (None = v pořádku) ----------
def _info(a) -> int | None:
    try:
        src = open_source(a.pdf, a.heslo or None)
    except (NeedsPassword, WrongPassword):
        print("Soubor je zaheslovaný (--heslo).", file=sys.stderr)
        return 2
    print(docinfo.as_text(docinfo.collect(src.doc, a.pdf, deep=True, lost=src.lost)))


def _sloucit(a) -> None:
    n = tools.merge_files(_expand(a.vstupy), _keep(a.vystup), fit_a4=a.a4)
    print(f"{a.vystup}: {n} stran")


def _rozdelit(a) -> None:
    v = VDoc.open(a.pdf)
    mode, value = ("bookmarks", "") if a.zalozky else ("ranges", a.rozsahy) if a.rozsahy else ("each", a.po)
    files = tools.split_to_folder(v, tools.split_groups(v, mode, value), a.slozka, _stem(a.pdf))
    print(f"{len(files)} souborů → {a.slozka}")


def _vytahnout(a) -> None:
    v = VDoc.open(a.pdf)
    idx = ranges.parse(a.strany, v.page_count)
    t = VDoc()
    t.sources, t.pages = v.sources, [v.pages[i] for i in idx]
    t.save_as(_keep(a.vystup))
    print(f"{a.vystup}: {len(idx)} stran")


def _otocit(a) -> None:
    v = VDoc.open(a.pdf)
    v.rotate(ranges.parse(a.strany, v.page_count), a.stupne)
    v.save_as(_keep(a.vystup))
    print(a.vystup)


def _zmensit(a) -> None:
    for path in _expand(a.vstupy):
        v = VDoc.open(path)
        before = os.path.getsize(path)
        if a.do_mb:
            data, _step, fit = tools.shrink_to_target(v.build, int(a.do_mb * 1024 * 1024))
        else:
            pr = tools.SHRINK_PRESETS[a.zpusob]
            data, fit = tools.shrink_bytes(v.build(), pr["dpi"], pr["quality"]), True
        if len(data) >= before:
            print(f"{os.path.basename(path)}: {safeio.human_size(before)}, menší už nebude; kopie se neukládá")
            continue
        out = safeio.copy_name(path, "zmenšeno")
        safeio.atomic_write_bytes(out, data)
        print(f"{os.path.basename(path)}: {safeio.human_size(before)} → {safeio.human_size(len(data))}"
              f"{'' if fit else ' (do cíle se nevešlo)'} → {out}")


def _obrazky(a) -> None:
    v = VDoc.open(a.pdf)
    files = tools.export_images(v, ranges.parse(a.strany, v.page_count), a.slozka, _stem(a.pdf), a.format, a.dpi)
    print(f"{len(files)} obrázků → {a.slozka}")


def _text(a) -> None:
    v = VDoc.open(a.pdf)
    print(f"{tools.export_text(v, range(v.page_count), _keep(a.vystup))} znaků → {a.vystup}")


def _bez_metadat(a) -> None:
    v = VDoc.open(a.pdf)
    tools.clean_meta(v)
    v.save_as(_keep(a.vystup))
    print(a.vystup)


def _sada(a) -> None:
    from .core import suite
    print(json.dumps(suite.describe(), ensure_ascii=False, indent=1) if a.json else suite.report())


def _nastroj(a) -> None:
    from .core import suite
    print(json.dumps(suite.own_manifest(), ensure_ascii=False, indent=1))


def _nahledy(a) -> None:
    from .core import thumbs
    sys.stdin.reconfigure(encoding="utf-8")
    thumbs.serve(sys.stdin, sys.stdout)


# ---------- tabulka: sloveso → (funkce, nápověda, argumenty) ----------
def _arg(*names, **kw):
    return names, kw


PDF, OUT, PAGES = _arg("pdf"), _arg("vystup"), _arg("--strany", default="vše")
VERBS = {
    "info": (_info, "technické info o souboru", [PDF, _arg("--heslo")]),
    "sloucit": (_sloucit, "sloučí PDF a obrázky do jednoho souboru",
                [OUT, _arg("vstupy", nargs="+"), _arg("--a4", action="store_true", help="obrázky vepsat na stránku A4")]),
    "rozdelit": (_rozdelit, "rozdělí PDF do složky",
                 [PDF, _arg("slozka"), _arg("--po", default="1", help="po kolika stranách (výchozí 1)"),
                  _arg("--rozsahy", help='např. "1-3; 4-10; 11-"'),
                  _arg("--zalozky", action="store_true", help="podle záložek první úrovně")]),
    "vytahnout": (_vytahnout, "vytáhne strany do nového souboru", [PDF, _arg("strany", help='např. "1-3, 5, 8-"'), OUT]),
    "otocit": (_otocit, "otočí strany a uloží kopii", [PDF, _arg("stupne", type=int, choices=[90, 180, 270]), OUT, PAGES]),
    "zmensit": (_zmensit, "zmenší soubory (kopie s příponou „zmenšeno“)",
                [_arg("vstupy", nargs="+", help="soubory, masky nebo složka"),
                 _arg("--zpusob", default="email", choices=list(tools.SHRINK_PRESETS)),
                 _arg("--do-mb", type=float, default=0, help="cílová velikost v MB")]),
    "obrazky": (_obrazky, "strany jako obrázky",
                [PDF, _arg("slozka"), _arg("--format", default="png", choices=["png", "jpg"]),
                 _arg("--dpi", type=int, default=150), PAGES]),
    "text": (_text, "text dokumentu do souboru", [PDF, OUT]),
    "bez-metadat": (_bez_metadat, "kopie bez metadat", [PDF, OUT]),
    "sada": (_sada, "sada Boy: kde se hledají ostatní nástroje a co se našlo",
             [_arg("--json", action="store_true", help="strojově čitelný výpis")]),
    "nahledy": (_nahledy, "náhledy pro Průzkumník okna (JSON po řádcích ze standardního vstupu)", []),
    "nastroj": (_nastroj, "popis PDF-boy pro ostatní nástroje sady (obsah nastroj.json)", []),
}


def _parser() -> argparse.ArgumentParser:
    from . import ocr_cli
    ap = argparse.ArgumentParser(prog="PDFboy-cli", description="PDF-boy – dávkové operace. Originály se nikdy nepřepisují.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for verb, (_fn, text, args) in VERBS.items():
        p = sub.add_parser(verb, help=text)
        for names, kw in args:
            p.add_argument(*names, **kw)
    ocr_cli.add_parsers(sub)                          # ocr, ocr-…, prevod
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = _parser()
    for stream in (sys.stdout, sys.stderr):          # přesměrovaný výstup na Windows jinak neumí háčky a čárky
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    a = ap.parse_args(argv)
    try:
        if a.cmd in VERBS:
            return VERBS[a.cmd][0](a) or 0
        from . import ocr_cli
        return ocr_cli.run(a)
    except Exception as e:
        print(f"Chyba: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
