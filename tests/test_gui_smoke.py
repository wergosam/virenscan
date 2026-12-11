# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""GUI-Smoke-Tests mit echtem PyQt6 (QT_QPA_PLATFORM=offscreen). Ohne PyQt6 übersprungen."""
import unittest
from unittest import mock

from tests import HAVE_QT, HomeTestCase

if HAVE_QT:
    from PyQt6.QtGui import QShortcut
    from PyQt6.QtWidgets import QApplication, QLabel, QSplitter, QPushButton
    from virenscan_app import __version__, cli, config, theme
    from virenscan_app import exclusions
    from virenscan_app.ui import MainWindow

TAB_COUNT = 10
ABOUT = 9
TERMINAL_TABS = {1, 2}      # CACHE, SCAN


@unittest.skipUnless(HAVE_QT, "PyQt6 nicht installiert")
class MainWindowSmoke(HomeTestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        # Startprüfungen (clamscan, Signaturen, Log-Bereinigung) sollen keine Dialoge öffnen
        for name in ("_check_clamav", "_check_signature_age", "_cleanup_logs_on_start"):
            p = mock.patch.object(MainWindow, name, lambda self: None)
            p.start()
            self.addCleanup(p.stop)
        # Konfiguration pro Test isolieren (CONFIG_PATH wird beim Import berechnet)
        p = mock.patch.object(config, "CONFIG_PATH", self.home / "config.json")
        p.start()
        self.addCleanup(p.stop)
        self.win = MainWindow()
        self.addCleanup(self.win.deleteLater)

    def test_window_title_is_just_the_name(self):
        self.assertEqual(self.win.windowTitle(), "Virenscanner")

    def test_all_tabs_exist_and_have_tooltips(self):
        self.assertEqual(self.win.tabs.count(), TAB_COUNT)
        for i in range(TAB_COUNT):
            with self.subTest(tab=i):
                self.assertTrue(self.win.tabs.tabToolTip(i))

    def test_version_is_only_shown_in_the_about_tab(self):
        about = self.win.tabs.widget(ABOUT)
        for label in self.win.findChildren(QLabel):
            if f"v{__version__}" in label.text() and not about.isAncestorOf(label):
                self.fail(f"Versionsnummer außerhalb von ÜBER: {label.text()!r}")

    def test_info_banner_is_gone(self):
        self.assertFalse(hasattr(self.win, "_make_infobox"))

    def test_tabs_and_output_share_a_vertical_splitter(self):
        splitter = self.win._splitter
        self.assertIsInstance(splitter, QSplitter)
        self.assertEqual(splitter.count(), 2)
        self.assertIs(splitter.widget(0), self.win.tabs)

    def test_output_area_only_visible_for_scan_and_cache(self):
        for i in range(TAB_COUNT):
            with self.subTest(tab=i):
                self.win.tabs.setCurrentIndex(i)
                self.assertEqual(not self.win._terminal_container.isHidden(), i in TERMINAL_TABS)

    def test_tab_tooltips_show_the_shortcut(self):
        self.assertTrue(self.win.tabs.tabToolTip(0).endswith("[Ctrl+1]"))
        self.assertTrue(self.win.tabs.tabToolTip(9).endswith("[Ctrl+0]"))

    def test_shortcuts_are_registered_on_the_tab_widget(self):
        self.assertGreaterEqual(len(self.win.tabs.findChildren(QShortcut)), 11)

    def test_last_tab_and_layout_are_restored_after_restart(self):
        self.win.tabs.setCurrentIndex(3)
        self.win._split_user[1] = 0.6
        self.win._save_window_state()
        saved = config.load_config()
        self.assertEqual(saved["last_tab"], 3)
        self.assertEqual(saved["split_user"], {"1": 0.6})
        self.assertGreater(saved["window"]["width"], 0)
        second = MainWindow()
        self.addCleanup(second.deleteLater)
        self.assertEqual(second.tabs.currentIndex(), 3)
        self.assertEqual(second._split_user, {1: 0.6})

    def test_command_line_request_opens_the_scan_tab(self):
        request = cli.CliRequest(paths=[str(self.home)], scan=False)
        self.win.apply_cli_request(request)
        self.assertEqual(self.win.tabs.currentIndex(), 2)
        self.assertEqual(self.win.custom_path.text(), str(self.home))

    def test_switching_to_the_dark_theme_applies_everywhere(self):
        self.addCleanup(theme.apply_to_app, self.app, "light")
        self.win.config["theme"] = "auto"
        self.win.cfg_theme.setCurrentIndex(theme.PREFERENCES.index("dark"))
        self.assertEqual(theme.CURRENT, "dark")
        self.assertIn(theme.DARK["BG"], self.app.styleSheet())
        self.assertEqual(config.load_config()["theme"], "dark")
        self.assertEqual(self.win.tabs.count(), TAB_COUNT)            # Oberfläche wurde neu aufgebaut

    def test_theme_choice_is_used_at_startup(self):
        self.addCleanup(theme.apply_to_app, self.app, "light")
        cfg = config.load_config(); cfg["theme"] = "dark"; config.save_config(cfg)
        theme.apply_to_app(self.app, config.load_config()["theme"])
        self.assertEqual(theme.CURRENT, "dark")

    def test_tray_follows_the_setting(self):
        self.win.config["tray_icon"] = False
        self.win._setup_tray()
        self.assertIsNone(self.win.tray)

    def test_folder_name_exclusions_are_listed_with_checkboxes(self):
        lst = self.win.exclude_list
        self.assertEqual(lst.count(), len(exclusions.BUILTIN_NAMES))
        self.assertTrue(all(lst.item(i).toolTip() for i in range(lst.count())))
        self.win.exclude_input.setText("Mein Cache")
        self.win._exclusion_add()
        self.assertEqual(lst.count(), len(exclusions.BUILTIN_NAMES) + 1)
        self.assertEqual(config.load_config()["exclude_custom"], ["Mein Cache"])

    def test_realtime_protection_shows_its_state_in_the_status_bar_and_settings(self):
        self.assertTrue(self.win.lbl_onaccess.text())
        self.assertTrue(self.win.lbl_onaccess_state.text())
        self.assertTrue(self.win.lbl_onaccess.toolTip())

    def test_realtime_protection_settings_are_complete(self):
        w = self.win
        for widget in (w.cfg_onaccess_switch, w.onaccess_folders, w.onaccess_action, w.onaccess_max_mb, w.onaccess_extra):
            self.assertTrue(widget.toolTip())
        self.assertEqual(w.onaccess_action.count(), 2)
        collected, problems, _ = w._onaccess_collect()
        self.assertEqual(problems, [])

    def test_the_switch_is_off_and_harmless_when_the_service_is_not_running(self):
        # Zustand erfinden statt das echte System zu fragen: läuft der Dienst auf dem
        # Rechner, auf dem getestet wird, wäre der Schalter sonst zu Recht an.
        from virenscan_app import onaccess as oa
        with mock.patch.object(oa, "detect_status", return_value=oa.Status("inactive")):
            self.win._onaccess_refresh_status()
        self.assertFalse(self.win.cfg_onaccess_switch.isChecked())

    def test_scan_buttons_have_tooltips(self):
        buttons = self.win._scan_buttons
        self.assertGreaterEqual(len(buttons), 9)
        self.assertTrue(all(isinstance(b, QPushButton) and b.toolTip() for b in buttons))


if __name__ == "__main__":
    unittest.main()
