"""Unified Apple/Studio Light & Obsidian Dark theme system + shared UI helpers for HeyNova."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QPainterPath, QRegion
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

_ACTIVE_THEME_MODE: str = "system"


def detect_windows_dark_mode() -> bool:
    """Return True if Windows apps are configured to use Dark Mode."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return int(val) == 0
    except Exception:
        return False


def resolve_theme(mode: str | None = None) -> str:
    """Resolve 'system' | 'light' | 'dark' into concrete 'light' or 'dark'."""
    m = (mode if mode is not None else _ACTIVE_THEME_MODE).strip().lower()
    if m == "dark":
        return "dark"
    if m == "light":
        return "light"
    return "dark" if detect_windows_dark_mode() else "light"


def is_dark_theme(mode: str | None = None) -> bool:
    return resolve_theme(mode) == "dark"


def get_active_theme_mode() -> str:
    return _ACTIVE_THEME_MODE


def get_theme_tokens(mode: str | None = None) -> dict[str, str]:
    """Semantic palette tokens for both Studio Light and Obsidian Dark."""
    if is_dark_theme(mode):
        return {
            "mode": "dark",
            "bg": "#07090F",
            "bg_alt": "#0D111A",
            "card": "#0F1422",
            "card_soft": "#161E31",
            "hover": "#1D2842",
            "border": "#23304A",
            "border_strong": "#334669",
            "text": "#F8FAFC",
            "text_body": "#CBD5E1",
            "text_muted": "#94A3B8",
            "text_dim": "#64748B",
            "primary_bg": "#38BDF8",
            "primary_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #38BDF8, stop:1 #6366F1)",
            "primary_fg": "#040812",
            "primary_hover": "#7DD3FC",
            "primary_hover_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #7DD3FC, stop:1 #818CF8)",
            "primary_pressed": "#0EA5E9",
            "soft_bg": "#152238",
            "soft_fg": "#E0F2FE",
            "soft_border": "#263B5E",
            "soft_hover": "#1E304F",
            "danger_bg": "#2B1119",
            "danger_fg": "#FCA5A5",
            "danger_border": "#612132",
            "danger_hover": "#401824",
            "accent": "#38BDF8",
            "accent_soft": "#0E2942",
            "success_fg": "#34D399",
            "success_bg": "#0B2922",
            "success_border": "#175242",
            "warn_fg": "#FBBF24",
            "warn_bg": "#2A1E0A",
            "warn_border": "#593F12",
            "keycap_bg": "#192236",
            "keycap_border": "#334463",
            "sel_bg": "#2563EB",
            "sel_fg": "#FFFFFF",
            "scroll_handle": "#334155",
            "scroll_hover": "#475569",
            "preview_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0C1A30, stop:0.55 #121B2E, stop:1 #161828)",
            "preview_border": "#2B4366",
        }
    return {
        "mode": "light",
        "bg": "#F2F6FC",
        "bg_alt": "#EBF0F8",
        "card": "#FFFFFF",
        "card_soft": "#F7F9FD",
        "hover": "#EAEFF8",
        "border": "#DFE6F2",
        "border_strong": "#C7D2E3",
        "text": "#0B1220",
        "text_body": "#334155",
        "text_muted": "#64748B",
        "text_dim": "#94A3B8",
        "primary_bg": "#0F172A",
        "primary_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0F172A, stop:1 #1E293B)",
        "primary_fg": "#FFFFFF",
        "primary_hover": "#1E293B",
        "primary_hover_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1E293B, stop:1 #334155)",
        "primary_pressed": "#020617",
        "soft_bg": "#EEF3FF",
        "soft_fg": "#1E293B",
        "soft_border": "#D8E2FA",
        "soft_hover": "#E1E9FE",
        "danger_bg": "#FEF2F2",
        "danger_fg": "#DC2626",
        "danger_border": "#FECACA",
        "danger_hover": "#FEE2E2",
        "accent": "#0284C7",
        "accent_soft": "#EFF6FF",
        "success_fg": "#059669",
        "success_bg": "#ECFDF5",
        "success_border": "#A7F3D0",
        "warn_fg": "#B45309",
        "warn_bg": "#FFFBEB",
        "warn_border": "#FDE68A",
        "keycap_bg": "#F1F5F9",
        "keycap_border": "#CBD5E1",
        "sel_bg": "#0F172A",
        "sel_fg": "#FFFFFF",
        "scroll_handle": "#CBD5E1",
        "scroll_hover": "#94A3B8",
        "preview_grad": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #D6E9FC, stop:0.55 #EDF5FD, stop:1 #FFFFFF)",
        "preview_border": "#D1E2FA",
    }


