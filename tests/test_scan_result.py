# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Scan-Ergebnis, Meldungstexte, Tray-Symbol und Abläufe nach einem Scan."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from tests import FakeTerminal
from virenscan_app import scan_result as sr
from virenscan_app.ui import main_window as mw
from virenscan_app.ui import tab_scan
from virenscan_app.ui.tab_scan import ScanTabMixin

SUMMARY = ["----------- SCAN SUMMARY -----------", "Scanned files: 1234", "Infected files: 2", "Total errors: 1"]
FOUND = ["/home/u/a b.exe: Win.Test.EICAR FOUND", "/home/u/a b.exe: moved to '/q/a b.exe'", "/home/u/c.exe: Win.B FOUND"]


def tr(key, **kw):
    return key + (":" + ",".join(f"{k}={v}" for k, v in sorted(kw.items())) if kw else "")


class BuildResult(unittest.TestCase):
    def test_infected_scan(self):
        r = sr.build_result("Scan: Downloads", 1, FOUND + SUMMARY, 125)
        self.assertEqual((r.status, r.scanned, r.infected, r.errors), ("infected", 1234, 2, 1))
        self.assertEqual(r.duration_text, "2m 5s")
        self.assertEqual([(d.path, d.signature, d.moved_to) for d in r.detections],
                         [("/home/u/a b.exe", "Win.Test.EICAR", "/q/a b.exe"), ("/home/u/c.exe", "Win.B", None)])

    def test_clean_scan(self):
        r = sr.build_result("x", 0, ["Scanned files: 10", "Infected files: 0"], 3)
        self.assertEqual((r.status, r.infected_count, r.detections), ("clean", 0, []))

    def test_error_codes(self):
        for code in (2, 50, -1):
            self.assertEqual(sr.build_result("x", code, [], 0).status, "error")

    def test_count_falls_back_to_found_lines_without_summary(self):
        r = sr.build_result("x", 1, FOUND, 0)
        self.assertEqual((r.infected, r.infected_count), (None, 2))

    def test_same_file_reported_twice_counts_once(self):
        r = sr.build_result("x", 1, ["/a: S FOUND", "/a: S FOUND"], 0)
        self.assertEqual(len(r.detections), 1)

    def test_moved_line_without_a_found_line_is_ignored(self):
        self.assertEqual(sr.build_result("x", 1, ["/a: moved to '/q/a'"], 0).detections, [])

    def test_duration_text_edge_cases(self):
        self.assertEqual(sr.ScanResult("x", 0, duration_s=0).duration_text, "0m 0s")
        self.assertEqual(sr.ScanResult("x", 0, duration_s=3725).duration_text, "62m 5s")
        self.assertEqual(sr.ScanResult("x", 0, duration_s=-5).duration_text, "0m 0s")


class NotificationText(unittest.TestCase):
    def test_clean(self):
        title, body, level = sr.notification(sr.build_result("x", 0, [], 65), tr)
        self.assertEqual((title, level), ("scan.notify_done_title", "info"))
        self.assertIn("1m 5s", body)

    def test_infected_names_the_first_file_and_the_rest(self):
        title, body, level = sr.notification(sr.build_result("x", 1, FOUND + SUMMARY, 5), tr)
        self.assertEqual((title, level), ("scan.notify_infected_title", "critical"))
        self.assertIn("count=2", body)
        self.assertIn("a b.exe: Win.Test.EICAR", body)
        self.assertNotIn("/home/u/", body)               # nur der Dateiname, nicht der ganze Pfad
        self.assertIn("scan.notify_and_more:count=1", body)

    def test_error(self):
        title, body, level = sr.notification(sr.build_result("x", 2, [], 5), tr)
        self.assertEqual((title, level), ("scan.notify_error_title", "warning"))
        self.assertIn("code=2", body)


