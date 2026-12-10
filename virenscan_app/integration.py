#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Rechtsklick-Menü der Dateimanager (ohne Qt, daher testbar).

Legt für die installierten Dateimanager einen Eintrag "Mit Virenscanner prüfen" an:

    Dolphin (KDE)     Service-Menü   ~/.local/share/kio/servicemenus/
    Nemo (Cinnamon)  Nemo-Action    ~/.local/share/nemo/actions/
    Nautilus (GNOME) Skript         ~/.local/share/nautilus/scripts/
    Caja (MATE)      Skript         ~/.config/caja/scripts/

Die Vorlagen liegen in resources/filemanager/ (Platzhalter @EXEC@ = Startbefehl).
Für Thunar und andere: Benutzerdefinierte Aktion mit "virenscanner --scan %F".
"""
from __future__ import annotations

import os
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from .system_utils import _desktop_exec_quote

TEMPLATE_DIR = Path(__file__).resolve().parent / "resources" / "filemanager"
# Dateinamen der Skripte = Menütext; beide Sprachen, damit beim Entfernen nichts übrig bleibt.
LABELS = ("Mit Virenscanner prüfen", "Scan with Virus Scanner")


def _data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def _double_quote(arg: str) -> str:
    """Anführungszeichen im Stil von Nemo-Actions (Quote=double)."""
    if arg and not any(c in arg for c in ' \t"\'\\$`'):
        return arg
    return '"' + "".join("\\" + c if c in '"\\$`' else c for c in arg) + '"'


@dataclass(frozen=True)
class Target:
    key: str
    name: str
    binary: str          # Programm, an dem man die Installation erkennt
    template: str
    quote: str           # "desktop" | "double" | "sh"
    executable: bool

    def dest(self, label: str) -> Path:
        if self.key == "dolphin":
            return _data_home() / "kio" / "servicemenus" / "virenscanner-scan.desktop"
        if self.key == "nemo":
            return _data_home() / "nemo" / "actions" / "virenscanner.nemo_action"
        if self.key == "nautilus":
            return _data_home() / "nautilus" / "scripts" / label
        return _config_home() / "caja" / "scripts" / label           # caja


TARGETS = (
    Target("dolphin",  "Dolphin",  "dolphin",  "dolphin.desktop.in",   "desktop", True),
    Target("nemo",     "Nemo",     "nemo",     "nemo.nemo_action.in",  "double",  False),
    Target("nautilus", "Nautilus", "nautilus", "nautilus-script.in",   "sh",      True),
    Target("caja",     "Caja",     "caja",     "nautilus-script.in",   "sh",      True),
)


def default_exec_argv(argv0: str | None = None) -> list[str]:
    """Startbefehl für die Menüeinträge: der installierte Befehl "virenscanner",
    sonst Python + das Startskript, mit dem das Programm gerade läuft."""
    found = shutil.which("virenscanner")
    if found:
        return [found]
    script = Path(argv0 or sys.argv[0]).resolve()
    if script.is_file():
        return [sys.executable, str(script)]
    return ["virenscanner"]


def _quote_argv(argv: list[str], style: str) -> str:
    if style == "desktop":
        return " ".join(_desktop_exec_quote(a) for a in argv)
    if style == "double":
        return " ".join(_double_quote(a) for a in argv)
    return shlex.join(argv)


def render(target: Target, exec_argv: list[str]) -> str:
    text = (TEMPLATE_DIR / target.template).read_text(encoding="utf-8")
    return text.replace("@EXEC@", _quote_argv(exec_argv, target.quote))


def detected_targets() -> list[Target]:
    """Dateimanager, die auf diesem System installiert sind."""
    return [t for t in TARGETS if shutil.which(t.binary)]


def install(exec_argv: list[str], label: str, targets: list[Target] | None = None) -> list[tuple[Target, Path]]:
    """Legt die Einträge an (überschreibt eigene frühere). Ohne ``targets`` nur für
    erkannte Dateimanager. Rückgabe: [(Dateimanager, Datei)]."""
    done = []
    for target in (detected_targets() if targets is None else targets):
        dest = target.dest(label)
        dest.parent.mkdir(parents=True, exist_ok=True)
        for old in LABELS:                       # Skript aus früherer Sprache ersetzen
            if target.key in ("nautilus", "caja") and old != label:
                try:
                    target.dest(old).unlink()
                except OSError:
                    pass
        dest.write_text(render(target, exec_argv), encoding="utf-8")
        os.chmod(dest, 0o755 if target.executable else 0o644)
        done.append((target, dest))
    return done


def remove() -> list[Path]:
    """Entfernt alle von uns angelegten Einträge (unabhängig davon, ob der
    Dateimanager noch installiert ist)."""
    removed = []
    for target in TARGETS:
        for label in LABELS:
            path = target.dest(label)
            if path.is_file():
                path.unlink()
                if path not in removed:
                    removed.append(path)
    return removed
