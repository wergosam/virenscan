# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Echtzeitschutz in der Oberfläche: Abläufe mit Attrappen (Einschalten, Ausschalten, Fehler, Funde)."""
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase
from virenscan_app import onaccess as oa
from virenscan_app import quarantine as q
from virenscan_app.ui import onaccess_ui as ui

M = ui.OnAccessMixin


class Item:
    def __init__(self, text): self._t = text
    def text(self): return self._t


class Folders:
    def __init__(self, paths=()): self.paths = list(paths); self.row = -1
    def count(self): return len(self.paths)
    def item(self, i): return Item(self.paths[i])
    def addItem(self, p): self.paths.append(p)
    def currentRow(self): return self.row
    def takeItem(self, i): self.paths.pop(i)


class Label:
    def __init__(self): self.text = self.style = self.tip = None
    def setText(self, t): self.text = t
    def setStyleSheet(self, s): self.style = s
    def setToolTip(self, t): self.tip = t


class Switch:
    def __init__(self): self.checked = False; self.enabled = True
    def setChecked(self, v): self.checked = v
    def setEnabled(self, v): self.enabled = v


class Tab:
    """Attrappe mit allen Methoden des Mixins."""
    def __init__(self, home, folders=(), extra="", action="move", max_mb=25):
        self.config = {}
        self.infected_dir = str(home / "Q")
        self.onaccess_folders = Folders(folders)
        self.onaccess_action = mock.Mock(currentData=lambda: action)
        self.onaccess_max_mb = mock.Mock(value=lambda: max_mb)
        self.onaccess_extra = mock.Mock(toPlainText=lambda: extra)
        self.cfg_onaccess_switch, self.lbl_onaccess, self.lbl_onaccess_state = Switch(), Label(), Label()
        self._onaccess_worker = None
        self._onaccess_syncing = False
        self._onaccess_cursor = oa.LogCursor()
        self.notifications, self.refreshed_infected = [], 0
        self.enable_calls = self.disable_calls = 0

    def _show_notification(self, title, body, level="info"): self.notifications.append((title, body, level))
    def _refresh_infected_list(self): self.refreshed_infected += 1


for name in ("_onaccess_refresh_status", "_onaccess_add_folder", "_onaccess_remove_folder", "_onaccess_collect",
             "_onaccess_save_config", "_onaccess_whitelist_dirs", "_onaccess_build", "_onaccess_files_text",
             "_onaccess_warn", "_onaccess_switch_toggled", "_onaccess_enable", "_onaccess_disable", "_onaccess_apply",
             "_onaccess_show_files", "_onaccess_uninstall", "_onaccess_run", "_onaccess_finished",
             "_onaccess_cursor_reset", "_onaccess_poll_log"):
    setattr(Tab, name, M.__dict__[name])          # __dict__: staticmethod bleibt staticmethod


GOOD_PRE = oa.Prerequisites("/usr/sbin/clamonacc", "/run/clamav/clamd.ctl", "clamav", "clamav-daemon", True, True)