def get_qss(mode: str | None = None) -> str:
    """Build full semantic QSS for either Light or Dark theme."""
    t = get_theme_tokens(mode)
    return f"""
QDialog, QMessageBox, QInputDialog {{
    background-color: {t['bg']};
    color: {t['text']};
    font-family: 'Segoe UI Variable', 'Segoe UI';
    font-size: 12.5px;
}}

QWidget {{
    color: {t['text']};
    font-family: 'Segoe UI Variable', 'Segoe UI';
}}

QLabel {{
    color: {t['text']};
    background: transparent;
}}

QLabel#HeaderTitle {{
    color: {t['text']};
    font-size: 20px;
    font-weight: 800;
}}

QLabel#HeaderSub, QLabel#MutedLabel {{
    color: {t['text_muted']};
    font-size: 12px;
}}

QLabel#BodyText {{
    color: {t['text_body']};
    font-size: 12px;
}}

QLabel#SectionTitle {{
    color: {t['text_muted']};
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.5px;
}}

QLabel#CardTitle {{
    color: {t['text']};
    font-size: 13.5px;
    font-weight: 700;
}}

QLabel#BadgeChip {{
    background-color: {t['card_soft']};
    color: {t['text_body']};
    border: 1px solid {t['border']};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}}

QLabel#SuccessBadge {{
    background-color: {t['success_bg']};
    color: {t['success_fg']};
    border: 1px solid {t['success_border']};
    border-radius: 9px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel#WarnBadge {{
    background-color: {t['warn_bg']};
    color: {t['warn_fg']};
    border: 1px solid {t['warn_border']};
    border-radius: 9px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel#EmptyState {{
    color: {t['text_muted']};
    background-color: {t['card_soft']};
    border: 1px dashed {t['border_strong']};
    border-radius: 12px;
    padding: 18px 14px;
    font-size: 12px;
}}

QFrame#CardPanel {{
    background-color: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 18px;
}}

QFrame#SubCard {{
    background-color: {t['card_soft']};
    border: 1px solid {t['border']};
    border-radius: 13px;
}}

QFrame#SidebarRail {{
    background-color: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 18px;
}}

QFrame#PreviewPanel {{
    background: {t['preview_grad']};
    border: 1px solid {t['preview_border']};
    border-radius: 18px;
}}

QSplitter::handle {{
    background-color: {t['border']};
    width: 2px;
    border-radius: 1px;
}}

QLineEdit, QComboBox, QListWidget, QTextEdit, QPlainTextEdit {{
    background-color: {t['card']};
    color: {t['text']};
    border: 1px solid {t['border_strong']};
    border-radius: 11px;
    padding: 7px 11px;
    selection-background-color: {t['sel_bg']};
    selection-color: {t['sel_fg']};
}}

QLineEdit:hover, QComboBox:hover, QTextEdit:hover {{
    border-color: {t['text_muted']};
}}

QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 1.5px solid {t['accent']};
}}

QComboBox {{
    padding-right: 28px;
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    border: none;
    width: 24px;
    background: transparent;
}}

QComboBox::down-arrow {{
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {t['text_muted']};
    margin-right: 6px;
}}

QComboBox QAbstractItemView {{
    background-color: {t['card']};
    color: {t['text']};
    border: 1px solid {t['border_strong']};
    selection-background-color: {t['sel_bg']};
    selection-color: {t['sel_fg']};
    border-radius: 10px;
    padding: 4px;
    outline: none;
}}

QPushButton {{
    background-color: {t['card_soft']};
    color: {t['text']};
    border: 1px solid {t['border']};
    border-radius: 14px;
    padding: 7px 15px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {t['hover']};
    border-color: {t['border_strong']};
}}

QPushButton:pressed {{
    background-color: {t['border']};
}}

QPushButton:disabled {{
    background-color: {t['card_soft']};
    color: {t['text_dim']};
    border-color: {t['border']};
}}

QPushButton#PrimaryBtn {{
    background: {t['primary_grad']};
    color: {t['primary_fg']};
    border: none;
    border-radius: 17px;
    padding: 8px 20px;
    font-weight: 700;
}}

QPushButton#PrimaryBtn:hover {{
    background: {t['primary_hover_grad']};
}}

QPushButton#PrimaryBtn:pressed {{
    background-color: {t['primary_pressed']};
}}

QPushButton#SoftBtn {{
    background-color: {t['soft_bg']};
    color: {t['soft_fg']};
    border: 1px solid {t['soft_border']};
    border-radius: 13px;
    padding: 6px 13px;
    font-weight: 600;
}}

QPushButton#SoftBtn:hover {{
    background-color: {t['soft_hover']};
}}

QPushButton#DangerBtn {{
    background-color: {t['danger_bg']};
    color: {t['danger_fg']};
    border: 1px solid {t['danger_border']};
    border-radius: 13px;
    padding: 6px 13px;
    font-weight: 600;
}}

QPushButton#DangerBtn:hover {{
    background-color: {t['danger_hover']};
}}

QPushButton#GhostBtn {{
    background: transparent;
    color: {t['text_muted']};
    border: none;
    border-radius: 10px;
    padding: 6px 11px;
    font-weight: 500;
}}

QPushButton#GhostBtn:hover {{
    color: {t['text']};
    background-color: {t['hover']};
}}

QPushButton#NavBtn {{
    background: transparent;
    color: {t['text_muted']};
    border: none;
    border-radius: 11px;
    padding: 9px 12px;
    font-size: 12.5px;
    font-weight: 600;
    text-align: left;
}}

QPushButton#NavBtn:hover {{
    background-color: {t['hover']};
    color: {t['text']};
}}

QPushButton#NavBtn[active="true"] {{
    background: {t['primary_grad']};
    color: {t['primary_fg']};
    font-weight: 700;
}}

QPushButton#ChipBtn {{
    background-color: {t['card_soft']};
    color: {t['text_body']};
    border: 1px solid {t['border']};
    border-radius: 11px;
    padding: 5px 11px;
    font-size: 11.5px;
    font-weight: 600;
}}

QPushButton#ChipBtn:hover {{
    background-color: {t['hover']};
    border-color: {t['accent']};
    color: {t['text']};
}}

QProgressBar {{
    background-color: {t['border']};
    border: none;
    border-radius: 4px;
}}

QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #6366F1);
    border-radius: 4px;
}}

QSlider::groove:horizontal {{
    height: 5px;
    background: {t['border']};
    border-radius: 2.5px;
}}

QSlider::sub-page:horizontal {{
    background: {t['accent']};
    border-radius: 2.5px;
}}

QSlider::handle:horizontal {{
    background: {t['card']};
    border: 2px solid {t['accent']};
    width: 15px;
    height: 15px;
    margin: -6px 0;
    border-radius: 8px;
}}

QTabWidget::pane {{
    background-color: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 16px;
    padding: 10px;
}}

QTabBar::tab {{
    background-color: {t['card_soft']};
    color: {t['text_muted']};
    border: 1px solid {t['border']};
    border-radius: 12px;
    padding: 7px 14px;
    margin-right: 6px;
    margin-bottom: 6px;
    font-weight: 500;
}}

QTabBar::tab:selected {{
    background: {t['primary_grad']};
    color: {t['primary_fg']};
    border-color: {t['primary_bg']};
    font-weight: 700;
}}

QTabBar::tab:hover:!selected {{
    background-color: {t['hover']};
    color: {t['text']};
}}

QListWidget {{
    background-color: {t['card_soft']};
    border: 1px solid {t['border']};
    border-radius: 12px;
    padding: 5px;
    outline: none;
}}

QListWidget::item {{
    padding: 10px 12px;
    border-radius: 10px;
    margin: 2px 0;
    color: {t['text']};
}}

QListWidget::item:selected {{
    background: {t['primary_grad']};
    color: {t['primary_fg']};
}}

QListWidget::item:hover:!selected {{
    background-color: {t['hover']};
}}

QMenu {{
    background-color: #090B10;
    color: #F8FAFC;
    border: 1px solid rgba(255, 255, 255, 34);
    border-radius: 14px;
    padding: 6px;
}}

QMenu::item {{
    padding: 7px 18px 7px 14px;
    border-radius: 8px;
}}

QMenu::item:selected {{
    background-color: rgba(255, 255, 255, 28);
    color: #FFFFFF;
}}

QMenu::separator {{
    height: 1px;
    background: rgba(255, 255, 255, 22);
    margin: 5px 8px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px;
}}

QScrollBar::handle:vertical {{
    background: {t['scroll_handle']};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t['scroll_hover']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QToolTip {{
    background-color: #090B10;
    color: #F8FAFC;
    border: 1px solid rgba(255, 255, 255, 36);
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 11px;
}}
"""


