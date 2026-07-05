#!/usr/bin/env python3
"""Einstiegspunkt des Linux Virenscanners."""
import sys

from PyQt6.QtWidgets import QApplication

from .config import load_config
from .i18n import set_language, tr
from .theme import STYLESHEET
from .distro import detect_distro, check_tools
from .dialogs import SetupDialog
from .ui import MainWindow


def main():
    # Gespeicherte Sprache VOR dem Aufbau der Oberfläche laden, damit
    # bereits die Ersteinrichtung (SetupDialog) in der richtigen Sprache ist.
    cfg = load_config()
    set_language(cfg.get("language", "de"))

    distro      = detect_distro()
    tool_status = check_tools()
    missing     = [t for t, info in tool_status.items() if not info["found"] and info["required"]]

    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    app.setApplicationName(tr("app.window_title"))

    if missing:
        setup = SetupDialog(distro, tool_status)
        win   = MainWindow()
        setup.setup_done.connect(win.show)
        setup.show()
    else:
        win = MainWindow()
        win.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
