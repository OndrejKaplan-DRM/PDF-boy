"""Spuštění cizího programu (Word, PicsViewer, OCR-boy, Průzkumník Windows). Jediné místo, hlídá to `tests/test_guards.py`.

Hotové exe si při startu nastaví věci, které se dědí: složku, kde Windows hledají knihovny (SetDllDirectoryW), a proměnné prostředí
(PATH, QT_PLUGIN_PATH, _PYI_…) na vlastní Qt a Python. Jiný program na Qt by si vzal naše doplňky a neotevřel okno, další by naše
knihovny načetl a držel a složka PDF-boye by nešla vyměnit za novější. Cizí program proto dostane prostředí bez nich, a bez hesla
otevřeného dokumentu, které si předávají jen naše vlastní procesy."""
import contextlib
import os
import subprocess
import sys

SECRET = "PDFBOY_HESLO"


def _root() -> str:
    """Složka s vlastními knihovnami hotového exe; při běhu ze zdrojáků ''."""
    base = getattr(sys, "_MEIPASS", "") if getattr(sys, "frozen", False) else ""
    return os.path.normcase(os.path.abspath(base)) if base else ""


def environment() -> dict[str, str]:
    """Proměnné prostředí bez hesla a bez všeho, co ukazuje do složky s vlastními knihovnami."""
    env, root = {k: v for k, v in os.environ.items() if k != SECRET}, _root()
    if not root:
        return env
    for key, value in list(env.items()):
        if key.upper().startswith("_PYI_"):
            del env[key]
        elif root in os.path.normcase(value):
            keep = [p for p in value.split(os.pathsep) if not (os.path.normcase(p) + os.sep).startswith(root + os.sep)]
            env[key] = os.pathsep.join(keep)
            if not keep:
                del env[key]
    return env


@contextlib.contextmanager
def clean():
    """Uvnitř platí prostředí pro cizí program, i pro volání Windows, která si ho berou sama (otevření souboru ve Wordu). Držet jen na
    okamžik spuštění: podle složky knihoven hledá i PDF-boy ty svoje."""
    own, env = dict(os.environ), environment()
    folder = _library_folder(None) if os.name == "nt" and _root() else ""
    try:
        _switch(env)
        yield
    finally:
        _switch(own)
        if folder:
            _library_folder(folder)


def _switch(env: dict[str, str]) -> None:
    for key in [k for k in os.environ if k not in env]:
        del os.environ[key]
    for key, value in env.items():
        if os.environ.get(key) != value:
            os.environ[key] = value


def _library_folder(new: str | None) -> str:
    """Nastaví složku, kde Windows hledají knihovny (None = žádná navíc), a vrátí tu předchozí."""
    import ctypes
    api = ctypes.windll.kernel32
    old = ctypes.create_unicode_buffer(32768)
    api.GetDllDirectoryW(len(old), old)
    api.SetDllDirectoryW(new)
    return old.value


def start(argv: list[str] | str, extra: dict[str, str] | None = None, **kw) -> subprocess.Popen:
    """Spustí cizí program; `extra` jsou proměnné prostředí navíc."""
    with clean():
        return subprocess.Popen(argv, env=dict(os.environ, **(extra or {})), **kw)


def run(argv: list[str] | str, timeout: float, extra: dict[str, str] | None = None, **kw) -> subprocess.CompletedProcess:
    """Spustí cizí program, počká a vrátí jeho výstup. Čeká se už s vlastními knihovnami; po vypršení času program ukončí."""
    with start(argv, extra, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw) as p:
        try:
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            raise
    return subprocess.CompletedProcess(argv, p.returncode, out, err)


def quiet() -> dict:
    """Ve Windows bez okna konzole (okno PDF-boye žádnou nemá, konzolový program by si otevřel vlastní)."""
    return {"creationflags": 0x08000000} if os.name == "nt" else {}
