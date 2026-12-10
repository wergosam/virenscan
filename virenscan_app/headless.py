#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Scan ohne Fenster (ohne Qt, daher testbar) – für geplante Scans.

    virenscanner --headless-scan -- PFAD...

Gegenüber einem direkten clamscan-Aufruf durch den Timer gilt hier alles, was auch
in der Oberfläche gilt: Ausschlüsse und Whitelist, Quarantäne mit Metadaten
(wiederherstellbar), Log im Verlauf und Meldungen (Desktop, Webhook, E-Mail).
Es werden nie Root-Rechte angefordert.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from . import notify
from .config import load_config
from .exclusions import exclude_flags
from .i18n import tr
from .quarantine import QuarantineStore, ensure_dir, parse_found, parse_moved
from .scan_result import ScanResult, build_result, notification
from .system_utils import (
    SCHEDULED_LOG_PREFIX, _exclude_subtree_regex, _io_nice_prefix, _notify, _whitelist_exclude_flags,
)

WHITELIST_FILE = ("virenscan", "whitelist.txt")


def whitelist_flags() -> list[str]:
    path = Path.home() / ".config" / WHITELIST_FILE[0] / WHITELIST_FILE[1]
    try:
        return _whitelist_exclude_flags(path.read_text(encoding="utf-8").splitlines())
    except OSError:
        return []


def log_path(now: datetime | None = None) -> Path:
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    return Path.home() / ".local" / "share" / f"{SCHEDULED_LOG_PREFIX}{stamp}.log"


def build_command(paths: list[str], cfg: dict, logfile: Path, clamscan: str = "clamscan") -> list[str]:
    quarantine = str(Path(cfg["infected_dir"]).expanduser())
    try:
        quarantine_resolved = str(Path(quarantine).resolve())
    except OSError:
        quarantine_resolved = quarantine
    return [*_io_nice_prefix(), clamscan, "-r", f"--move={quarantine}", f"--log={logfile}",
            *exclude_flags(cfg), f"--exclude-dir={_exclude_subtree_regex(quarantine_resolved)}",
            *whitelist_flags(), *paths]


def ensure_session_bus(env=os.environ, uid: int | None = None, runtime_root: str = "/run/user") -> None:
    """Aus cron fehlt die Verbindung zum Desktop-Bus; ohne sie zeigt notify-send nichts an."""
    if env.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    bus = Path(env.get("XDG_RUNTIME_DIR") or f"{runtime_root}/{os.getuid() if uid is None else uid}") / "bus"
    if bus.exists():
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus}"


def finish(result: ScanResult, cfg: dict, out=print, desktop=_notify, remote=notify.notify_remote) -> None:
    """Meldungen nach einem Scan. Fehler beim Melden werden ausgegeben, nie geworfen."""
    title, body, level = notification(result, tr)
    if notify.should_send(result, cfg.get("scheduled_only_problems", True)):
        if cfg.get("notify_on_done", True):
            ensure_session_bus()
            try:
                desktop(title, body, "security-high" if level == "info" else "dialog-warning")
            except Exception as ex:                      # kein Desktop-Bus, notify-send fehlt …
                out(tr("headless.notify_failed", error=ex))
        for err in remote(result, cfg, title, body, level):
            out(tr("headless.remote_failed", error=err))


def run_headless_scan(paths: list[str], cfg: dict | None = None, out=print, popen=subprocess.Popen,
                      finish_fn=finish) -> int:
    """Führt den Scan aus und gibt den Exit-Code zurück (0 sauber, 1 Funde, 2 Fehler)."""
    cfg = cfg if cfg is not None else load_config()
    label = tr("headless.label", paths=", ".join(paths))
    if not paths:
        out(tr("headless.err_no_paths"))
        finish_fn(ScanResult(label, 2), cfg, out)
        return 2
    clamscan = shutil.which("clamscan")
    if not clamscan:
        out(tr("headless.err_no_clamscan"))
        finish_fn(ScanResult(label, 2), cfg, out)
        return 2

    quarantine = Path(cfg["infected_dir"]).expanduser()
    try:
        ensure_dir(quarantine)
        log = log_path()
        log.parent.mkdir(parents=True, exist_ok=True)
    except OSError as ex:
        out(tr("headless.err_setup", error=ex))
        finish_fn(ScanResult(label, 2), cfg, out)
        return 2

    out(tr("headless.start", paths=", ".join(paths)))
    store, pending, lines = QuarantineStore(quarantine), {}, []
    started = time.monotonic()
    try:
        proc = popen(build_command(paths, cfg, log, clamscan), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                     text=True, errors="replace", env={**os.environ, "LC_ALL": "C", "LANG": "C"})
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            lines.append(line)
            out(line)
            found = parse_found(line)
            if found:
                pending[found[0]] = found[1]
                continue
            moved = parse_moved(line)
            if moved:
                try:
                    store.record(moved[0], pending.pop(moved[0], "?"), moved[1])
                except Exception as ex:
                    out(tr("quarantine.record_error", error=ex))
        proc.stdout.close()
        code = proc.wait()
    except OSError as ex:
        out(tr("headless.err_setup", error=ex))
        finish_fn(ScanResult(label, 2), cfg, out)
        return 2

    result = build_result(label, code, lines, time.monotonic() - started)
    out(tr("headless.done", status=result.status, scanned=result.scanned if result.scanned is not None else "?",
           infected=result.infected_count, duration=result.duration_text))
    finish_fn(result, cfg, out)
    return code
