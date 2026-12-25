"""Nastavení, klávesové zkratky a „O aplikaci“."""
from __future__ import annotations

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTableWidget, QTableWidgetItem, QVBoxLayout

from .. import APP_NAME, __version__, paths
from ..config import SCHEMA
from . import dialogs
from .ops_view import set_colors


# ---------- nastavení a nápověda ----------
def settings(win):
    labels = {"width": "na šířku", "page": "celá strana", "none": "neměnit", "single": "jedna strana", "facing": "dvě vedle sebe",
              "normal": "běžné", "sepia": "sépie", "dark": "tmavé", "modern": "moderní", "classic": "klasický (XP)",
              "system": "systémový", "fusion": "Fusion", "fixa": "fixa", "rovné": "rovné",
              "auto": "automaticky", "ocrboy": "jen OCR-boy", "vlastni": "jen vestavěné OCR",
              "zeptat": "zeptat se", "sloucit": "sloučit do jednoho dokumentu", "zvlast": "otevřít každý zvlášť"}
    fields = []
    for key, (default, label, rule) in SCHEMA.items():
        cur = win.cfg.get(key)
        if isinstance(default, bool):
            fields.append({"key": key, "label": "", "kind": "bool", "text": label, "default": cur})
        elif isinstance(default, int):
            fields.append({"key": key, "label": label, "kind": "int", "default": cur, "min": rule[0], "max": rule[1]})
        elif isinstance(rule, list):
            fields.append({"key": key, "label": label, "kind": "choice", "default": cur, "choices": [(r, labels.get(r, r)) for r in rule]})
        else:
            fields.append({"key": key, "label": label, "kind": "str", "default": cur})
    from . import sendto_ui
    fields.append({"key": "_sendto", "kind": "button", "label": "Průzkumník", "text": "Zástupci v „Odeslat do“…",
                   "tip": "Přidá nebo odebere PDF-boy v nabídce Průzkumníka „Odeslat do“ (sloučit, otevřít)",
                   "run": lambda dlg: sendto_ui.manage(win, dlg)})
    ans = dialogs.ask(win, "Nastavení", fields, f"Ukládá se do: {win.cfg.folder}\nVzhled a velikost písma se projeví po novém spuštění.")
    if ans is None:
        return
    for k, v in ans.items():
        if k in SCHEMA:                                            # tlačítka a poznámky formuláře hodnotu nemají
            win.cfg.set(k, v, save=False)
    win.cfg.save()
    from ..core import vdoc
    vdoc.MEM_LIMIT = win.cfg.get("files.mem_limit_mb") * 1024 * 1024
    colors, bars = win.cfg.get("view.colors"), [win.cfg.get(k) for k in ("ui.toolbar", "ui.fkeys", "ui.sidebar")]
    for w in win.shared.windows:
        w.renderer.cache_bytes = win.cfg.get("view.cache_mb") * 1024 * 1024
        set_colors(w, colors)
        for bar, on in zip((w.toolbar, w.fkeys, w.dock), bars):
            bar.setVisible(on)


def edit_keys(win):
    dlg = QDialog(win)
    dlg.setWindowTitle("Klávesové zkratky")
    dlg.resize(620, 640)
    table = QTableWidget(len(win.cmd.actions), 2)
    table.setHorizontalHeaderLabels(["Příkaz", "Zkratky (víc odděl čárkou a mezerou)"])
    ids = list(win.cmd.actions)
    for r, cid in enumerate(ids):
        name = QTableWidgetItem((win.cmd.groups.get(cid) or "") + ": " + win.cmd[cid].text().replace("&", ""))
        name.setFlags(Qt.ItemFlag.ItemIsEnabled)
        table.setItem(r, 0, name)
        table.setItem(r, 1, QTableWidgetItem(", ".join(s.toString() for s in win.cmd[cid].shortcuts())))
    table.resizeColumnToContents(0)
    table.horizontalHeader().setStretchLastSection(True)
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.RestoreDefaults)
    box.accepted.connect(dlg.accept)
    box.rejected.connect(dlg.reject)
    box.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
        lambda: [table.item(r, 1).setText(", ".join(win.cmd.defaults[cid])) for r, cid in enumerate(ids)])
    lay = QVBoxLayout(dlg)
    lay.addWidget(table)
    lay.addWidget(box)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return
    over = {}
    for r, cid in enumerate(ids):
        ks = [k.strip() for k in table.item(r, 1).text().split(", ") if k.strip()]
        if ks != win.cmd.defaults[cid]:
            over[cid] = ks
    win.cfg.state["keys"] = over
    win.cfg.save_state()
    for w in win.shared.windows:
        w.cmd.apply_keys(over)


