#!/usr/bin/env python3
"""Konfigurationsverwaltung (~/.config/virenscan/config.json)."""
import json
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "virenscan" / "config.json"
CONFIG_DEFAULTS = {
    "infected_dir":          str(Path.home() / "Downloads" / "infected_files"),
    "notify_on_done":        True,
    "auto_update_on_start":  False,
    "max_log_age_days":      30,
    "sig_warn_days":         3,
    "language":              "de",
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
