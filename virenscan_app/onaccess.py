#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Echtzeitschutz über ClamAVs On-Access-Scanner ``clamonacc`` (ohne Qt, daher testbar).

Aufbau: Das Programm richtet einen eigenen systemd-Dienst ein, statt sich auf
Dienste der Distribution zu verlassen (die es nicht überall gibt):

    /etc/virenscanner/onaccess.conf               Konfiguration nur für clamonacc
    /etc/systemd/system/virenscanner-onaccess.service
    <Datenordner>/virenscan/onaccess.log          Log von clamonacc (für die Anzeige von Funden)

``clamonacc`` liest die Optionen mit ``--config-file`` aus der eigenen Datei; die
``clamd.conf`` der Distribution bleibt unberührt. Der Dienst läuft als root (fanotify
braucht das) und nutzt ``--fdpass``, damit der clamd-Benutzer fremde Dateien prüfen kann.

Alle Werte, die in Skripte oder Dateien gelangen, werden vorher streng geprüft.
Die Skripte werden nur erzeugt; ausgeführt werden sie von der Oberfläche über pkexec.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .quarantine import parse_found, parse_moved
from .system_utils import _systemd_quote

UNIT_NAME = "virenscanner-onaccess"
UNIT_PATH = Path(f"/etc/systemd/system/{UNIT_NAME}.service")
CONF_PATH = Path("/etc/virenscanner/onaccess.conf")
CLAMONACC_CANDIDATES = ("/usr/sbin/clamonacc", "/usr/bin/clamonacc",
                        "/usr/local/sbin/clamonacc", "/usr/local/bin/clamonacc")

ACTIONS = ("move", "log")                 # in Quarantäne verschieben | nur melden
DEFAULT_MAX_MB = 25
MAX_PATHS = 20
HEREDOC_END = "VIRENSCANNER_EOF_7f3a"

# Optionen, die im Expertenfeld erlaubt sind. Alles, was dieses Programm selbst erzeugt
# (Sockel, Ordner, Dateigrösse, Benutzer-Ausschluss), ist dort gesperrt.
EXTRA_ALLOWED = {
    "OnAccessMountPath", "OnAccessExcludePath", "OnAccessExcludeUID", "OnAccessPrevention",
    "OnAccessExtraScanning", "OnAccessDisableDDD", "OnAccessRetryAttempts", "OnAccessMaxThreads",
    "OnAccessCurlTimeout", "OnAccessExcludeUname",
}
_GENERATED = {"LocalSocket", "OnAccessIncludePath", "OnAccessMaxFileSize", "OnAccessExcludeRootUID"}
_BAD_CHARS = re.compile(r"[\x00-\x1f\x7f#'\"`$\\]")        # Steuerzeichen und Zeichen mit Sonderbedeutung
_SOCKET_RE = re.compile(r"/[A-Za-z0-9_./@+:,=~-]+")
_USER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
_BOOL = {"yes", "no"}


def _value_ok(option: str, value: str) -> bool:
    """Passt der Wert zur Art der Option? Erlaubt ist nur das, was ClamAV dort erwartet."""
    if option in ("OnAccessPrevention", "OnAccessExtraScanning", "OnAccessDisableDDD"):
        return value in _BOOL
    if option in ("OnAccessRetryAttempts", "OnAccessMaxThreads", "OnAccessCurlTimeout"):
        return value.isdigit() and 0 < int(value) <= 100000
    if option == "OnAccessExcludeUID":
        return bool(re.fullmatch(r"-?\d{1,10}", value))
    if option == "OnAccessExcludeUname":
        return bool(_USER_RE.fullmatch(value))
    if option in ("OnAccessMountPath", "OnAccessExcludePath"):
        return value.startswith("/") and not _BAD_CHARS.search(value) and ".." not in value.split("/")
    return False


# ──────────────────────────────────────────────────────────────
# Einstellungen prüfen
# ──────────────────────────────────────────────────────────────

def default_paths(home: Path | None = None) -> list[str]:
    downloads = (home or Path.home()) / "Downloads"
    return [str(downloads)] if downloads.is_dir() else []


