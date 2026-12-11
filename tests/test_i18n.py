# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Übersetzungen: Deutsch und Englisch müssen deckungsgleich und vollständig sein."""
import json
import re
import string
import unittest

from tests import ROOT

APP = ROOT / "virenscan_app"
DE = json.loads((APP / "lang" / "de.json").read_text(encoding="utf-8"))
EN = json.loads((APP / "lang" / "en.json").read_text(encoding="utf-8"))


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


class Languages(unittest.TestCase):
    def test_same_keys(self):
        self.assertEqual(sorted(set(DE) - set(EN)), [], "nur in de.json")
        self.assertEqual(sorted(set(EN) - set(DE)), [], "nur in en.json")

    def test_same_placeholders(self):
        for key in sorted(set(DE) & set(EN)):
            with self.subTest(key):
                self.assertEqual(fields(DE[key]), fields(EN[key]))

    def test_no_literal_backslash_n(self):
        for lang, table in (("de", DE), ("en", EN)):
            bad = [k for k, v in table.items() if "\\n" in v]
            self.assertEqual(bad, [], f"{lang}: Umbruch als Text statt echtem Zeilenumbruch")

    def test_no_empty_texts(self):
        for lang, table in (("de", DE), ("en", EN)):
            self.assertEqual([k for k, v in table.items() if not v.strip()], [], lang)


class Usage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.used = set()
        for path in APP.rglob("*.py"):
            src = path.read_text(encoding="utf-8")
            cls.used |= set(re.findall(r'tr\("([\w.]+)"', src))
            cls.used |= set(re.findall(r'"(diag\.hint_\w+)"', src))
        # Tab-Tooltips werden per f-String gebildet: tip.tab_<name>
        cls.used |= {f"tip.tab_{n}" for n in ("update", "cache", "scan", "infected", "history",
                                              "schedule", "whitelist", "settings", "help", "about")}

    def test_every_used_key_exists(self):
        self.assertEqual(sorted(k for k in self.used if k not in DE), [])

    def test_no_stale_header_or_infobox_keys(self):
        stale = [k for k in DE if k.startswith("infobox.") or k == "header.version"]
        self.assertEqual(stale, [])

    def test_window_title_has_no_version(self):
        self.assertEqual(DE["app.window_title"], "Virenscanner")
        self.assertNotRegex(EN["app.window_title"], r"\d")


if __name__ == "__main__":
    unittest.main()
