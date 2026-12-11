# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Hell/Dunkel-Theme: Vollständigkeit, Lesbarkeit (Kontrast), Umschalten, keine festen Farben im Code."""
import ast
import re
import unittest
from unittest import mock

from tests import ROOT, HAVE_QT
from virenscan_app import theme as th

APP = ROOT / "virenscan_app"
HEX = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


def luminance(color: str) -> float:
    h = color.lstrip("#")[:6]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Palettes(unittest.TestCase):
    def test_both_themes_define_the_same_tokens(self):
        self.assertEqual(set(th.LIGHT), set(th.DARK))

    def test_all_values_are_valid_colors(self):
        for name, palette in th.THEMES.items():
            for key, value in palette.items():
                with self.subTest(theme=name, token=key):
                    self.assertRegex(value, HEX)

    def test_dark_is_really_dark_and_light_really_light(self):
        self.assertLess(luminance(th.DARK["BG"]), 0.05)
        self.assertGreater(luminance(th.LIGHT["BG"]), 0.8)
        self.assertGreater(luminance(th.DARK["TEXT"]), 0.6)
        self.assertLess(luminance(th.LIGHT["TEXT"]), 0.05)


# (Vordergrund, Hintergrund, Mindestkontrast) – 4.5 = WCAG AA für normalen Text
READABLE = [
    ("TEXT", "BG", 4.5), ("TEXT", "BG2", 4.5), ("TEXT", "BG3", 4.5), ("TEXT2", "BG", 4.5),
    ("TEXT3", "BG", 4.5), ("TEXT3", "BG3", 4.5), ("MUTED", "BG", 4.5), ("MUTED", "BG2", 4.5),
    ("ACCENT_FG", "BG", 4.5), ("ACCENT_FG", "BG2", 4.5), ("ACCENT_TEXT", "ACCENT", 4.5),
    ("ACCENT_TEXT", "ACCENT_HOVER", 4.5), ("DANGER", "BG", 4.5), ("WARN", "BG", 4.5), ("OK", "BG", 4.5),
    ("OK_TEXT", "TERMINAL_BG", 4.5), ("TERMINAL_FG", "TERMINAL_BG", 4.5),
    ("TERMINAL_NEUTRAL", "TERMINAL_BG", 4.5), ("DANGER", "TERMINAL_BG", 4.5), ("WARN", "TERMINAL_BG", 4.5),
    ("LOG_OK", "LOG_BG", 4.5), ("LOG_LINE_OK", "LOG_BG", 4.5),
    ("AMBER", "BG", 4.5), ("AMBER_TEXT", "AMBER_BG", 4.5), ("ACCENT_TEXT", "AMBER_BTN", 4.5),
    ("ACCENT_TEXT", "OK_BTN", 4.5), ("SKIP_TEXT", "SKIP_BG", 4.5),
    ("SUM_OK", "BG", 4.5), ("SUM_WARN", "BG", 4.5), ("SUM_ERR", "BG", 4.5),
    ("PILL_HEAD_FG", "PILL_BG", 4.5), ("PILL_OK_FG", "PILL_OK_BG", 4.5),
    ("PILL_ERR_FG", "PILL_ERR_BG", 4.5), ("PILL_WARN_FG", "PILL_WARN_BG", 4.5),
    ("ICON", "BG", 4.5), ("ICON_HOVER", "BG", 4.5),
    ("TEXT4", "BG", 2.5),                    # Platzhalter/Deaktiviertes: bewusst blass
]


class Readability(unittest.TestCase):
    def test_contrast(self):
        for name, palette in th.THEMES.items():
            for fg, bg, minimum in READABLE:
                with self.subTest(theme=name, pair=f"{fg} auf {bg}"):
                    ratio = contrast(palette[fg], palette[bg])
                    self.assertGreaterEqual(ratio, minimum, f"{palette[fg]} auf {palette[bg]} = {ratio:.2f}")

    def test_the_contrast_check_itself_works(self):
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21.0, places=1)
        self.assertAlmostEqual(contrast("#777777", "#777777"), 1.0, places=2)


