#!/usr/bin/env python3
"""Kleine SVG-basierte Icon-Hilfsfunktionen (Ordner-Icon für Browse-Buttons)."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter


def folder_icon(color: str = "#4a6fa5", size: int = 18) -> QIcon:
    """Einfarbiges Ordner-Icon als SVG, in der gewuenschten Farbe."""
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


def folder_icon_base64(color: str = "#4a6fa5", size: int = 14) -> str:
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
    btn.setIcon(folder_icon("#4a6fa5", icon_size))
    btn.setIconSize(QSize(icon_size, icon_size))

    _orig_enter = btn.enterEvent
    _orig_leave = btn.leaveEvent

    def _enter(e):
        btn.setIcon(folder_icon("#2d5282", icon_size))
        _orig_enter(e)

    def _leave(e):
        btn.setIcon(folder_icon("#4a6fa5", icon_size))
        _orig_leave(e)

    btn.enterEvent = _enter
    btn.leaveEvent = _leave
