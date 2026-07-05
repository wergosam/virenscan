#!/usr/bin/env python3
"""Tab QUARANTÄNE: Anzeige, Öffnen und Löschen infizierter/verschobener Dateien."""
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QMessageBox,
)

from ..i18n import tr
from ..theme import TEXT3, BG3, ACCENT


class InfectedTabMixin:
    """Erwartet self.infected_list, self.infected_dir, self.terminal."""

    def _tab_infected(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        info = QLabel(tr("infected.info", path=self.infected_dir))
        info.setStyleSheet(f"font-size:12px; color:{TEXT3}; padding:8px; background:{BG3}; "
                           f"border-radius:6px;")
        info.setWordWrap(True); lay.addWidget(info)

        self.infected_list = QListWidget()
        self.infected_list.setMinimumHeight(200)
        lay.addWidget(self.infected_list, stretch=1)

        br = QHBoxLayout()
        ref_btn = QPushButton(tr("infected.btn_refresh"))
        ref_btn.clicked.connect(self._refresh_infected_list)
        open_btn = QPushButton(tr("infected.btn_open_folder"))
        open_btn.clicked.connect(self._open_infected_dir)
        del_sel = QPushButton(tr("infected.btn_delete_selected")); del_sel.setObjectName("danger")
        del_sel.clicked.connect(self._delete_selected_infected)
        del_all = QPushButton(tr("infected.btn_delete_all")); del_all.setObjectName("danger")
        del_all.clicked.connect(self._delete_all_infected)
        br.addWidget(ref_btn); br.addWidget(open_btn); br.addStretch()
        br.addWidget(del_sel); br.addWidget(del_all)
        lay.addLayout(br)

        QTimer.singleShot(400, self._refresh_infected_list)
        return w

    def _refresh_infected_list(self):
        self.infected_list.clear()
        d = Path(self.infected_dir)
        if not d.exists():
            self.infected_list.addItem(tr("infected.empty_not_created"))
            return
        files = sorted(d.rglob("*"))
        files = [f for f in files if f.is_file()]
        if not files:
            self.infected_list.addItem(tr("infected.empty_clean"))
            return
        for f in files:
            size = f.stat().st_size
            size_str = f"{size/1024:.1f} KB" if size < 1_048_576 else f"{size/1_048_576:.1f} MB"
            item = QListWidgetItem(f"  {f.name}  [{size_str}]  —  {f.parent}")
            item.setData(Qt.ItemDataRole.UserRole, str(f))
            item.setForeground(QColor(ACCENT))
            self.infected_list.addItem(item)

    def _open_infected_dir(self):
        d = Path(self.infected_dir)
        d.mkdir(parents=True, exist_ok=True)
        if shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(d)])
        else:
            self.terminal.append_line(tr("infected.xdg_open_missing"))

    def _delete_selected_infected(self):
        items = self.infected_list.selectedItems()
        if not items:
            self.terminal.append_line(tr("infected.err_none_selected")); return
        reply = QMessageBox.question(self, tr("infected.confirm_delete_title"),
            tr("infected.confirm_delete_body", count=len(items)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        for item in items:
            fp = item.data(Qt.ItemDataRole.UserRole)
            if fp:
                try:
                    Path(fp).unlink()
                    self.terminal.append_line(tr("infected.deleted", path=fp))
                except Exception as ex:
                    self.terminal.append_line(tr("infected.delete_error", error=ex))
        self._refresh_infected_list()

    def _delete_all_infected(self):
        d = Path(self.infected_dir)
        if not d.exists():
            self.terminal.append_line(tr("infected.dir_missing")); return
        files = [f for f in d.rglob("*") if f.is_file()]
        if not files:
            self.terminal.append_line(tr("infected.empty")); return
        reply = QMessageBox.question(self, tr("infected.confirm_delete_all_title"),
            tr("infected.confirm_delete_all_body", count=len(files)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        for f in files:
            try: f.unlink()
            except Exception: pass
        self.terminal.append_line(tr("infected.deleted_all", count=len(files)))
        self._refresh_infected_list()
