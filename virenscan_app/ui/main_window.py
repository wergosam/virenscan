#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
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
from PyQt6.QtGui import QFont, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTabWidget, QProgressBar, QSizePolicy, QFileDialog, QSplitter, QScrollArea,
    QApplication, QMenu, QSystemTrayIcon,
)

from ..i18n import tr
from .. import theme as th
from ..config import load_config, save_config
from ..quarantine import migrate_default_quarantine
from ..window_state import (
    SCAN_TAB, clean_tab, clean_ratios, export_ratios, clean_window, tab_shortcuts, shortcut_for_tab,
)
from ..system_utils import _signature_age_days, _cleanup_old_logs, _notify
from ..widgets import TerminalWidget
from ..workers import WorkerThread, CacheCleanWorker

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
from .onaccess_ui import OnAccessMixin


def split_tab_height(content_h: int, total: int, min_tab: int, min_out: int,
                     user_ratio: float | None = None) -> int:
    """Höhe des oberen Bereichs (Tabs) im Splitter.

    Standard: genau so hoch wie der Inhalt des Tabs (dann braucht ein Tab wie
    CACHE keinen Scrollbalken, und der Rest gehört dem Output). Hat der Benutzer
    den Trenner selbst verschoben, gilt sein Verhältnis. Immer begrenzt auf
    Mindesthöhe des Tabs und Mindesthöhe des Outputs."""
    want = int(total * user_ratio) if user_ratio is not None else content_h
    return max(min_tab, min(want, total - min_out))


