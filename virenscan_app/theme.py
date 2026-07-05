#!/usr/bin/env python3
"""Design-Token und globales Stylesheet für die PyQt6-Oberfläche."""

BG           = "#f5f4f0"
BG2          = "#ffffff"
BG3          = "#eceae4"
BORDER       = "#d8d5ce"
BORDER2      = "#c0bdb5"
TEXT         = "#111110"
TEXT2        = "#2d2c2a"
TEXT3        = "#595754"
TEXT4        = "#9a9894"
ACCENT       = "#b91c1c"
ACCENT_HOVER = "#991b1b"
ACCENT_DIM   = "#fee2e2"
ACCENT_TEXT  = "#ffffff"
DANGER       = "#b91c1c"
DANGER_BG    = "#fee2e2"
WARN         = "#92400e"
TERMINAL_BG  = "#ffffff"
TERMINAL_FG  = "#166534"
TERMINAL_NEUTRAL = "#595754"
SEL_BG       = "#b4530940"
FONT = "'JetBrains Mono', 'Fira Code', 'Ubuntu Mono', 'DejaVu Sans Mono', monospace"

STYLESHEET = f"""
QMainWindow {{ background-color: {BG}; }}
QWidget {{ color: {TEXT}; font-family: {FONT}; background-color: transparent; }}
QMainWindow > QWidget {{ background-color: {BG}; }}
QLabel {{ background-color: transparent; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background-color: {BG}; border-radius: 8px; }}
QTabBar::tab {{ background-color: {BG3}; color: {TEXT3}; padding: 10px 22px; border: none;
    font-size: 11px; font-weight: bold; letter-spacing: 1px; }}
QTabBar::tab:selected {{ background-color: {BG}; color: {ACCENT}; border-top: 2px solid {ACCENT}; }}
QTabBar::tab:hover:!selected {{ color: {TEXT2}; background-color: {BG2}; }}
QPushButton {{ background-color: {BG3}; color: {TEXT2}; border: 1px solid {BORDER2};
    border-radius: 6px; padding: 10px 18px; font-size: 12px; font-weight: bold;
    letter-spacing: 0.5px; font-family: {FONT}; }}
QPushButton:hover {{ color: {ACCENT}; background-color: {BG2}; }}
QPushButton:pressed {{ background-color: {ACCENT}; color: {ACCENT_TEXT}; }}
QPushButton:disabled {{ background-color: {BG3}; color: {TEXT4}; border-color: {BORDER}; }}
QPushButton#danger {{ border-color: {DANGER}; color: {DANGER}; background-color: {BG3}; }}
QPushButton#danger:hover {{ background-color: {DANGER_BG}; }}
QPushButton#accent {{ background-color: {ACCENT}; color: {ACCENT_TEXT}; border: none; font-weight: bold; }}
QPushButton#accent:hover {{ background-color: {ACCENT_HOVER}; }}
QPushButton#accent:disabled {{ background-color: {ACCENT_DIM}; color: {TEXT4}; }}
QPushButton#update {{ background-color: {BG2}; color: {ACCENT}; border: 1px solid {ACCENT}; font-weight: bold; }}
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
QListWidget::item:selected {{ background-color: {ACCENT_DIM}; color: {ACCENT}; }}
QScrollBar:vertical {{ background-color: {BG}; width: 6px; border: none; }}
QScrollBar::handle:vertical {{ background-color: {BORDER2}; border-radius: 3px; min-height: 20px; }}
QScrollBar::handle:vertical:hover {{ background-color: {ACCENT}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QLabel#title {{ color: {ACCENT}; font-size: 17px; font-weight: bold; letter-spacing: 2px; }}
QLabel#subtitle {{ color: {TEXT2}; font-size: 11px; letter-spacing: 3px; }}
QLabel#status_ok   {{ color: #16a34a; font-size: 12px; }}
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
    selection-color: {ACCENT};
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
    color: {ACCENT};
}}
QPushButton#browse {{
    font-size: 20px;
    color: #4a6fa5;
    background-color: transparent;
    border: none;
    padding: 0px;
}}
QPushButton#browse:hover {{
    color: #2d5282;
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
