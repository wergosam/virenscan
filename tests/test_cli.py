# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Kommandozeile: Qt-Optionen trennen, Pfade/URIs prüfen, Optionen ohne Fenster."""
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase
from virenscan_app import cli, integration


class SplitQtArgs(unittest.TestCase):
    def test_qt_options_with_values_are_separated(self):
        ours, qt = cli.split_qt_args(["-platform", "offscreen", "--scan", "/tmp", "-style", "fusion"])
        self.assertEqual(ours, ["--scan", "/tmp"])
        self.assertEqual(qt, ["-platform", "offscreen", "-style", "fusion"])

    def test_value_of_a_qt_option_is_never_taken_as_a_path(self):
        ours, _ = cli.split_qt_args(["-platform", "xcb", "/tmp"])
        self.assertEqual(ours, ["/tmp"])

    def test_double_dash_ends_the_search(self):
        ours, qt = cli.split_qt_args(["--scan", "--", "-platform", "-x"])
        self.assertEqual(ours, ["--scan", "--", "-platform", "-x"])
        self.assertEqual(qt, [])

    def test_single_dash_flags_without_value(self):
        ours, qt = cli.split_qt_args(["-reverse", "/tmp"])
        self.assertEqual((ours, qt), (["/tmp"], ["-reverse"]))

    def test_empty(self):
        self.assertEqual(cli.split_qt_args([]), ([], []))


class NormalizePath(HomeTestCase):
    def test_absolute_and_relative(self):
        (self.home / "a b").mkdir()
        self.assertEqual(cli.normalize_path(str(self.home / "a b")), (str(self.home / "a b"), None))
        self.assertEqual(cli.normalize_path("a b", cwd=str(self.home)), (str(self.home / "a b"), None))
        self.assertEqual(cli.normalize_path("./a b/../a b", cwd=str(self.home)), (str(self.home / "a b"), None))

    def test_tilde(self):
        (self.home / "Downloads").mkdir()
        self.assertEqual(cli.normalize_path("~/Downloads"), (str(self.home / "Downloads"), None))

    def test_file_uris(self):
        d = self.home / "Ärger & Spaß"
        d.mkdir()
        from urllib.parse import quote
        self.assertEqual(cli.normalize_path("file://" + quote(str(d))), (str(d), None))
        self.assertEqual(cli.normalize_path("file://localhost" + quote(str(d))), (str(d), None))

    def test_remote_and_missing_and_empty(self):
        self.assertEqual(cli.normalize_path("smb://server/share/x"), (None, "cli.err_remote"))
        self.assertEqual(cli.normalize_path("sftp://host/home/u"), (None, "cli.err_remote"))
        self.assertEqual(cli.normalize_path("file://otherhost/etc"), (None, "cli.err_remote"))
        self.assertEqual(cli.normalize_path(str(self.home / "gibtsnicht")), (None, "cli.err_not_found"))
        self.assertEqual(cli.normalize_path("   "), (None, "cli.err_empty"))

    def test_file_names_with_dashes_and_odd_characters(self):
        odd = self.home / "-x $HOME `id`; 50%.txt"
        odd.write_text("x")
        self.assertEqual(cli.normalize_path(str(odd)), (str(odd), None))


class ParseArgs(HomeTestCase):
    def test_defaults(self):
        req = cli.parse_args([])
        self.assertEqual((req.paths, req.errors, req.scan, req.version), ([], [], False, False))

    def test_paths_are_deduplicated_and_errors_collected(self):
        (self.home / "d").mkdir()
        req = cli.parse_args(["--scan", str(self.home / "d"), str(self.home / "d") + "/", "smb://x/y", str(self.home / "nix")])
        self.assertTrue(req.scan)
        self.assertEqual(req.paths, [str(self.home / "d")])
        self.assertEqual([e for e, _ in req.errors], ["cli.err_remote", "cli.err_not_found"])

    def test_double_dash_allows_file_names_starting_with_a_dash(self):
        odd = self.home / "-weird"
        odd.write_text("x")
        req = cli.parse_args(["--scan", "--", str(odd)])
        self.assertEqual(req.paths, [str(odd)])
        req = cli.parse_args(["--scan", "--", "-weird"], cwd=str(self.home))
        self.assertEqual(req.paths, [str(odd)])

    def test_flags(self):
        self.assertTrue(cli.parse_args(["--version"]).version)
        self.assertTrue(cli.parse_args(["--install-integration"]).install_integration)
        self.assertTrue(cli.parse_args(["--remove-integration"]).remove_integration)

    def test_help_and_unknown_options_exit(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as c:
            cli.parse_args(["--help"])
        self.assertEqual(c.exception.code, 0)
        self.assertIn("--scan", out.getvalue())
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as c:
            cli.parse_args(["--gibtsnicht"])
        self.assertEqual(c.exception.code, 2)


class RunWithoutWindow(HomeTestCase):
    def setUp(self):
        super().setUp()
        for env, sub in (("XDG_DATA_HOME", ".local/share"), ("XDG_CONFIG_HOME", ".config")):
            patcher = mock.patch.dict(os.environ, {env: str(self.home / sub)})
            patcher.start()
            self.addCleanup(patcher.stop)
        self.lines: list[str] = []

    def run_(self, *argv, which=None):
        req = cli.parse_args(list(argv))
        with mock.patch.object(integration.shutil, "which", which or (lambda name: None)):
            return cli.run_non_gui(req, "/nonexistent/virenscan.py", out=self.lines.append)

    def test_normal_start_returns_none(self):
        self.assertIsNone(self.run_())
        self.assertIsNone(self.run_("--scan"))

    def test_version(self):
        from virenscan_app import __version__
        self.assertEqual(self.run_("--version"), 0)
        self.assertEqual(self.lines, [f"virenscanner {__version__}"])

    def test_install_without_any_file_manager_fails_with_a_hint(self):
        self.assertEqual(self.run_("--install-integration"), 1)
        self.assertEqual(len(self.lines), 1)

    def test_install_and_remove(self):
        installed = lambda name: f"/usr/bin/{name}" if name in ("dolphin", "nemo", "virenscanner") else None
        self.assertEqual(self.run_("--install-integration", which=installed), 0)
        self.assertTrue((self.home / ".local/share/kio/servicemenus/virenscanner-scan.desktop").exists())
        self.assertTrue((self.home / ".local/share/nemo/actions/virenscanner.nemo_action").exists())
        self.lines.clear()
        self.assertEqual(self.run_("--remove-integration"), 0)
        self.assertFalse((self.home / ".local/share/kio/servicemenus/virenscanner-scan.desktop").exists())
        self.assertEqual(len(self.lines) - 1, 2)         # Meldung + 2 entfernte Dateien


if __name__ == "__main__":
    unittest.main()
