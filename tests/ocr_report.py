"""Zpráva z měření OCR (tests/ocr_bench.py) jako Markdown."""
from __future__ import annotations

from statistics import mean, median


def _avg(rows, key):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return mean(vals) if vals else None


def _f(v, nd=1):
    return "–" if v is None else f"{v:.{nd}f}".replace(".", ",")


def _group(rows, key):
    out = {}
    for r in rows:
        out.setdefault(r[key], []).append(r)
    return out


def _line(name, rs):
    silent = sum(r["tiche_cisla"] for r in rs)
    missing = sum(r["vynechana_cisla"] for r in rs)
    nums = sum(r["cisel"] for r in rs)
    sem = "/".join(str(sum(1 for r in rs if r["semafor"] == g)) for g in ("zelená", "žlutá", "červená"))
    return (f"| {name} | {len(rs)} | {_f(_avg(rs, 'znaky'))} | {_f(min(r['znaky'] for r in rs))} | {_f(_avg(rs, 'cisla'))} | "
            f"{silent} | {missing} | {nums} | {_f(_avg(rs, 'tab_radky'))} | {_f(_avg(rs, 'razitko'))} | {sem} | {_f(_avg(rs, 'cas'))} |")


HEAD = ("| {0} | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % | Tiché chyby čísel | Vynechaná čísla | Čísel celkem | "
        "Řádky tabulek přesně % | Razítko % | Semafor Z/Ž/Č | s/stranu |\n|---|---|---|---|---|---|---|---|---|---|---|---|")


def flags(rows) -> dict:
    wrong, flagged = sum(r["chyb"] for r in rows), sum(r["chyb_oznaceno"] for r in rows)
    wnum = sum(r["chyb_cisel"] for r in rows)
    return {"chyb": wrong, "oznaceno": flagged, "podil": 100 * flagged / wrong if wrong else None,
            "chyb_cisel": wnum, "tiche": sum(r["tiche_cisla"] for r in rows),
            "podil_cisel": 100 * (wnum - sum(r["tiche_cisla"] for r in rows)) / wnum if wnum else None,
            "slov": sum(r["slov"] for r in rows), "nejistych": sum(r["nejistych"] for r in rows)}


def by_grade(rows) -> list[str]:
    out = ["| Semafor | Případů | Znaky % (průměr) | Znaky % (nejhorší) | Čísla správně % (průměr) | Čísla správně % (nejhorší) | Tiché chyby čísel | Vynechaná čísla | Čísel celkem |",
           "|---|---|---|---|---|---|---|---|---|"]
    for g in ("zelená", "žlutá", "červená"):
        rs = [r for r in rows if r["semafor"] == g]
        if rs:
            out.append(f"| {g} | {len(rs)} | {_f(_avg(rs, 'znaky'))} | {_f(min(r['znaky'] for r in rs))} | {_f(_avg(rs, 'cisla'))} | "
                       f"{_f(min(r['cisla'] for r in rs))} | {sum(r['tiche_cisla'] for r in rs)} | {sum(r['vynechana_cisla'] for r in rs)} | {sum(r['cisel'] for r in rs)} |")
    return out


def summary(rows) -> str:
    fl = flags(rows)
    out = [HEAD.format("Vše"), _line("všech případů", rows), "", HEAD.format("Poškození")]
    out += [_line(k, rs) for k, rs in _group(rows, "poskozeni").items()]
    out += ["", HEAD.format("Druh dokumentu")] + [_line(k, rs) for k, rs in _group(rows, "druh").items()]
    out += ["", HEAD.format("Písmo")] + [_line(k, rs) for k, rs in _group(rows, "pismo").items()]
    out += ["", *by_grade(rows), "",
            f"Chybných slov celkem {fl['chyb']}, z toho označených {fl['oznaceno']} ({_f(fl['podil'])} %). "
            f"Chybných čísel {fl['chyb_cisel']}, z toho označených {fl['chyb_cisel'] - fl['tiche']} ({_f(fl['podil_cisel'])} %), tichých {fl['tiche']}. "
            f"Slov přečteno {fl['slov']}, označeno ke kontrole {fl['nejistych']} ({_f(100 * fl['nejistych'] / max(1, fl['slov']))} %); "
            f"z toho čísel {sum(r['nejistych_cisel'] for r in rows)} (čísel v dokumentech je {sum(r['cisel'] for r in rows)})."]
    return "\n".join(out)


def render(rows, meta) -> str:
    out = ["# OCR: měření na zkušebních případech", "",
           f"Případů: {meta['pripadu']}. Motory: {', '.join(meta['motory'])}. Kontrolní čtení: {'ano' if meta['peclive'] else 'ne'}. "
           f"Doba celého měření: {_f(meta['cas_celkem'], 0)} s. Medián doby na stranu: {_f(median(r['cas'] for r in rows))} s.", "",
           "Soubor generuje `python tests/ocr_bench.py --out docs/OCR_MERENI.md`; ručně se neupravuje. Výklad je v `docs/OCR.md`.", "",
           "## Souhrn", "", summary(rows), "", "## Všechny případy", "",
           "| # | Případ | Znaky % | Slova % | Čísla % | Tiché | Vynech. | Tab. řádky % | Razítko % | Ke kontrole (slov) | Semafor | Úhel | s |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        out.append(f"| {i} | {r['nazev']} | {_f(r['znaky'])} | {_f(r['slova'])} | {_f(r['cisla'])} | {r['tiche_cisla']} | {r['vynechana_cisla']} | "
                   f"{_f(r['tab_radky'])} | {_f(r.get('razitko'))} | {r['nejistych']} z {r['slov']} | {r['semafor']} | {_f(r['uhel'])} | {_f(r['cas'])} |")
    return "\n".join(out) + "\n"
