# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Scan ohne Fenster (geplante Scans): Befehl, Quarantäne-Metadaten, Meldungen, Fehlerfälle, Logs."""
import os
import stat
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, FakeTerminal, mode
from tests.test_notify import Receiver
from virenscan_app import cli, headless, notify, quarantine as q, system_utils as su
from virenscan_app.scan_result import ScanResult


class HeadlessCase(HomeTestCase):
    """Legt ein clamscan-Attrappenprogramm an, das wirklich eine Datei verschiebt."""

    def setUp(self):
        super().setUp()
        self.bin = Path(tempfile.mkdtemp(prefix="virenscan-bin-"))
        self.args_file = self.bin / "args.txt"
        self.victim = self.home / "Downloads" / "virus.exe"
        self.victim.parent.mkdir(parents=True)
        self.victim.write_bytes(b"MZ-evil")
        os.chmod(self.victim, 0o755)
        self.quarantine = self.home / "Q"
        self.cfg = {"infected_dir": str(self.quarantine), "notify_on_done": True, "scheduled_only_problems": True,
                    "remote_webhook_url": "", "remote_mail_to": ""}
        self.out: list[str] = []
        self.write_clamscan(infected=True)
        for p in (mock.patch.object(headless, "_io_nice_prefix", lambda: []),
                  mock.patch.object(headless.shutil, "which", lambda n: str(self.bin / "clamscan") if n == "clamscan" else None)):
            p.start(); self.addCleanup(p.stop)

    def write_clamscan(self, infected=True, code=None, extra=""):
        victim = self.victim
        body = f'''#!/bin/sh
printf '%s\\n' "$@" > "{self.args_file}"
for a in "$@"; do case $a in --move=*) Q=${{a#--move=}};; esac; done
'''
        if infected:
            body += f'''mv "{victim}" "$Q/virus.exe"
echo "{victim}: Win.Test.EICAR FOUND"
echo "{victim}: moved to '$Q/virus.exe'"
{extra}
echo "----------- SCAN SUMMARY -----------"
echo "Scanned files: 7"; echo "Infected files: 1"; echo "Total errors: 0"
exit {1 if code is None else code}
'''
        else:
            body += f'''echo "----------- SCAN SUMMARY -----------"
echo "Scanned files: 7"; echo "Infected files: 0"; echo "Total errors: 0"
exit {0 if code is None else code}
'''
        script = self.bin / "clamscan"
        script.write_text(body)
        script.chmod(0o755)

    def run_scan(self, paths=None, cfg=None, **kw):
        sent = {"desktop": [], "remote": []}
        def finish_fn(result, cfg_, out):
            headless.finish(result, cfg_, out,
                            desktop=lambda t, b, i: sent["desktop"].append((t, b, i)),
                            remote=lambda *a: sent["remote"].append(a) or [])
        rc = headless.run_headless_scan(paths if paths is not None else [str(self.home / "Downloads")],
                                        cfg or self.cfg, out=self.out.append, finish_fn=finish_fn, **kw)
        return rc, sent

    def args(self):
        return self.args_file.read_text().splitlines()


class Command(HeadlessCase):
    def test_arguments(self):
        (self.home / ".config/virenscan").mkdir(parents=True)
        (self.home / ".config/virenscan/whitelist.txt").write_text(f"{self.home}/VMs\n\\.iso$\n")
        (self.home / "VMs").mkdir()
        self.run_scan()
        args = self.args()
        self.assertEqual(args[:1], ["-r"])
        self.assertIn(f"--move={self.quarantine}", args)
        self.assertTrue(any(a.startswith("--log=") and "virenscan_sched_" in a and a.endswith(".log") for a in args))
        self.assertIn("--exclude-dir=(^|/)node_modules/?$", args)                      # eingebaute Ausschlüsse
        self.assertTrue(any(a.startswith("--exclude-dir=^") and str(self.quarantine) in a for a in args))   # Quarantäne
        self.assertTrue(any(a.startswith("--exclude-dir=^") and "VMs" in a for a in args))                  # Whitelist: Ordner
        self.assertIn("--exclude=\\.iso$", args)                                                            # Whitelist: Muster
        self.assertEqual(args[-1], str(self.home / "Downloads"))

    def test_user_configured_exclusions_apply(self):
        self.cfg["exclude_disabled"] = ["dist"]
        self.cfg["exclude_custom"] = ["Mein Cache"]
        self.run_scan()
        args = self.args()
        self.assertFalse([a for a in args if "dist" in a])
        self.assertIn("--exclude-dir=(^|/)Mein Cache/?$", args)

    def test_log_name_does_not_count_as_last_ui_scan(self):
        self.assertTrue(headless.log_path(datetime(2026, 12, 6, 3, 0, 5)).name.startswith(su.SCHEDULED_LOG_PREFIX))
        self.assertEqual(headless.log_path(datetime(2026, 12, 6, 3, 0, 5)).name, "virenscan_sched_20261206_030005.log")

    def test_never_asks_for_root(self):
        self.run_scan()
        self.assertNotIn("pkexec", self.args())


