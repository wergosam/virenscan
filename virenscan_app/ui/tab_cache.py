#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab CACHE: Übersicht & Bereinigung von Browser-/App-/Entwickler-Caches."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QCheckBox, QScrollArea, QMessageBox,
)

from ..i18n import tr
from .. import theme as th
from ..cache_defs import ALL_CACHE_DEFS, GROUP_KEYS, LEFT_GROUPS, RIGHT_GROUPS
from ..workers import CacheSizeWorker, CacheCleanWorker


class CacheTabMixin:
    """Erwartet self.terminal_cache, self._cache_size_workers, self.clean_worker."""

    def _tab_cache(self) -> QWidget:
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        w = QWidget(); scroll.setWidget(w)
        lay = QVBoxLayout(w); lay.setContentsMargins(16,16,16,16); lay.setSpacing(10)

        # Info-Banner
        info = QLabel(tr("cache.info"))
        info.setStyleSheet(f"font-size:12px; color:{th.TEXT3}; background:{th.BG3}; "
                           f"border-radius:6px; padding:8px 12px;")
        info.setWordWrap(True); lay.addWidget(info)

        self.cache_checks: dict[str,QCheckBox]  = {}
        self.cache_size_lbls: dict[str,QLabel]  = {}
        self._cache_paths: dict[str, "Path | None"] = {}

        # Gruppen aufbauen
        groups: dict[str, list] = {k: [] for k in set(GROUP_KEYS.values())}

        any_found = False
        for key, label, path, always_show in ALL_CACHE_DEFS:
            exists = always_show or (path is not None and path.exists())
            if not exists:
                continue
            any_found = True
            self._cache_paths[key] = path
            grp_key = GROUP_KEYS.get(key, "general")
            groups.setdefault(grp_key, []).append((key, label, path))

        if not any_found:
            lay.addWidget(QLabel(tr("cache.none_found"))); lay.addStretch()
            return scroll

        def _build_cache_col(group_names: list[str]) -> QVBoxLayout:
            col = QVBoxLayout(); col.setSpacing(10)
            for grp_key in group_names:
                items = groups.get(grp_key, [])
                if not items:
                    continue
                grp = QGroupBox(tr(f"cache_group.{grp_key}"))
                gl = QVBoxLayout(grp); gl.setContentsMargins(10,16,10,10); gl.setSpacing(4)
                for key, label, path in items:
                    row = QHBoxLayout()
                    cb = QCheckBox(label)
                    cb.setStyleSheet("font-size:12px;")
                    cb.setToolTip(tr("tip.cache_item", path=path))
                    self.cache_checks[key] = cb
                    row.addWidget(cb); row.addStretch()
                    sl = QLabel("…"); sl.setObjectName("status_warn")
                    sl.setFixedWidth(70); sl.setAlignment(Qt.AlignmentFlag.AlignRight)
                    sl.setToolTip(tr("tip.cache_size"))
                    self.cache_size_lbls[key] = sl
                    row.addWidget(sl); gl.addLayout(row)
                col.addWidget(grp)
            col.addStretch()
            return col

        cache_cols = QHBoxLayout(); cache_cols.setSpacing(10)
        cache_cols.addLayout(_build_cache_col(LEFT_GROUPS),  stretch=1)
        cache_cols.addLayout(_build_cache_col(RIGHT_GROUPS), stretch=1)
        lay.addLayout(cache_cols)

        br = QHBoxLayout()
        sel_all  = QPushButton(tr("cache.btn_select_all"))
        sel_none = QPushButton(tr("cache.btn_select_none"))
        clean_btn = QPushButton(tr("cache.btn_clean")); clean_btn.setObjectName("danger")
        ref_btn   = QPushButton(tr("cache.btn_refresh"))
        sel_all.setToolTip(tr("tip.cache_select_all"))
        sel_none.setToolTip(tr("tip.cache_select_none"))
        clean_btn.setToolTip(tr("tip.cache_clean"))
        ref_btn.setToolTip(tr("tip.cache_refresh"))
        sel_all.clicked.connect( lambda: [cb.setChecked(True)  for cb in self.cache_checks.values()])
        sel_none.clicked.connect(lambda: [cb.setChecked(False) for cb in self.cache_checks.values()])
        clean_btn.clicked.connect(self._clean_selected_caches)
        ref_btn.clicked.connect(self._refresh_cache_sizes)
        br.addWidget(sel_all); br.addWidget(sel_none); br.addStretch()
        br.addWidget(ref_btn); br.addWidget(clean_btn)
        lay.addLayout(br); lay.addStretch()

        QTimer.singleShot(300, self._refresh_cache_sizes)
        return scroll

    # ── Cache-Aktionen ───────────────────────────────────────

    def _refresh_cache_sizes(self):
        # Benutzt die zur Laufzeit befüllte _cache_paths-Tabelle aus _tab_cache().
        for key, path in getattr(self, "_cache_paths", {}).items():
            lbl = self.cache_size_lbls.get(key)
            if lbl: lbl.setText("…")
            wk = CacheSizeWorker(key, path)
            wk.result_ready.connect(self._on_cache_size_ready)
            wk.start()
            self._cache_size_workers.append(wk)

    def _on_cache_size_ready(self, key: str, size: str):
        lbl = self.cache_size_lbls.get(key)
        if lbl: lbl.setText(size)

    def _clean_selected_caches(self):
        """Cache-Löschung in CacheCleanWorker – kein GUI-Freeze."""
        selected = [k for k, cb in self.cache_checks.items() if cb.isChecked()]
        if not selected:
            self.terminal_cache.append_line(tr("cache.err_none_selected")); return

        # Lesbaren Label-Text für den Dialog bauen
        cache_paths = getattr(self, "_cache_paths", {})
        label_map   = {k: lbl for k, lbl, *_ in ALL_CACHE_DEFS}
        names       = [label_map.get(k, k) for k in selected]
        reply = QMessageBox.question(
            self, tr("cache.confirm_title"),
            tr("cache.confirm_body", list="\n".join(f"• {n}" for n in names)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes: return

        tasks = [(k, cache_paths.get(k)) for k in selected]

        self.clean_worker = CacheCleanWorker(tasks)
        self.clean_worker.log_line.connect(self.terminal_cache.append_line)
        self.clean_worker.finished.connect(
            lambda: QTimer.singleShot(500, self._refresh_cache_sizes))
        self.clean_worker.start()
        self.terminal_cache.append_line(tr("cache.cleaning"))
