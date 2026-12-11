# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Diagnose-Bericht: Hinweislogik, Anonymisierung, Smoke-Test und Abläufe im Update-Tab."""
import getpass
import types
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase
from virenscan_app import diagnose as dg
from virenscan_app.ui import tab_update as tu

BASE = dict(
    tools={"clamscan": {"found": True}, "clamdscan": {"found": True}},
    db_files={"daily.cld": 1}, sig_age=1, db_dir="/var/lib/clamav",
    clamd_conf="/etc/clamav/clamd.conf", freshclam_conf="/etc/clamav/freshclam.conf",
    clamd_example=False, freshclam_example=False,
    units={"clamav-daemon": {"exists": True, "active": True}}, clamd_running=True, systemd=True,
    pkexec="/usr/bin/pkexec", sudo="/usr/bin/sudo", polkit_agents=["lxqt-policykit-agent"], desktop="LXQt",
    selinux=None, selinux_bools={}, apparmor=None, apparmor_profiles=[],
    cron_available=True, cron_running=True, atomic=False,
    quarantine={"path": "/q", "exists": True, "mode": "0o700", "entries": 0},
)


def hints(**over):
    return [k for k, _ in dg.derive_hints({**BASE, **over})]


class HintLogic(unittest.TestCase):
    def test_healthy_system_has_no_hints(self):
        self.assertEqual(hints(), [])

    def test_missing_clamav_and_database(self):
        self.assertIn("diag.hint_no_clamav", hints(tools={"clamscan": {"found": False}}))
        self.assertIn("diag.hint_no_db", hints(db_files={}, sig_age=None))

    def test_example_line_names_the_file(self):
        self.assertIn("diag.hint_example", hints(clamd_example=True))
        params = dict(dg.derive_hints({**BASE, "freshclam_example": True}))["diag.hint_example"]
        self.assertEqual(params["path"], "/etc/clamav/freshclam.conf")

    def test_old_signatures_threshold(self):
        self.assertIn("diag.hint_old_sigs", hints(sig_age=10))
        self.assertNotIn("diag.hint_old_sigs", hints(sig_age=7))

    def test_stopped_daemon_names_the_unit(self):
        h = dict(dg.derive_hints({**BASE, "units": {"clamd@scan": {"exists": True, "active": False}},
                                  "clamd_running": False}))
        self.assertEqual(h["diag.hint_clamd_stopped"]["unit"], "clamd@scan")

    def test_clamdscan_without_service(self):
        self.assertIn("diag.hint_no_clamd_unit", hints(units={}))

    def test_freshclam_service_info(self):
        self.assertIn("diag.hint_freshclam_service", hints(
            units={"clamav-freshclam": {"exists": True, "active": True}, "clamav-daemon": {"exists": True, "active": True}}))

    def test_polkit_agent_depends_on_desktop(self):
        self.assertIn("diag.hint_polkit_agent", hints(polkit_agents=[], desktop="i3"))
        self.assertNotIn("diag.hint_polkit_agent", hints(polkit_agents=[], desktop="GNOME"))
        self.assertNotIn("diag.hint_polkit_agent", hints(polkit_agents=[], desktop="KDE"))

    def test_privilege_tools(self):
        self.assertIn("diag.hint_sudo_gui", hints(pkexec=None))
        self.assertIn("diag.hint_no_privilege_tool", hints(pkexec=None, sudo=None))

    def test_selinux(self):
        off = {"antivirus_can_scan_system": "off"}
        self.assertIn("diag.hint_selinux", hints(selinux="Enforcing", selinux_bools=off))
        self.assertNotIn("diag.hint_selinux", hints(selinux="Enforcing", selinux_bools={"antivirus_can_scan_system": "on"}))
        self.assertNotIn("diag.hint_selinux", hints(selinux="Permissive", selinux_bools=off))

    def test_apparmor_needs_a_profile(self):
        self.assertIn("diag.hint_apparmor", hints(apparmor=True, apparmor_profiles=["/etc/apparmor.d/usr.sbin.clamd"]))
        self.assertNotIn("diag.hint_apparmor", hints(apparmor=True))

    def test_scheduler(self):
        self.assertIn("diag.hint_no_scheduler", hints(systemd=False, cron_available=False))
        self.assertIn("diag.hint_cron_stopped", hints(systemd=False, cron_running=False))
        self.assertFalse({"diag.hint_no_scheduler", "diag.hint_cron_stopped"} & set(hints(cron_available=False, cron_running=False)))

    def test_quarantine_permissions(self):
        params = dict(dg.derive_hints({**BASE, "quarantine": {"path": "/q", "exists": True, "mode": "0o755", "entries": 0}}))
        self.assertEqual(params["diag.hint_quarantine_perms"]["mode"], "0o755")
        self.assertNotIn("diag.hint_quarantine_perms",
                         hints(quarantine={"path": "/q", "exists": False, "mode": None, "entries": 0}))

    def test_atomic(self):
        self.assertIn("diag.hint_atomic", hints(atomic=True))


