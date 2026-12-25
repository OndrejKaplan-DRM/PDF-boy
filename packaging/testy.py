"""Testy ve více procesech najednou: každý soubor testů je samostatný proces, nejdelší jdou první.

    python packaging/testy.py [--procesy 4] [--vypis out/pytest.txt] [--jen výraz pro pytest -m] [--bez-pisem] [soubory…]

V jednom procesu trvala celá sada na serveru s Windows 20 minut (okna z předchozích testů zpomalovala další) a narážela na
časový limit kroku. Co pod zátěží spadne, zkusí se na konci ještě jednou samo; když to projde, výpis to výslovně řekne.

--bez-pisem napodobí v Linuxu to, co mají testy oken ve Windows: žádné písmo a každý znak tak široký, jak je vysoký. Test, který počítá
s šířkou popisků, tak spadne už tady (0.16.0 kvůli tomu ve Windows neprošla)."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LONG = ("test_ocr.py", "test_ui.py", "test_ocrboy.py", "test_conv_boy.py", "test_convert_ui.py", "test_convert.py", "test_ocr_ui.py",
        "test_ocr_photo.py", "test_explorer.py", "test_suite_ui.py", "test_read_ui.py", "test_steps.py")
WORDS = ("passed", "failed", "error", "skipped", "deselected")


def order(files: list[str]) -> list[str]:
    """Nejdřív soubory, o kterých víme, že trvají nejdéle, potom podle velikosti."""
    def key(f):
        name = os.path.basename(f)
        return (LONG.index(name) if name in LONG else len(LONG), -os.path.getsize(f))
    return sorted(files, key=key)


def failed_ids(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(1) for m in re.finditer(r"^(?:FAILED|ERROR) (\S+::\S+)", text, re.M)))


def counts(text: str) -> dict[str, int]:
    """Počty z posledního řádku pytestu („3 failed, 20 passed, 1 skipped in 9.61s“)."""
    out = dict.fromkeys(WORDS, 0)
    last = [ln for ln in text.splitlines() if re.search(r"\d+ (passed|failed|error|skipped|deselected).* in [\d.]+", ln)][-1:]
    for n, word in re.findall(r"(\d+) (passed|failed|error|skipped|deselected)", last[0] if last else ""):
        out[word] += int(n)
    return out


def without_fonts(base: str) -> None:
    """Nastaví prostředí, ve kterém Qt žádné písmo nenajde."""
    conf = os.path.join(base, "fonts.conf")
    with open(conf, "w", encoding="utf-8") as f:
        f.write(f"<fontconfig><dir>{base}/zadna</dir><cachedir>{base}/pisma</cachedir></fontconfig>")
    os.environ["FONTCONFIG_FILE"] = conf


class Run:
    def __init__(self, targets: list[str], base: str, mark: str) -> None:
        self.targets, self.t0 = targets, time.monotonic()
        self.log = tempfile.TemporaryFile(dir=base)
        cmd = [sys.executable, "-m", "pytest", *targets, "-q", "-p", "no:cacheprovider", "--durations=2",
               "--basetemp", os.path.join(base, re.sub(r"\W", "", os.path.basename(targets[0]))[:24] + str(time.monotonic_ns() % 9999))]
        self.proc = subprocess.Popen(cmd + (["-m", mark] if mark else []), cwd=ROOT, stdout=self.log, stderr=subprocess.STDOUT)

    def result(self) -> tuple[int, str, float]:
        code = self.proc.wait()
        self.log.seek(0)
        text = self.log.read().decode("utf-8", "replace")
        self.log.close()
        return (0 if code == 5 else code), text, time.monotonic() - self.t0      # 5 = soubor po výběru -m nemá žádný test


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--procesy", type=int, default=min(4, os.cpu_count() or 2))
    a.add_argument("--vypis", default="")
    a.add_argument("--jen", default="", metavar="VÝRAZ")
    a.add_argument("--bez-pisem", action="store_true")
    a.add_argument("soubory", nargs="*", help="jen tyhle soubory testů (jinak všechny)")
    opt = a.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    import gen_pdfs
    gen_pdfs.make_all(os.path.join(ROOT, "tests", "_data"))                     # jednou předem, procesy by si je přepisovaly
    base = tempfile.mkdtemp(prefix="testy-")
    if opt.bez_pisem:
        without_fonts(base)
    folder = os.path.join(ROOT, "tests")
    queue = order(opt.soubory or [os.path.join(folder, f) for f in os.listdir(folder) if re.fullmatch(r"test_\w+\.py", f)])
    out = open(opt.vypis, "w", encoding="utf-8") if opt.vypis else None

    def say(line: str) -> None:
        print(line.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"), flush=True)
        if out:
            out.write(line + "\n")
            out.flush()
    t0, total, again, running = time.monotonic(), dict.fromkeys(WORDS, 0), [], []
    n_files = len(queue)
    while queue or running:
        while queue and len(running) < opt.procesy:
            running.append(Run([os.path.relpath(queue.pop(0), ROOT).replace("\\", "/")], base, opt.jen))
        done = [r for r in running if r.proc.poll() is not None]
        if not done:
            time.sleep(0.2)
            continue
        for r in done:
            running.remove(r)
            code, text, took = r.result()
            c = counts(text)
            for k in ("passed", "skipped", "deselected"):
                total[k] += c[k]
            say(f"{'ok ' if code == 0 else 'CHYBA'} {took:6.1f} s  {r.targets[0]}  " + ", ".join(f"{v} {k}" for k, v in c.items() if v))
            if code:
                say(text)
                again.append((failed_ids(text) or r.targets, c["failed"] + c["error"]))
    bad = 0
    for targets, n in again:                                                     # ještě jednou, tentokrát bez zátěže
        code, text, took = Run(targets, base, opt.jen).result()
        c = counts(text)
        total["passed"] += c["passed"]
        if code == 0:
            say(f"POZOR: napoprvé spadlo pod zátěží, samo prošlo ({took:.1f} s): " + " ".join(targets))
        else:
            bad += max(1, c["failed"] + c["error"])
            say(f"SPADLO I SAMO: {' '.join(targets)}\n{text}")
    total["failed"] = bad
    shutil.rmtree(base, ignore_errors=True)
    say(f"{bad} failed, {total['passed']} passed, {total['skipped']} skipped, {total['deselected']} deselected "
        f"in {time.monotonic() - t0:.0f}s ({n_files} souborů, {opt.procesy} procesy)")
    if out:
        out.close()
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
