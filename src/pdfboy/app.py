"""Start aplikace: argumenty, jedna instance, okno, zkouška sama sebe."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import sys
import time

T0 = time.perf_counter()


def _server_name() -> str:
    """Jméno roury jedné instance: jedno na uživatele. PDFBOY_INSTANCE ho odliší (testy, dvě oddělená okna)."""
    who = getpass.getuser() + os.environ.get("PDFBOY_INSTANCE", "")
    return "pdfboy-" + hashlib.sha1(who.encode("utf-8", "ignore")).hexdigest()[:12]


def _send_to_running(paths: list[str], merge: bool = False) -> bool:
    """Předá soubory už běžícímu oknu: seznam cest = otevřít, {"sloucit": [cesty]} = sloučit do nového dokumentu."""
    from PySide6.QtNetwork import QLocalSocket
    sock = QLocalSocket()
    sock.connectToServer(_server_name())
    if not sock.waitForConnected(250):
        return False
    sock.write(json.dumps({"sloucit": paths} if merge else paths).encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


def _listen(win):
    """Soubory z dalšího spuštění přijdou sem a otevřou se v okně, se kterým člověk pracoval naposled. Patří programu, ne oknu."""
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtNetwork import QLocalServer

    from .ui import windows
    QLocalServer.removeServer(_server_name())
    server, shared = QLocalServer(QCoreApplication.instance()), win.shared

    def incoming():
        conn, win = server.nextPendingConnection(), windows.front(shared)
        if conn is None or win is None:
            return
        conn.waitForReadyRead(500)
        try:
            msg = json.loads(bytes(conn.readAll()).decode("utf-8") or "[]")
        except ValueError:
            msg = []
        conn.close()
        merge = isinstance(msg, dict)
        paths = msg.get("sloucit") if merge else msg
        win.handle_message([p for p in paths if isinstance(p, str)] if isinstance(paths, list) else [], merge=merge)

    server.newConnection.connect(incoming)
    server.listen(_server_name())
    shared.server = server


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--cli":
        from . import cli
        return cli.main(argv[1:])
    ap = argparse.ArgumentParser(prog="PDFboy", description="PDF-boy – přenosná čtečka a nástroje pro PDF")
    ap.add_argument("files", nargs="*", help="soubory k otevření")
    ap.add_argument("--page", type=int, default=None, help="otevřít na straně N")
    ap.add_argument("--new", action="store_true", help="nové okno, i když už aplikace běží")
    ap.add_argument("--sloucit", action="store_true", help="soubory sloučit do nového dokumentu (pořadí podle argumentů); "
                                                           "ukládá se až v okně")
    ap.add_argument("--seradit", action="store_true", help="se --sloucit: soubory seřadit podle jména (1, 2, 10), ne podle argumentů")
    ap.add_argument("--selftest", metavar="SLOŽKA", help="zkouška sama sebe: výsledek a snímky do složky")
    ap.add_argument("--startup-probe", metavar="PDF", help="otevřít soubor, vykreslit první stranu a skončit (měření startu)")
    args = ap.parse_args(argv)

    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    from PySide6.QtWidgets import QApplication
    from . import APP_NAME
    from .config import Config

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    if args.selftest:
        os.environ["PDFBOY_CONFIG"] = os.path.join(os.path.abspath(args.selftest), "config")
    cfg = Config()
    from .core import vdoc
    vdoc.MEM_LIMIT = cfg.get("files.mem_limit_mb") * 1024 * 1024
    files = [os.path.abspath(f) for f in args.files]
    merge = bool(args.sloucit and files)
    if merge and args.seradit:                                     # „Odeslat do“: Průzkumník dává soubory v nahodilém pořadí
        from .core import safeio
        files.sort(key=safeio.natural_key)
    single = cfg.get("ui.single_instance") and not args.new and not args.selftest and not args.startup_probe
    if single and _send_to_running(files, merge):
        return 0

    tr = QTranslator(app)
    if tr.load(QLocale("cs_CZ"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tr)
    from .ui import alarm, style
    alarm.install()
    from .ui.mainwin import MainWindow
    from .ui.icon import app_icon
    style.apply(app, cfg)
    app.setWindowIcon(app_icon())
    win = MainWindow(cfg)
    win.t_boot = T0
    win.show()

    def started():                                                 # změřit start a pamatovat si posledních 20 (Nápověda → O aplikaci)
        ms = round((time.perf_counter() - T0) * 1000)
        cfg.state["starts"] = (cfg.state.get("starts", []) + [ms])[-20:]
        win.start_ms = ms
        from .ui import chrome
        chrome.show_times(win)
        win.statusBar().showMessage(f"Připraveno za {ms / 1000:.2f} s".replace(".", ","), 5000)
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0, started)
    if single:
        _listen(win)
    if args.selftest:
        from . import selftest
        return selftest.run(app, win, os.path.abspath(args.selftest))
    if args.startup_probe:
        win.open_path(os.path.abspath(args.startup_probe))
        t = time.perf_counter()
        while time.perf_counter() - t < 20 and (win.renderer.busy() or win.renderer.rendered == 0):
            app.processEvents()
        print(f"start: {(time.perf_counter() - T0) * 1000:.0f} ms od importu po první stranu")
        return 0
    if merge:
        win.handle_message(files, merge=True)
    elif files:
        for k, f in enumerate(files):
            win.open_path(f, (args.page - 1) if args.page and k == 0 else None)
    elif cfg.get("ui.restore_session"):
        win.restore_session()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
