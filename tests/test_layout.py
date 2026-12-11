# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Höhenaufteilung zwischen Tab-Bereich und Output (Splitter)."""
import types
import unittest
from unittest import mock

from tests import FakeTerminal
from virenscan_app.ui import main_window as mw

split = mw.split_tab_height


class SplitMath(unittest.TestCase):
    def test_content_height_is_used_by_default(self):
        self.assertEqual(split(650, 900, 380, 140), 650)

    def test_minimum_tab_height(self):
        self.assertEqual(split(300, 900, 380, 140), 380)

    def test_output_keeps_its_minimum(self):
        self.assertEqual(split(2000, 900, 380, 140), 760)

    def test_user_ratio(self):
        self.assertEqual(split(650, 900, 380, 140, 0.4), 380)     # nie unter dem Tab-Minimum
        self.assertEqual(split(650, 900, 380, 140, 0.6), 540)
        self.assertEqual(split(650, 900, 380, 140, 0.95), 760)

    def test_tiny_window_prefers_tab_minimum(self):
        self.assertEqual(split(650, 450, 380, 140), 380)


class Window:
    _terminal_tabs = {1, 2}

    def __init__(self, current, content, split_user=None):
        self.tabs = mock.Mock(currentIndex=lambda: current, minimumHeight=lambda: 380)
        self.sizes_set = None
        self._splitter = mock.Mock(height=lambda: 914, handleWidth=lambda: 14,
                                   setSizes=lambda v: setattr(self, "sizes_set", v),
                                   sizes=lambda: self.current_sizes)
        self.current_sizes = [600, 300]
        self._split_user = dict(split_user or {})
        self._tab_content_height = lambda i: content


class ApplySplit(unittest.TestCase):
    def test_cache_tab_fits_content(self):
        w = Window(1, 700)
        mw.MainWindow._apply_split(w, 1)
        self.assertEqual(w.sizes_set, [700, 200])

    def test_scan_tab_is_compact(self):
        w = Window(2, 430)
        mw.MainWindow._apply_split(w, 2)
        self.assertEqual(w.sizes_set, [430, 470])

    def test_user_choice_wins(self):
        w = Window(1, 700, {1: 0.5})
        mw.MainWindow._apply_split(w, 1)
        self.assertEqual(w.sizes_set, [450, 450])

    def test_stale_call_for_other_tab_is_ignored(self):
        w = Window(2, 430)
        mw.MainWindow._apply_split(w, 1)
        self.assertIsNone(w.sizes_set)

    def test_moving_the_handle_is_remembered_per_tab(self):
        w = Window(1, 700)
        w.current_sizes = [500, 400]
        mw.MainWindow._on_splitter_moved(w, 0, 1)
        self.assertAlmostEqual(w._split_user[1], 500 / 900)
        self.assertNotIn(2, w._split_user)

    def test_tabs_without_terminal_are_not_remembered(self):
        w = Window(0, 700)
        mw.MainWindow._on_splitter_moved(w, 0, 1)
        self.assertEqual(w._split_user, {})


if __name__ == "__main__":
    unittest.main()
