#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Kommandozeile (ohne Qt, daher testbar).

    virenscanner                      normal starten
    virenscanner PFAD...              starten, SCAN-Tab öffnen, Pfad eintragen
    virenscanner --scan PFAD...       zusätzlich sofort scannen (Dateimanager-Menü)
    virenscanner --scan -- -komisch   "--" beendet die Optionen (Dateinamen mit "-")
    virenscanner --headless-scan PFAD...   Scan ohne Fenster (geplante Scans)
    virenscanner --install-integration | --remove-integration | --version

Dateimanager übergeben Pfade je nach Programm als "file://"-Adressen oder als
normale Pfade; beides wird akzeptiert. Entfernte Adressen (smb://, sftp://, …)
werden abgelehnt, weil ClamAV nur lokale Dateien lesen kann.
"""
from __future__ import annotations

import argparse
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlparse

# Qt-Optionen mit einem Wert (-platform offscreen); sie gehören nicht uns.
QT_OPTIONS_WITH_VALUE = {
    "-platform", "-platformtheme", "-style", "-stylesheet", "-display", "-geometry",
    "-qwindowgeometry", "-qwindowtitle", "-qwindowicon", "-session", "-title",
    "-platformpluginpath", "-plugin", "-graphicssystem", "-qmljsdebugger",
}


@dataclass
class CliRequest:
    paths: list[str] = field(default_factory=list)       # gültige, absolute Pfade
    errors: list[tuple[str, str]] = field(default_factory=list)   # (Schlüssel, Argument)
    scan: bool = False
    version: bool = False
    install_integration: bool = False
    remove_integration: bool = False
    headless: bool = False


def split_qt_args(argv: list[str]) -> tuple[list[str], list[str]]:
    """Trennt Qt-eigene Optionen (einfacher Bindestrich, z. B. -platform xcb) ab.
    Unsere Optionen beginnen mit zwei Strichen; "--" beendet die Suche."""
    ours: list[str] = []
    qt: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--":
            ours.extend(argv[i:])
            break
        if arg.startswith("-") and not arg.startswith("--") and len(arg) > 2:
            qt.append(arg)
            if arg in QT_OPTIONS_WITH_VALUE and i + 1 < len(argv):
                i += 1
                qt.append(argv[i])
        else:
            ours.append(arg)
        i += 1
    return ours, qt


def normalize_path(arg: str, cwd: str | None = None) -> tuple[str | None, str | None]:
    """Argument -> (absoluter Pfad, None) oder (None, Fehlerschlüssel)."""
    value = arg.strip()
    if not value:
        return None, "cli.err_empty"
    parsed = urlparse(value)
    if len(parsed.scheme) > 1 and "://" in value:         # "C:\…" (1 Buchstabe) ist kein Schema
        if parsed.scheme == "file" and parsed.netloc in ("", "localhost"):
            value = unquote(parsed.path)
        else:
            return None, "cli.err_remote"
    path = Path(os.path.expanduser(value))
    if not path.is_absolute():
        path = Path(cwd or os.getcwd()) / path
    path = Path(os.path.normpath(path))
    if not path.exists():
        return None, "cli.err_not_found"
    return str(path), None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="virenscanner",
        description="Virus scanner front end for ClamAV. Without options the program just starts.",
        epilog="Options that start with a single dash (-platform, -style, …) are passed on to Qt.")
    p.add_argument("paths", nargs="*", metavar="PATH", help="files or folders to scan (shown in the SCAN tab)")
    p.add_argument("--scan", action="store_true", help="start scanning the given paths immediately")
    p.add_argument("--version", action="store_true", help="print the version and exit")
    p.add_argument("--headless-scan", action="store_true",
                   help="scan the given paths without a window (used by scheduled scans)")
    p.add_argument("--install-integration", action="store_true",
                   help="add 'Scan with Virus Scanner' to the context menu of installed file managers")
    p.add_argument("--remove-integration", action="store_true", help="remove those context menu entries")
    return p


def parse_args(argv: list[str], cwd: str | None = None) -> CliRequest:
    """Wertet unsere Optionen aus (Qt-Optionen vorher mit split_qt_args abtrennen).
    Beendet das Programm bei --help oder ungültigen Optionen (argparse)."""
    ns = build_parser().parse_args(argv)
    req = CliRequest(scan=ns.scan, version=ns.version,
                     install_integration=ns.install_integration,
                     remove_integration=ns.remove_integration, headless=ns.headless_scan)
    seen: set[str] = set()
    for raw in ns.paths:
        path, err = normalize_path(raw, cwd)
        if err:
            req.errors.append((err, raw))
        elif path not in seen:
            seen.add(path)
            req.paths.append(path)
    return req


def run_non_gui(req: CliRequest, argv0: str | None = None, out=print) -> int | None:
    """Erledigt Optionen, die ohne Fenster auskommen. Rückgabe: Exit-Code oder
    None, wenn die Oberfläche gestartet werden soll."""
    from . import __version__, integration
    from .i18n import tr
    if req.version:
        out(f"virenscanner {__version__}")
        return 0
    if req.headless:
        from .headless import run_headless_scan
        for key, arg in req.errors:
            out(tr(key, path=arg))
        return run_headless_scan(req.paths, out=out)
    if req.install_integration:
        try:
            done = integration.install(integration.default_exec_argv(argv0), tr("integration.menu_label"))
        except OSError as ex:
            out(tr("integration.error", error=ex))
            return 1
        if not done:
            out(tr("integration.none_found"))
            return 1
        out(tr("integration.installed", managers=", ".join(t.name for t, _ in done)))
        for _, path in done:
            out(f"  {path}")
        out(tr("integration.restart_hint"))
        return 0
    if req.remove_integration:
        try:
            removed = integration.remove()
        except OSError as ex:
            out(tr("integration.error", error=ex))
            return 1
        out(tr("integration.removed", count=len(removed)) if removed else tr("integration.nothing_to_remove"))
        for path in removed:
            out(f"  {path}")
        return 0
    return None
