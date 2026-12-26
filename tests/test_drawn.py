"""Obrázky, které se při začernění nebo zmenšení souboru přepisují: vrstva, vyhlazování a převod barev jim musí zůstat (D-142).
Do 0.20.0 se obrázek z vypnuté vrstvy po uložení objevil na straně."""
import io

import numpy as np
import pymupdf
import pytest
from PIL import Image

from pdfboy.core import annots, drawn, tools
from pdfboy.core.vdoc import VDoc

SPOTS = {"obyčejný": (50, 50, 90, 90), "skrytý": (100, 50, 140, 90), "hladký": (150, 50, 190, 90), "zapnutý": (200, 50, 240, 90),
         "pod ním": (250, 50, 290, 90), "nad ním": (250, 50, 290, 90)}
EXTRA = {"skrytý": {"OC": "interní"}, "hladký": {"Interpolate": "true", "Intent": "/Perceptual"}, "zapnutý": {"OC": "tisk"},
         "nad ním": {"OC": "interní", "Interpolate": "true"}}


def _picture(seed: int) -> bytes:
    y, x = np.mgrid[0:300, 0:300]
    grey = (128 + 60 * np.sin(x / 17 + seed) + 50 * np.cos(y / 13)).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(np.dstack([grey, grey[::-1], grey.T])).save(out, "JPEG", quality=95)
    return out.getvalue()


def _sheet(path, nested: bool) -> None:
    """Strana s obrázky stejné velikosti; `nested` je má až ve vnořeném obsahu, jak to píše InDesign."""
    d = pymupdf.open()
    p = d.new_page(width=400, height=300)
    layers = {"interní": d.add_ocg("interní", on=False), "tisk": d.add_ocg("tisk", on=True)}
    for k, (name, box) in enumerate(SPOTS.items()):
        x = p.insert_image(box, stream=_picture(k))
        for key, value in EXTRA.get(name, {}).items():
            d.xref_set_key(x, key, f"{layers[value]} 0 R" if key == "OC" else value)
    if nested:
        form = d.get_new_xref()
        kind, have = d.xref_get_key(p.xref, "Resources")
        d.update_object(form, f"<</Type/XObject/Subtype/Form/BBox[0 0 400 300]/Matrix[1 0 0 1 -30 0]/Resources {have}>>")
        d.update_stream(form, p.read_contents(), new=True)
        d.xref_set_key(p.xref, "Resources", f"<</XObject<</Vnitrek {form} 0 R>>>>")
        d.update_stream(p.get_contents()[0], b"q 1 0 0 1 30 0 cm /Vnitrek Do Q")
        for x in p.get_contents()[1:]:
            d.update_stream(x, b" ")
    d.save(path)


def _found(doc) -> list[tuple]:
    """(kde, co má navíc) v pořadí kreslení; vrstvy jménem, čísla objektů se uložením mění."""
    names, page, out = {x: o["name"] for x, o in doc.get_ocgs().items()}, doc[0], []
    for x, at in drawn.placed(page):
        extra = dict(drawn._extra(doc, x))
        if "OC" in extra:
            extra["OC"] = names[int(extra["OC"].split()[0])]
        box = (pymupdf.Rect(0, 0, 1, 1) * at).normalize()
        out.append(((round(box.x0), round(300 - box.y1), round(box.x1), round(300 - box.y0)), extra))
    return out


def _redacted(src, dst) -> None:
    v = VDoc.open(str(src))
    annots.redact_mark(v, 0, [pymupdf.Rect(40, 60, 300, 70)])
    v.save_as(str(dst))
    v.close()


def _shrunk(src, dst) -> None:
    with pymupdf.open(src) as d:
        dst.write_bytes(tools.shrink_bytes(d, 130, 65))


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("work", [_redacted, _shrunk])
def test_rewritten_pictures_keep_their_layer_and_look(tmp_path, work, nested):
    src, dst = tmp_path / "a.pdf", tmp_path / "b.pdf"
    _sheet(src, nested)
    work(src, dst)
    want = [(box, EXTRA.get(name, {})) for name, box in SPOTS.items()]
    with pymupdf.open(src) as before, pymupdf.open(dst) as after:
        assert _found(before) == want
        assert _found(after) == want
        shown = [[tuple(round(v) for v in im["bbox"]) for im in d[0].get_image_info()] for d in (before, after)]
        assert shown[0] == shown[1] and len(shown[0]) == 4          # skryté zůstaly skryté
        assert all((im[2] < 300) == (work is _shrunk) for im in after[0].get_images())      # zmenšily se opravdu všechny


def test_covered_picture_vanishes_and_the_rest_keep_their_own(tmp_path):
    """Obrázek celý pod pruhem ze strany zmizí; ostatní se kvůli tomu nesmějí posunout o jeden."""
    src = tmp_path / "a.pdf"
    _sheet(src, False)
    v = VDoc.open(str(src))
    annots.redact_mark(v, 0, [pymupdf.Rect(95, 45, 145, 95), pymupdf.Rect(145, 60, 300, 70)])
    v.save_as(str(tmp_path / "b.pdf"))
    with pymupdf.open(tmp_path / "b.pdf") as d:
        assert _found(d) == [(box, EXTRA.get(name, {})) for name, box in SPOTS.items() if name != "skrytý"]


@pytest.mark.parametrize("broken", [b"1 0 0 1 --5 0 cm", b"1 0 0 1 cm", b"1 0 0 1 0 1.2.3 cm"])
def test_malformed_numbers_do_not_stop_the_redaction(tmp_path, broken):
    src, dst = tmp_path / "vadný.pdf", tmp_path / "začerněný.pdf"
    _sheet(src, nested=True)
    d = pymupdf.open(src)
    x = d[0].get_contents()[0]
    d.update_stream(x, b"q " + broken + b" Q " + d.xref_stream(x))
    d.save(tmp_path / "vadný2.pdf")
    d.close()
    _redacted(tmp_path / "vadný2.pdf", dst)
    with pymupdf.open(dst) as out:
        assert len(_found(out)) == len(SPOTS)
