#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""
Übersetzungssystem für den Linux Virenscanner.

Lädt Sprachdateien aus dem lang/-Verzeichnis (de.json, en.json) und
stellt eine einfache tr(key, **kwargs)-Funktion bereit, mit der die
gesamte Oberfläche übersetzt wird.

Verwendung:
    from virenscan_app.i18n import tr, set_language
    set_language("en")
    label = QLabel(tr("scan.btn_quick"))

Platzhalter werden per str.format() eingesetzt, z.B.:
    tr("scan.label_documents", name="Dokumente")
"""
import json
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent / "lang"

# Anzeigename je Sprachcode – wird u.a. im Sprachauswahl-Dropdown genutzt.
AVAILABLE_LANGUAGES: dict[str, str] = {
    "de": "Deutsch",
    "en": "English",
}
DEFAULT_LANGUAGE = "de"

_translations: dict[str, str] = {}
_fallback: dict[str, str] = {}
_current_lang = DEFAULT_LANGUAGE


def _load(lang: str) -> dict[str, str]:
    path = LANG_DIR / f"{lang}.json"
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def set_language(lang: str) -> None:
    """Aktiviert eine Sprache. Unbekannte Codes fallen auf DEFAULT_LANGUAGE zurück."""
    global _current_lang, _translations, _fallback
    if lang not in AVAILABLE_LANGUAGES:
        lang = DEFAULT_LANGUAGE
    _current_lang = lang
    _translations = _load(lang)
    # Deutsch dient als Fallback falls in einer anderen Sprache mal ein
    # Schlüssel fehlen sollte (z.B. nach künftigen Erweiterungen).
    _fallback = _load(DEFAULT_LANGUAGE) if lang != DEFAULT_LANGUAGE else {}


def get_language() -> str:
    return _current_lang


def tr(key: str, **kwargs) -> str:
    """
    Übersetzt einen Schlüssel in die aktuell aktive Sprache.

    Fehlt der Schlüssel in der aktiven Sprache, wird zuerst der
    deutsche Fallback-Text versucht, danach der Schlüssel selbst
    (damit fehlende Übersetzungen im UI auffallen statt zu crashen).
    """
    text = _translations.get(key)
    if text is None:
        text = _fallback.get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


# Beim Import direkt Standardsprache laden. main.py überschreibt dies
# nach dem Laden der gespeicherten Konfiguration ggf. mit set_language().
set_language(DEFAULT_LANGUAGE)
