#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Ausschlüsse beim Scan (ohne Qt, daher testbar).

Zwei Arten:
  * Ordnernamen, die überall übersprungen werden (z. B. node_modules, .git).
    Eingebaut sind die Namen aus system_utils._STATIC_EXCLUDES; jeder lässt sich
    abschalten, eigene kommen dazu. Gespeichert in der Konfiguration:
        exclude_disabled  – abgeschaltete Namen (eingebaute und eigene)
        exclude_custom    – eigene Namen
  * Whitelist: einzelne Pfade/Muster (siehe system_utils._whitelist_exclude_flags).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .system_utils import _STATIC_EXCLUDES, _exclude_dir_name_regex

CONFIG_DISABLED = "exclude_disabled"
CONFIG_CUSTOM = "exclude_custom"
BUILTIN_NAMES: tuple[str, ...] = tuple(_STATIC_EXCLUDES)
MAX_NAME_LENGTH = 100
_REGEX_META = set("\\^$*+?()[]{}|")


# ──────────────────────────────────────────────────────────────
# Ordnernamen
# ──────────────────────────────────────────────────────────────

def validate_name(text) -> tuple[str | None, str | None]:
    """Prüft einen Ordnernamen. Rückgabe: (bereinigter Name, None) oder (None, Fehlerschlüssel)."""
    if not isinstance(text, str):
        return None, "exclusions.err_name"
    name = text.strip().rstrip("/")
    if not name:
        return None, "exclusions.err_empty"
    if len(name) > MAX_NAME_LENGTH:
        return None, "exclusions.err_long"
    if "*" in name or "?" in name:
        return None, "exclusions.err_wildcard"
    if name.startswith("/") or name == "." or ".." in name.split("/") or "\0" in name or "\n" in name or "\r" in name:
        return None, "exclusions.err_name"
    return name, None


def clean_names(raw) -> list[str]:
    """Liste aus der Konfiguration -> gültige, eindeutige Namen (Reihenfolge bleibt)."""
    out: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        name, err = validate_name(item)
        if name and name not in out:
            out.append(name)
    return out


def disabled_names(cfg: dict) -> set[str]:
    return set(clean_names(cfg.get(CONFIG_DISABLED)))


def custom_names(cfg: dict) -> list[str]:
    return [n for n in clean_names(cfg.get(CONFIG_CUSTOM)) if n not in BUILTIN_NAMES]


def all_names(cfg: dict) -> list[str]:
    """Eingebaute + eigene Namen (für die Anzeige)."""
    return list(BUILTIN_NAMES) + custom_names(cfg)


def active_names(cfg: dict) -> list[str]:
    off = disabled_names(cfg)
    return [n for n in all_names(cfg) if n not in off]


def exclude_flags(cfg: dict | None = None) -> list[str]:
    """--exclude-dir-Optionen für alle aktiven Ordnernamen. Die Namen werden maskiert
    und verankert: "env" trifft nur Ordner, die genau so heissen."""
    return [f"--exclude-dir={_exclude_dir_name_regex(n)}" for n in active_names(cfg or {})]


def add_custom(cfg: dict, text) -> tuple[str | None, str | None]:
    """Fügt einen eigenen Namen hinzu (ändert ``cfg``). Rückgabe: (Name, None) oder (None, Fehlerschlüssel)."""
    name, err = validate_name(text)
    if err:
        return None, err
    if name in BUILTIN_NAMES or name in custom_names(cfg):
        return None, "exclusions.err_exists"
    cfg[CONFIG_CUSTOM] = custom_names(cfg) + [name]
    return name, None


def remove_custom(cfg: dict, name: str) -> bool:
    """Entfernt einen eigenen Namen (eingebaute lassen sich nur abschalten)."""
    names = custom_names(cfg)
    if name not in names:
        return False
    cfg[CONFIG_CUSTOM] = [n for n in names if n != name]
    cfg[CONFIG_DISABLED] = [n for n in clean_names(cfg.get(CONFIG_DISABLED)) if n != name]
    return True


def set_enabled(cfg: dict, name: str, enabled: bool) -> None:
    off = [n for n in clean_names(cfg.get(CONFIG_DISABLED)) if n != name]
    if not enabled and name in all_names(cfg):
        off.append(name)
    cfg[CONFIG_DISABLED] = off


# ──────────────────────────────────────────────────────────────
# Whitelist-Einträge
# ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class EntryInfo:
    kind: str                  # dir | file | pattern | missing | invalid
    error: str | None = None   # Fehlerschlüssel bei "invalid"


def classify_entry(entry: str) -> EntryInfo:
    """Was ist ein Whitelist-Eintrag? Ordner/Datei (existiert), Muster (Regex), ein
    fehlender Pfad oder ungültig (z. B. "*.iso", das clamscan nicht versteht)."""
    entry = (entry or "").strip()
    if not entry:
        return EntryInfo("invalid", "exclusions.err_empty")
    try:
        path = Path(os.path.expanduser(entry))
        if path.is_dir():
            return EntryInfo("dir")
        if path.exists():
            return EntryInfo("file")
    except OSError:
        pass
    if entry.startswith("*") or entry.startswith("?"):
        return EntryInfo("invalid", "exclusions.err_glob")
    if any(c in _REGEX_META for c in entry):
        if "(?" in entry:
            return EntryInfo("invalid", "exclusions.err_unsupported")
        try:
            re.compile(entry)
        except re.error:
            return EntryInfo("invalid", "exclusions.err_pattern")
        return EntryInfo("pattern")
    if entry.startswith(("/", "~")):
        return EntryInfo("missing")
    return EntryInfo("pattern")
