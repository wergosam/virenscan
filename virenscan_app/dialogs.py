#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Eigenständige Dialoge: Ersteinrichtung (SetupDialog), USB-Laufwerksauswahl."""
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QTextCursor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QGroupBox, QTextEdit, QProgressBar, QDialog, QDialogButtonBox, QCheckBox,
    QPlainTextEdit, QApplication, QListWidget, QListWidgetItem,
)

from .i18n import tr
from . import theme as th
from .distro import (
    TOOL_LABELS, PACKAGES, check_tools, split_missing_packages, build_install_argv,
)
from .system_utils import _sudo
from .workers import WorkerThread


class SetupDialog(QWidget):
    setup_done = pyqtSignal()

    def __init__(self, distro: dict, tool_status: dict[str, dict]):
        super().__init__()
        self.distro      = distro
        self.tool_status = tool_status
        self.worker: WorkerThread | None = None
        self.setWindowTitle(tr("setup.window_title"))
        self.setMinimumSize(640, 520)
        self.resize(700, 580)
        self.setWindowFlags(Qt.WindowType.Window)
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)

        title = QLabel(tr("setup.title"))
        title.setStyleSheet(f"font-size:20px; font-weight:bold; color:{th.AMBER};")
        root.addWidget(title)

        note = self.distro.get("note", "")
        if note:
            nl = QLabel(f"ℹ  {note}")
            nl.setStyleSheet(f"background:{th.AMBER_BG}; color:{th.AMBER_TEXT}; border:1px solid {th.AMBER_BORDER}; "
                             "border-radius:6px; padding:8px 12px; font-size:12px;")
            nl.setWordWrap(True)
            root.addWidget(nl)

        df = QFrame(); df.setObjectName("card")
        dl = QHBoxLayout(df); dl.setContentsMargins(14,10,14,10)
        ic = QLabel("🐧"); ic.setFont(QFont("monospace",18)); ic.setFixedWidth(32)
        dl.addWidget(ic)
        dt = QVBoxLayout()
        dt.addWidget(QLabel(tr("setup.distro_detected", name=self.distro['name'])))
        pm_txt = (tr("setup.pm_detected", pm=self.distro['pm']) if self.distro['pm']
                  else tr("setup.pm_not_detected"))
        dt.addWidget(QLabel(pm_txt))
        dl.addLayout(dt)
        root.addWidget(df)

        grp = QGroupBox(tr("setup.tools_group"))
        gl  = QVBoxLayout(grp); gl.setContentsMargins(12,16,12,12); gl.setSpacing(6)
        self.check_rows: dict[str,dict] = {}
        missing_any = False

        for tool in TOOL_LABELS:
            label = tr(f"tool.{tool}.name")
            desc  = tr(f"tool.{tool}.desc")
            found = self.tool_status[tool]["found"]
            if not found: missing_any = True
            row = QHBoxLayout()
            si = QLabel("✓" if found else "✗")
            si.setFixedWidth(22)
            si.setStyleSheet(f"font-size:15px; font-weight:bold; color:{th.OK if found else th.DANGER};")
            col = QVBoxLayout(); col.setSpacing(1)
            col.addWidget(QLabel(f"<b>{label}</b>  <span style='color:{th.TEXT3}'>({tool})</span>"))
            dl2 = QLabel(desc); dl2.setStyleSheet(f"font-size:11px; color:{th.MUTED};")
            col.addWidget(dl2)
            row.addWidget(si); row.addLayout(col); row.addStretch()
            sl = QLabel(tr("setup.installed") if found else tr("setup.missing"))
            sl.setStyleSheet(f"font-size:11px; font-weight:bold; color:{th.OK if found else th.DANGER};")
            row.addWidget(sl)
            gl.addLayout(row)
            self.check_rows[tool] = {"state_lbl":sl,"status_icon":si}
        root.addWidget(grp)

        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(90)
        self.log.setStyleSheet(f"background:{th.LOG_BG}; color:{th.LOG_OK}; font-size:11px; "
                               "font-family:'Courier New',monospace; border-radius:6px; padding:8px;")
        self.log.setVisible(False); root.addWidget(self.log)

        self.prog = QProgressBar(); self.prog.setRange(0,0); self.prog.setFixedHeight(5)
        self.prog.setVisible(False); root.addWidget(self.prog)

        br = QHBoxLayout(); br.addStretch()
        self.btn_skip = QPushButton(tr("setup.btn_skip"))
        self.btn_skip.setStyleSheet(f"background:{th.SKIP_BG}; color:{th.SKIP_TEXT}; border:1px solid {th.SKIP_BORDER}; "
                                    "border-radius:6px; padding:9px 20px; font-size:12px; font-weight:bold;")
        self.btn_skip.clicked.connect(self._skip)

        self.btn_install = QPushButton(tr("setup.btn_install"))
        self.btn_install.setStyleSheet(f"background:{th.AMBER_BTN}; color:{th.ACCENT_TEXT}; border:none; "
                                       "border-radius:6px; padding:9px 20px; font-size:12px; font-weight:bold;")
        self.btn_install.clicked.connect(self._install)
        self.btn_install.setEnabled(missing_any and self.distro['pm'] is not None)

        self.btn_continue = QPushButton(tr("setup.btn_continue"))
        self.btn_continue.setStyleSheet(f"background:{th.OK_BTN}; color:{th.ACCENT_TEXT}; border:none; "
                                        "border-radius:6px; padding:9px 20px; font-size:12px; font-weight:bold;")
        self.btn_continue.clicked.connect(self._continue)
        self.btn_continue.setVisible(not missing_any)

        br.addWidget(self.btn_skip); br.addWidget(self.btn_install); br.addWidget(self.btn_continue)
        root.addLayout(br)

    def _log(self, line: str):
        self.log.setVisible(True)
        self.log.append(f'<span style="color:{th.LOG_LINE_OK}">{line}</span>')
        self.log.moveCursor(QTextCursor.MoveOperation.End)

    def _install(self):
        required, optional = split_missing_packages(self.distro["pm"], self.tool_status)
        if not required and not optional:
            self._log(tr("setup.all_installed")); return
        cmd = [_sudo()] + build_install_argv(self.distro, required, optional)
        self._log(tr("setup.running_cmd", cmd=' '.join(cmd)))
        self.btn_install.setEnabled(False); self.btn_skip.setEnabled(False)
        self.prog.setVisible(True)
        self.worker = WorkerThread(cmd)
        self.worker.output_line.connect(self._log)
        self.worker.finished_ok.connect(self._on_install_done)
        self.worker.start()

    def _on_install_done(self, rc: int):
        self.prog.setVisible(False); self.btn_skip.setEnabled(True)
        ns = check_tools(); all_ok = True
        for tool, row in self.check_rows.items():
            found = ns[tool]["found"]
            if not found: all_ok = False
            row["status_icon"].setText("✓" if found else "✗")
            row["status_icon"].setStyleSheet(f"font-size:15px; font-weight:bold; color:{th.OK if found else th.DANGER};")
            row["state_lbl"].setText(tr("setup.installed") if found else tr("setup.missing"))
            row["state_lbl"].setStyleSheet(f"font-size:11px; font-weight:bold; color:{th.OK if found else th.DANGER};")
        if rc == 0 and all_ok:
            self._log(tr("setup.install_done"))
            self.btn_install.setVisible(False); self.btn_continue.setVisible(True)
        else:
            self._log(tr("setup.install_partial"))
            self.btn_install.setEnabled(True); self.btn_continue.setVisible(True)

    def _skip(self):    self.setup_done.emit(); self.close()
    def _continue(self): self.setup_done.emit(); self.close()


