"""Ověření elektronických podpisů v PDF (jen čtení – aplikace nepodepisuje).

Ověřuje se: 1) otisk podepsané části souboru, 2) matematická platnost podpisu vloženým certifikátem,
3) zda podpis kryje celý soubor (nebo byly po podpisu přidány změny). Důvěryhodnost vydavatele
certifikátu (řetěz k autoritě, odvolání) se NEOVĚŘUJE – to bez sítě a úložiště autorit nejde."""
from __future__ import annotations

import hashlib
import re

import pymupdf

from .docinfo import pdf_date

SUPPORTED = ("/adbe.pkcs7.detached", "/ETSI.CAdES.detached")


def _key(doc, xref: int, name: str) -> str:
    try:
        typ, val = doc.xref_get_key(xref, name)
        return "" if typ == "null" else val
    except Exception:
        return ""


def find(doc: pymupdf.Document, limit_pages: int = 5000) -> list[dict]:
    """Podpisová pole dokumentu se základními údaji ze slovníku podpisu."""
    out = []
    try:
        if doc.get_sigflags() <= 0:
            return out
    except Exception:
        return out
    for i in range(min(doc.page_count, limit_pages)):
        try:
            widgets = list(doc[i].widgets(types=[pymupdf.PDF_WIDGET_TYPE_SIGNATURE]))
        except Exception:
            continue
        for w in widgets:
            item = {"field": w.field_name or "", "page": i, "signed": bool(w.is_signed)}
            v = _key(doc, w.xref, "V")
            m = re.match(r"(\d+) 0 R", v)
            if item["signed"] and m:
                vx = int(m.group(1))
                br = [int(n) for n in re.findall(r"\d+", _key(doc, vx, "ByteRange"))]
                item.update(vxref=vx, byterange=br, subfilter=_key(doc, vx, "SubFilter"), name=_key(doc, vx, "Name"),
                            reason=_key(doc, vx, "Reason"), location=_key(doc, vx, "Location"), date=pdf_date(_key(doc, vx, "M")))
            out.append(item)
    return out


def _name(n: dict) -> str:
    parts = [n.get(k) for k in ("common_name", "organization_name", "country_name")]
    return ", ".join(str(p) for p in parts if p)


