#!/usr/bin/env python3
"""Hauptfenster: verbindet Kopfbereich, Infobox, alle Tabs, Terminal und
Statusleiste. Die eigentlichen Tab-Inhalte kommen aus den Mixin-Klassen in
diesem Paket (tab_scan.py, tab_cache.py, …) – MainWindow erbt von allen und
bündelt nur den gemeinsamen Rahmen (Fenster, Terminal, Sprachumschaltung).
"""
import os
import shutil
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTabWidget, QProgressBar, QSizePolicy, QFileDialog,
)

from ..i18n import tr
from ..theme import TEXT, TEXT2, TEXT3, ACCENT, BORDER
from ..config import load_config
from ..system_utils import _signature_age_days, _cleanup_old_logs
from ..widgets import TerminalWidget
from ..workers import WorkerThread, CacheCleanWorker
from .. import __version__

from .tab_scan import ScanTabMixin
from .tab_cache import CacheTabMixin
from .tab_update import UpdateTabMixin
from .tab_infected import InfectedTabMixin
from .tab_history import HistoryTabMixin
from .tab_schedule import ScheduleTabMixin
from .tab_whitelist import WhitelistTabMixin
from .tab_settings import SettingsTabMixin
from .tab_help import HelpTabMixin
from .tab_about import AboutTabMixin


