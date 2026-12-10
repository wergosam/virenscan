#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Tab ÜBER: Programmversion, Autor und Website – als normaler Tab statt
Dialog, damit die Angaben jederzeit sichtbar ohne Extra-Klick sind."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame

from ..i18n import tr
from .. import theme as th


class AboutTabMixin:
    def _tab_about(self) -> QWidget:
        from .. import __version__, __author__, __author_url__

        w = QWidget()
        outer = QVBoxLayout(w); outer.setContentsMargins(16, 16, 16, 16)
        outer.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)

        content = QWidget(); content.setMaximumWidth(420)
        col = QVBoxLayout(content); col.setSpacing(8)

        icon = QLabel("🛡"); icon.setFont(QFont("monospace", 40))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(icon)

        name = QLabel(tr("app.window_title"))
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f"font-size:18px; font-weight:bold; color:{th.ACCENT_FG};")
        col.addWidget(name)

        version = QLabel(tr("about.version_line", version=__version__))
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version.setStyleSheet(f"font-size:12px; color:{th.TEXT3};")
        col.addWidget(version)

        desc = QLabel(tr("about.description"))
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet(f"font-size:12px; color:{th.TEXT2};")
        col.addWidget(desc)

        col.addSpacing(8)
        sep_row = QHBoxLayout()
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine); sep.setFixedWidth(240)
        sep.setStyleSheet(f"color:{th.BORDER};")
        sep_row.addStretch(); sep_row.addWidget(sep); sep_row.addStretch()
        col.addLayout(sep_row)
        col.addSpacing(8)

        author = QLabel(tr("about.author_line", author=__author__))
        author.setAlignment(Qt.AlignmentFlag.AlignCenter)
        author.setStyleSheet("font-size:12px;")
        col.addWidget(author)

        website_display = __author_url__.replace("https://", "").replace("http://", "")
        website = QLabel(
            f'<a href="{__author_url__}" style="color:{th.ACCENT_FG}; text-decoration:none;">'
            f'{tr("about.website_line", website=website_display)}</a>'
        )
        website.setAlignment(Qt.AlignmentFlag.AlignCenter)
        website.setOpenExternalLinks(True)
        website.setStyleSheet("font-size:12px;")
        col.addWidget(website)

        license_lbl = QLabel(tr("about.license_line"))
        license_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        license_lbl.setStyleSheet(f"font-size:11px; color:{th.MUTED};")
        col.addWidget(license_lbl)

        row.addWidget(content)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)
        return w