class UsbSelectDialog(QDialog):
    """Dialog zur Auswahl eines oder mehrerer USB-Laufwerke."""

    def __init__(self, drives: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("usb.window_title"))
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self); lay.setSpacing(12); lay.setContentsMargins(16,16,16,16)

        lbl = QLabel(tr("usb.label"))
        lbl.setStyleSheet("font-size:13px; font-weight:bold;")
        lay.addWidget(lbl)

        self._checks: list[tuple[QCheckBox, str]] = []
        for drive in drives:
            name = Path(drive).name
            # Größe asynchron ermitteln wäre aufwändig – zeige nur den Namen+Pfad
            cb = QCheckBox(f"  {name}   ({drive})")
            cb.setChecked(True)
            cb.setStyleSheet("font-size:12px; padding: 4px 0;")
            lay.addWidget(cb)
            self._checks.append((cb, drive))

        # Alle / Keine
        sel_row = QHBoxLayout()
        all_btn  = QPushButton(tr("usb.btn_all"))
        none_btn = QPushButton(tr("usb.btn_none"))
        all_btn.setFixedWidth(80);  all_btn.clicked.connect(lambda: [c.setChecked(True)  for c,_ in self._checks])
        none_btn.setFixedWidth(80); none_btn.clicked.connect(lambda: [c.setChecked(False) for c,_ in self._checks])
        sel_row.addWidget(all_btn); sel_row.addWidget(none_btn); sel_row.addStretch()
        lay.addLayout(sel_row)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def selected(self) -> list[str]:
        return [drive for cb, drive in self._checks if cb.isChecked()]


