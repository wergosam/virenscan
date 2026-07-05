#!/usr/bin/env python3
"""Tab WHITELIST: Pfade/Dateien die beim Scan ignoriert werden.
Wird als ~/.config/virenscan/whitelist.txt gespeichert und per
--exclude-dir / --exclude an clamscan übergeben."""
from pathlib import Path

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QFileDialog, QListWidget, QMessageBox,
)

from ..i18n import tr
from ..theme import TEXT3, BG3
from ..icons import apply_browse_icon


class WhitelistTabMixin:
    """Erwartet self.whitelist_widget, self.whitelist_input, self.terminal."""

    def _tab_whitelist(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        info = QLabel(tr("whitelist.info"))
        info.setStyleSheet(f"font-size:12px; color:{TEXT3}; background:{BG3}; "
                           f"border-radius:6px; padding:10px;")
        info.setWordWrap(True); lay.addWidget(info)

        self.whitelist_widget = QListWidget()
        lay.addWidget(self.whitelist_widget, stretch=1)

        add_row = QHBoxLayout()
        self.whitelist_input = QLineEdit()
        self.whitelist_input.setPlaceholderText(tr("whitelist.input_placeholder"))
        self.whitelist_input.returnPressed.connect(self._whitelist_add)
        browse_btn = QPushButton(); browse_btn.setObjectName("browse"); browse_btn.setFixedSize(44, 44)
        apply_browse_icon(browse_btn, icon_size=35)
        browse_btn.clicked.connect(self._whitelist_browse)
        add_btn = QPushButton(tr("whitelist.btn_add")); add_btn.setFixedWidth(130)
        add_btn.clicked.connect(self._whitelist_add)
        add_row.addWidget(self.whitelist_input); add_row.addWidget(browse_btn); add_row.addWidget(add_btn)
        lay.addLayout(add_row)

        btn_row = QHBoxLayout()
        del_btn = QPushButton(tr("whitelist.btn_remove")); del_btn.setObjectName("danger")
        del_btn.clicked.connect(self._whitelist_remove)
        clr_btn = QPushButton(tr("whitelist.btn_clear")); clr_btn.setObjectName("danger")
        clr_btn.clicked.connect(self._whitelist_clear)
        btn_row.addStretch(); btn_row.addWidget(del_btn); btn_row.addWidget(clr_btn)
        lay.addLayout(btn_row)

        self._whitelist_load()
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
                    self.whitelist_widget.addItem(line)
        except Exception:
            pass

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
        existing = [self.whitelist_widget.item(i).text()
                    for i in range(self.whitelist_widget.count())]
        if entry in existing:
            self.terminal.append_line(tr("whitelist.already_exists", entry=entry)); return
        self.whitelist_widget.addItem(entry)
        self.whitelist_input.clear()
        self._whitelist_save()
        self.terminal.append_line(tr("whitelist.added", entry=entry))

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
        flags = []
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                entry = line.strip()
                if not entry: continue
                resolved = Path(entry).expanduser().resolve()
                if resolved.is_dir():
                    flags.append(f"--exclude-dir={resolved}")
                else:
                    flags.append(f"--exclude={entry}")
        except Exception:
            pass
        return flags