APPLE_LIGHT_QSS = get_qss("light")
APPLE_DARK_QSS = get_qss("dark")


if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

    _dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
    _gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    _gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
    _user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    _user32.SetWindowRgn.restype = ctypes.c_int
else:
    _user32 = None  # type: ignore[assignment]
    _gdi32 = None  # type: ignore[assignment]
    _dwmapi = None  # type: ignore[assignment]


def enable_dark_titlebar(widget: QWidget, dark: bool | None = None) -> None:
    """Sync native Windows DWM titlebar with the active Light or Dark theme."""
    if sys.platform != "win32" or _dwmapi is None:
        return
    if widget.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground):
        return
    try:
        use_dark = is_dark_theme() if dark is None else bool(dark)
        hwnd = wintypes.HWND(int(widget.winId()))
        val = ctypes.c_int(1 if use_dark else 0)
        for attr in (20, 19):
            _dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def apply_app_theme(app: QApplication | None, mode: str = "system") -> str:
    """Apply resolved Light/Dark QSS globally and return resolved mode ('light'|'dark')."""
    global _ACTIVE_THEME_MODE
    _ACTIVE_THEME_MODE = (mode or "system").strip().lower()
    resolved = resolve_theme(_ACTIVE_THEME_MODE)
    if app is not None:
        app.setStyleSheet(get_qss(resolved))
    return resolved


