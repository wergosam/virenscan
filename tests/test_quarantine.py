# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Quarantäne: Ausgabe-Parser, Metadaten, Rechte, Wiederherstellen, Löschen, Umzug, Tab-Abläufe."""
import hashlib
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from tests import HomeTestCase, FakeTerminal, mode
from virenscan_app import config, quarantine as q
from virenscan_app.ui import tab_infected as ti


class OutputParser(unittest.TestCase):
    def test_found(self):
        self.assertEqual(q.parse_found("/h/u/a.exe: Win.Test.EICAR_HDB-1 FOUND"), ("/h/u/a.exe", "Win.Test.EICAR_HDB-1"))
        self.assertEqual(q.parse_found("/h/u/x: y/a.exe: Eicar-Signature FOUND"), ("/h/u/x: y/a.exe", "Eicar-Signature"))

    def test_not_found(self):
        self.assertIsNone(q.parse_found("/h/u/a.exe: OK"))
        self.assertIsNone(q.parse_found("noise"))

    def test_moved(self):
        self.assertEqual(q.parse_moved("/h/u/a.exe: moved to '/q/a.exe'"), ("/h/u/a.exe", "/q/a.exe"))
        self.assertEqual(q.parse_moved("/h/My Docs/a.exe: moved to '/q/a'b.exe'"), ("/h/My Docs/a.exe", "/q/a'b.exe"))
        self.assertIsNone(q.parse_moved("/h/u/a.exe: Eicar FOUND"))


class Defaults(unittest.TestCase):
    def test_default_dir_is_outside_downloads(self):
        default = config.CONFIG_DEFAULTS["infected_dir"]
        self.assertTrue(default.endswith("/.local/share/virenscan/quarantine"), default)
        self.assertNotIn("Downloads", default)


