# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Gespeicherter Fensterzustand und Tastenkürzel (auch bei kaputter Konfiguration)."""
import json
import unittest
from unittest import mock

from tests import HomeTestCase
from virenscan_app import config
from virenscan_app import window_state as ws


class Shortcuts(unittest.TestCase):
    def test_every_tab_is_reachable_and_keys_are_unique(self):
        keys = ws.tab_shortcuts()
        self.assertEqual(len({k for k, _ in keys}), len(keys), "doppeltes Kürzel")
        self.assertEqual({i for _, i in keys}, set(range(ws.TAB_COUNT)))

    def test_specific_mapping(self):
        mapping = dict(ws.tab_shortcuts())
        self.assertEqual(mapping["Ctrl+1"], 0)
        self.assertEqual(mapping["Ctrl+9"], 8)
        self.assertEqual(mapping["Ctrl+0"], 9)
        self.assertEqual(mapping["F1"], ws.HELP_TAB)

    def test_tooltip_hint_prefers_the_ctrl_key(self):
        self.assertEqual(ws.shortcut_for_tab(0), "Ctrl+1")
        self.assertEqual(ws.shortcut_for_tab(ws.HELP_TAB), "Ctrl+9")    # nicht F1
        self.assertEqual(ws.shortcut_for_tab(9), "Ctrl+0")
        self.assertIsNone(ws.shortcut_for_tab(42))

    def test_fewer_tabs(self):
        keys = ws.tab_shortcuts(3)
        self.assertEqual([i for _, i in keys], [0, 1, 2])


class LastTab(unittest.TestCase):
    def test_valid_and_invalid(self):
        self.assertEqual(ws.clean_tab(3, 10), 3)
        for bad in (-1, 10, 99, "2", None, 1.5, True, [1]):
            with self.subTest(bad=bad):
                self.assertEqual(ws.clean_tab(bad, 10), 0)


class Ratios(unittest.TestCase):
    def test_valid_values_are_kept_and_clamped(self):
        self.assertEqual(ws.clean_ratios({"1": 0.55, "2": 0.4}), {1: 0.55, 2: 0.4})
        self.assertEqual(ws.clean_ratios({"1": 5, "2": -3}), {1: ws.MAX_RATIO, 2: ws.MIN_RATIO})

    def test_garbage_is_dropped(self):
        for raw in (None, [], "x", 3, {"x": 0.5}, {"1": "abc"}, {"1": None}, {"1": True},
                    {"1": float("nan")}, {"7": 0.5}, {"0": 0.5}):
            with self.subTest(raw=raw):
                self.assertEqual(ws.clean_ratios(raw), {})

    def test_export_roundtrip(self):
        exported = ws.export_ratios({1: 0.123456, 2: 0.9})
        self.assertEqual(exported, {"1": 0.1235, "2": 0.9})
        self.assertEqual(ws.clean_ratios(json.loads(json.dumps(exported))), {1: 0.1235, 2: 0.9})

    def test_only_terminal_tabs_are_exported(self):
        self.assertEqual(ws.export_ratios({0: 0.5, 1: 0.5}), {"1": 0.5})


class Window(unittest.TestCase):
    MIN, AVAIL = (1050, 980), (1920, 1080)

    def clean(self, raw):
        return ws.clean_window(raw, self.MIN, self.AVAIL)

    def test_normal_size_is_kept(self):
        self.assertEqual(self.clean({"width": 1300, "height": 1000, "maximized": False}),
                         {"width": 1300, "height": 1000, "maximized": False})

    def test_size_is_limited_to_minimum_and_screen(self):
        self.assertEqual(self.clean({"width": 100, "height": 100}), {"width": 1050, "height": 980, "maximized": False})
        self.assertEqual(self.clean({"width": 9000, "height": 9000}), {"width": 1920, "height": 1080, "maximized": False})

    def test_screen_smaller_than_minimum_never_goes_below_minimum(self):
        small = ws.clean_window({"width": 1200, "height": 1200}, self.MIN, (800, 600))
        self.assertEqual((small["width"], small["height"]), self.MIN)

    def test_maximized_only_when_exactly_true(self):
        self.assertTrue(self.clean({"width": 1200, "height": 1000, "maximized": True})["maximized"])
        self.assertFalse(self.clean({"width": 1200, "height": 1000, "maximized": "yes"})["maximized"])

    def test_garbage(self):
        for raw in (None, [], "x", {}, {"width": 1}, {"width": "a", "height": 5}, {"width": 0, "height": 100},
                    {"width": -5, "height": 100}, {"width": None, "height": None}):
            with self.subTest(raw=raw):
                self.assertIsNone(self.clean(raw))


class ConfigRoundtrip(HomeTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(config, "CONFIG_PATH", self.home / ".config/virenscan/config.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_state_survives_save_and_load_and_keeps_other_settings(self):
        cfg = config.load_config()
        cfg["language"] = "en"
        cfg["window"] = {"width": 1300, "height": 1000, "maximized": False}
        cfg["last_tab"] = 2
        cfg["split_user"] = ws.export_ratios({1: 0.6})
        config.save_config(cfg)
        loaded = config.load_config()
        self.assertEqual(loaded["language"], "en")
        self.assertEqual(ws.clean_tab(loaded["last_tab"], ws.TAB_COUNT), 2)
        self.assertEqual(ws.clean_ratios(loaded["split_user"]), {1: 0.6})
        self.assertEqual(ws.clean_window(loaded["window"], (1050, 980), (1920, 1080))["width"], 1300)

    def test_broken_config_file_falls_back_to_defaults(self):
        config.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        config.CONFIG_PATH.write_text("{kaputt")
        cfg = config.load_config()
        self.assertEqual(cfg["language"], "de")
        self.assertIsNone(ws.clean_window(cfg.get("window"), (1050, 980), (1920, 1080)))


if __name__ == "__main__":
    unittest.main()
