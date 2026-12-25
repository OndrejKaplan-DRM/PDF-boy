"""Všechny druhy úprav, které jde s dokumentem v okně udělat, a jak v uloženém souboru poznat, že v něm jsou.

Zkoušky z nich skládají situace, na které by jednotlivé testy nemyslely: úprava poškozeného souboru, úprava mezi označením k začernění
a uložením. Nová úprava = nový řádek v EDITS."""
import pymupdf

from pdfboy.core import annots, attach, comments, edits, links, noteclip, outline_edit, resize, retype

SECRET = "Pihovatý"
PICTURE = pymupdf.Rect(72, 300, 272, 360)


def damage(raw: bytes, xref: int) -> bytes:
    """Seznam objektů tvrdí o `xref`, že je o kus vedle."""
    at = raw.index(b"\n", raw.rindex(b"\nxref\n") + 6) + 1 + 20 * xref      # řádky seznamu mají pevnou délku
    return raw[:at] + b"%010d" % (int(raw[at:at + 10]) + 7) + raw[at + 10:]


def make(path, words="Smlouva", pages=3, whole=False, **save) -> str:
    """Smlouva o třech stranách s polem, osnovou, poznámkou a podpisem (obrázek na druhé straně). S `whole` je soubor v pořádku, jinak
    má jeden vadný objekt, na který nic neukazuje."""
    doc = pymupdf.open()
    for i in range(pages):
        p = doc.new_page()
        p.insert_text((72, 100), f"{words} strana {i + 1}", fontsize=14)
        p.insert_text((72, 140), f"Jméno: {SECRET}", fontsize=14)
        if i == 1:
            p.insert_image(PICTURE, pixmap=_signature())
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.text_fontsize = "misto", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(72, 200, 300, 220), 11
    doc[0].add_widget(w)
    doc[pages - 1].add_text_annot((400, 60), "Stará")
    doc.set_toc([[1, "Úvod", 1], [1, "Závěr", pages]])
    unused = doc.get_new_xref()
    doc.update_object(unused, "<</Nic 1>>")
    raw = doc.tobytes(garbage=0, **save)
    with open(path, "wb") as f:
        f.write(raw if whole else damage(raw, unused))
    return str(path)


def in_units(raw: bytes, unit: float, turn: int = 0) -> bytes:
    """Tentýž dokument, jehož strany jsou zapsané v jednotce `unit` bodů a v souboru otočené. Vypadá stejně a souřadnice má stejné."""
    doc, moved, m = pymupdf.open(stream=raw, filetype="pdf"), set(), pymupdf.Matrix(1 / unit, 1 / unit)
    for page in doc:
        if unit != 1:
            page.wrap_contents()
            pymupdf.TOOLS._insert_contents(page, f"q {m.a} 0 0 {m.d} 0 0 cm\n".encode(), 0)
            pymupdf.TOOLS._insert_contents(page, b"\nQ\n", 1)
            resize._annots(page, m, moved)
            doc.xref_set_key(page.xref, "MediaBox", f"[0 0 {page.rect.width / unit} {page.rect.height / unit}]")
            doc.xref_set_key(page.xref, "UserUnit", str(unit))
        page.set_rotation(turn)
    return doc.tobytes()


def _signature() -> pymupdf.Pixmap:
    with pymupdf.open() as d:
        p = d.new_page(width=200, height=60)
        p.draw_bezier((10, 50), (60, -20), (120, 90), (190, 10), color=(0, 0, 0), width=4)
        return p.get_pixmap(dpi=100)


def text(doc, i=0) -> str:
    return doc[i].get_text()


def word(vdoc, row, what) -> pymupdf.Rect:
    return next(pymupdf.Rect(w[:4]) for w in vdoc.load(row).get_text("words") if what in w[4])


def notes(doc, i=0) -> list[str]:
    page = doc[i]                                                  # poznámka platí jen, dokud žije její strana
    return [a.info["content"] for a in page.annots()]


def spots(doc, i=0) -> list[pymupdf.Rect]:
    page = doc[i]
    return [pymupdf.Rect(a.rect) for a in page.annots()]


def fields(doc, i=0) -> list[tuple[int, str]]:
    page = doc[i]
    return [(w.xref, w.field_value) for w in page.widgets()]


def dark_pictures(doc) -> int:
    """Kolik obrázků v dokumentu má na sobě pořád něco tmavého."""
    found = {im[0] for i in range(doc.page_count) for im in doc.get_page_images(i, full=True)}
    return sum(min(pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(doc, x)).samples) < 100 for x in found)


