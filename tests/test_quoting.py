# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Scan-Ausschlüsse (Regex), Whitelist, systemd-/Desktop-Quoting, Unit-Namen."""
import shlex
import tempfile
import unittest
from pathlib import Path

from tests import ere, HAVE_GREP
from virenscan_app import system_utils as u


@unittest.skipUnless(HAVE_GREP, "grep nicht vorhanden")
class StaticExcludes(unittest.TestCase):
    CASES = [
        ("env", "/home/u/env", True), ("env", "/home/u/proj/env/", True),
        ("env", "/home/u/environment", False), ("env", "/home/u/Documents/dev-env-notes", False),
        ("dist", "/home/u/proj/dist", True), ("dist", "/home/u/Documents/distribution", False),
        ("build", "/home/u/rebuild", False), ("build", "/home/u/x/build", True),
        (".git", "/home/u/p/.git", True), (".git", "/home/u/p/.github", False), (".git", "/home/u/p/XgitY", False),
        (".env", "/home/u/.env", True), (".env", "/home/u/Xenv", False),
        (".local/share/Trash", "/home/u/.local/share/Trash", True),
        (".local/share/Trash", "/home/u/.local/share/Trash/files", False),
        ("Trash", "/home/u/Trash", True), ("Trash", "/home/u/NoTrash", False),
    ]

    def test_names_only_match_directories_with_exactly_that_name(self):
        for name, path, expected in self.CASES:
            with self.subTest(name=name, path=path):
                self.assertEqual(ere(u._exclude_dir_name_regex(name), path), expected)

    def test_all_flags_are_exclude_dir(self):
        self.assertTrue(all(f.startswith("--exclude-dir=") for f in u._static_exclude_flags()))


@unittest.skipUnless(HAVE_GREP, "grep nicht vorhanden")
class WhitelistFlags(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.d = t / "My.Docs (old)"; (self.d / "sub").mkdir(parents=True)
        self.sib = t / "My.Docs (old)2"; self.sib.mkdir()
        self.other = t / "MyXDocs (old)"; self.other.mkdir()
        self.f = t / "a+b.iso"; self.f.write_text("x")
        self.g = t / "aXb.iso"; self.g.write_text("x")
        self.flags = u._whitelist_exclude_flags([str(self.d), str(self.f), "  ", r"\.tmp$", str(t / "gibtsnicht")])
        self.dir_rx = self.flags[0].split("=", 1)[1]
        self.file_rx = self.flags[1].split("=", 1)[1]

    def test_directory_matches_itself_and_children_only(self):
        self.assertTrue(ere(self.dir_rx, str(self.d)))
        self.assertTrue(ere(self.dir_rx, str(self.d / "sub")))
        self.assertFalse(ere(self.dir_rx, str(self.sib)))       # Geschwister "…2"
        self.assertFalse(ere(self.dir_rx, str(self.other)))     # "." ist kein Wildcard

    def test_file_is_matched_exactly(self):
        self.assertTrue(ere(self.file_rx, str(self.f)))
        self.assertFalse(ere(self.file_rx, str(self.g)))
        self.assertTrue(self.flags[1].startswith("--exclude="))

    def test_blank_lines_are_ignored_and_unknown_entries_pass_through_as_regex(self):
        self.assertEqual(self.flags[2], r"--exclude=\.tmp$")
        self.assertTrue(self.flags[3].startswith("--exclude="))
        self.assertEqual(len(self.flags), 4)


class SystemdQuoting(unittest.TestCase):
    @staticmethod
    def parse(line):   # vereinfachter ExecStart-Parser: Quotes/Backslashes, %% und $$
        return [a.replace("%%", "%").replace("$$", "$") for a in shlex.split(line)]

    def test_roundtrip_with_spaces_quotes_dollar_percent(self):
        args = ["/usr/bin/clamscan", "-r", "--move=/home/u/My Quarantine",
                "--log=/home/u/.local/share/x y.log", '/home/u/Do"cs $HOME 50%']
        line = " ".join(u._systemd_quote(a) for a in args)
        self.assertEqual(self.parse(line), args)

    def test_description_percent(self):
        self.assertEqual(u._systemd_text("100%"), "100%%")

    def test_unit_names(self):
        self.assertEqual(u._unit_name_for_target("/home/u/Docs"), "virenscan-home_u_Docs")
        n1 = u._unit_name_for_target("/home/u/My Docs")
        n2 = u._unit_name_for_target("/home/u/My_Docs")
        self.assertTrue(n1.replace("-", "").replace("_", "").replace(".", "").isalnum(), n1)
        self.assertNotEqual(n1, n2)
        long1 = u._unit_name_for_target("/home/u/" + "a" * 60 + "1")
        long2 = u._unit_name_for_target("/home/u/" + "a" * 60 + "2")
        self.assertNotEqual(long1, long2)


class DesktopExecQuoting(unittest.TestCase):
    @staticmethod
    def parse(value):   # Desktop Entry Spec: erst String-Escapes, dann Quoting
        value = value.replace("\\\\", "\x00").replace("\x00", "\\")
        out, cur, inq, i, has = [], "", False, 0, False
        while i < len(value):
            c = value[i]
            if inq:
                if c == "\\" and i + 1 < len(value) and value[i + 1] in '"`$\\':
                    cur += value[i + 1]; i += 1
                elif c == '"':
                    inq = False
                else:
                    cur += c
            else:
                if c == '"':
                    inq = True; has = True
                elif c == " ":
                    if cur or has:
                        out.append(cur); cur, has = "", False
                else:
                    cur += c
            i += 1
        if cur or has:
            out.append(cur)
        return [a.replace("%%", "%") for a in out]

    def test_roundtrip(self):
        for args in (["/usr/bin/python3", "/home/u/virenscan.py"],
                     ["/usr/bin/python3", "/home/u/My Tools/virenscan.py"],
                     ["/opt/py thon/bin/python3", '/home/u/a"b $c `d` \\e/%f/v.py']):
            with self.subTest(args=args):
                line = " ".join(u._desktop_exec_quote(a) for a in args)
                self.assertEqual(self.parse(line), args, line)

    def test_simple_path_stays_unquoted(self):
        self.assertEqual(u._desktop_exec_quote("/usr/bin/python3"), "/usr/bin/python3")


if __name__ == "__main__":
    unittest.main()
