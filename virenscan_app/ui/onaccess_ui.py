#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Echtzeitschutz in der Oberfläche: Einstellungen, Statusanzeige und Überwachung der Funde.

Die Logik (Prüfung, Dateien, Skripte, Status) steht in onaccess.py; hier nur Bedienung.
Root-Rechte braucht allein das Einrichten/Abschalten des Dienstes (über pkexec); die
Überwachung des Logs und die Anzeige laufen als normaler Benutzer.
"""
from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QListWidget, QPushButton,
    QComboBox, QSpinBox, QPlainTextEdit, QFormLayout, QFileDialog, QMessageBox,
)

from .. import onaccess as oa
from .. import theme as th
from ..config import save_config
from ..dialogs import OnAccessPreviewDialog
from ..i18n import tr
from ..quarantine import QuarantineStore, ensure_dir
from ..system_utils import _sudo
from ..workers import ScriptWorker

# Status -> (Textschlüssel, Farb-Token)
STATE_STYLE = {
    "active":        ("onaccess.state_active", "OK"),
    "starting":      ("onaccess.state_starting", "WARN"),
    "inactive":      ("onaccess.state_inactive", "MUTED"),
    "failed":        ("onaccess.state_failed", "DANGER"),
    "not_installed": ("onaccess.state_not_installed", "MUTED"),
    "unsupported":   ("onaccess.state_unsupported", "MUTED"),
}
LOG_POLL_MS = 3000
STATUS_POLL_MS = 20000


class OnAccessMixin:
    """Erwartet self.config, self.infected_dir und aus MainWindow: _show_notification,
    _refresh_infected_list."""

    # ── Aufbau ───────────────────────────────────────────────

    def _build_onaccess_group(self) -> QGroupBox:
        grp = QGroupBox(tr("onaccess.group"))
        lay = QVBoxLayout(grp); lay.setContentsMargins(12, 16, 12, 12); lay.setSpacing(8)

        self.lbl_onaccess_state = QLabel("")
        self.lbl_onaccess_state.setStyleSheet("font-size:13px; font-weight:bold;")
        self.lbl_onaccess_state.setToolTip(tr("tip.onaccess_state"))
        lay.addWidget(self.lbl_onaccess_state)

        info = QLabel(tr("onaccess.info"))
        info.setWordWrap(True); info.setStyleSheet(f"font-size:12px; color:{th.TEXT3};")
        lay.addWidget(info)

        self.cfg_onaccess_switch = QCheckBox(tr("onaccess.switch"))
        self.cfg_onaccess_switch.setToolTip(tr("tip.onaccess_switch"))
        self.cfg_onaccess_switch.toggled.connect(self._onaccess_switch_toggled)
        lay.addWidget(self.cfg_onaccess_switch)

        lay.addWidget(QLabel(tr("onaccess.folders")))
        self.onaccess_folders = QListWidget()
        self.onaccess_folders.setMaximumHeight(110)
        self.onaccess_folders.setToolTip(tr("tip.onaccess_folders"))
        stored = self.config.get("onaccess_paths")
        for p in (stored if isinstance(stored, list) and stored else oa.default_paths()):
            self.onaccess_folders.addItem(str(p))
        lay.addWidget(self.onaccess_folders)
        frow = QHBoxLayout()
        add = QPushButton(tr("onaccess.btn_add_folder")); add.clicked.connect(self._onaccess_add_folder)
        add.setToolTip(tr("tip.onaccess_add"))
        rem = QPushButton(tr("onaccess.btn_remove_folder")); rem.clicked.connect(self._onaccess_remove_folder)
        rem.setToolTip(tr("tip.onaccess_remove"))
        frow.addWidget(add); frow.addWidget(rem); frow.addStretch()
        lay.addLayout(frow)

        form = QFormLayout(); form.setSpacing(8)
        self.onaccess_action = QComboBox()
        self.onaccess_action.addItem(tr("onaccess.action_move"), userData="move")
        self.onaccess_action.addItem(tr("onaccess.action_log"), userData="log")
        current = self.config.get("onaccess_action", "move")
        self.onaccess_action.setCurrentIndex(1 if current == "log" else 0)
        self.onaccess_action.setToolTip(tr("tip.onaccess_action"))
        form.addRow(tr("onaccess.row_action"), self.onaccess_action)
        self.onaccess_max_mb = QSpinBox()
        self.onaccess_max_mb.setRange(1, 4000); self.onaccess_max_mb.setSuffix(" MB")
        stored_mb = self.config.get("onaccess_max_mb", oa.DEFAULT_MAX_MB)
        self.onaccess_max_mb.setValue(stored_mb if isinstance(stored_mb, int) and 1 <= stored_mb <= 4000 else oa.DEFAULT_MAX_MB)
        self.onaccess_max_mb.setToolTip(tr("tip.onaccess_max_mb"))
        form.addRow(tr("onaccess.row_max_mb"), self.onaccess_max_mb)
        lay.addLayout(form)

        lay.addWidget(QLabel(tr("onaccess.extra")))
        self.onaccess_extra = QPlainTextEdit(str(self.config.get("onaccess_extra", "")))
        self.onaccess_extra.setMaximumHeight(70)
        self.onaccess_extra.setPlaceholderText(tr("onaccess.extra_placeholder"))
        self.onaccess_extra.setToolTip(tr("tip.onaccess_extra"))
        lay.addWidget(self.onaccess_extra)

        row = QHBoxLayout()
        apply_btn = QPushButton(tr("onaccess.btn_apply")); apply_btn.setObjectName("accent")
        apply_btn.clicked.connect(self._onaccess_apply); apply_btn.setToolTip(tr("tip.onaccess_apply"))
        show_btn = QPushButton(tr("onaccess.btn_show")); show_btn.clicked.connect(self._onaccess_show_files)
        show_btn.setToolTip(tr("tip.onaccess_show"))
        remove_btn = QPushButton(tr("onaccess.btn_uninstall")); remove_btn.setObjectName("danger")
        remove_btn.clicked.connect(self._onaccess_uninstall); remove_btn.setToolTip(tr("tip.onaccess_uninstall"))
        row.addWidget(apply_btn); row.addWidget(show_btn); row.addStretch(); row.addWidget(remove_btn)
        lay.addLayout(row)

        self._onaccess_syncing = False
        self._onaccess_refresh_status()
        return grp

    # ── Status ───────────────────────────────────────────────

    def _onaccess_refresh_status(self):
        """Status lesen und in Statusleiste und Einstellungen anzeigen (ohne Root-Rechte)."""
        status = oa.detect_status()
        self._onaccess_status = status
        key, token = STATE_STYLE.get(status.state, STATE_STYLE["unsupported"])
        color = getattr(th, token)
        text = tr(key)
        label = getattr(self, "lbl_onaccess", None)
        if label is not None:
            label.setText("🛡 " + text if status.active else text)
            label.setStyleSheet(f"font-size:11px; color:{color};")
            label.setToolTip(tr("tip.onaccess_statusbar"))
        big = getattr(self, "lbl_onaccess_state", None)
        if big is not None:
            big.setText("🛡 " + text if status.active else text)
            big.setStyleSheet(f"font-size:13px; font-weight:bold; color:{color};")
        switch = getattr(self, "cfg_onaccess_switch", None)
        if switch is not None:
            self._onaccess_syncing = True
            switch.setChecked(status.state in ("active", "starting"))
            switch.setEnabled(status.state != "unsupported" and self._onaccess_worker is None)
            self._onaccess_syncing = False

    # ── Eingaben ─────────────────────────────────────────────

    def _onaccess_add_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, tr("onaccess.dialog_folder"), str(Path.home()))
        if chosen and chosen not in [self.onaccess_folders.item(i).text() for i in range(self.onaccess_folders.count())]:
            self.onaccess_folders.addItem(chosen)

    def _onaccess_remove_folder(self):
        row = self.onaccess_folders.currentRow()
        if row >= 0:
            self.onaccess_folders.takeItem(row)

    def _onaccess_collect(self):
        """Eingaben prüfen. Rückgabe: (Einstellungen, Liste von Fehlermeldungen für den Benutzer)."""
        raw = [self.onaccess_folders.item(i).text() for i in range(self.onaccess_folders.count())]
        paths, path_errors = oa.clean_paths(raw, self.infected_dir)
        extra_text = self.onaccess_extra.toPlainText()
        extra, rejected = oa.clean_extra(extra_text)
        problems = [tr(key, path=value) for key, value in path_errors]
        problems += [tr("onaccess.err_extra", line=line) for line in rejected]
        settings = oa.Settings(paths, self.onaccess_action.currentData() or "move", self.onaccess_max_mb.value(), extra)
        return settings, problems, extra_text

    def _onaccess_save_config(self, settings: oa.Settings, extra_text: str):
        self.config["onaccess_paths"] = list(settings.paths)
        self.config["onaccess_action"] = settings.action
        self.config["onaccess_max_mb"] = settings.max_mb
        self.config["onaccess_extra"] = extra_text
        save_config(self.config)

    def _onaccess_whitelist_dirs(self, watched: list[str]) -> list[str]:
        """Ordner aus der Whitelist, die unter überwachten Ordnern liegen (werden ausgenommen)."""
        entries = []
        try:
            entries = (Path.home() / ".config" / "virenscan" / "whitelist.txt").read_text(encoding="utf-8").splitlines()
        except OSError:
            pass
        out: list[str] = []
        for entry in entries:
            try:
                p = Path(os.path.expanduser(entry.strip())).resolve()
            except (OSError, RuntimeError):
                continue
            if p.is_dir() and any(str(p) == w or str(p).startswith(w.rstrip("/") + "/") for w in watched):
                out.append(str(p))
        return out

    def _onaccess_build(self, settings: oa.Settings, pre: oa.Prerequisites):
        """Dateien und Skript erzeugen. Rückgabe: (Konfig-Text, Unit-Text, Skript)."""
        conf = oa.render_conf(settings, pre.socket, pre.clamd_user, self._onaccess_whitelist_dirs(settings.paths))
        log = oa.default_log_path()
        unit = oa.render_unit(pre.clamonacc, oa.CONF_PATH, log, self.infected_dir, settings.action, pre.clamd_unit)
        script = oa.setup_script(conf, unit, log, os.getuid(), os.getgid())
        return conf, unit, script

    @staticmethod
    def _onaccess_files_text(conf: str, unit: str) -> str:
        return f"# ===== {oa.CONF_PATH} =====\n{conf}\n# ===== {oa.UNIT_PATH} =====\n{unit}"

    # ── Aktionen ─────────────────────────────────────────────

    def _onaccess_warn(self, text: str):
        QMessageBox.warning(self, tr("onaccess.group"), text)

    def _onaccess_switch_toggled(self, checked: bool):
        if getattr(self, "_onaccess_syncing", False):
            return
        if checked:
            self._onaccess_enable()
        else:
            self._onaccess_disable()

    def _onaccess_enable(self):
        """Einschalten bzw. geänderte Einstellungen übernehmen: Dateien schreiben, Dienst (neu) starten."""
        if self._onaccess_worker is not None:
            return
        settings, problems, extra_text = self._onaccess_collect()
        if problems:
            self._onaccess_warn("\n".join(problems)); self._onaccess_refresh_status(); return
        if not settings.paths:
            self._onaccess_warn(tr("onaccess.err_no_folders")); self._onaccess_refresh_status(); return
        pre = oa.check_prerequisites()
        missing = pre.problems()
        if missing:
            self._onaccess_warn(tr("onaccess.cannot_enable") + "\n\n" + "\n".join("• " + tr(k) for k in missing))
            self._onaccess_refresh_status(); return
        try:
            ensure_dir(Path(self.infected_dir))
            conf, unit, script = self._onaccess_build(settings, pre)
        except (ValueError, OSError) as ex:
            self._onaccess_warn(tr("onaccess.err_build", error=ex)); self._onaccess_refresh_status(); return
        if OnAccessPreviewDialog(self._onaccess_files_text(conf, unit), self).exec() != 1:     # QDialog.Accepted
            self._onaccess_refresh_status(); return
        self._onaccess_save_config(settings, extra_text)
        self._onaccess_run(script, "onaccess.done_enable")

    def _onaccess_disable(self):
        if self._onaccess_worker is not None:
            return
        reply = QMessageBox.question(self, tr("onaccess.group"), tr("onaccess.confirm_disable"),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            self._onaccess_refresh_status(); return
        self._onaccess_run(oa.disable_script(), "onaccess.done_disable")

    def _onaccess_apply(self):
        """Einstellungen übernehmen: speichern; läuft der Dienst, wird er mit der neuen Konfiguration neu gestartet."""
        settings, problems, extra_text = self._onaccess_collect()
        if problems:
            self._onaccess_warn("\n".join(problems)); return
        status = getattr(self, "_onaccess_status", None) or oa.detect_status()
        if status.state in ("active", "starting", "failed"):
            self._onaccess_enable()
        else:
            self._onaccess_save_config(settings, extra_text)
            QMessageBox.information(self, tr("onaccess.group"), tr("onaccess.saved_inactive"))

    def _onaccess_show_files(self):
        """Zeigt, was angelegt würde – ohne etwas zu verändern."""
        settings, problems, _ = self._onaccess_collect()
        if problems:
            self._onaccess_warn("\n".join(problems)); return
        pre = oa.check_prerequisites()
        if not pre.socket or not pre.clamonacc:
            self._onaccess_warn(tr("onaccess.cannot_enable") + "\n\n" + "\n".join("• " + tr(k) for k in pre.problems())); return
        try:
            conf, unit, _script = self._onaccess_build(settings, pre)
        except (ValueError, OSError) as ex:
            self._onaccess_warn(tr("onaccess.err_build", error=ex)); return
        OnAccessPreviewDialog(self._onaccess_files_text(conf, unit), self, confirm=False).exec()

    def _onaccess_uninstall(self):
        if self._onaccess_worker is not None:
            return
        reply = QMessageBox.question(self, tr("onaccess.group"), tr("onaccess.confirm_uninstall"),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self._onaccess_run(oa.remove_script(), "onaccess.done_uninstall")

    def _onaccess_run(self, script: str, done_key: str):
        """Skript mit Root-Rechten im Hintergrund ausführen (Passwortdialog von pkexec)."""
        self._onaccess_worker = ScriptWorker([_sudo(), "sh", "-c", script], parent=self)
        self._onaccess_worker.done.connect(lambda code, output, key=done_key: self._onaccess_finished(code, output, key))
        self.lbl_onaccess_state.setText(tr("onaccess.working"))
        self.cfg_onaccess_switch.setEnabled(False)
        self._onaccess_worker.start()

    def _onaccess_finished(self, code: int, output: str, done_key: str):
        self._onaccess_worker = None
        QTimer.singleShot(0, self._onaccess_refresh_status)
        if code == 0:
            self._onaccess_cursor_reset()
            QMessageBox.information(self, tr("onaccess.group"), tr(done_key))
        elif code in (126, 127) and not output.strip():
            self._onaccess_warn(tr("onaccess.err_auth"))
        else:
            tail = "\n".join(output.strip().splitlines()[-18:])
            self._onaccess_warn(tr("onaccess.err_failed", code=code) + ("\n\n" + tail if tail else ""))

    # ── Funde aus dem Log ────────────────────────────────────

    def _onaccess_cursor_reset(self):
        self._onaccess_cursor = oa.LogCursor()
        oa.skip_existing(oa.default_log_path(), self._onaccess_cursor)

    def _onaccess_start_monitor(self):
        """Statusanzeige regelmäßig aktualisieren und das Log von clamonacc auf Funde beobachten."""
        self._onaccess_cursor_reset()
        self._onaccess_log_timer = QTimer(self)
        self._onaccess_log_timer.timeout.connect(self._onaccess_poll_log)
        self._onaccess_log_timer.start(LOG_POLL_MS)
        self._onaccess_status_timer = QTimer(self)
        self._onaccess_status_timer.timeout.connect(self._onaccess_refresh_status)
        self._onaccess_status_timer.start(STATUS_POLL_MS)

    def _onaccess_poll_log(self):
        events = oa.parse_events(oa.read_new_lines(oa.default_log_path(), self._onaccess_cursor))
        for path, signature, moved in events:
            if moved:
                try:
                    QuarantineStore(self.infected_dir).record(path, signature, moved)
                except Exception:
                    pass
            name = path.rsplit("/", 1)[-1]
            body = tr("onaccess.notify_body_moved" if moved else "onaccess.notify_body_found", name=name, signature=signature)
            self._show_notification(tr("onaccess.notify_title"), body, "critical")
        if events:
            QTimer.singleShot(400, self._refresh_infected_list)