class DiagnoseDialog(QDialog):
    """Zeigt den Diagnose-Bericht an; „Kopieren“ legt ihn in die Zwischenablage."""

    def __init__(self, report: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("diag.dialog_title"))
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        self.text = QPlainTextEdit(report)
        self.text.setReadOnly(True)
        self.text.setFont(QFont("monospace", 10))
        self.text.setToolTip(tr("tip.diag_text"))
        lay.addWidget(self.text, stretch=1)
        row = QHBoxLayout()
        self.lbl = QLabel("")
        copy_btn = QPushButton(tr("diag.btn_copy")); copy_btn.setObjectName("accent")
        copy_btn.clicked.connect(self._copy)
        copy_btn.setToolTip(tr("tip.diag_copy"))
        close_btn = QPushButton(tr("diag.btn_close")); close_btn.clicked.connect(self.accept)
        row.addWidget(self.lbl); row.addStretch(); row.addWidget(copy_btn); row.addWidget(close_btn)
        lay.addLayout(row)

    def _copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        self.lbl.setText(tr("diag.copied"))


class ScanSummaryDialog(QDialog):
    """Ergebnis eines Scans mit Funden: Anzahl, Dauer und Liste der erkannten Dateien."""
    open_quarantine = pyqtSignal()

    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("scan.dialog_title"))
        self.resize(640, 420)
        lay = QVBoxLayout(self)
        head = QLabel(tr("scan.dialog_headline", count=result.infected_count))
        head.setStyleSheet("font-size:15px; font-weight:bold;")
        lay.addWidget(head)
        dash = "—"
        stats = QLabel(tr("scan.dialog_stats",
                          scanned=result.scanned if result.scanned is not None else dash,
                          errors=result.errors if result.errors is not None else dash,
                          duration=result.duration_text))
        lay.addWidget(stats)
        self.listing = QListWidget()
        self.listing.setToolTip(tr("tip.scan_dialog_list"))
        for d in result.detections:
            where = d.moved_to or tr("scan.dialog_not_moved")
            item = QListWidgetItem(f"{d.path}\n    {d.signature}   →   {where}")
            item.setToolTip(f"{d.path}\n{d.signature}\n{where}")
            self.listing.addItem(item)
        lay.addWidget(self.listing, stretch=1)
        note = QLabel(tr("scan.dialog_where")); note.setWordWrap(True)
        lay.addWidget(note)
        row = QHBoxLayout(); row.addStretch()
        open_btn = QPushButton(tr("scan.dialog_open_quarantine")); open_btn.setObjectName("accent")
        open_btn.setToolTip(tr("tip.scan_dialog_open"))
        open_btn.clicked.connect(self._open_quarantine)
        close_btn = QPushButton(tr("scan.dialog_close")); close_btn.clicked.connect(self.accept)
        row.addWidget(open_btn); row.addWidget(close_btn)
        lay.addLayout(row)

    def _open_quarantine(self):
        self.open_quarantine.emit()
        self.accept()


class OnAccessPreviewDialog(QDialog):
    """Zeigt die Dateien, die der Echtzeitschutz mit Root-Rechten anlegt, und fragt nach."""

    def __init__(self, text: str, parent=None, confirm: bool = True):
        super().__init__(parent)
        self.setWindowTitle(tr("onaccess.preview_title"))
        self.resize(780, 560)
        lay = QVBoxLayout(self)
        info = QLabel(tr("onaccess.preview_info" if confirm else "onaccess.preview_info_readonly"))
        info.setWordWrap(True)
        lay.addWidget(info)
        box = QPlainTextEdit(text)
        box.setReadOnly(True)
        box.setFont(QFont("monospace", 10))
        box.setToolTip(tr("tip.onaccess_preview"))
        lay.addWidget(box, stretch=1)
        row = QHBoxLayout(); row.addStretch()
        if confirm:
            ok = QPushButton(tr("onaccess.preview_ok")); ok.setObjectName("accent")
            ok.clicked.connect(self.accept); ok.setToolTip(tr("tip.onaccess_preview_ok"))
            cancel = QPushButton(tr("onaccess.preview_cancel")); cancel.clicked.connect(self.reject)
            row.addWidget(ok); row.addWidget(cancel)
        else:
            close = QPushButton(tr("diag.btn_close")); close.clicked.connect(self.accept)
            row.addWidget(close)
        lay.addLayout(row)
