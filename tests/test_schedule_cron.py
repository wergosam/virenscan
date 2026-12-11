# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Zeitpläne ohne systemd: cron-Einträge (Helfer und Tab-Verhalten)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, FakeTerminal
from virenscan_app import system_utils as u
from virenscan_app.ui import tab_schedule as ts

FOREIGN = "# meine Sicherung\n0 2 * * * /usr/local/bin/backup.sh\n@reboot /bin/true\n"


class CronHelpers(unittest.TestCase):
    def test_schedule_fields(self):
        self.assertEqual([u._cron_schedule(k, 7) for k in ("hourly", "daily", "weekly_mon", "weekly_sun")],
                         ["0 * * * *", "0 7 * * *", "0 7 * * 1", "0 7 * * 0"])

    def test_command_quoting_and_percent(self):
        cmd = u._cron_command(["/usr/bin/clamscan", "-r", "--move=/h/My Q", "--log=/h/a%b.log", "/h/Do cs"])
        self.assertIn("'--move=/h/My Q'", cmd)
        self.assertIn("a\\%b.log", cmd)
        self.assertIn("'/h/Do cs'", cmd)

    def test_foreign_lines_survive_add_replace_remove(self):
        t = u._cron_add(FOREIGN, "virenscan-a", "0 3 * * *", "scan A")
        t = u._cron_add(t, "virenscan-b", "0 * * * *", "scan B")
        self.assertIn(FOREIGN, t)
        self.assertEqual(u._cron_list(t), [("virenscan-a", "0 3 * * *"), ("virenscan-b", "0 * * * *")])
        t2 = u._cron_add(t, "virenscan-a", "0 5 * * 1", "scan A neu")
        self.assertEqual(t2.count("virenscan:virenscan-a"), 1)
        self.assertIn("scan A neu", t2)
        self.assertNotIn("scan A\n", t2)
        t3 = u._cron_remove(t2, "virenscan-a")
        self.assertIn(FOREIGN, t3)
        self.assertNotIn("virenscan-a", t3)
        self.assertIn("virenscan-b", t3)

    def test_remove_does_not_hit_names_with_same_prefix(self):
        t = u._cron_add("", "virenscan-ab", "0 * * * *", "x")
        self.assertIn("virenscan-ab", u._cron_remove(t, "virenscan-a"))

    def test_remove_on_empty_crontab(self):
        self.assertEqual(u._cron_remove("", "x"), "")


class FakeCrontab(HomeTestCase):
    """Legt ein Attrappen-`crontab` in den PATH (Daten in einer Datei)."""

    def setUp(self):
        super().setUp()
        bin_dir = Path(tempfile.mkdtemp())
        self.store, self.mode = bin_dir / "store", bin_dir / "mode"
        (bin_dir / "crontab").write_text(f'''#!/bin/sh
MODE=$(cat {self.mode} 2>/dev/null)
if [ "$1" = "-l" ]; then
  [ "$MODE" = "broken" ] && {{ echo "crontab: permission denied" >&2; exit 2; }}
  [ -f {self.store} ] || {{ echo "no crontab for user" >&2; exit 1; }}
  cat {self.store}
elif [ "$1" = "-" ]; then
  cat > {self.store}
fi
''')
        (bin_dir / "crontab").chmod(0o755)
        patcher = mock.patch.dict(os.environ, {"PATH": f"{bin_dir}:{os.environ['PATH']}"})
        patcher.start()
        self.addCleanup(patcher.stop)


class CrontabAccess(FakeCrontab):
    def test_no_crontab_reads_as_empty(self):
        self.assertEqual(u._crontab_read(), "")

    def test_write_read_roundtrip(self):
        u._crontab_write(FOREIGN)
        self.assertEqual(u._crontab_read(), FOREIGN)

    def test_unreadable_crontab_raises_instead_of_being_overwritten(self):
        self.mode.write_text("broken")
        with self.assertRaises(RuntimeError):
            u._crontab_read()


class FakeSelf:
    """Attrappe des Zeitplan-Tabs mit den Eingabefeldern, die die Methoden brauchen."""
    def __init__(self, home, target):
        self.infected_dir = str(home / "Q")
        self.sched_target = mock.Mock(text=lambda: target)
        self.sched_hour = mock.Mock(value=lambda: 4)
        self.sched_interval = mock.Mock(currentData=lambda: "weekly_mon", currentText=lambda: "Wöchentlich (Montag)")
        self.terminal = FakeTerminal()
        self.schedule_list = mock.Mock()
        self.refreshed = 0

    def _refresh_schedule_list(self):
        self.refreshed += 1


