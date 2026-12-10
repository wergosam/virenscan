#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab VERLAUF: Anzeige, Auswahl und Löschung vergangener Scan-Logs."""
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QTextEdit, QMessageBox, QSplitter,
)

from ..i18n import tr
from .. import theme as th


class HistoryTabMixin:
    """Erwartet self.history_list, self.history_view, self.terminal."""

    def _tab_history(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        hr = QHBoxLayout()
        hr.addWidget(QLabel(tr("history.label")))
        hr.addStretch()
        ref_h = QPushButton(tr("history.btn_refresh")); ref_h.clicked.connect(self._refresh_history)
        ref_h.setToolTip(tr("tip.history_refresh"))
        hr.addWidget(ref_h); lay.addLayout(hr)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(14)

        self.history_list = QListWidget()
        self.history_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.history_list.itemSelectionChanged.connect(self._on_history_selection_changed)
        self.history_list.setToolTip(tr("tip.history_list"))
        splitter.addWidget(self.history_list)

        self.history_view = QTextEdit(); self.history_view.setReadOnly(True)
        self.history_view.setToolTip(tr("tip.history_view"))
        self.history_view.setStyleSheet(
            f"background:{th.BG2}; color:{th.TEXT2}; font-size:11px; "
            f"font-family:{th.FONT}; border-radius:6px; padding:8px;")
        splitter.addWidget(self.history_view)

        splitter.setSizes([600, 400])   # oberer Teil grösser

        # Gripper-Symbol ins Handle einbauen
        handle = splitter.handle(1)
        h_lay = QHBoxLayout(handle); h_lay.setContentsMargins(0,0,0,0)
        grip = QLabel("• • • • •")
        grip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grip.setStyleSheet(f"color:{th.ACCENT_FG}; font-size:9px; letter-spacing:3px; background:transparent;")
        h_lay.addWidget(grip)
        lay.addWidget(splitter, stretch=1)

        btn_row = QHBoxLayout()
        del_log_btn = QPushButton(tr("history.btn_delete_selected"))
        del_log_btn.setObjectName("danger")
        del_log_btn.clicked.connect(self._delete_selected_log)
        del_all_log_btn = QPushButton(tr("history.btn_delete_all"))
        del_all_log_btn.setObjectName("danger")
        del_all_log_btn.clicked.connect(self._delete_all_logs)
        del_log_btn.setToolTip(tr("tip.history_delete_sel"))
        del_all_log_btn.setToolTip(tr("tip.history_delete_all"))
        btn_row.addWidget(del_log_btn); btn_row.addWidget(del_all_log_btn); btn_row.addStretch()
        lay.addLayout(btn_row)

        QTimer.singleShot(600, self._refresh_history)
        return w

    def _refresh_history(self):
        self.history_list.clear()
        log_dir = Path.home() / ".local" / "share"
        logs = sorted(log_dir.glob("virenscan_*.log"), reverse=True)
        if not logs:
            self.history_list.addItem(tr("history.empty"))
            return
        for log in logs[:50]:
            try:
                ts = datetime.fromtimestamp(log.stat().st_mtime)
                size = log.stat().st_size
                label = f"  {ts:%d.%m.%Y %H:%M}  —  {log.name}  [{size} Bytes]"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, str(log))
                self.history_list.addItem(item)
            except Exception:
                pass

    def _on_history_selection_changed(self):
        items = self.history_list.selectedItems()
        if not items:
            self.history_view.clear(); return
        if len(items) == 1:
            fp = items[0].data(Qt.ItemDataRole.UserRole)
            if not fp: return
            try:
                text = Path(fp).read_text(encoding="utf-8", errors="replace")
                self.history_view.setPlainText(text)
            except Exception as ex:
                self.history_view.setPlainText(tr("history.read_error", error=ex))
        else:
            parts = []
            for item in items:
                fp = item.data(Qt.ItemDataRole.UserRole)
                if not fp: continue
                try:
                    text = Path(fp).read_text(encoding="utf-8", errors="replace")
                    parts.append(f"{'═'*60}\n{Path(fp).name}\n{'═'*60}\n{text}")
                except Exception as ex:
                    parts.append(tr("history.read_error_file", path=fp, error=ex))
            self.history_view.setPlainText("\n\n".join(parts))

    def _delete_selected_log(self):
        items = self.history_list.selectedItems()
        if not items:
            self.terminal.append_line(tr("history.err_none_selected")); return
        reply = QMessageBox.question(self, tr("history.confirm_delete_title"),
            tr("history.confirm_delete_body", count=len(items)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        for item in items:
            fp = item.data(Qt.ItemDataRole.UserRole)
            if not fp: continue
            try:
                Path(fp).unlink()
                self.terminal.append_line(tr("history.log_deleted", name=Path(fp).name))
            except Exception as ex:
                self.terminal.append_line(tr("history.log_delete_error", error=ex))
        self._refresh_history()

    def _delete_all_logs(self):
        log_dir = Path.home() / ".local" / "share"
        logs = list(log_dir.glob("virenscan_*.log"))
        if not logs:
            self.terminal.append_line(tr("history.no_logs")); return
        reply = QMessageBox.question(self, tr("history.confirm_delete_all_title"),
            tr("history.confirm_delete_all_body", count=len(logs)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        for log in logs:
            try: log.unlink()
            except Exception: pass
        self.terminal.append_line(tr("history.all_deleted", count=len(logs)))
        self._refresh_history()
