# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Jedes bedienbare Element der Tabs braucht einen Tooltip (statische Prüfung, ohne Qt)."""
import ast
import unittest

from tests import ROOT

KINDS = {"QPushButton", "QCheckBox", "QComboBox", "QSpinBox", "QDoubleSpinBox",
         "QLineEdit", "QListWidget", "QTextEdit", "QPlainTextEdit"}


class TooltipCoverage(unittest.TestCase):
    def test_every_widget_has_a_tooltip(self):
        problems = []
        files = sorted((ROOT / "virenscan_app" / "ui").glob("tab_*.py")) + [ROOT / "virenscan_app" / "ui" / "onaccess_ui.py"]
        for path in files:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            created, tipped = {}, set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) \
                        and isinstance(node.value.func, ast.Name) and node.value.func.id in KINDS:
                    for target in node.targets:
                        created[ast.unparse(target)] = node.lineno
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and node.func.attr == "setToolTip":
                    tipped.add(ast.unparse(node.func.value))
            problems += [f"{path.name}:{line} {name}" for name, line in created.items() if name not in tipped]
        self.assertEqual(problems, [], "Widgets ohne setToolTip")


if __name__ == "__main__":
    unittest.main()
