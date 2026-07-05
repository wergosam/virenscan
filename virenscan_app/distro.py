#!/usr/bin/env python3
"""Distributions-Erkennung, Paket-Tabellen und Werkzeug-Prüfung."""
import re
import shutil
import subprocess
from pathlib import Path

from .i18n import tr


def detect_distro() -> dict:
    checks = [
        ("/etc/debian_version",   "Debian/Ubuntu", "apt",    ["apt","install","-y"]),
        ("/etc/fedora-release",   "Fedora",         "dnf",    ["dnf","install","-y"]),
        ("/etc/arch-release",     "Arch Linux",     "pacman", ["pacman","-Syu","--noconfirm"]),
        ("/etc/opensuse-release", "openSUSE",       "zypper", ["zypper","install","-y"]),
        ("/etc/gentoo-release",   "Gentoo",         "emerge", ["emerge"]),
        ("/etc/alpine-release",   "Alpine",         "apk",    ["apk","add"]),
        ("/etc/void-release",     "Void Linux",     "xbps",   ["xbps-install","-y"]),
    ]
    os_release: dict[str,str] = {}
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if "=" in line:
                    k, _, v = line.strip().partition("=")
                    os_release[k] = v.strip('"')
    except Exception:
        pass

    if Path("/etc/NIXOS").exists() or os_release.get("ID","").lower() == "nixos":
        return {"name":"NixOS","pm":None,"install_cmd":[],"detected":True,
                "note": tr("distro.nixos_note")}

    for path, name, pm, cmd in checks:
        if Path(path).exists():
            return {"name":name,"pm":pm,"install_cmd":cmd,"detected":True,"note":""}

    did  = os_release.get("ID","").lower()
    dlike= os_release.get("ID_LIKE","").lower()
    name = os_release.get("PRETTY_NAME", tr("distro.unknown"))
    combo = did + dlike

    if any(x in combo for x in ["debian","ubuntu","mint","pop","elementary","kali","mx"]):
        return {"name":name,"pm":"apt",   "install_cmd":["apt","install","-y"],          "detected":True,"note":""}
    if any(x in combo for x in ["fedora","rhel","centos","rocky","alma"]):
        return {"name":name,"pm":"dnf",   "install_cmd":["dnf","install","-y"],          "detected":True,"note":""}
    if any(x in combo for x in ["arch","manjaro","endeavour","garuda"]):
        return {"name":name,"pm":"pacman","install_cmd":["pacman","-Syu","--noconfirm"], "detected":True,"note":""}
    if any(x in combo for x in ["suse","opensuse"]):
        return {"name":name,"pm":"zypper","install_cmd":["zypper","install","-y"],       "detected":True,"note":""}

    return {"name":name or tr("distro.unknown"),"pm":None,"install_cmd":[],"detected":False,"note":""}


PACKAGES = {
    "apt": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav-daemon",
        "freshclam":   "clamav",
        "clamd":       "clamav-daemon",
        "clamtk":      "clamtk",
        "curl":        "curl",
        "wget":        "wget",
        "flatpak":     "flatpak",
        "snap":        "snapd",
        "notify-send": "libnotify-bin",
        "xdg-open":    "xdg-utils",
        "ping":        "iputils-ping",
    },
    "dnf": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav",
        "freshclam":   "clamav-update",
        "clamd":       "clamd",
        "clamtk":      "clamtk",
        "curl":        "curl",
        "wget":        "wget",
        "flatpak":     "flatpak",
        "notify-send": "libnotify",
        "xdg-open":    "xdg-utils",
        "ping":        "iputils",
    },
    "pacman": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav",
        "freshclam":   "clamav",
        "clamd":       "clamav",
        "clamtk":      "clamtk",
        "curl":        "curl",
        "wget":        "wget",
        "flatpak":     "flatpak",
        "notify-send": "libnotify",
        "xdg-open":    "xdg-utils",
        "ping":        "iputils",
        # util-linux (ionice) und coreutils (nice) sind immer vorinstalliert
    },
    "zypper": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav",
        "freshclam":   "clamav",
        "clamd":       "clamav",
        "clamtk":      "clamtk",
        "curl":        "curl",
        "wget":        "wget",
        "flatpak":     "flatpak",
        "notify-send": "libnotify-tools",
        "xdg-open":    "xdg-utils",
        "ping":        "iputils",
    },
    "apk": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav",
        "freshclam":   "clamav",
        "curl":        "curl",
        "wget":        "wget",
        "notify-send": "libnotify",
        "ping":        "iputils",
    },
    "xbps": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav",
        "freshclam":   "clamav",
        "curl":        "curl",
        "wget":        "wget",
        "notify-send": "libnotify",
    },
    "emerge": {
        "clamscan":    "app-antivirus/clamav",
        "clamdscan":   "app-antivirus/clamav",
        "freshclam":   "app-antivirus/clamav",
        "curl":        "net-misc/curl",
        "wget":        "net-misc/wget",
        "flatpak":     "sys-apps/flatpak",
        "notify-send": "x11-libs/libnotify",
    },
}

