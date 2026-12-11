# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Scan-Befehle: Ausschlüsse, Daemon-Modus, Quarantäne-Erkennung, Polkit-Hinweis."""
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, FakeTerminal, ere, HAVE_GREP
from virenscan_app import cli, quarantine as q
from virenscan_app.window_state import SCAN_TAB
from virenscan_app.ui import tab_scan
from virenscan_app.ui.tab_scan import ScanTabMixin


class FakeScan:
    """Minimale Attrappe mit den Methoden des Scan-Tabs, die getestet werden."""
    _track_quarantine = ScanTabMixin._track_quarantine
    _quarantine_exclude_flags = ScanTabMixin._quarantine_exclude_flags
    _without_quarantine = ScanTabMixin._without_quarantine
    _on_terminal_line = ScanTabMixin._on_terminal_line

    def __init__(self, infected_dir, scanner="clamscan", whitelist=None):
        self.infected_dir = str(infected_dir)
        self.scanner_cmd = scanner
        self.config = {}
        self._wl = whitelist or []
        self.terminal = FakeTerminal()
        self._terminal_buffer = []

    def _whitelist_flags(self):
        return self._wl


class BuildScanCommand(HomeTestCase):
    def _cmd(self, scanner, whitelist, sudo):
        fake = FakeScan(self.home / "Q", scanner, whitelist)
        with mock.patch.object(tab_scan, "_needs_sudo", lambda p: sudo), \
                mock.patch.object(tab_scan, "_sudo", lambda: "pkexec"), \
                mock.patch.object(tab_scan, "_io_nice_prefix", lambda: []):
            return ScanTabMixin._build_scan_cmd(fake, paths=["/etc"]), fake

    def test_daemon_without_whitelist_gets_no_exclude_flags(self):
        cmd, _ = self._cmd("clamdscan", [], True)
        self.assertIn("clamdscan", cmd)
        self.assertFalse([a for a in cmd if a.startswith("--exclude")], cmd)

    def test_daemon_with_whitelist_falls_back_to_clamscan(self):
        cmd, fake = self._cmd("clamdscan", ["--exclude-dir=^/x(/|$)"], True)
        self.assertIn("clamscan", cmd)
        self.assertNotIn("clamdscan", cmd)
        self.assertIn("--exclude-dir=^/x(/|$)", cmd)
        self.assertTrue(fake.terminal.lines)           # Hinweis ausgegeben

    def test_disabled_and_custom_folder_names_reach_the_command(self):
        fake = FakeScan(self.home / "Q", "clamscan")
        fake.config = {"exclude_disabled": ["dist", "build"], "exclude_custom": ["Mein Cache"]}
        with mock.patch.object(tab_scan, "_needs_sudo", lambda p: False), mock.patch.object(tab_scan, "_sudo", lambda: "pkexec"), \
                mock.patch.object(tab_scan, "_io_nice_prefix", lambda: []):
            cmd = ScanTabMixin._build_scan_cmd(fake, paths=["/etc"])
        flags = [a for a in cmd if a.startswith("--exclude-dir=")]
        self.assertFalse([f for f in flags if "dist" in f or "build" in f])
        self.assertTrue([f for f in flags if "Mein Cache" in f])
        self.assertTrue([f for f in flags if "node_modules" in f])

    def test_clamscan_gets_static_and_quarantine_excludes(self):
        cmd, fake = self._cmd("clamscan", [], False)
        self.assertIn("clamscan", cmd)
        flags = [a for a in cmd if a.startswith("--exclude-dir=")]
        self.assertGreater(len(flags), 5)
        self.assertTrue(any("Q" in a for a in flags), flags)    # Quarantäne-Ordner
        self.assertFalse(fake.terminal.lines)


class QuarantineTracking(HomeTestCase):
    def test_interleaved_output_is_matched_per_file(self):
        qs = self.home / "qscan"
        q.ensure_dir(qs)
        for n in ("x.exe", "y.exe"):
            (qs / n).write_text(n)
        fake = FakeScan(qs)
        for line in ("/home/u/x.exe: Win.A FOUND", "/home/u/z/ok.txt: OK", "/home/u/y.exe: Win.B FOUND",
                     f"/home/u/y.exe: moved to '{qs / 'y.exe'}'", f"/home/u/x.exe: moved to '{qs / 'x.exe'}'"):
            fake._on_terminal_line(line)
        entries = {e["name"]: e for e in q.QuarantineStore(qs).list_entries()}
        self.assertEqual(entries["x.exe"]["signature"], "Win.A")
        self.assertEqual(entries["y.exe"]["signature"], "Win.B")
        self.assertEqual(entries["x.exe"]["original"], "/home/u/x.exe")
        self.assertEqual(len(fake.terminal.lines), 5)
        self.assertEqual(fake.__dict__["_pending_found"], {})

    def test_missing_file_does_not_raise(self):
        qs = self.home / "qscan"
        q.ensure_dir(qs)
        FakeScan(qs)._track_quarantine(f"/home/u/q.exe: moved to '{qs / 'gibtsnicht'}'")

    @unittest.skipUnless(HAVE_GREP, "grep nicht vorhanden")
    def test_quarantine_is_excluded_from_scans(self):
        qs = self.home / "qscan"
        qs.mkdir()
        fake = FakeScan(qs)
        rx = fake._quarantine_exclude_flags()[0].split("=", 1)[1]
        real = str(qs.resolve())
        self.assertTrue(ere(rx, real) and ere(rx, real + "/x.exe"))
        self.assertFalse(ere(rx, real + "2/x"))
        self.assertEqual(fake._without_quarantine([real + "/x.exe", "/home/u/ok.sh", real + "2/f"]),
                         ["/home/u/ok.sh", real + "2/f"])


