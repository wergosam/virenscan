# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Ausschlüsse: Ordnernamen (eingebaut/eigen/abschaltbar) und Prüfung von Whitelist-Einträgen."""
import unittest
from unittest import mock

from tests import HomeTestCase, FakeTerminal, ere, HAVE_GREP
from virenscan_app import exclusions as ex
from virenscan_app import system_utils as su
from virenscan_app.ui import tab_whitelist as tw


class FolderNames(unittest.TestCase):
    def test_defaults_match_the_builtin_list(self):
        self.assertEqual(ex.active_names({}), list(su._STATIC_EXCLUDES))
        self.assertEqual(ex.exclude_flags({}), su._static_exclude_flags())
        self.assertEqual(ex.exclude_flags(None), su._static_exclude_flags())

    def test_valid_names(self):
        for text, expected in ((" My Cache ", "My Cache"), (".cache", ".cache"), ("Downloads/alt/", "Downloads/alt"),
                               ("a" * 100, "a" * 100), ("ümlaut ß", "ümlaut ß")):
            with self.subTest(text):
                self.assertEqual(ex.validate_name(text), (expected, None))

    def test_invalid_names(self):
        cases = {"": "exclusions.err_empty", "   ": "exclusions.err_empty", "/": "exclusions.err_empty",
                 "a" * 101: "exclusions.err_long", "/etc": "exclusions.err_name", "..": "exclusions.err_name",
                 "a/../b": "exclusions.err_name", ".": "exclusions.err_name", "a\nb": "exclusions.err_name",
                 "a\0b": "exclusions.err_name", "*.iso": "exclusions.err_wildcard", "foo?": "exclusions.err_wildcard"}
        for text, key in cases.items():
            with self.subTest(repr(text)):
                self.assertEqual(ex.validate_name(text), (None, key))
        for junk in (None, 5, ["x"]):
            self.assertEqual(ex.validate_name(junk), (None, "exclusions.err_name"))

    def test_config_values_are_sanitized(self):
        cfg = {"exclude_custom": ["ok", "ok", "/bad", 5, None, "dist", " x "], "exclude_disabled": "kein-Liste"}
        self.assertEqual(ex.custom_names(cfg), ["ok", "x"])          # Duplikate, Ungültiges, eingebaute raus
        self.assertEqual(ex.disabled_names(cfg), set())
        self.assertEqual(ex.clean_names("kaputt"), [])

    def test_switching_names_off_and_on(self):
        cfg = {}
        ex.set_enabled(cfg, "dist", False)
        self.assertNotIn("dist", ex.active_names(cfg))
        self.assertIn("node_modules", ex.active_names(cfg))
        ex.set_enabled(cfg, "dist", True)
        self.assertIn("dist", ex.active_names(cfg))
        self.assertEqual(cfg["exclude_disabled"], [])

    def test_unknown_names_cannot_be_disabled_into_the_config(self):
        cfg = {}
        ex.set_enabled(cfg, "gibt-es-nicht", False)
        self.assertEqual(cfg["exclude_disabled"], [])

    def test_custom_names_add_remove(self):
        cfg = {}
        self.assertEqual(ex.add_custom(cfg, " Mein Cache/ "), ("Mein Cache", None))
        self.assertIn("Mein Cache", ex.active_names(cfg))
        self.assertEqual(ex.add_custom(cfg, "Mein Cache"), (None, "exclusions.err_exists"))
        self.assertEqual(ex.add_custom(cfg, "env"), (None, "exclusions.err_exists"))        # eingebaut
        self.assertEqual(ex.add_custom(cfg, "*.iso"), (None, "exclusions.err_wildcard"))
        ex.set_enabled(cfg, "Mein Cache", False)
        self.assertNotIn("Mein Cache", ex.active_names(cfg))
        self.assertTrue(ex.remove_custom(cfg, "Mein Cache"))
        self.assertEqual((ex.custom_names(cfg), cfg["exclude_disabled"]), ([], []))
        self.assertFalse(ex.remove_custom(cfg, "Mein Cache"))
        self.assertFalse(ex.remove_custom(cfg, "dist"))                                 # eingebaute nur abschalten

    def test_no_state_leaks_between_calls(self):
        cfg = {}
        ex.add_custom(cfg, "x")
        self.assertEqual(ex.custom_names({}), [])

    @unittest.skipUnless(HAVE_GREP, "grep nicht vorhanden")
    def test_flags_match_only_exact_folder_names(self):
        cfg = {}
        ex.add_custom(cfg, "Mein Cache")
        ex.add_custom(cfg, "a.b (alt)")
        ex.set_enabled(cfg, "dist", False)
        flags = {f.split("=", 1)[1] for f in ex.exclude_flags(cfg)}
        matches = lambda path: any(ere(rx, path) for rx in flags)
        self.assertTrue(matches("/home/u/Mein Cache"))
        self.assertTrue(matches("/home/u/x/node_modules/"))
        self.assertTrue(matches("/home/u/a.b (alt)"))
        self.assertFalse(matches("/home/u/aXb (alt)"))          # "." ist kein Platzhalter
        self.assertFalse(matches("/home/u/Mein Cache 2"))
        self.assertFalse(matches("/home/u/proj/dist"))          # abgeschaltet -> wird gescannt
        self.assertFalse(matches("/home/u/Documents/distribution"))


