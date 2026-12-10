#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""Design-Tokens (hell/dunkel) und globales Stylesheet für die PyQt6-Oberfläche.

Die Farben stehen als Modul-Variablen (BG, TEXT, ACCENT, …) bereit und ändern sich,
wenn ``apply_theme()`` aufgerufen wird. Deshalb im restlichen Code immer zur Laufzeit
lesen (``from .. import theme as th`` und ``th.TEXT3``) – nie mit
``from theme import TEXT3``, das den Wert beim Import einfriert.
Feste Farbwerte ausserhalb dieser Datei sind nicht erlaubt (siehe tests/test_theme.py).
"""
from __future__ import annotations

FONT = "'JetBrains Mono', 'Fira Code', 'Ubuntu Mono', 'DejaVu Sans Mono', monospace"

LIGHT = {
    "BG": "#f5f4f0",
    "BG2": "#ffffff",
    "BG3": "#eceae4",
    "BORDER": "#d8d5ce",
    "BORDER2": "#c0bdb5",
    "TEXT": "#111110",
    "TEXT2": "#2d2c2a",
    "TEXT3": "#595754",
    "TEXT4": "#9a9894",
    "MUTED": "#6b6a66",
    "ACCENT": "#b91c1c",
    "ACCENT_HOVER": "#991b1b",
    "ACCENT_DIM": "#fee2e2",
    "ACCENT_TEXT": "#ffffff",
    "DANGER": "#b91c1c",
    "DANGER_BG": "#fee2e2",
    "WARN": "#92400e",
    "OK": "#15803d",
    "OK_TEXT": "#166534",
    "TERMINAL_BG": "#ffffff",
    "TERMINAL_FG": "#166534",
    "TERMINAL_NEUTRAL": "#595754",
    "SEL_BG": "#b4530940",
    "ICON": "#4a6fa5",
    "ICON_HOVER": "#2d5282",
    "AMBER": "#b45309",
    "AMBER_BG": "#fef3c7",
    "AMBER_BORDER": "#fcd34d",
    "AMBER_TEXT": "#92400e",
    "OK_BTN": "#15803d",
    "SKIP_BG": "#eceae4",
    "SKIP_TEXT": "#595754",
    "SKIP_BORDER": "#c0bdb5",
    "LOG_BG": "#ffffff",
    "LOG_OK": "#166534",
    "LOG_LINE_OK": "#166534",
    "PILL_BG": "#1e1e1e",
    "PILL_HEAD_FG": "#8a8a85",
    "PILL_OK_BG": "#1e3a1e",
    "PILL_OK_FG": "#58c05c",
    "PILL_ERR_BG": "#3a1e1e",
    "PILL_ERR_FG": "#ff7a70",
    "PILL_WARN_BG": "#2a2a1e",
    "PILL_WARN_FG": "#ffc107",
    "ACCENT_FG": "#b91c1c",
    "AMBER_BTN": "#b45309",
    "SUM_OK": "#15803d",
    "SUM_WARN": "#92400e",
    "SUM_ERR": "#b91c1c",
}

DARK = {
    "BG": "#1b1c1f",
    "BG2": "#25262a",
    "BG3": "#2f3035",
    "BORDER": "#3a3b41",
    "BORDER2": "#4d4e56",
    "TEXT": "#e8e6e1",
    "TEXT2": "#d3d1cb",
    "TEXT3": "#a6a49e",
    "TEXT4": "#7a7872",
    "MUTED": "#9b9993",
    "ACCENT": "#b8272e",
    "ACCENT_HOVER": "#cc3138",
    "ACCENT_DIM": "#4a2327",
    "ACCENT_TEXT": "#ffffff",
    "DANGER": "#f06262",
    "DANGER_BG": "#4a2327",
    "WARN": "#fbbf24",
    "OK": "#4ade80",
    "OK_TEXT": "#4ade80",
    "TERMINAL_BG": "#141517",
    "TERMINAL_FG": "#4ade80",
    "TERMINAL_NEUTRAL": "#a6a49e",
    "SEL_BG": "#5a2a2e",
    "ICON": "#7da2d6",
    "ICON_HOVER": "#a9c4ea",
    "AMBER": "#f59e0b",
    "AMBER_BG": "#3a2f12",
    "AMBER_BORDER": "#6b5514",
    "AMBER_TEXT": "#fcd34d",
    "OK_BTN": "#15803d",
    "SKIP_BG": "#2f3035",
    "SKIP_TEXT": "#a6a49e",
    "SKIP_BORDER": "#4d4e56",
    "LOG_BG": "#141517",
    "LOG_OK": "#4ade80",
    "LOG_LINE_OK": "#4ade80",
    "PILL_BG": "#1e1e1e",
    "PILL_HEAD_FG": "#8a8a85",
    "PILL_OK_BG": "#1e3a1e",
    "PILL_OK_FG": "#58c05c",
    "PILL_ERR_BG": "#3a1e1e",
    "PILL_ERR_FG": "#ff7a70",
    "PILL_WARN_BG": "#2a2a1e",
    "PILL_WARN_FG": "#ffc107",
    "ACCENT_FG": "#f0787c",
    "AMBER_BTN": "#b45309",
    "SUM_OK": "#4ade80",
    "SUM_WARN": "#fbbf24",
    "SUM_ERR": "#f87171",
}

THEMES = {"light": LIGHT, "dark": DARK}
PREFERENCES = ("auto", "light", "dark")      # "auto" folgt dem Desktop

# Aktuelle Werte als Modul-Variablen (Standard: hell). apply_theme() überschreibt sie.
CURRENT = "light"
globals().update(LIGHT)

_STYLE_TEMPLATE = """
QMainWindow {{ background-color: {BG}; }}
QWidget {{ color: {TEXT}; font-family: {FONT}; background-color: transparent; }}
QMainWindow > QWidget {{ background-color: {BG}; }}
QLabel {{ background-color: transparent; }}
QToolTip {{
    color: {TEXT};
    background-color: {BG2};
    border: 1px solid {BORDER2};
    padding: 4px 6px;
    font-size: 12px;
}}
QTabWidget::pane {{ border: 1px solid {BORDER}; background-color: {BG}; border-radius: 8px; }}
QTabBar::tab {{ background-color: {BG3}; color: {TEXT3}; padding: 10px 22px; border: none;
    font-size: 11px; font-weight: bold; letter-spacing: 1px; }}
