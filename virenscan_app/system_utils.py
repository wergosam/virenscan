#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""
Systemnahe Hilfsfunktionen: Rechte-Eskalation, Pfad-Validierung,
Log-Rotation, ClamAV-Daemon-Steuerung, Desktop-Benachrichtigungen.

Diese Funktionen erzeugen keine UI-Texte und sind daher sprachneutral.
"""
import os
import re
import shlex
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


_SIGNATURE_FILES = ("daily.cvd", "daily.cld", "main.cvd", "main.cld")

# Typische Orte der Konfigurationsdateien je Distribution
CLAMD_CONF_PATHS = ("/etc/clamav/clamd.conf", "/etc/clamd.d/scan.conf", "/etc/clamd.conf")
FRESHCLAM_CONF_PATHS = ("/etc/clamav/freshclam.conf", "/etc/freshclam.conf")
DEFAULT_DB_DIR = Path("/var/lib/clamav")
# Dienst des freshclam-Hintergrundprozesses (hält eine Sperre auf Log/Datenbank)
FRESHCLAM_SERVICES = ("clamav-freshclam", "freshclam")


def _first_existing(paths) -> Path | None:
    for p in paths:
        if Path(p).is_file():
            return Path(p)
    return None


def _conf_value(conf: Path | None, key: str) -> str | None:
    """Erster nicht auskommentierter Wert zu ``key`` in einer ClamAV-Konfiguration."""
    if conf is None:
        return None
    try:
        for line in conf.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if parts[0] == key and len(parts) == 2:
                return parts[1].strip()
    except OSError:
        pass
    return None


def _conf_has_example(conf: Path | None) -> bool:
    """True, wenn die (noch nie angepasste) Beispiel-Zeile ``Example`` aktiv ist –
    ClamAV startet dann nicht."""
    if conf is None:
        return False
    try:
        return any(l.strip() == "Example" for l in
                   conf.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return False


def _clamav_db_dir(freshclam_conf=FRESHCLAM_CONF_PATHS, clamd_conf=CLAMD_CONF_PATHS) -> Path:
    """Signaturen-Ordner: DatabaseDirectory aus der Konfiguration, sonst /var/lib/clamav."""
    for paths in (freshclam_conf, clamd_conf):
        value = _conf_value(_first_existing(paths), "DatabaseDirectory")
        if value:
            return Path(value)
    return DEFAULT_DB_DIR


def _signature_age_days(db_dir: Path | None = None) -> int | None:
    """Alter der Virensignaturen in Tagen (None = keine Datenbank gefunden).

    Nach inkrementellen Updates kann neben daily.cvd auch eine neuere
    daily.cld existieren – massgeblich ist deshalb die NEUESTE Datei."""
    db_dir = db_dir or _clamav_db_dir()
    newest: float | None = None
    for name in _SIGNATURE_FILES:
        try:
            mt = (db_dir / name).stat().st_mtime
        except OSError:
            continue
        if newest is None or mt > newest:
            newest = mt
    if newest is None:
        return None
    mtime = datetime.fromtimestamp(newest, tz=timezone.utc)
    return (datetime.now(tz=timezone.utc) - mtime).days


def _active_unit(units=FRESHCLAM_SERVICES) -> str | None:
    """Erste der Units, die gerade läuft (ohne Root-Rechte prüfbar)."""
    for unit in units:
        try:
            r = subprocess.run(["systemctl", "is-active", unit],
                               capture_output=True, text=True, timeout=5)
            if r.stdout.strip() == "active":
                return unit
        except Exception:
            pass
    return None


def _freshclam_script(db_dir: Path, unit: str | None = None, reload_daemon: bool = False) -> str:
    """Shell-Skript für das Signatur-Update (läuft mit Root-Rechten).

    - Ein laufender freshclam-Dienst wird kurz angehalten, weil er sonst
      die Log-/Datenbank-Sperre hält und der manuelle Aufruf scheitert.
    - Besitzer des Datenbank-Ordners wird nicht geraten (clamav/vscan/clamupdate
      je nach Distribution), sondern vom Ordner selbst übernommen.
    - Nach erfolgreichem Update lädt ein laufender Daemon die Signaturen neu."""
    q = shlex.quote
    lines = []
    if unit:
        lines.append(f"systemctl stop {q(unit)}")
    try:
        st = db_dir.stat()
        lines.append(f"chown -R {st.st_uid}:{st.st_gid} {q(str(db_dir))} 2>/dev/null")
    except OSError:
        pass
    lines.append("freshclam")
    lines.append("rc=$?")
    if reload_daemon:
        lines.append('[ "$rc" -eq 0 ] && clamdscan --reload')
    if unit:
        lines.append(f"systemctl start {q(unit)}")
    lines.append('exit "$rc"')
    return "\n".join(lines)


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


# Dienstname des ClamAV-Daemons je Distribution:
#   clamav-daemon  Debian/Ubuntu/Mint, Arch
#   clamd@scan     Fedora/RHEL-Familie (Template-Dienst)
#   clamd          openSUSE und weitere
CLAMD_SERVICES = ("clamav-daemon", "clamd@scan", "clamd")


def _unit_exists(unit: str) -> bool:
    """Prüft ohne Root-Rechte, ob eine systemd-Unit existiert (auch Template-Instanzen)."""
    try:
        r = subprocess.run(
            ["systemctl", "cat", "--no-pager", f"{unit}.service"],
            capture_output=True, text=True, timeout=5,
        )
        return r.returncode == 0
    except Exception:
        return False


def _check_clamd_running() -> bool:
    """Prüft ob der ClamAV-Daemon läuft (unabhängig vom Dienstnamen)."""
    for service in CLAMD_SERVICES:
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
    """Startet den ClamAV-Daemon. Gibt True bei Erfolg zurück.

    Es werden nur Dienste versucht, die auf diesem System existieren –
    sonst würde pkexec/sudo für jeden nicht vorhandenen Namen erneut
    nach dem Passwort fragen."""
    for service in CLAMD_SERVICES:
        if not _unit_exists(service):
            continue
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


def _ere_escape(text: str) -> str:
    """Maskiert alle Sonderzeichen einer POSIX-Extended-Regex (clamscan nutzt Regex)."""
    return "".join("\\" + c if c in ".^$*+?()[]{}|\\" else c for c in text)


def _exclude_dir_name_regex(name: str) -> str:
    """Regex für ein Verzeichnis namens ``name`` an beliebiger Stelle im Pfad.

    clamscan interpretiert --exclude-dir als UNVERANKERTE Regex. Ein nackter
    Name wie "env" oder "dist" würde sonst auch "environment" oder
    "Documents/distribution" überspringen. Verankert trifft er nur Ordner,
    die wirklich so heissen."""
    return f"(^|/){_ere_escape(name)}/?$"


def _exclude_subtree_regex(path: str) -> str:
    """Regex für einen absoluten Pfad samt allem darunter – aber nicht für
    Geschwister wie ``/pfad2`` oder ``/pfad-alt``."""
    return f"^{_ere_escape(path.rstrip('/'))}(/|$)"


def _static_exclude_flags() -> list[str]:
    """Feste --exclude-dir Flags für irrelevante Verzeichnisse."""
    return [f"--exclude-dir={_exclude_dir_name_regex(d)}" for d in _STATIC_EXCLUDES]


def _whitelist_exclude_flags(entries: list[str]) -> list[str]:
    """--exclude-dir/--exclude Flags für Whitelist-Einträge (Ordner oder Dateien).

    Existierende Pfade werden exakt (maskiert und verankert) ausgeschlossen.
    Einträge, die nicht existieren, gelten wie bisher als vom Benutzer
    geschriebene Regex für --exclude."""
    flags: list[str] = []
    for entry in entries:
        entry = entry.strip()
        if not entry:
            continue
        try:
            resolved = Path(entry).expanduser().resolve()
            if resolved.is_dir():
                flags.append(f"--exclude-dir={_exclude_subtree_regex(str(resolved))}")
                continue
            if resolved.exists():
                flags.append(f"--exclude=^{_ere_escape(str(resolved))}$")
                continue
        except OSError:
            pass
        flags.append(f"--exclude={entry}")
    return flags


# ── Quoting für systemd-Units und .desktop-Dateien ───────────

def _systemd_quote(arg: str) -> str:
    """Ein Argument für ExecStart= (immer in Anführungszeichen).
    % und $ werden von systemd selbst ausgewertet und müssen verdoppelt werden."""
    arg = arg.replace("\\", "\\\\").replace('"', '\\"')
    arg = arg.replace("%", "%%").replace("$", "$$")
    return f'"{arg}"'


def _systemd_text(text: str) -> str:
    """Freitext für Description= (nur %-Specifier maskieren)."""
    return text.replace("%", "%%")


def _unit_name_for_target(target: str) -> str:
    """Gültiger systemd-Unit-Name aus einem Zielpfad. Leerzeichen und andere
    unzulässige Zeichen werden ersetzt; bei Änderung oder Kürzung hängt ein
    kurzer Hash an, damit verschiedene Pfade nie denselben Namen erhalten."""
    import hashlib
    raw = target.replace("/", "_").strip("_")
    safe = re.sub(r"[^A-Za-z0-9_.:-]", "_", raw)[:40]
    if safe != raw:
        safe += "-" + hashlib.sha1(target.encode("utf-8")).hexdigest()[:6]
    return f"virenscan-{safe}"


_DESKTOP_RESERVED = set(" \t\n\"'\\><~|&;$*?#()`")


def _desktop_exec_quote(arg: str) -> str:
    """Ein Argument für die Exec-Zeile einer .desktop-Datei (Desktop Entry Spec):
    Anführungszeichen setzen, \" ` $ \\ mit Backslash maskieren und danach
    jeden Backslash für die String-Ebene der Datei verdoppeln; % -> %%."""
    arg = arg.replace("%", "%%")
    if not arg or not (set(arg) & _DESKTOP_RESERVED):
        return arg
    out = []
    for c in arg:
        if c in '"`$\\':
            out.append("\\\\" + ("\\\\" if c == "\\" else c))
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


# ── Zeitpläne: systemd-Timer oder cron ───────────────────────

def _systemd_user_available() -> bool:
    """True, wenn systemd das Init-System ist (gleiche Prüfung wie sd_booted())
    und systemctl vorhanden ist. Sonst (Artix/OpenRC, Devuan, Void, …) wird cron genutzt."""
    return Path("/run/systemd/system").is_dir() and shutil.which("systemctl") is not None


def _cron_available() -> bool:
    return shutil.which("crontab") is not None


def _cron_daemon_running() -> bool:
    for name in ("cron", "crond", "cronie", "fcron"):
        try:
            if subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=3).returncode == 0:
                return True
        except Exception:
            pass
    return False


_CRON_TAG = "# virenscan:"


def _cron_schedule(key: str, hour: int) -> str:
    """Die fünf Zeitfelder einer Crontab-Zeile."""
    return {
        "hourly":     "0 * * * *",
        "daily":      f"0 {hour} * * *",
        "weekly_mon": f"0 {hour} * * 1",
        "weekly_sun": f"0 {hour} * * 0",
    }[key]


def _cron_command(args: list[str]) -> str:
    """Kommando für eine Crontab-Zeile: Shell-Quoting, und % -> \\% (in crontab = Zeilenumbruch)."""
    return " ".join(shlex.quote(a) for a in args).replace("%", "\\%")


def _cron_remove(text: str, name: str) -> str:
    """Entfernt den von uns verwalteten Eintrag ``name`` (Markierung + Folgezeile).
    Alle anderen Zeilen bleiben unverändert."""
    out, skip = [], False
    for line in text.splitlines():
        if skip:
            skip = False
            continue
        if line.strip() == f"{_CRON_TAG}{name}":
            skip = True
            continue
        out.append(line)
    return "\n".join(out) + ("\n" if out else "")


def _cron_add(text: str, name: str, schedule: str, command: str) -> str:
    """Fügt einen Eintrag hinzu (ersetzt einen vorhandenen mit gleichem Namen)."""
    base = _cron_remove(text, name)
    return base + f"{_CRON_TAG}{name}\n{schedule} {command}\n"


def _cron_list(text: str) -> list[tuple[str, str]]:
    """[(name, schedule)] aller von uns verwalteten Einträge."""
    lines, found = text.splitlines(), []
    for i, line in enumerate(lines):
        if line.startswith(_CRON_TAG) and i + 1 < len(lines):
            name = line[len(_CRON_TAG):].strip()
            found.append((name, " ".join(lines[i + 1].split()[:5])))
    return found


def _crontab_read() -> str:
    """Liest die Crontab des Benutzers. Ohne Crontab: leerer Text. Bei anderen
    Fehlern RuntimeError – damit nie eine unlesbare Crontab überschrieben wird."""
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=5)
    if r.returncode == 0:
        return r.stdout
    if "no crontab" in (r.stderr or "").lower():
        return ""
    raise RuntimeError((r.stderr or "crontab -l failed").strip())


def _crontab_write(text: str) -> None:
    r = subprocess.run(["crontab", "-"], input=text, capture_output=True, text=True, timeout=5)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "crontab - failed").strip())


SCHEDULED_LOG_PREFIX = "virenscan_sched_"


def _last_scan_log() -> Path | None:
    """Neuestes Scan-Log eines Scans aus der Oberfläche (nach Änderungszeit).

    Logs geplanter Scans (virenscan_sched_*) zählen nicht: sie prüfen oft nur einen
    Ordner, und der inkrementelle Scan würde sonst Dateien im Rest des Home-Ordners
    überspringen."""
    log_dir = Path.home() / ".local" / "share"
    newest, newest_mtime = None, -1.0
    for log in log_dir.glob("virenscan_*.log"):
        if log.name.startswith(SCHEDULED_LOG_PREFIX):
            continue
        try:
            mtime = log.stat().st_mtime
        except OSError:
            continue
        if mtime > newest_mtime:
            newest, newest_mtime = log, mtime
    return newest


def _last_scan_mtime() -> float | None:
    """Gibt den mtime-Timestamp des letzten Scan-Logs zurück (oder None)."""
    log = _last_scan_log()
    try:
        return log.stat().st_mtime if log else None
    except OSError:
        return None