def keys_text(win) -> str:
    lines, last = [], None
    for cid, act in win.cmd.actions.items():
        keys = win.cmd.keys_of(cid)
        if not keys:
            continue
        group = win.cmd.groups.get(cid, "")
        if group != last:
            lines.append(f"\n{group}")
            last = group
        lines.append(f"  {keys:<28} {act.text().replace('&', '')}")
    lines.append("\nV dokumentu\n  šipky, PgUp/PgDn, mezerník    rolování; Home/End první/poslední strana\n"
                 "  Ctrl+kolečko                  zoom v místě kurzoru\n  tažení po textu               výběr textu; tažení mimo text posouvá\n"
                 "  Ctrl+tažení                   výřez oblasti do schránky jako obrázek\n  dvojklik                      výběr slova")
    lines.append("\nV organizéru (F4)\n  tažení miniatur               přesun stran;  Del smaže;  R otočí\n"
                 "  přetažení souboru z Průzkumníka   vloží PDF nebo obrázek na místo puštění")
    return "\n".join(lines).strip()


def show_keys(win):
    dlg = dialogs.InfoDialog(win, "Klávesové zkratky", [("Zkratky", [])])
    dlg.tree.setHeaderLabels(["Zkratka", "Příkaz"])
    sections, cur = [], None
    for cid, act in win.cmd.actions.items():
        keys = win.cmd.keys_of(cid)
        if keys:
            group = win.cmd.groups.get(cid, "")
            if cur is None or cur[0] != group:
                cur = (group, [])
                sections.append(cur)
            cur[1].append((keys, act.text().replace("&", "")))
    sections.append(("Myš a ostatní", [("Ctrl+kolečko", "zoom v místě kurzoru"), ("tažení po textu", "výběr textu"),
                                       ("tažení mimo text", "posun stránky"), ("Ctrl+tažení", "výřez oblasti do schránky jako obrázek"),
                                       ("dvojklik", "výběr slova"), ("tažení miniatur", "přesun stran v organizéru"),
                                       ("Del v organizéru", "smazat vybrané strany")]))
    dlg.fill(sections)
    dlg.exec()


def _starts(win) -> str:
    """Jak dlouho trvaly poslední starty (od spuštění programu po zobrazené okno)."""
    s = sorted(win.cfg.state.get("starts", []))
    if not s:
        return ""
    return (f"Start: naposledy {win.cfg.state['starts'][-1]} ms, medián z {len(s)} posledních {s[len(s) // 2]} ms, "
            f"nejdelší {s[-1]} ms (cíl do 2000 ms).\n")


def about(win):
    """O aplikaci: jméno a verze nahoře tučně, pak oddíly s popisky; bez systémového gongu (Ondřej 2026-12-10)."""
    from html import escape

    from PySide6 import __version__ as qt_ver

    from .icon import app_icon

    def row(label: str, value: str) -> str:
        return (f"<tr><td style='padding:2px 10px 2px 0; color:#555; white-space:nowrap'>{label}</td>"
                f"<td style='white-space:nowrap'>{escape(value)}</td></tr>")
    starts = _starts(win).strip()
    html = (f"<p style='margin:0'><span style='font-size:15pt; font-weight:bold'>{APP_NAME} {__version__}</span><br>"
            "<span style='white-space:nowrap'><b>Přenosná čtečka a nástroje pro PDF.</b> Jen pro vlastní použití.</span></p>"
            "<table style='margin-top:10px'>"
            + row("Nastavení", win.cfg.folder) + row("Složka aplikace", paths.app_dir())
            + (row("Start", starts.removeprefix("Start: ")) if starts else "")
            + row("Knihovny", f"PyMuPDF {pymupdf.__version__} (MuPDF {pymupdf.mupdf_version}, AGPL-3.0)")
            + row("", f"Qt for Python {qt_ver} (LGPL-3.0)")
            + row("Zdrojový kód", "github.com/OndrejKaplan-DRM/PDF-boy (AGPL-3.0)") + "</table>"
            "<p style='margin-top:10px'>Aplikace nepoužívá síť: nic neodesílá, nic nestahuje.</p>")
    dialogs.info(win, "O aplikaci", html, rich=True, pixmap=app_icon().pixmap(48, 48))