class UiCase(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.downloads = self.home / "Downloads"; self.downloads.mkdir()
        self.mb = mock.MagicMock()
        self.dialog = mock.MagicMock()
        self.dialog.return_value.exec.return_value = 1            # QDialog.Accepted
        self.worker_cls = mock.MagicMock()
        self.saved = mock.Mock()
        patches = [mock.patch.object(ui, "QMessageBox", self.mb), mock.patch.object(ui, "OnAccessPreviewDialog", self.dialog),
                   mock.patch.object(ui, "ScriptWorker", self.worker_cls), mock.patch.object(ui, "save_config", self.saved),
                   mock.patch.object(ui, "QTimer", mock.Mock(singleShot=lambda ms, fn: fn())),
                   mock.patch.object(ui, "_sudo", lambda: "pkexec"),
                   mock.patch.object(ui, "tr", lambda k, **kw: f"{k}|{sorted(kw.items())}" if kw else k),
                   mock.patch.object(oa, "check_prerequisites", lambda: GOOD_PRE),
                   mock.patch.object(oa, "default_log_path", lambda home=None: self.home / "onaccess.log")]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        self.yes = self.mb.StandardButton.Yes

    def tab(self, **kw):
        kw.setdefault("folders", [str(self.downloads)])
        return Tab(self.home, **kw)

    def started_script(self):
        argv = self.worker_cls.call_args.args[0]
        self.assertEqual(argv[:3], ["pkexec", "sh", "-c"])
        return argv[3]


class Collect(UiCase):
    def test_valid_input(self):
        s, problems, text = self.tab(action="log", max_mb=50, extra="OnAccessMaxThreads 4")._onaccess_collect()
        self.assertEqual((s.paths, s.action, s.max_mb, s.extra, problems), ([str(self.downloads.resolve())], "log", 50, ["OnAccessMaxThreads 4"], []))

    def test_problems_are_reported_in_words(self):
        tab = self.tab(folders=["/", str(self.home / "gibtsnicht")], extra="User root")
        s, problems, _ = tab._onaccess_collect()
        joined = "\n".join(problems)
        self.assertIn("onaccess.err_root", joined)
        self.assertIn("onaccess.err_missing", joined)
        self.assertIn("onaccess.err_extra", joined)
        self.assertEqual(s.paths, [])

    def test_quarantine_cannot_be_watched(self):
        (self.home / "Q").mkdir()
        _, problems, _ = self.tab(folders=[str(self.home / "Q")])._onaccess_collect()
        self.assertTrue(any("err_quarantine" in p for p in problems))


class Enable(UiCase):
    def test_happy_path_writes_config_and_starts_a_privileged_worker(self):
        tab = self.tab(extra="OnAccessMaxThreads 4")
        tab._onaccess_enable()
        script = self.started_script()
        self.assertIn(f"OnAccessIncludePath {self.downloads.resolve()}", script)
        self.assertIn("LocalSocket /run/clamav/clamd.ctl", script)
        self.assertIn("OnAccessExcludeUname clamav", script)
        self.assertIn("OnAccessMaxThreads 4", script)
        self.assertIn(f"--move={tab.infected_dir}", script)
        self.assertIn("systemctl enable virenscanner-onaccess.service", script)
        self.assertEqual(tab.config["onaccess_paths"], [str(self.downloads.resolve())])
        self.assertEqual(tab.config["onaccess_extra"], "OnAccessMaxThreads 4")
        self.saved.assert_called()
        self.worker_cls.return_value.start.assert_called_once()
        self.assertIs(tab._onaccess_worker, self.worker_cls.return_value)
        self.assertTrue((self.home / "Q").is_dir())                 # Quarantäne wird angelegt

    def test_the_user_sees_the_exact_files_first(self):
        tab = self.tab()
        tab._onaccess_enable()
        text = self.dialog.call_args.args[0]
        self.assertIn(str(oa.CONF_PATH), text)
        self.assertIn(str(oa.UNIT_PATH), text)
        self.assertIn("ExecStart=", text)
        self.assertIn("OnAccessIncludePath", text)

    def test_cancelling_the_preview_changes_nothing(self):
        self.dialog.return_value.exec.return_value = 0
        tab = self.tab()
        tab._onaccess_enable()
        self.worker_cls.assert_not_called()
        self.saved.assert_not_called()
        self.assertEqual(tab.config, {})

    def test_log_only_mode_never_moves_files(self):
        tab = self.tab(action="log")
        tab._onaccess_enable()
        self.assertNotIn("--move", self.started_script())

    def test_invalid_input_blocks_everything(self):
        tab = self.tab(folders=["/"])
        tab._onaccess_enable()
        self.worker_cls.assert_not_called()
        self.dialog.assert_not_called()
        self.mb.warning.assert_called_once()

    def test_one_invalid_folder_blocks_even_if_another_is_valid(self):
        # sonst würde stillschweigend nur ein Teil der gewünschten Ordner überwacht
        tab = self.tab(folders=[str(self.downloads), str(self.home / "gibtsnicht")])
        tab._onaccess_enable()
        self.worker_cls.assert_not_called()
        self.dialog.assert_not_called()
        self.assertIn("onaccess.err_missing", self.mb.warning.call_args.args[2])

    def test_no_folder_is_refused(self):
        tab = self.tab(folders=[])
        tab._onaccess_enable()
        self.worker_cls.assert_not_called()
        self.assertIn("onaccess.err_no_folders", self.mb.warning.call_args.args[2])

    def test_missing_prerequisites_are_listed_and_nothing_starts(self):
        bad = oa.Prerequisites(None, None, None, None, False, True)
        with mock.patch.object(oa, "check_prerequisites", lambda: bad):
            tab = self.tab()
            tab._onaccess_enable()
        message = self.mb.warning.call_args.args[2]
        for key in ("need_clamonacc", "need_socket", "need_clamd"):
            self.assertIn(f"onaccess.{key}", message)
        self.worker_cls.assert_not_called()
        self.dialog.assert_not_called()

    def test_a_second_request_while_busy_is_ignored(self):
        tab = self.tab()
        tab._onaccess_worker = object()
        tab._onaccess_enable()
        tab._onaccess_disable()
        tab._onaccess_uninstall()
        self.worker_cls.assert_not_called()

    def test_whitelisted_folders_below_watched_ones_are_excluded(self):
        (self.downloads / "VMs").mkdir()
        (self.home / "Fremd").mkdir()
        wl = self.home / ".config/virenscan"; wl.mkdir(parents=True)
        (wl / "whitelist.txt").write_text(f"{self.downloads}/VMs\n{self.home}/Fremd\n\\.iso$\n/gibt/es/nicht\n")
        self.tab()._onaccess_enable()
        script = self.started_script()
        self.assertIn(f"OnAccessExcludePath {(self.downloads / 'VMs').resolve()}", script)
        self.assertNotIn("Fremd", script)


class Finished(UiCase):
    def test_success(self):
        tab = self.tab()
        tab._onaccess_worker = object()
        with mock.patch.object(oa, "detect_status", lambda: oa.Status("active")):
            tab._onaccess_finished(0, "OK", "onaccess.done_enable")
        self.assertIsNone(tab._onaccess_worker)
        self.assertIn("onaccess.done_enable", self.mb.information.call_args.args[2])
        self.assertTrue(tab.cfg_onaccess_switch.checked)

    def test_cancelled_password_prompt(self):
        tab = self.tab()
        tab._onaccess_finished(126, "", "x")
        self.assertIn("onaccess.err_auth", self.mb.warning.call_args.args[2])

    def test_failure_shows_the_last_lines_of_the_output(self):
        tab = self.tab()
        output = "\n".join(f"zeile {i}" for i in range(40))
        with mock.patch.object(oa, "detect_status", lambda: oa.Status("failed")):
            tab._onaccess_finished(1, output, "x")
        message = self.mb.warning.call_args.args[2]
        self.assertIn("zeile 39", message)
        self.assertNotIn("zeile 5\n", message)
        self.assertEqual(len(message.splitlines()) - 2, 18)
        self.assertFalse(tab.cfg_onaccess_switch.checked)             # Schalter zeigt den wahren Zustand


class DisableAndUninstall(UiCase):
    def test_disable_asks_first(self):
        tab = self.tab()
        self.mb.question.return_value = self.mb.StandardButton.No
        tab._onaccess_disable()
        self.worker_cls.assert_not_called()
        self.mb.question.return_value = self.yes
        tab._onaccess_disable()
        self.assertEqual(self.started_script().strip(), "systemctl disable --now virenscanner-onaccess.service")

    def test_uninstall_asks_first(self):
        tab = self.tab()
        self.mb.question.return_value = self.mb.StandardButton.No
        tab._onaccess_uninstall()
        self.worker_cls.assert_not_called()
        self.mb.question.return_value = self.yes
        tab._onaccess_uninstall()
        script = self.started_script()
        self.assertIn("rm -f", script)
        self.assertIn(str(oa.UNIT_PATH), script)


class Apply(UiCase):
    def test_invalid_settings_are_not_saved(self):
        tab = self.tab(folders=["/"])
        tab._onaccess_apply()
        self.saved.assert_not_called()
        self.mb.warning.assert_called_once()

    def test_inactive_service_only_saves(self):
        tab = self.tab(action="log", max_mb=77)
        tab._onaccess_status = oa.Status("inactive")
        tab._onaccess_apply()
        self.worker_cls.assert_not_called()
        self.assertEqual((tab.config["onaccess_action"], tab.config["onaccess_max_mb"]), ("log", 77))
        self.mb.information.assert_called_once()

    def test_running_service_is_restarted_with_the_new_configuration(self):
        tab = self.tab(max_mb=99)
        tab._onaccess_status = oa.Status("active")
        tab._onaccess_apply()
        self.assertIn("OnAccessMaxFileSize 99M", self.started_script())

    def test_failed_service_can_be_repaired_by_applying(self):
        tab = self.tab()
        tab._onaccess_status = oa.Status("failed")
        tab._onaccess_apply()
        self.worker_cls.assert_called_once()


class Switch_(UiCase):
    def test_syncing_does_not_trigger_actions(self):
        tab = self.tab()
        tab._onaccess_syncing = True
        tab._onaccess_switch_toggled(True)
        self.worker_cls.assert_not_called()
        self.dialog.assert_not_called()

    def test_checking_enables_unchecking_disables(self):
        tab = self.tab()
        tab._onaccess_switch_toggled(True)
        self.dialog.assert_called_once()
        self.mb.question.return_value = self.yes
        tab._onaccess_worker = None
        self.worker_cls.reset_mock()
        tab._onaccess_switch_toggled(False)
        self.assertIn("disable --now", self.started_script())

    def test_refreshing_the_status_never_triggers_a_privileged_action(self):
        tab = self.tab()
        with mock.patch.object(oa, "detect_status", lambda: oa.Status("active")):
            tab._onaccess_refresh_status()
        self.worker_cls.assert_not_called()
        self.assertFalse(tab._onaccess_syncing)


class StatusDisplay(UiCase):
    def show(self, state, worker=None):
        tab = self.tab()
        tab._onaccess_worker = worker
        with mock.patch.object(oa, "detect_status", lambda: oa.Status(state)):
            tab._onaccess_refresh_status()
        return tab

    def test_active_is_shown_in_the_status_bar_and_the_settings(self):
        tab = self.show("active")
        self.assertEqual(tab.lbl_onaccess.text, "🛡 onaccess.state_active")
        self.assertEqual(tab.lbl_onaccess_state.text, "🛡 onaccess.state_active")
        self.assertIn(ui.th.OK, tab.lbl_onaccess.style)
        self.assertTrue(tab.cfg_onaccess_switch.checked)

    def test_all_states(self):
        expected = {"active": ("OK", True), "starting": ("WARN", True), "inactive": ("MUTED", False),
                    "failed": ("DANGER", False), "not_installed": ("MUTED", False), "unsupported": ("MUTED", False)}
        for state, (token, checked) in expected.items():
            with self.subTest(state):
                tab = self.show(state)
                self.assertIn(getattr(ui.th, token), tab.lbl_onaccess.style)
                self.assertEqual(tab.cfg_onaccess_switch.checked, checked)
                self.assertIn(f"onaccess.state_{state}", tab.lbl_onaccess.text)

    def test_the_switch_is_disabled_without_systemd_and_while_working(self):
        self.assertFalse(self.show("unsupported").cfg_onaccess_switch.enabled)
        self.assertFalse(self.show("active", worker=object()).cfg_onaccess_switch.enabled)
        self.assertTrue(self.show("active").cfg_onaccess_switch.enabled)

    def test_works_before_the_widgets_exist(self):
        tab = self.tab()
        for attr in ("lbl_onaccess", "lbl_onaccess_state", "cfg_onaccess_switch"):
            delattr(tab, attr)
        with mock.patch.object(oa, "detect_status", lambda: oa.Status("active")):
            tab._onaccess_refresh_status()                          # darf nicht abstürzen


class Detections(UiCase):
    def setUp(self):
        super().setUp()
        self.log = self.home / "onaccess.log"
        self.qdir = self.home / "Q"; q.ensure_dir(self.qdir)
        self.tab_ = self.tab()

    def append(self, text):
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(text)

    def test_a_detection_notifies_and_is_recorded(self):
        (self.qdir / "virus.exe").write_bytes(b"MZ")
        self.append(f"/home/u/Downloads/virus.exe: Win.Test.EICAR FOUND\n/home/u/Downloads/virus.exe: moved to '{self.qdir / 'virus.exe'}'\n")
        self.tab_._onaccess_poll_log()
        [(title, body, level)] = self.tab_.notifications
        self.assertEqual(level, "critical")
        self.assertIn("virus.exe", body)
        self.assertIn("Win.Test.EICAR", body)
        self.assertIn("body_moved", body.replace("onaccess.notify_", ""))
        [entry] = q.QuarantineStore(self.qdir).list_entries()
        self.assertEqual((entry["original"], entry["signature"]), ("/home/u/Downloads/virus.exe", "Win.Test.EICAR"))
        self.assertEqual(self.tab_.refreshed_infected, 1)

    def test_report_only_mode_has_no_quarantine_entry(self):
        self.append("/home/u/Downloads/a.exe: Win.A FOUND\n")
        self.tab_._onaccess_poll_log()
        self.assertEqual(len(self.tab_.notifications), 1)
        self.assertIn("body_found", self.tab_.notifications[0][1].replace("onaccess.notify_", ""))
        self.assertEqual(q.QuarantineStore(self.qdir).list_entries(), [])

    def test_each_detection_is_reported_only_once(self):
        self.append("/a/x.exe: Win.A FOUND\n")
        self.tab_._onaccess_poll_log()
        self.tab_._onaccess_poll_log()
        self.assertEqual(len(self.tab_.notifications), 1)

    def test_old_log_content_is_not_replayed_after_start(self):
        self.append("/a/old.exe: Win.Old FOUND\n")
        self.tab_._onaccess_cursor_reset()
        self.tab_._onaccess_poll_log()
        self.assertEqual(self.tab_.notifications, [])
        self.append("/a/new.exe: Win.New FOUND\n")
        self.tab_._onaccess_poll_log()
        self.assertEqual(len(self.tab_.notifications), 1)

    def test_quiet_log_does_nothing(self):
        self.append("ruhiger Betrieb\n")
        self.tab_._onaccess_poll_log()
        self.assertEqual((self.tab_.notifications, self.tab_.refreshed_infected), ([], 0))

    def test_a_failing_quarantine_record_does_not_hide_the_message(self):
        self.append("/a/x.exe: Win.A FOUND\n/a/x.exe: moved to '/gibt/es/nicht'\n")
        self.tab_._onaccess_poll_log()
        self.assertEqual(len(self.tab_.notifications), 1)

    def test_notifications_do_not_depend_on_the_after_scan_setting(self):
        self.tab_.config["notify_on_done"] = False
        self.append("/a/x.exe: Win.A FOUND\n")
        self.tab_._onaccess_poll_log()
        self.assertEqual(len(self.tab_.notifications), 1)


class Folders_(UiCase):
    def test_add_and_remove(self):
        tab = self.tab(folders=["/a"])
        with mock.patch.object(ui, "QFileDialog", mock.Mock(getExistingDirectory=lambda *a: "/b")):
            tab._onaccess_add_folder()
            tab._onaccess_add_folder()                              # kein Duplikat
        self.assertEqual(tab.onaccess_folders.paths, ["/a", "/b"])
        tab.onaccess_folders.row = 0
        tab._onaccess_remove_folder()
        self.assertEqual(tab.onaccess_folders.paths, ["/b"])
        tab.onaccess_folders.row = -1
        tab._onaccess_remove_folder()                               # nichts ausgewählt
        self.assertEqual(tab.onaccess_folders.paths, ["/b"])

    def test_cancelled_dialog(self):
        tab = self.tab(folders=[])
        with mock.patch.object(ui, "QFileDialog", mock.Mock(getExistingDirectory=lambda *a: "")):
            tab._onaccess_add_folder()
        self.assertEqual(tab.onaccess_folders.paths, [])


class ShowFiles(UiCase):
    def test_preview_only(self):
        tab = self.tab()
        tab._onaccess_show_files()
        self.assertEqual(self.dialog.call_args.kwargs, {"confirm": False})
        self.worker_cls.assert_not_called()
        self.saved.assert_not_called()

    def test_missing_prerequisites(self):
        with mock.patch.object(oa, "check_prerequisites", lambda: oa.Prerequisites(None, None, None, None, False, True)):
            self.tab()._onaccess_show_files()
        self.dialog.assert_not_called()
        self.mb.warning.assert_called_once()


class ClosingTheWindow(unittest.TestCase):
    """Beim Schließen nie einen laufenden Hintergrund-Thread zerstören."""

    def close_with(self, **workers):
        from virenscan_app.ui import main_window as mw
        win = mock.Mock(worker=None, clean_worker=None, _tmpfiles=[], tray=None, _onaccess_worker=None, _diag_worker=None)
        for k, v in workers.items():
            setattr(win, k, v)
        event = mock.Mock()
        mw.MainWindow.closeEvent(win, event)
        event.accept.assert_called_once()
        return win

    def test_a_finishing_worker_is_waited_for(self):
        worker = mock.Mock(isRunning=mock.Mock(side_effect=[True, False]))
        self.close_with(_onaccess_worker=worker)
        worker.wait.assert_called_once_with(8000)
        worker.terminate.assert_not_called()

    def test_a_stuck_worker_is_terminated_as_a_last_resort(self):
        worker = mock.Mock(isRunning=mock.Mock(return_value=True))
        self.close_with(_diag_worker=worker)
        worker.terminate.assert_called_once()

    def test_idle_workers_are_left_alone(self):
        worker = mock.Mock(isRunning=mock.Mock(return_value=False))
        self.close_with(_onaccess_worker=worker)
        worker.wait.assert_not_called()

    def test_closing_without_any_worker(self):
        self.close_with()


if __name__ == "__main__":
    unittest.main()
