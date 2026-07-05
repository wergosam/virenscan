#!/usr/bin/env python3
"""Tab SCAN: Scan-Ziel-Auswahl, Scan-Kommando-Bau und der komplette Scan-Motor
(Worker-Start/-Stop, Fortschritt, Zusammenfassung), da diese Logik eng mit
den Scan-Aktionen dieses Tabs verzahnt ist."""
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QLineEdit, QFileDialog, QSizePolicy, QMessageBox, QDialog,
)

from ..i18n import tr
from ..theme import TEXT2
from ..icons import folder_icon_base64, apply_browse_icon
from ..system_utils import (
    _sudo, _needs_sudo, _notify, _validate_path, _check_symlink,
    _io_nice_prefix, _static_exclude_flags, _last_scan_mtime,
)
from ..system_utils import _parse_scan_summary
from ..workers import WorkerThread, ParallelScanWorker
from ..dialogs import UsbSelectDialog


class ScanTabMixin:
    """Erwartet vom MainWindow bereitgestellte Attribute:
    self.terminal, self.progress, self.lbl_pct, self._prog_widget,
    self.btn_stop, self.lbl_state, self.infected_dir, self.scanner_cmd,
    self.config, self._scan_buttons, self._tmpfiles, self._terminal_buffer,
    self._scan_start. Sowie self._whitelist_flags() (WhitelistTabMixin) und
    self._refresh_infected_list()/self._refresh_history() (andere Mixins).
    """

    # ── Tab SCAN ─────────────────────────────────────────────

    def _tab_scan(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        grp = QGroupBox(tr("scan.target_group"))
        grp.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        gl = QHBoxLayout(grp); gl.setSpacing(8); gl.setContentsMargins(10,18,10,12)

        left_col  = QVBoxLayout(); left_col.setSpacing(6)
        right_col = QVBoxLayout(); right_col.setSpacing(6)

        scan_items = [
            (tr("scan.btn_quick"),               self._scan_downloads),
            (tr("scan.btn_downloads_desktop"),   self._scan_downloads_desktop),
            (tr("scan.btn_documents"),           self._scan_documents),
            (tr("scan.btn_incremental"),         self._scan_incremental),
            (tr("scan.btn_home"),                self._scan_home),
            (tr("scan.btn_recent"),              self._scan_recent),
            (tr("scan.btn_executables"),         self._scan_executables),
            (tr("scan.btn_single_file"),         self._scan_single_file),
            (tr("scan.btn_usb"),                 self._scan_usb),
        ]
        for i, (label, slot) in enumerate(scan_items):
            btn = QPushButton(label)
            btn.setFixedHeight(38)
            btn.setStyleSheet("text-align: left; padding-left: 14px;")
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(slot)
            (left_col if i < 5 else right_col).addWidget(btn)
            self._scan_buttons.append(btn)

        right_col.addStretch()
        left_col.addStretch()

        gl.addLayout(left_col, stretch=1)
        gl.addLayout(right_col, stretch=1)
        lay.addWidget(grp)

        grp2 = QGroupBox(tr("scan.custom_group"))
        g2_lay = QVBoxLayout(grp2); g2_lay.setContentsMargins(10,14,10,10); g2_lay.setSpacing(6)

        # Ordner-Icon als Base64-PNG für inline HTML-Einbettung
        _icon_b64 = folder_icon_base64("#4a6fa5", 18)
        hint = QLabel(tr(
            "scan.custom_hint",
            icon=f"<img src='data:image/png;base64,{_icon_b64}' style='vertical-align:top;'>",
        ))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{TEXT2}; font-size:12px;")
        g2_lay.addWidget(hint)

        path_row = QHBoxLayout()
        self.custom_path = QLineEdit(); self.custom_path.setPlaceholderText(tr("scan.custom_placeholder"))
        self.custom_path.setText(str(Path.home()))
        self.custom_path.returnPressed.connect(self._scan_custom)
        bb = QPushButton(); bb.setObjectName("browse"); bb.setFixedSize(44, 44); bb.clicked.connect(self._browse_path)
        apply_browse_icon(bb, icon_size=35)
        sb = QPushButton(tr("scan.btn_scan")); sb.setObjectName("accent"); sb.setFixedWidth(110)
        sb.clicked.connect(self._scan_custom)
        path_row.addWidget(self.custom_path); path_row.addWidget(bb); path_row.addWidget(sb)
        g2_lay.addLayout(path_row)
        self._scan_buttons.append(sb)
        lay.addWidget(grp2)
        return w

    def _browse_path(self):
        dialog = QFileDialog(self, tr("dialog.pick_folder"), str(Path.home()))
        dialog.setFileMode(QFileDialog.FileMode.Directory)
        dialog.setOption(QFileDialog.Option.ShowDirsOnly, True)
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.setViewMode(QFileDialog.ViewMode.Detail)
        if dialog.exec():
            selected = dialog.selectedFiles()
            if selected:
                self.custom_path.setText(selected[0])

    def _set_scan_buttons_enabled(self, enabled: bool):
        for btn in self._scan_buttons:
            btn.setEnabled(enabled)

    # ── Validierung ────────────────────────────────────────────

    def _validate_scan_path(self, raw: str) -> Path | None:
        """Pfad-Injection-Schutz + Symlink-Check."""
        p = _validate_path(raw, allow_outside_home=False)
        if p is None:
            self.terminal.append_line(tr("scan.err_invalid_path", path=raw))
            return None
        if _check_symlink(str(p)):
            reply = QMessageBox.question(
                self, tr("scan.symlink_title"),
                tr("scan.symlink_body", path=p),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return None
        return p

    def _validate_infected_dir(self) -> bool:
        """Prüft ob infected_dir ein Symlink ist."""
        if _check_symlink(self.infected_dir):
            self.terminal.append_line(tr("scan.err_symlink_infected_dir", path=self.infected_dir))
            return False
        return True

    # ── Worker-Steuerung ─────────────────────────────────────────

    @staticmethod
    def _count_files(paths: list[str]) -> int:
        total = 0
        for p in paths:
            pp = Path(p)
            if pp.is_file():
                total += 1
            elif pp.is_dir():
                try: total += sum(1 for _ in pp.rglob("*") if _.is_file())
                except Exception: pass
        return total

    def _run_command(self, cmd: list[str], label: str = "", mode: str = "scan",
                     scan_paths: list[str] | None = None):
        if self.worker and self.worker.isRunning():
            self.terminal.append_line(tr("scan.err_already_running")); return
        self.worker = None   # sicherstellen dass alter Worker nicht mehr referenziert wird

        if not self._validate_infected_dir():
            return

        # infected_dir wird ohne sudo als normaler User angelegt
        try:
            Path(self.infected_dir).mkdir(parents=True, exist_ok=True)
        except Exception as ex:
            self.terminal.append_line(tr("scan.err_infected_dir_create", error=ex))
        self.terminal.append_line("")
        self.terminal.append_line("═" * 60)
        self.terminal.append_line(f"  {label or ' '.join(cmd[:3])}")
        self.terminal.append_line("═" * 60)

        total = 0
        if mode == "scan" and scan_paths:
            self.terminal.append_line(tr("scan.counting_files"))
            total = self._count_files(scan_paths)
            self.terminal.append_line(tr("scan.files_found_scan_starts", count=total))
            self.terminal.append_line("")

        self._worker_mode = mode
        self._terminal_buffer.clear()
        self._scan_start = datetime.now()

        self.worker = WorkerThread(cmd, total_files=total)
        self.worker.output_line.connect(self._on_terminal_line)
        self.worker.finished_ok.connect(self._on_worker_done)
        self.worker.progress_pct.connect(self._on_scan_progress)
        self.worker.start()
        self.progress.setRange(0, 10000 if total > 0 else 0)
        self.progress.setValue(0); self.lbl_pct.setText(""); self._prog_widget.setVisible(True)
        self.btn_stop.setEnabled(True)
        self.lbl_state.setText(tr("scan.state_running")); self.lbl_state.setObjectName("status_warn")
        self._set_scan_buttons_enabled(False)

    def _run_parallel(self, subtasks: list[dict], label: str,
                      scan_paths: list[str] | None = None):
        """Startet mehrere clamscan-Prozesse parallel via ParallelScanWorker."""
        if self.worker and self.worker.isRunning():
            self.terminal.append_line(tr("scan.err_already_running")); return
        if not self._validate_infected_dir():
            return
        try:
            Path(self.infected_dir).mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        self.terminal.append_line("")
        self.terminal.append_line("═" * 60)
        self.terminal.append_line(f"  {tr('scan.parallel_processes_suffix', label=label, count=len(subtasks))}")
        self.terminal.append_line("═" * 60)

        total = 0
        if scan_paths:
            self.terminal.append_line(tr("scan.counting_files"))
            total = self._count_files(scan_paths)
            self.terminal.append_line(tr("scan.files_found_parallel_starts", count=total))
            self.terminal.append_line("")

        self._worker_mode = "scan"
        self._terminal_buffer.clear()
        self._scan_start = datetime.now()

        self.worker = ParallelScanWorker(subtasks, total_files=total)
        self.worker.output_line.connect(self._on_terminal_line)
        self.worker.finished_ok.connect(self._on_worker_done)
        self.worker.progress_pct.connect(self._on_scan_progress)
        self.worker.start()

        self.progress.setRange(0, 10000 if total > 0 else 0)
        self.progress.setValue(0); self._prog_widget.setVisible(True); self.lbl_pct.setText("")
        self.btn_stop.setEnabled(True)
        self.lbl_state.setText(tr("scan.state_running")); self.lbl_state.setObjectName("status_warn")
        self._set_scan_buttons_enabled(False)

    def _on_terminal_line(self, line: str):
        self._terminal_buffer.append(line)
        self.terminal.append_line(line)

    def _on_worker_done(self, returncode: int):
        self._prog_widget.setVisible(False); self.progress.setRange(0, 10000)
        self.progress.setValue(0); self.lbl_pct.setText(""); self.btn_stop.setEnabled(False)
        self._set_scan_buttons_enabled(True)
        self.worker = None   # Freigeben für den nächsten Scan

        # Scanzeit
        elapsed_str = ""
        if self._scan_start:
            elapsed = datetime.now() - self._scan_start
            m, s = divmod(elapsed.seconds, 60)
            elapsed_str = f"{m}m {s}s"

        mode = getattr(self, "_worker_mode", "scan")
        if mode == "update":
            if returncode == 0:
                self.terminal.append_line("")
                self.terminal.append_line(tr("update.sig_updated"))
                self.lbl_state.setText(tr("update.state_current")); self.lbl_state.setObjectName("status_ok")
                self._check_signature_age()
                if self.config.get("notify_on_done", True):
                    _notify(tr("update.notify_update_title"), tr("update.notify_update_body"), "security-high")
            else:
                self.terminal.append_line(tr("scan.state_finished_code", code=returncode))
                self.lbl_state.setText(tr("scan.state_error")); self.lbl_state.setObjectName("status_err")
        else:
            # Zusammenfassung parsen
            full_text = "\n".join(self._terminal_buffer)
            summary   = _parse_scan_summary(full_text)

            self.terminal.append_line("")
            self.terminal.append_line("─" * 60)
            self.terminal.append_line(tr("scan.summary_header"))
            self.terminal.append_line("─" * 60)
            if summary["scanned"]  is not None: self.terminal.append_line(tr("scan.summary_scanned", count=summary['scanned']))
            if summary["infected"] is not None: self.terminal.append_line(tr("scan.summary_infected", count=summary['infected']))
            if summary["errors"]   is not None: self.terminal.append_line(tr("scan.summary_errors", count=summary['errors']))
            if elapsed_str:                     self.terminal.append_line(tr("scan.summary_duration", duration=elapsed_str))
            self.terminal.append_line("─" * 60)

            if returncode == 0:
                self.terminal.append_line(tr("scan.clean_done"))
                self.lbl_state.setText(tr("scan.state_clean")); self.lbl_state.setObjectName("status_ok")
                if self.config.get("notify_on_done", True):
                    _notify(tr("scan.notify_done_title"), tr("scan.notify_done_body", duration=elapsed_str), "security-high")
            elif returncode == 1:
                cnt = summary["infected"] or "?"
                self.terminal.append_line(tr("scan.infected_found", count=cnt))
                self.lbl_state.setText(tr("scan.state_infected")); self.lbl_state.setObjectName("status_err")
                if self.config.get("notify_on_done", True):
                    _notify(tr("scan.notify_infected_title"), tr("scan.notify_infected_body", count=cnt), "dialog-warning")
                # Quarantäne-Tab aktualisieren
                QTimer.singleShot(500, self._refresh_infected_list)
            else:
                self.terminal.append_line(tr("scan.state_finished_code", code=returncode))
                self.lbl_state.setText(tr("scan.state_done")); self.lbl_state.setObjectName("status_warn")

            # History aktualisieren
            QTimer.singleShot(1000, self._refresh_history)

    def _stop_worker(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
            self.worker = None          # Freigeben – sonst blockiert isRunning() den Neustart
            self.terminal.append_line(tr("scan.aborted"))
            self.lbl_state.setText(tr("scan.state_stopped")); self.lbl_state.setObjectName("status_warn")
            self._prog_widget.setVisible(False)
            self.lbl_pct.setText(""); self.btn_stop.setEnabled(False)
            self._set_scan_buttons_enabled(True)

    def _on_scan_progress(self, pct: float):
        # ProgressBar intern 0–10000 für 2 Dezimalstellen Genauigkeit
        self.progress.setValue(int(round(pct * 100)))
        self.lbl_pct.setText(f"{pct:6.2f} %")

    # ── Scan-Kommando bauen ──────────────────────────────────

    def _build_scan_cmd(self, paths: list[str] | None = None,
                        extra_flags: list[str] | None = None,
                        incremental: bool = False) -> list[str]:
        """
        Baut den Scan-Befehl mit allen Optimierungen:
        - ionice/nice: niedrigste I/O- und CPU-Priorität
        - clamdscan --multiscan wenn Daemon läuft (für Systemscans)
        - clamscan für Home-Scans (Daemon hat keinen Home-Zugriff)
        - statische --exclude-dir Flags (node_modules, .git, venv, …)
        - optional: --files-newer für inkrementellen Scan
        """
        logfile = Path.home() / ".local/share" / f"virenscan_{datetime.now():%Y%m%d_%H%M}.log"
        logfile.parent.mkdir(parents=True, exist_ok=True)

        try:
            Path(self.infected_dir).mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        use_sudo = _needs_sudo(paths or [])
        io_prefix = _io_nice_prefix()
        sudo_prefix = [_sudo()] if use_sudo else []
        prefix = io_prefix + sudo_prefix

        if use_sudo and self.scanner_cmd == "clamdscan":
            # Daemon-Modus: multiscan nutzt interne Parallelität
            cmd = prefix + ["clamdscan", "--multiscan",
                            f"--move={self.infected_dir}", f"--log={logfile}"]
        else:
            cmd = prefix + ["clamscan", "-r",
                            f"--move={self.infected_dir}", f"--log={logfile}"]

        # Statische Ausschlüsse + Whitelist
        cmd += _static_exclude_flags()
        cmd += self._whitelist_flags()

        if extra_flags: cmd += extra_flags
        if paths:       cmd += paths
        return cmd

    def _scan_path(self, path: str, label: str = ""):
        """Pfad-Validierung vor dem Scan."""
        validated = self._validate_scan_path(path)
        if validated is None: return
        cmd = self._build_scan_cmd(paths=[str(validated)])
        self._run_command(cmd, label or f"Scan: {validated}", scan_paths=[str(validated)])

    # ── Scan-Aktionen ────────────────────────────────────────

    def _scan_downloads(self):
        self._scan_path(str(Path.home()/"Downloads"), tr("scan.label_downloads"))

    def _scan_downloads_desktop(self):
        paths = [str(Path.home()/"Downloads")]
        desk  = Path.home()/"Desktop"
        if desk.exists(): paths.append(str(desk))
        for p in paths:
            validated = self._validate_scan_path(p)
            if validated is None: return
        if not self._validate_infected_dir(): return
        cmd = self._build_scan_cmd(paths=paths)
        self._run_command(cmd, tr("scan.label_downloads_desktop"), scan_paths=paths)

    def _scan_documents(self):
        # Ordnername ist ein realer Dateisystempfad (nicht UI-Sprache) –
        # daher werden beide gängigen Namen geprüft, unabhängig von der Sprache.
        for name in ("Dokumente", "Documents"):
            d = Path.home()/name
            if d.exists():
                self._scan_path(str(d), tr("scan.label_documents", name=name)); return
        self.terminal.append_line(tr("scan.err_documents_missing"))

    def _scan_home(self):
        """Vollscan Home – Unterordner werden parallel auf CPU-Kerne verteilt."""
        home = Path.home()
        home_str = str(home)

        # Unterordner ermitteln (erste Ebene, keine versteckten, keine Cache/Trash)
        skip = {".cache", ".local/share/Trash", ".Trash", ".var"}
        subdirs = sorted([
            d for d in home.iterdir()
            if d.is_dir() and not d.name.startswith(".")
               and d.name not in skip
        ], key=lambda p: p.name)

        # Falls keine Unterordner: einfacher Scan
        if not subdirs:
            cmd = self._build_scan_cmd(paths=[home_str])
            self._run_command(cmd, tr("scan.label_home"), scan_paths=[home_str])
            return

        # Unterordner auf CPU-Kerne aufteilen (max. 4 parallele Prozesse)
        logfile_base = home / ".local/share"
        logfile_base.mkdir(parents=True, exist_ok=True)

        static_excl = _static_exclude_flags()
        whitelist   = self._whitelist_flags()
        io_prefix   = _io_nice_prefix()
        infected    = self.infected_dir

        subtasks = []
        for i, d in enumerate(subdirs):
            logfile = logfile_base / f"virenscan_{datetime.now():%Y%m%d_%H%M}_{i}.log"
            cmd = (io_prefix +
                   ["clamscan", "-r"] +
                   static_excl + whitelist +
                   [f"--move={infected}", f"--log={logfile}", str(d)])
            subtasks.append({"cmd": cmd, "label": d.name})

        self._run_parallel(subtasks, tr("scan.label_home_parallel"),
                           scan_paths=[home_str])

    def _scan_recent(self):
        home = str(Path.home())
        files = [f for f in subprocess.run(
            ["find", home, "-type","f","-mtime","-7"],
            capture_output=True, text=True).stdout.strip().split("\n") if f]
        if not files:
            self.terminal.append_line(tr("scan.err_no_recent_files")); return
        tmp = None
        try:
            tmp = tempfile.NamedTemporaryFile(
                mode="w", suffix=".txt", prefix="virenscan_", delete=False, encoding="utf-8")
            tmp.write("\n".join(files)); tmp.close()
            self._tmpfiles.append(tmp.name)
            logfile = Path.home()/".local/share"/f"virenscan_{datetime.now():%Y%m%d_%H%M}.log"
            logfile.parent.mkdir(parents=True, exist_ok=True)
            # Home-Scan: kein sudo (wuerde Permission denied auf /home/* verursachen)
            use_sudo = _needs_sudo(files[:5])  # Stichprobe der ersten 5 Pfade
            prefix   = [_sudo()] if use_sudo else []
            cmd = prefix + ["clamscan",
                   f"--file-list={tmp.name}",
                   f"--move={self.infected_dir}",
                   f"--log={logfile}"]
            self._run_command(cmd, tr("scan.label_recent"), scan_paths=files)
        except Exception as ex:
            self.terminal.append_line(tr("scan.temp_file_error", error=ex))
            if tmp and not tmp.closed:
                try: tmp.close()
                except Exception: pass

    def _scan_executables(self):
        home = str(Path.home()); files: list[str] = []
        for ext in ["*.exe","*.msi","*.deb","*.rpm","*.AppImage",
                    "*.sh","*.elf","*.bin","*.run","*.jar"]:
            r = subprocess.run(["find",home,"-type","f","-iname",ext],
                               capture_output=True, text=True)
            files += [f for f in r.stdout.strip().split("\n") if f]
        r2 = subprocess.run(["find",home,"-type","f","-perm","/111"],
                            capture_output=True, text=True)
        files += [f for f in r2.stdout.strip().split("\n") if f]
        files = list(dict.fromkeys(files))
        if not files:
            self.terminal.append_line(tr("scan.err_no_executables")); return
        tmp = None
        try:
            tmp = tempfile.NamedTemporaryFile(
                mode="w", suffix=".txt", prefix="virenscan_exec_", delete=False, encoding="utf-8")
            tmp.write("\n".join(files)); tmp.close()
            self._tmpfiles.append(tmp.name)
            logfile = Path.home()/".local/share"/f"virenscan_{datetime.now():%Y%m%d_%H%M}.log"
            logfile.parent.mkdir(parents=True, exist_ok=True)
            use_sudo = _needs_sudo(files[:5])
            prefix   = [_sudo()] if use_sudo else []
            cmd = prefix + ["clamscan",
                   f"--file-list={tmp.name}",
                   f"--move={self.infected_dir}",
                   f"--log={logfile}"]
            self._run_command(cmd, tr("scan.label_executables"), scan_paths=files)
        except Exception as ex:
            self.terminal.append_line(tr("scan.temp_file_error", error=ex))
            if tmp and not tmp.closed:
                try: tmp.close()
                except Exception: pass

    def _scan_incremental(self):
        """Inkrementeller Scan – nur Dateien die seit dem letzten Scan geändert wurden."""
        last_mtime = _last_scan_mtime()
        home = str(Path.home())

        if last_mtime is None:
            self.terminal.append_line(tr("scan.no_previous_scan"))
            self._scan_home()
            return

        from datetime import datetime as dt
        last_dt = dt.fromtimestamp(last_mtime)
        self.terminal.append_line(tr("scan.last_scan_info", date=f"{last_dt:%d.%m.%Y %H:%M}"))

        # Dateien neuer als letzter Scan via find
        result = subprocess.run(
            ["find", home, "-type", "f",
             "-newer", str(sorted(
                 (Path.home()/".local/share").glob("virenscan_*.log"),
                 reverse=True)[0])
            ],
            capture_output=True, text=True
        )
        files = [f for f in result.stdout.strip().splitlines()
                 if f and not any(skip in f for skip in
                    [".cache", "Trash", ".git", "node_modules", "__pycache__"])]

        if not files:
            self.terminal.append_line(tr("scan.no_changed_files")); return

        self.terminal.append_line(tr("scan.changed_files_found", count=len(files)))

        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", prefix="virenscan_inc_", delete=False, encoding="utf-8")
        tmp.write("\n".join(files)); tmp.close()
        self._tmpfiles.append(tmp.name)

        logfile = Path.home()/".local/share"/f"virenscan_{datetime.now():%Y%m%d_%H%M}.log"
        logfile.parent.mkdir(parents=True, exist_ok=True)

        cmd = (_io_nice_prefix() +
               ["clamscan", f"--file-list={tmp.name}",
                f"--move={self.infected_dir}", f"--log={logfile}"] +
               _static_exclude_flags() + self._whitelist_flags())
        self._run_command(cmd, tr("scan.label_incremental", count=len(files)),
                          scan_paths=files)

    def _scan_single_file(self):
        """Einzelne Datei per Dialog auswählen und scannen."""
        dlg = QFileDialog(self, tr("scan.dialog_pick_file"), str(Path.home()))
        dlg.setFileMode(QFileDialog.FileMode.ExistingFile)
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        if not dlg.exec():
            return
        files = dlg.selectedFiles()
        path = files[0] if files else ""
        if not path:
            return
        p = Path(path)
        if not p.is_file():
            self.terminal.append_line(tr("scan.err_invalid_file")); return
        use_sudo = _needs_sudo([str(p)])
        prefix   = [_sudo()] if use_sudo else []
        logfile  = Path.home()/".local/share"/f"virenscan_{datetime.now():%Y%m%d_%H%M}.log"
        logfile.parent.mkdir(parents=True, exist_ok=True)
        cmd = prefix + ["clamscan", str(p),
               f"--move={self.infected_dir}",
               f"--log={logfile}"]
        self._run_command(cmd, tr("scan.label_single_file", name=p.name), scan_paths=[str(p)])

    def _scan_usb(self):
        """Wechseldatenträger unter /media oder /run/media scannen.
        Bei mehreren Laufwerken: Auswahl-Dialog mit Checkboxen.
        """
        user = os.environ.get("USER", os.environ.get("LOGNAME", ""))
        candidates = []
        for base in [Path("/media"), Path("/run/media")]:
            if base.exists():
                sub = base / user if user and (base / user).exists() else base
                candidates += [str(p) for p in sub.iterdir()
                               if p.is_dir() and not p.name.startswith(".")]
        if not candidates:
            self.terminal.append_line(tr("scan.err_no_usb"))
            return

        # Bei einem Laufwerk direkt scannen, sonst Auswahl-Dialog
        if len(candidates) == 1:
            selected = candidates
        else:
            dlg = UsbSelectDialog(candidates, self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            selected = dlg.selected()
            if not selected:
                self.terminal.append_line(tr("scan.err_no_drive_selected")); return

        self.terminal.append_line(tr("scan.usb_drives_info", drives=', '.join(selected)))
        use_sudo = _needs_sudo(selected)
        prefix   = [_sudo()] if use_sudo else []
        logfile  = Path.home()/".local/share"/f"virenscan_{datetime.now():%Y%m%d_%H%M}.log"
        logfile.parent.mkdir(parents=True, exist_ok=True)
        cmd = prefix + ["clamscan", "--recursive"] + selected + [
               f"--move={self.infected_dir}",
               f"--log={logfile}"]
        self._run_command(cmd, tr("scan.label_usb"), scan_paths=selected)

    def _scan_custom(self):
        raw = self.custom_path.text().strip()
        validated = self._validate_scan_path(raw)
        if validated is None: return
        if not validated.is_dir():
            self.terminal.append_line(tr("scan.err_not_directory")); return
        self._scan_path(str(validated), tr("scan.label_custom", path=validated))
