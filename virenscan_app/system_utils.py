#!/usr/bin/env python3
"""
Systemnahe Hilfsfunktionen: Rechte-Eskalation, Pfad-Validierung,
Log-Rotation, ClamAV-Daemon-Steuerung, Desktop-Benachrichtigungen.

Diese Funktionen erzeugen keine UI-Texte und sind daher sprachneutral.
"""
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def _sudo() -> str:
    return "pkexec" if shutil.which("pkexec") else "sudo"


def _needs_sudo(paths: list[str]) -> bool:
    """
    Entscheidet ob sudo fuer einen Scan benoetigt wird.
    Strategie: os.access() pruefen – wenn der aktuelle User den Pfad
    lesen kann, ist kein sudo noetig. Das ist zuverlaessiger als
    Path.relative_to(home), weil Home-Pfad-Vergleiche bei unterschiedlichen
    UIDs oder Symlinks versagen koennen.

    Wichtig: pkexec/sudo startet ClamAV als root in einem eingeschraenkten
    Kontext der KEINEN Zugriff auf /home/<user> hat → Permission denied.
    Deshalb: sudo NUR wenn der aktuelle User den Pfad NICHT lesen kann.
    """
    for p in paths:
        resolved = Path(p).resolve()
        if resolved.exists() and not os.access(str(resolved), os.R_OK):
            return True   # nicht lesbar ohne root -> sudo noetig
    return False           # alles lesbar -> kein sudo


def _notify(title: str, body: str, icon: str = "dialog-information"):
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(
                ["notify-send", "-i", icon, title, body],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except Exception:
            pass


def _signature_age_days() -> int | None:
    candidates = [
        Path("/var/lib/clamav/daily.cvd"),
        Path("/var/lib/clamav/daily.cld"),
        Path("/var/lib/clamav/main.cvd"),
        Path("/var/lib/clamav/main.cld"),
    ]
    for p in candidates:
        if p.exists():
            try:
                mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                return (datetime.now(tz=timezone.utc) - mtime).days
            except Exception:
                pass
    return None


def _validate_path(raw: str, allow_outside_home: bool = False) -> Path | None:
    """
    Validiert einen Pfad:
    - Muss existieren
    - Muss ein Verzeichnis oder eine Datei sein
    - Darf (optional) nicht ausserhalb des Heimverzeichnisses liegen
    Gibt None zurück wenn ungültig.
    """
    try:
        p = Path(raw).expanduser().resolve()
    except Exception:
        return None
    if not p.exists():
        return None
    if not allow_outside_home:
        try:
            p.relative_to(Path.home())
        except ValueError:
            return None
    return p


def _check_symlink(path: str) -> bool:
    """Gibt True zurück wenn der Pfad ein Symlink ist (Sicherheitswarnung)."""
    return Path(path).is_symlink()


def _cleanup_old_logs(max_days: int = 30):
    """Löscht Scan-Logs die älter als max_days Tage sind."""
    log_dir = Path.home() / ".local" / "share"
    cutoff  = datetime.now().timestamp() - max_days * 86400
    deleted = 0
    for log in log_dir.glob("virenscan_*.log"):
        try:
            if log.stat().st_mtime < cutoff:
                log.unlink()
                deleted += 1
        except Exception:
            pass
    return deleted


def _parse_scan_summary(text: str) -> dict:
    """
    Parst die ClamAV-Zusammenfassung am Ende der Ausgabe.
    Gibt dict mit scanned/infected/errors zurück.
    """
    result = {"scanned": None, "infected": None, "errors": None}
    patterns = {
        "scanned":  re.compile(r"Scanned files:\s*(\d+)", re.I),
        "infected": re.compile(r"Infected files:\s*(\d+)", re.I),
        "errors":   re.compile(r"(?:Total )?errors:\s*(\d+)", re.I),
    }
    for key, pat in patterns.items():
        m = pat.search(text)
        if m:
            result[key] = int(m.group(1))
    return result


def _check_clamd_running() -> bool:
    """Prüft ob clamav-daemon/clamd läuft."""
    for service in ("clamav-daemon", "clamd"):
        try:
            r = subprocess.run(
                ["systemctl", "is-active", service],
                capture_output=True, text=True, timeout=5
            )
            if r.stdout.strip() == "active":
                return True
        except Exception:
            pass
    # Alternativ: pgrep
    try:
        r = subprocess.run(["pgrep", "-x", "clamd"], capture_output=True, timeout=3)
        return r.returncode == 0
    except Exception:
        return False


def _start_clamd() -> bool:
    """Versucht clamav-daemon zu starten. Gibt True bei Erfolg zurück."""
    for service in ("clamav-daemon", "clamd"):
        try:
            r = subprocess.run(
                [_sudo(), "systemctl", "start", service],
                timeout=15
            )
            if r.returncode == 0:
                return True
        except Exception:
            pass
    return False


def _io_nice_prefix() -> list[str]:
    """Gibt ionice+nice Präfix zurück wenn verfügbar (niedrigste Priorität)."""
    prefix = []
    if shutil.which("ionice"):
        prefix += ["ionice", "-c", "3"]
    if shutil.which("nice"):
        prefix += ["nice", "-n", "19"]
    return prefix


_STATIC_EXCLUDES = [
    "node_modules", ".git", ".hg", ".svn",
    "__pycache__", ".mypy_cache", ".pytest_cache",
    "venv", ".venv", "env", ".env",
    ".tox", "dist", "build", ".eggs",
    ".cargo", ".rustup",
    ".android", ".gradle",
    "Trash", ".local/share/Trash",
]


def _static_exclude_flags() -> list[str]:
    """Feste --exclude-dir Flags für irrelevante Verzeichnisse."""
    return [f"--exclude-dir={d}" for d in _STATIC_EXCLUDES]


def _last_scan_mtime() -> float | None:
    """Gibt den mtime-Timestamp des letzten Scan-Logs zurück (oder None)."""
    log_dir = Path.home() / ".local" / "share"
    logs = sorted(log_dir.glob("virenscan_*.log"), reverse=True)
    if not logs:
        return None
    try:
        return logs[0].stat().st_mtime
    except Exception:
        return None