class FakeScanTab:
    """Attrappe mit den Methoden, die nach einem Scan laufen."""
    _notify_result = ScanTabMixin._notify_result
    _show_scan_summary = ScanTabMixin._show_scan_summary

    def __init__(self, notify=True, mode="scan"):
        self.config = {"notify_on_done": notify}
        self._worker_mode = mode
        self._scan_start = datetime.now() - timedelta(seconds=65)
        self._scan_label = "Scan: Downloads"
        self._terminal_buffer = []
        self.terminal = FakeTerminal()
        self.notifications = []
        self.tabs = mock.Mock()
        self.progress, self.lbl_pct, self.btn_stop = mock.Mock(), mock.Mock(), mock.Mock()
        self._prog_widget, self.lbl_state = mock.Mock(), mock.Mock()
        self._set_scan_buttons_enabled = mock.Mock()
        self._refresh_infected_list = self._refresh_history = self._check_signature_age = mock.Mock()
        self.worker = object()

    def _show_notification(self, title, body, level="info"):
        self.notifications.append((title, body, level))


class AfterScan(unittest.TestCase):
    def finish(self, returncode, lines=(), **kw):
        tab = FakeScanTab(**kw)
        tab._terminal_buffer = list(lines)
        shown = []
        with mock.patch.object(tab_scan, "tr", tr), \
                mock.patch.object(tab_scan, "QTimer", mock.Mock(singleShot=lambda ms, fn: fn())), \
                mock.patch.object(tab_scan, "ScanSummaryDialog", lambda r, parent: shown.append(r) or mock.Mock()):
            ScanTabMixin._on_worker_done(tab, returncode)
        return tab, shown

    def test_clean_scan_sends_one_info_message_and_no_dialog(self):
        tab, shown = self.finish(0, ["Scanned files: 5", "Infected files: 0"])
        self.assertEqual([n[2] for n in tab.notifications], ["info"])
        self.assertEqual(shown, [])

    def test_infected_scan_sends_critical_message_and_shows_the_dialog_once(self):
        tab, shown = self.finish(1, FOUND + SUMMARY)
        self.assertEqual([n[2] for n in tab.notifications], ["critical"])
        self.assertEqual(len(shown), 1)
        self.assertEqual(shown[0].infected_count, 2)
        self.assertEqual(shown[0].label, "Scan: Downloads")
        self.assertGreaterEqual(shown[0].duration_s, 64)

    def test_error_scan_sends_a_warning_but_no_dialog(self):
        tab, shown = self.finish(2)
        self.assertEqual([n[2] for n in tab.notifications], ["warning"])
        self.assertEqual(shown, [])

    def test_notifications_can_be_switched_off_but_the_dialog_stays(self):
        tab, shown = self.finish(1, FOUND + SUMMARY, notify=False)
        self.assertEqual(tab.notifications, [])
        self.assertEqual(len(shown), 1)

    def test_signature_update_uses_the_same_notification_path(self):
        tab, _ = self.finish(0, mode="update")
        self.assertEqual([n[2] for n in tab.notifications], ["info"])

    def test_the_summary_dialog_jumps_to_the_quarantine_tab(self):
        tab = FakeScanTab()
        dlg = mock.Mock()
        with mock.patch.object(tab_scan, "ScanSummaryDialog", lambda r, parent: dlg):
            ScanTabMixin._show_scan_summary(tab, sr.build_result("x", 1, FOUND, 1))
        (callback,), _ = dlg.open_quarantine.connect.call_args
        callback()
        tab.tabs.setCurrentIndex.assert_called_once_with(3)
        dlg.show.assert_called_once()


class Window:
    """Attrappe des Hauptfensters für Tray und Meldungen."""
    _setup_tray = mw.MainWindow._setup_tray
    _show_notification = mw.MainWindow._show_notification
    _raise_window = mw.MainWindow._raise_window
    _tray_quick_scan = mw.MainWindow._tray_quick_scan

    def __init__(self, tray_icon=True):
        self.config = {"tray_icon": tray_icon}
        self.tray = None
        self.tabs = mock.Mock()
        self.showNormal, self.raise_, self.activateWindow = mock.Mock(), mock.Mock(), mock.Mock()
        self._scan_downloads = mock.Mock()
        self.close = mock.Mock()


