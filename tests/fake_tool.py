"""Napodobenina okna sourozence ze sady Boy (PicsViewer, Paint-Boy, OCR-boy): zapíše, s čím byla spuštěna, a skončí.
FAKE_TOOL_LOG = soubor, do kterého přidá řádek JSON {"argv": […], "cwd": "…"}."""
import json
import os
import sys

log = os.environ.get("FAKE_TOOL_LOG")
if log:
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}, ensure_ascii=False) + "\n")
