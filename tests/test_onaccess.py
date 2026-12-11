# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Echtzeitschutz (clamonacc): Prüfung der Eingaben, erzeugte Dateien und Skripte, Status, Log-Überwachung."""
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, env_with_path, stub_commands
from virenscan_app import onaccess as oa


class Paths(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.d = self.home / "Downloads"; self.d.mkdir()
        self.q = self.home / "Q"; self.q.mkdir()

    def test_valid_folders_are_resolved_and_deduplicated(self):
        link = self.home / "link"; link.symlink_to(self.d)
        good, errors = oa.clean_paths([str(self.d), str(link), " ~/Downloads "], str(self.q))
        self.assertEqual((good, errors), ([str(self.d.resolve())], []))

    def test_refused_folders(self):
        (self.q / "inner").mkdir()
        cases = {"/": "onaccess.err_root", str(self.home / "gibtsnicht"): "onaccess.err_missing",
                 str(self.q): "onaccess.err_quarantine", str(self.q / "inner"): "onaccess.err_quarantine",
                 "/etc/passwd": "onaccess.err_missing"}
        for path, key in cases.items():
            with self.subTest(path):
                self.assertEqual(oa.clean_paths([path], str(self.q)), ([], [(key, path)]))

    def test_characters_that_could_reach_a_root_script_are_refused(self):
        for evil in ("/tmp/a\nb", "/tmp/a'b", '/tmp/a"b', "/tmp/a$(id)", "/tmp/a`id`", "/tmp/a#b", "/tmp/a\\b", "/tmp/\x00"):
            with self.subTest(repr(evil)):
                good, errors = oa.clean_paths([evil])
                self.assertEqual((good, [e for e, _ in errors]), ([], ["onaccess.err_chars"]))

    def test_junk_input(self):
        for raw in (None, "text", 5, [None, 5, "", "   "]):
            self.assertEqual(oa.clean_paths(raw), ([], []))

    def test_too_many(self):
        dirs = []
        for i in range(oa.MAX_PATHS + 3):
            p = self.home / f"d{i}"; p.mkdir(); dirs.append(str(p))
        good, errors = oa.clean_paths(dirs)
        self.assertEqual(len(good), oa.MAX_PATHS)
        self.assertEqual(errors[0][0], "onaccess.err_too_many")

    def test_default_is_downloads_if_it_exists(self):
        self.assertEqual(oa.default_paths(self.home), [str(self.d)])
        self.d.rmdir()
        self.assertEqual(oa.default_paths(self.home), [])


class Extra(unittest.TestCase):
    def test_allowed_options(self):
        ok, bad = oa.clean_extra("OnAccessPrevention yes\n# Kommentar\n\nOnAccessMaxThreads 8\nOnAccessPrevention yes")
        self.assertEqual((ok, bad), (["OnAccessPrevention yes", "OnAccessMaxThreads 8"], []))

    def test_values_must_fit_the_option(self):
        good = ["OnAccessPrevention no", "OnAccessExtraScanning yes", "OnAccessDisableDDD yes", "OnAccessRetryAttempts 3",
                "OnAccessCurlTimeout 500", "OnAccessExcludeUID -1", "OnAccessExcludeUID 1000", "OnAccessExcludeUname clamav",
                "OnAccessMountPath /home", "OnAccessExcludePath /home/u/My Docs"]
        for line in good:
            with self.subTest(line):
                self.assertEqual(oa.clean_extra(line), ([line], []))
        bad = ["OnAccessPrevention maybe", "OnAccessMaxThreads zero", "OnAccessMaxThreads 0", "OnAccessMaxThreads -4",
               "OnAccessMaxThreads 1e3", "OnAccessExcludeUID abc", "OnAccessExcludeUname a b", "OnAccessMountPath home",
               "OnAccessExcludePath /a/../b", "OnAccessExcludePath relativ/pfad"]
        for line in bad:
            with self.subTest(line):
                self.assertEqual(oa.clean_extra(line), ([], [line]))

    def test_everything_else_is_rejected(self):
        for line in ("User root", "LocalSocket /tmp/x", "OnAccessIncludePath /", "OnAccessMaxFileSize 1M", "OnAccessExcludeRootUID no",
                     "VirusEvent /bin/sh -c evil", "OnAccessPrevention", "OnAccessPrevention yes; rm -rf /",
                     "OnAccessPrevention $(id)", "onaccessprevention yes", "OnAccessExcludePath /a\\b", "x" * 400):
            with self.subTest(line[:40]):
                self.assertEqual(oa.clean_extra(line), ([], [line]))

    def test_a_yes_no_option_rejects_free_text(self):
        for line in ("OnAccessPrevention $x", "OnAccessExtraScanning 1", "OnAccessDisableDDD true"):
            self.assertEqual(oa.clean_extra(line), ([], [line]))

    def test_non_text(self):
        self.assertEqual(oa.clean_extra(None), ([], []))
        self.assertEqual(oa.clean_extra(5), ([], []))


class SettingsFromConfig(HomeTestCase):
    def test_defaults_and_sanitizing(self):
        s = oa.clean_settings({})
        self.assertEqual((s.paths, s.action, s.max_mb, s.extra), ([], "move", 25, []))
        (self.home / "A").mkdir()
        s = oa.clean_settings({"onaccess_paths": [str(self.home / "A"), "/"], "onaccess_action": "löschen",
                               "onaccess_max_mb": 99999, "onaccess_extra": "OnAccessMaxThreads 4\nUser root"})
        self.assertEqual((s.paths, s.action, s.max_mb, s.extra),
                         ([str((self.home / "A").resolve())], "move", 25, ["OnAccessMaxThreads 4"]))

    def test_valid_values_are_kept(self):
        s = oa.clean_settings({"onaccess_action": "log", "onaccess_max_mb": 100})
        self.assertEqual((s.action, s.max_mb), ("log", 100))
        for bad in (0, -5, True, "25", 4001, None):
            self.assertEqual(oa.clean_settings({"onaccess_max_mb": bad}).max_mb, 25)

    def test_the_quarantine_is_never_watched(self):
        q = self.home / "Q"; q.mkdir()
        s = oa.clean_settings({"onaccess_paths": [str(q)], "infected_dir": str(q)})
        self.assertEqual(s.paths, [])


class Rendering(unittest.TestCase):
    S = oa.Settings(["/home/u/Downloads", "/home/u/My Docs"], "move", 40, ["OnAccessMaxThreads 4"])

    def test_config(self):
        text = oa.render_conf(self.S, "/run/clamav/clamd.ctl", "clamav", ["/home/u/Downloads/skip"])
        lines = text.splitlines()
        self.assertIn("LocalSocket /run/clamav/clamd.ctl", lines)
        self.assertIn("OnAccessIncludePath /home/u/My Docs", lines)
        self.assertIn("OnAccessExcludePath /home/u/Downloads/skip", lines)
        self.assertIn("OnAccessExcludeRootUID yes", lines)
        self.assertIn("OnAccessExcludeUname clamav", lines)
        self.assertIn("OnAccessMaxFileSize 40M", lines)
        self.assertIn("OnAccessMaxThreads 4", lines)
        self.assertNotIn("Example", lines)                    # sonst startet ClamAV nicht
        self.assertTrue(text.endswith("\n"))

    def test_clamd_user_must_look_like_a_user_name(self):
        for bad in ("a b", "root; evil", "", None):
            self.assertNotIn("OnAccessExcludeUname", oa.render_conf(self.S, "/s", bad))
        self.assertIn("OnAccessExcludeUname clamav", oa.render_conf(self.S, "/s", "clamav"))
        self.assertIn("OnAccessExcludeUname _clamav.x-1", oa.render_conf(self.S, "/s", "_clamav.x-1"))

    def test_bad_socket_is_refused(self):
        for bad in ("/s\nOnAccessPrevention yes", "/s'x", "/s;y", "relativ", "", None, "/a b", "/a$(id)"):
            with self.subTest(repr(bad)), self.assertRaises(ValueError):
                oa.render_conf(self.S, bad)

    def test_usual_socket_paths_are_accepted(self):
        for ok in ("/run/clamav/clamd.ctl", "/var/run/clamd.scan/clamd.sock", "/tmp/clamd.socket", "/run/clamd@scan/s.sock"):
            self.assertIn(f"LocalSocket {ok}", oa.render_conf(self.S, ok))

    def test_unit_with_move(self):
        text = oa.render_unit("/usr/sbin/clamonacc", Path("/etc/virenscanner/onaccess.conf"),
                              Path("/home/u/My Data/onaccess.log"), "/home/u/Q", "move", "clamav-daemon")
        [exec_line] = [l for l in text.splitlines() if l.startswith("ExecStart=")]
        argv = shlex.split(exec_line.removeprefix("ExecStart="))
        self.assertEqual(argv, ["/usr/sbin/clamonacc", "-F", "--fdpass", "--config-file=/etc/virenscanner/onaccess.conf",
                                "--log=/home/u/My Data/onaccess.log", "--move=/home/u/Q"])
        self.assertIn("After=clamav-daemon.service", text)
        self.assertIn("Wants=clamav-daemon.service", text)
        self.assertIn("WantedBy=multi-user.target", text)
        self.assertIn("Restart=on-failure", text)

    def test_unit_log_only_never_removes_or_moves(self):
        text = oa.render_unit("/usr/sbin/clamonacc", Path("/c"), Path("/l"), "/q", "log", None)
        self.assertNotIn("--move", text)
        self.assertNotIn("--remove", text)
        self.assertNotIn("After=", text)

    def test_unit_is_parsed_by_the_ini_reader(self):
        import configparser
        cp = configparser.ConfigParser(interpolation=None, strict=True); cp.optionxform = str
        cp.read_string(oa.render_unit("/usr/sbin/clamonacc", Path("/c"), Path("/l"), "/q", "move", "clamd@scan"))
        self.assertEqual(set(cp.sections()), {"Unit", "Service", "Install"})


class SetupScript(HomeTestCase):
    CONF = "# c\nLocalSocket /run/c.sock\nOnAccessIncludePath /home/u/My Docs\n"
    UNIT = "[Unit]\nDescription=x\n[Service]\nExecStart=\"/usr/sbin/clamonacc\" \"-F\"\n"

    def run_script(self, active=True):
        """Führt das Skript mit Attrappen aus; Zieldateien werden in ein Temp-Verzeichnis umgelenkt."""
        root = Path(tempfile.mkdtemp(prefix="virenscan-root-"))
        conf, unit, log = root / "etc/virenscanner/onaccess.conf", root / "etc/systemd/onaccess.service", root / "data/virenscan/onaccess.log"
        bin_dir, calls = stub_commands(("chown", "journalctl", "sleep"), "exit 0")
        (bin_dir / "systemctl").write_text(
            f'#!/bin/sh\necho "systemctl $@" >> {calls}\ncase "$1" in is-active) exit {0 if active else 3};; esac\nexit 0\n')
        (bin_dir / "systemctl").chmod(0o755)
        with mock.patch.object(oa, "CONF_PATH", conf), mock.patch.object(oa, "UNIT_PATH", unit):
            script = oa.setup_script(self.CONF, self.UNIT, log, 1000, 1000)
        r = subprocess.run(["sh", "-c", script], env=env_with_path(bin_dir), capture_output=True, text=True)
        return r, conf, unit, log, calls.read_text().splitlines()

    def test_syntax(self):
        script = oa.setup_script(self.CONF, self.UNIT, Path("/tmp/x/onaccess.log"), 1, 1)
        self.assertEqual(subprocess.run(["sh", "-n", "-c", script]).returncode, 0)

    def test_success_writes_files_and_starts_the_service(self):
        r, conf, unit, log, calls = self.run_script(active=True)
        self.assertEqual((r.returncode, r.stdout.strip().splitlines()[-1]), (0, "OK"))
        self.assertEqual(conf.read_text(), self.CONF)                   # unverändert, auch mit Leerzeichen im Pfad
        self.assertEqual(unit.read_text(), self.UNIT)
        self.assertTrue(log.exists())
        self.assertEqual(oct(log.stat().st_mode & 0o777), "0o644")
        names = [c.split("systemctl ", 1)[1] for c in calls if c.startswith("systemctl ")]
        self.assertEqual(names[:3], ["daemon-reload", "enable virenscanner-onaccess.service", "restart virenscanner-onaccess.service"])
        self.assertIn("is-active --quiet virenscanner-onaccess.service", names)
        self.assertFalse(list(conf.parent.glob("*.new")))                # keine halb geschriebenen Dateien

    def test_a_failing_step_stops_the_script_before_the_service_is_touched(self):
        root = Path(tempfile.mkdtemp(prefix="virenscan-root-"))
        blocker = root / "etc"
        blocker.write_text("ich bin eine Datei")                      # darunter lässt sich nichts anlegen
        bin_dir, calls = stub_commands(("systemctl", "chown", "journalctl", "sleep"), "exit 0")
        with mock.patch.object(oa, "CONF_PATH", blocker / "virenscanner/onaccess.conf"), \
                mock.patch.object(oa, "UNIT_PATH", root / "u.service"):
            script = oa.setup_script(self.CONF, self.UNIT, root / "l/onaccess.log", 1, 1)
        r = subprocess.run(["sh", "-c", script], env=env_with_path(bin_dir), capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("OK", r.stdout.splitlines())
        self.assertFalse(calls.exists() and "systemctl" in calls.read_text(), "Dienst darf nicht angefasst werden")
        self.assertFalse((root / "u.service").exists())

    def test_failure_returns_nonzero_and_shows_the_status(self):
        r, *_ = self.run_script(active=False)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("OK", r.stdout.splitlines())

    def test_content_cannot_break_out_of_the_heredoc(self):
        with self.assertRaises(ValueError):
            oa.setup_script("x\n" + oa.HEREDOC_END + "\nrm -rf /\n", self.UNIT, Path("/l"), 1, 1)

    def test_shell_metacharacters_in_content_are_not_executed(self):
        evil = "LocalSocket /s\nOnAccessIncludePath /x $(touch /tmp/pwned) `id` ; rm -rf ~\n"
        marker = Path(tempfile.mkdtemp()) / "pwned"
        evil = evil.replace("/tmp/pwned", str(marker))
        root = Path(tempfile.mkdtemp())
        bin_dir, _ = stub_commands(("systemctl", "chown", "sleep", "journalctl"), "exit 0")
        with mock.patch.object(oa, "CONF_PATH", root / "c.conf"), mock.patch.object(oa, "UNIT_PATH", root / "u.service"):
            script = oa.setup_script(evil, self.UNIT, root / "l/onaccess.log", 1, 1)
        subprocess.run(["sh", "-c", script], env=env_with_path(bin_dir), capture_output=True)
        self.assertFalse(marker.exists())
        self.assertEqual((root / "c.conf").read_text(), evil)

    def test_disable_and_remove(self):
        self.assertEqual(oa.disable_script().strip(), "systemctl disable --now virenscanner-onaccess.service")
        script = oa.remove_script()
        self.assertIn("rm -f", script)
        self.assertIn(str(oa.CONF_PATH), script)
        self.assertEqual(subprocess.run(["sh", "-n", "-c", script]).returncode, 0)


class Status(HomeTestCase):
    def run_for(self, answer, unit_exists=False, systemd=True):
        unit = self.home / "u.service"
        unit.unlink(missing_ok=True)
        if unit_exists:
            unit.write_text("x")
        run = lambda cmd, **kw: mock.Mock(stdout=answer + "\n", returncode=0)
        return oa.detect_status(systemd, run, unit)

    def test_states(self):
        self.assertEqual(self.run_for("active").state, "active")
        self.assertTrue(self.run_for("active").active)
        self.assertEqual(self.run_for("activating").state, "starting")
        self.assertEqual(self.run_for("failed", True).state, "failed")
        self.assertEqual(self.run_for("inactive", True).state, "inactive")
        self.assertEqual(self.run_for("inactive", False).state, "not_installed")
        self.assertEqual(self.run_for("unknown", False).state, "not_installed")

    def test_without_systemd(self):
        self.assertEqual(self.run_for("active", systemd=False).state, "unsupported")

    def test_systemctl_problems_never_raise(self):
        def broken(*a, **k):
            raise subprocess.TimeoutExpired("systemctl", 4)
        self.assertEqual(oa.detect_status(True, broken, self.home / "x").state, "unsupported")


class Prerequisites(unittest.TestCase):
    def make(self, **kw):
        base = dict(clamonacc="/usr/sbin/clamonacc", socket="/run/c.sock", clamd_user="clamav",
                    clamd_unit="clamav-daemon", clamd_running=True, systemd=True)
        return oa.Prerequisites(**{**base, **kw})

    def test_everything_present(self):
        self.assertEqual(self.make().problems(), [])

    def test_each_problem_is_named(self):
        self.assertEqual(self.make(systemd=False).problems(), ["onaccess.need_systemd"])
        self.assertEqual(self.make(clamonacc=None).problems(), ["onaccess.need_clamonacc"])
        self.assertEqual(self.make(socket=None).problems(), ["onaccess.need_socket"])
        self.assertEqual(self.make(clamd_running=False).problems(), ["onaccess.need_clamd"])
        self.assertEqual(len(self.make(systemd=False, clamonacc=None, socket=None, clamd_running=False).problems()), 4)

    def test_find_clamonacc(self):
        self.assertEqual(oa.find_clamonacc(lambda n: "/opt/bin/clamonacc", lambda p: False), "/opt/bin/clamonacc")
        self.assertEqual(oa.find_clamonacc(lambda n: None, lambda p: p == "/usr/sbin/clamonacc"), "/usr/sbin/clamonacc")
        self.assertIsNone(oa.find_clamonacc(lambda n: None, lambda p: False))

    def test_reads_this_system_through_system_utils(self):
        su = mock.Mock(CLAMD_CONF_PATHS=("/x",), CLAMD_SERVICES=("a", "b"))
        su._first_existing.return_value = Path("/x")
        su._conf_value.side_effect = lambda conf, key: {"LocalSocket": "/run/c.sock", "User": "clamav"}[key]
        su._unit_exists.side_effect = lambda u: u == "b"
        su._check_clamd_running.return_value = True
        su._systemd_user_available.return_value = True
        with mock.patch.object(oa, "find_clamonacc", lambda: "/usr/sbin/clamonacc"):
            p = oa.check_prerequisites(su)
        self.assertEqual((p.socket, p.clamd_user, p.clamd_unit, p.problems()), ("/run/c.sock", "clamav", "b", []))


class LogWatching(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.log = self.home / "onaccess.log"
        self.cur = oa.LogCursor()

    def append(self, text):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(text)

    def test_reads_only_new_complete_lines(self):
        self.assertEqual(oa.read_new_lines(self.log, self.cur), [])           # Datei fehlt noch
        self.append("eins\nzwei\ndrei-unvollst")
        self.assertEqual(oa.read_new_lines(self.log, self.cur), ["eins", "zwei"])
        self.append("ändig\nvier\n")
        self.assertEqual(oa.read_new_lines(self.log, self.cur), ["drei-unvollständig", "vier"])
        self.assertEqual(oa.read_new_lines(self.log, self.cur), [])

    def test_existing_content_can_be_skipped(self):
        self.append("alt\n")
        oa.skip_existing(self.log, self.cur)
        self.assertEqual(oa.read_new_lines(self.log, self.cur), [])
        self.append("neu\n")
        self.assertEqual(oa.read_new_lines(self.log, self.cur), ["neu"])

    def test_truncation_and_rotation_start_over(self):
        self.append("a\nb\nc\n")
        oa.read_new_lines(self.log, self.cur)
        self.log.write_text("x\n")                                               # gekürzt
        self.assertEqual(oa.read_new_lines(self.log, self.cur), ["x"])
        self.log.rename(self.home / "onaccess.log.1")                            # rotiert
        self.append("frisch\n")
        self.assertEqual(oa.read_new_lines(self.log, self.cur), ["frisch"])

    def test_deleted_log(self):
        self.append("a\n")
        oa.read_new_lines(self.log, self.cur)
        self.log.unlink()
        self.assertEqual(oa.read_new_lines(self.log, self.cur), [])
        self.assertEqual((self.cur.offset, self.cur.inode), (0, None))

    def test_invalid_bytes_do_not_crash(self):
        self.log.write_bytes(b"/a/\xff\xfe.exe: Win.A FOUND\n")
        [line] = oa.read_new_lines(self.log, self.cur)
        self.assertTrue(line.endswith("Win.A FOUND"))

    def test_events(self):
        lines = ["/home/u/a.exe: Win.A FOUND", "/home/u/a.exe: moved to '/q/a.exe'", "ruhe", "/home/u/b.exe: Win.B FOUND",
                 "/home/u/a.exe: Win.A FOUND"]
        self.assertEqual(oa.parse_events(lines), [("/home/u/a.exe", "Win.A", None), ("/home/u/b.exe", "Win.B", None)])
        self.assertEqual(oa.parse_events(lines[:4]), [("/home/u/a.exe", "Win.A", "/q/a.exe"), ("/home/u/b.exe", "Win.B", None)])
        self.assertEqual(oa.parse_events([]), [])

    def test_default_log_path(self):
        self.assertEqual(oa.default_log_path(self.home), self.home / ".local/share/virenscan/onaccess.log")


if __name__ == "__main__":
    unittest.main()
