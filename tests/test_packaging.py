# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Paketierung: pyproject, Desktop-Datei, Icon, Einstiegspunkt."""
import configparser
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET

from tests import ROOT

try:
    import tomllib
except ImportError:           # Python 3.10
    tomllib = None

PYPROJECT = ROOT / "pyproject.toml"
DESKTOP = ROOT / "data" / "virenscanner.desktop"
ICON = ROOT / "virenscan_app" / "resources" / "virenscanner.svg"


def load_pyproject():
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


class Desktop(unittest.TestCase):
    def setUp(self):
        self.cp = configparser.ConfigParser(interpolation=None, strict=True)
        self.cp.optionxform = str
        self.cp.read(DESKTOP, encoding="utf-8")
        self.entry = self.cp["Desktop Entry"]

    def test_required_keys(self):
        for key in ("Type", "Name", "Exec", "Icon", "Categories"):
            self.assertIn(key, self.entry)
        self.assertEqual(self.entry["Type"], "Application")
        self.assertTrue(self.entry["Categories"].endswith(";"))
        self.assertIn("Security", self.entry["Categories"].split(";"))

    def test_icon_name_matches_the_installed_file(self):
        self.assertEqual(self.entry["Icon"], ICON.stem)

    def test_wm_class_matches_desktop_file_name(self):
        self.assertEqual(self.entry["StartupWMClass"], DESKTOP.stem)

    @unittest.skipIf(tomllib is None, "tomllib erst ab Python 3.11")
    def test_exec_is_the_installed_script(self):
        scripts = load_pyproject()["project"]["gui-scripts"]
        self.assertIn(self.entry["Exec"].split()[0], scripts)


class Icon(unittest.TestCase):
    def test_svg_is_valid_xml(self):
        root = ET.parse(ICON).getroot()
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("viewBox", root.attrib)


@unittest.skipIf(tomllib is None, "tomllib erst ab Python 3.11")
class Pyproject(unittest.TestCase):
    def setUp(self):
        self.cfg = load_pyproject()

    def test_version_is_dynamic_and_valid(self):
        from virenscan_app import __version__
        self.assertIn("version", self.cfg["project"]["dynamic"])
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+")
        self.assertEqual(self.cfg["tool"]["setuptools"]["dynamic"]["version"], {"attr": "virenscan_app.__version__"})

    def test_entry_point_is_importable(self):
        target = self.cfg["project"]["gui-scripts"]["virenscanner"]
        module, _, func = target.partition(":")
        import importlib
        self.assertTrue(callable(getattr(importlib.import_module(module), func)))

    def test_every_python_directory_is_a_listed_package(self):
        listed = set(self.cfg["tool"]["setuptools"]["packages"])
        found = {".".join(p.parent.relative_to(ROOT).parts)
                 for p in (ROOT / "virenscan_app").rglob("*.py")}
        self.assertLessEqual(found, listed, "Verzeichnis mit Python-Dateien fehlt in packages")

    def test_package_data_files_exist(self):
        data = self.cfg["tool"]["setuptools"]["package-data"]
        for package, patterns in data.items():
            for pattern in patterns:
                with self.subTest(package=package, pattern=pattern):
                    folder = ROOT / package.replace(".", "/")
                    self.assertTrue(list(folder.glob(pattern)), f"keine Datei für {package}:{pattern}")

    def test_python_requirement_matches_syntax_in_use(self):
        # Der Code nutzt "X | None" in Signaturen und removesuffix: Python >= 3.10 nötig.
        self.assertRegex(self.cfg["project"]["requires-python"], r">=\s*3\.(10|11|12|13)")


class FileManagerTemplates(unittest.TestCase):
    TEMPLATES = ("dolphin.desktop.in", "nemo.nemo_action.in", "nautilus-script.in")

    def test_templates_exist(self):
        for name in self.TEMPLATES:
            self.assertTrue((ROOT / "virenscan_app/resources/filemanager" / name).is_file(), name)

    @unittest.skipIf(tomllib is None, "tomllib erst ab Python 3.11")
    def test_templates_are_declared_as_package_data(self):
        cfg = load_pyproject()["tool"]["setuptools"]
        self.assertIn("virenscan_app.resources.filemanager", cfg["packages"])
        self.assertEqual(cfg["package-data"]["virenscan_app.resources.filemanager"], ["*"])


