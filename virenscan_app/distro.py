#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Distributions-Erkennung, Paket-Tabellen und Werkzeug-Prüfung."""
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from .i18n import tr


def detect_distro() -> dict:
    checks = [
        ("/etc/debian_version",   "Debian/Ubuntu", "apt",    ["apt","install","-y"]),
        ("/etc/fedora-release",   "Fedora",         "dnf",    ["dnf","install","-y"]),
        ("/etc/arch-release",     "Arch Linux",     "pacman", ["pacman","-S","--needed","--noconfirm"]),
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

    # Atomic/Immutable-Systeme: dnf/zypper schreiben dort nicht ins Root-System.
    if Path("/run/ostree-booted").exists():          # Silverblue, Kinoite, Bazzite, …
        return {"name": os_release.get("PRETTY_NAME", "Fedora Atomic"), "pm": None,
                "install_cmd": [], "detected": True, "atomic": True,
                "note": tr("distro.atomic_ostree_note")}
    if os_release.get("ID", "").lower() in ("opensuse-microos", "opensuse-aeon", "opensuse-kalpa"):
        return {"name": os_release.get("PRETTY_NAME", "openSUSE MicroOS"), "pm": None,
                "install_cmd": [], "detected": True, "atomic": True,
                "note": tr("distro.atomic_microos_note")}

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
        # RHEL und Nachbauten liefern ClamAV nur über EPEL (Fedora selbst nicht)
        epel = did in ("rhel", "centos", "rocky", "almalinux", "ol")
        return {"name":name,"pm":"dnf",   "install_cmd":["dnf","install","-y"],          "detected":True,"note":"",
                "epel": epel}
    if any(x in combo for x in ["arch","manjaro","endeavour","garuda","artix","cachyos"]):
        return {"name":name,"pm":"pacman","install_cmd":["pacman","-S","--needed","--noconfirm"], "detected":True,"note":""}
    if any(x in combo for x in ["suse","opensuse"]):
        return {"name":name,"pm":"zypper","install_cmd":["zypper","install","-y"],       "detected":True,"note":""}

    # Letzter Ausweg: anhand vorhandener Paketmanager-Programme entscheiden
    for pm, cmd in (("pacman", ["pacman","-S","--needed","--noconfirm"]),
                    ("apt",    ["apt","install","-y"]),
                    ("dnf",    ["dnf","install","-y"]),
                    ("zypper", ["zypper","install","-y"])):
        if shutil.which(pm):
            return {"name": name, "pm": pm, "install_cmd": cmd, "detected": True, "note": ""}

    return {"name":name or tr("distro.unknown"),"pm":None,"install_cmd":[],"detected":False,"note":""}


PACKAGES = {
    "apt": {
        "clamscan":    "clamav",
        "clamdscan":   "clamav-daemon",
        "freshclam":   "clamav-freshclam",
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

def split_missing_packages(pm: str, tool_status: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Ordnet fehlende Werkzeuge ihren Paketen zu.
    Rückgabe: (Pflicht-Pakete, optionale Pakete) – ohne Duplikate; ein Paket,
    das Pflicht ist, steht nie zusätzlich bei den optionalen."""
    pkg_map = PACKAGES.get(pm, {})
    required: list[str] = []
    optional: list[str] = []
    for tool, info in tool_status.items():
        if info.get("found"):
            continue
        pkg = pkg_map.get(tool)
        if not pkg:
            continue
        target = required if info.get("required") else optional
        if pkg not in target:
            target.append(pkg)
    optional = [p for p in optional if p not in required]
    return required, optional


def build_install_argv(distro: dict, required: list[str], optional: list[str] | None = None) -> list[str]:
    """Baut den Installationsbefehl (ohne pkexec/sudo-Präfix) als ``sh -c``-Aufruf.

    - Pflichtpakete werden zuerst in EINEM Aufruf installiert; ihr Ergebnis
      bestimmt den Rückgabewert.
    - Optionale Pakete werden einzeln installiert. Ein falscher Paketname
      bricht so nie die Installation der Pflichtpakete ab.
    - Unter apt wird vorher die Paketliste aktualisiert (sonst scheitert die
      Installation auf frischen Systemen mit "Paket nicht gefunden").
    """
    optional = optional or []
    base = " ".join(shlex.quote(x) for x in distro["install_cmd"])
    lines: list[str] = []
    if distro.get("pm") == "apt":
        lines.append("apt update")           # Fehler hier sind nicht fatal
    if distro.get("epel"):
        lines.append("dnf install -y epel-release || true")   # RHEL/Rocky/Alma: ClamAV liegt in EPEL
    if required:
        lines.append(f"{base} {' '.join(shlex.quote(p) for p in required)}")
        lines.append("rc=$?")
    else:
        lines.append("rc=0")
    for pkg in optional:
        lines.append(f"{base} {shlex.quote(pkg)} || true")
    lines.append('exit "$rc"')
    return ["sh", "-c", "\n".join(lines)]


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
