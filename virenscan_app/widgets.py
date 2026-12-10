#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Wiederverwendbare kleine Widgets."""
from PyQt6.QtWidgets import QTextEdit
from PyQt6.QtGui import QTextCursor

from .i18n import tr
from . import theme as th


class TerminalWidget(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)

    def append_line(self, text: str):
        upper = text.upper()
        # Schlüsselwörter bewusst zweisprachig (DE/EN), da ClamAV selbst
        # immer englische Ausgaben liefert (OK/FOUND/ERROR), unsere eigenen
        # Statuszeilen aber je nach UI-Sprache Deutsch oder Englisch sind.
        if any(k in upper for k in ["FOUND","INFIZIERT","INFECTED","VIRUS"]):
            color = th.DANGER
        elif any(k in upper for k in ["ERROR","FEHLER","[!]"]):
            color = th.WARN
        elif any(k in upper for k in ["✓","CLEAN","SAUBER","UPDATED","OK"]):
            color = th.OK_TEXT
        elif text.startswith("═") or text.startswith("─"):
            color = th.OK_TEXT
        else:
            color = th.TERMINAL_NEUTRAL

        esc = (text.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;"))
        self.append(f'<span style="color:{color}">{esc}</span>')
        self.moveCursor(QTextCursor.MoveOperation.End)

    def clear_log(self):
        self.clear()
        self.append_line("─" * 60)
        self.append_line(tr("terminal.ready"))
        self.append_line("─" * 60)
