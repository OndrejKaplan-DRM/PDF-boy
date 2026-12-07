"""Konzervativní vzhled ve stylu Windows XP / Total Commanderu."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

FACE = "#ECE9D8"          # šedobéžová plocha oken z Windows XP
SHEET = """
QToolBar { border: 0; spacing: 2px; padding: 1px; }
QToolBar QToolButton { padding: 2px 5px; }
QStatusBar::item { border: 1px solid #ACA899; border-top-color: #8E8B7C; border-left-color: #8E8B7C; }
QStatusBar QLabel { padding: 0 5px; }
QTabBar::tab { padding: 3px 9px; }
QTabBar#docs::tab { padding: 4px 10px; margin-top: 3px; border: 1px solid #ACA899; border-bottom: 0; background: #D6D2C2; color: #555555; }
QTabBar#docs::tab:hover:!selected { background: #E4E1D3; color: #000000; }
QTabBar#docs::tab:selected { margin-top: 0; padding-bottom: 6px; background: #FFFFFF; color: #000000; font-weight: bold; border-top: 3px solid #316AC5; }
QTreeView, QTableView, QListWidget { background: #FFFFFF; alternate-background-color: #F4F3EC; }
QListView#pages { background: #B8B5A8; }
QListView#pages::item { color: #000000; }
QListView#pages::item:selected { background: #316AC5; color: #FFFFFF; }
QToolTip { background: #FFFFE1; color: #000000; border: 1px solid #000000; }
QPushButton#fkey { padding: 3px 4px; text-align: left; }
QLineEdit#palette { font-size: 11pt; padding: 4px; }
"""


def apply(app: QApplication, cfg) -> None:
    mode = cfg.get("ui.style")
    if mode == "classic":
        st = QStyleFactory.create("Windows")
        if st:
            app.setStyle(st)
        pal = QPalette()
        face, dark, light = QColor(FACE), QColor("#ACA899"), QColor("#FFFFFF")
        for role, col in ((QPalette.ColorRole.Window, face), (QPalette.ColorRole.Button, face),
                          (QPalette.ColorRole.Base, light), (QPalette.ColorRole.AlternateBase, QColor("#F4F3EC")),
                          (QPalette.ColorRole.WindowText, QColor("#000000")), (QPalette.ColorRole.Text, QColor("#000000")),
                          (QPalette.ColorRole.ButtonText, QColor("#000000")), (QPalette.ColorRole.Highlight, QColor("#316AC5")),
                          (QPalette.ColorRole.HighlightedText, light), (QPalette.ColorRole.Light, light),
                          (QPalette.ColorRole.Midlight, QColor("#F5F4EA")), (QPalette.ColorRole.Mid, dark),
                          (QPalette.ColorRole.Dark, dark), (QPalette.ColorRole.Shadow, QColor("#716F64")),
                          (QPalette.ColorRole.ToolTipBase, QColor("#FFFFE1")), (QPalette.ColorRole.ToolTipText, QColor("#000000"))):
            pal.setColor(role, col)
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, dark)
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, dark)
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, dark)
        app.setPalette(pal)
        app.setStyleSheet(SHEET)
        if "Tahoma" in QFontDatabase.families():
            app.setFont(QFont("Tahoma", cfg.get("ui.font_pt") or 8))
    elif mode == "fusion":
        st = QStyleFactory.create("Fusion")
        if st:
            app.setStyle(st)
    if cfg.get("ui.font_pt") and not (mode == "classic" and "Tahoma" in QFontDatabase.families()):
        f = app.font()
        f.setPointSize(cfg.get("ui.font_pt"))
        app.setFont(f)