class TrayAndNotifications(unittest.TestCase):
    def setUp(self):
        self.qtray = mock.patch.object(mw, "QSystemTrayIcon").start()
        self.qmenu = mock.patch.object(mw, "QMenu").start()
        mock.patch.object(mw, "QApplication").start()
        mock.patch.object(mw, "QIcon").start()
        mock.patch.object(mw, "tr", tr).start()
        self.notify = mock.patch.object(mw, "_notify").start()
        self.addCleanup(mock.patch.stopall)

    def test_no_tray_when_the_desktop_has_none(self):
        self.qtray.isSystemTrayAvailable.return_value = False
        w = Window(); w._setup_tray()
        self.assertIsNone(w.tray)

    def test_no_tray_when_switched_off(self):
        self.qtray.isSystemTrayAvailable.return_value = True
        w = Window(tray_icon=False); w._setup_tray()
        self.assertIsNone(w.tray)
        self.qtray.assert_not_called()

    def test_tray_is_created_with_a_three_entry_menu(self):
        self.qtray.isSystemTrayAvailable.return_value = True
        w = Window(); w._setup_tray()
        self.assertIs(w.tray, self.qtray.return_value)
        w.tray.show.assert_called_once()
        menu = self.qmenu.return_value
        self.assertEqual([c.args[0] for c in menu.addAction.call_args_list], ["tray.show", "tray.quick_scan", "tray.quit"])

    def test_menu_entries_trigger_the_right_actions(self):
        self.qtray.isSystemTrayAvailable.return_value = True
        w = Window(); w._setup_tray()
        callbacks = {c.args[0]: c.args[1] for c in self.qmenu.return_value.addAction.call_args_list}
        callbacks["tray.quit"]()
        w.close.assert_called_once()
        callbacks["tray.show"]()
        w.showNormal.assert_called_once()

    def test_rebuilding_the_tray_removes_the_old_one(self):
        self.qtray.isSystemTrayAvailable.return_value = True
        w = Window(); w._setup_tray()
        old = w.tray
        w._setup_tray()
        old.hide.assert_called_once()
        old.deleteLater.assert_called_once()

    def test_switching_it_off_removes_the_symbol(self):
        self.qtray.isSystemTrayAvailable.return_value = True
        w = Window(); w._setup_tray(); old = w.tray
        w.config["tray_icon"] = False
        w._setup_tray()
        self.assertIsNone(w.tray)
        old.hide.assert_called_once()

    def test_quick_scan_from_the_tray_raises_the_window_and_starts_the_scan(self):
        w = Window()
        w._tray_quick_scan()
        w.showNormal.assert_called_once()
        w.activateWindow.assert_called_once()
        w.tabs.setCurrentIndex.assert_called_once_with(2)
        w._scan_downloads.assert_called_once()

    def test_message_goes_to_the_tray_when_there_is_one(self):
        w = Window(); w.tray = mock.Mock()
        w._show_notification("Titel", "Text", "critical")
        args = w.tray.showMessage.call_args.args
        self.assertEqual(args[:2], ("Titel", "Text"))
        self.assertIs(args[2], self.qtray.MessageIcon.Critical)
        self.notify.assert_not_called()

    def test_without_tray_notify_send_is_used(self):
        w = Window()
        for level, icon in (("info", "security-high"), ("warning", "dialog-warning"), ("critical", "dialog-warning")):
            with self.subTest(level):
                self.notify.reset_mock()
                w._show_notification("T", "B", level)
                self.notify.assert_called_once_with("T", "B", icon)


if __name__ == "__main__":
    unittest.main()