def apply_dialog_theme(widget: QWidget, mode: str | None = None) -> None:
    """Apply theme stylesheet + native titlebar to a dialog or standalone window."""
    resolved = resolve_theme(mode)
    widget.setStyleSheet(get_qss(resolved))
    enable_dark_titlebar(widget, dark=(resolved == "dark"))


def make_card(title: str = "", subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
    """Create a styled CardPanel with optional uppercase section label and subtitle."""
    card = QFrame()
    card.setObjectName("CardPanel")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 13, 16, 14)
    layout.setSpacing(8)
    if title:
        hdr = QLabel(title.upper())
        hdr.setObjectName("SectionTitle")
        layout.addWidget(hdr)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        layout.addWidget(sub)
    return card, layout


def flash_button(btn: QPushButton, temp_text: str, restore_text: str, delay_ms: int = 1500) -> None:
    """Temporarily update a button's label as non-blocking visual confirmation."""
    btn.setText(temp_text)
    QTimer.singleShot(delay_ms, btn, lambda: btn.setText(restore_text))


class InlineToast(QLabel):
    """Non-blocking inline status toast pill that auto-hides cleanly."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("", parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setVisible(False)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self.setVisible(False))

    def show_message(self, text: str, kind: str = "success", duration_ms: int = 2400) -> None:
        t = get_theme_tokens()
        if kind == "warn":
            fg, bg, bd = t["warn_fg"], t["warn_bg"], t["warn_border"]
        elif kind == "info":
            fg, bg, bd = t["accent"], t["accent_soft"], t["soft_border"]
        else:
            fg, bg, bd = t["success_fg"], t["success_bg"], t["success_border"]
        self.setStyleSheet(
            f"color: {fg}; background-color: {bg}; border: 1px solid {bd}; "
            "border-radius: 10px; padding: 4px 12px; font-size: 11.5px; font-weight: 600;"
        )
        self.setText(text)
        self.setVisible(True)
        self._timer.start(duration_ms)


def apply_rounded_window(widget: QWidget, radius_px: int = 20) -> None:
    """Apply crisp DPI-aware rounded corners to frameless dialogs on Windows 10/11 & Linux/macOS.

    On Windows 11+, native DWM hardware rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE=33)
    avoid GDI region aliasing and GPU-driver translucent-window flicker. On Windows 10,
    falls back to physical-pixel CreateRoundRectRgn scaled by widget.devicePixelRatioF().
    """
    w = max(1, widget.width())
    h = max(1, widget.height())
    if sys.platform == "win32" and _dwmapi is not None and _user32 is not None and _gdi32 is not None:
        try:
            hwnd = wintypes.HWND(int(widget.winId()))
            # Try Windows 11 DWMWA_WINDOW_CORNER_PREFERENCE (33) -> DWMWCP_ROUND (2)
            pref = ctypes.c_int(2)
            hr = _dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
            if hr == 0:
                _user32.SetWindowRgn(hwnd, wintypes.HRGN(0), True)
                return
            dpr = max(1.0, float(widget.devicePixelRatioF() or 1.0))
            pw = int(round(w * dpr)) + 1
            ph = int(round(h * dpr)) + 1
            dia = max(4, int(round(radius_px * 2.0 * dpr)))
            rgn = _gdi32.CreateRoundRectRgn(0, 0, pw, ph, dia, dia)
            if rgn:
                _user32.SetWindowRgn(hwnd, rgn, True)
            return
        except Exception:
            pass
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, w, h), float(radius_px), float(radius_px))
    widget.setMask(QRegion(path.toFillPolygon().toPolygon()))
