"""Stáhne jazyková data pro OCR (Tesseract „fast“, licence Apache 2.0) do ocr/tessdata a ověří jejich otisk.

    python packaging/get_tessdata.py

Spouští se při sestavení a před testy (aplikace sama na síť nesmí a data si nikdy nestahuje). Jiný jazyk nebo
přesnější model „best“ stačí do složky ocr/tessdata přikopírovat jako <jazyk>.traineddata."""
import hashlib
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/"
FILES = {"ces.traineddata": "934bcaf97ef3348413263331131c9fa7f55f30db333c711929c124fb635f7e1b",
         "eng.traineddata": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"}
NOTE = ("Jazyková data pro OCR: projekt Tesseract, sada tessdata_fast 4.1.0, licence Apache 2.0\n"
        "https://github.com/tesseract-ocr/tessdata_fast\n")


def main() -> int:
    out = os.path.join(ROOT, "ocr", "tessdata")
    os.makedirs(out, exist_ok=True)
    for name, sha in FILES.items():
        path = os.path.join(out, name)
        if not (os.path.isfile(path) and hashlib.sha256(open(path, "rb").read()).hexdigest() == sha):
            print("stahuji", name)
            data = urllib.request.urlopen(BASE + name, timeout=120).read()
            if hashlib.sha256(data).hexdigest() != sha:
                print("CHYBA: otisk nesouhlasí:", name)
                return 1
            with open(path, "wb") as f:
                f.write(data)
    with open(os.path.join(out, "LICENCE.txt"), "w", encoding="utf-8") as f:
        f.write(NOTE)
    print("jazyková data:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
