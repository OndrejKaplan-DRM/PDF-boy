"""Vyrobí zkušební PDF (žádná skutečná data). Spuštění: python tests/gen_pdfs.py [složka]."""
from __future__ import annotations

import os
import sys
import tempfile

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
    if pages >= 3:
        doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(50, 700, 250, 730), "page": 2, "to": pymupdf.Point(0, 0)})
        doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(300, 700, 500, 730), "uri": "https://example.com/"})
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


def signed_doc(path, source, folder):
    """Podepsané PDF (certifikát podepsaný sám sebou, vyrobený jen pro test). Potřebuje pyhanko a cryptography."""
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Tester Testovič"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Zkušební s.r.o.")])
    start = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    usage = x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False,
                          key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(4242)
            .not_valid_before(start).not_valid_after(start + datetime.timedelta(days=3650))
            .add_extension(usage, critical=True).sign(key, hashes.SHA256()))
    kp, cp = os.path.join(folder, "_k.pem"), os.path.join(folder, "_c.pem")
    open(kp, "wb").write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    open(cp, "wb").write(cert.public_bytes(serialization.Encoding.PEM))
    signer = signers.SimpleSigner.load(kp, cp)
    with open(source, "rb") as f:
        out = signers.sign_pdf(IncrementalPdfFileWriter(f), signers.PdfSignatureMetadata(field_name="Podpis1", reason="zkouška"), signer=signer)
    open(path, "wb").write(out.getvalue())
    os.remove(kp)
    os.remove(cp)


FILES = {"text": "text.pdf", "druhy": "druhý dokument.pdf", "velky": "velky.pdf", "ruzne": "ruzne.pdf", "sken": "sken.pdf",
         "heslo": "heslo.pdf", "formular": "formular.pdf", "priloha": "priloha.pdf", "vadny": "vadny.pdf", "png": "obrazek.png",
         "jpg": "fotka.jpg", "siroky": "siroky.png", "podepsany": "podepsany.pdf"}
STAMP = ".hotovo-5"


def make_all(folder: str) -> dict:
    """Zkušební soubory, vyrobí se jednou. Běhy zkoušek pouštěné vedle sebe mají složku společnou: soubory proto vznikají stranou
    a na místo jdou celé, jinak by jeden běh četl, co druhý právě přepisuje."""
    os.makedirs(folder, exist_ok=True)
    f = lambda name: os.path.join(folder, name)
    ready = lambda: os.path.exists(f(STAMP)) and all(os.path.exists(f(name)) for key, name in FILES.items() if key != "podepsany")
    if not ready():
        with tempfile.TemporaryDirectory(dir=folder) as aside:
            _make(aside)
            made = sorted(os.listdir(aside), key=lambda name: name == STAMP)               # značka hotového až nakonec
            for name in made if not ready() else ():
                os.replace(os.path.join(aside, name), f(name))
    return {key: f(name) for key, name in FILES.items() if key != "podepsany" or os.path.exists(f(name))}


def _make(folder: str):
    f = {key: os.path.join(folder, name) for key, name in FILES.items()}
    text_doc(f["text"], 12)
    text_doc(f["druhy"], 5, toc=False)
    big_doc(f["velky"], 1200)
    mixed_doc(f["ruzne"])
    scan_doc(f["sken"])
    encrypted_doc(f["heslo"])
    form_doc(f["formular"])
    attach_doc(f["priloha"])
    corrupt_doc(f["vadny"], f["text"])
    images(folder)
    try:
        signed_doc(f["podepsany"], f["druhy"], folder)
    except ImportError:
        pass                                   # bez pyhanko se test podpisů přeskočí
    open(os.path.join(folder, STAMP), "w").close()


if __name__ == "__main__":
    out = make_all(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "_data"))
    for k, v in out.items():
        print(f"{k:10s} {os.path.getsize(v):>10,d}  {v}")
