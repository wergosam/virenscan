#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Diagnose-Bericht (ohne Qt): sammelt Systemdaten, die für die Fehlersuche bei
ClamAV, Rechten und Zeitplänen wichtig sind – und leitet Hinweise ab.

Aufbau in drei getrennten Schritten, damit sich die Auswertung ohne echtes
System testen lässt:
    gather_facts()      liest das System aus (langsam, Seiteneffekte nur lesend)
    derive_hints(facts) reine Logik: Liste von (Text-Schlüssel, Parameter)
    render_report(...)  macht aus den Fakten einen Text zum Kopieren

Der Bericht enthält keine Benutzernamen und ersetzt das Home-Verzeichnis durch ~.
"""
from __future__ import annotations

import getpass
import grp
import os
import platform
import shutil
import stat
import subprocess
from pathlib import Path

from .i18n import tr
from . import system_utils as su
from . import onaccess as oa
from .distro import detect_distro, check_tools

POLKIT_AGENTS = (
    "polkit-gnome-authentication-agent-1", "polkit-kde-authentication-agent-1",
    "polkit-mate-authentication-agent-1", "lxqt-policykit-agent", "lxpolkit",
    "xfce-polkit", "mate-polkit", "ukui-polkit", "pantheon-agent-polkit",
)
APPARMOR_PROFILES = ("/etc/apparmor.d/usr.sbin.clamd", "/etc/apparmor.d/usr.bin.freshclam",
                     "/etc/apparmor.d/usr.sbin.freshclam")
SELINUX_BOOLS = ("antivirus_can_scan_system", "clamd_use_jit")
BUILTIN_AGENT_DESKTOPS = ("gnome", "kde", "plasma", "cosmic", "budgie", "unity")


def _run(cmd: list[str], timeout: int = 4) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def _read_os_release() -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip('"')
    except OSError:
        pass
    return out


def _mode(path: Path) -> str | None:
    try:
        return oct(stat.S_IMODE(path.stat().st_mode))
    except OSError:
        return None


# ──────────────────────────────────────────────────────────────
# 1. Fakten sammeln
# ──────────────────────────────────────────────────────────────

def gather_facts(infected_dir: str | None = None) -> dict:
    f: dict = {}
    osr = _read_os_release()
    dist = detect_distro()
    f.update(
        distro_name=dist.get("name", ""), pm=dist.get("pm"), atomic=bool(dist.get("atomic")),
        os_id=osr.get("ID", ""), os_id_like=osr.get("ID_LIKE", ""), os_version=osr.get("VERSION_ID", ""),
        kernel=platform.release(), arch=platform.machine(),
        desktop=os.environ.get("XDG_CURRENT_DESKTOP", ""), session=os.environ.get("XDG_SESSION_TYPE", ""),
        systemd=su._systemd_user_available(), python=platform.python_version(),
    )
    try:
        from . import __version__
        f["app_version"] = __version__
    except Exception:
        f["app_version"] = "?"
    try:
        from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
        f["qt"] = f"Qt {QT_VERSION_STR} / PyQt {PYQT_VERSION_STR}"
    except Exception:
        f["qt"] = None

    tools = check_tools()
    f["tools"] = {k: {"found": tools[k]["found"], "path": tools[k].get("path") or "",
                      "version": tools[k].get("version") or ""}
                  for k in ("clamscan", "clamdscan", "freshclam", "clamd") if k in tools}

    # Datenbank
    db = su._clamav_db_dir()
    f["db_dir"] = str(db)
    ages = {}
    import time
    for name in su._SIGNATURE_FILES:
        try:
            ages[name] = int((time.time() - (db / name).stat().st_mtime) // 86400)
        except OSError:
            pass
    f["db_files"] = ages
    f["sig_age"] = su._signature_age_days(db)

    # Konfiguration
    clamd_conf = su._first_existing(su.CLAMD_CONF_PATHS)
    fresh_conf = su._first_existing(su.FRESHCLAM_CONF_PATHS)
    f["clamd_conf"] = str(clamd_conf) if clamd_conf else None
    f["freshclam_conf"] = str(fresh_conf) if fresh_conf else None
    f["clamd_example"] = su._conf_has_example(clamd_conf)
    f["freshclam_example"] = su._conf_has_example(fresh_conf)
    f["clamd_user"] = su._conf_value(clamd_conf, "User")
    sock = su._conf_value(clamd_conf, "LocalSocket")
    f["socket"] = sock
    f["socket_exists"] = bool(sock and Path(sock).exists())
    f["socket_mode"] = _mode(Path(sock)) if sock else None

    # Dienste
    units: dict[str, dict] = {}
    if f["systemd"]:
        for unit in su.CLAMD_SERVICES + su.FRESHCLAM_SERVICES:
            exists = su._unit_exists(unit)
            active = _run(["systemctl", "is-active", unit]) == "active" if exists else False
            units[unit] = {"exists": exists, "active": active}
    f["units"] = units
    f["clamd_running"] = su._check_clamd_running()

    # Rechte
    f["pkexec"] = shutil.which("pkexec")
    f["sudo"] = shutil.which("sudo")
    f["polkit_agents"] = [a for a in POLKIT_AGENTS
                          if _run(["pgrep", "-x", a[:15]]) or _run(["pgrep", "-f", a])]
    me = getpass.getuser()
    try:
        f["groups"] = sorted({("<user>" if grp.getgrgid(g).gr_name == me else grp.getgrgid(g).gr_name)
                              for g in os.getgroups()})
    except Exception:
        f["groups"] = []

    # SELinux / AppArmor
    f["selinux"] = _run(["getenforce"]) or None if shutil.which("getenforce") else None
    bools: dict[str, str] = {}
    if f["selinux"] and shutil.which("getsebool"):
        for line in _run(["getsebool", *SELINUX_BOOLS]).splitlines():
            if "-->" in line:
                k, _, v = line.partition("-->")
                bools[k.strip()] = v.strip()
    f["selinux_bools"] = bools
    try:
        f["apparmor"] = Path("/sys/module/apparmor/parameters/enabled").read_text().strip() == "Y"
    except OSError:
        f["apparmor"] = None
    f["apparmor_profiles"] = [p for p in APPARMOR_PROFILES if Path(p).exists()]

    # Zeitpläne
    f["cron_available"] = su._cron_available()
    f["cron_running"] = su._cron_daemon_running() if f["cron_available"] else False
    timer_dir = Path.home() / ".config" / "systemd" / "user"
    f["timers"] = len(list(timer_dir.glob("virenscan-*.timer"))) if timer_dir.is_dir() else 0
    try:
        f["cron_entries"] = len(su._cron_list(su._crontab_read())) if f["cron_available"] else 0
    except Exception:
        f["cron_entries"] = 0

    # Echtzeitschutz (clamonacc)
    status = oa.detect_status(f["systemd"])
    f["onaccess"] = {"state": status.state, "clamonacc": oa.find_clamonacc(),
                     "unit_file": oa.UNIT_PATH.exists(), "conf_file": oa.CONF_PATH.exists()}

    # Quarantäne
    q = {"path": infected_dir or "", "exists": False, "mode": None, "entries": 0}
    if infected_dir:
        qp = Path(infected_dir)
        q["exists"] = qp.is_dir()
        q["mode"] = _mode(qp)
        if q["exists"]:
            try:
                from .quarantine import QuarantineStore
                q["entries"] = len(QuarantineStore(qp).list_entries())
            except Exception:
                pass
    f["quarantine"] = q
    return f


# ──────────────────────────────────────────────────────────────
# 2. Hinweise ableiten (reine Logik)
# ──────────────────────────────────────────────────────────────

def derive_hints(f: dict) -> list[tuple[str, dict]]:
    h: list[tuple[str, dict]] = []
    tools = f.get("tools", {})
    if not tools.get("clamscan", {}).get("found"):
        h.append(("diag.hint_no_clamav", {}))
    for key, path in (("clamd_example", f.get("clamd_conf")), ("freshclam_example", f.get("freshclam_conf"))):
        if f.get(key):
            h.append(("diag.hint_example", {"path": path}))
    if not f.get("db_files"):
        h.append(("diag.hint_no_db", {"path": f.get("db_dir")}))
    elif (f.get("sig_age") or 0) > 7:
        h.append(("diag.hint_old_sigs", {"days": f.get("sig_age")}))

    units = f.get("units", {})
    clamd_units = [u for u in su.CLAMD_SERVICES if units.get(u, {}).get("exists")]
    if clamd_units and not f.get("clamd_running"):
        h.append(("diag.hint_clamd_stopped", {"unit": clamd_units[0]}))
    if tools.get("clamdscan", {}).get("found") and not clamd_units and f.get("systemd"):
        h.append(("diag.hint_no_clamd_unit", {}))
    if any(units.get(u, {}).get("active") for u in su.FRESHCLAM_SERVICES):
        h.append(("diag.hint_freshclam_service", {}))

    desktop = (f.get("desktop") or "").lower()
    if f.get("pkexec"):
        if not f.get("polkit_agents") and not any(d in desktop for d in BUILTIN_AGENT_DESKTOPS):
            h.append(("diag.hint_polkit_agent", {}))
    elif f.get("sudo"):
        h.append(("diag.hint_sudo_gui", {}))
    else:
        h.append(("diag.hint_no_privilege_tool", {}))

    if f.get("selinux", "") and f["selinux"].lower() == "enforcing":
        if f.get("clamd_running") and f.get("selinux_bools", {}).get("antivirus_can_scan_system") == "off":
            h.append(("diag.hint_selinux", {}))
    if f.get("apparmor") and f.get("apparmor_profiles") and f.get("clamd_running"):
        h.append(("diag.hint_apparmor", {}))

    if not f.get("systemd") and not f.get("cron_available"):
        h.append(("diag.hint_no_scheduler", {}))
    elif not f.get("systemd") and f.get("cron_available") and not f.get("cron_running"):
        h.append(("diag.hint_cron_stopped", {}))

    q = f.get("quarantine", {})
    if q.get("exists") and q.get("mode") not in (None, "0o700"):
        h.append(("diag.hint_quarantine_perms", {"mode": q.get("mode")}))
    onaccess = f.get("onaccess", {})
    if onaccess.get("state") == "failed":
        h.append(("diag.hint_onaccess_failed", {}))
        if (f.get("selinux") or "").lower() == "enforcing":
            h.append(("diag.hint_onaccess_selinux", {}))
    if onaccess.get("state") == "active" and not f.get("clamd_running"):
        h.append(("diag.hint_onaccess_no_clamd", {}))
    if f.get("atomic"):
        h.append(("diag.hint_atomic", {}))
    return h


# ──────────────────────────────────────────────────────────────
# 3. Bericht
# ──────────────────────────────────────────────────────────────

def _yn(v) -> str:
    return "yes" if v else "no"


def render_report(f: dict, hints: list[tuple[str, dict]] | None = None) -> str:
    hints = derive_hints(f) if hints is None else hints
    L: list[str] = []
    def sec(title): L.extend(["", f"== {title} =="])
    def kv(k, v): L.append(f"{k}: {v if v not in (None, '') else '-'}")

    L.append("Virenscanner diagnostics")
    sec("System")
    kv("Distribution", f"{f.get('distro_name')} (ID={f.get('os_id')}, ID_LIKE={f.get('os_id_like')}, VERSION_ID={f.get('os_version')})")
    kv("Package manager", f.get("pm")); kv("Immutable/atomic", _yn(f.get("atomic")))
    kv("Kernel", f"{f.get('kernel')} {f.get('arch')}")
    kv("Desktop / session", f"{f.get('desktop')} / {f.get('session')}")
    kv("systemd is init", _yn(f.get("systemd")))
    sec("Program")
    kv("Version", f.get("app_version")); kv("Python", f.get("python")); kv("Qt", f.get("qt"))
    sec("ClamAV tools")
    for k, t in f.get("tools", {}).items():
        kv(k, f"{t['path']} {t['version']}".strip() if t["found"] else "NOT FOUND")
    sec("Signature database")
    kv("Directory", f.get("db_dir"))
    for name, age in sorted(f.get("db_files", {}).items()):
        kv(f"  {name}", f"{age} day(s) old")
    kv("Newest signature age", f"{f['sig_age']} day(s)" if f.get("sig_age") is not None else "no database")
    sec("Configuration")
    kv("clamd.conf", f.get("clamd_conf")); kv("  'Example' line active", _yn(f.get("clamd_example")))
    kv("  User", f.get("clamd_user"))
    kv("  LocalSocket", f"{f.get('socket')} (exists: {_yn(f.get('socket_exists'))}, mode {f.get('socket_mode') or '-'})")
    kv("freshclam.conf", f.get("freshclam_conf")); kv("  'Example' line active", _yn(f.get("freshclam_example")))
    sec("Services")
    if f.get("systemd"):
        for unit, st in f.get("units", {}).items():
            kv(unit, ("active" if st["active"] else "inactive") if st["exists"] else "not installed")
    else:
        L.append("systemd not in use")
    kv("clamd running (any means)", _yn(f.get("clamd_running")))
    sec("Privileges")
    kv("pkexec", f.get("pkexec")); kv("sudo", f.get("sudo"))
    kv("Polkit agent processes", ", ".join(f.get("polkit_agents", [])) or "none found")
    kv("Groups", ", ".join(f.get("groups", [])))
    sec("Security frameworks")
    kv("SELinux", f.get("selinux") or "not present")
    for k, v in f.get("selinux_bools", {}).items():
        kv(f"  {k}", v)
    kv("AppArmor", {True: "enabled", False: "disabled", None: "not present"}[f.get("apparmor")])
    kv("  clamav profiles", ", ".join(f.get("apparmor_profiles", [])) or "none")
    sec("On-access scanning (real-time protection)")
    oa_facts = f.get("onaccess", {})
    kv("Service state", oa_facts.get("state")); kv("clamonacc", oa_facts.get("clamonacc") or "NOT FOUND")
    kv("Unit file", _yn(oa_facts.get("unit_file"))); kv("Config file", _yn(oa_facts.get("conf_file")))
    sec("Scheduling")
    kv("systemd user timers", f.get("timers")); kv("crontab available", _yn(f.get("cron_available")))
    kv("cron daemon running", _yn(f.get("cron_running"))); kv("cron entries (ours)", f.get("cron_entries"))
    sec("Quarantine")
    q = f.get("quarantine", {})
    kv("Directory", q.get("path")); kv("Exists", _yn(q.get("exists")))
    kv("Mode", q.get("mode")); kv("Files", q.get("entries"))
    sec("Hints")
    if hints:
        for key, params in hints:
            L.append("- " + tr(key, **params))
    else:
        L.append("- " + tr("diag.hint_none"))
    text = "\n".join(L) + "\n"
    return _anonymize(text)


def _anonymize(text: str) -> str:
    """Home-Verzeichnis -> ~, Benutzername -> <user>."""
    home = str(Path.home())
    text = text.replace(home, "~")
    try:
        user = getpass.getuser()
        if len(user) > 2:
            text = text.replace(f"/home/{user}", "~").replace(f"/{user}/", "/<user>/")
    except Exception:
        pass
    return text


def collect_report(infected_dir: str | None = None) -> str:
    """Komplett: Fakten sammeln, Hinweise ableiten, Text erzeugen."""
    return render_report(gather_facts(infected_dir))