class MainWindow(
    ScanTabMixin, CacheTabMixin, UpdateTabMixin, InfectedTabMixin,
    HistoryTabMixin, ScheduleTabMixin, WhitelistTabMixin, SettingsTabMixin,
    HelpTabMixin, AboutTabMixin, QMainWindow,
):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{tr('app.window_title')}  v{__version__}")
        self.setMinimumSize(1050, 980)
        self.resize(1200, 1100)

        self.config       = load_config()
        self.infected_dir = self.config["infected_dir"]
        self.worker: WorkerThread | None = None
        self.clean_worker: CacheCleanWorker | None = None
        self.scanner_cmd  = self._detect_scanner()
        self._scan_buttons: list[QPushButton] = []
        self._cache_size_workers: list = []
        self._cache_paths: dict = {}          # befüllt von _tab_cache()
        self._tmpfiles: list[str] = []
        self._scan_start: datetime | None = None
        self._terminal_buffer: list[str] = []  # für Zusammenfassung parsen

        self._build_ui()
        self._check_clamav()
        self._check_signature_age()
        self._cleanup_logs_on_start()

        # Auto-Update beim Start
        if self.config.get("auto_update_on_start"):
            days = _signature_age_days()
            warn = self.config.get("sig_warn_days", 3)
            if days is None or days > warn:
                QTimer.singleShot(1500, self._run_freshclam)

    # ── Aufräumen ────────────────────────────────────────────

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.stop(); self.worker.wait(2000)
        if self.clean_worker and self.clean_worker.isRunning():
            self.clean_worker.quit(); self.clean_worker.wait(2000)
        for f in self._tmpfiles:
            try: os.unlink(f)
            except Exception: pass
        event.accept()

    def _cleanup_logs_on_start(self):
        max_days = self.config.get("max_log_age_days", 30)
        n = _cleanup_old_logs(max_days)
        if n > 0:
            QTimer.singleShot(2000, lambda: self.terminal.append_line(
                tr("log.rotation_startup", count=n, days=max_days)
            ))

    # ── UI-Aufbau ────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget(); self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10); root.setSpacing(12)

        root.addWidget(self._make_header())
        root.addWidget(self._make_infobox())

        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(460)
        self.tabs.addTab(self._tab_update(),    tr("tabs.update"))
        self.tabs.addTab(self._tab_cache(),     tr("tabs.cache"))
        self.tabs.addTab(self._tab_scan(),      tr("tabs.scan"))
        self.tabs.addTab(self._tab_infected(),  tr("tabs.infected"))
        self.tabs.addTab(self._tab_history(),   tr("tabs.history"))
        self.tabs.addTab(self._tab_schedule(),  tr("tabs.schedule"))
        self.tabs.addTab(self._tab_whitelist(), tr("tabs.whitelist"))
        self.tabs.addTab(self._tab_settings(),  tr("tabs.settings"))
        self.tabs.addTab(self._tab_help(),      tr("tabs.help"))
        self.tabs.addTab(self._tab_about(),     tr("tabs.about"))
        root.addWidget(self.tabs, stretch=1)

        self._terminal_frame_scan  = self._make_terminal_section("scan")
        self._terminal_frame_cache = self._make_terminal_section("cache")
        root.addWidget(self._terminal_frame_scan)
        root.addWidget(self._terminal_frame_cache)
        root.addWidget(self._make_statusbar())

        # Terminal nur bei CACHE (Index 1) und SCAN (Index 2) anzeigen
        self._terminal_tabs = {1, 2}
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._on_tab_changed(self.tabs.currentIndex())

    def _on_tab_changed(self, index: int):
        """Richtiges Terminal je nach Tab einblenden."""
        self._terminal_frame_scan.setVisible(index == 2)
        self._terminal_frame_cache.setVisible(index == 1)

    # ── Sprachumschaltung ────────────────────────────────────

    def _rebuild_ui(self):
        """Baut die komplette Oberfläche neu auf – wird nach einem
        Sprachwechsel aufgerufen, damit alle tr()-Texte neu geladen werden."""
        idx = self.tabs.currentIndex() if hasattr(self, "tabs") else 0
        old_central = self.takeCentralWidget()
        self._build_ui()
        if old_central is not None:
            old_central.deleteLater()
        if hasattr(self, "tabs") and 0 <= idx < self.tabs.count():
            self.tabs.setCurrentIndex(idx)
        self._check_clamav()
        self._check_signature_age()

    # ── Header ───────────────────────────────────────────────

    def _make_header(self) -> QWidget:
        frame = QFrame(); frame.setObjectName("card")
        lay = QHBoxLayout(frame); lay.setContentsMargins(20,7,20,7)
        icon = QLabel("🛡"); icon.setFont(QFont("monospace",20)); lay.addWidget(icon)
        txt = QVBoxLayout()
        t = QLabel(tr("app.title")); t.setObjectName("title")
        s = QLabel(tr("app.subtitle")); s.setObjectName("subtitle")
        v = QLabel(tr("header.version", version=__version__))
        v.setStyleSheet(f"color:{TEXT3}; font-size:10px;")
        txt.addWidget(t); txt.addWidget(s); txt.addWidget(v)
        lay.addLayout(txt); lay.addStretch()
        self.lbl_scanner = QLabel("Scanner: …"); self.lbl_scanner.setObjectName("status_warn")
        lay.addWidget(self.lbl_scanner)
        return frame

    # ── Infobox ──────────────────────────────────────────────

    def _make_infobox(self) -> QWidget:
        frame = QFrame(); frame.setObjectName("card"); frame.setMaximumHeight(110)
        outer = QHBoxLayout(frame); outer.setContentsMargins(14,8,14,8); outer.setSpacing(18)
        hints = [
            ("🔄", tr("infobox.hint1_title"), tr("infobox.hint1_body")),
            ("🧹", tr("infobox.hint2_title"), tr("infobox.hint2_body")),
            ("⚡", tr("infobox.hint3_title"), tr("infobox.hint3_body")),
            ("📁", tr("infobox.hint4_title"), tr("infobox.hint4_body")),
        ]
        for i,(icon,title,body) in enumerate(hints):
            col = QVBoxLayout(); col.setSpacing(2)
            hr = QHBoxLayout()
            il = QLabel(icon); il.setFont(QFont("monospace",12)); il.setFixedWidth(22)
            tl = QLabel(title); tl.setStyleSheet(f"font-weight:bold; font-size:12px; color:{TEXT};")
            hr.addWidget(il); hr.addWidget(tl); hr.addStretch()
            col.addLayout(hr)
            bl = QLabel(body); bl.setStyleSheet(f"font-size:11px; color:{TEXT2};"); bl.setWordWrap(True)
            col.addWidget(bl)
            outer.addLayout(col, stretch=1)
            if i < len(hints)-1:
                sep = QFrame(); sep.setFrameShape(QFrame.Shape.VLine)
                sep.setStyleSheet(f"color:{BORDER};"); outer.addWidget(sep)
        return frame

    # ── Terminal / Statusleiste ──────────────────────────────

    def _make_terminal_section(self, mode: str = "scan") -> QFrame:
        frame = QFrame(); frame.setObjectName("card")
        lay = QVBoxLayout(frame); lay.setContentsMargins(12,8,12,8); lay.setSpacing(6)

        hdr = QHBoxLayout()
        lbl = QLabel(tr("terminal.output_label"))
        lbl.setStyleSheet(f"color:{ACCENT}; font-size:11px; font-weight:bold; letter-spacing:2px;")
        hdr.addWidget(lbl)

        if mode == "scan":
            self.progress = QProgressBar(); self.progress.setRange(0, 10000)
            self.progress.setObjectName("scan_progress")
            self.progress.setFixedHeight(16)
            self.progress.setTextVisible(False)
            self.lbl_pct = QLabel("")
            self.lbl_pct.setFixedWidth(64)
            self.lbl_pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.lbl_pct.setStyleSheet("font-size:12px; font-weight:bold;")
            self._prog_widget = QWidget()
            self._prog_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            prog_row = QHBoxLayout(self._prog_widget)
            prog_row.setContentsMargins(8,0,8,0); prog_row.setSpacing(6)
            prog_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            prog_row.addWidget(self.progress, stretch=1); prog_row.addWidget(self.lbl_pct)
            self._prog_widget.setVisible(False)
            hdr.addWidget(self._prog_widget, stretch=1)

            save_btn = QPushButton(tr("terminal.btn_log")); save_btn.setFixedWidth(80)
            save_btn.clicked.connect(self._save_log)
            self.btn_stop = QPushButton(tr("terminal.btn_stop")); self.btn_stop.setObjectName("danger")
            self.btn_stop.setFixedWidth(90); self.btn_stop.setEnabled(False)
            self.btn_stop.clicked.connect(self._stop_worker)
            clear_btn = QPushButton(tr("terminal.btn_clear")); clear_btn.setFixedWidth(100)
            clear_btn.clicked.connect(lambda: self.terminal.clear_log())
            hdr.addWidget(save_btn); hdr.addWidget(clear_btn); hdr.addWidget(self.btn_stop)
            lay.addLayout(hdr)

            self.terminal = TerminalWidget(); self.terminal.setMinimumHeight(180)
            self.terminal.clear_log(); lay.addWidget(self.terminal)

        else:  # cache
            hdr.addStretch()
            clear_btn = QPushButton(tr("terminal.btn_clear")); clear_btn.setFixedWidth(100)
            clear_btn.clicked.connect(lambda: self.terminal_cache.clear_log())
            hdr.addWidget(clear_btn)
            lay.addLayout(hdr)

            self.terminal_cache = TerminalWidget(); self.terminal_cache.setMinimumHeight(180)
            self.terminal_cache.clear_log(); lay.addWidget(self.terminal_cache)

        return frame

    def _make_statusbar(self) -> QWidget:
        frame = QFrame()
        lay = QHBoxLayout(frame); lay.setContentsMargins(4,0,4,0)
        self.lbl_infected_path = QLabel(tr("statusbar.quarantine_prefix", path=self.infected_dir))
        self.lbl_infected_path.setStyleSheet("font-size:11px;")
        lay.addWidget(self.lbl_infected_path); lay.addStretch()
        self.lbl_state = QLabel(tr("statusbar.ready")); self.lbl_state.setObjectName("status_ok")
        lay.addWidget(self.lbl_state)
        return frame

    def _save_log(self):
        default = str(Path.home() / f"virenscan_{datetime.now():%Y%m%d_%H%M}.txt")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("log.save_dialog"), default, tr("log.text_files"),
            options=QFileDialog.Option.DontUseNativeDialog)
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(self.terminal.toPlainText())
                self.terminal.append_line(tr("log.saved", path=path))
            except Exception as ex:
                self.terminal.append_line(tr("log.error", error=ex))

    # ── Hilfsmethoden ────────────────────────────────────────

    def _detect_scanner(self) -> str:
        return "clamdscan" if shutil.which("clamdscan") else "clamscan"