class PolkitHint(unittest.TestCase):
    def test_hint_is_shown_once(self):
        fake = FakeScan("/tmp/q")
        fake._track_quarantine = lambda line: None
        for _ in range(2):
            fake._on_terminal_line("Error: No authentication agent found.")
        self.assertEqual(sum("olkit" in l for l in fake.terminal.lines), 1, fake.terminal.lines)

    def test_normal_lines_do_not_trigger_it(self):
        fake = FakeScan("/tmp/q")
        fake._track_quarantine = lambda line: None
        fake._on_terminal_line("/home/u/a: OK")
        self.assertEqual(len(fake.terminal.lines), 1)


class CliScanFake:
    """Attrappe des Scan-Tabs für Aufrufe von der Kommandozeile."""
    _validate_scan_path = ScanTabMixin._validate_scan_path
    _validate_infected_dir = ScanTabMixin._validate_infected_dir
    _scan_given_paths = ScanTabMixin._scan_given_paths
    apply_cli_request = ScanTabMixin.apply_cli_request

    def __init__(self, infected_dir):
        self.infected_dir = str(infected_dir)
        self.terminal = FakeTerminal()
        self.tabs = mock.Mock()
        self.custom_path = mock.Mock()
        self.runs = []

    def _build_scan_cmd(self, paths=None, **kw):
        return ["scan", *paths]

    def _run_command(self, cmd, label="", mode="scan", scan_paths=None):
        self.runs.append((cmd, label, scan_paths))


class CommandLineScan(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.outside = Path(tempfile.mkdtemp(prefix="virenscan-outside-"))     # ausserhalb von HOME
        (self.outside / "usb").mkdir()
        (self.outside / "doc.pdf").write_text("x")
        (self.home / "work").mkdir()
        self.fake = CliScanFake(self.home / "Q")
        patcher = mock.patch.object(tab_scan, "tr", lambda k, **kw: f"{k}:{sorted(kw.items())}")
        patcher.start()
        self.addCleanup(patcher.stop)

    def request(self, *paths, scan=True, errors=()):
        return cli.CliRequest(paths=[str(p) for p in paths], scan=scan, errors=list(errors))

    def test_opens_the_scan_tab_and_prefills_the_path(self):
        self.fake.apply_cli_request(self.request(self.home / "work", scan=False))
        self.fake.tabs.setCurrentIndex.assert_called_once_with(SCAN_TAB)
        self.fake.custom_path.setText.assert_called_once_with(str(self.home / "work"))
        self.assertEqual(self.fake.runs, [])                     # ohne --scan wird nichts gestartet

    def test_scan_starts_immediately_for_a_folder_inside_home(self):
        self.fake.apply_cli_request(self.request(self.home / "work"))
        [(cmd, label, scan_paths)] = self.fake.runs
        self.assertEqual(scan_paths, [str((self.home / "work").resolve())])
        self.assertIn("scan.label_custom", label)

    def test_folders_and_files_outside_home_are_allowed_for_explicit_paths(self):
        self.fake.apply_cli_request(self.request(self.outside / "usb", self.outside / "doc.pdf"))
        [(cmd, label, scan_paths)] = self.fake.runs
        self.assertEqual(scan_paths, [str((self.outside / "usb").resolve()), str((self.outside / "doc.pdf").resolve())])
        self.assertIn("scan.label_selection", label)
        self.assertIn("2", label)

    def test_errors_are_shown_and_valid_paths_are_still_scanned(self):
        self.fake.apply_cli_request(self.request(self.home / "work", errors=[("cli.err_remote", "smb://x/y")]))
        self.assertTrue(any("cli.err_remote" in l and "smb://x/y" in l for l in self.fake.terminal.lines))
        self.assertEqual(len(self.fake.runs), 1)

    def test_only_errors_no_scan(self):
        self.fake.apply_cli_request(self.request(scan=True, errors=[("cli.err_not_found", "/x")]))
        self.assertEqual(self.fake.runs, [])
        self.assertEqual(len(self.fake.terminal.lines), 1)
        self.fake.custom_path.setText.assert_not_called()

    def test_a_vanished_path_stops_the_scan(self):
        self.fake.apply_cli_request(self.request(self.home / "work", self.home / "weg"))
        self.assertEqual(self.fake.runs, [])
        self.assertTrue(any("scan.err_invalid_path" in l for l in self.fake.terminal.lines))

    def test_symlink_is_scanned_at_its_real_location(self):
        # Hinweis: _validate_path löst Symlinks auf, bevor _check_symlink sie prüft –
        # die Rückfrage "Pfad ist ein Symlink" erscheint daher nie. Dieses Verhalten
        # ist bereits vorhanden; der Test hält fest, was tatsächlich passiert.
        link = self.home / "link"
        link.symlink_to(self.home / "work")
        self.fake.apply_cli_request(self.request(link))
        [(cmd, label, scan_paths)] = self.fake.runs
        self.assertEqual(scan_paths, [str((self.home / "work").resolve())])

    def test_infected_dir_symlink_blocks_the_scan(self):
        (self.home / "realq").mkdir()
        (self.home / "Q").symlink_to(self.home / "realq")
        self.fake.apply_cli_request(self.request(self.home / "work"))
        self.assertEqual(self.fake.runs, [])

    def test_the_manual_input_field_still_refuses_paths_outside_home(self):
        self.assertIsNone(self.fake._validate_scan_path(str(self.outside / "usb")))
        self.assertTrue(any("scan.err_invalid_path" in l for l in self.fake.terminal.lines))
        self.assertIsNotNone(self.fake._validate_scan_path(str(self.home / "work")))


if __name__ == "__main__":
    unittest.main()
