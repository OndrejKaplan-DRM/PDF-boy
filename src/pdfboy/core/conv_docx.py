"""Zápis převedeného dokumentu do .docx (Word, LibreOffice) bez knihoven: zip + XML (D-041, volba 2a).

Jen tok textu: odstavce se styly (Nadpis 1, Nadpis 2, Odrážka), tabulky s mřížkou a obrázky v řádku textu. Žádná textová
pole ani pozice – vše jde ve Wordu upravovat. Nejisté čtení je zvýrazněné žlutě, čísla v tabulkách zarovnaná vpravo
a s nezlomitelnou mezerou v tisících. Text prochází conv_model.clean (žádné znaky, které Word odmítne)."""
from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape

from .conv_model import Doc, Para, Picture, Run, Table, clean, number

W_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
TEXT_W = 9638                    # šířka sazby v twipech (A4, okraje 2 cm)
EMU_PT = 12700
STYLES = {"h1": "Heading1", "h2": "Heading2", "li": "ListParagraph", "caption": "Caption"}
FONT = "Calibri"


def _t(s: str) -> str:
    return escape(clean(s), {'"': "&quot;"})


def _run(text: str, unsure: bool = False, bold: bool = False, cleaned: bool = False) -> str:
    pr = ("<w:b/>" if bold else "") + ('<w:highlight w:val="yellow"/>' if unsure else "")
    body = escape(text) if cleaned else _t(text)
    return f'<w:r>{"<w:rPr>" + pr + "</w:rPr>" if pr else ""}<w:t xml:space="preserve">{body}</w:t></w:r>'


def _para(p: Para) -> str:
    pr = ""
    if p.kind in STYLES:
        pr += f'<w:pStyle w:val="{STYLES[p.kind]}"/>'
    if p.align in ("center", "right"):
        pr += f'<w:jc w:val="{"center" if p.align == "center" else "right"}"/>'
    runs = "".join(_run(r.text, r.unsure, r.bold) for r in p.runs if r.text)
    return f'<w:p>{"<w:pPr>" + pr + "</w:pPr>" if pr else ""}{runs}</w:p>'


def _nbsp_numbers(s: str) -> str:
    """Mezera v tisících → nezlomitelná (číslo se v buňce nerozdělí na dva řádky)."""
    return re.sub(r"(?<=\d) (?=\d{3}\b)", " ", s)


def _widths(t: Table) -> list[int]:
    n = t.ncols
    longest = [max((min(40, len(r[j].text)) for r in t.rows if j < len(r)), default=1) + 2 for j in range(n)]
    total = sum(longest) or 1
    return [max(600, int(TEXT_W * x / total)) for x in longest]


def _table(t: Table) -> str:
    widths = _widths(t)
    head = all(number(c.text) is None for c in t.rows[0]) and len(t.rows) > 1
    out = ['<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/>'
           '<w:tblLayout w:type="fixed"/><w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="0" '
           'w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr><w:tblGrid>']
    out += [f'<w:gridCol w:w="{w}"/>' for w in widths]
    out.append("</w:tblGrid>")
    for i, row in enumerate(t.rows):
        out.append("<w:tr>" + ('<w:trPr><w:tblHeader/></w:trPr>' if i == 0 and head else ""))
        for j in range(t.ncols):
            c = row[j] if j < len(row) else None
            text = c.text if c else ""
            num = number(text) is not None
            shade = '<w:shd w:val="clear" w:color="auto" w:fill="FFF59D"/>' if c and c.unsure else ""
            jc = '<w:jc w:val="right"/>' if num else ""
            out.append(f'<w:tc><w:tcPr><w:tcW w:w="{widths[j]}" w:type="dxa"/>{shade}</w:tcPr>'
                       f'<w:p><w:pPr><w:spacing w:before="0" w:after="0"/>{jc}</w:pPr>'
                       f'{_run(_nbsp_numbers(clean(text)), False, bool(c and c.bold) or (i == 0 and head), True) if text else ""}</w:p></w:tc>')
        out.append("</w:tr>")
    out.append("</w:tbl>")
    return "".join(out)


def _picture(p: Picture, rid: str, n: int) -> str:
    w_pt, h_pt = p.width_pt, p.height_pt
    k = min(1.0, (TEXT_W / 20) / max(1.0, w_pt))
    cx, cy = int(w_pt * k * EMU_PT), int(h_pt * k * EMU_PT)
    alt = _t(p.alt)
    return (f'<w:p><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:docPr id="{n}" name="Obrázek {n}" descr="{alt}"/><wp:cNvGraphicFramePr/>'
            '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="obrazek{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            "</wp:inline></w:drawing></w:r></w:p>")


def to_bytes(doc: Doc) -> bytes:
    body, media = [], []
    for k, page in enumerate(doc.pages):
        if k:
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        for b in page.blocks:
            if isinstance(b, Para):
                if b.text.strip():
                    body.append(_para(b))
            elif isinstance(b, Table):
                body.append(_table(b))
                body.append("<w:p/>")                              # dvě tabulky za sebou by Word slil do jedné
            elif isinstance(b, Picture):
                media.append(b)
                body.append(_picture(b, f"rIdImg{len(media)}", len(media)))
                if b.alt:                                          # popisek pod obrázkem („razítko, přečteno: …“)
                    body.append(_para(Para([Run(b.alt)], "caption")))
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
                'w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>')
    document = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {W_NS}><w:body>{"".join(body)}</w:body></w:document>'
    rels = "".join(f'<Relationship Id="rIdImg{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                   f'Target="media/obrazek{i}.png"/>' for i in range(1, len(media) + 1))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", ROOT_RELS)
        z.writestr("docProps/core.xml", _core(doc.title))
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", STYLES_XML)
        z.writestr("word/settings.xml", SETTINGS_XML)
        z.writestr("word/_rels/document.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   '<Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>'
                   + rels + "</Relationships>")
        for i, p in enumerate(media, 1):
            z.writestr(f"word/media/obrazek{i}.png", p.png)
    return buf.getvalue()


def _core(title: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties '
            'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>' + _t(title) + "</dc:title>"
            "<dc:creator>PDF-boy (převod, neověřeno)</dc:creator></cp:coreProperties>")


CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
                 '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                 '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                 '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
                 '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
ROOT_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
             '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
             "</Relationships>")
SETTINGS_XML = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:defaultTabStop w:val="709"/><w:characterSpacingControl w:val="doNotCompress"/><w:themeFontLang w:val="cs-CZ"/></w:settings>')
STYLES_XML = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/><w:sz w:val="22"/>'
              '<w:lang w:val="cs-CZ"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/>'
              '</w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
              '<w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr>'
              '<w:rPr><w:b/><w:sz w:val="32"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
              '<w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="180" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr>'
              '<w:rPr><w:b/><w:sz w:val="26"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/>'
              '<w:qFormat/><w:pPr><w:ind w:left="709" w:hanging="357"/></w:pPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="caption"/><w:basedOn w:val="Normal"/><w:qFormat/>'
              '<w:rPr><w:i/><w:color w:val="555555"/><w:sz w:val="18"/></w:rPr></w:style>'
              '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/>'
              '<w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/>'
              '<w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>'
              '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:basedOn w:val="TableNormal"/>'
              '<w:tblPr><w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
              '<w:left w:val="single" w:sz="4" w:space="0" w:color="808080"/><w:bottom w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
              '<w:right w:val="single" w:sz="4" w:space="0" w:color="808080"/><w:insideH w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
              '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="808080"/></w:tblBorders></w:tblPr></w:style>'
              "</w:styles>")
