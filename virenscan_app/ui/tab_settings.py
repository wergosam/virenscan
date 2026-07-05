#!/usr/bin/env python3
"""Tab EINSTELLUNGEN: Pfade, Verhalten, Log-Rotation, Sprache."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QFormLayout,
    QLineEdit, QPushButton, QCheckBox, QSpinBox, QFileDialog,
    QScrollArea, QComboBox, QLabel,
)

from ..i18n import tr, AVAILABLE_LANGUAGES, get_language, set_language
from ..config import save_config
from ..system_utils import _cleanup_old_logs
from ..icons import apply_browse_icon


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
        f2.addRow(self.cfg_notify)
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
        self.cfg_language.currentIndexChanged.connect(self._on_language_changed)
        fl.addRow(tr("settings.row_language"), self.cfg_language)
        lang_hint = QLabel(tr("settings.language_hint"))
        lang_hint.setStyleSheet("font-size:11px; color:#8a8a85;")
        lang_hint.setWordWrap(True)
        fl.addRow(lang_hint)
        lay.addWidget(grp_lang)

        # ── Log-Rotation ───────────────────────────────────────
        grp3 = QGroupBox(tr("settings.log_rotation_group"))
        f3 = QFormLayout(grp3); f3.setContentsMargins(12,16,12,12); f3.setSpacing(10)
        self.cfg_log_age = QSpinBox(); self.cfg_log_age.setRange(1, 365)
        self.cfg_log_age.setValue(self.config.get("max_log_age_days", 30))
        self.cfg_log_age.setSuffix(tr("settings.days_suffix"))
        f3.addRow(tr("settings.row_log_age"), self.cfg_log_age)
        now_btn = QPushButton(tr("settings.btn_delete_old_logs"))
        now_btn.clicked.connect(self._rotate_logs_now)
        f3.addRow(now_btn)
        lay.addWidget(grp3)

        # ── Speichern ──────────────────────────────────────────
        save_btn = QPushButton(tr("settings.btn_save"))
        save_btn.setObjectName("accent"); save_btn.setFixedHeight(42)
        save_btn.clicked.connect(self._save_settings)
        lay.addWidget(save_btn)
        lay.addStretch()
        return scroll

    def _save_settings(self):
        self.config["infected_dir"]         = self.cfg_infected_dir.text().strip()
        self.config["notify_on_done"]       = self.cfg_notify.isChecked()
        self.config["auto_update_on_start"] = self.cfg_auto_update.isChecked()
        self.config["sig_warn_days"]        = self.cfg_sig_warn.value()
        self.config["max_log_age_days"]     = self.cfg_log_age.value()
        self.infected_dir = self.config["infected_dir"]
        save_config(self.config)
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
