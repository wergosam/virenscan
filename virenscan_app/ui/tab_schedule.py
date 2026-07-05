#!/usr/bin/env python3
"""Tab ZEITPLAN: Geplante Scans via systemd User-Timer
(~/.config/systemd/user/virenscan-*.timer + *.service)."""
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QFormLayout, QLineEdit, QComboBox, QSpinBox, QFileDialog,
    QListWidget, QListWidgetItem, QMessageBox, QScrollArea,
)

from ..i18n import tr
from ..theme import TEXT3, BG3
from ..icons import apply_browse_icon


class ScheduleTabMixin:
    """Erwartet self.schedule_list, self.sched_target, self.sched_interval,
    self.sched_hour, self.infected_dir, self.terminal."""

    def _tab_schedule(self) -> QWidget:
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        w = QWidget(); scroll.setWidget(w)
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(12)

        info = QLabel(tr("schedule.info"))
        info.setStyleSheet(f"font-size:12px; color:{TEXT3}; background:{BG3}; "
                           f"border-radius:6px; padding:10px;")
        info.setWordWrap(True); lay.addWidget(info)

        # Bestehende Timer anzeigen
        grp_existing = QGroupBox(tr("schedule.active_group"))
        ge_lay = QVBoxLayout(grp_existing); ge_lay.setContentsMargins(10,16,10,10)
        self.schedule_list = QListWidget(); self.schedule_list.setMaximumHeight(130)
        ge_lay.addWidget(self.schedule_list)
        ref_btn = QPushButton(tr("schedule.btn_refresh"))
        ref_btn.clicked.connect(self._refresh_schedule_list)
        ge_lay.addWidget(ref_btn)
        lay.addWidget(grp_existing)

        # Neuen Timer erstellen
        grp_new = QGroupBox(tr("schedule.new_group"))
        gn_lay = QFormLayout(grp_new); gn_lay.setContentsMargins(10,16,10,12); gn_lay.setSpacing(10)

        self.sched_target = QLineEdit(str(Path.home() / "Downloads"))
        self.sched_target.setPlaceholderText(tr("schedule.target_placeholder"))
        browse_btn = QPushButton(); browse_btn.setObjectName("browse"); browse_btn.setFixedSize(44, 44)
        apply_browse_icon(browse_btn, icon_size=35)

        def _sched_browse():
            dialog = QFileDialog(self, tr("schedule.dialog_pick_folder"), self.sched_target.text())
            dialog.setFileMode(QFileDialog.FileMode.Directory)
            dialog.setOption(QFileDialog.Option.ShowDirsOnly, True)
            dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
            dialog.setViewMode(QFileDialog.ViewMode.Detail)
            QTimer.singleShot(0, lambda: dialog.resize(860, 580))
            if dialog.exec():
                selected = dialog.selectedFiles()
                if selected:
                    self.sched_target.setText(selected[0])
        browse_btn.clicked.connect(_sched_browse)

        target_row = QHBoxLayout(); target_row.addWidget(self.sched_target); target_row.addWidget(browse_btn)
        target_w = QWidget(); target_w.setLayout(target_row)
        gn_lay.addRow(tr("schedule.row_target"), target_w)

        # Interval – Anzeigetext übersetzt, interner Schlüssel als userData
        # damit die Auswertung unabhängig von der UI-Sprache funktioniert.
        self.sched_interval = QComboBox()
        for key, label_key in [
            ("daily",       "schedule.interval_daily"),
            ("weekly_mon",  "schedule.interval_weekly_mon"),
            ("weekly_sun",  "schedule.interval_weekly_sun"),
            ("hourly",      "schedule.interval_hourly"),
        ]:
            self.sched_interval.addItem(tr(label_key), userData=key)
        gn_lay.addRow(tr("schedule.row_interval"), self.sched_interval)

        self.sched_hour = QSpinBox(); self.sched_hour.setRange(0,23); self.sched_hour.setValue(2)
        self.sched_hour.setSuffix(tr("schedule.hour_suffix"))
        gn_lay.addRow(tr("schedule.row_hour"), self.sched_hour)

        lay.addWidget(grp_new)

        btn_row = QHBoxLayout()
        create_btn = QPushButton(tr("schedule.btn_create")); create_btn.setObjectName("accent")
        create_btn.clicked.connect(self._create_schedule)
        del_btn = QPushButton(tr("schedule.btn_delete")); del_btn.setObjectName("danger")
        del_btn.clicked.connect(self._delete_schedule)
        btn_row.addWidget(create_btn); btn_row.addStretch(); btn_row.addWidget(del_btn)
        lay.addLayout(btn_row)
        lay.addStretch()

        QTimer.singleShot(400, self._refresh_schedule_list)
        return scroll

    def _refresh_schedule_list(self):
        self.schedule_list.clear()
        timer_dir = Path.home() / ".config" / "systemd" / "user"
        timers = sorted(timer_dir.glob("virenscan-*.timer")) if timer_dir.exists() else []
        if not timers:
            self.schedule_list.addItem(tr("schedule.empty"))
            return
        for t in timers:
            try:
                r = subprocess.run(
                    ["systemctl", "--user", "is-active", t.stem],
                    capture_output=True, text=True, timeout=3
                )
                status = tr("schedule.active") if r.stdout.strip() == "active" else tr("schedule.inactive")
            except Exception:
                status = "?"
            item = QListWidgetItem(f"  {t.stem}  [{status}]")
            item.setData(Qt.ItemDataRole.UserRole, str(t))
            self.schedule_list.addItem(item)

    def _create_schedule(self):
        target = self.sched_target.text().strip()
        if not Path(target).is_dir():
            self.terminal.append_line(tr("schedule.err_invalid_target")); return

        hour       = self.sched_hour.value()
        key        = self.sched_interval.currentData()
        choice_txt = self.sched_interval.currentText()

        if key == "weekly_mon":
            on_cal = f"Mon *-*-* {hour:02d}:00:00"
        elif key == "weekly_sun":
            on_cal = f"Sun *-*-* {hour:02d}:00:00"
        elif key == "daily":
            on_cal = f"*-*-* {hour:02d}:00:00"
        else:   # hourly
            on_cal = "hourly"

        # Eindeutiger Name
        safe_target = target.replace("/","_").strip("_")
        name        = f"virenscan-{safe_target[:40]}"
        timer_dir   = Path.home() / ".config" / "systemd" / "user"
        timer_dir.mkdir(parents=True, exist_ok=True)

        scanner = shutil.which("clamscan") or "clamscan"
        infected = self.infected_dir
        logfile  = str(Path.home() / ".local" / "share" / f"{name}.log")

        service_content = (
            "[Unit]\n"
            f"Description=Virenscanner – {target}\n\n"
            "[Service]\n"
            "Type=oneshot\n"
            f"ExecStart={scanner} -r --move={infected} --log={logfile} {target}\n"
        )
        timer_content = (
            "[Unit]\n"
            f"Description=Virenscanner Timer – {target}\n\n"
            "[Timer]\n"
            f"OnCalendar={on_cal}\n"
            "Persistent=true\n\n"
            "[Install]\n"
            "WantedBy=timers.target\n"
        )
        try:
            (timer_dir / f"{name}.service").write_text(service_content, encoding="utf-8")
            (timer_dir / f"{name}.timer").write_text(timer_content,   encoding="utf-8")
            subprocess.run(["systemctl", "--user", "daemon-reload"], timeout=5)
            subprocess.run(["systemctl", "--user", "enable", "--now", f"{name}.timer"], timeout=5)
            self.terminal.append_line(tr("schedule.created", name=name))
            self.terminal.append_line(tr("schedule.created_detail", target=target, interval=choice_txt, hour=f"{hour:02d}"))
            self._refresh_schedule_list()
        except Exception as ex:
            self.terminal.append_line(tr("schedule.create_error", error=ex))

    def _delete_schedule(self):
        item = self.schedule_list.currentItem()
        if not item: return
        fp   = item.data(Qt.ItemDataRole.UserRole)
        if not fp: return
        stem = Path(fp).stem
        reply = QMessageBox.question(self, tr("schedule.confirm_delete_title"),
            tr("schedule.confirm_delete_body", name=stem),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        try:
            subprocess.run(["systemctl","--user","disable","--now",f"{stem}.timer"], timeout=5)
            timer_dir = Path.home() / ".config" / "systemd" / "user"
            for ext in (".timer", ".service"):
                p = timer_dir / f"{stem}{ext}"
                if p.exists(): p.unlink()
            subprocess.run(["systemctl","--user","daemon-reload"], timeout=5)
            self.terminal.append_line(tr("schedule.deleted", name=stem))
            self._refresh_schedule_list()
        except Exception as ex:
            self.terminal.append_line(tr("schedule.delete_error", error=ex))
