# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Test-Suite des Virenscanners (unittest; läuft auch unter pytest).

Starten:
    python3 -m unittest discover -s tests -t .
    python3 -m pytest                      # falls pytest installiert ist
    VIRENSCAN_TEST_STUBS=1 python3 -m unittest discover -s tests -t .   # nur Logik, auch mit PyQt6

Ohne installiertes PyQt6 werden Attrappen eingesetzt – so lässt sich die gesamte
Logik (Pfade, Befehle, Quarantäne, Zeitpläne, Layout-Rechnung) ohne Display
testen. Mit PyQt6 und QT_QPA_PLATFORM=offscreen laufen zusätzlich die
GUI-Smoke-Tests (test_gui_smoke.py).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# cache_defs/config bilden Pfade beim Import -> HOME schon vorher isolieren,
# damit die Tests nie das echte Home-Verzeichnis berühren.
_SESSION_HOME = tempfile.mkdtemp(prefix="virenscan-tests-session-")
os.environ["HOME"] = _SESSION_HOME
os.environ.pop("XDG_DATA_HOME", None)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# VIRENSCAN_TEST_STUBS=1 erzwingt die Attrappen auch bei installiertem PyQt6
# (z. B. beim Paketbau: nur Logik-Tests, keine GUI).
try:
    if os.environ.get("VIRENSCAN_TEST_STUBS") == "1":
        raise ImportError("Attrappen erzwungen")
    import PyQt6.QtCore  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

    class _Stub(types.ModuleType):
        """Liefert für jeden Namen eine leere Klasse (genügt zum Importieren)."""
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            cls = type(name, (), {"__init__": lambda self, *a, **k: None,
                                  "__getattr__": lambda self, n: mock.MagicMock()})
            setattr(self, name, cls)
            return cls

    for _m in ("PyQt6", "PyQt6.QtCore", "PyQt6.QtWidgets", "PyQt6.QtGui"):
        sys.modules[_m] = _Stub(_m)


class HomeTestCase(unittest.TestCase):
    """Jeder Test bekommt ein frisches, leeres HOME (self.home)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="virenscan-test-")
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        patcher = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("XDG_DATA_HOME", None)

    def touch(self, rel: str, text: str = "x") -> Path:
        p = self.home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p


def mode(path) -> int:
    import stat
    return stat.S_IMODE(os.stat(path).st_mode)


def ere(regex: str, path: str) -> bool:
    """Prüft eine POSIX-ERE mit grep -E (ähnlich der Regex-Engine von ClamAV)."""
    return subprocess.run(["grep", "-Eq", "--", regex, "-"], input=path.encode(),
                          capture_output=True).returncode == 0


class FakeTerminal:
    def __init__(self):
        self.lines: list[str] = []

    def append_line(self, line):
        self.lines.append(line)


def stub_commands(names, script_body="exit 0") -> tuple[Path, Path]:
    """Legt Attrappen-Programme in ein Temp-Verzeichnis (für PATH). Jede Attrappe
    schreibt ihren Aufruf ins Log. Rückgabe: (bin_dir, logdatei)."""
    bin_dir = Path(tempfile.mkdtemp(prefix="virenscan-bin-"))
    log = bin_dir / "calls.log"
    for name in names:
        body = script_body.replace("{name}", name)
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $@" >> {log}\n{body}\n')
        (bin_dir / name).chmod(0o755)
    return bin_dir, log


def env_with_path(bin_dir: Path) -> dict:
    return {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}


HAVE_GREP = shutil.which("grep") is not None
