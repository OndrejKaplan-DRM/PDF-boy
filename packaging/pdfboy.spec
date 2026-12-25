# Sestavení přenosné složky: python build.py   (volá PyInstaller s tímto souborem)
# Výsledek: dist/PDFboy/PDFboy.exe (okno) + PDFboy-cli.exe (příkazová řádka), nic se neinstaluje.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "packaging", "pdfboy.ico")
EXCLUDES = ["tkinter", "pandas", "docx", "openpyxl", "scipy", "matplotlib", "lxml", "fontTools", "IPython", "pytest",
            "setuptools", "pkg_resources", "psutil", "ssl", "_ssl", "pyhanko", "pypdf", "requests", "urllib3", "yaml", "networkx", "onnxruntime", "pymupdf4llm", "unittest", "pydoc", "doctest", "lib2to3", "test", "sqlite3",
            "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtSql", "PySide6.QtTest",
            "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtDBus", "PySide6.QtDesigner", "PySide6.QtHelp",
            "PySide6.QtUiTools", "PySide6.QtXml", "PySide6.QtConcurrent"]

# OCR z Windows (volitelný druhý motor): balíčky winrt se přibalí, jen když jsou nainstalované.
try:
    import winrt.windows.media.ocr  # noqa: F401
    WINRT = ["winrt.windows.media.ocr", "winrt.windows.globalization", "winrt.windows.graphics.imaging",
             "winrt.windows.storage.streams", "winrt.windows.foundation", "winrt.windows.foundation.collections"]
except Exception:
    WINRT = []

# OpenCV a numpy (nejméně 110 z 258 MB sestavení 0.7.0) potřebuje jen vestavěné OCR pro fotky (D-040). Od 0.8.0 čte OCR-boy;
# sestavení bez nich: PDFBOY_BEZ_OPENCV=1 python build.py (vestavěné OCR pak fotku čte jako sken, core/ocr.has_cv).
NO_CV = bool(os.environ.get("PDFBOY_BEZ_OPENCV"))
if NO_CV:
    EXCLUDES += ["cv2", "numpy"]
SUITE = ["pdfboy.core.ocr_common", "pdfboy.core.ocrboy", "pdfboy.core.ocrboy_geo", "pdfboy.core.ocrboy_page",
         "pdfboy.core.ocrboy_out", "pdfboy.core.suite", "pdfboy.core.sendto", "pdfboy.ui.suite_ui", "pdfboy.ui.sendto_ui"]

a = Analysis([os.path.join(ROOT, "spustit.py")], pathex=[os.path.join(ROOT, "src")], binaries=[],
             datas=[(os.path.join(ROOT, "LICENSE"), "."), (os.path.join(ROOT, "packaging", "CTI-ME.txt"), ".")],
             hiddenimports=["pdfboy.cli", "pdfboy.selftest", "pdfboy.core.ocr", "pdfboy.core.ocr_out", "pdfboy.core.ocr_win", "pdfboy.core.ocr_photo",
                            "pdfboy.core.convert", "pdfboy.core.conv_layout", "pdfboy.core.conv_docx", "pdfboy.core.conv_xlsx", "pdfboy.core.conv_model"]
             + ([] if NO_CV else ["cv2", "numpy"]) + SUITE + WINRT, excludes=EXCLUDES, noarchive=False)
# Co aplikace nepotřebuje: softwarové OpenGL, překladač shaderů a hlavně TLS (aplikace nesmí na síť).
DROP = ("opengl32sw.dll", "d3dcompiler_47.dll", "libcrypto-3-x64.dll", "libssl-3-x64.dll", "qopensslbackend",
        "qschannelbackend", "qcertonlybackend", "Qt6Pdf", "Qt6Quick", "Qt6Qml", "Qt6VirtualKeyboard",
        "opencv_videoio_ffmpeg")                                   # OpenCV: video nepotřebujeme (−20 MB)
a.binaries = [b for b in a.binaries if not any(d.lower() in os.path.basename(b[0]).lower() for d in DROP)]
a.datas = [d for d in a.datas if "translations" not in d[0].replace("\\", "/") or
           os.path.basename(d[0]).startswith(("qtbase_cs", "qtbase_en", "qt_cs", "qt_en"))]
pyz = PYZ(a.pure)
kw = dict(exclude_binaries=True, bootloader_ignore_signals=False, strip=False, upx=False,
          icon=ICON if os.path.isfile(ICON) else None)
gui = EXE(pyz, a.scripts, [], name="PDFboy", console=False, **kw)
cli = EXE(pyz, a.scripts, [], name="PDFboy-cli", console=True, **kw)
COLLECT(gui, cli, a.binaries, a.datas, strip=False, upx=False, name="PDFboy")
