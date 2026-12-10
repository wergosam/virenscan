# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Linux Virenscanner – ClamAV-basierte PyQt6-GUI.

Modulare Paketstruktur:
    config.py       – Konfigurationsverwaltung (~/.config/virenscan/config.json)
    i18n.py         – Übersetzungssystem (lang/de.json, lang/en.json)
    theme.py        – Design-Token & globales Stylesheet
    icons.py        – SVG-Icon-Hilfsfunktionen
    system_utils.py – Rechte-Eskalation, Pfad-Validierung, Log-Rotation, …
    distro.py       – Distributions-Erkennung & Paket-/Werkzeug-Tabellen
    workers.py      – QThread-Hintergrundarbeiter (Scan, Cache)
    dialogs.py       – SetupDialog, UsbSelectDialog
    widgets.py      – TerminalWidget
    cache_defs.py   – Cache-Verzeichnis-Definitionen
    quarantine.py   – Quarantäne (Metadaten, Rechte, Wiederherstellen)
    diagnose.py     – Diagnose-Bericht
    ui/             – MainWindow + ein Mixin-Modul je Tab
"""

__version__     = "2.0.0"
__author__      = "Jürg Rechsteiner"
__author_url__  = "https://computer-experte.ch"