class Quarantine(HeadlessCase):
    def test_findings_are_recorded_with_metadata_and_locked(self):
        rc, _ = self.run_scan()
        self.assertEqual(rc, 1)
        [entry] = q.QuarantineStore(self.quarantine).list_entries()
        self.assertEqual((entry["original"], entry["signature"]), (str(self.victim), "Win.Test.EICAR"))
        self.assertTrue(entry["known"])
        self.assertEqual(mode(self.quarantine / "virus.exe"), 0o400)
        self.assertEqual(mode(self.quarantine), 0o700)

    def test_a_scheduled_finding_can_be_restored_like_any_other(self):
        self.run_scan()
        back = q.QuarantineStore(self.quarantine).restore("virus.exe")
        self.assertEqual((back, back.read_bytes(), mode(back)), (self.victim, b"MZ-evil", 0o755))

    def test_clean_scan_records_nothing(self):
        self.write_clamscan(infected=False)
        rc, _ = self.run_scan()
        self.assertEqual(rc, 0)
        self.assertEqual(q.QuarantineStore(self.quarantine).list_entries(), [])


class Messages(HeadlessCase):
    def test_infected_scan_notifies_desktop_and_remote(self):
        rc, sent = self.run_scan()
        [(title, body, icon)] = sent["desktop"]
        self.assertEqual(icon, "dialog-warning")
        self.assertIn("virus.exe: Win.Test.EICAR", body)
        [(result, cfg, t, b, level)] = sent["remote"]
        self.assertEqual((result.status, level), ("infected", "critical"))

    def test_clean_scan_is_silent_by_default(self):
        self.write_clamscan(infected=False)
        rc, sent = self.run_scan()
        self.assertEqual((rc, sent), (0, {"desktop": [], "remote": []}))

    def test_clean_scan_reported_when_asked(self):
        self.write_clamscan(infected=False)
        self.cfg["scheduled_only_problems"] = False
        _, sent = self.run_scan()
        self.assertEqual((len(sent["desktop"]), len(sent["remote"])), (1, 1))
        self.assertEqual(sent["desktop"][0][2], "security-high")

    def test_desktop_message_can_be_switched_off_but_remote_still_goes_out(self):
        self.cfg["notify_on_done"] = False
        _, sent = self.run_scan()
        self.assertEqual((sent["desktop"], len(sent["remote"])), ([], 1))

    def test_end_to_end_with_a_real_webhook(self):
        srv = Receiver(); self.addCleanup(srv.close)
        self.cfg["remote_webhook_url"] = srv.url
        with mock.patch.object(headless, "_notify", lambda *a: None):
            rc = headless.run_headless_scan([str(self.home / "Downloads")], self.cfg, out=self.out.append)
        self.assertEqual(rc, 1)
        [req] = srv.requests
        import json
        data = json.loads(req["body"].decode("utf-8"))
        self.assertEqual((data["status"], data["infected"], data["scanned"]), ("infected", 1, 7))
        self.assertEqual(data["detections"][0]["signature"], "Win.Test.EICAR")
        self.assertEqual(data["detections"][0]["moved_to"], str(self.quarantine / "virus.exe"))

    def test_a_dead_webhook_never_changes_the_scan_result(self):
        self.cfg["remote_webhook_url"] = "http://127.0.0.1:9/hook"
        with mock.patch.object(headless, "_notify", lambda *a: None):
            rc = headless.run_headless_scan([str(self.home / "Downloads")], self.cfg, out=self.out.append)
        self.assertEqual(rc, 1)
        self.assertTrue(any("headless.remote_failed" in l or "Meldung fehlgeschlagen" in l for l in self.out), self.out)

    def test_missing_desktop_bus_is_not_fatal(self):
        def boom(*a):
            raise FileNotFoundError("notify-send")
        result = ScanResult("x", 1)
        headless.finish(result, self.cfg, self.out.append, desktop=boom, remote=lambda *a: [])
        self.assertTrue(any("notify-send" in l for l in self.out))


