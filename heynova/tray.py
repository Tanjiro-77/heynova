"""System tray icon and menu for HeyNova."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from heynova.pill import FloatingPill


def _load_tray_icon(assets_dir: Path) -> QIcon:
    for name in ("logo.ico", "logo.png"):
        candidate = assets_dir / name
        if candidate.exists():
            return QIcon(str(candidate))

    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#0EA5E9"))
    painter.setPen(QColor("#0284C7"))
    painter.drawEllipse(6, 6, 52, 52)
    painter.end()
    return QIcon(pixmap)


def create_tray(
    app: QApplication,
    pill: FloatingPill,
    assets_dir: Path,
    on_show=None,
    on_standby=None,
    on_type_command=None,
    on_dashboard=None,
    on_settings=None,
    on_system_check=None,
    on_exit=None,
) -> QSystemTrayIcon:
    """Create and show the HeyNova system tray icon."""
    tray = QSystemTrayIcon(_load_tray_icon(assets_dir), app)
    tray.setToolTip("HeyNova (Listening for 'Hey Nova')")

    menu = QMenu(pill)
    tray._context_menu = menu  # keep explicit Python ref for Qt tray lifetime
    if on_show is not None:
        show_action = QAction("Wake / Show HeyNova", menu)
        show_action.triggered.connect(on_show)
        menu.addAction(show_action)
    else:
        toggle_action = QAction("Show / Hide Pill", menu)
        toggle_action.triggered.connect(lambda: pill.setVisible(not pill.isVisible()))
        menu.addAction(toggle_action)

    if on_standby is not None:
        sleep_action = QAction("Sleep (Wake with 'Hey Nova')", menu)
        sleep_action.triggered.connect(on_standby)
        menu.addAction(sleep_action)

    if on_type_command is not None:
        type_action = QAction("Type Command / Ask Nova...", menu)
        type_action.triggered.connect(on_type_command)
        menu.addAction(type_action)

    if on_dashboard is not None:
        dash_action = QAction("Dashboard (Tasks, Habits, Notes)...", menu)
        dash_action.triggered.connect(on_dashboard)
        menu.addAction(dash_action)

    if on_settings is not None:
        settings_action = QAction("Settings...", menu)
        settings_action.triggered.connect(on_settings)
        menu.addAction(settings_action)

    if on_system_check is not None:
        check_action = QAction("System Check...", menu)
        check_action.triggered.connect(on_system_check)
        menu.addAction(check_action)

    menu.addSeparator()

    quit_action = QAction("Exit Completely", menu)
    quit_action.triggered.connect(on_exit or app.quit)
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.show()
    return tray
