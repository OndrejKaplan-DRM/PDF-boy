"""Porovná starty změřené v CI (out/start.txt) s rozpočtem v project.json a výsledek připíše do téhož souboru.

    python packaging/start_budget.py out/start.txt [project.json]

Jen varuje (návratový kód je vždy 0): první start na serveru kolísá od 1 do 9 s a tvrdá brána by shazovala sestavení
bez viny kódu. Varování se objeví v souboru, v protokolu běhu a jako poznámka u běhu v GitHubu."""
from __future__ import annotations

import json
import re
import sys


def verdict(lines: list[str], budgets: dict) -> list[str]:
    """Z řádků „start N (…): 658 ms“ udělá věty o rozpočtu; první měření je první start po sestavení, ostatní teplé."""
    ms = [int(m.group(1)) for line in lines if (m := re.search(r"^start \d+ .*?(\d+) ms\s*$", line.strip()))]
    if not ms:
        return ["VAROVÁNÍ: start nebyl změřen"]
    out = []
    for label, value, key in (("první start po sestavení", ms[0], "start_cold_ms"),
                              ("teplý start (nejdelší z dalších)", max(ms[1:]) if len(ms) > 1 else None, "start_warm_ms")):
        limit = budgets.get(key)
        if value is None or not limit:
            continue
        if value > limit:
            out.append(f"VAROVÁNÍ: {label} {value} ms je nad rozpočtem {limit} ms")
        else:
            out.append(f"{label} {value} ms: v rozpočtu {limit} ms")
    return out


def main(argv: list[str]) -> int:
    path = argv[0]
    project = argv[1] if len(argv) > 1 else "project.json"
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()
    with open(project, encoding="utf-8") as f:
        budgets = json.load(f).get("budgets", {})
    out = verdict(lines, budgets)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    for line in out:
        print(("::warning::" if line.startswith("VAROVÁNÍ") else "") + line)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")       # Windows: výstup do roury je jinak v cp1252 a neumí „ě“
    sys.exit(main(sys.argv[1:]))
