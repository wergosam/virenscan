#!/usr/bin/env python3
"""Tab UPDATE: Virensignaturen, ClamAV-Daemon, Autostart, Installationsprüfung."""
import shutil
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QFrame, QScrollArea,
)

from ..i18n import tr
from ..theme import TEXT3, BG3, BORDER
from ..distro import check_tools, detect_distro, PACKAGES, TOOL_LABELS
from ..system_utils import _sudo, _signature_age_days, _check_clamd_running, _start_clamd
from ..workers import WorkerThread


class UpdateTabMixin:
    """Erwartet self.lbl_scanner, self.lbl_sig_age, self.lbl_daemon,
    self.lbl_install_summary, self._tool_rows, self.scanner_cmd."""

    # ── Tab UPDATE ───────────────────────────────────────────

    def _tab_update(self) -> QWidget:
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        w = QWidget(); scroll.setWidget(w)
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        cols = QHBoxLayout(); cols.setSpacing(10)
        left_col  = QVBoxLayout(); left_col.setSpacing(10)
        right_col = QVBoxLayout(); right_col.setSpacing(10)

        # ── VIRENSIGNATUREN ────────────────────────────────────
        grp = QGroupBox(tr("update.sig_group"))
        gl = QVBoxLayout(grp); gl.setContentsMargins(10,16,10,10)
        info = QLabel(tr("update.sig_info"))
        info.setStyleSheet("font-size:12px;"); info.setWordWrap(True); gl.addWidget(info)
        self.lbl_sig_age = QLabel(""); self.lbl_sig_age.setWordWrap(True)
        self.lbl_sig_age.setStyleSheet("font-size:12px;"); gl.addWidget(self.lbl_sig_age)
        ub = QPushButton(tr("update.btn_freshclam"))
        ub.setObjectName("update"); ub.clicked.connect(self._run_freshclam)
        gl.addWidget(ub); left_col.addWidget(grp)

        # ── CLAMAV DAEMON ──────────────────────────────────────
        grp_daemon = QGroupBox(tr("update.daemon_group"))
        gd = QVBoxLayout(grp_daemon); gd.setContentsMargins(10,16,10,10)
        self.lbl_daemon = QLabel(tr("update.daemon_checking"))
        self.lbl_daemon.setStyleSheet("font-size:12px;")
        gd.addWidget(self.lbl_daemon)
        dr = QHBoxLayout()
        check_btn = QPushButton(tr("update.btn_check_daemon"))
        check_btn.clicked.connect(self._check_clamd_status)
        start_btn = QPushButton(tr("update.btn_start_daemon"))
        start_btn.clicked.connect(self._start_clamd_ui)
        dr.addWidget(check_btn); dr.addWidget(start_btn); dr.addStretch()
        gd.addLayout(dr); right_col.addWidget(grp_daemon)

        # ── AUTOSTART ──────────────────────────────────────────
        grp3 = QGroupBox(tr("update.autostart_group"))
        g3 = QVBoxLayout(grp3); g3.setContentsMargins(10,16,10,10)
        ai = QLabel(tr("update.autostart_info"))
        ai.setStyleSheet("font-size:12px;"); ai.setWordWrap(True); g3.addWidget(ai)
        ab = QPushButton(tr("update.btn_autostart"))
        ab.clicked.connect(self._create_autostart); g3.addWidget(ab)
        right_col.addWidget(grp3)

        right_col.addStretch(); left_col.addStretch()
        cols.addLayout(left_col, stretch=1)
        cols.addLayout(right_col, stretch=1)
        lay.addLayout(cols)

        # ── INSTALLATION PRÜFEN (volle Breite) ─────────────────
        grp2 = QGroupBox(tr("update.install_group"))
        g2 = QVBoxLayout(grp2); g2.setContentsMargins(10,16,10,10); g2.setSpacing(6)

        hint = QLabel(tr("update.install_hint"))
        hint.setStyleSheet(f"font-size:11px; color:{TEXT3}; background:{BG3}; "
                           f"border-radius:5px; padding:6px 10px;")
        hint.setWordWrap(True); g2.addWidget(hint)

        self._tool_rows: dict[str, tuple] = {}
        status = check_tools()

        active_pm = detect_distro().get("pm")
        _native_pms    = {"apt", "pacman", "dnf", "zypper"}
        _universal_pms = {"flatpak", "snap"}
        _pm_keep = _universal_pms | ({active_pm} if active_pm else set())

        group_order  = ["clamav", "network", "pm", "system"]
        left_groups  = ["clamav", "network", "pm"]
        right_groups = ["system"]
        by_group: dict[str, list] = {g: [] for g in group_order}
        for key, info_dict in status.items():
            if info_dict["group"] == "pm":
                if key in _native_pms and key not in _pm_keep:
                    continue
            by_group.setdefault(info_dict["group"], []).append((key, info_dict))

        def _build_tool_column(group_names: list[str]) -> QVBoxLayout:
            col = QVBoxLayout(); col.setSpacing(4)

            hdr = QHBoxLayout(); hdr.setSpacing(0)
            for txt, w_px, align in [
                (tr("update.col_program"), 175, Qt.AlignmentFlag.AlignLeft),
                (tr("update.col_status"),   90, Qt.AlignmentFlag.AlignCenter),
                (tr("update.col_version"),  60, Qt.AlignmentFlag.AlignCenter),
            ]:
                lbl = QLabel(f"<b>{txt}</b>")
                lbl.setStyleSheet("font-size:10px; color:#666; padding:2px 4px;")
                lbl.setAlignment(align)
                lbl.setFixedWidth(w_px)
                hdr.addWidget(lbl)
            hdr.addStretch()
            col.addLayout(hdr)

            sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
            sep.setStyleSheet("color:#333;"); col.addWidget(sep)

            for grp_key in group_names:
                items = by_group.get(grp_key, [])
                if not items: continue

                gh = QLabel(f"  {tr(f'group.{grp_key}').upper()}")
                gh.setStyleSheet("font-size:10px; font-weight:bold; color:#555; "
                                 "background:#1e1e1e; padding:2px 6px;")
                col.addWidget(gh)

                for key, info_dict in items:
                    row = QHBoxLayout(); row.setSpacing(6); row.setContentsMargins(6,1,0,1)

                    nc = QVBoxLayout(); nc.setSpacing(0)
                    lbl_name = QLabel(info_dict["name"])
                    lbl_name.setStyleSheet("font-size:11px; font-weight:bold;")
                    lbl_name.setFixedWidth(170)
                    lbl_desc = QLabel(info_dict["desc"])
                    lbl_desc.setStyleSheet("font-size:9px; color:#666;")
                    lbl_desc.setFixedWidth(170)
                    nc.addWidget(lbl_name); nc.addWidget(lbl_desc)
                    row.addLayout(nc)

                    lbl_status = QLabel()
                    lbl_status.setFixedWidth(85)
                    lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    lbl_status.setStyleSheet("font-size:10px; border-radius:4px; padding:1px 4px;")
                    row.addWidget(lbl_status)

                    lbl_ver = QLabel("…")
                    lbl_ver.setFixedWidth(55)
                    lbl_ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    lbl_ver.setStyleSheet("font-size:10px; color:#888;")
                    row.addWidget(lbl_ver)

                    btn_repair = QPushButton(tr("update.btn_repair"))
                    btn_repair.setObjectName("update")
                    btn_repair.setFixedHeight(22)
                    btn_repair.setFixedWidth(105)
                    btn_repair.setVisible(False)
                    btn_repair.setToolTip(tr("update.repair_tooltip", name=info_dict['name']))
                    btn_repair.clicked.connect(lambda _, k=key: self._repair_tool(k))
                    row.addWidget(btn_repair)
                    row.addStretch()

                    self._tool_rows[key] = (lbl_status, None, lbl_ver, btn_repair)
                    col.addLayout(row)

            col.addStretch()
            return col

        tool_cols = QHBoxLayout(); tool_cols.setSpacing(12)
        tool_cols.addLayout(_build_tool_column(left_groups), stretch=1)

        vdiv = QFrame(); vdiv.setFrameShape(QFrame.Shape.VLine)
        vdiv.setStyleSheet(f"color:{BORDER};"); tool_cols.addWidget(vdiv)

        tool_cols.addLayout(_build_tool_column(right_groups), stretch=1)
        g2.addLayout(tool_cols)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("color:#333;"); g2.addWidget(sep2)

        self.lbl_install_summary = QLabel("")
        self.lbl_install_summary.setStyleSheet("font-size:12px;")
        self.lbl_install_summary.setWordWrap(True)
        g2.addWidget(self.lbl_install_summary)

        btn_row = QHBoxLayout()
        ref_btn = QPushButton(tr("update.btn_refresh_status"))
        ref_btn.clicked.connect(self._refresh_tool_status)
        btn_row.addWidget(ref_btn); btn_row.addStretch()
        g2.addLayout(btn_row)
        lay.addWidget(grp2)
        lay.addStretch()

        QTimer.singleShot(200, self._refresh_tool_status)
        QTimer.singleShot(500, self._check_clamd_status)
        return scroll

    def _refresh_tool_status(self):
        """Status aller Tools neu ermitteln – mit Version und Reparieren-Button."""
        status = check_tools()
        missing_required = 0
        missing_optional = 0

        for key, info_dict in status.items():
            if key not in self._tool_rows:
                continue
            lbl_status, lbl_path, lbl_ver, btn_repair = self._tool_rows[key]
            if info_dict["found"]:
                lbl_status.setText(tr("update.status_present"))
                lbl_status.setStyleSheet(
                    "font-size:10px; border-radius:4px; padding:1px 4px;"
                    "background:#1e3a1e; color:#4caf50;")
                if lbl_path is not None:
                    path_txt = info_dict["path"]
                    lbl_path.setText(path_txt)
                    lbl_path.setStyleSheet("font-size:10px; color:#555;")
                    lbl_path.setToolTip(path_txt)
                ver = info_dict.get("version", "")
                lbl_ver.setText(ver if ver else "—")
                btn_repair.setVisible(False)
            else:
                if info_dict["required"]:
                    lbl_status.setText(tr("update.status_missing"))
                    lbl_status.setStyleSheet(
                        "font-size:10px; border-radius:4px; padding:1px 4px;"
                        "background:#3a1e1e; color:#f44336;")
                    missing_required += 1
                    btn_repair.setVisible(True)
                else:
                    lbl_status.setText(tr("update.status_optional"))
                    lbl_status.setStyleSheet(
                        "font-size:10px; border-radius:4px; padding:1px 4px;"
                        "background:#2a2a1e; color:#ffc107;")
                    missing_optional += 1
                    btn_repair.setVisible(True)
                if lbl_path is not None:
                    lbl_path.setText(tr("update.path_not_found"))
                    lbl_path.setStyleSheet("font-size:10px; color:#444;")
                lbl_ver.setText("—")

        total = len(status)
        found = sum(1 for v in status.values() if v["found"])
        if missing_required == 0 and missing_optional == 0:
            self.lbl_install_summary.setText(tr("update.summary_all_ok", total=total))
            self.lbl_install_summary.setStyleSheet("font-size:12px; color:#4caf50;")
        elif missing_required == 0:
            self.lbl_install_summary.setText(tr(
                "update.summary_required_ok", found=found, total=total, optional=missing_optional))
            self.lbl_install_summary.setStyleSheet("font-size:12px; color:#ffc107;")
        else:
            self.lbl_install_summary.setText(tr(
                "update.summary_missing_required", missing=missing_required, found=found, total=total))
            self.lbl_install_summary.setStyleSheet("font-size:12px; color:#f44336;")

    # ── Status-Checks ────────────────────────────────────────

    def _check_clamav(self):
        if shutil.which("clamscan"):
            self.lbl_scanner.setText(tr("app.scanner_ok", name=self.scanner_cmd.upper()))
            self.lbl_scanner.setObjectName("status_ok")
        else:
            self.lbl_scanner.setText(tr("app.scanner_missing"))
            self.lbl_scanner.setObjectName("status_err")

    def _check_signature_age(self):
        days = _signature_age_days()
        warn = self.config.get("sig_warn_days", 3)
        if days is None:
            self.lbl_sig_age.setText(tr("update.sig_age_unknown"))
            self.lbl_sig_age.setStyleSheet("font-size:12px; color:#92400e;")
        elif days > warn:
            self.lbl_sig_age.setText(tr("update.sig_age_old", days=days))
            self.lbl_sig_age.setStyleSheet("font-size:12px; color:#b91c1c; font-weight:bold;")
        else:
            self.lbl_sig_age.setText(tr("update.sig_age_ok", days=days))
            self.lbl_sig_age.setStyleSheet("font-size:12px; color:#16a34a;")

    def _check_clamd_status(self):
        running = _check_clamd_running()
        if running:
            self.lbl_daemon.setText(tr("update.daemon_running"))
            self.lbl_daemon.setStyleSheet("font-size:12px; color:#16a34a;")
        else:
            self.lbl_daemon.setText(tr("update.daemon_not_running"))
            self.lbl_daemon.setStyleSheet("font-size:12px; color:#92400e;")
            if shutil.which("clamdscan"):
                self.scanner_cmd = "clamscan"

    def _start_clamd_ui(self):
        self.terminal.append_line(tr("update.daemon_starting"))
        ok = _start_clamd()
        if ok:
            self.terminal.append_line(tr("update.daemon_started"))
            self.scanner_cmd = "clamdscan"
            self._check_clamd_status()
        else:
            self.terminal.append_line(tr("update.daemon_start_failed"))

    def _create_autostart(self):
        d = Path.home() / ".config" / "autostart"
        d.mkdir(parents=True, exist_ok=True)
        df = d / "linux-virenscanner.desktop"
        content = (f"[Desktop Entry]\nType=Application\nName=Linux Virenscanner\n"
                   f"Exec={sys.executable} {Path(sys.argv[0]).resolve()}\n"
                   f"Icon=security-high\nComment=Linux Virenscanner mit ClamAV\n"
                   f"Categories=System;Security;\nStartupNotify=false\n"
                   f"X-GNOME-Autostart-enabled=true\n")
        try:
            df.write_text(content, encoding="utf-8")
            self.terminal.append_line(tr("update.autostart_created", path=df))
        except Exception as ex:
            self.terminal.append_line(tr("update.generic_error", error=ex))

    # ── Signaturen-Update & Reparatur ────────────────────────

    def _run_freshclam(self):
        if self.worker and self.worker.isRunning():
            self.terminal.append_line(tr("scan.err_already_running")); return
        self.terminal.append_line("")
        self.terminal.append_line("═" * 60)
        self.terminal.append_line(tr("update.freshclam_header"))
        self.terminal.append_line("═" * 60)
        fix = "chown -R clamav:clamav /var/lib/clamav 2>/dev/null; freshclam"
        cmd = [_sudo(), "sh", "-c", fix]
        self._worker_mode = "update"
        self._terminal_buffer.clear()
        self._scan_start = datetime.now()
        self.worker = WorkerThread(cmd)
        self.worker.output_line.connect(self._on_terminal_line)
        self.worker.finished_ok.connect(self._on_worker_done)
        self.worker.progress_pct.connect(self._on_scan_progress)
        self.worker.start()
        self.progress.setRange(0, 10000); self.progress.setValue(0)
        self.lbl_pct.setText(""); self._prog_widget.setVisible(True); self.btn_stop.setEnabled(True)
        self.lbl_state.setText(tr("scan.state_running")); self.lbl_state.setObjectName("status_warn")
        self._set_scan_buttons_enabled(False)

    def _repair_tool(self, key: str):
        """Installiert/repariert ein einzelnes Tool per Paket-Manager."""
        distro = detect_distro()
        if not distro["detected"] or not distro["pm"]:
            self.terminal.append_line(tr("update.distro_not_detected"))
            return
        pkg_map = PACKAGES.get(distro["pm"], {})
        pkg = pkg_map.get(key)
        if not pkg:
            tool_info = TOOL_LABELS.get(key, {"cmd": ""})
            self.terminal.append_line(tr("update.no_package_known", key=key, cmd=tool_info.get("cmd", "")))
            return
        cmd = [_sudo()] + distro["install_cmd"] + [pkg]
        self._run_command(cmd, tr("update.repair_label", pkg=pkg))

    def _install_tools(self):
        """Installiert alle fehlenden Tools auf einmal (Legacy-Weg)."""
        distro = detect_distro()
        if not distro["detected"] or not distro["pm"]:
            note = distro.get("note") or tr("update.distro_not_detected")
            self.terminal.append_line(note); return
        pkg_map = PACKAGES.get(distro["pm"], {})
        status  = check_tools()
        pkgs    = list({pkg_map[t] for t, info_dict in status.items()
                        if not info_dict["found"] and pkg_map.get(t)})
        if not pkgs:
            self.terminal.append_line(tr("update.all_tools_installed")); return
        cmd = [_sudo()] + distro["install_cmd"] + pkgs
        self._run_command(cmd, tr("update.install_label", pkgs=', '.join(pkgs)))