def _retype(v):
    r = word(v, 1, "Smlouva")
    retype.replace_text(v, retype.text_at(v, 1, [r + (2, 2, -2, -2)]), "Dohoda strana 2")


def _old(v) -> int:
    page = v.load(v.page_count - 1)
    return next(a.xref for a in page.annots())


EDITS = {                                                          # jméno: (úprava, je v uloženém souboru?)
    "poznámka": (lambda v: annots.note(v, 1, (60, 60), "Zavolat"), lambda d: "Zavolat" in notes(d, 1)),
    "přepsaná poznámka": (lambda v: comments.rewrite(v, 2, _old(v), "Nová"), lambda d: notes(d, 2) == ["Nová"]),
    "vyřízená poznámka": (lambda v: comments.set_done(v, 2, _old(v)), lambda d: len(notes(d, 2)) == 2),
    "posunutá poznámka": (lambda v: edits.place_annot(v, 2, _old(v), pymupdf.Rect(300, 300, 320, 320)), lambda d: spots(d, 2)[0].x0 > 290),
    "smazaná poznámka": (lambda v: annots.delete_annot(v, 2, _old(v)), lambda d: notes(d, 2) == []),
    "zkopírovaná poznámka": (lambda v: noteclip.put(v, [0, 1], noteclip.take(v, 2, _old(v))), lambda d: "Stará" in notes(d) and notes(d, 1) == ["Stará"]),
    "zvýraznění": (lambda v: annots.markup(v, 1, [word(v, 1, "Smlouva")]), lambda d: len(notes(d, 1)) == 1),
    "psaní do stránky": (lambda v: annots.typewriter(v, 1, (72, 500), "Souhlasím"), lambda d: "Souhlasím" in notes(d, 1)),
    "kreslení": (lambda v: edits.shape(v, 1, "obdélník", [pymupdf.Point(60, 400), pymupdf.Point(300, 480)]), lambda d: len(notes(d, 1)) == 1),
    "razítko": (lambda v: edits.text_stamp(v, 1, pymupdf.Point(300, 500), "SCHVÁLENO"), lambda d: len(notes(d, 1)) == 1),
    "odkaz": (lambda v: links.add(v, {1: [word(v, 1, "Smlouva")]}, ("https://example.com/", -1)), lambda d: d[1].first_link.uri == "https://example.com/"),
    "oprava textu": (_retype, lambda d: "Dohoda" in text(d, 1) and "Smlouva" not in text(d, 1)),
    "začernění": (lambda v: annots.redact_mark(v, 0, [word(v, 0, SECRET)]), lambda d: SECRET not in text(d) and SECRET in text(d, 2)),
    "formulář": (lambda v: annots.set_fields(v, {(0, fields(v.main.doc)[0][0]): "Praha"}), lambda d: fields(d)[0][1] == "Praha"),
    "příloha": (lambda v: attach.add(v, "ceny.txt", b"100"), lambda d: d.embfile_count() == 1),
    "vodoznak": (lambda v: edits.watermark(v, [0, 1, 2], "KOPIE"), lambda d: all("KOPIE" in text(d, i) for i in range(3))),
    "číslování": (lambda v: edits.running_text(v, [0, 1, 2], "List {n}"), lambda d: all("List" in text(d, i) for i in range(3))),
    "ořez": (lambda v: edits.crop(v, [1], 1, pymupdf.Rect(50, 50, 400, 400)), lambda d: round(d[1].rect.width) == 350),
    "velikost stran": (lambda v: resize.unify(v, [0, 1, 2], (420, 595)), lambda d: [round(p.rect.width) for p in d] == [420, 420, 420]),
    "otočení": (lambda v: v.rotate([1], 90), lambda d: [p.rotation for p in d] == [0, 90, 0]),
    "smazání strany": (lambda v: v.delete([0]), lambda d: d.page_count == 2 and "strana 2" in text(d)),
    "pořadí": (lambda v: v.reverse(), lambda d: "strana 3" in text(d) and "strana 1" in text(d, 2)),
    "zdvojení": (lambda v: v.duplicate([1]), lambda d: d.page_count == 4 and "strana 2" in text(d, 2)),
    "záložka": (lambda v: outline_edit.rename(v, 0, "Začátek"), lambda d: [t[1] for t in d.get_toc()] == ["Začátek", "Závěr"]),
    "vlastnosti": (lambda v: setattr(v, "meta_override", {"title": "Nájem"}), lambda d: d.metadata["title"] == "Nájem"),
    "heslo": (lambda v: setattr(v, "encrypt", {"mode": "aes", "user": "heslo"}), lambda d: d.needs_pass and d.authenticate("heslo") > 0),
}
