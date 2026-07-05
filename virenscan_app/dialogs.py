#!/usr/bin/env python3
"""Eigenständige Dialoge: Ersteinrichtung (SetupDialog), USB-Laufwerksauswahl."""
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QTextCursor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QGroupBox, QTextEdit, QProgressBar, QDialog, QDialogButtonBox, QCheckBox,
)

from .i18n import tr
from .distro import TOOL_LABELS, PACKAGES, check_tools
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
        title.setStyleSheet("font-size:20px; font-weight:bold; color:#b45309;")
        root.addWidget(title)

        note = self.distro.get("note", "")
        if note:
            nl = QLabel(f"ℹ  {note}")
            nl.setStyleSheet("background:#fef3c7; color:#92400e; border:1px solid #fcd34d; "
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
            si.setStyleSheet(f"font-size:15px; font-weight:bold; color:{'#16a34a' if found else '#b91c1c'};")
            col = QVBoxLayout(); col.setSpacing(1)
            col.addWidget(QLabel(f"<b>{label}</b>  <span style='color:#595754'>({tool})</span>"))
            dl2 = QLabel(desc); dl2.setStyleSheet("font-size:11px; color:#8a8a85;")
            col.addWidget(dl2)
            row.addWidget(si); row.addLayout(col); row.addStretch()
            sl = QLabel(tr("setup.installed") if found else tr("setup.missing"))
            sl.setStyleSheet(f"font-size:11px; font-weight:bold; color:{'#16a34a' if found else '#b91c1c'};")
            row.addWidget(sl)
            gl.addLayout(row)
            self.check_rows[tool] = {"state_lbl":sl,"status_icon":si}
        root.addWidget(grp)

        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(90)
        self.log.setStyleSheet("background:#fff; color:#166534; font-size:11px; "
                               "font-family:'Courier New',monospace; border-radius:6px; padding:8px;")
        self.log.setVisible(False); root.addWidget(self.log)

        self.prog = QProgressBar(); self.prog.setRange(0,0); self.prog.setFixedHeight(5)
        self.prog.setVisible(False); root.addWidget(self.prog)

        br = QHBoxLayout(); br.addStretch()
        self.btn_skip = QPushButton(tr("setup.btn_skip"))
        self.btn_skip.setStyleSheet("background:#eceae4; color:#595754; border:1px solid #c0bdb5; "
                                    "border-radius:6px; padding:9px 20px; font-size:12px; font-weight:bold;")
        self.btn_skip.clicked.connect(self._skip)

        self.btn_install = QPushButton(tr("setup.btn_install"))
        self.btn_install.setStyleSheet("background:#b45309; color:#fff; border:none; "
                                       "border-radius:6px; padding:9px 20px; font-size:12px; font-weight:bold;")
        self.btn_install.clicked.connect(self._install)
        self.btn_install.setEnabled(missing_any and self.distro['pm'] is not None)

        self.btn_continue = QPushButton(tr("setup.btn_continue"))
        self.btn_continue.setStyleSheet("background:#16a34a; color:#fff; border:none; "
                                        "border-radius:6px; padding:9px 20px; font-size:12px; font-weight:bold;")
        self.btn_continue.clicked.connect(self._continue)
        self.btn_continue.setVisible(not missing_any)

        br.addWidget(self.btn_skip); br.addWidget(self.btn_install); br.addWidget(self.btn_continue)
        root.addLayout(br)

    def _log(self, line: str):
        self.log.setVisible(True)
        self.log.append(f'<span style="color:#4ade80">{line}</span>')
        self.log.moveCursor(QTextCursor.MoveOperation.End)

    def _install(self):
        pm = self.distro["pm"]; base = self.distro["install_cmd"]
        pkg_map = PACKAGES.get(pm, {})
        pkgs: list[str] = []; seen: set[str] = set()
        for tool, info in self.tool_status.items():
            found = info["found"]
            if not found:
                pkg = pkg_map.get(tool)
                if pkg and pkg not in seen:
                    pkgs.append(pkg); seen.add(pkg)
        if not pkgs:
            self._log(tr("setup.all_installed")); return
        cmd = [_sudo()] + base + pkgs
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
            row["status_icon"].setStyleSheet(f"font-size:15px; font-weight:bold; color:{'#16a34a' if found else '#b91c1c'};")
            row["state_lbl"].setText(tr("setup.installed") if found else tr("setup.missing"))
            row["state_lbl"].setStyleSheet(f"font-size:11px; font-weight:bold; color:{'#16a34a' if found else '#b91c1c'};")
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