# key -> {cmd, required, group}
# Anzeigename & Beschreibung kommen aus den Sprachdateien (tool.<key>.name / .desc),
# damit sie automatisch mit der Oberfläche mitübersetzt werden.
TOOL_LABELS = {
    # ── ClamAV – Pflicht ──────────────────────────────────────────────
    "clamscan":    {"cmd": "clamscan",    "required": True,  "group": "clamav"},
    "freshclam":   {"cmd": "freshclam",   "required": True,  "group": "clamav"},
    "clamdscan":   {"cmd": "clamdscan",   "required": False, "group": "clamav"},
    "clamd":       {"cmd": "clamd",       "required": False, "group": "clamav"},
    "clamtk":      {"cmd": "clamtk",      "required": False, "group": "clamav"},
    # ── System-Tools ──────────────────────────────────────────────────
    "du":          {"cmd": "du",          "required": True,  "group": "system"},
    "find":        {"cmd": "find",        "required": True,  "group": "system"},
    "nice":        {"cmd": "nice",        "required": False, "group": "system"},
    "ionice":      {"cmd": "ionice",      "required": False, "group": "system"},
    "pkexec":      {"cmd": "pkexec",      "required": False, "group": "system"},
    "sudo":        {"cmd": "sudo",        "required": False, "group": "system"},
    "xdg-open":    {"cmd": "xdg-open",    "required": False, "group": "system"},
    "notify-send": {"cmd": "notify-send", "required": False, "group": "system"},
    "systemctl":   {"cmd": "systemctl",   "required": False, "group": "system"},
    "journalctl":  {"cmd": "journalctl",  "required": False, "group": "system"},
    # ── Netzwerk ──────────────────────────────────────────────────────
    "wget":        {"cmd": "wget",        "required": False, "group": "network"},
    "curl":        {"cmd": "curl",        "required": False, "group": "network"},
    "ping":        {"cmd": "ping",        "required": False, "group": "network"},
    # ── Paket-Manager (nur Info) ───────────────────────────────────────
    "apt":         {"cmd": "apt",         "required": False, "group": "pm"},
    "pacman":      {"cmd": "pacman",      "required": False, "group": "pm"},
    "dnf":         {"cmd": "dnf",         "required": False, "group": "pm"},
    "zypper":      {"cmd": "zypper",      "required": False, "group": "pm"},
    "flatpak":     {"cmd": "flatpak",     "required": False, "group": "pm"},
    "snap":        {"cmd": "snap",        "required": False, "group": "pm"},
}


def check_tools() -> dict[str, dict]:
    """Prüft alle in TOOL_LABELS definierten Programme.
    Rückgabe: {key: {found, path, version, name, desc, required, group}}
    Name/Beschreibung werden live aus den Sprachdateien übersetzt.
    """
    result = {}
    for key, info in TOOL_LABELS.items():
        cmd, required, group = info["cmd"], info["required"], info["group"]
        path = shutil.which(cmd)
        version = ""
        if path:
            # Versionsnummer nur für reine CLI-Tools abfragen.
            # GUI-Apps wie clamtk oder xdg-open niemals starten!
            _NO_VERSION = {"clamtk", "xdg-open", "notify-send",
                           "pkexec", "snap", "flatpak"}
            if cmd not in _NO_VERSION:
                for flag in ("--version", "-V"):
                    try:
                        r = subprocess.run(
                            [cmd, flag],
                            capture_output=True, text=True, timeout=3,
                            env={**__import__("os").environ,
                                 "DISPLAY": "",
                                 "WAYLAND_DISPLAY": ""},
                        )
                        out = (r.stdout + r.stderr).strip().splitlines()
                        if out:
                            line = out[0][:60]
                            m = re.search(r"\d+\.\d+[\w.\-]*", line)
                            if m:
                                version = m.group(0)
                                break
                    except Exception:
                        pass
        result[key] = {
            "found":    path is not None,
            "path":     path or "",
            "version":  version,
            "name":     tr(f"tool.{key}.name"),
            "desc":     tr(f"tool.{key}.desc"),
            "required": required,
            "group":    group,
        }
    # Flatpak-Fallback für clamscan
    if not result["clamscan"]["found"] and shutil.which("flatpak"):
        try:
            r = subprocess.run(["flatpak","list","--app","--columns=application"],
                               capture_output=True, text=True, timeout=5)
            if any("clamav" in l.lower() for l in r.stdout.splitlines()):
                result["clamscan"]["found"] = True
                result["clamscan"]["path"]  = "(flatpak)"
        except Exception:
            pass
    return result