QTabBar::tab:selected {{ background-color: {BG}; color: {ACCENT_FG}; border-top: 2px solid {ACCENT}; }}
QTabBar::tab:hover:!selected {{ color: {TEXT2}; background-color: {BG2}; }}
QPushButton {{ background-color: {BG3}; color: {TEXT2}; border: 1px solid {BORDER2};
    border-radius: 6px; padding: 10px 18px; font-size: 12px; font-weight: bold;
    letter-spacing: 0.5px; font-family: {FONT}; }}
QPushButton:hover {{ color: {ACCENT_FG}; background-color: {BG2}; }}
QPushButton:pressed {{ background-color: {ACCENT}; color: {ACCENT_TEXT}; }}
QPushButton:disabled {{ background-color: {BG3}; color: {TEXT4}; border-color: {BORDER}; }}
QPushButton#danger {{ border-color: {DANGER}; color: {DANGER}; background-color: {BG3}; }}
QPushButton#danger:hover {{ background-color: {DANGER_BG}; }}
QPushButton#accent {{ background-color: {ACCENT}; color: {ACCENT_TEXT}; border: none; font-weight: bold; }}
QPushButton#accent:hover {{ background-color: {ACCENT_HOVER}; }}
QPushButton#accent:disabled {{ background-color: {ACCENT_DIM}; color: {TEXT4}; }}
QPushButton#update {{ background-color: {BG2}; color: {ACCENT_FG}; border: 1px solid {ACCENT}; font-weight: bold; }}
QPushButton#update:hover {{ background-color: {ACCENT_DIM}; }}
QPushButton#update:disabled {{ background-color: {BG3}; color: {TEXT4}; border-color: {BORDER}; }}
QTextEdit {{ background-color: {TERMINAL_BG}; color: {TERMINAL_FG}; border: 1px solid {BORDER};
    border-radius: 6px; padding: 12px; font-family: {FONT}; font-size: 12px;
    selection-background-color: {SEL_BG}; }}
