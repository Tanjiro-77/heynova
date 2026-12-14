"""System tray icon and menu for HeyNova."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget


def _load_tray_icon(assets_dir: Path) -> QIcon:
    for name in ("logo.ico", "main_logo.png", "logo.png"):
        candidate = assets_dir / name
        if candidate.exists():
            return QIcon(str(candidate))
    root_logo = assets_dir.parent / "main_logo.png"
    if root_logo.exists():
        return QIcon(str(root_logo))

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
    parent_window: QWidget,
    assets_dir: Path,
    on_show=None,
    on_standby=None,
    on_type_command=None,
    on_dashboard=None,
    on_settings=None,
    on_system_check=None,
    on_check_updates=None,
    on_exit=None,
) -> QSystemTrayIcon:
    """Create and show the HeyNova system tray icon."""
    tray = QSystemTrayIcon(_load_tray_icon(assets_dir), app)
    tray.setToolTip("HeyNova (Listening for 'Hey Nova')")

    menu = QMenu(parent_window)
    tray._context_menu = menu  # keep explicit Python ref for Qt tray lifetime
    if on_show is not None:
        show_action = QAction("Wake / Show HeyNova", menu)
        show_action.triggered.connect(lambda _=False, cb=on_show: cb())
        menu.addAction(show_action)
    else:
        toggle_action = QAction("Show / Hide Cockpit", menu)
        toggle_action.triggered.connect(lambda: parent_window.setVisible(not parent_window.isVisible()))
        menu.addAction(toggle_action)

    if on_standby is not None:
        sleep_action = QAction("Sleep (Wake with 'Hey Nova')", menu)
        sleep_action.triggered.connect(lambda _=False, cb=on_standby: cb())
        menu.addAction(sleep_action)

    if on_type_command is not None:
        type_action = QAction("Type Command / Ask Nova...", menu)
        type_action.triggered.connect(lambda _=False, cb=on_type_command: cb())
        menu.addAction(type_action)

    if on_dashboard is not None:
        dash_action = QAction("Dashboard (Tasks, Habits, Notes)...", menu)
        dash_action.triggered.connect(lambda _=False, cb=on_dashboard: cb())
        menu.addAction(dash_action)

    if on_settings is not None:
        settings_action = QAction("Settings...", menu)
        settings_action.triggered.connect(lambda _=False, cb=on_settings: cb())
        menu.addAction(settings_action)

    if on_system_check is not None:
        check_action = QAction("System Check...", menu)
        check_action.triggered.connect(lambda _=False, cb=on_system_check: cb())
        menu.addAction(check_action)

    if on_check_updates is not None:
        upd_action = QAction("Check for Updates...", menu)
        upd_action.triggered.connect(lambda _=False, cb=on_check_updates: cb())
        menu.addAction(upd_action)

    menu.addSeparator()

    quit_action = QAction("Exit Completely", menu)
    quit_cb = on_exit or app.quit
    quit_action.triggered.connect(lambda _=False, cb=quit_cb: cb())
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.show()
    return tray
