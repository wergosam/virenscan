# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Rechtsklick-Menü der Dateimanager: Vorlagen, Installation, Entfernen, echtes Skript-Verhalten."""
import configparser
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, stub_commands
from virenscan_app import integration as ig

LABEL_DE, LABEL_EN = ig.LABELS
TARGETS = {t.key: t for t in ig.TARGETS}
EXEC = ["/usr/bin/python3", "/home/u/My Tools/virenscan.py"]


class IsolatedXdg(HomeTestCase):
    def setUp(self):
        super().setUp()
        for env, sub in (("XDG_DATA_HOME", ".local/share"), ("XDG_CONFIG_HOME", ".config")):
            patcher = mock.patch.dict(os.environ, {env: str(self.home / sub)})
            patcher.start()
            self.addCleanup(patcher.stop)


class Templates(unittest.TestCase):
    def test_all_templates_exist_and_use_the_placeholder(self):
        for t in ig.TARGETS:
            with self.subTest(t.key):
                text = (ig.TEMPLATE_DIR / t.template).read_text(encoding="utf-8")
                self.assertIn("@EXEC@", text)

    def test_placeholder_is_replaced_everywhere(self):
        for t in ig.TARGETS:
            with self.subTest(t.key):
                self.assertNotIn("@EXEC@", ig.render(t, EXEC))

    def test_dolphin_service_menu_is_well_formed(self):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        cp.read_string(ig.render(TARGETS["dolphin"], ["virenscanner"]))
        entry = cp["Desktop Entry"]
        self.assertEqual(entry["Type"], "Service")
        self.assertIn("inode/directory", entry["MimeType"])
        action = entry["Actions"].strip(";")
        section = cp[f"Desktop Action {action}"]
        self.assertEqual(section["Exec"], "virenscanner --scan %F")
        self.assertEqual(section["Icon"], "virenscanner")
        self.assertIn("Name[en]", section)

    def test_dolphin_exec_quotes_paths_with_spaces(self):
        text = ig.render(TARGETS["dolphin"], EXEC)
        self.assertIn('Exec=/usr/bin/python3 "/home/u/My Tools/virenscan.py" --scan %F', text)

    def test_nemo_action_is_well_formed(self):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        cp.read_string(ig.render(TARGETS["nemo"], EXEC))
        action = cp["Nemo Action"]
        self.assertEqual(action["Selection"], "any")
        self.assertEqual(action["Quote"], "double")
        self.assertTrue(action["Exec"].endswith("--scan %F"))
        self.assertIn('"/home/u/My Tools/virenscan.py"', action["Exec"])

    def test_scripts_are_valid_shell(self):
        for key in ("nautilus", "caja"):
            with self.subTest(key):
                script = ig.render(TARGETS[key], EXEC)
                self.assertTrue(script.startswith("#!/bin/sh"))
                self.assertEqual(subprocess.run(["sh", "-n", "-c", script]).returncode, 0)


class DefaultExec(unittest.TestCase):
    def test_installed_command_is_preferred(self):
        with mock.patch.object(ig.shutil, "which", lambda n: "/usr/bin/virenscanner"):
            self.assertEqual(ig.default_exec_argv("/x/y.py"), ["/usr/bin/virenscanner"])

    def test_falls_back_to_the_launcher_script(self):
        with mock.patch.object(ig.shutil, "which", lambda n: None):
            self.assertEqual(ig.default_exec_argv(__file__), [sys.executable, str(Path(__file__).resolve())])

    def test_last_resort(self):
        with mock.patch.object(ig.shutil, "which", lambda n: None):
            self.assertEqual(ig.default_exec_argv("/gibt/es/nicht.py"), ["virenscanner"])


