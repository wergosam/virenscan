#!/usr/bin/env python3
"""Tab ÜBER: Programmversion, Autor und Website – als normaler Tab statt
Dialog, damit die Angaben jederzeit sichtbar ohne Extra-Klick sind."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame

from ..i18n import tr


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
        name.setStyleSheet("font-size:18px; font-weight:bold; color:#b91c1c;")
        col.addWidget(name)

        version = QLabel(tr("about.version_line", version=__version__))
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version.setStyleSheet("font-size:12px; color:#595754;")
        col.addWidget(version)

        desc = QLabel(tr("about.description"))
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet("font-size:12px; color:#2d2c2a;")
        col.addWidget(desc)

        col.addSpacing(8)
        sep_row = QHBoxLayout()
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine); sep.setFixedWidth(240)
        sep.setStyleSheet("color:#d8d5ce;")
        sep_row.addStretch(); sep_row.addWidget(sep); sep_row.addStretch()
        col.addLayout(sep_row)
        col.addSpacing(8)

        author = QLabel(tr("about.author_line", author=__author__))
        author.setAlignment(Qt.AlignmentFlag.AlignCenter)
        author.setStyleSheet("font-size:12px;")
        col.addWidget(author)

        website_display = __author_url__.replace("https://", "").replace("http://", "")
        website = QLabel(
            f'<a href="{__author_url__}" style="color:#b91c1c; text-decoration:none;">'
            f'{tr("about.website_line", website=website_display)}</a>'
        )
        website.setAlignment(Qt.AlignmentFlag.AlignCenter)
        website.setOpenExternalLinks(True)
        website.setStyleSheet("font-size:12px;")
        col.addWidget(website)

        license_lbl = QLabel(tr("about.license_line"))
        license_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        license_lbl.setStyleSheet("font-size:11px; color:#8a8a85;")
        col.addWidget(license_lbl)

        row.addWidget(content)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)
        return w
