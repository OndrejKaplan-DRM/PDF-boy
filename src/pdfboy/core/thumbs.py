"""Náhledy prvních stran pro Průzkumník. Běží jako pracovní proces (`PDFboy-cli nahledy`): okno posílá po řádcích JSON
{"id", "cesta", "px"} a dostává {"id", "stav", "stran", "png"}. Vadný nebo obří soubor tak nezastaví ani neshodí okno.
Nic se neukládá na disk. Proces končí sám, když okno zavře vstup."""
from __future__ import annotations

import base64
import json

import pymupdf

from .source import IMAGE_EXT, file_ext, open_image

OK, LOCKED, BAD = "ok", "zamceno", "chyba"


def make(path: str, px: int) -> dict:
    """Náhled první strany tak, aby delší strana měla `px` pixelů. Zaheslovaný soubor se jen označí, na heslo se neptá."""
    try:
        with (open_image if file_ext(path) in IMAGE_EXT else pymupdf.open)(path) as doc:
            if doc.needs_pass:
                return {"stav": LOCKED}
            if not doc.page_count:
                return {"stav": BAD}
            page = doc[0]
            k = px / max(page.rect.width, page.rect.height, 1)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(k, k), alpha=False, colorspace=pymupdf.csRGB)
            return {"stav": OK, "stran": doc.page_count, "png": base64.b64encode(pix.tobytes("png")).decode("ascii")}
    except Exception:                                              # vadný soubor: okno ukáže prázdný list se značkou
        return {"stav": BAD}


def serve(inp, out) -> None:
    pymupdf.TOOLS.mupdf_display_errors(False)
    for line in inp:
        try:
            job = json.loads(line)
        except ValueError:
            continue
        out.write(json.dumps({"id": job["id"], **make(job["cesta"], int(job["px"]))}) + "\n")
        out.flush()
