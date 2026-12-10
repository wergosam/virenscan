#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab WHITELIST: Pfade/Dateien die beim Scan ignoriert werden.
Wird als ~/.config/virenscan/whitelist.txt gespeichert und per
--exclude-dir / --exclude an clamscan übergeben."""
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QLineEdit, QFileDialog, QListWidget, QListWidgetItem, QMessageBox,
)

from ..i18n import tr
from .. import theme as th
from ..icons import apply_browse_icon
from ..system_utils import _whitelist_exclude_flags
from ..config import save_config
from ..exclusions import classify_entry
from .. import exclusions as ex


class WhitelistTabMixin:
    """Erwartet self.whitelist_widget, self.whitelist_input, self.terminal."""

    def _tab_whitelist(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        info = QLabel(tr("whitelist.info"))
        info.setStyleSheet(f"font-size:12px; color:{th.TEXT3}; background:{th.BG3}; "
                           f"border-radius:6px; padding:10px;")
        info.setWordWrap(True); lay.addWidget(info)

        self.whitelist_widget = QListWidget()
        self.whitelist_widget.setToolTip(tr("tip.wl_list"))
        lay.addWidget(self.whitelist_widget, stretch=1)

        add_row = QHBoxLayout()
        self.whitelist_input = QLineEdit()
        self.whitelist_input.setPlaceholderText(tr("whitelist.input_placeholder"))
        self.whitelist_input.returnPressed.connect(self._whitelist_add)
        self.whitelist_input.setToolTip(tr("tip.wl_input"))
        browse_btn = QPushButton(); browse_btn.setObjectName("browse"); browse_btn.setFixedSize(44, 44)
        apply_browse_icon(browse_btn, icon_size=35)
        browse_btn.clicked.connect(self._whitelist_browse)
        browse_btn.setToolTip(tr("tip.wl_browse"))
        add_btn = QPushButton(tr("whitelist.btn_add")); add_btn.setFixedWidth(130)
        add_btn.clicked.connect(self._whitelist_add)
        add_btn.setToolTip(tr("tip.wl_add"))
        add_row.addWidget(self.whitelist_input); add_row.addWidget(browse_btn); add_row.addWidget(add_btn)
        lay.addLayout(add_row)

        btn_row = QHBoxLayout()
        del_btn = QPushButton(tr("whitelist.btn_remove")); del_btn.setObjectName("danger")
        del_btn.clicked.connect(self._whitelist_remove)
        clr_btn = QPushButton(tr("whitelist.btn_clear")); clr_btn.setObjectName("danger")
        clr_btn.clicked.connect(self._whitelist_clear)
        del_btn.setToolTip(tr("tip.wl_remove"))
        clr_btn.setToolTip(tr("tip.wl_clear"))
        btn_row.addStretch(); btn_row.addWidget(del_btn); btn_row.addWidget(clr_btn)
        lay.addLayout(btn_row)

        # ── Ordnernamen, die überall übersprungen werden ──────
        grp = QGroupBox(tr("exclusions.group"))
        gl = QVBoxLayout(grp); gl.setContentsMargins(12, 16, 12, 12); gl.setSpacing(8)
        ex_info = QLabel(tr("exclusions.info"))
        ex_info.setWordWrap(True); ex_info.setStyleSheet(f"font-size:12px; color:{th.TEXT3};")
        gl.addWidget(ex_info)
        self.exclude_list = QListWidget()
        self.exclude_list.setMinimumHeight(120); self.exclude_list.setMaximumHeight(190)
        self.exclude_list.setToolTip(tr("tip.ex_list"))
        self.exclude_list.itemChanged.connect(self._exclusion_toggled)
        gl.addWidget(self.exclude_list)
        ex_row = QHBoxLayout()
        self.exclude_input = QLineEdit()
        self.exclude_input.setPlaceholderText(tr("exclusions.placeholder"))
        self.exclude_input.setToolTip(tr("tip.ex_input"))
        self.exclude_input.returnPressed.connect(self._exclusion_add)
        ex_add = QPushButton(tr("exclusions.btn_add")); ex_add.setFixedWidth(130)
        ex_add.clicked.connect(self._exclusion_add); ex_add.setToolTip(tr("tip.ex_add"))
        ex_del = QPushButton(tr("exclusions.btn_remove")); ex_del.setObjectName("danger")
        ex_del.clicked.connect(self._exclusion_remove); ex_del.setToolTip(tr("tip.ex_remove"))
        ex_row.addWidget(self.exclude_input); ex_row.addWidget(ex_add); ex_row.addWidget(ex_del)
        gl.addLayout(ex_row)
        lay.addWidget(grp)

        self._whitelist_load()
        self._exclusions_load()
        return w

    def _whitelist_path(self) -> Path:
        return Path.home() / ".config" / "virenscan" / "whitelist.txt"

    def _whitelist_load(self):
        self.whitelist_widget.clear()
        p = self._whitelist_path()
        if not p.exists(): return
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line:
                    self._whitelist_append(line)
        except Exception:
            pass

    def _whitelist_append(self, entry: str) -> None:
        """Eintrag anzeigen; der Tooltip nennt die Art (Ordner, Datei, Muster), ein
        nicht mehr vorhandener Pfad wird abgeblendet."""
        item = QListWidgetItem(entry)
        info = classify_entry(entry)
        item.setToolTip(tr(f"exclusions.kind_{info.kind}", entry=entry))
        if info.kind in ("missing", "invalid"):
            item.setForeground(QColor(th.TEXT4))
        self.whitelist_widget.addItem(item)

    def _whitelist_save(self):
        p = self._whitelist_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        entries = [self.whitelist_widget.item(i).text()
                   for i in range(self.whitelist_widget.count())]
        try:
            p.write_text("\n".join(entries) + "\n", encoding="utf-8")
        except Exception as ex:
            self.terminal.append_line(tr("whitelist.save_error", error=ex))

    def _whitelist_add(self):
        entry = self.whitelist_input.text().strip()
        if not entry: return
        info = classify_entry(entry)
        if info.kind == "invalid":
            self.terminal.append_line(tr(info.error, entry=entry)); return
        existing = [self.whitelist_widget.item(i).text()
                    for i in range(self.whitelist_widget.count())]
        if entry in existing:
            self.terminal.append_line(tr("whitelist.already_exists", entry=entry)); return
        self._whitelist_append(entry)
        self.whitelist_input.clear()
        self._whitelist_save()
        self.terminal.append_line(tr("whitelist.added", entry=entry))
        if info.kind == "missing":
            self.terminal.append_line(tr("exclusions.warn_missing", entry=entry))

    def _whitelist_add_path(self, entry: str) -> bool:
        """Fügt einen Pfad hinzu (z. B. nach dem Wiederherstellen eines Fehlalarms)."""
        entry = entry.strip()
        if not entry:
            return False
        existing = [self.whitelist_widget.item(i).text()
                    for i in range(self.whitelist_widget.count())]
        if entry in existing:
            return False
        self._whitelist_append(entry)
        self._whitelist_save()
        self.terminal.append_line(tr("whitelist.added", entry=entry))
        return True

    def _whitelist_browse(self):
        dialog = QFileDialog(self, tr("whitelist.dialog_add_folder"), str(Path.home()))
        dialog.setFileMode(QFileDialog.FileMode.Directory)
        dialog.setOption(QFileDialog.Option.ShowDirsOnly, True)
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        dialog.setViewMode(QFileDialog.ViewMode.Detail)
        if dialog.exec():
            selected = dialog.selectedFiles()
            if selected:
                self.whitelist_input.setText(selected[0])

    def _whitelist_remove(self):
        row = self.whitelist_widget.currentRow()
        if row < 0: return
        entry = self.whitelist_widget.item(row).text()
        self.whitelist_widget.takeItem(row)
        self._whitelist_save()
        self.terminal.append_line(tr("whitelist.removed", entry=entry))

    def _whitelist_clear(self):
        if self.whitelist_widget.count() == 0: return
        reply = QMessageBox.question(self, tr("whitelist.confirm_clear_title"),
            tr("whitelist.confirm_clear_body"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return
        self.whitelist_widget.clear()
        self._whitelist_save()
        self.terminal.append_line(tr("whitelist.cleared"))

    def _whitelist_flags(self) -> list[str]:
        """Gibt --exclude-dir / --exclude Flags für clamscan zurück."""
        p = self._whitelist_path()
        if not p.exists(): return []
        try:
            return _whitelist_exclude_flags(p.read_text(encoding="utf-8").splitlines())
        except Exception:
            return []

    # ── Ordnernamen überall überspringen ─────────────────────

    def _exclusions_load(self):
        """Liste füllen: Haken = wird übersprungen. Eingebaute und eigene Namen."""
        self._exclusions_loading = True
        self.exclude_list.clear()
        off = ex.disabled_names(self.config)
        custom = set(ex.custom_names(self.config))
        for name in ex.all_names(self.config):
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            item.setCheckState(Qt.CheckState.Unchecked if name in off else Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, "custom" if name in custom else "builtin")
            item.setToolTip(tr("exclusions.item_custom" if name in custom else "exclusions.item_builtin", name=name))
            self.exclude_list.addItem(item)
        self._exclusions_loading = False

    def _exclusion_toggled(self, item):
        if getattr(self, "_exclusions_loading", False):
            return
        enabled = item.checkState() == Qt.CheckState.Checked
        ex.set_enabled(self.config, item.text(), enabled)
        save_config(self.config)
        self.terminal.append_line(tr("exclusions.on" if enabled else "exclusions.off", name=item.text()))

    def _exclusion_add(self):
        name, err = ex.add_custom(self.config, self.exclude_input.text())
        if err:
            if self.exclude_input.text().strip():
                self.terminal.append_line(tr(err, name=self.exclude_input.text().strip()))
            return
        save_config(self.config)
        self.exclude_input.clear()
        self._exclusions_load()
        self.terminal.append_line(tr("exclusions.added", name=name))

    def _exclusion_remove(self):
        item = self.exclude_list.currentItem()
        if item is None:
            return
        if item.data(Qt.ItemDataRole.UserRole) != "custom":
            self.terminal.append_line(tr("exclusions.err_builtin", name=item.text())); return
        if ex.remove_custom(self.config, item.text()):
            save_config(self.config)
            self._exclusions_load()
            self.terminal.append_line(tr("exclusions.removed", name=item.text()))
