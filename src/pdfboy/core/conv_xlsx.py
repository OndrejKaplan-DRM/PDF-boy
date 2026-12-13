"""Zápis tabulek převedeného dokumentu do .xlsx (Excel, LibreOffice) bez knihoven: zip + XML (D-041, volba 2a).

Každá tabulka na vlastním listu. Čísla jako čísla („1 275,50“ → 1275,5 ve formátu s oddělovači, „26 985 Kč“ → číslo
s formátem „Kč“, „3,5 %“ → procento), data jako data (14. 4. 2026). Jako text zůstává všechno, co by Excel pokazil:
nuly na začátku, účty, rodná čísla, PSČ, telefony, „Z0001“, „1/2“. Nejisté buňky jsou žluté."""
from __future__ import annotations

import datetime
import io
import re
import zipfile
from xml.sax.saxutils import escape

from .conv_model import CONFIRMED, CURRENCY, DATE, FIXED, Doc, clean, decimals, number

BASE_FMT = {0: 0, 2: 4}          # počet desetinných míst → vestavěný formát (#,##0 = 3, #,##0.00 = 4)


def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


FILL = {"nejiste": 2, CONFIRMED: 3, FIXED: 4}        # výplň buňky podle stavu kontroly (barvy jako ve Wordu)


def mark_of(c) -> str:
    return "nejiste" if c.unsure else c.state if c.state in (CONFIRMED, FIXED) else ""


class _Styles:
    """Kombinace (formát čísla, žlutá, tučně) → index stylu buňky."""

    def __init__(self):
        self.fmts: dict[str, int] = {}
        self.xfs: list[tuple[int, int, bool]] = [(0, 0, False)]

    def fmt_id(self, code: str | None, places: int = 0) -> int:
        if code is None:
            return 49                                              # text („@“)
        if code == "num":
            if places == 0:
                return 3
            if places == 2:
                return 4
            code = "#,##0." + "0" * places
        if code not in self.fmts:
            self.fmts[code] = 164 + len(self.fmts)
        return self.fmts[code]

    def xf(self, fmt: int, fill, bold: bool) -> int:
        """fill: 0 nic | 2 žlutá (nejisté) | 3 zelená (při kontrole potvrzeno) | 4 modrá (při kontrole opraveno)."""
        key = (fmt, int(fill) * 2 if fill is True else int(fill), bold)
        if key not in self.xfs:
            self.xfs.append(key)
        return self.xfs.index(key)

    def xml(self) -> str:
        nf = "".join(f'<numFmt numFmtId="{i}" formatCode="{escape(c, {chr(34): "&quot;"})}"/>' for c, i in self.fmts.items())
        xfs = "".join(f'<xf numFmtId="{f}" fontId="{1 if b else 0}" fillId="{y}" borderId="0" xfId="0"'
                      f'{" applyNumberFormat=" + chr(34) + "1" + chr(34) if f else ""}{" applyFill=" + chr(34) + "1" + chr(34) if y else ""}'
                      f'{" applyFont=" + chr(34) + "1" + chr(34) if b else ""}/>' for f, y, b in self.xfs)
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<numFmts count="{len(self.fmts)}">{nf}</numFmts>'
                '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                '<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                + "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{rgb}"/><bgColor indexed="64"/></patternFill></fill>'
                          for rgb in ("FFF59D", "C8E6C9", "BBDEFB")) + '</fills>'
                '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                f'<cellXfs count="{len(self.xfs)}">{xfs}</cellXfs>'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def cell_value(text: str):
    """Text buňky → (hodnota pro Excel, druh, formát): ("číslo"|"datum"|"text")."""
    t = clean(text).strip()
    m = DATE.match(t)
    if m:
        try:
            d = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            return (d - datetime.date(1899, 12, 30)).days, "datum", "d.m.yyyy"
        except ValueError:
            pass
    v = number(t)
    if v is None:
        return t, "text", None
    suffix = CURRENCY.search(t)
    places = decimals(t)
    if suffix and suffix.group(1) == "%":
        return v / 100, "číslo", "0" + ("." + "0" * places if places else "") + "%"
    if suffix:
        return v, "číslo", "#,##0" + ("." + "0" * places if places else "") + f'\\ "{suffix.group(1)}"'
    return v, "číslo", ("num", places)


def to_bytes(doc: Doc) -> bytes:
    tables = doc.tables()
    st = _Styles()
    sheets = []
    blocks: list[list] = []                                        # listy: [tabulka, …]; oddíly formuláře pod sebou
    for t in tables:
        if t.group and blocks and blocks[-1][-1].group == t.group:
            blocks[-1].append(t)
        else:
            blocks.append([t])
    for group in blocks:
        rows_xml, widths, i0 = [], [8] * max(t.ncols for t in group), 0
        head0 = False
        for gi, t in enumerate(group):
            head = all(number(c.text) is None for c in t.rows[0]) and len(t.rows) > 1
            head0 = head0 or (gi == 0 and head and len(group) == 1)
            for i, row in enumerate(t.rows, 1):
                cells = []
                r = i0 + i
                for j, c in enumerate(row):
                    if not c.text:
                        continue
                    val, kind, fmt = cell_value(c.text)
                    bold = c.bold or (i == 1 and head)
                    ref = f"{_col(j)}{r}"
                    widths[j] = max(widths[j], min(60, len(c.text) + 2))
                    if kind == "text":
                        sx = st.xf(st.fmt_id(None), FILL.get(mark_of(c), 0), bold)
                        cells.append(f'<c r="{ref}" t="inlineStr" s="{sx}"><is><t xml:space="preserve">{escape(val)}</t></is></c>')
                    else:
                        fid = st.fmt_id(*fmt) if isinstance(fmt, tuple) else st.fmt_id(fmt)
                        sx = st.xf(fid, FILL.get(mark_of(c), 0), bold)
                        cells.append(f'<c r="{ref}" s="{sx}"><v>{repr(float(val)) if kind == "číslo" else int(val)}</v></c>')
                rows_xml.append(f'<row r="{r}">{"".join(cells)}</row>')
            i0 += len(t.rows)
            for note in t.notes:
                i0 += 1
                rows_xml.append(f'<row r="{i0 + 1}"><c r="A{i0 + 1}" t="inlineStr"><is><t>{escape("Kontrola: " + note)}</t></is></c></row>')
            i0 += 1                                                # prázdný řádek mezi oddíly
        cols = "".join(f'<col min="{j + 1}" max="{j + 1}" width="{w}" customWidth="1"/>' for j, w in enumerate(widths))
        freeze = ('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                  '</sheetView></sheetViews>') if head0 else ""
        sheets.append(('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       f'{freeze}<cols>{cols}</cols><sheetData>{"".join(rows_xml)}</sheetData></worksheet>'))
    if not sheets:
        sheets.append('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                      '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>V dokumentu nebyla nalezena žádná tabulka.</t></is></c></row></sheetData></worksheet>')
    names = [f"Tabulka {k}" for k in range(1, len(sheets) + 1)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{k}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for k in range(1, len(sheets) + 1)) + "</Types>")
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{n}" sheetId="{k}" r:id="rId{k}"/>' for k, n in enumerate(names, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{k}.xml"/>'
                             for k in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        for k, xml in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{k}.xml", xml)
        z.writestr("xl/styles.xml", st.xml())
    return buf.getvalue()


def tsv(t) -> str:
    """Tabulka jako text oddělený tabulátory (schránka → vložit do Excelu); znaky, které by rozbily buňky, pryč."""
    return "\n".join("\t".join(re.sub(r"[\t\r\n]+", " ", c.text) for c in r) for r in t.rows)