class InstallRemove(IsolatedXdg):
    def installed(self, *names):
        return mock.patch.object(ig.shutil, "which", lambda n: f"/usr/bin/{n}" if n in names else None)

    def test_only_detected_file_managers_get_an_entry(self):
        with self.installed("dolphin", "nautilus"):
            done = ig.install(["virenscanner"], LABEL_DE)
        self.assertEqual([t.key for t, _ in done], ["dolphin", "nautilus"])
        self.assertTrue((self.home / ".local/share/kio/servicemenus/virenscanner-scan.desktop").is_file())
        self.assertTrue((self.home / ".local/share/nautilus/scripts" / LABEL_DE).is_file())
        self.assertFalse((self.home / ".local/share/nemo").exists())
        self.assertFalse((self.home / ".config/caja").exists())

    def test_no_file_manager_means_nothing_is_written(self):
        with self.installed():
            self.assertEqual(ig.install(["virenscanner"], LABEL_DE), [])
        self.assertEqual(list(self.home.iterdir()), [])

    def test_permissions(self):
        with self.installed("dolphin", "nemo", "nautilus", "caja"):
            done = dict((t.key, p) for t, p in ig.install(["virenscanner"], LABEL_DE))
        mode = lambda p: p.stat().st_mode & 0o777
        self.assertEqual(mode(done["dolphin"]), 0o755)       # KDE zeigt nicht ausführbare Service-Menüs nicht an
        self.assertEqual(mode(done["nautilus"]), 0o755)
        self.assertEqual(mode(done["caja"]), 0o755)
        self.assertEqual(mode(done["nemo"]), 0o644)

    def test_install_twice_is_idempotent(self):
        with self.installed("nemo"):
            ig.install(["virenscanner"], LABEL_DE)
            ig.install(["virenscanner"], LABEL_DE)
        self.assertEqual(len(list((self.home / ".local/share/nemo/actions").iterdir())), 1)

    def test_changing_the_language_replaces_the_script_instead_of_duplicating_it(self):
        with self.installed("nautilus"):
            ig.install(["virenscanner"], LABEL_DE)
            ig.install(["virenscanner"], LABEL_EN)
        scripts = sorted(p.name for p in (self.home / ".local/share/nautilus/scripts").iterdir())
        self.assertEqual(scripts, [LABEL_EN])

    def test_remove_deletes_only_our_files_even_without_the_file_manager(self):
        with self.installed("dolphin", "nemo", "nautilus", "caja"):
            ig.install(["virenscanner"], LABEL_DE)
        other = self.home / ".local/share/nautilus/scripts/Mein eigenes Skript"
        other.write_text("#!/bin/sh\n")
        removed = ig.remove()
        self.assertEqual(len(removed), 4)
        self.assertTrue(other.exists())
        self.assertEqual(ig.remove(), [])

    def test_remove_finds_scripts_of_both_languages(self):
        with self.installed("nautilus"):
            ig.install(["virenscanner"], LABEL_EN)
        self.assertEqual(len(ig.remove()), 1)


class NautilusScriptBehaviour(IsolatedXdg):
    """Das erzeugte Skript wirklich ausführen und prüfen, was beim Scanner ankommt."""

    def setUp(self):
        super().setUp()
        self.bin, self.log = stub_commands(("virenscanner",))
        with mock.patch.object(ig.shutil, "which", lambda n: "/usr/bin/nautilus" if n == "nautilus" else None):
            [(_, self.script)] = ig.install([str(self.bin / "virenscanner")], LABEL_DE)

    def run_script(self, env_name, value):
        env = {k: v for k, v in os.environ.items() if k not in ("NAUTILUS_SCRIPT_SELECTED_FILE_PATHS", "CAJA_SCRIPT_SELECTED_FILE_PATHS")}
        if value is not None:
            env[env_name] = value
        return subprocess.run([str(self.script)], env=env, capture_output=True, text=True)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_paths_with_spaces_arrive_as_separate_arguments(self):
        # Das Log schreibt "$@" zusammen; deshalb zählen wir über ein Zeilenformat nach
        (self.bin / "virenscanner").write_text('#!/bin/sh\nfor a in "$@"; do printf "<%s>\\n" "$a"; done >> ' + str(self.log) + "\n")
        r = self.run_script("NAUTILUS_SCRIPT_SELECTED_FILE_PATHS", "/home/u/My Docs/a b.txt\n/tmp/-x\n/tmp/$HOME `id`\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), ["<--scan>", "<-->", "<" + "/home/u/My Docs/a b.txt>", "</tmp/-x>", "</tmp/$HOME `id`>"])

    def test_caja_variable_is_used_too(self):
        (self.bin / "virenscanner").write_text('#!/bin/sh\nfor a in "$@"; do printf "<%s>\\n" "$a"; done >> ' + str(self.log) + "\n")
        self.run_script("CAJA_SCRIPT_SELECTED_FILE_PATHS", "/srv/data\n")
        self.assertEqual(self.calls(), ["<--scan>", "<-->", "</srv/data>"])

    def test_nothing_selected_does_nothing(self):
        r = self.run_script("NAUTILUS_SCRIPT_SELECTED_FILE_PATHS", None)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