class ScheduleTabWithoutSystemd(FakeCrontab):
    def setUp(self):
        super().setUp()
        (self.home / "My Docs").mkdir()
        self.store.write_text(FOREIGN)
        for p in (mock.patch.object(ts, "_systemd_user_available", lambda: False),
                  mock.patch.object(ts, "_cron_daemon_running", lambda: False)):
            p.start()
            self.addCleanup(p.stop)

    def _create(self, target):
        me = FakeSelf(self.home, target)
        ts.ScheduleTabMixin._create_schedule(me)
        return me

    def test_create_adds_entry_and_keeps_foreign_lines(self):
        me = self._create(str(self.home / "My Docs"))
        text = self.store.read_text()
        entries = u._cron_list(text)
        self.assertEqual(len(entries), 1)
        self.assertIn(FOREIGN, text)
        self.assertEqual(entries[0][1], "0 4 * * 1")
        self.assertIn(f"'{self.home / 'My Docs'}'", text)            # Leerzeichen gequotet
        self.assertIn("--headless-scan", text)                        # Scan ohne Fenster statt rohem clamscan
        self.assertNotIn("clamscan", text)
        self.assertTrue(any("cron" in l.lower() for l in me.terminal.lines))   # Hinweis: cron läuft nicht
        self.assertEqual(me.refreshed, 1)

    def test_creating_twice_does_not_duplicate(self):
        self._create(str(self.home / "My Docs"))
        self._create(str(self.home / "My Docs"))
        self.assertEqual(len(u._cron_list(self.store.read_text())), 1)

    def test_delete_removes_only_our_entry(self):
        self._create(str(self.home / "My Docs"))
        name = u._cron_list(self.store.read_text())[0][0]
        me = FakeSelf(self.home, "x")
        me.schedule_list.currentItem.return_value = mock.Mock(data=lambda r: f"cron:{name}")
        with mock.patch.object(ts, "QMessageBox") as qm, mock.patch.object(ts, "Qt", mock.MagicMock()):
            qm.question.return_value = qm.StandardButton.Yes
            ts.ScheduleTabMixin._delete_schedule(me)
        after = self.store.read_text()
        self.assertNotIn(name, after)
        self.assertIn(FOREIGN, after)

    def test_invalid_target_changes_nothing(self):
        before = self.store.read_text()
        me = self._create(str(self.home / "gibtsnicht"))
        self.assertEqual(self.store.read_text(), before)
        self.assertEqual(len(me.terminal.lines), 1)

    def test_neither_systemd_nor_cron(self):
        with mock.patch.object(ts, "_cron_available", lambda: False):
            me = self._create(str(self.home / "My Docs"))
        self.assertEqual(len(me.terminal.lines), 1)


class ScheduleTabWithSystemd(FakeCrontab):
    """Zeitplan über systemd-Timer: Unit-Dateien und systemctl-Aufrufe."""

    def setUp(self):
        super().setUp()
        from tests import stub_commands
        bin_dir, self.systemctl_log = stub_commands(("systemctl",))
        patcher = mock.patch.dict(os.environ, {"PATH": f"{bin_dir}:{os.environ['PATH']}"})
        patcher.start(); self.addCleanup(patcher.stop)
        (self.home / "My Docs").mkdir()
        for p in (mock.patch.object(ts, "_systemd_user_available", lambda: True),
                  mock.patch.object(ts, "default_exec_argv", lambda: ["/usr/bin/virenscanner"])):
            p.start(); self.addCleanup(p.stop)

    def test_service_runs_the_headless_scan_with_the_target(self):
        import shlex
        me = FakeSelf(self.home, str(self.home / "My Docs"))
        ts.ScheduleTabMixin._create_schedule(me)
        unit_dir = self.home / ".config/systemd/user"
        [service] = unit_dir.glob("*.service")
        [exec_line] = [l for l in service.read_text().splitlines() if l.startswith("ExecStart=")]
        argv = shlex.split(exec_line.removeprefix("ExecStart="))
        self.assertEqual(argv, ["/usr/bin/virenscanner", "--headless-scan", str(self.home / "My Docs")])
        self.assertTrue(service.with_suffix(".timer").exists())
        calls = self.systemctl_log.read_text()
        self.assertIn("--user daemon-reload", calls)
        self.assertIn(f"--user enable --now {service.stem}.timer", calls)

    def test_timer_keeps_missed_runs(self):
        ts.ScheduleTabMixin._create_schedule(FakeSelf(self.home, str(self.home / "My Docs")))
        [timer] = (self.home / ".config/systemd/user").glob("*.timer")
        self.assertIn("Persistent=true", timer.read_text())
        self.assertIn("OnCalendar=Mon *-*-* 04:00:00", timer.read_text())


if __name__ == "__main__":
    unittest.main()
