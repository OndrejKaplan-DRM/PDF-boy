# Sestavení přenosné složky: pyinstaller build/pdfboy.spec --noconfirm
# Výsledek: dist/PDFboy/PDFboy.exe (okno) + PDFboy-cli.exe (příkazová řádka), nic se neinstaluje.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "build", "pdfboy.ico")
EXCLUDES = ["tkinter", "numpy", "PIL", "pandas", "scipy", "matplotlib", "lxml", "fontTools", "IPython", "pytest",
            "setuptools", "pkg_resources", "cryptography", "psutil", "yaml", "networkx", "onnxruntime", "pymupdf4llm", "unittest", "pydoc", "doctest", "lib2to3", "test", "sqlite3",
            "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtSql", "PySide6.QtTest",
            "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtDBus", "PySide6.QtDesigner", "PySide6.QtHelp",
            "PySide6.QtUiTools", "PySide6.QtXml", "PySide6.QtConcurrent"]

a = Analysis([os.path.join(ROOT, "spustit.py")], pathex=[os.path.join(ROOT, "src")], binaries=[],
             datas=[(os.path.join(ROOT, "LICENSE"), "."), (os.path.join(ROOT, "build", "CTI-ME.txt"), ".")],
             hiddenimports=["pdfboy.cli", "pdfboy.selftest"], excludes=EXCLUDES, noarchive=False)
pyz = PYZ(a.pure)
kw = dict(exclude_binaries=True, bootloader_ignore_signals=False, strip=False, upx=False,
          icon=ICON if os.path.isfile(ICON) else None)
gui = EXE(pyz, a.scripts, [], name="PDFboy", console=False, **kw)
cli = EXE(pyz, a.scripts, [], name="PDFboy-cli", console=True, **kw)
COLLECT(gui, cli, a.binaries, a.datas, strip=False, upx=False, name="PDFboy")
