"""Tlačítko „Odeslat do“ (rozhodnutí 3a): přidá nebo odebere zástupce PDF-boy v nabídce Průzkumníka. Nic se nestane bez
výslovného potvrzení; okno řekne, které soubory kde vzniknou, a stejným tlačítkem je zase odebere."""
from __future__ import annotations

from . import dialogs

TITLE = "Zástupci v „Odeslat do“"


def _sendto():
    from ..core import sendto     # až při použití
    return sendto


def describe(st: dict) -> tuple[str, str]:
    """Text okna a nápis tlačítka podle stavu („“ = není co nabídnout)."""
    names = "\n".join(f"   • {i['jmeno']}" for i in st["polozky"]) or "\n".join(f"   • {e[0]}" for e in _sendto().ENTRIES)
    how = "V Průzkumníku: pravé tlačítko na vybraných souborech → Odeslat do."
    if st["stav"] == "nejde":
        return ("„Odeslat do“ je nabídka Průzkumníka Windows; na tomto systému není.", "")
    if st["stav"] == "nejsou":
        return (f"PDF-boy může přidat do nabídky „Odeslat do“ dva zástupce:\n{names}\n\n{how}\n\n"
                f"Vzniknou dva malé soubory ve složce:\n{st['slozka']}\nNic se neinstaluje a nic se nezapisuje do registru; "
                f"stejným tlačítkem je zase odeberete.", "Přidat")
    if st["stav"] == "jsou":
        return (f"V nabídce „Odeslat do“ jsou zástupci:\n{names}\n\n{how}\n\nSložka: {st['slozka']}", "Odebrat")
    return (f"V nabídce „Odeslat do“ jsou zástupci PDF-boy, ale nevedou na tento program (složka PDF-boy se přesunula, "
            f"nebo je to jiná kopie):\n{names}\n\nSložka: {st['slozka']}", "Opravit")


def manage(win, parent=None) -> str:
    """Okno se stavem a jednou akcí. Vrací, co se stalo: „pridano“, „odebrano“, „opraveno“ nebo „“."""
    sendto = _sendto()
    st = sendto.state()
    text, button = describe(st)
    if not button:
        dialogs.info(parent or win, TITLE, text)
        return ""
    if not dialogs.confirm(parent or win, TITLE, text, yes=button, no="Zavřít"):
        return ""
    try:
        if button == "Odebrat":
            n = sendto.remove()
            win.statusBar().showMessage(f"Z nabídky „Odeslat do“ odebráno zástupců: {n}.", 8000)
            return "odebrano"
        made = sendto.install()
    except sendto.SendToError as e:
        dialogs.error(parent or win, TITLE, f"{e}\n\nRučně: Win+R → shell:sendto → pravé tlačítko → Nový → Zástupce → "
                                           f"vybrat PDFboy.exe.")
        return ""
    win.statusBar().showMessage(f"V nabídce „Odeslat do“ je teď PDF-boy ({len(made)} zástupci). "
                                f"Pravé tlačítko na souborech → Odeslat do.", 10000)
    return "opraveno" if button == "Opravit" else "pridano"