class Applying(unittest.TestCase):
    def tearDown(self):
        th.apply_theme("light")

    def test_apply_switches_all_module_values(self):
        th.apply_theme("dark")
        self.assertEqual((th.CURRENT, th.BG, th.TEXT, th.ACCENT), ("dark", th.DARK["BG"], th.DARK["TEXT"], th.DARK["ACCENT"]))
        th.apply_theme("light")
        self.assertEqual((th.CURRENT, th.BG, th.TEXT), ("light", th.LIGHT["BG"], th.LIGHT["TEXT"]))

    def test_unknown_name_falls_back_to_light(self):
        self.assertEqual(th.apply_theme("neon"), "light")
        self.assertEqual(th.BG, th.LIGHT["BG"])

    def test_stylesheet_is_rebuilt_for_each_theme_without_leftovers(self):
        for name, palette in th.THEMES.items():
            with self.subTest(name):
                th.apply_theme(name)
                css = th.STYLESHEET
                self.assertIn(palette["BG"], css)
                self.assertIn(palette["TEXT"], css)
                self.assertNotRegex(css, r"\{[A-Z_0-9]+\}", "unersetzter Platzhalter")
                self.assertEqual(css.count("{"), css.count("}"), "Klammern unausgeglichen")
        th.apply_theme("dark")
        self.assertNotIn(th.LIGHT["BG"], th.STYLESHEET)

    def test_resolve_theme(self):
        r = th.resolve_theme
        self.assertEqual((r("light", True), r("dark", False)), ("light", "dark"))
        self.assertEqual((r("auto", True), r("auto", False)), ("dark", "light"))
        for junk in ("", "blau", None, 3):
            self.assertEqual(r(junk, False), "light")
            self.assertEqual(r(junk, True), "dark")

    def test_apply_to_app_uses_the_desktop_for_auto(self):
        for dark, expected in ((True, "dark"), (False, "light")):
            with self.subTest(dark=dark):
                app = mock.Mock()
                with mock.patch.object(th, "system_is_dark", lambda a, d=dark: d), \
                        mock.patch.object(th, "make_palette", lambda name: f"palette-{name}"):
                    self.assertEqual(th.apply_to_app(app, "auto"), expected)
                app.setStyleSheet.assert_called_once_with(th.STYLESHEET)
                app.setPalette.assert_called_once_with(f"palette-{expected}")

    def test_explicit_choice_ignores_the_desktop(self):
        app = mock.Mock()
        with mock.patch.object(th, "system_is_dark", lambda a: True), mock.patch.object(th, "make_palette", lambda n: n):
            self.assertEqual(th.apply_to_app(app, "light"), "light")

    def test_system_is_dark_falls_back_to_the_window_color(self):
        app = mock.Mock()
        app.styleHints.side_effect = RuntimeError("alte Qt-Version")
        app.palette.return_value.window.return_value.color.return_value.lightness.return_value = 30
        self.assertTrue(th.system_is_dark(app))
        app.palette.return_value.window.return_value.color.return_value.lightness.return_value = 220
        self.assertFalse(th.system_is_dark(app))
        app.palette.side_effect = RuntimeError
        self.assertFalse(th.system_is_dark(app))


class NoHardcodedColors(unittest.TestCase):
    """Das dunkle Theme ist nur vollständig, wenn jede Farbe aus theme.py kommt."""

    FILES = [p for p in APP.rglob("*.py") if p.name != "theme.py"]

    def test_no_color_literals_outside_theme(self):
        found = []
        for path in self.FILES:
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for m in re.finditer(r"#[0-9a-fA-F]{3,8}\b", line):
                    if m.group(0) != "#acce":                 # Teil von "#accent" (Objektname)
                        found.append(f"{path.relative_to(ROOT)}:{n}: {m.group(0)}")
        self.assertEqual(found, [])

    def test_tokens_are_read_at_runtime_not_copied_at_import(self):
        frozen = []
        for path in self.FILES:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == "theme" \
                        and any(a.name.isupper() for a in node.names):
                    frozen.append(f"{path.relative_to(ROOT)}: {[a.name for a in node.names]}")
        self.assertEqual(frozen, [])

    def test_every_token_used_in_code_exists(self):
        public = set(th.LIGHT) | {"FONT", "STYLESHEET", "CURRENT", "THEMES", "PREFERENCES", "LIGHT", "DARK",
                                  "apply_theme", "apply_to_app", "resolve_theme", "system_is_dark",
                                  "make_palette", "build_stylesheet"}
        missing = []
        for path in self.FILES:
            for name in re.findall(r"\bth\.([A-Za-z_][A-Za-z_0-9]*)", path.read_text(encoding="utf-8")):
                if name not in public:
                    missing.append(f"{path.relative_to(ROOT)}: th.{name}")
        self.assertEqual(missing, [])

    def test_every_style_template_token_exists(self):
        used = set(re.findall(r"\{([A-Z][A-Z_0-9]*)\}", th._STYLE_TEMPLATE))
        self.assertLessEqual(used - {"FONT"}, set(th.LIGHT))


@unittest.skipUnless(HAVE_QT, "PyQt6 nicht installiert")
class PaletteWithQt(unittest.TestCase):
    def test_palette_matches_the_theme(self):
        from PyQt6.QtGui import QPalette
        for name in ("light", "dark"):
            pal = th.make_palette(name)
            self.assertEqual(pal.color(QPalette.ColorRole.Window).name().lower(), th.THEMES[name]["BG"])
            self.assertEqual(pal.color(QPalette.ColorRole.WindowText).name().lower(), th.THEMES[name]["TEXT"])


if __name__ == "__main__":
    unittest.main()