class Failures(HeadlessCase):
    def test_no_clamscan(self):
        with mock.patch.object(headless.shutil, "which", lambda n: None):
            rc, sent = self.run_scan()
        self.assertEqual(rc, 2)
        self.assertEqual(sent["remote"][0][0].status, "error")               # wird trotzdem gemeldet

    def test_no_paths(self):
        rc, sent = self.run_scan(paths=[])
        self.assertEqual(rc, 2)
        self.assertEqual(len(sent["desktop"]), 1)

    def test_clamscan_cannot_be_started(self):
        def broken(*a, **k):
            raise PermissionError("kein Ausführrecht")
        rc, _ = self.run_scan(popen=broken)
        self.assertEqual(rc, 2)

    def test_quarantine_dir_cannot_be_created(self):
        blocker = self.home / "datei"
        blocker.write_text("x")
        self.cfg["infected_dir"] = str(blocker / "unterordner")
        rc, _ = self.run_scan()
        self.assertEqual(rc, 2)

    def test_scan_errors_keep_clamscans_exit_code(self):
        self.write_clamscan(infected=False, code=2)
        rc, sent = self.run_scan()
        self.assertEqual(rc, 2)
        self.assertEqual(sent["remote"][0][0].status, "error")

    def test_interleaved_garbage_lines_do_not_break_recording(self):
        self.write_clamscan(infected=True, extra='echo "WARNING: Can\'t open file /x: Permission denied"')
        rc, _ = self.run_scan()
        self.assertEqual(len(q.QuarantineStore(self.quarantine).list_entries()), 1)


class SessionBus(unittest.TestCase):
    def test_bus_is_found_from_cron(self):
        run_dir = Path(tempfile.mkdtemp())
        (run_dir / "bus").write_text("")
        env = {"XDG_RUNTIME_DIR": str(run_dir)}
        headless.ensure_session_bus(env)
        self.assertEqual(env["DBUS_SESSION_BUS_ADDRESS"], f"unix:path={run_dir}/bus")

    def test_existing_address_is_kept(self):
        env = {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/x"}
        headless.ensure_session_bus(env)
        self.assertEqual(env["DBUS_SESSION_BUS_ADDRESS"], "unix:path=/x")

    def test_no_bus_nothing_set(self):
        env = {"XDG_RUNTIME_DIR": tempfile.mkdtemp()}
        headless.ensure_session_bus(env)
        self.assertNotIn("DBUS_SESSION_BUS_ADDRESS", env)


class CommandLine(HomeTestCase):
    def test_flag_is_parsed_with_normalized_paths(self):
        d = self.home / "Docs"; d.mkdir()
        req = cli.parse_args(["--headless-scan", str(d), "/gibt/es/nicht"])
        self.assertTrue(req.headless)
        self.assertEqual(req.paths, [str(d)])
        self.assertEqual([e for e, _ in req.errors], ["cli.err_not_found"])

    def test_it_runs_without_a_window_and_returns_the_scan_code(self):
        d = self.home / "Docs"; d.mkdir()
        lines = []
        with mock.patch.object(headless, "run_headless_scan", lambda paths, out: (lines.append(paths) or 1)):
            code = cli.run_non_gui(cli.parse_args(["--headless-scan", str(d)]), out=lines.append)
        self.assertEqual(code, 1)
        self.assertIn([str(d)], lines)

    def test_invalid_paths_are_reported_on_the_console(self):
        lines = []
        with mock.patch.object(headless, "run_headless_scan", lambda paths, out: 2):
            cli.run_non_gui(cli.parse_args(["--headless-scan", "/gibt/es/nicht"]), out=lines.append)
        self.assertTrue(any("not_found" in l or "nicht gefunden" in l for l in lines), lines)


class LastScanLog(HomeTestCase):
    def make(self, name, age_seconds):
        p = self.touch(f".local/share/{name}")
        t = datetime.now().timestamp() - age_seconds
        os.utime(p, (t, t))
        return p

    def test_scheduled_logs_do_not_count_for_incremental_scans(self):
        ui_log = self.make("virenscan_20260101_1200.log", 5000)
        self.make("virenscan_sched_20261206_030000.log", 10)              # neuer, aber geplant
        self.assertEqual(su._last_scan_log(), ui_log)
        self.assertAlmostEqual(su._last_scan_mtime(), ui_log.stat().st_mtime)

    def test_newest_by_modification_time_not_by_name(self):
        self.make("virenscan_20261231_2359.log", 5000)
        newer = self.make("virenscan_20260101_0000.log", 10)
        self.assertEqual(su._last_scan_log(), newer)

    def test_only_scheduled_logs_means_no_previous_scan(self):
        self.make("virenscan_sched_20261206_030000.log", 10)
        self.assertIsNone(su._last_scan_log())
        self.assertIsNone(su._last_scan_mtime())

    def test_no_logs(self):
        self.assertIsNone(su._last_scan_log())


class WhenRootIsNeeded(HomeTestCase):
    """Hält fest: Root-Rechte nur, wenn der Benutzer den Pfad nicht lesen kann."""

    def test_readable_paths_never_need_root(self):
        self.assertFalse(su._needs_sudo([str(self.home)]))
        self.assertFalse(su._needs_sudo([str(self.home / "gibtsnicht")]))
        self.assertFalse(su._needs_sudo([]))

    def test_unreadable_path_needs_root(self):
        d = self.home / "gesperrt"; d.mkdir()
        with mock.patch.object(su.os, "access", lambda p, m: False):
            self.assertTrue(su._needs_sudo([str(d)]))


if __name__ == "__main__":
    unittest.main()