QLineEdit {{ background-color: {BG2}; color: {TEXT}; border: 1px solid {BORDER2};
    border-radius: 6px; padding: 8px 12px; font-size: 12px; font-family: {FONT}; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QSpinBox {{ background-color: {BG2}; color: {TEXT}; border: 1px solid {BORDER2};
    border-radius: 6px; padding: 6px 28px 6px 10px; font-size: 12px; font-family: {FONT}; }}
QSpinBox::up-button {{ width: 20px; border-left: 1px solid {BORDER2};
    border-bottom: 1px solid {BORDER2}; border-top-right-radius: 6px;
    background-color: {BG3}; }}
QSpinBox::down-button {{ width: 20px; border-left: 1px solid {BORDER2};
    border-bottom-right-radius: 6px; background-color: {BG3}; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {ACCENT_DIM}; }}
QSpinBox::up-arrow {{ width: 8px; height: 8px; }}
QSpinBox::down-arrow {{ width: 8px; height: 8px; }}
QProgressBar {{ background-color: {BG3}; border: none; border-radius: 4px; height: 6px; color: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {ACCENT}, stop:1 #00b4d8); border-radius: 4px; }}
QProgressBar#scan_progress {{ background-color: {BG3}; border: 1px solid {BORDER2}; border-radius: 4px; }}
QProgressBar#scan_progress::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {ACCENT}, stop:1 #00b4d8); border-radius: 3px; margin: 1px; }}
QCheckBox {{ color: {TEXT2}; font-size: 12px; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {BORDER2};
    border-radius: 3px; background-color: {BG2}; }}
QCheckBox::indicator:checked {{ background-color: {ACCENT}; border-color: {ACCENT}; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 8px; margin-top: 12px; padding-top: 8px;
    color: {TEXT3}; font-size: 11px; font-weight: bold; letter-spacing: 1.5px;
    background-color: {BG2}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; background-color: {BG2}; }}
QListWidget {{ background-color: {BG2}; border: 1px solid {BORDER}; border-radius: 6px;
    font-size: 12px; font-family: {FONT}; color: {TEXT}; }}
QListWidget::item {{ padding: 6px 10px; border-bottom: 1px solid {BORDER}; }}
QListWidget::item:selected {{ background-color: {ACCENT_DIM}; color: {ACCENT_FG}; }}
QScrollBar:vertical {{ background-color: {BG}; width: 6px; border: none; }}
QScrollBar::handle:vertical {{ background-color: {BORDER2}; border-radius: 3px; min-height: 20px; }}
QScrollBar::handle:vertical:hover {{ background-color: {ACCENT}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QLabel#title {{ color: {ACCENT_FG}; font-size: 17px; font-weight: bold; letter-spacing: 2px; }}
QLabel#subtitle {{ color: {TEXT2}; font-size: 11px; letter-spacing: 3px; }}
QLabel#status_ok   {{ color: {OK}; font-size: 12px; }}
QLabel#status_warn {{ color: {WARN};  font-size: 12px; }}
QLabel#status_err  {{ color: {DANGER}; font-size: 12px; }}
QFrame#card {{ background-color: {BG2}; border: 1px solid {BORDER}; border-radius: 10px; }}
QMessageBox {{ background-color: {BG2}; color: {TEXT}; }}

QComboBox {{
    background-color: {BG2};
    color: {TEXT};
    border: 1px solid {BORDER2};
    border-radius: 6px;
    padding: 6px 32px 6px 10px;
    font-size: 12px;
    font-family: {FONT};
}}
QComboBox:hover {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{
    width: 24px;
    border-left: 1px solid {BORDER2};
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
    background-color: {BG3};
}}
QComboBox::drop-down:hover {{ background-color: {ACCENT_DIM}; }}
QComboBox::down-arrow {{
    width: 10px;
    height: 10px;
}}
QComboBox QAbstractItemView {{
    background-color: {BG2};
    color: {TEXT};
    border: 1px solid {BORDER2};
    border-radius: 0px;
    selection-background-color: {ACCENT_DIM};
    selection-color: {ACCENT_FG};
    outline: none;
    padding: 4px;
}}

QFileDialog {{
    background-color: {BG2};
    color: {TEXT};
}}
QFileDialog QWidget {{
    background-color: {BG2};
    color: {TEXT};
}}
QFileDialog QTreeView, QFileDialog QListView {{
    background-color: {BG2};
    color: {TEXT};
    border: 1px solid {BORDER};
}}
QFileDialog QTreeView::item:selected, QFileDialog QListView::item:selected {{
    background-color: {ACCENT_DIM};
    color: {ACCENT_FG};
}}
QPushButton#browse {{
    font-size: 20px;
    color: {ICON};
    background-color: transparent;
    border: none;
    padding: 0px;
}}
QPushButton#browse:hover {{
    color: {ICON_HOVER};
    background-color: transparent;
}}
QSplitter::handle:vertical {{
    background-color: {BG3};
    border-top: 1px solid {BORDER2};
    border-bottom: 1px solid {BORDER2};
    height: 12px;
    margin: 2px 0px;
    image: none;
}}
QSplitter::handle:vertical:hover {{
    background-color: {ACCENT_DIM};
    border-top: 1px solid {ACCENT};
    border-bottom: 1px solid {ACCENT};
}}
"""

STYLESHEET = ""


def build_stylesheet(name: str = "light") -> str:
    tokens = dict(THEMES[name])
    tokens["FONT"] = FONT
    return _STYLE_TEMPLATE.format(**tokens)


def resolve_theme(preference: str, system_is_dark: bool) -> str:
    """"auto" -> Hell/Dunkel nach Desktop; unbekannte Werte fallen auf "auto" zurück."""
    if preference in ("light", "dark"):
        return preference
    return "dark" if system_is_dark else "light"


def apply_theme(name: str) -> str:
    """Setzt alle Farb-Variablen dieses Moduls und baut das Stylesheet neu auf."""
    global CURRENT, STYLESHEET
    if name not in THEMES:
        name = "light"
    globals().update(THEMES[name])
    CURRENT = name
    STYLESHEET = build_stylesheet(name)
    return name


def system_is_dark(app) -> bool:
    """Fragt den Desktop (Qt >= 6.5: Farbschema; sonst Helligkeit der Fensterfarbe)."""
    try:
        from PyQt6.QtCore import Qt
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        try:
            return app.palette().window().color().lightness() < 128
        except Exception:
            return False


def make_palette(name: str | None = None):
    """QPalette passend zum Theme – für native Dialoge (Datei wählen, Nachrichtenfenster)."""
    from PyQt6.QtGui import QColor, QPalette
    t = THEMES[name or CURRENT]
    p = QPalette()
    for role, key in ((QPalette.ColorRole.Window, "BG"), (QPalette.ColorRole.WindowText, "TEXT"),
                      (QPalette.ColorRole.Base, "BG2"), (QPalette.ColorRole.AlternateBase, "BG3"),
                      (QPalette.ColorRole.Text, "TEXT"), (QPalette.ColorRole.Button, "BG3"),
                      (QPalette.ColorRole.ButtonText, "TEXT"), (QPalette.ColorRole.ToolTipBase, "BG2"),
                      (QPalette.ColorRole.ToolTipText, "TEXT"), (QPalette.ColorRole.PlaceholderText, "TEXT4"),
                      (QPalette.ColorRole.Highlight, "ACCENT"), (QPalette.ColorRole.HighlightedText, "ACCENT_TEXT"),
                      (QPalette.ColorRole.Link, "ACCENT")):
        p.setColor(role, QColor(t[key]))
    return p


def apply_to_app(app, preference: str) -> str:
    """Theme wählen und auf die laufende Anwendung anwenden (Stylesheet + Palette)."""
    name = apply_theme(resolve_theme(preference, system_is_dark(app)))
    app.setStyleSheet(STYLESHEET)
    app.setPalette(make_palette(name))
    return name


apply_theme("light")