class Report(HomeTestCase):
    def facts(self, **over):
        f = {**BASE, "distro_name": "Test OS", "os_id": "test", "os_id_like": "", "os_version": "1", "pm": "apt",
             "kernel": "6.1", "arch": "x86_64", "desktop": "GNOME", "session": "wayland", "app_version": "1.0",
             "python": "3.12", "qt": None,
             "tools": {"clamscan": {"found": True, "path": "/usr/bin/clamscan", "version": "1.0"},
                       "freshclam": {"found": False, "path": "", "version": ""}},
             "clamd_user": "clamav", "socket": "/run/clamav/clamd.ctl", "socket_exists": True, "socket_mode": "0o666",
             "groups": ["<user>", "sudo"], "timers": 1, "cron_entries": 0,
             "quarantine": {"path": str(self.home / ".local/share/virenscan/quarantine"),
                            "exists": True, "mode": "0o700", "entries": 2}}
        f.update(over)
        return f

    def test_sections_and_missing_tool(self):
        rep = dg.render_report(self.facts())
        for section in ("System", "ClamAV tools", "Signature database", "Privileges",
                        "Security frameworks", "Scheduling", "Quarantine", "Hints"):
            self.assertIn(f"== {section} ==", rep)
        self.assertIn("freshclam: NOT FOUND", rep)

    def test_home_directory_is_abbreviated(self):
        rep = dg.render_report(self.facts())
        self.assertNotIn(str(self.home), rep)
        self.assertIn("~/.local/share/virenscan/quarantine", rep)

    def test_user_name_is_removed(self):
        user = getpass.getuser()
        if len(user) <= 2:
            self.skipTest("Benutzername zu kurz für eine sinnvolle Prüfung")
        rep = dg.render_report(self.facts(quarantine={"path": f"/home/{user}/q", "exists": True, "mode": "0o700", "entries": 0}))
        self.assertNotIn(f"/home/{user}", rep)
        self.assertIn("~/q", rep)

    def test_healthy_report_says_so(self):
        rep = dg.render_report(self.facts())
        self.assertTrue("Keine Auffälligkeiten" in rep or "No problems" in rep)

    def test_gathering_on_this_system_works(self):
        facts = dg.gather_facts(str(self.home / "q"))
        for key in ("tools", "db_dir", "units", "quarantine", "systemd", "groups", "timers"):
            self.assertIn(key, facts)
        rep = dg.render_report(facts)
        self.assertIn("== System ==", rep)
        self.assertNotIn(str(self.home), rep)


class UpdateTabFlows(unittest.TestCase):
    def test_diagnostics_show_dialog_with_report(self):
        shown = {}

        class FakeWorker:
            def __init__(self, directory):
                self.done = types.SimpleNamespace(connect=lambda cb: setattr(self, "cb", cb))

            def isRunning(self):
                return False

            def start(self):
                self.cb("REPORT-TEXT")

        class FakeDialog:
            def __init__(self, report, parent=None):
                shown["report"] = report

            def exec(self):
                shown["exec"] = True

        me = mock.MagicMock()
        me.infected_dir = "/q"
        me._diag_worker = None
        me._on_diagnostics_done = lambda r: tu.UpdateTabMixin._on_diagnostics_done(me, r)
        with mock.patch.object(tu, "DiagnoseWorker", FakeWorker), mock.patch.object(tu, "DiagnoseDialog", FakeDialog), \
                mock.patch.object(tu, "tr", lambda k, **kw: k):
            tu.UpdateTabMixin._show_diagnostics(me)
        self.assertEqual(shown, {"report": "REPORT-TEXT", "exec": True})
        self.assertEqual(me.btn_diag.setEnabled.call_args_list[-1], mock.call(True))
        self.assertEqual(me.btn_diag.setText.call_args_list[-1], mock.call("update.btn_diag"))

    def test_freshclam_runs_the_generated_script_and_warns_about_example(self):
        captured = {}

        class FakeWorkerThread:
            def __init__(self, cmd, *a, **k):
                captured["cmd"] = cmd
                self.output_line = self.finished_ok = self.progress_pct = mock.MagicMock()

            def isRunning(self):
                return False

            def start(self):
                pass

        me = mock.MagicMock()
        me.worker = None
        db = Path("/tmp")
        with mock.patch.object(tu, "WorkerThread", FakeWorkerThread), mock.patch.object(tu, "_sudo", lambda: "pkexec"), \
                mock.patch.object(tu, "_clamav_db_dir", lambda: db), \
                mock.patch.object(tu, "_active_unit", lambda: "clamav-freshclam"), \
                mock.patch.object(tu, "_check_clamd_running", lambda: True), \
                mock.patch.object(tu, "_first_existing", lambda p: Path("/etc/freshclam.conf")), \
                mock.patch.object(tu, "_conf_has_example", lambda p: True), \
                mock.patch.object(tu, "tr", lambda k, **kw: k):
            tu.UpdateTabMixin._run_freshclam(me)
        self.assertEqual(captured["cmd"][:3], ["pkexec", "sh", "-c"])
        self.assertIn("systemctl stop clamav-freshclam", captured["cmd"][3])
        self.assertIn("clamdscan --reload", captured["cmd"][3])
        self.assertTrue(any("hint_example_conf" in str(c) for c in me.terminal.append_line.call_args_list))


if __name__ == "__main__":
    unittest.main()
