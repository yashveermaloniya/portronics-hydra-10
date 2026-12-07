"""Colour tokens, fonts and the Qt stylesheet for the Hydra 10 RGB GUI."""

from __future__ import annotations

from string import Template

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#1A1A1C",
        "panel": "#232326",
        "panel2": "#2A2A2E",
        "border": "#34343A",
        "text": "#F2F2F4",
        "muted": "#9A9AA5",
        "accent": "#A855F7",
        "accent_soft": "#C4B5FD",
        "accent_text": "#FFFFFF",
        "pill_active": "#A855F7",
        "pill_active_text": "#FFFFFF",
        "ok": "#3DDC84",
        "warn": "#F5A524",
        "danger": "#FF5C5C",
        "input": "#1F1F22",
        "hover": "#303036",
        "selection": "#3A2F66",
        "glow": "#8B5CF6",
        "shadow": "#000000",
        "cap": "#1F1F22",
        "cap_border": "#3C3C44",
        "cap_text": "#F2F2F4",
    },
    "light": {
        "bg": "#ECEBF0",
        "panel": "#F5F4F8",
        "panel2": "#EAE9F0",
        "border": "#D6D4E0",
        "text": "#23222B",
        "muted": "#636172",
        "accent": "#8B5CF6",
        "accent_soft": "#A78BFA",
        "accent_text": "#FFFFFF",
        "pill_active": "#8B5CF6",
        "pill_active_text": "#FFFFFF",
        "ok": "#22A06B",
        "warn": "#D97706",
        "danger": "#E5484D",
        "input": "#EFEFF4",
        "hover": "#E3E1EC",
        "selection": "#E9E3FA",
        "glow": "#9F7AEA",
        "shadow": "#ABA9B8",
        "cap": "#F2F1F6",
        "cap_border": "#CECCD8",
        "cap_text": "#252430",
    },
}

