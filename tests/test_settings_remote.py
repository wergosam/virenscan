# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Einstellungen zur Meldung geplanter Scans: Prüfung, Speichern, Testmeldung."""
import unittest
from unittest import mock

from tests import HomeTestCase
from virenscan_app import notify
from virenscan_app.ui import tab_settings as tset

Mixin = tset.SettingsTabMixin


class Field:
    def __init__(self, value=""): self.value = value
    def text(self): return self.value
    def isChecked(self): return self.value
    def setChecked(self, v): self.value = v


def make_tab(url="", mail="", only=True):
    me = mock.MagicMock()
    me.config = {}
    me.cfg_webhook, me.cfg_mail, me.cfg_only_problems = Field(url), Field(mail), Field(only)
    me._remote_problem = lambda: Mixin._remote_problem(me)
    me.cfg_infected_dir = Field("/q"); me.cfg_notify = Field(True); me.cfg_tray = Field(True)
    me.cfg_auto_update = Field(False); me.cfg_sig_warn = mock.Mock(value=lambda: 3); me.cfg_log_age = mock.Mock(value=lambda: 30)
    return me


class Settings(HomeTestCase):
    def setUp(self):
        super().setUp()
        for target, value in (("QMessageBox", mock.MagicMock()), ("QApplication", mock.MagicMock()),
                              ("Qt", mock.MagicMock()), ("save_config", mock.Mock()),
                              ("tr", lambda k, **kw: f"{k}|{sorted(kw.items())}" if kw else k)):
            p = mock.patch.object(tset, target, value); p.start(); self.addCleanup(p.stop)

    def test_validation(self):
        self.assertIsNone(Mixin._remote_problem(make_tab()))
        self.assertIsNone(Mixin._remote_problem(make_tab("https://example.org/h", "a@b.ch, c@d.org")))
        self.assertEqual(Mixin._remote_problem(make_tab("ftp://x")), "remote.err_url")
        self.assertIn("kaputt", Mixin._remote_problem(make_tab("", "a@b.ch kaputt")))

    def test_saving_stores_the_values_normalized(self):
        me = make_tab(" https://example.org/h ", "a@b.ch;c@d.org  a@b.ch", only=False)
        Mixin._save_settings(me)
        self.assertEqual(me.config["remote_webhook_url"], "https://example.org/h")
        self.assertEqual(me.config["remote_mail_to"], "a@b.ch, c@d.org")
        self.assertIs(me.config["scheduled_only_problems"], False)
        tset.save_config.assert_called_once()

    def test_invalid_input_blocks_saving_and_tells_why(self):
        me = make_tab("not a url")
        Mixin._save_settings(me)
        tset.save_config.assert_not_called()
        self.assertEqual(me.config, {})
        tset.QMessageBox.warning.assert_called_once()

    def test_test_message_goes_to_both_targets(self):
        me = make_tab("https://example.org/h", "a@b.ch")
        with mock.patch.object(notify, "send_webhook", return_value=None) as wh, \
                mock.patch.object(notify, "send_mail", return_value=None) as ml:
            Mixin._remote_test(me)
        self.assertEqual(wh.call_args.args[0], "https://example.org/h")
        self.assertEqual(wh.call_args.args[1]["status"], "clean")
        self.assertEqual(ml.call_args.args[0], ["a@b.ch"])
        tset.QMessageBox.information.assert_called_once()
        tset.QApplication.restoreOverrideCursor.assert_called_once()

    def test_a_failure_is_shown_and_the_cursor_is_restored(self):
        me = make_tab("https://example.org/h", "a@b.ch")
        with mock.patch.object(notify, "send_webhook", return_value="HTTP 404"), \
                mock.patch.object(notify, "send_mail", return_value="sendmail not found"):
            Mixin._remote_test(me)
        message = tset.QMessageBox.warning.call_args.args[2]
        self.assertIn("HTTP 404", message)
        self.assertIn("sendmail not found", message)
        tset.QApplication.restoreOverrideCursor.assert_called_once()

    def test_nothing_entered(self):
        Mixin._remote_test(make_tab())
        tset.QMessageBox.information.assert_called_once()
        tset.QApplication.setOverrideCursor.assert_not_called()

    def test_test_uses_unsaved_values_and_saves_nothing(self):
        me = make_tab("https://example.org/h")
        with mock.patch.object(notify, "send_webhook", return_value=None):
            Mixin._remote_test(me)
        tset.save_config.assert_not_called()

    def test_invalid_input_is_not_sent(self):
        with mock.patch.object(notify, "send_webhook") as wh:
            Mixin._remote_test(make_tab("javascript:alert(1)"))
        wh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
