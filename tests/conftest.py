import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PDFBOY_NO_OPEN", "1")                 # převod v testech nespouští Word ani Excel


@pytest.fixture(scope="session")
def pdfs():
    import gen_pdfs
    return gen_pdfs.make_all(os.path.join(ROOT, "tests", "_data"))