class MainWindow(
    ScanTabMixin, CacheTabMixin, UpdateTabMixin, InfectedTabMixin,
    HistoryTabMixin, ScheduleTabMixin, WhitelistTabMixin, SettingsTabMixin,
    HelpTabMixin, AboutTabMixin, OnAccessMixin, QMainWindow,
):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("app.window_title"))
        self.setMinimumSize(1050, 980)
        self.resize(1200, 1100)

        self.config       = load_config()
        # Alter Standardordner (Downloads/infected_files) -> neuer, geschützter Ordner
        self._quarantine_migrated = migrate_default_quarantine(self.config)
        if self._quarantine_migrated:
            save_config(self.config)
        self.infected_dir = self.config["infected_dir"]
        self._split_user: dict[int, float] = clean_ratios(self.config.get("split_user"))
        self.worker: WorkerThread | None = None
        self.clean_worker: CacheCleanWorker | None = None
        self.scanner_cmd  = self._detect_scanner()
        self._scan_buttons: list[QPushButton] = []
        self._cache_size_workers: list = []
        self._cache_paths: dict = {}          # befüllt von _tab_cache()
        self._tmpfiles: list[str] = []
        self._scan_start: datetime | None = None
        self._terminal_buffer: list[str] = []  # für Zusammenfassung parsen

        self.tray = None
        self._onaccess_worker = None
        self._build_ui()
        self._restore_window_state()
        self._setup_tray()
        self._onaccess_refresh_status()
        self._onaccess_start_monitor()
        if self._quarantine_migrated:
            self.terminal.append_line(tr("quarantine.migrated", path=self._quarantine_migrated))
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

    # ── Tray-Symbol und Meldungen ────────────────────────────

    def _setup_tray(self):
        """(Neu) aufbauen. Ohne Tray-Unterstützung des Desktops oder bei abgeschalteter
        Option gibt es kein Symbol; Meldungen laufen dann über notify-send."""
        if self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None
        if not self.config.get("tray_icon", True) or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = QApplication.windowIcon()
        if icon.isNull():
            icon = QIcon.fromTheme("security-high")
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(tr("app.window_title"))
        menu = QMenu()
        menu.addAction(tr("tray.show"), self._raise_window)
        menu.addAction(tr("tray.quick_scan"), self._tray_quick_scan)
        menu.addSeparator()
        menu.addAction(tr("tray.quit"), self.close)
        tray.setContextMenu(menu)
        self._tray_menu = menu                       # Referenz halten
        tray.activated.connect(lambda reason: self._raise_window()
                               if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.messageClicked.connect(self._raise_window)
        tray.show()
        self.tray = tray

    def _raise_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _tray_quick_scan(self):
        self._raise_window()
        self.tabs.setCurrentIndex(SCAN_TAB)
        self._scan_downloads()

    def _show_notification(self, title: str, body: str, level: str = "info"):
        """Meldung nach einem Vorgang: Tray-Nachricht, sonst Desktop-Meldung (notify-send)."""
        if self.tray is not None:
            icon = {"info": QSystemTrayIcon.MessageIcon.Information,
                    "warning": QSystemTrayIcon.MessageIcon.Warning,
                    "critical": QSystemTrayIcon.MessageIcon.Critical}.get(level, QSystemTrayIcon.MessageIcon.Information)
            self.tray.showMessage(title, body, icon, 10000)
        else:
            _notify(title, body, "security-high" if level == "info" else "dialog-warning")

    def _restore_window_state(self):
        """Fenstergrösse, letzter Tab und Trenner-Positionen aus der Konfiguration."""
        try:
            avail = self.screen().availableGeometry()
            available = (avail.width(), avail.height())
        except Exception:
            available = (self.width(), self.height())
        state = clean_window(self.config.get("window"),
                             (self.minimumWidth(), self.minimumHeight()), available)
        if state:
            self.resize(state["width"], state["height"])
            if state["maximized"]:
                self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)
        self.tabs.setCurrentIndex(clean_tab(self.config.get("last_tab"), self.tabs.count()))

    def _save_window_state(self):
        geo = self.normalGeometry() if self.isMaximized() else self.geometry()
        self.config["window"] = {"width": geo.width(), "height": geo.height(),
                                 "maximized": self.isMaximized()}
        self.config["last_tab"] = self.tabs.currentIndex()
        self.config["split_user"] = export_ratios(self._split_user)
        save_config(self.config)

    def closeEvent(self, event):
        self._save_window_state()
        if self.tray is not None:
            self.tray.hide()          # sonst bleibt das Symbol bis zum nächsten Neuzeichnen stehen
        if self.worker and self.worker.isRunning():
            self.worker.stop(); self.worker.wait(2000)
        if self.clean_worker and self.clean_worker.isRunning():
            self.clean_worker.quit(); self.clean_worker.wait(2000)
        # Hintergrund-Aktionen (Echtzeitschutz einrichten, Diagnose): erst ausreden lassen, sonst
        # bricht Qt mit "Thread destroyed while still running" ab. Der Root-Prozess selbst läuft weiter.
        for name in ("_onaccess_worker", "_diag_worker"):
            thread = getattr(self, name, None)
            if thread is not None and thread.isRunning():
                thread.wait(8000)
                if thread.isRunning():
                    thread.terminate(); thread.wait(1000)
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

        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(380)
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
        for i, key in enumerate(("update", "cache", "scan", "infected", "history",
                                 "schedule", "whitelist", "settings", "help", "about")):
            hint = shortcut_for_tab(i)
            self.tabs.setTabToolTip(i, tr(f"tip.tab_{key}") + (f"   [{hint}]" if hint else ""))
        for key_seq, tab_index in tab_shortcuts(self.tabs.count()):
            # Eltern-Widget ist self.tabs: beim Neuaufbau der Oberfläche verschwinden
            # die Kürzel mit dem alten Tab-Widget (kein "Ambiguous shortcut").
            QShortcut(QKeySequence(key_seq), self.tabs,
                      activated=lambda i=tab_index: self.tabs.setCurrentIndex(i))
        QShortcut(QKeySequence("Ctrl+Q"), self.tabs, activated=self.close)

        self._terminal_frame_scan  = self._make_terminal_section("scan")
        self._terminal_frame_cache = self._make_terminal_section("cache")

        # Terminal-Bereich (je Tab nur einer sichtbar) in einem Container, damit
        # Tabs und Output über einen Splitter dynamisch in der Höhe verteilt werden.
        self._terminal_container = QWidget()
        tc_lay = QVBoxLayout(self._terminal_container)
        tc_lay.setContentsMargins(0, 0, 0, 0); tc_lay.setSpacing(0)
        tc_lay.addWidget(self._terminal_frame_scan)
        tc_lay.addWidget(self._terminal_frame_cache)

        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.setHandleWidth(14)
        if not hasattr(self, "_split_user"):
            self._split_user: dict[int, float] = {}   # vom Benutzer gewählte Aufteilung je Tab
        self._splitter.addWidget(self.tabs)
        self._splitter.addWidget(self._terminal_container)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 2)      # zusätzlicher Platz geht bevorzugt an den Output
        handle = self._splitter.handle(1)
        handle.setToolTip(tr("tip.splitter"))
        h_lay = QHBoxLayout(handle); h_lay.setContentsMargins(0, 0, 0, 0)
        grip = QLabel("• • • • •")
        grip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        grip.setStyleSheet(f"color:{th.ACCENT_FG}; font-size:9px; letter-spacing:3px; background:transparent;")
        grip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h_lay.addWidget(grip)
        self._splitter.splitterMoved.connect(self._on_splitter_moved)
        root.addWidget(self._splitter, stretch=1)
        root.addWidget(self._make_statusbar())

        # Terminal nur bei CACHE (Index 1) und SCAN (Index 2) anzeigen
        self._terminal_tabs = {1, 2}
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._on_tab_changed(self.tabs.currentIndex())

    def _on_tab_changed(self, index: int):
        """Richtiges Terminal je nach Tab einblenden."""
        self._terminal_frame_scan.setVisible(index == 2)
        self._terminal_frame_cache.setVisible(index == 1)
        # Ohne sichtbares Terminal bekommt der Tab-Bereich den ganzen Platz
        self._terminal_container.setVisible(index in self._terminal_tabs)
        if index in self._terminal_tabs:
            # erst nach dem Layout-Durchlauf, sonst sind die Höhen noch veraltet
            QTimer.singleShot(0, lambda i=index: self._apply_split(i))

    def _tab_content_height(self, index: int) -> int:
        """Höhe, die der Inhalt eines Tabs (inkl. Tab-Leiste und Rahmen) braucht."""
        page = self.tabs.widget(index)
        scrolled = isinstance(page, QScrollArea)
        inner = page.widget() if scrolled else page
        lay = inner.layout()
        if lay is None:
            return inner.sizeHint().height()
        width = page.viewport().width() if scrolled else page.width()
        h = lay.totalHeightForWidth(width) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        chrome = self.tabs.tabBar().sizeHint().height() + 16
        if scrolled:
            chrome += 2 * page.frameWidth()
        return h + chrome

    def _apply_split(self, index: int):
        """Stellt die Höhenaufteilung für den Tab ein (Inhalt oder Benutzerwahl)."""
        if self.tabs.currentIndex() != index:
            return
        total = self._splitter.height() - self._splitter.handleWidth()
        if total <= 0:
            return
        tab_h = split_tab_height(self._tab_content_height(index), total,
                                 self.tabs.minimumHeight(), 140,
                                 self._split_user.get(index))
        self._splitter.setSizes([tab_h, total - tab_h])

    def _on_splitter_moved(self, _pos: int, _idx: int):
        """Merkt sich die vom Benutzer gewählte Aufteilung für den aktuellen Tab."""
        cur = self.tabs.currentIndex()
        sizes = self._splitter.sizes()
        if cur in self._terminal_tabs and sum(sizes) > 0:
            self._split_user[cur] = sizes[0] / sum(sizes)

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
        self._setup_tray()          # Menütexte neu übersetzen
        self._onaccess_refresh_status()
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
        txt.addWidget(t); txt.addWidget(s)
        lay.addLayout(txt); lay.addStretch()
        self.lbl_scanner = QLabel("Scanner: …"); self.lbl_scanner.setObjectName("status_warn")
        self.lbl_scanner.setToolTip(tr("tip.scanner_status"))
        lay.addWidget(self.lbl_scanner)
        return frame

    # ── Terminal / Statusleiste ──────────────────────────────

    def _make_terminal_section(self, mode: str = "scan") -> QFrame:
        frame = QFrame(); frame.setObjectName("card")
        lay = QVBoxLayout(frame); lay.setContentsMargins(12,8,12,8); lay.setSpacing(6)

        hdr = QHBoxLayout()
        lbl = QLabel(tr("terminal.output_label"))
        lbl.setStyleSheet(f"color:{th.ACCENT_FG}; font-size:11px; font-weight:bold; letter-spacing:2px;")
        hdr.addWidget(lbl)

        if mode == "scan":
            self.progress = QProgressBar(); self.progress.setRange(0, 10000)
            self.progress.setObjectName("scan_progress")
            self.progress.setFixedHeight(16)
            self.progress.setTextVisible(False)
            self.progress.setToolTip(tr("tip.progress"))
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
            save_btn.setToolTip(tr("tip.btn_log"))
            clear_btn.setToolTip(tr("tip.btn_clear"))
            self.btn_stop.setToolTip(tr("tip.btn_stop"))
            hdr.addWidget(save_btn); hdr.addWidget(clear_btn); hdr.addWidget(self.btn_stop)
            lay.addLayout(hdr)

            self.terminal = TerminalWidget(); self.terminal.setMinimumHeight(120)
            self.terminal.setToolTip(tr("tip.terminal"))
            self.terminal.clear_log(); lay.addWidget(self.terminal)

        else:  # cache
            hdr.addStretch()
            clear_btn = QPushButton(tr("terminal.btn_clear")); clear_btn.setFixedWidth(100)
            clear_btn.clicked.connect(lambda: self.terminal_cache.clear_log())
            clear_btn.setToolTip(tr("tip.btn_clear"))
            hdr.addWidget(clear_btn)
            lay.addLayout(hdr)

            self.terminal_cache = TerminalWidget(); self.terminal_cache.setMinimumHeight(120)
            self.terminal_cache.setToolTip(tr("tip.terminal"))
            self.terminal_cache.clear_log(); lay.addWidget(self.terminal_cache)

        return frame

    def _make_statusbar(self) -> QWidget:
        frame = QFrame()
        lay = QHBoxLayout(frame); lay.setContentsMargins(4,0,4,0)
        self.lbl_infected_path = QLabel(tr("statusbar.quarantine_prefix", path=self.infected_dir))
        self.lbl_infected_path.setStyleSheet("font-size:11px;")
        self.lbl_infected_path.setToolTip(tr("tip.quarantine_path"))
        lay.addWidget(self.lbl_infected_path); lay.addStretch()
        self.lbl_onaccess = QLabel("")                 # Echtzeitschutz: Text/Farbe setzt _onaccess_refresh_status
        lay.addWidget(self.lbl_onaccess); lay.addSpacing(14)
        self.lbl_state = QLabel(tr("statusbar.ready")); self.lbl_state.setObjectName("status_ok")
        self.lbl_state.setToolTip(tr("tip.state"))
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
