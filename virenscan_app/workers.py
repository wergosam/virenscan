#!/usr/bin/env python3
"""Hintergrund-Threads: Scan-Prozesse, Cache-Größenermittlung, Cache-Löschung."""
import re
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from .i18n import tr


# ──────────────────────────────────────────────────────────────
# WorkerThread – ein einzelner Prozess im Hintergrund
# ──────────────────────────────────────────────────────────────

class WorkerThread(QThread):
    output_line  = pyqtSignal(str)
    finished_ok  = pyqtSignal(int)
    progress_pct = pyqtSignal(float)

    def __init__(self, cmd: list[str], total_files: int = 0, parent=None):
        super().__init__(parent)
        self.cmd         = cmd
        self.total_files = total_files
        self._proc: subprocess.Popen | None = None

    def stop(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
        self.quit()

    def run(self):
        pct_re  = re.compile(r'\[\s*(\d+)%\]')
        scan_re = re.compile(r'^.+: (OK|FOUND|ERROR)$')
        scanned = 0
        try:
            self._proc = subprocess.Popen(
                self.cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True, bufsize=1
            )
            for line in self._proc.stdout:
                line = line.rstrip()
                m = pct_re.search(line)
                if m:
                    self.progress_pct.emit(float(m.group(1)))
                elif self.total_files > 0 and scan_re.match(line):
                    scanned += 1
                    self.progress_pct.emit(min(round(scanned / self.total_files * 100, 2), 99.99))
                self.output_line.emit(line)
            self._proc.wait()
            if self.total_files > 0:
                self.progress_pct.emit(100.0)
            self.finished_ok.emit(self._proc.returncode)
        except Exception as ex:
            self.output_line.emit(tr("worker.process_error", error=ex))
            self.finished_ok.emit(-1)


# ──────────────────────────────────────────────────────────────
# ParallelScanWorker – mehrere clamscan-Prozesse gleichzeitig
# ──────────────────────────────────────────────────────────────

class ParallelScanWorker(QThread):
    """Scannt mehrere Unterordner parallel – je ein Prozess pro Kern."""
    output_line  = pyqtSignal(str)
    finished_ok  = pyqtSignal(int)
    progress_pct = pyqtSignal(float)

    def __init__(self, subtasks: list[dict], total_files: int = 0, parent=None):
        """
        subtasks: Liste von {"cmd": [...], "label": "..."}
        Jede cmd ist ein vollständiger clamscan-Aufruf für einen Unterordner.
        """
        super().__init__(parent)
        self.subtasks    = subtasks
        self.total_files = total_files
        self._procs: list[subprocess.Popen] = []
        self._stop_flag  = False

    def stop(self):
        self._stop_flag = True
        for p in self._procs:
            try:
                p.terminate()
            except Exception:
                pass
        self.quit()

    def run(self):
        import threading, queue
        out_q: queue.Queue[str | None] = queue.Queue()
        scanned = 0
        scan_re = re.compile(r"^.+: (OK|FOUND|ERROR)$")
        worst_rc = 0

        def _reader(proc: subprocess.Popen, label: str):
            for raw in proc.stdout:
                out_q.put(raw.rstrip())
            proc.wait()
            out_q.put(None)   # sentinel

        # Alle Prozesse starten
        pending = len(self.subtasks)
        for task in self.subtasks:
            if self._stop_flag:
                break
            try:
                p = subprocess.Popen(
                    task["cmd"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True, bufsize=1,
                )
                self._procs.append(p)
                t = threading.Thread(target=_reader, args=(p, task["label"]), daemon=True)
                t.start()
            except Exception as ex:
                out_q.put(tr("worker.task_error", label=task['label'], error=ex))
                pending -= 1

        # Output zusammenführen bis alle fertig
        while pending > 0 and not self._stop_flag:
            line = out_q.get()
            if line is None:
                pending -= 1
                continue
            if self.total_files > 0 and scan_re.match(line):
                scanned += 1
                self.progress_pct.emit(min(round(scanned / self.total_files * 100, 2), 99.99))
            self.output_line.emit(line)

        # Rest-Output leeren
        while not out_q.empty():
            line = out_q.get_nowait()
            if line:
                self.output_line.emit(line)

        for p in self._procs:
            try:
                p.wait(timeout=5)
                worst_rc = max(worst_rc, p.returncode or 0)
            except Exception:
                pass

        if self.total_files > 0:
            self.progress_pct.emit(100.0)
        self.finished_ok.emit(worst_rc)


# ──────────────────────────────────────────────────────────────
# CacheSizeWorker – async Cache-Grössen
# ──────────────────────────────────────────────────────────────

class CacheSizeWorker(QThread):
    result_ready = pyqtSignal(str, str)

    def __init__(self, key: str, path: Path | None, parent=None):
        super().__init__(parent)
        self.key  = key
        self.path = path

    def run(self):
        self.result_ready.emit(self.key, self._compute())

    def _compute(self) -> str:
        p = self.path or (Path.home() / ".cache")
        if not p.exists():
            return "—"
        try:
            r = subprocess.run(["du","-sh",str(p)], capture_output=True, text=True, timeout=15)
            return r.stdout.split()[0] if r.returncode == 0 else "?"
        except Exception:
            return "?"


# ──────────────────────────────────────────────────────────────
# CacheCleanWorker – async Cache-Löschung
# ──────────────────────────────────────────────────────────────

class CacheCleanWorker(QThread):
    """Löscht Cache-Verzeichnisse im Hintergrund – kein GUI-Freeze."""
    log_line   = pyqtSignal(str)
    finished   = pyqtSignal()

    def __init__(self, tasks: list[tuple[str, Path | None]], parent=None):
        """
        tasks: Liste von (key, path_or_None).
        path=None → allgemeiner Cache ohne Browser-Ordner.
        """
        super().__init__(parent)
        self.tasks = tasks

    def run(self):
        # Alle bekannten Browser-/App-Cache-Ordner: beim allgemeinen Cache überspringen,
        # damit sie nur über ihren eigenen Eintrag explizit gelöscht werden.
        skip_dirs = {
            "mozilla", "google-chrome", "chromium",
            "microsoft-edge", "BraveSoftware", "opera", "opera-gx",
            "vivaldi", "librewolf", "zen", "waterfox",
            "moonchild productions", "falkon", "midori", "epiphany",
            "torbrowser", "qutebrowser", "nyxt",
            "JetBrains", "pip", "yarn", "go-build",
            "spotify", "lutris", "heroic",
        }
        for key, path in self.tasks:
            if path is None:
                # Allgemeiner Cache
                cache = Path.home() / ".cache"
                if not cache.exists():
                    continue
                try:
                    for child in cache.iterdir():
                        if child.name in skip_dirs:
                            continue
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            try:
                                child.unlink()
                            except Exception:
                                pass
                    self.log_line.emit(tr("cache.general_cleaned"))
                except Exception as ex:
                    self.log_line.emit(tr("cache.general_error", error=ex))
            else:
                if not path.exists():
                    self.log_line.emit(tr("cache.not_present_skipped", key=key))
                    continue
                try:
                    for child in path.iterdir():
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            try:
                                child.unlink()
                            except Exception:
                                pass
                    self.log_line.emit(tr("cache.cleaned", key=key))
                except Exception as ex:
                    self.log_line.emit(tr("cache.clean_error", key=key, error=ex))
        self.finished.emit()