class Manifest(unittest.TestCase):
    def test_sdist_contains_desktop_file_and_makefile(self):
        text = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("Makefile", text)
        self.assertIn("data/*", text)
        self.assertTrue((ROOT / "Makefile").exists())


class Makefile(unittest.TestCase):
    def test_recipes_are_tab_indented(self):
        lines = (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
        recipe = [l for l in lines if re.match(r"\s+\S", l)]
        self.assertTrue(recipe)
        self.assertTrue(all(l.startswith("\t") for l in recipe), "Rezeptzeilen müssen mit Tab beginnen")


if __name__ == "__main__":
    unittest.main()


class License(unittest.TestCase):
    SPDX = "GPL-3.0-only"

    def test_every_source_file_has_an_spdx_header(self):
        files = [ROOT / "virenscan.py", *(ROOT / "virenscan_app").rglob("*.py"), *(ROOT / "tests").glob("*.py")]
        missing = [str(f.relative_to(ROOT)) for f in files
                   if f"SPDX-License-Identifier: {self.SPDX}" not in "".join(f.read_text(encoding="utf-8").splitlines(True)[:4])]
        self.assertEqual(missing, [])

    def test_license_file_is_gplv3(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("GNU GENERAL PUBLIC LICENSE", text)
        self.assertIn("Version 3", text)

    @unittest.skipIf(tomllib is None, "tomllib erst ab Python 3.11")
    def test_pyproject_declares_the_same_license(self):
        self.assertEqual(load_pyproject()["project"]["license"], {"text": self.SPDX})

    def test_metainfo(self):
        root = ET.parse(ROOT / "data" / "ch.computer_experte.virenscanner.metainfo.xml").getroot()
        self.assertEqual(root.findtext("project_license"), self.SPDX)
        self.assertEqual(root.findtext("metadata_license"), "CC0-1.0")
        self.assertEqual(root.findtext("launchable"), DESKTOP.name)
        self.assertEqual(root.findtext("provides/binary"), "virenscanner")
        self.assertTrue(root.findtext("id").endswith(".virenscanner"))

    def test_readme_names_the_license(self):
        self.assertIn(self.SPDX, (ROOT / "README.md").read_text(encoding="utf-8"))


PKGBUILD = ROOT / "packaging" / "arch" / "PKGBUILD"


class ArchPackage(unittest.TestCase):
    def setUp(self):
        self.text = PKGBUILD.read_text(encoding="utf-8")

    def field(self, name):
        m = re.search(rf"^{name}=(.+)$", self.text, re.M)
        self.assertIsNotNone(m, name)
        return m.group(1).strip().strip("'\"")

    def test_version_matches_the_program(self):
        from virenscan_app import __version__
        self.assertEqual(self.field("pkgver"), __version__)

    def test_name_and_license(self):
        self.assertEqual(self.field("pkgname"), "virenscanner")
        self.assertIn("GPL-3.0-only", self.text)

    def test_dependencies(self):
        for dep in ("python-pyqt6", "qt6-svg", "clamav"):
            self.assertIn(f"'{dep}'", self.text)

    def test_checksum_is_skip_or_sha256(self):
        self.assertRegex(self.text, r"sha256sums=\('(SKIP|[0-9a-f]{64})'\)")

    def test_installs_data_files_through_the_makefile(self):
        self.assertIn("make install-data", self.text)
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        for needle in ("virenscanner.desktop", "virenscanner.svg", "ch.computer_experte.virenscanner.metainfo.xml",
                       "virenscanner-scan.desktop", "virenscanner.nemo_action"):
            with self.subTest(needle):
                self.assertIn(needle, makefile)

    def test_gui_tests_are_not_run_during_the_package_build(self):
        self.assertIn("VIRENSCAN_TEST_STUBS=1", self.text)

    @unittest.skipUnless(shutil.which("bash"), "bash nicht vorhanden")
    def test_bash_syntax(self):
        self.assertEqual(subprocess.run(["bash", "-n", str(PKGBUILD)]).returncode, 0)
