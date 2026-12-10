#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab EINSTELLUNGEN: Pfade, Verhalten, Log-Rotation, Sprache."""
import socket

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QFormLayout,
    QLineEdit, QPushButton, QCheckBox, QSpinBox, QFileDialog,
    QScrollArea, QComboBox, QLabel, QMessageBox, QApplication,
)

from ..i18n import tr, AVAILABLE_LANGUAGES, get_language, set_language
from ..config import save_config
from ..system_utils import _cleanup_old_logs
from ..icons import apply_browse_icon
from .. import theme as th
from ..integration import install, remove, default_exec_argv
from .. import notify
from ..scan_result import ScanResult


class SettingsTabMixin:
    """Erwartet self.config, self.cfg_* Widgets, self.infected_dir, self.terminal."""

    def _tab_settings(self) -> QWidget:
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        w = QWidget(); scroll.setWidget(w)
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(14)

        # ── Pfade ──────────────────────────────────────────────
        grp1 = QGroupBox(tr("settings.paths_group"))
        f1 = QFormLayout(grp1); f1.setContentsMargins(12,16,12,12); f1.setSpacing(10)
        self.cfg_infected_dir = QLineEdit(self.config.get("infected_dir",""))
        br_btn = QPushButton(); br_btn.setObjectName("browse"); br_btn.setFixedSize(44, 44)
        apply_browse_icon(br_btn, icon_size=35)
        br_btn.setToolTip(tr("tip.cfg_browse"))
        self.cfg_infected_dir.setToolTip(tr("tip.cfg_infected_dir"))
        br_btn.clicked.connect(lambda: (
            self.cfg_infected_dir.setText(
                QFileDialog.getExistingDirectory(
                    self, tr("settings.dialog_infected_dir"), self.cfg_infected_dir.text(),
                    options=QFileDialog.Option.DontUseNativeDialog)
                or self.cfg_infected_dir.text()
            )
        ))
        pr = QHBoxLayout(); pr.addWidget(self.cfg_infected_dir); pr.addWidget(br_btn)
        pw = QWidget(); pw.setLayout(pr)
        f1.addRow(tr("settings.row_infected_dir"), pw)
        lay.addWidget(grp1)

        # ── Verhalten ──────────────────────────────────────────
        grp2 = QGroupBox(tr("settings.behavior_group"))
        f2 = QFormLayout(grp2); f2.setContentsMargins(12,16,12,12); f2.setSpacing(10)
        self.cfg_notify = QCheckBox(tr("settings.notify_checkbox"))
        self.cfg_notify.setChecked(self.config.get("notify_on_done", True))
        self.cfg_auto_update = QCheckBox(tr("settings.auto_update_checkbox"))
        self.cfg_auto_update.setChecked(self.config.get("auto_update_on_start", False))
        self.cfg_sig_warn = QSpinBox(); self.cfg_sig_warn.setRange(1, 30)
        self.cfg_sig_warn.setValue(self.config.get("sig_warn_days", 3))
        self.cfg_sig_warn.setSuffix(tr("settings.days_suffix"))
        self.cfg_notify.setToolTip(tr("tip.cfg_notify"))
        self.cfg_tray = QCheckBox(tr("settings.tray_checkbox"))
        self.cfg_tray.setChecked(self.config.get("tray_icon", True))
        self.cfg_tray.setToolTip(tr("tip.cfg_tray"))
        self.cfg_auto_update.setToolTip(tr("tip.cfg_auto_update"))
        self.cfg_sig_warn.setToolTip(tr("tip.cfg_sig_warn"))
        f2.addRow(self.cfg_notify)
        f2.addRow(self.cfg_tray)
        f2.addRow(self.cfg_auto_update)
        f2.addRow(tr("settings.row_sig_warn"), self.cfg_sig_warn)
        lay.addWidget(grp2)

        # ── Sprache ────────────────────────────────────────────
        grp_lang = QGroupBox(tr("settings.language_group"))
        fl = QFormLayout(grp_lang); fl.setContentsMargins(12,16,12,12); fl.setSpacing(10)
        self.cfg_language = QComboBox()
        current_lang = get_language()
        current_idx = 0
        for i, (code, display_name) in enumerate(AVAILABLE_LANGUAGES.items()):
            self.cfg_language.addItem(display_name, userData=code)
            if code == current_lang:
                current_idx = i
        self.cfg_language.setCurrentIndex(current_idx)
        self.cfg_language.setToolTip(tr("tip.cfg_language"))
        self.cfg_language.currentIndexChanged.connect(self._on_language_changed)
        fl.addRow(tr("settings.row_language"), self.cfg_language)
        self.cfg_theme = QComboBox()
        for pref in th.PREFERENCES:
            self.cfg_theme.addItem(tr(f"settings.theme_{pref}"), userData=pref)
        saved = self.config.get("theme", "auto")
        self.cfg_theme.setCurrentIndex(max(0, th.PREFERENCES.index(saved) if saved in th.PREFERENCES else 0))
        self.cfg_theme.setToolTip(tr("tip.cfg_theme"))
        self.cfg_theme.currentIndexChanged.connect(self._on_theme_changed)
        fl.addRow(tr("settings.row_theme"), self.cfg_theme)
        lang_hint = QLabel(tr("settings.language_hint"))
        lang_hint.setStyleSheet(f"font-size:11px; color:{th.MUTED};")
        lang_hint.setWordWrap(True)
        fl.addRow(lang_hint)
        lay.addWidget(grp_lang)

        # ── Log-Rotation ───────────────────────────────────────
        grp3 = QGroupBox(tr("settings.log_rotation_group"))
        f3 = QFormLayout(grp3); f3.setContentsMargins(12,16,12,12); f3.setSpacing(10)
        self.cfg_log_age = QSpinBox(); self.cfg_log_age.setRange(1, 365)
        self.cfg_log_age.setValue(self.config.get("max_log_age_days", 30))
        self.cfg_log_age.setSuffix(tr("settings.days_suffix"))
        self.cfg_log_age.setToolTip(tr("tip.cfg_log_age"))
        f3.addRow(tr("settings.row_log_age"), self.cfg_log_age)
        now_btn = QPushButton(tr("settings.btn_delete_old_logs"))
        now_btn.clicked.connect(self._rotate_logs_now)
        now_btn.setToolTip(tr("tip.cfg_rotate_now"))
        f3.addRow(now_btn)
        lay.addWidget(grp3)

        # ── DATEIMANAGER ───────────────────────────────────────
        grp_fm = QGroupBox(tr("settings.filemanager_group"))
        gfm = QVBoxLayout(grp_fm); gfm.setContentsMargins(12,16,12,12); gfm.setSpacing(8)
        fm_info = QLabel(tr("settings.filemanager_info"))
        fm_info.setWordWrap(True); fm_info.setStyleSheet("font-size:12px;")
        gfm.addWidget(fm_info)
        fm_row = QHBoxLayout()
        fm_add = QPushButton(tr("settings.btn_fm_install")); fm_add.clicked.connect(self._fm_install)
        fm_del = QPushButton(tr("settings.btn_fm_remove"));  fm_del.clicked.connect(self._fm_remove)
        fm_add.setToolTip(tr("tip.fm_install")); fm_del.setToolTip(tr("tip.fm_remove"))
        fm_row.addWidget(fm_add); fm_row.addWidget(fm_del); fm_row.addStretch()
        gfm.addLayout(fm_row)
        lay.addWidget(grp_fm)

        # ── MELDUNG GEPLANTER SCANS ────────────────────────────
        grp_rm = QGroupBox(tr("settings.remote_group"))
        grm = QVBoxLayout(grp_rm); grm.setContentsMargins(12,16,12,12); grm.setSpacing(8)
        rm_info = QLabel(tr("settings.remote_info"))
        rm_info.setWordWrap(True); rm_info.setStyleSheet("font-size:12px;")
        grm.addWidget(rm_info)
        rm_form = QFormLayout(); rm_form.setSpacing(8)
        self.cfg_webhook = QLineEdit(self.config.get("remote_webhook_url", ""))
        self.cfg_webhook.setPlaceholderText(tr("settings.remote_webhook_placeholder"))
        self.cfg_webhook.setToolTip(tr("tip.cfg_webhook"))
        self.cfg_mail = QLineEdit(self.config.get("remote_mail_to", ""))
        self.cfg_mail.setPlaceholderText(tr("settings.remote_mail_placeholder"))
        self.cfg_mail.setToolTip(tr("tip.cfg_mail"))
        self.cfg_only_problems = QCheckBox(tr("settings.remote_only_problems"))
        self.cfg_only_problems.setChecked(self.config.get("scheduled_only_problems", True))
        self.cfg_only_problems.setToolTip(tr("tip.cfg_only_problems"))
        rm_form.addRow(tr("settings.row_webhook"), self.cfg_webhook)
        rm_form.addRow(tr("settings.row_mail"), self.cfg_mail)
        rm_form.addRow(self.cfg_only_problems)
        grm.addLayout(rm_form)
        rm_test = QPushButton(tr("settings.btn_remote_test")); rm_test.clicked.connect(self._remote_test)
        rm_test.setToolTip(tr("tip.remote_test"))
        rm_row = QHBoxLayout(); rm_row.addWidget(rm_test); rm_row.addStretch()
        grm.addLayout(rm_row)
        lay.addWidget(grp_rm)

        lay.addWidget(self._build_onaccess_group())      # Echtzeitschutz

        # ── Speichern ──────────────────────────────────────────
        save_btn = QPushButton(tr("settings.btn_save"))
        save_btn.setObjectName("accent"); save_btn.setFixedHeight(42)
        save_btn.clicked.connect(self._save_settings)
        save_btn.setToolTip(tr("tip.cfg_save"))
        lay.addWidget(save_btn)
        lay.addStretch()
        return scroll

    def _remote_problem(self) -> str | None:
        """Prüft Webhook-URL und E-Mail-Adressen; liefert eine Fehlermeldung oder None."""
        url = self.cfg_webhook.text().strip()
        if url and notify.validate_webhook(url):
            return tr("remote.err_url")
        _valid, bad = notify.parse_recipients(self.cfg_mail.text())
        if bad:
            return tr("remote.err_mail", addr=bad[0])
        return None

    def _remote_test(self):
        """Schickt eine Testmeldung mit den aktuell eingetragenen (noch nicht gespeicherten) Werten."""
        title = tr("settings.remote_group")
        problem = self._remote_problem()
        if problem:
            QMessageBox.warning(self, title, problem); return
        url = self.cfg_webhook.text().strip()
        recipients, _bad = notify.parse_recipients(self.cfg_mail.text())
        if not url and not recipients:
            QMessageBox.information(self, title, tr("remote.test_nothing")); return
        result = ScanResult(tr("remote.test_title"), 0, scanned=0, infected=0, errors=0)
        subject, body = tr("remote.test_title"), tr("remote.test_body")
        host = socket.gethostname()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            errors, targets = [], []
            if url:
                err = notify.send_webhook(url, notify.build_payload(result, subject, body, "info", host), timeout=8)
                (errors.append(f"webhook: {err}") if err else targets.append("Webhook"))
            if recipients:
                err = notify.send_mail(recipients, subject, body, host)
                (errors.append(f"mail: {err}") if err else targets.append(", ".join(recipients)))
        finally:
            QApplication.restoreOverrideCursor()
        if errors:
            QMessageBox.warning(self, title, tr("remote.test_failed", errors="\n".join(errors)))
        else:
            QMessageBox.information(self, title, tr("remote.test_ok", targets=" · ".join(targets)))

    def _save_settings(self):
        problem = self._remote_problem()
        if problem:
            QMessageBox.warning(self, tr("settings.remote_group"), problem)
            return
        self.config["remote_webhook_url"]   = self.cfg_webhook.text().strip()
        self.config["remote_mail_to"]       = ", ".join(notify.parse_recipients(self.cfg_mail.text())[0])
        self.config["scheduled_only_problems"] = self.cfg_only_problems.isChecked()
        self.config["infected_dir"]         = self.cfg_infected_dir.text().strip()
        self.config["notify_on_done"]       = self.cfg_notify.isChecked()
        self.config["tray_icon"]            = self.cfg_tray.isChecked()
        self.config["auto_update_on_start"] = self.cfg_auto_update.isChecked()
        self.config["sig_warn_days"]        = self.cfg_sig_warn.value()
        self.config["max_log_age_days"]     = self.cfg_log_age.value()
        self.infected_dir = self.config["infected_dir"]
        save_config(self.config)
        self._setup_tray()
        self.terminal.append_line(tr("settings.saved"))

    def _rotate_logs_now(self):
        max_days = self.cfg_log_age.value()
        n = _cleanup_old_logs(max_days)
        self.terminal.append_line(tr("settings.logs_rotated", count=n, days=max_days))
        self._refresh_history()

    def _on_language_changed(self, index: int):
        code = self.cfg_language.itemData(index)
        if not code or code == get_language():
            return
        set_language(code)
        self.config["language"] = code
        save_config(self.config)
        self._rebuild_ui()

    def _on_theme_changed(self, index: int):
        """Design wechseln (System/Hell/Dunkel): sofort anwenden, Oberfläche neu aufbauen."""
        pref = self.cfg_theme.itemData(index)
        if pref not in th.PREFERENCES or pref == self.config.get("theme", "auto"):
            return
        self.config["theme"] = pref
        save_config(self.config)
        th.apply_to_app(QApplication.instance(), pref)
        self._rebuild_ui()

    def _fm_install(self):
        """Rechtsklick-Eintrag für die installierten Dateimanager anlegen."""
        title = tr("settings.filemanager_group")
        try:
            done = install(default_exec_argv(), tr("integration.menu_label"))
        except OSError as ex:
            QMessageBox.warning(self, title, tr("integration.error", error=ex)); return
        if not done:
            QMessageBox.information(self, title, tr("integration.none_found")); return
        files = "\n".join(str(p) for _, p in done)
        QMessageBox.information(self, title, tr("integration.installed", managers=", ".join(t.name for t, _ in done))
                                + f"\n\n{files}\n\n" + tr("integration.restart_hint"))

    def _fm_remove(self):
        title = tr("settings.filemanager_group")
        try:
            removed = remove()
        except OSError as ex:
            QMessageBox.warning(self, title, tr("integration.error", error=ex)); return
        QMessageBox.information(self, title, tr("integration.removed", count=len(removed)) if removed
                                else tr("integration.nothing_to_remove"))