def clean_paths(raw, quarantine_dir: str | None = None) -> tuple[list[str], list[tuple[str, str]]]:
    """Ordnerliste prüfen. Rückgabe: (gültige Pfade, [(Fehlerschlüssel, Eingabe)])."""
    good: list[str] = []
    errors: list[tuple[str, str]] = []
    try:
        quarantine = Path(quarantine_dir).expanduser().resolve() if quarantine_dir else None
    except OSError:
        quarantine = None
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, str) or not item.strip():
            continue
        text = item.strip()
        if _BAD_CHARS.search(text):
            errors.append(("onaccess.err_chars", text)); continue
        try:
            path = Path(os.path.expanduser(text)).resolve()
        except (OSError, RuntimeError):
            errors.append(("onaccess.err_missing", text)); continue
        if not path.is_dir():
            errors.append(("onaccess.err_missing", text)); continue
        if path == Path("/"):
            errors.append(("onaccess.err_root", text)); continue
        if quarantine and (path == quarantine or quarantine in path.parents):
            errors.append(("onaccess.err_quarantine", text)); continue
        if str(path) not in good:
            good.append(str(path))
    if len(good) > MAX_PATHS:
        errors.append(("onaccess.err_too_many", str(len(good))))
        good = good[:MAX_PATHS]
    return good, errors