class StoreTestCase(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.qd = self.home / "qdir"
        q.ensure_dir(self.qd)
        self.store = q.QuarantineStore(self.qd)

    def quarantine(self, name, original, content=b"MZ-evil", sig="Win.Test.EICAR", file_mode=0o755):
        """Simuliert clamscan --move: Datei erscheint in der Quarantäne, dann wird sie erfasst."""
        src = Path(original)
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(content)
        os.chmod(src, file_mode)
        dest = self.qd / name
        os.replace(src, dest)
        self.store.record(str(src), sig, dest)
        return dest


class Recording(StoreTestCase):
    def test_directory_and_file_permissions(self):
        dest = self.quarantine("virus.exe", self.home / "Downloads/virus.exe")
        self.assertEqual(mode(self.qd), 0o700)
        self.assertEqual(mode(dest), 0o400)
        self.assertFalse(mode(dest) & 0o111)
        self.assertEqual(mode(self.qd / q.INDEX_NAME), 0o600)

    def test_metadata(self):
        self.quarantine("virus.exe", self.home / "Downloads/virus.exe")
        e = json.loads((self.qd / q.INDEX_NAME).read_text())["entries"]["virus.exe"]
        self.assertEqual(e["original"], str(self.home / "Downloads/virus.exe"))
        self.assertEqual(e["signature"], "Win.Test.EICAR")
        self.assertEqual(e["mode"], 0o755)
        self.assertEqual(e["size"], 7)
        self.assertEqual(e["sha256"], hashlib.sha256(b"MZ-evil").hexdigest())

    def test_listing_hides_index_and_flags_legacy_files(self):
        self.quarantine("virus.exe", self.home / "Downloads/virus.exe")
        (self.qd / "legacy.bin").write_bytes(b"old")
        entries = {e["name"]: e for e in self.store.list_entries()}
        self.assertEqual(sorted(entries), ["legacy.bin", "virus.exe"])
        self.assertFalse(entries["legacy.bin"]["known"])
        self.assertIsNone(entries["legacy.bin"]["original"])
        self.assertTrue(entries["virus.exe"]["known"])

    def test_orphaned_entries_are_cleaned_up(self):
        entries = self.store._load()
        entries["weg.bin"] = {"original": "/x"}
        self.store._save(entries)
        self.store.list_entries()
        self.assertNotIn("weg.bin", self.store._load())

    def test_record_rejects_files_outside_or_missing(self):
        self.assertIsNone(self.store.record("/a", "s", self.home / "anderswo.txt"))
        self.assertIsNone(self.store.record("/a", "s", self.qd / "nix"))

    def test_big_files_are_not_hashed(self):
        with mock.patch.object(q, "HASH_LIMIT", 3):
            (self.qd / "big.bin").write_bytes(b"123456")
            self.store.record("/o/big.bin", "S", self.qd / "big.bin")
        self.assertIsNone(self.store._load()["big.bin"]["sha256"])

    def test_corrupt_index_does_not_crash(self):
        bad = self.home / "qbad"
        q.ensure_dir(bad)
        (bad / q.INDEX_NAME).write_text("{kaputt")
        (bad / "f.bin").write_bytes(b"x")
        self.assertEqual([e["name"] for e in q.QuarantineStore(bad).list_entries()], ["f.bin"])


class Restoring(StoreTestCase):
    def test_restore_to_original_location(self):
        orig = self.home / "Downloads/virus.exe"
        dest = self.quarantine("virus.exe", orig)
        shutil.rmtree(orig.parent)                      # Ursprungsordner existiert nicht mehr
        back = self.store.restore("virus.exe")
        self.assertEqual(back, orig)
        self.assertEqual(orig.read_bytes(), b"MZ-evil")
        self.assertEqual(mode(orig), 0o755)             # ursprüngliche Rechte
        self.assertFalse(dest.exists())
        self.assertNotIn("virus.exe", self.store._load())

    def test_restore_never_overwrites(self):
        orig = self.home / "o/b.txt"
        self.quarantine("b.txt", orig, b"b")
        orig.write_text("vorhanden")
        with self.assertRaises(FileExistsError):
            self.store.restore("b.txt")
        self.assertEqual(orig.read_text(), "vorhanden")
        self.assertTrue((self.qd / "b.txt").exists())

    def test_restore_to_chosen_folder(self):
        self.quarantine("b.txt", self.home / "o/b.txt", b"b")
        target = self.home / "ziel"
        target.mkdir()
        self.assertEqual(self.store.restore("b.txt", target), target / "b.txt")
        self.assertEqual((target / "b.txt").read_text(), "b")

    def test_unknown_origin_needs_a_target(self):
        (self.qd / "legacy.bin").write_bytes(b"old")
        with self.assertRaises(LookupError):
            self.store.restore("legacy.bin")
        target = self.home / "ziel"
        target.mkdir()
        self.assertEqual(self.store.restore("legacy.bin", target), target / "legacy.bin")

    def test_path_tricks_are_rejected(self):
        (self.home / "escape.txt").write_text("e")
        for evil in ("../escape.txt", "/etc/passwd", "sub/../../x"):
            with self.subTest(evil), self.assertRaises((ValueError, FileNotFoundError)):
                self.store.restore(evil)
        with self.assertRaises(ValueError):
            self.store.delete("../escape.txt")
        self.assertTrue((self.home / "escape.txt").exists())


class Deleting(StoreTestCase):
    def test_delete_and_delete_all(self):
        for n in ("d1", "d2", "d3"):
            self.quarantine(n, self.home / "o" / n, n.encode())
        self.store.delete("d1")
        self.assertFalse((self.qd / "d1").exists())
        self.assertNotIn("d1", self.store._load())
        self.assertEqual(self.store.delete_all(), 2)
        self.assertEqual(self.store.list_entries(), [])
        self.assertEqual(self.store._load(), {})


class Migration(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.legacy = q.legacy_quarantine_dir()
        (self.legacy / "sub").mkdir(parents=True)
        (self.legacy / "a.exe").write_text("A")
        (self.legacy / "sub" / "b.exe").write_text("B")
        os.chmod(self.legacy / "a.exe", 0o755)

    def test_legacy_default_is_moved(self):
        cfg = {"infected_dir": str(self.legacy)}
        msg = q.migrate_default_quarantine(cfg)
        new = q.default_quarantine_dir()
        self.assertEqual(cfg["infected_dir"], str(new))
        self.assertEqual(msg, str(new))
        self.assertEqual((new / "a.exe").read_text(), "A")
        self.assertEqual((new / "sub" / "b.exe").read_text(), "B")
        self.assertEqual(mode(new / "a.exe"), 0o400)
        self.assertEqual(mode(new), 0o700)
        self.assertFalse(self.legacy.exists())

    def test_custom_folder_is_left_alone(self):
        cfg = {"infected_dir": "/irgendwo/eigen"}
        self.assertIsNone(q.migrate_default_quarantine(cfg))
        self.assertEqual(cfg["infected_dir"], "/irgendwo/eigen")

    def test_failure_rolls_back(self):
        real_move, calls = shutil.move, {"n": 0}

        def flaky(a, b):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("Platte voll")
            return real_move(a, b)

        new = self.home / "neu2"
        cfg = {"infected_dir": str(self.legacy)}
        with mock.patch.object(q, "default_quarantine_dir", lambda: new), mock.patch.object(q.shutil, "move", flaky):
            self.assertIsNone(q.migrate_default_quarantine(cfg))
        self.assertEqual(cfg["infected_dir"], str(self.legacy))
        self.assertTrue((self.legacy / "a.exe").exists() and (self.legacy / "sub" / "b.exe").exists())
        self.assertFalse((new / "a.exe").exists())

    def test_name_collisions_do_not_overwrite(self):
        new = q.default_quarantine_dir()
        new.mkdir(parents=True)
        (new / "a.exe").write_text("schon da")
        q.migrate_default_quarantine({"infected_dir": str(self.legacy)})
        self.assertEqual((new / "a.exe").read_text(), "schon da")
        self.assertEqual((new / "a.migriert.exe").read_text(), "A")


class FakeList:
    def __init__(self, names=()):
        self.items = [mock.Mock(data=lambda r, n=n: n) for n in names]

    def selectedItems(self):
        return self.items


class FakeInfectedTab:
    _store = ti.InfectedTabMixin._store
    _selected_names = ti.InfectedTabMixin._selected_names

    def __init__(self, directory, names=()):
        self.infected_dir = str(directory)
        self.terminal = FakeTerminal()
        self.infected_list = FakeList(names)
        self.whitelisted: list[str] = []
        self.refreshed = 0

    def _refresh_infected_list(self):
        self.refreshed += 1

    def _whitelist_add_path(self, path):
        self.whitelisted.append(path)
        return True


class InfectedTabFlows(StoreTestCase):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(ti, "QMessageBox"), mock.patch.object(ti, "QFileDialog"),
                  mock.patch.object(ti, "Qt", mock.MagicMock()), mock.patch.object(ti, "tr", lambda k, **kw: k)):
            setattr(self, "_m_" + p.attribute, p.start())
            self.addCleanup(p.stop)
        self.mb = self._m_QMessageBox
        self.yes, self.no = self.mb.StandardButton.Yes, self.mb.StandardButton.No
        self.orig = self.home / "Docs/tool.sh"
        self.quarantine("tool.sh", self.orig, b"#!/bin/sh", sig="Heuristics.Fp", file_mode=0o755)

    def tab(self, *names):
        return FakeInfectedTab(self.qd, names)

    def test_restore_false_positive_and_whitelist(self):
        self.mb.question.side_effect = [self.yes, self.yes]       # wiederherstellen, Whitelist
        tab = self.tab("tool.sh")
        ti.InfectedTabMixin._restore_selected(tab, False)
        self.assertEqual(self.orig.read_text(), "#!/bin/sh")
        self.assertEqual(tab.whitelisted, [str(self.orig)])
        self.assertEqual(tab.refreshed, 1)

    def test_whitelist_can_be_declined(self):
        self.mb.question.side_effect = [self.yes, self.no]
        tab = self.tab("tool.sh")
        ti.InfectedTabMixin._restore_selected(tab, False)
        self.assertTrue(self.orig.exists())
        self.assertEqual(tab.whitelisted, [])

    def test_conflict_reports_and_overwrites_nothing(self):
        self.orig.parent.mkdir(parents=True, exist_ok=True)
        self.orig.write_text("vorhanden")
        self.mb.question.side_effect = [self.yes]
        tab = self.tab("tool.sh")
        ti.InfectedTabMixin._restore_selected(tab, False)
        self.assertEqual(self.orig.read_text(), "vorhanden")
        self.assertTrue((self.qd / "tool.sh").exists())
        self.assertTrue(any("restore_exists" in l for l in tab.terminal.lines))

    def test_declining_the_confirmation_changes_nothing(self):
        self.mb.question.return_value = self.no
        ti.InfectedTabMixin._restore_selected(self.tab("tool.sh"), False)
        self.assertTrue((self.qd / "tool.sh").exists())

    def test_restore_to_chosen_folder(self):
        target = self.home / "zielordner"
        target.mkdir()
        self._m_QFileDialog.getExistingDirectory.return_value = str(target)
        self.mb.question.side_effect = [self.yes, self.no]
        ti.InfectedTabMixin._restore_selected(self.tab("tool.sh"), True)
        self.assertTrue((target / "tool.sh").exists())

    def test_delete_selected(self):
        (self.qd / "del.bin").write_text("d")
        self.store.record("/o/del.bin", "S", self.qd / "del.bin")
        self.mb.question.return_value = self.yes
        ti.InfectedTabMixin._delete_selected_infected(self.tab("del.bin"))
        self.assertFalse((self.qd / "del.bin").exists())
        self.assertNotIn("del.bin", self.store._load())

    def test_no_selection_shows_a_hint(self):
        tab = self.tab()
        ti.InfectedTabMixin._restore_selected(tab, False)
        self.assertTrue(any("err_none_selected" in l for l in tab.terminal.lines))


if __name__ == "__main__":
    unittest.main()
