#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab HILFE: zeigt die mitgelieferte Bedienungsanleitung direkt in der App –
als Markdown gerendert, in der jeweils aktiven UI-Sprache (Deutsch/Englisch).
Die Quelltexte liegen in help/de.md bzw. help/en.md und werden auch für die
eigenständigen Dateien ANLEITUNG.md / MANUAL.md im Projekt-Root verwendet."""
from pathlib import Path

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QTextBrowser

from ..i18n import get_language

HELP_DIR = Path(__file__).resolve().parent.parent / "help"


class HelpTabMixin:
    def _tab_help(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w); lay.setContentsMargins(16, 16, 16, 16)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setReadOnly(True)

        lang = get_language()
        help_file = HELP_DIR / f"{lang}.md"
        if not help_file.exists():
            help_file = HELP_DIR / "de.md"
        try:
            text = help_file.read_text(encoding="utf-8")
        except Exception:
            text = "# Hilfe\n\nDie Hilfedatei konnte nicht gefunden werden."
        browser.setMarkdown(text)

        lay.addWidget(browser)
        return w
