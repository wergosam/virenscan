#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab QUARANTÄNE: Anzeige, Wiederherstellen und Löschen verschobener Dateien."""
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QMessageBox, QFileDialog,
)

from ..i18n import tr
from .. import theme as th
from ..quarantine import QuarantineStore


def _fmt_size(size: int) -> str:
    return f"{size/1024:.1f} KB" if size < 1_048_576 else f"{size/1_048_576:.1f} MB"


class InfectedTabMixin:
    """Erwartet self.infected_list, self.infected_dir, self.terminal."""

    def _store(self) -> QuarantineStore:
        return QuarantineStore(self.infected_dir)

    def _tab_infected(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        info = QLabel(tr("infected.info", path=self.infected_dir))
        info.setStyleSheet(f"font-size:12px; color:{th.TEXT3}; padding:8px; background:{th.BG3}; "
                           f"border-radius:6px;")
        info.setWordWrap(True); lay.addWidget(info)

        self.infected_list = QListWidget()
        self.infected_list.setMinimumHeight(200)
        self.infected_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.infected_list.setToolTip(tr("tip.infected_list"))
        lay.addWidget(self.infected_list, stretch=1)

        br = QHBoxLayout()
        ref_btn = QPushButton(tr("infected.btn_refresh"))
        ref_btn.clicked.connect(self._refresh_infected_list)
        open_btn = QPushButton(tr("infected.btn_open_folder"))
        open_btn.clicked.connect(self._open_infected_dir)
        rest_btn = QPushButton(tr("infected.btn_restore"))
        rest_btn.clicked.connect(lambda: self._restore_selected(False))
        rest_to_btn = QPushButton(tr("infected.btn_restore_to"))
        rest_to_btn.clicked.connect(lambda: self._restore_selected(True))
        del_sel = QPushButton(tr("infected.btn_delete_selected")); del_sel.setObjectName("danger")
        del_sel.clicked.connect(self._delete_selected_infected)
        del_all = QPushButton(tr("infected.btn_delete_all")); del_all.setObjectName("danger")
        del_all.clicked.connect(self._delete_all_infected)
        ref_btn.setToolTip(tr("tip.infected_refresh"))
        open_btn.setToolTip(tr("tip.infected_open"))
        rest_btn.setToolTip(tr("tip.infected_restore"))
        rest_to_btn.setToolTip(tr("tip.infected_restore_to"))
        del_sel.setToolTip(tr("tip.infected_delete_sel"))
        del_all.setToolTip(tr("tip.infected_delete_all"))
        br.addWidget(ref_btn); br.addWidget(open_btn); br.addStretch()
        br.addWidget(rest_btn); br.addWidget(rest_to_btn)
        lay.addLayout(br)
        br2 = QHBoxLayout(); br2.addStretch()
        br2.addWidget(del_sel); br2.addWidget(del_all)
        lay.addLayout(br2)

        QTimer.singleShot(400, self._refresh_infected_list)
        return w

    def _refresh_infected_list(self):
        self.infected_list.clear()
        d = Path(self.infected_dir)
        if not d.exists():
            self.infected_list.addItem(tr("infected.empty_not_created"))
            return
        entries = self._store().list_entries()
        if not entries:
            self.infected_list.addItem(tr("infected.empty_clean"))
            return
        for e in entries:
            sig = e["signature"] or "?"
            origin = e["original"] or tr("infected.origin_unknown")
            item = QListWidgetItem(
                f"  {Path(e['name']).name}  [{_fmt_size(e['size'])}]  —  {sig}  ←  {origin}")
            item.setData(Qt.ItemDataRole.UserRole, e["name"])
            item.setToolTip(tr("infected.item_tooltip", sig=sig, origin=origin,
                               time=e["time"].replace("T", " "), size=_fmt_size(e["size"]),
                               sha=e["sha256"] or "—"))
            item.setForeground(QColor(th.ACCENT_FG))
            self.infected_list.addItem(item)

    def _open_infected_dir(self):
        d = Path(self.infected_dir)
        d.mkdir(parents=True, exist_ok=True)
        if shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", str(d)])
        else:
            self.terminal.append_line(tr("infected.xdg_open_missing"))

    def _selected_names(self) -> list[str]:
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.infected_list.selectedItems()
                if i.data(Qt.ItemDataRole.UserRole)]

    def _restore_selected(self, choose_target: bool):
        names = self._selected_names()
        if not names:
            self.terminal.append_line(tr("infected.err_none_selected")); return
        reply = QMessageBox.question(self, tr("infected.confirm_restore_title"),
            tr("infected.confirm_restore_body", count=len(names)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return

        target = None
        if choose_target:
            chosen = QFileDialog.getExistingDirectory(
                self, tr("infected.dialog_restore_to"), str(Path.home()))
            if not chosen: return
            target = Path(chosen)

        store, restored = self._store(), []
        for name in names:
            try:
                restored.append(store.restore(name, target))
                self.terminal.append_line(tr("infected.restored", path=restored[-1]))
            except FileExistsError as ex:
                self.terminal.append_line(tr("infected.restore_exists", path=ex))
            except LookupError:
                self.terminal.append_line(tr("infected.restore_unknown_origin", name=name))
            except Exception as ex:
                self.terminal.append_line(tr("infected.restore_error", error=ex))
        self._refresh_infected_list()

        if restored:
            ask = QMessageBox.question(self, tr("infected.ask_whitelist_title"),
                tr("infected.ask_whitelist_body", count=len(restored)),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ask == QMessageBox.StandardButton.Yes:
                for p in restored:
                    self._whitelist_add_path(str(p))

    def _delete_selected_infected(self):
        names = self._selected_names()
        if not names:
            self.terminal.append_line(tr("infected.err_none_selected")); return
        reply = QMessageBox.question(self, tr("infected.confirm_delete_title"),
            tr("infected.confirm_delete_body", count=len(names)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        store = self._store()
        for name in names:
            try:
                store.delete(name)
                self.terminal.append_line(tr("infected.deleted", path=name))
            except Exception as ex:
                self.terminal.append_line(tr("infected.delete_error", error=ex))
        self._refresh_infected_list()

    def _delete_all_infected(self):
        d = Path(self.infected_dir)
        if not d.exists():
            self.terminal.append_line(tr("infected.dir_missing")); return
        count = len(self._store().list_entries())
        if not count:
            self.terminal.append_line(tr("infected.empty")); return
        reply = QMessageBox.question(self, tr("infected.confirm_delete_all_title"),
            tr("infected.confirm_delete_all_body", count=count),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        deleted = self._store().delete_all()
        self.terminal.append_line(tr("infected.deleted_all", count=deleted))
        self._refresh_infected_list()
