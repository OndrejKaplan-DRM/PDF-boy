"""Začernění přes komentář, na který někdo odpověděl nebo ho odškrtl: soubor jde uložit a z celého vlákna v něm nic nezůstane."""
import pymupdf
import pytest

from pdfboy.core import annots, comments
from pdfboy.core.vdoc import VDoc

BAR = pymupdf.Rect(290, 290, 340, 340)
ASIDE = pymupdf.Point(100, 500)


def leftovers(path, words) -> list[str]:
    """Která slova jsou kdekoli v souboru, v objektech i v rozbalených proudech."""
    with pymupdf.open(path) as d:
        blob = b"".join(d.xref_object(x, compressed=True).encode("utf-8", "replace") + (d.xref_stream(x) or b"" if d.xref_is_stream(x) else b"")
                        for x in range(1, d.xref_length()))
    return [w for w in words if w.encode() in blob or w.encode("utf-16-be").hex().upper().encode() in blob.upper()]


def talk(path, spots, group=()) -> str:
    """Strana s vláknem: spots = místa komentářů, každý další odpovídá na předchozí; `group` = pořadí těch, které jsou jen seskupené."""
    with pymupdf.open() as d:
        page, last = d.new_page(), 0
        page.insert_text((72, 100), "Smlouva o dílo")
        page.add_text_annot(ASIDE, "zůstane")
        for k, at in enumerate(spots):
            a = page.add_text_annot(at, f"Pihovatá{k}", icon="Note")
            a.set_info(title=f"Dvorek{k}")
            if last:
                d.xref_set_key(a.xref, "IRT", f"{last} 0 R")
                if k in group:
                    d.xref_set_key(a.xref, "RT", "/Group")
            last = a.xref
        d.save(path)
    return str(path)


def black_out(src, dst, rects=(BAR,)) -> list[str]:
    """Začerní, uloží a vrátí, co na straně zbylo."""
    v = VDoc.open(src)
    annots.redact_mark(v, 0, list(rects))
    v.save_as(str(dst))
    with pymupdf.open(dst) as d:
        page = d[0]
        return [a.info["content"] for a in page.annots()]


@pytest.mark.parametrize("n", [1, 2, 3, 5])
def test_whole_thread_under_the_bar_goes_and_the_file_is_saved(tmp_path, n):
    src = talk(tmp_path / "a.pdf", [(300, 300)] * n)
    assert black_out(src, tmp_path / "b.pdf") == ["zůstane"]
    assert not leftovers(tmp_path / "b.pdf", [f"{w}{k}" for w in ("Pihovatá", "Dvorek") for k in range(n)])


def test_answer_lying_elsewhere_goes_with_its_comment(tmp_path):
    src = talk(tmp_path / "a.pdf", [(300, 300), (400, 600), (200, 700)])
    assert black_out(src, tmp_path / "b.pdf") == ["zůstane"]
    assert not leftovers(tmp_path / "b.pdf", ["Pihovatá0", "Pihovatá1", "Pihovatá2"])


def test_answer_alone_under_the_bar_leaves_the_comment(tmp_path):
    src = talk(tmp_path / "a.pdf", [(400, 600), (300, 300), (200, 700)])
    assert black_out(src, tmp_path / "b.pdf") == ["zůstane", "Pihovatá0"]
    assert not leftovers(tmp_path / "b.pdf", ["Pihovatá1", "Pihovatá2"])


def test_comment_ticked_as_done_can_be_blacked_out(tmp_path):
    v = VDoc.open(talk(tmp_path / "a.pdf", [(300, 300)]))
    page = v.load(0)
    x = next(a.xref for a in page.annots() if a.info["content"] == "Pihovatá0")
    del page
    assert comments.set_done(v, 0, x)
    v.save_as(str(tmp_path / "hotovo.pdf"))
    assert black_out(str(tmp_path / "hotovo.pdf"), tmp_path / "b.pdf") == ["zůstane"]
    assert not leftovers(tmp_path / "b.pdf", ["Pihovatá0", "Completed"])


def test_group_and_circle_of_answers_do_not_stop_the_save(tmp_path):
    src = talk(tmp_path / "a.pdf", [(300, 300)] * 3, group=(1, 2))
    assert black_out(src, tmp_path / "b.pdf") == ["zůstane"]
    with pymupdf.open(src) as d:                                   # poškozený soubor: první odpovídá na poslední
        page = d[0]
        notes = [a.xref for a in page.annots() if a.info["content"].startswith("Pihovatá")]
        d.xref_set_key(notes[0], "IRT", f"{notes[-1]} 0 R")
        d.save(tmp_path / "kruh.pdf")
    assert black_out(str(tmp_path / "kruh.pdf"), tmp_path / "c.pdf") == ["zůstane"]
    assert not leftovers(tmp_path / "c.pdf", ["Pihovatá0", "Pihovatá1", "Pihovatá2"])


def test_marks_from_a_colleague_may_be_grouped_or_answered(tmp_path):
    """Značky začernění z Acrobatu bývají seskupené a jde na ně odpovědět."""
    src = tmp_path / "a.pdf"
    with pymupdf.open() as d:
        page = d.new_page()
        for k in range(3):
            page.insert_text((72, 100 + 40 * k), f"Pihovatá{k} zbytek{k}")
        marks = [page.add_redact_annot(page.search_for(f"Pihovatá{k}")[0]).xref for k in range(3)]
        for x in marks[1:]:
            d.xref_set_key(x, "IRT", f"{marks[0]} 0 R")
            d.xref_set_key(x, "RT", "/Group")
        said = page.add_text_annot((400, 400), "Dvorek se ptá proč")
        d.xref_set_key(said.xref, "IRT", f"{marks[0]} 0 R")
        d.save(src)
    v = VDoc.open(str(src))
    annots.redact_mark(v, 0, [pymupdf.Rect(300, 700, 340, 720)])                   # vlastní značka, ať se začernění při uložení provede
    v.save_as(str(tmp_path / "b.pdf"))
    with pymupdf.open(tmp_path / "b.pdf") as d:
        assert d[0].get_text().split() == ["zbytek0", "zbytek1", "zbytek2"]
    assert not leftovers(tmp_path / "b.pdf", ["Dvorek se pt"])
