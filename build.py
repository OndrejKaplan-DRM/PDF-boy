"""Sestavení jedním příkazem: python build.py  →  dist/PDFboy/ (přenosná složka) a dist/SHA256SUMS.

Sestavuje se pro systém, na kterém příkaz běží; verzi pro Windows vyrábí CI (.github/workflows/build.yml)."""
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):          # výstup do roury na Windows jinak neumí háčky (cp1252)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    subprocess.check_call([sys.executable, os.path.join(ROOT, "packaging", "make_icon.py")])
    subprocess.check_call([sys.executable, "-m", "PyInstaller", os.path.join(ROOT, "packaging", "pdfboy.spec"), "--noconfirm",
                           "--distpath", os.path.join(ROOT, "dist"), "--workpath", os.path.join(ROOT, "dist", "_work")])
    out = os.path.join(ROOT, "dist", "PDFboy")
    subprocess.check_call([sys.executable, os.path.join(ROOT, "packaging", "get_tessdata.py")])
    shutil.copytree(os.path.join(ROOT, "ocr"), os.path.join(out, "ocr"), dirs_exist_ok=True)   # jazyková data pro OCR
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from pdfboy.core import suite
    suite.write_own_manifest(out)                                  # nastroj.json: podle něj PDF-boy najdou ostatní nástroje sady
    lines = []
    for folder, _dirs, files in os.walk(out):
        for name in sorted(files):
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                lines.append(f"{hashlib.sha256(f.read()).hexdigest()}  {os.path.relpath(path, out).replace(os.sep, '/')}")
    with open(os.path.join(ROOT, "dist", "SHA256SUMS"), "w", encoding="utf-8") as f:
        f.write("\n".join(sorted(lines, key=lambda s: s.split("  ", 1)[1])) + "\n")
    print(f"hotovo: {out} ({len(lines)} souborů), otisky v dist/SHA256SUMS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