_QSS = Template(
    """
* {
    font-family: "Bahnschrift", "Segoe UI Variable", "Segoe UI", sans-serif;
    outline: none;
}
QWidget {
    background: $bg;
    color: $text;
    font-size: 13px;
}
QMainWindow, QDialog { background: $bg; }
QLabel { background: transparent; }
#TopBar {
    background: $bg;
    border-bottom: 0;
}
#StatusStrip {
    background: $bg;
    border-top: 1px solid $border;
}
#Footer {
    background: $bg;
    border-top: 1px solid $border;
}
#Divider {
    background: $border;
    border: none;
}
#Card {
    background: $panel;
    border: 1px solid $border;
    border-radius: 10px;
}
#Card QLabel { background: transparent; }
#TransparentContainer { background: transparent; border: none; }
#Muted { color: $muted; }
#Faint { color: $muted; font-size: 12px; }
#SectionTitle { font-size: 14px; font-weight: 600; }
#PageTitle { font-size: 20px; font-weight: 700; }
#DeviceName { font-size: 13px; font-weight: 600; }
#Mono { font-family: "Cascadia Mono", "Consolas", monospace; font-size: 12px; color: $muted; }
#Value { font-size: 13px; color: $text; }
#Chip {
    background: $panel2;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 2px 9px;
    font-size: 11px;
    color: $muted;
}
#Chip[state="live"] { color: $ok; border-color: $ok; }
#Banner {
    background: $panel;
    border: 1px solid $warn;
    border-radius: 8px;
}

QPushButton {
    background: $panel2;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 7px 12px;
}
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $selection; }
QPushButton:disabled { color: $muted; background: $panel; border-color: $border; }

QPushButton[role="primary"] {
    background: $accent;
    color: $accent_text;
    border: 1px solid $accent;
    font-weight: 600;
    padding: 9px 16px;
}
QPushButton[role="primary"]:hover { background: $accent_soft; border-color: $accent_soft; }
QPushButton[role="primary"]:disabled { background: $panel2; color: $muted; border-color: $border; }

QPushButton[role="ghost"] {
    background: transparent;
    border: 1px solid $border;
}
QPushButton[role="ghost"]:hover { background: $hover; }
QPushButton[role="ghost"]:disabled { color: $muted; }

QPushButton[role="danger"] {
    background: transparent;
    color: $danger;
    border: 1px solid $danger;
    font-weight: 600;
}
QPushButton[role="danger"]:hover { background: rgba(255, 92, 92, 30); }
QPushButton[role="danger"]:disabled { color: $muted; border-color: $border; background: transparent; }

QPushButton[role="link"] {
    background: transparent;
    border: none;
    padding: 0 2px;
    color: $accent;
    font-size: 11px;
    text-decoration: underline;
}
QPushButton[role="link"]:hover { color: $accent_soft; }

QPushButton[role="pill"] {
    background: transparent;
    color: $muted;
    border: 1px solid transparent;
    border-radius: 16px;
    padding: 7px 18px;
    font-weight: 600;
}
QPushButton[role="pill"]:hover { background: $hover; color: $text; }
QPushButton[role="pill"]:checked {
    background: $pill_active;
    color: $pill_active_text;
    border-color: $pill_active;
}
QPushButton[role="pill"]:checked:hover { background: $pill_active; color: $pill_active_text; }
QPushButton[role="pill"]:disabled { color: $muted; background: transparent; }
QPushButton[role="pill"][unsupported="true"] { color: $muted; }
QPushButton[role="pill"][unsupported="true"]:checked { color: $muted; }

QPushButton[role="subtab"] {
    background: transparent;
    color: $muted;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px 11px;
    font-weight: 600;
    font-size: 11px;
}
QPushButton[role="subtab"]:hover { background: $hover; color: $text; }
QPushButton[role="subtab"]:checked { background: $selection; color: $text; border-color: $border; }

QPushButton[role="mode"] {
    text-align: left;
    background: $panel2;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
}
QPushButton[role="mode"]:hover { background: $hover; }
QPushButton[role="mode"]:checked {
    background: $pill_active;
    color: $pill_active_text;
    border-color: $pill_active;
    font-weight: 600;
}
QPushButton[role="mode"]:checked:hover {
    background: $pill_active;
    color: $pill_active_text;
}

QPushButton[role="swatch"] {
    border: 1px solid $border;
    border-radius: 6px;
    padding: 0;
}
QPushButton[role="swatch"]:hover { border-color: $text; }

QPushButton[role="icon"] {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px;
    font-size: 15px;
}
QPushButton[role="icon"]:hover { background: $hover; border-color: $border; }
QPushButton[role="icon"]:disabled { color: $muted; background: transparent; }

QPushButton[role="nav"] {
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 8px 10px;
    color: $muted;
    font-weight: 600;
}
QPushButton[role="nav"]:hover { background: $hover; color: $text; }
QPushButton[role="nav"]:checked { background: $selection; color: $text; border-color: $border; }

QLineEdit, QSpinBox, QComboBox {
    background: $input;
    color: $text;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 5px 8px;
    selection-background-color: $accent;
}
QSpinBox { padding-right: 18px; }
QSpinBox[compact="true"] { padding: 4px 8px; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    background: $panel;
    border: 1px solid $border;
    selection-background-color: $accent;
    selection-color: $accent_text;
    padding: 4px;
}
QCheckBox { background: transparent; spacing: 7px; }
QCheckBox::indicator {
    width: 15px; height: 15px;
    border: 1px solid $border;
    border-radius: 4px;
    background: $input;
}
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }

QSlider::groove:horizontal {
    height: 4px;
    background: $border;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -6px 0;
    border-radius: 8px;
    background: #FFFFFF;
    border: 2px solid $accent;
}
QSlider::handle:horizontal:hover { background: $accent_soft; border-color: $accent; }
QSlider::handle:horizontal:pressed { background: $accent; }
QSlider::groove:vertical { width: 4px; background: $border; border-radius: 2px; }
QSlider::add-page:vertical { background: $accent; border-radius: 2px; }
QSlider::handle:vertical { height: 12px; margin: 0 -6px; border-radius: 8px; background: #FFFFFF; border: 2px solid $accent; }

QListWidget {
    background: $input;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 3px;
}
QListWidget::item { padding: 7px 8px; border-radius: 6px; }
QListWidget::item:hover { background: $hover; }
QListWidget::item:selected { background: $selection; color: $text; }

QMenu {
    background: $panel;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item { padding: 6px 22px 6px 12px; border-radius: 5px; }
QMenu::item:selected { background: $accent; color: $accent_text; }

QProgressBar {
    background: $input;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background: $accent; border-radius: 4px; }

QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border; min-width: 24px; border-radius: 5px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

QToolTip {
    background: $panel;
    color: $text;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 5px 7px;
}
"""
)


def palette(name: str) -> dict[str, str]:
    return PALETTES.get(name, PALETTES["dark"])


def stylesheet(name: str) -> str:
    return _QSS.substitute(palette(name))


def apply_theme(app: QApplication, name: str) -> dict[str, str]:
    """Apply the stylesheet and a matching Qt palette. Returns the token dict."""
    p = palette(name)
    app.setStyleSheet(stylesheet(name))

    qp = QPalette()
    qp.setColor(QPalette.Window, QColor(p["bg"]))
    qp.setColor(QPalette.WindowText, QColor(p["text"]))
    qp.setColor(QPalette.Base, QColor(p["input"]))
    qp.setColor(QPalette.AlternateBase, QColor(p["panel"]))
    qp.setColor(QPalette.Text, QColor(p["text"]))
    qp.setColor(QPalette.Button, QColor(p["panel2"]))
    qp.setColor(QPalette.ButtonText, QColor(p["text"]))
    qp.setColor(QPalette.Highlight, QColor(p["accent"]))
    qp.setColor(QPalette.HighlightedText, QColor(p["accent_text"]))
    qp.setColor(QPalette.ToolTipBase, QColor(p["panel"]))
    qp.setColor(QPalette.ToolTipText, QColor(p["text"]))
    qp.setColor(QPalette.PlaceholderText, QColor(p["muted"]))
    app.setPalette(qp)
    return p


def app_font() -> QFont:
    font = QFont("Bahnschrift", 10)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font
