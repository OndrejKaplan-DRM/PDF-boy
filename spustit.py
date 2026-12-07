"""Spuštění ze zdrojů: python spustit.py [soubor.pdf …]. Sestavená aplikace startuje stejným souborem;
když se spustitelný soubor jmenuje …cli…, běží příkazová řádka."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

if __name__ == "__main__":
    if "cli" in os.path.basename(sys.argv[0]).lower():
        from pdfboy.cli import main
        sys.exit(main())
    from pdfboy.app import main
    sys.exit(main())
