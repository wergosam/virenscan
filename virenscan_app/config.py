#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Konfigurationsverwaltung (~/.config/virenscan/config.json)."""
import json
from pathlib import Path

from .quarantine import default_quarantine_dir

CONFIG_PATH = Path.home() / ".config" / "virenscan" / "config.json"
CONFIG_DEFAULTS = {
    "infected_dir":          str(default_quarantine_dir()),
    "notify_on_done":        True,
    "auto_update_on_start":  False,
    "max_log_age_days":      30,
    "sig_warn_days":         3,
    "language":              "de",
    "remote_webhook_url":    "",       # Meldung geplanter Scans per Webhook
    "remote_mail_to":        "",       # … und per E-Mail (sendmail)
    "scheduled_only_problems": True,   # saubere geplante Scans melden nichts
    "onaccess_paths":        [],       # Echtzeitschutz: überwachte Ordner (leer = Downloads vorschlagen)
    "onaccess_action":       "move",   # "move" = in Quarantäne verschieben, "log" = nur melden
    "onaccess_max_mb":       25,       # grösste geprüfte Datei
    "onaccess_extra":        "",       # Expertenfeld: zusätzliche OnAccess-Optionen
}


def load_config() -> dict:
    cfg = dict(CONFIG_DEFAULTS)
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass
