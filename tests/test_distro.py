# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Distributionserkennung, Paketzuordnung und Installationsbefehle."""
import builtins
import io
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tests import env_with_path, stub_commands
from virenscan_app import distro

MATRIX = [
    # Name, os-release, vorhandene Marker-Dateien, erwarteter pm, atomic
    ("Debian",     'ID=debian', ["/etc/debian_version"], "apt", False),
    ("Ubuntu",     'ID=ubuntu\nID_LIKE=debian', ["/etc/debian_version"], "apt", False),
    ("Mint",       'ID=linuxmint\nID_LIKE="ubuntu debian"', ["/etc/debian_version"], "apt", False),
    ("Pop!_OS",    'ID=pop\nID_LIKE="ubuntu debian"', ["/etc/debian_version"], "apt", False),
    ("Fedora",     'ID=fedora', ["/etc/fedora-release"], "dnf", False),
    ("Nobara",     'ID=nobara\nID_LIKE="rhel centos fedora"', ["/etc/fedora-release"], "dnf", False),
    ("Rocky",      'ID=rocky\nID_LIKE="rhel centos fedora"', [], "dnf", False),
    ("Arch",       'ID=arch', ["/etc/arch-release"], "pacman", False),
    ("Manjaro",    'ID=manjaro\nID_LIKE=arch', ["/etc/arch-release"], "pacman", False),
    ("EndeavourOS", 'ID=endeavouros\nID_LIKE=arch', ["/etc/arch-release"], "pacman", False),
    ("Artix",      'ID=artix', [], "pacman", False),
    ("Tumbleweed", 'ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"', [], "zypper", False),
    ("Leap",       'ID="opensuse-leap"\nID_LIKE="suse opensuse"', [], "zypper", False),
    ("Silverblue", 'ID=fedora\nVARIANT_ID=silverblue', ["/etc/fedora-release", "/run/ostree-booted"], None, True),
    ("Bazzite",    'ID=bazzite\nID_LIKE=fedora', ["/etc/fedora-release", "/run/ostree-booted"], None, True),
    ("MicroOS",    'ID="opensuse-microos"\nID_LIKE="suse opensuse opensuse-tumbleweed"', [], None, True),
]


def detect(os_release: str, markers: list[str]) -> dict:
    """Führt detect_distro() gegen ein simuliertes System aus."""
    real_exists, real_open = Path.exists, builtins.open

    def fake_exists(self):
        s = str(self)
        return (s in markers) if s.startswith(("/etc/", "/run/ostree")) else real_exists(self)

    def fake_open(p, *a, **k):
        return io.StringIO(os_release) if str(p) == "/etc/os-release" else real_open(p, *a, **k)

    with mock.patch.object(Path, "exists", fake_exists), mock.patch.object(builtins, "open", fake_open), \
            mock.patch.object(distro.shutil, "which", lambda c: None):
        return distro.detect_distro()


class Detection(unittest.TestCase):
    def test_matrix(self):
        for name, osr, markers, pm, atomic in MATRIX:
            with self.subTest(name):
                r = detect(osr, markers)
                self.assertEqual(r["pm"], pm, r)
                self.assertEqual(bool(r.get("atomic")), atomic)
                if atomic:
                    self.assertTrue(r["note"])
                if pm == "pacman":
                    self.assertNotIn("-Syu", r["install_cmd"])
                    self.assertIn("--needed", r["install_cmd"])

    def test_epel_only_for_rhel_family(self):
        for name, osr, markers, want in [
            ("Rocky", 'ID=rocky\nID_LIKE="rhel centos fedora"', [], True),
            ("RHEL", 'ID=rhel\nID_LIKE=fedora', [], True),
            ("Alma", 'ID=almalinux\nID_LIKE="rhel centos fedora"', [], True),
            ("Fedora", 'ID=fedora', ["/etc/fedora-release"], False),
            ("Nobara", 'ID=nobara\nID_LIKE="rhel centos fedora"', ["/etc/fedora-release"], False),
        ]:
            with self.subTest(name):
                self.assertEqual(bool(detect(osr, markers).get("epel")), want)