def _check_signature(si, cert, digest_name: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, padding
    signed = si["signed_attrs"]
    if signed.native is None:
        return False
    blob = b"\x31" + signed.dump()[1:]                       # podepisuje se SET OF, ne [0] IMPLICIT
    algo = si["signature_algorithm"]
    kind = algo.signature_algo
    try:
        hname = algo.hash_algo
    except Exception:
        hname = digest_name
    h = {"sha1": hashes.SHA1, "sha224": hashes.SHA224, "sha256": hashes.SHA256, "sha384": hashes.SHA384,
         "sha512": hashes.SHA512}.get(hname or digest_name, hashes.SHA256)()
    pub = serialization.load_der_public_key(cert.public_key.dump())
    sig = si["signature"].native
    try:
        if kind == "rsassa_pkcs1v15":
            pub.verify(sig, blob, padding.PKCS1v15(), h)
        elif kind == "rsassa_pss":
            salt = algo["parameters"]["salt_length"].native
            pub.verify(sig, blob, padding.PSS(mgf=padding.MGF1(h), salt_length=salt), h)
        elif kind == "ecdsa":
            pub.verify(sig, blob, ec.ECDSA(h))
        else:
            return False
    except InvalidSignature:
        return False
    return True


def verify(doc: pymupdf.Document, data: bytes) -> list[dict]:
    """Ověří všechny podpisy. data = bajty souboru tak, jak leží na disku.
    Každý výsledek má klíč „verdict“: ok | changed_after | broken | unsupported | unsigned | error."""
    from asn1crypto import cms
    results = []
    for item in find(doc):
        r = dict(item)
        results.append(r)
        if not item["signed"]:
            r.update(verdict="unsigned", text="Pole je prázdné (nepodepsáno).")
            continue
        br = item.get("byterange") or []
        if len(br) != 4 or item.get("subfilter") not in SUPPORTED:
            r.update(verdict="unsupported", text=f"Typ podpisu {item.get('subfilter') or '?'} neumím ověřit.")
            continue
        try:
            a, b, c, d = br
            raw = data[a + b:c].strip()
            der = bytes.fromhex(raw.strip(b"<>").decode("ascii"))
            ci = cms.ContentInfo.load(der)
            sd = ci["content"]
            si = sd["signer_infos"][0]
            digest_name = si["digest_algorithm"]["algorithm"].native
            digest = hashlib.new(digest_name, data[a:a + b] + data[c:c + d]).digest()
            attrs = {at["type"].native: at["values"] for at in si["signed_attrs"]}
            intact = attrs["message_digest"][0].native == digest
            sid = si["sid"].chosen
            cert = None
            for cc in sd["certificates"]:
                cand = cc.chosen
                if si["sid"].name == "issuer_and_serial_number" and cand.serial_number == sid["serial_number"].native \
                        and cand.issuer == sid["issuer"]:
                    cert = cand
            cert = cert or sd["certificates"][0].chosen
            valid = _check_signature(si, cert, digest_name)
            whole = (c + d) == len(data)
            when = attrs["signing_time"][0].native.isoformat(sep=" ", timespec="seconds") if "signing_time" in attrs else item.get("date", "")
            tv = cert["tbs_certificate"]["validity"]
            r.update(signer=_name(cert.subject.native), issuer=_name(cert.issuer.native), when=when, intact=intact,
                     signature_valid=valid, covers_whole=whole, digest=digest_name,
                     self_signed=cert.self_signed in ("yes", "maybe"),
                     cert_from=str(tv["not_before"].native)[:19], cert_to=str(tv["not_after"].native)[:19],
                     signed_bytes=c + d, file_bytes=len(data))
            if not (intact and valid):
                r.update(verdict="broken", text="NEPLATNÝ: podepsaná část dokumentu byla změněna, nebo podpis neodpovídá certifikátu.")
            elif not whole:
                r.update(verdict="changed_after", text="Podpis platí pro podepsanou verzi, ale po podpisu byly do souboru přidány další změny "
                                                       f"(podepsáno {c + d:,} z {len(data):,} bajtů).".replace(",", " "))
            else:
                r.update(verdict="ok", text="Podpis je matematicky platný a dokument se po podpisu nezměnil.")
        except Exception as e:
            r.update(verdict="error", text=f"Podpis se nepodařilo přečíst: {e}")
    return results


def report(results: list[dict]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Výsledky jako oddíly pro info okno."""
    if not results:
        return [("Podpisy", [("—", "Dokument neobsahuje žádné podpisové pole.")])]
    mark = {"ok": "✔ PLATNÝ", "changed_after": "⚠ ZMĚNY PO PODPISU", "broken": "✘ NEPLATNÝ", "unsupported": "? NEOVĚŘENO",
            "unsigned": "— nepodepsáno", "error": "? CHYBA"}
    sections = []
    for r in results:
        rows = [("Výsledek", r.get("text", "")), ("Strana", str(r["page"] + 1))]
        if r.get("signer"):
            rows += [("Podepsal", r["signer"]), ("Kdy", r.get("when") or "neuvedeno (čas pochází z počítače podepisujícího)"),
                     ("Certifikát vydal", r["issuer"] + (" (podepsaný sám sebou)" if r.get("self_signed") else "")),
                     ("Platnost certifikátu", f"{r['cert_from']} – {r['cert_to']}"),
                     ("Důvod / místo", " / ".join(x.strip("()") for x in (r.get("reason", ""), r.get("location", "")) if x) or "—"),
                     ("Otisk", r.get("digest", ""))]
        sections.append((f"{mark.get(r['verdict'], '?')} · {r['field'] or 'podpis'}", rows))
    sections.append(("Co se neověřuje", [("Důvěryhodnost vydavatele", "Neověřuji řetěz k certifikační autoritě ani odvolání certifikátu "
                                         "(aplikace nepoužívá síť). Pro úřední jistotu ověř podpis v nástroji s přístupem k seznamu autorit.")]))
    return sections