class Classify(HomeTestCase):
    def test_existing_paths(self):
        d = self.home / "VMs"; d.mkdir()
        f = self.touch("big.iso")
        self.assertEqual(ex.classify_entry(str(d)).kind, "dir")
        self.assertEqual(ex.classify_entry(str(f)).kind, "file")
        self.assertEqual(ex.classify_entry("~").kind, "dir")

    def test_missing_path_is_allowed_but_flagged(self):
        self.assertEqual(ex.classify_entry("/media/stick/Daten").kind, "missing")
        self.assertEqual(ex.classify_entry("~/gibtsnicht").kind, "missing")

    def test_patterns(self):
        for entry in (r"\.iso$", r"^/home/.*\.vdi$", "Backup", r"foo(bar|baz)"):
            with self.subTest(entry):
                self.assertEqual(ex.classify_entry(entry), ex.EntryInfo("pattern"))

    def test_glob_is_rejected_with_a_helpful_key(self):
        self.assertEqual(ex.classify_entry("*.iso"), ex.EntryInfo("invalid", "exclusions.err_glob"))
        self.assertEqual(ex.classify_entry("?x"), ex.EntryInfo("invalid", "exclusions.err_glob"))

    def test_broken_or_unsupported_patterns(self):
        self.assertEqual(ex.classify_entry("([a-").error, "exclusions.err_pattern")
        self.assertEqual(ex.classify_entry("(?i)abc").error, "exclusions.err_unsupported")
        self.assertEqual(ex.classify_entry("").error, "exclusions.err_empty")
        self.assertEqual(ex.classify_entry(None).error, "exclusions.err_empty")

    def test_an_existing_file_named_like_a_glob_is_still_a_file(self):
        f = self.home / "*.iso"
        f.write_text("x")
        self.assertEqual(ex.classify_entry(str(f)).kind, "file")


