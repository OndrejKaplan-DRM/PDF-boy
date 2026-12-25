"""Otevření souboru, složky nebo odkazu programem, který na to má systém (Word, Průzkumník Windows, prohlížeč). Jediné místo."""
import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from ..core import outside

hook = None                        # testy: místo spuštění programu zavolat tohle (cesta nebo adresa)


def url(target: QUrl | str) -> bool:
    """Otevře adresu výchozím programem. PDF-boy sám nic nestahuje."""
    target = QUrl(target)
    if hook is not None:
        return bool(hook(os.path.normpath(target.toLocalFile()) if target.isLocalFile() else target.toString()))      # Qt píše cestu i ve Windows s „/“
    if os.environ.get("PDFBOY_NO_OPEN"):
        return False
    with outside.clean():
        return QDesktopServices.openUrl(target)


def path(target: str) -> bool:
    """Otevře soubor aplikací, kterou má systém pro jeho příponu, složku ve správci souborů."""
    return url(QUrl.fromLocalFile(os.path.abspath(target)))


def show(target: str) -> bool:
    """Ukáže soubor ve složce, ve které leží; složku otevře."""
    target = os.path.abspath(target)
    if os.path.isdir(target):
        return path(target)
    if os.name != "nt" or hook is not None or os.environ.get("PDFBOY_NO_OPEN"):
        return path(os.path.dirname(target))
    outside.start(select_command(target))
    return True


def select_command(target: str) -> str:
    """Příkaz, kterým Průzkumník Windows otevře složku s označeným souborem. Cesta je vždycky v uvozovkách: čárka ve jménu by jinak
    příkaz rozdělila a otevřely by se Dokumenty."""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    return f'"{os.path.join(root, "explorer.exe")}" /select,"{os.path.normpath(target)}"'
