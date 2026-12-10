#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Gespeicherter Fensterzustand und Tastenkürzel (ohne Qt, daher testbar).

Die Werte stammen aus einer vom Benutzer editierbaren JSON-Datei und werden
deshalb nie ungeprüft verwendet: Unsinn (falscher Typ, riesige oder winzige
Grössen, unbekannte Tabs) fällt auf sinnvolle Standardwerte zurück.
"""
from __future__ import annotations

TAB_COUNT = 10
HELP_TAB = 8
MIN_RATIO, MAX_RATIO = 0.1, 0.9
SCAN_TAB = 2
INFECTED_TAB = 3
TERMINAL_TABS = (1, 2)       # Tabs mit Output-Bereich (CACHE, SCAN)


def tab_shortcuts(count: int = TAB_COUNT) -> list[tuple[str, int]]:
    """Tastenkürzel -> Tab-Index: Strg+1 … Strg+9, Strg+0 für den 10. Tab, F1 = Hilfe."""
    keys = [(f"Ctrl+{i + 1}", i) for i in range(min(count, 9))]
    if count >= 10:
        keys.append(("Ctrl+0", 9))
    if HELP_TAB < count:
        keys.append(("F1", HELP_TAB))
    return keys


def shortcut_for_tab(index: int, count: int = TAB_COUNT) -> str | None:
    """Das Kürzel, das direkt zu diesem Tab führt (für den Tooltip)."""
    for key, i in tab_shortcuts(count):
        if i == index and key != "F1":
            return key
    return None


def clean_tab(raw, count: int) -> int:
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and 0 <= raw < count else 0


def clean_ratios(raw) -> dict[int, float]:
    """{"1": 0.55} -> {1: 0.55}; ungültige Einträge werden verworfen."""
    out: dict[int, float] = {}
    if not isinstance(raw, dict):
        return out
    for key, value in raw.items():
        try:
            tab = int(key)
            ratio = float(value)
        except (TypeError, ValueError):
            continue
        if isinstance(value, bool) or tab not in TERMINAL_TABS or ratio != ratio:   # NaN
            continue
        out[tab] = min(MAX_RATIO, max(MIN_RATIO, ratio))
    return out


def export_ratios(ratios: dict[int, float]) -> dict[str, float]:
    return {str(k): round(v, 4) for k, v in ratios.items() if k in TERMINAL_TABS}


def clean_window(raw, min_size: tuple[int, int], available: tuple[int, int]) -> dict | None:
    """Gespeicherte Fenstergrösse -> {"width", "height", "maximized"} oder None.
    Die Grösse wird auf [Mindestgrösse, verfügbarer Bildschirm] begrenzt, damit
    das Fenster nach einem Monitorwechsel nicht ausserhalb liegt."""
    if not isinstance(raw, dict):
        return None
    try:
        w, h = int(raw["width"]), int(raw["height"])
    except (KeyError, TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    min_w, min_h = min_size
    avail_w, avail_h = available
    return {"width": min(max(w, min_w), max(avail_w, min_w)),
            "height": min(max(h, min_h), max(avail_h, min_h)),
            "maximized": raw.get("maximized") is True}
