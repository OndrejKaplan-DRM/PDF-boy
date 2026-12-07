"""Vyrobí zkušební PDF (žádná skutečná data). Spuštění: python tests/gen_pdfs.py [složka]."""
from __future__ import annotations

import os
import sys

import pymupdf

CZ = "Příliš žluťoučký kůň úpěl ďábelské ódy. "
LOREM = ("Zkušební odstavec číslo {n}. " + CZ * 3 + "Text slouží jen k testům programu PDF-boy. ")


def _text_page(doc, n, w=595, h=842, extra=""):
    page = doc.new_page(width=w, height=h)
    html = f"<h2>Strana {n}</h2><p>{LOREM.format(n=n) * 4}</p><p>UNIKAT{n:04d} {extra}</p>"
    page.insert_htmlbox(pymupdf.Rect(50, 50, w - 50, h - 50), html, css="body{font-size:11pt;font-family:sans-serif}")
    return page


def text_doc(path, pages=12, toc=True):
    doc = pymupdf.open()
    for n in range(1, pages + 1):
        _text_page(doc, n)
    if toc:
        t = [[1, "Úvod", 1]]
        if pages >= 4:
            t += [[2, "Oddíl 1.1", 2], [1, "Kapitola druhá", 4]]
        if pages >= 9:
            t += [[1, "Kapitola třetí", 9]]
        doc.set_toc(t)
    doc.set_metadata({"title": "Zkušební dokument", "author": "Tester Testovič", "subject": "test",
                      "keywords": "pdf, test", "creator": "gen_pdfs.py", "producer": "PyMuPDF"})
    doc.save(path, garbage=3, deflate=True)
    doc.close()


def big_doc(path, pages=1200):
    doc = pymupdf.open()
    for n in range(1, pages + 1):
        page = doc.new_page()
        page.insert_text((72, 100), f"Velky dokument, strana {n}", fontsize=14)
        page.insert_text((72, 130), f"UNIKAT{n:04d}", fontsize=11)
    doc.save(path, garbage=3, deflate=True)
    doc.close()


def mixed_doc(path):
    doc = pymupdf.open()
    _text_page(doc, 1)                       # A4 na výšku
    _text_page(doc, 2, 842, 595)             # A4 na šířku
    _text_page(doc, 3, 842, 1191)            # A3
    _text_page(doc, 4, 2384, 3370)           # A0
    p = _text_page(doc, 5)
    p.set_rotation(90)
    doc.save(path)
    doc.close()


def scan_doc(path, pages=3, dpi=200, noise=True):
    """Napodobenina skenu: stránka je jeden velký obrázek bez textové vrstvy."""
    src = pymupdf.open()
    for n in range(1, pages + 1):
        _text_page(src, n, extra="SKEN")
    out = pymupdf.open()
    for pg in src:
        pix = pg.get_pixmap(dpi=dpi, alpha=False)
        if noise:                              # šum, aby obrázek nešel triviálně zkomprimovat
            s = bytearray(pix.samples)
            seed = 12345 + pg.number
            for i in range(0, len(s), 7):
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                s[i] = max(0, min(255, s[i] - (seed >> 16) % 24))
            pix = pymupdf.Pixmap(pix.colorspace, pix.width, pix.height, bytes(s), False)
        page = out.new_page(width=pg.rect.width, height=pg.rect.height)
        page.insert_image(page.rect, pixmap=pix)
    out.save(path, deflate=True)
    out.close()
    src.close()


def encrypted_doc(path, user="tajne", owner="vlastnik"):
    doc = pymupdf.open()
    for n in range(1, 4):
        _text_page(doc, n, extra="ZAHESLOVANO")
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=user, owner_pw=owner,
             permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_ACCESSIBILITY)
    doc.close()


def form_doc(path):
    doc = pymupdf.open()
    page = _text_page(doc, 1, extra="FORMULAR")
    for k, (name, val) in enumerate((("jmeno", ""), ("poznamka", "předvyplněno"))):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.field_value = val
        w.rect = pymupdf.Rect(72, 600 + 40 * k, 300, 624 + 40 * k)
        page.add_widget(w)
    c = pymupdf.Widget()
    c.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
    c.field_name = "souhlas"
    c.field_value = False
    c.rect = pymupdf.Rect(72, 700, 90, 718)
    page.add_widget(c)
    s = pymupdf.Widget()
    s.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
    s.field_name = "podpis1"
    s.rect = pymupdf.Rect(320, 690, 520, 740)
    try:
        page.add_widget(s)
    except Exception:
        pass
    doc.save(path)
    doc.close()


def attach_doc(path):
    doc = pymupdf.open()
    _text_page(doc, 1, extra="PRILOHA")
    doc.embfile_add("priloha.txt", "obsah přílohy".encode("utf-8"), desc="zkušební příloha")
    doc.save(path)
    doc.close()


def corrupt_doc(path, source):
    data = open(source, "rb").read()
    open(path, "wb").write(data[: len(data) * 2 // 3])


def images(folder):
    src = pymupdf.open()
    pg = _text_page(src, 1, extra="OBRAZEK")
    pix = pg.get_pixmap(dpi=100, alpha=False)
    pix.save(os.path.join(folder, "obrazek.png"))
    pix.save(os.path.join(folder, "fotka.jpg"), jpg_quality=85)
    wide = pg.get_pixmap(dpi=60, clip=pymupdf.Rect(0, 0, 595, 300), alpha=False)
    wide.save(os.path.join(folder, "siroky.png"))
    src.close()


def make_all(folder: str) -> dict:
    os.makedirs(folder, exist_ok=True)
    f = lambda name: os.path.join(folder, name)
    files = {"text": f("text.pdf"), "druhy": f("druhý dokument.pdf"), "velky": f("velky.pdf"), "ruzne": f("ruzne.pdf"),
             "sken": f("sken.pdf"), "heslo": f("heslo.pdf"), "formular": f("formular.pdf"),
             "priloha": f("priloha.pdf"), "vadny": f("vadny.pdf"), "png": f("obrazek.png"),
             "jpg": f("fotka.jpg"), "siroky": f("siroky.png")}
    stamp = f(".hotovo-3")
    if os.path.exists(stamp) and all(os.path.exists(p) for p in files.values()):
        return files
    text_doc(files["text"], 12)
    text_doc(files["druhy"], 5, toc=False)
    big_doc(files["velky"], 1200)
    mixed_doc(files["ruzne"])
    scan_doc(files["sken"])
    encrypted_doc(files["heslo"])
    form_doc(files["formular"])
    attach_doc(files["priloha"])
    corrupt_doc(files["vadny"], files["text"])
    images(folder)
    open(stamp, "w").close()
    return files


if __name__ == "__main__":
    out = make_all(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "_data"))
    for k, v in out.items():
        print(f"{k:10s} {os.path.getsize(v):>10,d}  {v}")
