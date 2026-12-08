"""Test cyklu (úklid): opakované otevření a zavření dokumentu nesmí nechávat objekty ani paměť."""
import gc
import json
import os

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from pdfboy.config import Config
from pdfboy.ui import dialogs
from pdfboy.ui.doctab import DocTab
from pdfboy.ui.mainwin import MainWindow
from pdfboy.ui.pagegrid import PageModel


def _count():
    gc.collect()
    objs = gc.get_objects()
    return sum(isinstance(o, DocTab) for o in objs), sum(isinstance(o, PageModel) for o in objs), len(objs)


def test_open_close_cycle(pdfs, tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("PDFBOY_CONFIG", str(tmp_path / "cfg"))
    dialogs.confirm_hook = lambda title, text: True
    base_tabs, base_models, _ = _count()                 # co v procesu zbylo po dřívějších testech okna (počítá se celý proces)
    win = MainWindow(Config())
    win.show()

    def cycle(n):
        for _ in range(n):
            tab = win.open_path(pdfs["text"])
            win.cmd.run("view.organizer")
            for _ in range(40):
                app.processEvents()
            tab.vdoc.rotate([0], 90)
            tab.refresh()
            win.close_tab(force=True)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)     # běžící smyčka to dělá sama
            for _ in range(5):
                app.processEvents()

    cycle(5)                                             # zahřátí (mezipaměti, líné importy)
    tabs0, models0, objs0 = _count()
    try:
        import resource                                 # jen Unix; na Windows se paměť neměří
        rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:
        rss0 = 0
    cycle(25)
    tabs1, models1, objs1 = _count()
    growth = (objs1 - objs0) * 100 / objs0
    # 25 cyklů nesmí nic přidat; po zahřátí smí být nejvýš to, co tu bylo před testem (záložky zavřených oken dřívějších testů)
    assert tabs1 == tabs0 <= base_tabs and models1 == models0 <= base_models, (base_tabs, tabs0, tabs1, base_models, models0, models1)
    assert win.renderer._bytes == 0 and not win.renderer._tiles and not win.renderer._dls
    assert not win.watcher.files()
    assert growth < 2.0, f"počet objektů vzrostl o {growth:.2f} %"
    out = os.environ.get("PDFBOY_CYCLE_OUT")
    if out:
        json.dump({"cycle_growth_pct": round(max(0.0, growth), 3), "objects": [objs0, objs1], "rss_kb": rss0}, open(out, "w"))
    win.close()
    dialogs.confirm_hook = None
