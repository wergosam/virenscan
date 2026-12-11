# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""ClamAV-Konfiguration, Signaturen, Dienste und das freshclam-Skript."""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, env_with_path, stub_commands
from virenscan_app import system_utils as su


class SignatureAge(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_no_database(self):
        self.assertIsNone(su._signature_age_days(self.d))

    def test_newest_file_counts_when_cvd_and_cld_exist(self):
        old, new = self.d / "daily.cvd", self.d / "daily.cld"
        old.write_text("o"); new.write_text("n")
        now = time.time()
        os.utime(old, (now - 20 * 86400,) * 2)
        os.utime(new, (now - 86400 - 60,) * 2)
        self.assertEqual(su._signature_age_days(self.d), 1)
        new.unlink()
        self.assertEqual(su._signature_age_days(self.d), 20)

    def test_uses_directory_from_configuration(self):
        (self.d / "daily.cld").write_text("x")
        os.utime(self.d / "daily.cld", (time.time() - 3 * 86400,) * 2)
        with mock.patch.object(su, "_clamav_db_dir", lambda: self.d):
            self.assertEqual(su._signature_age_days(), 3)


class ConfigParsing(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "fresh.conf").write_text("# DatabaseDirectory /kommentiert\nExample\nDatabaseDirectory /srv/clamdb\nMaxAttempts 3\n")
        (self.d / "clamd.conf").write_text("LocalSocket /run/clamd/scan.sock\nUser clamscan\n#Example\n")

    def test_value_ignores_comments(self):
        self.assertEqual(su._conf_value(self.d / "fresh.conf", "DatabaseDirectory"), "/srv/clamdb")

    def test_missing_key_or_file(self):
        self.assertIsNone(su._conf_value(self.d / "fresh.conf", "Nope"))
        self.assertIsNone(su._conf_value(None, "x"))
        self.assertIsNone(su._conf_value(self.d / "gibts.conf", "x"))

    def test_example_line(self):
        self.assertTrue(su._conf_has_example(self.d / "fresh.conf"))
        self.assertFalse(su._conf_has_example(self.d / "clamd.conf"))   # nur "#Example"
        self.assertFalse(su._conf_has_example(None))

    def test_database_directory(self):
        self.assertEqual(su._clamav_db_dir([str(self.d / "fresh.conf")], [str(self.d / "clamd.conf")]), Path("/srv/clamdb"))
        self.assertEqual(su._clamav_db_dir([str(self.d / "x")], [str(self.d / "y")]), Path("/var/lib/clamav"))

    def test_first_existing(self):
        self.assertEqual(su._first_existing([str(self.d / "nix"), str(self.d / "clamd.conf")]), self.d / "clamd.conf")


class DaemonServices(unittest.TestCase):
    def _run_factory(self, existing):
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            r = mock.Mock(returncode=0, stdout="", stderr="")
            if cmd[0] == "systemctl" and cmd[1] == "cat":
                r.returncode = 0 if cmd[-1].removesuffix(".service") in existing else 1
            return r
        return fake_run, calls

    def test_only_the_existing_unit_is_started(self):
        for label, unit in (("Fedora", "clamd@scan"), ("Debian/Arch", "clamav-daemon"), ("openSUSE", "clamd")):
            with self.subTest(label):
                fake, calls = self._run_factory({unit})
                with mock.patch.object(su.subprocess, "run", fake), mock.patch.object(su, "_sudo", lambda: "pkexec"):
                    self.assertTrue(su._start_clamd())
                self.assertEqual([c[-1] for c in calls if "start" in c], [unit])

    def test_no_unit_means_no_privileged_call(self):
        fake, calls = self._run_factory(set())
        with mock.patch.object(su.subprocess, "run", fake), mock.patch.object(su, "_sudo", lambda: "pkexec"):
            self.assertFalse(su._start_clamd())
        self.assertFalse(any("start" in c for c in calls))


class FreshclamScript(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.db = self.home / "db"
        self.db.mkdir()

    def _run(self, unit, reload_, fresh_rc):
        bin_dir, log = stub_commands(("systemctl", "chown", "clamdscan"))
        (bin_dir / "freshclam").write_text(f'#!/bin/sh\necho "freshclam $@" >> {log}\nexit {fresh_rc}\n')
        (bin_dir / "freshclam").chmod(0o755)
        script = su._freshclam_script(self.db, unit, reload_)
        self.assertEqual(subprocess.run(["sh", "-n", "-c", script]).returncode, 0)
        rc = subprocess.run(["sh", "-c", script], env=env_with_path(bin_dir)).returncode
        return rc, (log.read_text().splitlines() if log.exists() else [])

    def test_success_order(self):
        rc, calls = self._run("clamav-freshclam", True, 0)
        st = self.db.stat()
        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), 5, calls)
        self.assertEqual(calls[0], "systemctl stop clamav-freshclam")
        self.assertTrue(calls[1].startswith("chown -R") and f"{st.st_uid}:{st.st_gid}" in calls[1], calls[1])
        self.assertEqual(calls[2].strip(), "freshclam")
        self.assertEqual(calls[3], "clamdscan --reload")
        self.assertEqual(calls[4], "systemctl start clamav-freshclam")

    def test_failure_keeps_exit_code_and_restarts_service_without_reload(self):
        rc, calls = self._run("clamav-freshclam", True, 3)
        self.assertEqual(rc, 3)
        self.assertNotIn("clamdscan --reload", calls)
        self.assertEqual(calls[-1], "systemctl start clamav-freshclam")

    def test_without_service_or_daemon(self):
        rc, calls = self._run(None, False, 0)
        self.assertEqual(rc, 0)
        self.assertFalse([c for c in calls if c.startswith(("systemctl", "clamdscan"))], calls)

    def test_unit_name_is_quoted(self):
        self.assertIn("'a b;c'", su._freshclam_script(self.db, "a b;c"))

    def test_missing_directory_skips_chown(self):
        script = su._freshclam_script(self.home / "nichtda")
        self.assertNotIn("chown", script)
        self.assertEqual(subprocess.run(["sh", "-n", "-c", script]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
