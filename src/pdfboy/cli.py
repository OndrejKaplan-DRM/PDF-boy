"""Příkazová řádka pro dávky: PDFboy-cli.exe sloucit vystup.pdf a.pdf b.pdf …"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import pymupdf

from .core import docinfo, ranges, safeio, tools
from .core.vdoc import VDoc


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="PDFboy-cli", description="PDF-boy – dávkové operace. Originály se nikdy nepřepisují.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info", help="technické info o souboru")
    p.add_argument("pdf")
    p.add_argument("--heslo")
    p = sub.add_parser("sloucit", help="sloučí PDF a obrázky do jednoho souboru")
    p.add_argument("vystup")
    p.add_argument("vstupy", nargs="+")
    p.add_argument("--a4", action="store_true", help="obrázky vepsat na stránku A4")
    p = sub.add_parser("rozdelit", help="rozdělí PDF do složky")
    p.add_argument("pdf")
    p.add_argument("slozka")
    p.add_argument("--po", default="1", help="po kolika stranách (výchozí 1)")
    p.add_argument("--rozsahy", help='např. "1-3; 4-10; 11-"')
    p.add_argument("--zalozky", action="store_true", help="podle záložek první úrovně")
    p = sub.add_parser("vytahnout", help="vytáhne strany do nového souboru")
    p.add_argument("pdf")
    p.add_argument("strany", help='např. "1-3, 5, 8-"')
    p.add_argument("vystup")
    p = sub.add_parser("otocit", help="otočí strany a uloží kopii")
    p.add_argument("pdf")
    p.add_argument("stupne", type=int, choices=[90, 180, 270])
    p.add_argument("vystup")
    p.add_argument("--strany", default="vše")
    p = sub.add_parser("zmensit", help="zmenší soubory (kopie s příponou „zmenšeno“)")
    p.add_argument("vstupy", nargs="+", help="soubory, masky nebo složka")
    p.add_argument("--zpusob", default="email", choices=list(tools.SHRINK_PRESETS))
    p.add_argument("--do-mb", type=float, default=0, help="cílová velikost v MB")
    p = sub.add_parser("obrazky", help="strany jako obrázky")
    p.add_argument("pdf")
    p.add_argument("slozka")
    p.add_argument("--format", default="png", choices=["png", "jpg"])
    p.add_argument("--dpi", type=int, default=150)
    p.add_argument("--strany", default="vše")
    p = sub.add_parser("text", help="text dokumentu do souboru")
    p.add_argument("pdf")
    p.add_argument("vystup")
    p = sub.add_parser("bez-metadat", help="kopie bez metadat")
    p.add_argument("pdf")
    p.add_argument("vystup")
    p = sub.add_parser("sada", help="sada Boy: kde se hledají ostatní nástroje a co se našlo")
    p.add_argument("--json", action="store_true", help="strojově čitelný výpis")
    sub.add_parser("nastroj", help="popis PDF-boy pro ostatní nástroje sady (obsah nastroj.json)")
    from . import ocr_cli
    ocr_cli.add_parsers(sub)
    for stream in (sys.stdout, sys.stderr):          # přesměrovaný výstup na Windows jinak neumí háčky a čárky
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    a = ap.parse_args(argv)

    try:
        if a.cmd == "info":
            doc = pymupdf.open(a.pdf)
            if doc.needs_pass and not doc.authenticate(a.heslo or ""):
                print("Soubor je zaheslovaný (--heslo).", file=sys.stderr)
                return 2
            print(docinfo.as_text(docinfo.collect(doc, a.pdf, deep=True)))
        elif a.cmd == "sloucit":
            n = tools.merge_files(_expand(a.vstupy), a.vystup, fit_a4=a.a4)
            print(f"{a.vystup}: {n} stran")
        elif a.cmd == "rozdelit":
            v = VDoc.open(a.pdf)
            mode, value = ("bookmarks", "") if a.zalozky else ("ranges", a.rozsahy) if a.rozsahy else ("each", a.po)
            files = tools.split_to_folder(v, tools.split_groups(v, mode, value), a.slozka,
                                          os.path.splitext(os.path.basename(a.pdf))[0])
            print(f"{len(files)} souborů → {a.slozka}")
        elif a.cmd == "vytahnout":
            v = VDoc.open(a.pdf)
            idx = ranges.parse(a.strany, v.page_count)
            t = VDoc()
            t.sources, t.pages = v.sources, [v.pages[i] for i in idx]
            t.save_as(a.vystup)
            print(f"{a.vystup}: {len(idx)} stran")
        elif a.cmd == "otocit":
            v = VDoc.open(a.pdf)
            v.rotate(ranges.parse(a.strany, v.page_count), a.stupne)
            v.save_as(a.vystup)
            print(a.vystup)
        elif a.cmd == "zmensit":
            for path in _expand(a.vstupy):
                v = VDoc.open(path)
                before = os.path.getsize(path)
                if a.do_mb:
                    data, _step, fit = tools.shrink_to_target(v.build, int(a.do_mb * 1024 * 1024))
                else:
                    pr = tools.SHRINK_PRESETS[a.zpusob]
                    data, fit = tools.shrink_bytes(v.build(), pr["dpi"], pr["quality"]), True
                out = safeio.copy_name(path, "zmenšeno")
                safeio.atomic_write_bytes(out, data)
                print(f"{os.path.basename(path)}: {safeio.human_size(before)} → {safeio.human_size(len(data))}"
                      f"{'' if fit else ' (do cíle se nevešlo)'} → {out}")
        elif a.cmd == "obrazky":
            v = VDoc.open(a.pdf)
            files = tools.export_images(v, ranges.parse(a.strany, v.page_count), a.slozka,
                                        os.path.splitext(os.path.basename(a.pdf))[0], a.format, a.dpi)
            print(f"{len(files)} obrázků → {a.slozka}")
        elif a.cmd == "text":
            v = VDoc.open(a.pdf)
            print(f"{tools.export_text(v, range(v.page_count), a.vystup)} znaků → {a.vystup}")
        elif a.cmd.startswith("ocr") or a.cmd == "prevod":
            return ocr_cli.run(a)
        elif a.cmd in ("sada", "nastroj"):
            import json
            from .core import suite
            if a.cmd == "nastroj":
                print(json.dumps(suite.own_manifest(), ensure_ascii=False, indent=1))
            elif a.json:
                print(json.dumps(suite.describe(), ensure_ascii=False, indent=1))
            else:
                print(suite.report())
        elif a.cmd == "bez-metadat":
            v = VDoc.open(a.pdf)
            tools.clean_meta(v)
            v.save_as(a.vystup)
            print(a.vystup)
    except Exception as e:
        print(f"Chyba: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
