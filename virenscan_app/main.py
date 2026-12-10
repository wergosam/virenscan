#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Einstiegspunkt des Linux Virenscanners."""
import sys
from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from .cli import parse_args, split_qt_args, run_non_gui
from .config import load_config
from .i18n import set_language, tr
from . import theme
from .distro import detect_distro, check_tools
from .dialogs import SetupDialog
from .ui import MainWindow


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    # Qt-eigene Optionen (-platform …) abtrennen, den Rest wertet cli.py aus
    own_args, qt_args = split_qt_args(argv[1:])
    request = parse_args(own_args)

    # Gespeicherte Sprache VOR dem Aufbau der Oberfläche laden, damit
    # bereits die Ersteinrichtung (SetupDialog) in der richtigen Sprache ist.
    cfg = load_config()
    set_language(cfg.get("language", "de"))

    code = run_non_gui(request, argv[0])        # --version, --install-integration, …
    if code is not None:
        sys.exit(code)

    distro      = detect_distro()
    tool_status = check_tools()
    missing     = [t for t, info in tool_status.items() if not info["found"] and info["required"]]

    app = QApplication([argv[0], *qt_args])
    theme.apply_to_app(app, cfg.get("theme", "auto"))     # Hell/Dunkel nach Einstellung bzw. Desktop
    app.setApplicationName(tr("app.window_title"))
    # Zuordnung zur .desktop-Datei (Wayland: Icon/Gruppierung in der Taskleiste)
    QApplication.setDesktopFileName("virenscanner")
    icon_file = Path(__file__).resolve().parent / "resources" / "virenscanner.svg"
    app.setWindowIcon(QIcon.fromTheme("virenscanner", QIcon(str(icon_file))))

    win = MainWindow()

    def present():
        win.show()
        if request.paths or request.errors:
            # erst nach dem Aufbau des Fensters: SCAN-Tab öffnen, optional sofort scannen
            QTimer.singleShot(0, lambda: win.apply_cli_request(request))

    if missing:
        setup = SetupDialog(distro, tool_status)
        setup.setup_done.connect(present)
        setup.show()
    else:
        present()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