def clean_extra(text) -> tuple[list[str], list[str]]:
    """Expertenfeld: erlaubt sind nur bekannte ``OnAccess…``-Optionen im Format ``Name Wert``.
    Rückgabe: (gültige Zeilen, abgelehnte Zeilen). Leerzeilen und #-Kommentare werden ignoriert."""
    ok: list[str] = []
    rejected: list[str] = []
    for line in (text if isinstance(text, str) else "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or parts[0] not in EXTRA_ALLOWED or parts[0] in _GENERATED \
                or len(line) > 300 or not _value_ok(parts[0], parts[1].strip()):
            rejected.append(line)
        elif line not in ok:
            ok.append(line)
    return ok, rejected


@dataclass
class Settings:
    paths: list[str] = field(default_factory=list)
    action: str = "move"
    max_mb: int = DEFAULT_MAX_MB
    extra: list[str] = field(default_factory=list)


def clean_settings(cfg: dict) -> Settings:
    """Konfiguration -> geprüfte Einstellungen (unbrauchbare Werte fallen auf Standard zurück)."""
    paths, _ = clean_paths(cfg.get("onaccess_paths"), cfg.get("infected_dir"))
    action = cfg.get("onaccess_action")
    max_mb = cfg.get("onaccess_max_mb")
    if not isinstance(max_mb, int) or isinstance(max_mb, bool) or not 1 <= max_mb <= 4000:
        max_mb = DEFAULT_MAX_MB
    extra, _ = clean_extra(cfg.get("onaccess_extra"))
    return Settings(paths, action if action in ACTIONS else "move", max_mb, extra)


# ──────────────────────────────────────────────────────────────
# Dateien erzeugen
# ──────────────────────────────────────────────────────────────

def render_conf(s: Settings, socket: str, clamd_user: str | None = None, exclude_dirs: list[str] | None = None) -> str:
    """Inhalt von /etc/virenscanner/onaccess.conf (Format wie clamd.conf)."""
    if not _SOCKET_RE.fullmatch(socket or ""):
        raise ValueError("ungültiger Socket-Pfad")
    lines = ["# Von virenscanner erzeugt. Änderungen bitte in den Einstellungen des Programms vornehmen;",
             "# diese Datei wird dabei überschrieben.", f"LocalSocket {socket}"]
    lines += [f"OnAccessIncludePath {p}" for p in s.paths]
    lines += [f"OnAccessExcludePath {p}" for p in (exclude_dirs or []) if not _BAD_CHARS.search(p)]
    lines += ["OnAccessExcludeRootUID yes"]
    if clamd_user and _USER_RE.fullmatch(clamd_user):
        lines.append(f"OnAccessExcludeUname {clamd_user}")          # clamd darf sich nicht selbst auslösen
    lines.append(f"OnAccessMaxFileSize {s.max_mb}M")
    lines += s.extra
    return "\n".join(lines) + "\n"


def render_unit(clamonacc: str, conf: Path, log: Path, quarantine: str | None, action: str,
                clamd_unit: str | None = None) -> str:
    """Inhalt der systemd-Unit."""
    argv = [clamonacc, "-F", "--fdpass", f"--config-file={conf}", f"--log={log}"]
    if action == "move" and quarantine:
        argv.append(f"--move={quarantine}")
    after = f"After={clamd_unit}.service\nWants={clamd_unit}.service\n" if clamd_unit else ""
    return ("[Unit]\nDescription=Virenscanner: Echtzeitschutz (clamonacc)\n" + after +
            "\n[Service]\nType=simple\n"
            "ExecStart=" + " ".join(_systemd_quote(a) for a in argv) + "\n"
            "Restart=on-failure\nRestartSec=15\n"
            "\n[Install]\nWantedBy=multi-user.target\n")


def _heredoc(path: str, text: str) -> str:
    if HEREDOC_END in text:
        raise ValueError("Inhalt enthält das Ende-Zeichen")
    q = shlex.quote
    return (f"mkdir -p {q(str(Path(path).parent))}\n"
            f"cat > {q(path + '.new')} <<'{HEREDOC_END}'\n{text}{HEREDOC_END}\nmv -f {q(path + '.new')} {q(path)}\n")


def setup_script(conf_text: str, unit_text: str, log: Path, uid: int, gid: int) -> str:
    """Skript (für ``sh -c``, mit Root-Rechten): Dateien schreiben, Dienst aktivieren und starten.
    Meldet am Ende, ob der Dienst läuft – sonst mit den letzten Zeilen des Journals (Exit 1)."""
    q = shlex.quote
    unit = f"{UNIT_NAME}.service"
    return "\n".join([
        "set -e",
        _heredoc(str(CONF_PATH), conf_text).rstrip("\n"),
        _heredoc(str(UNIT_PATH), unit_text).rstrip("\n"),
        f"mkdir -p {q(str(log.parent))}",
        f"touch {q(str(log))}",
        f"chown {int(uid)}:{int(gid)} {q(str(log))}",
        f"chmod 644 {q(str(log))}",
        "systemctl daemon-reload",
        f"systemctl enable {unit}",
        f"systemctl restart {unit}",
        "sleep 3",
        f"if systemctl is-active --quiet {unit}; then echo OK; exit 0; fi",
        f"systemctl --no-pager -l status {unit} 2>&1 | tail -n 15 || true",
        f"journalctl --no-pager -n 20 -u {unit} 2>&1 || true",
        "exit 1",
    ]) + "\n"


def disable_script() -> str:
    """Dienst anhalten und beim Start abschalten; Dateien bleiben für späteres Einschalten."""
    return f"systemctl disable --now {UNIT_NAME}.service\n"


def remove_script() -> str:
    q = shlex.quote
    return "\n".join([f"systemctl disable --now {UNIT_NAME}.service || true",
                      f"rm -f {q(str(UNIT_PATH))} {q(str(CONF_PATH))}",
                      "systemctl daemon-reload"]) + "\n"


# ──────────────────────────────────────────────────────────────
# Voraussetzungen und Status
# ──────────────────────────────────────────────────────────────

def find_clamonacc(which=shutil.which, exists=os.path.exists) -> str | None:
    found = which("clamonacc")
    if found:
        return found
    return next((p for p in CLAMONACC_CANDIDATES if exists(p)), None)


@dataclass
class Prerequisites:
    clamonacc: str | None
    socket: str | None
    clamd_user: str | None
    clamd_unit: str | None
    clamd_running: bool
    systemd: bool

    def problems(self) -> list[str]:
        """Fehlerschlüssel für alles, was ein Einschalten verhindert."""
        out = []
        if not self.systemd:
            out.append("onaccess.need_systemd")
        if not self.clamonacc:
            out.append("onaccess.need_clamonacc")
        if not self.socket:
            out.append("onaccess.need_socket")
        if not self.clamd_running:
            out.append("onaccess.need_clamd")
        return out


def check_prerequisites(system_utils_module=None) -> Prerequisites:
    """Liest den Zustand dieses Systems (Programme, clamd-Konfiguration, laufender Daemon)."""
    su = system_utils_module
    if su is None:
        from . import system_utils as su
    conf = su._first_existing(su.CLAMD_CONF_PATHS)
    unit = next((u for u in su.CLAMD_SERVICES if su._unit_exists(u)), None)
    return Prerequisites(
        clamonacc=find_clamonacc(), socket=su._conf_value(conf, "LocalSocket"),
        clamd_user=su._conf_value(conf, "User"), clamd_unit=unit,
        clamd_running=su._check_clamd_running(), systemd=su._systemd_user_available())


@dataclass
class Status:
    state: str          # active | starting | inactive | failed | not_installed | unsupported
    detail: str = ""

    @property
    def active(self) -> bool:
        return self.state == "active"


def detect_status(systemd: bool | None = None, run=subprocess.run, unit_path: Path = UNIT_PATH) -> Status:
    """Ohne Root-Rechte lesbar: ``systemctl is-active`` und ob die Unit-Datei existiert."""
    if systemd is None:
        from .system_utils import _systemd_user_available
        systemd = _systemd_user_available()
    if not systemd:
        return Status("unsupported")
    try:
        r = run(["systemctl", "is-active", f"{UNIT_NAME}.service"], capture_output=True, text=True, timeout=4)
        answer = (r.stdout or "").strip()
    except Exception as ex:                              # systemctl hängt oder fehlt
        return Status("unsupported", str(ex))
    if answer == "active":
        return Status("active")
    if answer == "activating":
        return Status("starting")
    if answer == "failed":
        return Status("failed")
    return Status("inactive") if unit_path.exists() else Status("not_installed")


# ──────────────────────────────────────────────────────────────
# Funde aus dem Log
# ──────────────────────────────────────────────────────────────

@dataclass
class LogCursor:
    offset: int = 0
    inode: int | None = None


def read_new_lines(path: Path, cursor: LogCursor, limit: int = 256 * 1024) -> list[str]:
    """Neue, vollständige Zeilen seit dem letzten Aufruf. Erkennt Rotation und Kürzung;
    ein unvollständige letzte Zeile bleibt für den nächsten Aufruf liegen."""
    try:
        st = path.stat()
    except OSError:
        cursor.offset, cursor.inode = 0, None
        return []
    if cursor.inode != st.st_ino or st.st_size < cursor.offset:
        cursor.offset, cursor.inode = 0, st.st_ino
    if st.st_size == cursor.offset:
        return []
    try:
        with open(path, "rb") as f:
            f.seek(cursor.offset)
            chunk = f.read(limit)
    except OSError:
        return []
    end = chunk.rfind(b"\n")
    if end < 0:
        return []
    cursor.offset += end + 1
    return chunk[:end].decode("utf-8", "replace").splitlines()


def skip_existing(path: Path, cursor: LogCursor) -> None:
    """Beim Programmstart den vorhandenen Log-Inhalt überspringen (alte Funde nicht erneut melden)."""
    try:
        st = path.stat()
        cursor.offset, cursor.inode = st.st_size, st.st_ino
    except OSError:
        cursor.offset, cursor.inode = 0, None


def parse_events(lines: list[str]) -> list[tuple[str, str, str | None]]:
    """Fund-Zeilen -> [(Datei, Erkennungsname, neuer Ort oder None)]."""
    found: dict[str, list] = {}
    order: list[str] = []
    for line in lines:
        hit = parse_found(line)
        if hit:
            if hit[0] not in found:
                order.append(hit[0])
            found[hit[0]] = [hit[0], hit[1], None]
            continue
        moved = parse_moved(line)
        if moved and moved[0] in found:
            found[moved[0]][2] = moved[1]
    return [tuple(found[p]) for p in order]            # type: ignore[misc]


def default_log_path(home: Path | None = None) -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME") or (home or Path.home()) / ".local" / "share")
    return base / "virenscan" / "onaccess.log"
