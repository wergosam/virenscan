# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Cache-Bereinigung löscht nur echte Caches – nie Konfiguration oder Nutzdaten."""
import os
import unittest
from pathlib import Path

from tests import HomeTestCase
from virenscan_app import cache_defs


class FlatpakSnap(HomeTestCase):
    def setUp(self):
        super().setUp()
        for rel in (".var/app/org.foo.App/cache/tmp/a.bin", ".var/app/org.foo.App/cache/b.bin",
                    ".var/app/org.foo.App/config/settings.ini", ".var/app/org.foo.App/data/save.db",
                    ".var/app/org.bar.App/cache/c.bin", ".var/app/org.bar.App/config/x.conf",
                    "snap/foo/common/.cache/z.bin", "snap/foo/current/keep.txt", "snap/foo/common/data.db"):
            self.touch(rel)
        self.fp, self.sn = self.home / ".var/app", self.home / "snap"

    def test_flatpak_targets_are_only_cache_dirs(self):
        self.assertEqual([t.parent.name for t in cache_defs.cache_targets("flatpak", self.fp)],
                         ["org.bar.App", "org.foo.App"])

    def test_snap_targets_are_only_common_cache(self):
        self.assertEqual(cache_defs.cache_targets("snap", self.sn), [self.sn / "foo/common/.cache"])

    def test_flatpak_cleaning_keeps_config_and_data(self):
        cache_defs.clean_cache_entry("flatpak", self.fp)
        for app in ("org.foo.App", "org.bar.App"):
            self.assertEqual(list((self.fp / app / "cache").iterdir()), [])
            self.assertTrue((self.fp / app / "cache").is_dir())
        self.assertTrue((self.fp / "org.foo.App/config/settings.ini").exists())
        self.assertTrue((self.fp / "org.foo.App/data/save.db").exists())
        self.assertTrue((self.fp / "org.bar.App/config/x.conf").exists())

    def test_snap_cleaning_keeps_data(self):
        cache_defs.clean_cache_entry("snap", self.sn)
        self.assertEqual(list((self.sn / "foo/common/.cache").iterdir()), [])
        self.assertTrue((self.sn / "foo/current/keep.txt").exists())
        self.assertTrue((self.sn / "foo/common/data.db").exists())

    def test_symlinks_are_removed_but_never_followed(self):
        outside = self.home / "outside"
        outside.mkdir()
        (outside / "precious.txt").write_text("p")
        (self.sn / "foo/common/.cache/link").symlink_to(outside)
        cache_defs.clean_cache_entry("snap", self.sn)
        self.assertTrue((outside / "precious.txt").exists())
        self.assertFalse((self.sn / "foo/common/.cache/link").exists())


class OtherEntries(HomeTestCase):
    def test_plain_entry_is_emptied_but_kept(self):
        self.touch(".cache/pip/a/b.whl")
        cache_defs.clean_cache_entry("pip", self.home / ".cache/pip")
        self.assertTrue((self.home / ".cache/pip").is_dir())
        self.assertEqual(list((self.home / ".cache/pip").iterdir()), [])

    def test_missing_path_is_a_noop(self):
        cache_defs.clean_cache_entry("pip", self.home / "gibtsnicht")
        cache_defs.clean_cache_entry("flatpak", None)

    def test_docker_is_not_offered_any_more(self):
        self.assertNotIn("docker", [k for k, *_ in cache_defs.ALL_CACHE_DEFS])
        self.assertNotIn("docker", cache_defs.GROUP_KEYS)

    def test_teams_and_zoom_only_clean_cache_subfolders(self):
        teams = self.home / ".config/Microsoft/Microsoft Teams"
        for p in ("Cache/a", "Code Cache/b", "GPUCache/c", "blob_storage/d", "Cookies.d/e", "Local Storage/f"):
            self.touch(f".config/Microsoft/Microsoft Teams/{p}")
        self.touch(".zoom/logs/l.log"); self.touch(".zoom/data/keep.db")
        cache_defs.clean_cache_entry("teams", teams)
        cache_defs.clean_cache_entry("zoom", self.home / ".zoom")
        self.assertEqual(list((teams / "Cache").iterdir()), [])
        self.assertEqual(list((teams / "GPUCache").iterdir()), [])
        self.assertTrue((teams / "Cookies.d/e").exists())
        self.assertTrue((teams / "Local Storage/f").exists())
        self.assertEqual(list((self.home / ".zoom/logs").iterdir()), [])
        self.assertTrue((self.home / ".zoom/data/keep.db").exists())

    def test_subdir_targets_refer_to_existing_entries(self):
        keys = {k for k, *_ in cache_defs.ALL_CACHE_DEFS}
        self.assertLessEqual(set(cache_defs.SUBDIR_TARGETS), keys)


if __name__ == "__main__":
    unittest.main()