class WhitelistTabFlows(HomeTestCase):
    """Abläufe im Whitelist-Tab mit Attrappen."""

    class Item:
        def __init__(self, text):
            self._text, self.tip, self.color, self.role, self.state = text, None, None, None, None

        def text(self): return self._text
        def setToolTip(self, t): self.tip = t
        def setForeground(self, c): self.color = c
        def setFlags(self, f): pass
        def setCheckState(self, s): self.state = s
        def checkState(self): return self.state
        def setData(self, role, value): self.role = value
        def data(self, role): return self.role

    class Listing:
        def __init__(self): self.items = []
        def addItem(self, item): self.items.append(item)
        def count(self): return len(self.items)
        def item(self, i): return self.items[i]
        def clear(self): self.items.clear()
        def currentItem(self): return self.items[0] if self.items else None

    class Edit:
        def __init__(self, text=""): self._t = text
        def text(self): return self._t
        def clear(self): self._t = ""

    def make(self, **kw):
        outer = self
        class Tab:
            _whitelist_append = tw.WhitelistTabMixin._whitelist_append
            _whitelist_add = tw.WhitelistTabMixin._whitelist_add
            _exclusions_load = tw.WhitelistTabMixin._exclusions_load
            _exclusion_toggled = tw.WhitelistTabMixin._exclusion_toggled
            _exclusion_add = tw.WhitelistTabMixin._exclusion_add
            _exclusion_remove = tw.WhitelistTabMixin._exclusion_remove
            def __init__(s):
                s.config = {}; s.terminal = FakeTerminal(); s.whitelist_widget = outer.Listing()
                s.exclude_list = outer.Listing(); s.whitelist_input = outer.Edit(); s.exclude_input = outer.Edit()
                s.saved = 0
            def _whitelist_save(s): s.saved += 1
            def _whitelist_path(s): return outer.home / "wl.txt"
        for name in ("QListWidgetItem",):
            pass
        return Tab()

    def setUp(self):
        super().setUp()
        for target, value in (("QListWidgetItem", self.Item), ("QColor", lambda c: c), ("Qt", mock.MagicMock()),
                              ("tr", lambda k, **kw: f"{k}|{kw}"), ("save_config", mock.Mock())):
            p = mock.patch.object(tw, target, value); p.start(); self.addCleanup(p.stop)

    def test_adding_a_valid_directory(self):
        tab = self.make(); (self.home / "VMs").mkdir()
        tab.whitelist_input = self.Edit(str(self.home / "VMs"))
        tab._whitelist_add()
        self.assertEqual(tab.whitelist_widget.count(), 1)
        self.assertIn("exclusions.kind_dir", tab.whitelist_widget.item(0).tip)
        self.assertEqual((tab.saved, tab.whitelist_input.text()), (1, ""))

    def test_a_wildcard_pattern_is_refused_with_an_explanation(self):
        tab = self.make(); tab.whitelist_input = self.Edit("*.iso")
        tab._whitelist_add()
        self.assertEqual((tab.whitelist_widget.count(), tab.saved), (0, 0))
        self.assertTrue(any("exclusions.err_glob" in l for l in tab.terminal.lines))

    def test_a_missing_path_is_saved_with_a_warning(self):
        tab = self.make(); tab.whitelist_input = self.Edit("/media/stick/Daten")
        tab._whitelist_add()
        self.assertEqual(tab.whitelist_widget.count(), 1)
        self.assertIsNotNone(tab.whitelist_widget.item(0).color)
        self.assertTrue(any("exclusions.warn_missing" in l for l in tab.terminal.lines))

    def test_folder_names_list_reflects_the_config(self):
        tab = self.make()
        tab.config = {"exclude_disabled": ["dist"], "exclude_custom": ["Mein Cache"]}
        tab._exclusions_load()
        names = [tab.exclude_list.item(i).text() for i in range(tab.exclude_list.count())]
        self.assertEqual(names, list(ex.BUILTIN_NAMES) + ["Mein Cache"])
        kinds = {tab.exclude_list.item(i).text(): tab.exclude_list.item(i).data(None) for i in range(len(names))}
        self.assertEqual((kinds["dist"], kinds["Mein Cache"]), ("builtin", "custom"))

    def test_toggling_saves_the_config(self):
        tab = self.make(); tab._exclusions_load()
        item = tab.exclude_list.item(list(ex.BUILTIN_NAMES).index("dist"))
        item.setCheckState(tw.Qt.CheckState.Unchecked)           # MagicMock != Checked -> abgeschaltet
        tab._exclusion_toggled(item)
        self.assertEqual(tab.config["exclude_disabled"], ["dist"])
        tw.save_config.assert_called()

    def test_loading_does_not_trigger_saves(self):
        tab = self.make(); tab._exclusions_loading = True
        tab._exclusion_toggled(self.Item("dist"))
        tw.save_config.assert_not_called()

    def test_adding_and_removing_a_custom_name(self):
        tab = self.make(); tab.exclude_input = self.Edit("Mein Cache")
        tab._exclusion_add()
        self.assertEqual(tab.config["exclude_custom"], ["Mein Cache"])
        self.assertEqual(tab.exclude_list.count(), len(ex.BUILTIN_NAMES) + 1)
        tab.exclude_list.currentItem = lambda: tab.exclude_list.item(tab.exclude_list.count() - 1)
        tab._exclusion_remove()
        self.assertEqual(tab.config["exclude_custom"], [])

    def test_builtin_names_cannot_be_removed(self):
        tab = self.make(); tab._exclusions_load()
        tab._exclusion_remove()                                   # currentItem = erster Eintrag (eingebaut)
        self.assertTrue(any("exclusions.err_builtin" in l for l in tab.terminal.lines))
        self.assertEqual(tab.exclude_list.count(), len(ex.BUILTIN_NAMES))

    def test_invalid_custom_name_shows_the_reason(self):
        tab = self.make(); tab.exclude_input = self.Edit("*.iso")
        tab._exclusion_add()
        self.assertTrue(any("exclusions.err_wildcard" in l for l in tab.terminal.lines))
        self.assertEqual(tab.config.get("exclude_custom"), None)


if __name__ == "__main__":
    unittest.main()
