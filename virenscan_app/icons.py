#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Kleine SVG-basierte Icon-Hilfsfunktionen (Ordner-Icon für Browse-Buttons)."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter

from . import theme as th


def folder_icon(color: str | None = None, size: int = 18) -> QIcon:
    """Einfarbiges Ordner-Icon als SVG; ohne Farbangabe die des aktuellen Themes."""
    color = color or th.ICON
    from PyQt6.QtCore import QSize  # noqa: F401  (für Kompatibilität mit Aufrufern)
    from PyQt6.QtSvg import QSvgRenderer
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'>"
        f"<path fill='{color}' d='M10 4H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16"
        f" a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-8l-2-2z'/></svg>"
    )
    renderer = QSvgRenderer(bytearray(svg.encode()))
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    renderer.render(painter)
    painter.end()
    return QIcon(px)


def folder_icon_base64(color: str | None = None, size: int = 14) -> str:
    """Gibt das Ordner-Icon als Base64-PNG-String zurück (für HTML-Einbettung)."""
    import base64
    from PyQt6.QtCore import QBuffer, QIODevice
    px = folder_icon(color, size).pixmap(size, size)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    px.save(buf, "PNG")
    return base64.b64encode(buf.data().data()).decode()


def apply_browse_icon(btn, icon_size: int = 18) -> None:
    """Setzt einfarbiges Ordner-Icon auf einen Browse-Button inkl. Hover."""
    from PyQt6.QtCore import QSize
    btn.setText("")
    btn.setIcon(folder_icon(th.ICON, icon_size))
    btn.setIconSize(QSize(icon_size, icon_size))

    _orig_enter = btn.enterEvent
    _orig_leave = btn.leaveEvent

    def _enter(e):
        btn.setIcon(folder_icon(th.ICON_HOVER, icon_size))
        _orig_enter(e)

    def _leave(e):
        btn.setIcon(folder_icon(th.ICON, icon_size))
        _orig_leave(e)

    btn.enterEvent = _enter
    btn.leaveEvent = _leave
