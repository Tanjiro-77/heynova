"""Unified Apple-clean light theme (matching onboarding) + shared widgets for HeyNova."""

from __future__ import annotations

import ctypes

from PySide6.QtWidgets import QWidget

APPLE_LIGHT_QSS = """
QDialog, QMessageBox, QInputDialog {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: 'Segoe UI Variable', 'Segoe UI';
    font-size: 12.5px;
}

QWidget {
    color: #0F172A;
    font-family: 'Segoe UI Variable', 'Segoe UI';
}

QLabel {
    color: #0F172A;
    background: transparent;
}

QFrame#CardPanel {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 16px;
}

QLineEdit, QComboBox, QListWidget, QTextEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 11px;
    padding: 7px 10px;
    selection-background-color: #18181B;
    selection-color: #FFFFFF;
}

QLineEdit:focus, QComboBox:focus, QListWidget:focus {
    border: 1.5px solid #18181B;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    selection-background-color: #18181B;
    selection-color: #FFFFFF;
    border-radius: 8px;
    padding: 4px;
}

QPushButton {
    background-color: #F1F5F9;
    color: #0F172A;
    border: 1px solid #E2E8F0;
    border-radius: 14px;
    padding: 7px 15px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #E2E8F0;
}

QPushButton#PrimaryBtn {
    background-color: #18181B;
    color: #FFFFFF;
    border: none;
    border-radius: 17px;
    padding: 8px 20px;
    font-weight: 600;
}

QPushButton#PrimaryBtn:hover {
    background-color: #27272A;
}

QSlider::groove:horizontal {
    height: 5px;
    background: #E2E8F0;
    border-radius: 2.5px;
}

QSlider::sub-page:horizontal {
    background: #18181B;
    border-radius: 2.5px;
}

QSlider::handle:horizontal {
    background: #FFFFFF;
    border: 2px solid #18181B;
    width: 15px;
    height: 15px;
    margin: -6px 0;
    border-radius: 8px;
}

QTabWidget::pane {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 16px;
    padding: 10px;
}

QTabBar::tab {
    background-color: #E2E8F0;
    color: #475569;
    border: none;
    border-radius: 12px;
    padding: 7px 14px;
    margin-right: 6px;
    margin-bottom: 6px;
    font-weight: 500;
}

QTabBar::tab:selected {
    background-color: #18181B;
    color: #FFFFFF;
    font-weight: 600;
}

QTabBar::tab:hover:!selected {
    background-color: #CBD5E1;
    color: #0F172A;
}

QListWidget {
    background-color: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 4px;
}

QListWidget::item {
    padding: 8px 10px;
    border-radius: 8px;
    margin: 2px 0;
}

QListWidget::item:selected {
    background-color: #18181B;
    color: #FFFFFF;
}

QListWidget::item:hover:!selected {
    background-color: #E2E8F0;
}

QMenu {
    background-color: #090B10;
    color: #F8FAFC;
    border: 1px solid rgba(255, 255, 255, 34);
    border-radius: 14px;
    padding: 6px;
}

QMenu::item {
    padding: 7px 18px 7px 14px;
    border-radius: 8px;
}

QMenu::item:selected {
    background-color: rgba(255, 255, 255, 28);
    color: #FFFFFF;
}

QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 22);
    margin: 5px 8px;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 4px 2px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QToolTip {
    background-color: #090B10;
    color: #F8FAFC;
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 11px;
}
"""

# Backward-compatible alias
APPLE_DARK_QSS = APPLE_LIGHT_QSS


def enable_dark_titlebar(widget: QWidget) -> None:
    """Keep native light titlebar matching the clean white Apple UI."""
    try:
        hwnd = int(widget.winId())
        val = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)
        )
    except Exception:
        pass