class Packages(unittest.TestCase):
    STATUS = {k: {"found": False, "required": v["required"]} for k, v in distro.TOOL_LABELS.items()}

    def test_required_and_optional_do_not_overlap(self):
        for pm in ("apt", "dnf", "pacman", "zypper"):
            with self.subTest(pm):
                req, opt = distro.split_missing_packages(pm, self.STATUS)
                self.assertFalse(set(req) & set(opt))
                self.assertIn("clamav", req)

    def test_debian_family_installs_freshclam_package(self):
        self.assertEqual(distro.PACKAGES["apt"]["freshclam"], "clamav-freshclam")
        req, _ = distro.split_missing_packages("apt", self.STATUS)
        self.assertIn("clamav-freshclam", req)


class InstallScript(unittest.TestCase):
    CMDS = {"apt": ["apt", "install", "-y"], "dnf": ["dnf", "install", "-y"],
            "pacman": ["pacman", "-S", "--needed", "--noconfirm"], "zypper": ["zypper", "install", "-y"]}

    def _argv(self, pm):
        req, opt = distro.split_missing_packages(pm, Packages.STATUS)
        return distro.build_install_argv({"pm": pm, "install_cmd": self.CMDS[pm]}, req, opt), req, opt

    def _stubs(self, body):
        return stub_commands(("apt", "dnf", "pacman", "zypper"), body)

    def test_syntax_valid(self):
        for pm in self.CMDS:
            with self.subTest(pm):
                argv, _, _ = self._argv(pm)
                self.assertEqual(subprocess.run(["sh", "-n", "-c", argv[2]]).returncode, 0)

    def test_failing_optional_package_does_not_fail_the_install(self):
        for pm in self.CMDS:
            with self.subTest(pm):
                argv, req, opt = self._argv(pm)
                bin_dir, log = self._stubs(f'for a in "$@"; do [ "$a" = "{opt[0]}" ] && exit 100; done\nexit 0')
                self.assertEqual(subprocess.run(argv, env=env_with_path(bin_dir)).returncode, 0)
                lines = log.read_text().splitlines()
                self.assertEqual(sum(1 for l in lines if all(p in l.split() for p in req)), 1)   # ein Aufruf
                if pm == "apt":
                    self.assertTrue(lines[0].endswith("apt update"), lines[0])

    def test_failing_required_package_is_reported(self):
        for pm in self.CMDS:
            with self.subTest(pm):
                argv, _, _ = self._argv(pm)
                bin_dir, _ = self._stubs('for a in "$@"; do [ "$a" = "clamav" ] && exit 7; done\nexit 0')
                self.assertEqual(subprocess.run(argv, env=env_with_path(bin_dir)).returncode, 7)

    def test_special_characters_are_quoted(self):
        argv = distro.build_install_argv({"pm": "dnf", "install_cmd": ["dnf", "install", "-y"]}, ["a b; rm -rf /"])
        self.assertIn("'a b; rm -rf /'", argv[2])

    def test_epel_is_enabled_before_installing(self):
        argv = distro.build_install_argv({"pm": "dnf", "install_cmd": ["dnf", "install", "-y"], "epel": True}, ["clamav"], [])
        self.assertLess(argv[2].index("epel-release"), argv[2].index("clamav"))
        self.assertEqual(subprocess.run(["sh", "-n", "-c", argv[2]]).returncode, 0)

    def test_no_epel_on_fedora(self):
        argv = distro.build_install_argv({"pm": "dnf", "install_cmd": ["dnf", "install", "-y"]}, ["clamav"], [])
        self.assertNotIn("epel", argv[2])


if __name__ == "__main__":
    unittest.main()
