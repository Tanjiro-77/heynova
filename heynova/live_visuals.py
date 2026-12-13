"""Live Visual Actions: Ghost Cursor trajectory overlay, Doing/Not-Doing HUD, smooth cursor/typing primitives, and Word Typewriter preview."""

from __future__ import annotations

import ctypes
import math
import os
import threading
import time
from ctypes import wintypes
from html import escape
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

# Win32 constants for capture-excluded overlay
WDA_EXCLUDEFROMCAPTURE = 0x11
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
LWA_ALPHA = 0x00000002

# ---------------------------------------------------------------------------
# Global thread-safe visual event bus & toggle
# ---------------------------------------------------------------------------

_VISUAL_ENABLED = True
_SUBSCRIBERS: list[Callable[[dict[str, object]], None]] = []
_SUB_LOCK = threading.Lock()


def is_visual_actions_enabled() -> bool:
    return bool(_VISUAL_ENABLED)


def set_visual_actions_enabled(enabled: bool) -> None:
    global _VISUAL_ENABLED
    _VISUAL_ENABLED = bool(enabled)
    if not _VISUAL_ENABLED:
        emit_visual_event("hide")


def has_visual_subscribers() -> bool:
    with _SUB_LOCK:
        return bool(_SUBSCRIBERS)


def subscribe_visual_events(cb: Callable[[dict[str, object]], None]) -> None:
    with _SUB_LOCK:
        if cb not in _SUBSCRIBERS:
            _SUBSCRIBERS.append(cb)


def unsubscribe_visual_events(cb: Callable[[dict[str, object]], None]) -> None:
    with _SUB_LOCK:
        if cb in _SUBSCRIBERS:
            _SUBSCRIBERS.remove(cb)


def emit_visual_event(kind: str, **payload: object) -> None:
    """Publish a visual overlay event from any worker or UI thread."""
    if not _VISUAL_ENABLED and kind not in {"hide", "idle"}:
        return
    evt: dict[str, object] = {"kind": kind, **payload}
    with _SUB_LOCK:
        cbs = list(_SUBSCRIBERS)
    for cb in cbs:
        try:
            cb(evt)
        except Exception:
            pass


def clear_visual_state(
    reason: str = "Done — Control returned to you",
    not_doing: str = "Not moving cursor or pressing keys",
    status: str = "idle",
) -> None:
    emit_visual_event(
        "idle",
        status=status,
        doing=reason,
        not_doing=not_doing,
    )


# ---------------------------------------------------------------------------
# Pure-Win32 smooth cursor glide & live Unicode typing (worker-thread safe)
# ---------------------------------------------------------------------------

_KEYEVENTF_UNICODE = 0x0004
_KEYEVENTF_KEYUP = 0x0002
_INPUT_KEYBOARD = 1


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


def get_cursor_pos() -> tuple[int, int]:
    try:
        pt = _POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    except Exception:
        pass
    return 0, 0


_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_ABSOLUTE = 0x8000
_MOUSEEVENTF_VIRTUALDESK = 0x4000
_INPUT_MOUSE = 0


def _move_os_cursor(px: int, py: int) -> bool:
    user32 = ctypes.windll.user32
    if user32.SetCursorPos(int(px), int(py)):
        return True
    vx = int(user32.GetSystemMetrics(76))
    vy = int(user32.GetSystemMetrics(77))
    vw = max(1, int(user32.GetSystemMetrics(78)) or int(user32.GetSystemMetrics(0)) or 1)
    vh = max(1, int(user32.GetSystemMetrics(79)) or int(user32.GetSystemMetrics(1)) or 1)
    ax = int(round(((int(px) - vx) * 65535.0) / max(1, vw - 1)))
    ay = int(round(((int(py) - vy) * 65535.0) / max(1, vh - 1)))
    inp = _INPUT(
        type=_INPUT_MOUSE,
        union=_INPUT_UNION(
            mi=_MOUSEINPUT(
                dx=ax,
                dy=ay,
                mouseData=0,
                dwFlags=_MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    return bool(user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)))


def smooth_move_cursor(
    target_x: int,
    target_y: int,
    *,
    label: str = "Moving cursor...",
    not_doing: str = "Not clicking yet",
    duration_s: float = 0.36,
    steps: int = 22,
    abort_event: threading.Event | None = None,
) -> tuple[int, int]:
    """Glide the OS cursor visibly along a smooth eased path to (target_x, target_y)."""
    tx, ty = int(target_x), int(target_y)
    if not _VISUAL_ENABLED:
        _move_os_cursor(tx, ty)
        return tx, ty

    sx, sy = get_cursor_pos()
    dist = math.hypot(tx - sx, ty - sy)
    actual_steps = max(8, min(steps, int(max(10, dist / 24)))) if dist > 12 else 6
    step_dt = max(0.008, duration_s / actual_steps)

    emit_visual_event(
        "cursor_move",
        x=sx,
        y=sy,
        status="acting",
        doing=label or "Moving cursor...",
        not_doing=not_doing or "Not clicking until positioned",
    )

    for i in range(1, actual_steps + 1):
        if abort_event is not None and abort_event.is_set():
            clear_visual_state("Stopped — Esc pressed", "Aborted cursor movement", status="blocked")
            return get_cursor_pos()
        t = i / actual_steps
        # Smooth cubic ease-in-out
        eased = t * t * (3.0 - 2.0 * t)
        cx = int(round(sx + (tx - sx) * eased))
        cy = int(round(sy + (ty - sy) * eased))
        _move_os_cursor(cx, cy)
        emit_visual_event(
            "cursor_move",
            x=cx,
            y=cy,
            status="acting",
            doing=label or "Moving cursor...",
            not_doing=not_doing or "Not clicking until positioned",
        )
        time.sleep(step_dt)

    return tx, ty


def smooth_click_at(
    target_x: int,
    target_y: int,
    *,
    button: str = "left",
    double: bool = False,
    label: str = "",
    not_doing: str = "Not touching other controls",
    abort_event: threading.Event | None = None,
) -> bool:
    """Visibly glide the cursor to (target_x, target_y), pulse click ring, then click."""
    cx, cy = smooth_move_cursor(
        target_x,
        target_y,
        label=label or f"Moving to ({target_x}, {target_y})",
        not_doing=not_doing,
        abort_event=abort_event,
    )
    if abort_event is not None and abort_event.is_set():
        return False

    emit_visual_event(
        "click",
        x=cx,
        y=cy,
        status="acting",
        doing=label or f"{'Double-clicking' if double else 'Clicking'} target",
        not_doing=not_doing,
    )

    user32 = ctypes.windll.user32

    # Use SendInput for proper virtual desk support (MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK)
    if button.lower() == "right":
        down_flag, up_flag = 0x0008, 0x0010
    else:
        down_flag, up_flag = 0x0002, 0x0004

    for _ in range(2 if double else 1):
        # Build click inputs using SendInput with virtual desk flags
        click_inputs = (_INPUT * 2)(
            _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(
                mi=_MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=down_flag, time=0, dwExtraInfo=0)
            )),
            _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(
                mi=_MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=up_flag, time=0, dwExtraInfo=0)
            )),
        )
        result = user32.SendInput(2, ctypes.byref(click_inputs), ctypes.sizeof(_INPUT))
        time.sleep(0.025)
        # Handle post-click delay - shorter for double-clicks
        time.sleep(0.055 if not double else 0.01)

    return True


def _send_unicode_char(ch: str) -> None:
    user32 = ctypes.windll.user32
    if ch == "\n":
        vk_ret = 0x0D
        inputs = (_INPUT * 2)(
            _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk_ret, wScan=0, dwFlags=0, time=0, dwExtraInfo=0))),
            _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk_ret, wScan=0, dwFlags=_KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))),
        )
        user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))
        return
    code = ord(ch)
    if code > 0xFFFF:
        # Handle surrogate pairs cleanly
        raw_bytes = ch.encode("utf-16-le")
        for off in range(0, len(raw_bytes), 2):
            unit = int.from_bytes(raw_bytes[off : off + 2], "little")
            inputs = (_INPUT * 2)(
                _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=unit, dwFlags=_KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))),
                _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=unit, dwFlags=_KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))),
            )
            user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))
        return
    inputs = (_INPUT * 2)(
        _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=_KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))),
        _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=_KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))),
    )
    user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))


def type_text_live(
    text: str,
    *,
    label: str = "Typing text live...",
    not_doing: str = "Not submitting or touching other windows",
    abort_event: threading.Event | None = None,
    max_duration_s: float = 3.2,
) -> bool:
    """Type Unicode text visibly character-by-character so the user sees live typing."""
    if not text:
        return True
    cx, cy = get_cursor_pos()
    total = len(text)
    emit_visual_event(
        "typing_start",
        x=cx,
        y=cy,
        status="typing",
        doing=f"{label} (0/{total} chars)",
        not_doing=not_doing,
        preview="",
    )
    if total <= 60:
        char_delay = 0.022
    else:
        char_delay = max(0.003, min(0.018, max_duration_s / total))

    typed_buf: list[str] = []
    for idx, ch in enumerate(text, start=1):
        if abort_event is not None and abort_event.is_set():
            clear_visual_state("Typing stopped by user", "Aborted remaining keystrokes", status="blocked")
            return False
        _send_unicode_char(ch)
        typed_buf.append(ch)
        if idx % 3 == 0 or idx == total:
            tail = "".join(typed_buf)[-28:].replace("\n", " ")
            emit_visual_event(
                "typing_chunk",
                x=cx,
                y=cy,
                status="typing",
                doing=f"{label}: \"{tail}|\"",
                not_doing=not_doing,
                progress=idx / total,
            )
        time.sleep(char_delay)

    emit_visual_event(
        "typing_done",
        x=cx,
        y=cy,
        status="acting",
        doing=f"Finished typing ({total} chars)",
        not_doing=not_doing,
    )
    return True


# ---------------------------------------------------------------------------
# Qt Click-Through Desktop Ghost Cursor + Doing/Not-Doing Transparency HUD
# ---------------------------------------------------------------------------


def _phys_to_logical(px: int, py: int) -> tuple[float, float]:
    """Convert Win32 physical screen pixels into Qt logical coordinates."""
    screens = QGuiApplication.screens()
    for scr in screens:
        g = scr.geometry()
        dpr = scr.devicePixelRatio() or 1.0
        if g.x() * dpr <= px <= (g.x() + g.width()) * dpr and g.y() * dpr <= py <= (g.y() + g.height()) * dpr:
            return px / dpr, py / dpr
    prim = QGuiApplication.primaryScreen()
    dpr = (prim.devicePixelRatio() if prim else 1.0) or 1.0
    return px / dpr, py / dpr


class VisualActionOverlay(QWidget):
    """Click-through full-screen overlay drawing Nova's Ghost Cursor, ripples, and Doing/Not-Doing pill.

    Feature: Capture-excluded HUD for Windows 10 build 19041+ using WDA_EXCLUDEFROMCAPTURE
    to prevent the overlay from being captured by screenshots or screen recording.
    """

    def __init__(self, capture_excluded: bool = True) -> None:
        super().__init__()
        self.capture_excluded = capture_excluded and self._supports_capture_exclusion()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._active = False
        self._status = "idle"  # acting | typing | blocked | idle
        self._doing = "Idle"
        self._not_doing = "Not controlling mouse or keyboard"
        self._has_cursor = False
        self._cur_x = 0.0
        self._cur_y = 0.0
        self._trail: list[tuple[float, float]] = []
        self._ripples: list[tuple[float, float, float]] = []  # (x, y, progress 0..1)
        self._fade_alpha = 1.0

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._on_tick)

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.stop)

    def _supports_capture_exclusion(self) -> bool:
        """Check if Windows build supports WDA_EXCLUDEFROMCAPTURE (requires build 19041+)."""
        try:
            version = os.environ.get('OS', '')
            if 'Windows' not in version:
                return False
            # Check via GetVersionEx or rely on win_boot detection
            # For now, check if user32.dll supports SetWindowDisplayAffinity
            user32 = ctypes.windll.user32
            if hasattr(user32, 'SetWindowDisplayAffinity'):
                # Test if it returns a valid function (not just stub)
                test_hwnd = user32.GetForegroundWindow()
                if test_hwnd:
                    user32.SetWindowDisplayAffinity(test_hwnd, WDA_EXCLUDEFROMCAPTURE)
                    return True
        except Exception:
            pass
        return False

    def handle_event(self, evt: dict[str, object]) -> None:
        kind = str(evt.get("kind") or "")
        if kind == "hide":
            self.stop()
            return

        vg = QGuiApplication.primaryScreen().virtualGeometry() if QGuiApplication.primaryScreen() else None
        if vg is not None and self.geometry() != vg:
            self.setGeometry(vg)

        self._status = str(evt.get("status") or ("acting" if kind != "idle" else "idle"))
        if "doing" in evt:
            self._doing = str(evt.get("doing") or "")[:96]
        if "not_doing" in evt:
            self._not_doing = str(evt.get("not_doing") or "")[:96]

        if "x" in evt and "y" in evt:
            lx, ly = _phys_to_logical(int(evt["x"]), int(evt["y"]))  # type: ignore[arg-type]
            ox = lx - self.geometry().x()
            oy = ly - self.geometry().y()
            self._cur_x, self._cur_y = ox, oy
            self._has_cursor = True
            self._trail.append((ox, oy))
            if len(self._trail) > 14:
                self._trail = self._trail[-14:]

        if kind == "click" and self._has_cursor:
            self._ripples.append((self._cur_x, self._cur_y, 0.02))

        self._active = True
        self._fade_alpha = 1.0
        self.show()
        self.raise_()
        # Apply capture exclusion for Windows 10 build 19041+
        self._apply_capture_exclusion()
        if not self._anim_timer.isActive():
            self._anim_timer.start(16)

    def _apply_capture_exclusion(self) -> None:
        """Apply WDA_EXCLUDEFROMCAPTURE to prevent screenshot capture on Windows 10 19041+."""
        if self.capture_excluded:
            try:
                user32 = ctypes.windll.user32
                if hasattr(user32, 'SetWindowDisplayAffinity'):
                    hwnd = int(self.winId())
                    user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
            except Exception:
                pass  # Silently fail if capture exclusion not supported

        # Auto-hide timer must always run, regardless of capture exclusion support
        if self._status in {"idle", "word_done", "typing_done"}:
            self._auto_hide_timer.start(2600)
        elif self._status == "blocked":
            self._auto_hide_timer.start(4500)
        else:
            self._auto_hide_timer.start(9000)

        self.update()

    def stop(self) -> None:
        self._active = False
        self._anim_timer.stop()
        self._auto_hide_timer.stop()
        self._trail.clear()
        self._ripples.clear()
        self._has_cursor = False
        self.hide()

    def _on_tick(self) -> None:
        changed = False
        if self._ripples:
            next_r = []
            for rx, ry, pr in self._ripples:
                pr += 0.045
                if pr < 1.0:
                    next_r.append((rx, ry, pr))
            self._ripples = next_r
            changed = True
        if self._status == "idle" and self._trail:
            self._trail.pop(0)
            changed = True
        if not self._ripples and self._status == "idle" and not self._trail:
            self._anim_timer.stop()
        if changed:
            self.update()

    def _status_colors(self) -> tuple[QColor, QColor]:
        if self._status == "blocked":
            return QColor("#F59E0B"), QColor("#EF4444")
        if self._status == "typing":
            return QColor("#38BDF8"), QColor("#818CF8")
        if self._status == "idle":
            return QColor("#94A3B8"), QColor("#22C55E")
        return QColor("#22D3EE"), QColor("#38BDF8")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        if not self._active:
            return
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        primary_c, accent_c = self._status_colors()

        # 1. Comet trail behind ghost cursor
        if len(self._trail) >= 2:
            n = len(self._trail)
            for i in range(1, n):
                x1, y1 = self._trail[i - 1]
                x2, y2 = self._trail[i]
                frac = i / n
                col = QColor(primary_c)
                col.setAlpha(int(145 * frac * frac))
                p.setPen(QPen(col, max(1.5, 4.5 * frac), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # 2. Expanding click ripple rings
        for rx, ry, pr in self._ripples:
            radius = 8.0 + pr * 34.0
            ring_col = QColor(primary_c)
            ring_col.setAlpha(int(210 * (1.0 - pr)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(ring_col, max(1.2, 3.4 * (1.0 - pr))))
            p.drawEllipse(QPointF(rx, ry), radius, radius)

        # 3. Nova Virtual Ghost Cursor + Cursor Badge
        if self._has_cursor and self._status != "idle":
            cx, cy = self._cur_x, self._cur_y
            # Outer soft halo
            halo = QColor(primary_c)
            halo.setAlpha(75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QPointF(cx, cy), 12.0, 12.0)

            # Crisp vector cursor arrow
            arrow = QPolygonF(
                [
                    QPointF(cx, cy),
                    QPointF(cx + 15.0, cy + 9.0),
                    QPointF(cx + 7.5, cy + 11.0),
                    QPointF(cx + 4.0, cy + 18.0),
                ]
            )
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.setBrush(primary_c)
            p.drawPolygon(arrow)

            # Live pill near cursor
            short_txt = self._doing[:44]
            if short_txt:
                f = p.font()
                f.setFamily("Segoe UI")
                f.setPointSize(8)
                f.setBold(True)
                p.setFont(f)
                fm = p.fontMetrics()
                tw = fm.horizontalAdvance(short_txt)
                pill_w = tw + 20.0
                pill_h = 24.0
                px_box = min(max(12.0, cx + 18.0), max(12.0, self.width() - pill_w - 16.0))
                py_box = min(max(12.0, cy + 20.0), max(12.0, self.height() - pill_h - 16.0))
                box = QRectF(px_box, py_box, pill_w, pill_h)
                p.setPen(QPen(primary_c, 1.2))
                p.setBrush(QColor(11, 16, 28, 226))
                p.drawRoundedRect(box, 10, 10)
                p.setPen(QColor("#F8FAFC"))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, short_txt)

        # 4. Top-Right Transparency Card (Explicit "DOING" vs "NOT DOING")
        prim_scr = QGuiApplication.primaryScreen()
        local_right = self.width() - 24.0
        local_top = 24.0
        if prim_scr is not None:
            pg = prim_scr.geometry()
            local_right = float((pg.x() - self.geometry().x()) + pg.width() - 24)
            local_top = float((pg.y() - self.geometry().y()) + 24)

        hud_w = 372.0
        hud_h = 68.0
        hud_x = max(16.0, local_right - hud_w)
        hud_y = max(16.0, local_top)
        hud_rect = QRectF(hud_x, hud_y, hud_w, hud_h)

        p.setPen(QPen(QColor(primary_c.red(), primary_c.green(), primary_c.blue(), 190), 1.4))
        p.setBrush(QColor(10, 15, 28, 232))
        p.drawRoundedRect(hud_rect, 14, 14)

        # Status dot
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(primary_c if self._status != "idle" else accent_c)
        p.drawEllipse(QPointF(hud_x + 18.0, hud_y + 22.0), 4.5, 4.5)

        f_top = p.font()
        f_top.setFamily("Segoe UI")
        f_top.setPointSize(9)
        f_top.setBold(True)
        p.setFont(f_top)
        tag = "BLOCKED:" if self._status == "blocked" else ("IDLE:" if self._status == "idle" else "DOING:")
        p.setPen(primary_c)
        p.drawText(QRectF(hud_x + 28.0, hud_y + 11.0, 62.0, 20.0), Qt.AlignmentFlag.AlignVCenter, tag)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(hud_x + 88.0, hud_y + 11.0, hud_w - 102.0, 20.0), Qt.AlignmentFlag.AlignVCenter, self._doing)

        f_sub = p.font()
        f_sub.setFamily("Segoe UI")
        f_sub.setPointSize(8)
        f_sub.setBold(False)
        p.setFont(f_sub)
        p.setPen(QColor("#94A3B8"))
        p.drawText(
            QRectF(hud_x + 16.0, hud_y + 37.0, hud_w - 28.0, 20.0),
            Qt.AlignmentFlag.AlignVCenter,
            f"NOT DOING: {self._not_doing}",
        )

        # 5. Aura Border - Glowing monitor-edge border
        # Colors: cyan active (#22D3EE), emerald complete (#22C55E), crimson error/aborted (#EF4444)
        aura_color = QColor("#22D3EE")  # Default: cyan active
        border_alpha = int(180 * p.opacity())
        aura_color.setAlpha(border_alpha)

        border_width = 2.0
        aura_pen = QPen(aura_color, border_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(aura_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # Draw glowing border around the entire overlay (monitor-edge effect)
        border_rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.drawRoundedRect(border_rect, 0, 0)  # Sharp corners for monitor-edge effect

        # Add pulsing glow effect based on status
        import time as _time
        pulse = (1.0 + 0.3 * (0.5 + 0.5 * math.sin(_time.time() * 3.5)))  # Gentle pulse
        if self._status == "blocked":
            aura_color = QColor("#EF4444")  # Crimson for error/aborted
        elif self._status == "idle":
            aura_color = QColor("#22C55E")  # Emerald for complete/idle
        else:
            aura_color = QColor("#22D3EE")  # Cyan for active
        aura_color.setAlpha(int(border_alpha * pulse))
        p.setPen(QPen(aura_color, border_width, Qt.PenStyle.SolidLine))
        p.drawRoundedRect(border_rect, 0, 0)


# ---------------------------------------------------------------------------
# Live Word Document Typewriter Preview Window
# ---------------------------------------------------------------------------


class LiveWordTypewriterWindow(QWidget):
    """Non-stealing floating Word page that streams document text word-by-word as Nova writes it."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.resize(520, 440)

        self._blocks: list[tuple[str, str]] = []  # (kind: title|heading|body|bullet, text)
        self._caret_on = True

        self._caret_timer = QTimer(self)
        self._caret_timer.timeout.connect(self._blink_caret)

        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.timeout.connect(self.hide)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        shell = QFrame()
        shell.setStyleSheet(
            "QFrame { background: rgba(13, 19, 34, 245); border: 1.5px solid #2563EB; border-radius: 16px; }"
        )
        sh_lay = QVBoxLayout(shell)
        sh_lay.setContentsMargins(14, 12, 14, 14)
        sh_lay.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        w_badge = QLabel("W")
        w_badge.setFixedSize(26, 26)
        w_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        w_badge.setStyleSheet(
            "background: #2563EB; color: #FFFFFF; border-radius: 6px; font-weight: 800; font-size: 13px; border: none;"
        )
        hdr.addWidget(w_badge)

        col_title = QVBoxLayout()
        col_title.setSpacing(1)
        self._title_lbl = QLabel("Writing Word Document Live...")
        self._title_lbl.setStyleSheet("color: #F8FAFC; font-weight: 700; font-size: 13px; border: none; background: transparent;")
        self._sub_lbl = QLabel("NOT DOING: Not editing any other files")
        self._sub_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; border: none; background: transparent;")
        col_title.addWidget(self._title_lbl)
        col_title.addWidget(self._sub_lbl)
        hdr.addLayout(col_title, 1)

        btn_hide = QPushButton("Hide")
        btn_hide.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_hide.setStyleSheet(
            "QPushButton { background: rgba(148,163,184,0.16); color: #E2E8F0; border: 1px solid rgba(148,163,184,0.28); border-radius: 8px; padding: 4px 10px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(148,163,184,0.3); }"
        )
        btn_hide.clicked.connect(self.hide)
        hdr.addWidget(btn_hide)
        sh_lay.addLayout(hdr)

        self._page = QTextEdit()
        self._page.setReadOnly(True)
        self._page.setStyleSheet(
            "QTextEdit { background: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 10px; padding: 14px 16px; font-family: 'Calibri', 'Segoe UI'; font-size: 13px; }"
        )
        sh_lay.addWidget(self._page, 1)
        outer.addWidget(shell)

    def _position_neatly(self) -> None:
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        g = scr.availableGeometry()
        x = g.x() + g.width() - self.width() - 28
        y = g.y() + max(110, (g.height() - self.height()) // 2)
        self.move(x, y)

    def handle_event(self, evt: dict[str, object]) -> None:
        kind = str(evt.get("kind") or "")
        if kind == "hide":
            self.hide()
            return
        if kind == "word_start":
            self._close_timer.stop()
            self._blocks = []
            fname = str(evt.get("filename") or evt.get("title") or "Document.docx")
            self._title_lbl.setText(f"Typing Word Doc: {fname}")
            self._sub_lbl.setText(f"NOT DOING: {evt.get('not_doing') or 'Not modifying other files'}")
            self._position_neatly()
            self._render(typing_active=True)
            self.show()
            self.raise_()
            if not self._caret_timer.isActive():
                self._caret_timer.start(380)
        elif kind == "word_chunk":
            bkind = str(evt.get("block_kind") or "body")
            chunk = str(evt.get("text") or "")
            new_block = bool(evt.get("new_block", False))
            if new_block or not self._blocks or self._blocks[-1][0] != bkind:
                self._blocks.append((bkind, chunk))
            else:
                k_prev, prev = self._blocks[-1]
                self._blocks[-1] = (k_prev, prev + chunk)
            self._render(typing_active=True)
        elif kind == "word_done":
            self._caret_timer.stop()
            fname = str(evt.get("filename") or "Document.docx")
            self._title_lbl.setText(f"Saved & Opened: {fname}")
            self._sub_lbl.setText("NOT DOING: Done typing — Word file is ready for you")
            self._render(typing_active=False)
            self._close_timer.start(3200)

    def _blink_caret(self) -> None:
        self._caret_on = not self._caret_on
        if self.isVisible():
            self._render(typing_active=True)

    def _render(self, typing_active: bool) -> None:
        html_parts: list[str] = []
        last_idx = len(self._blocks) - 1
        caret_html = (
            '<span style="color:#2563EB;font-weight:900;">|</span>'
            if (typing_active and self._caret_on)
            else ('<span style="color:transparent;font-weight:900;">|</span>' if typing_active else "")
        )
        for idx, (bkind, txt) in enumerate(self._blocks):
            c = caret_html if idx == last_idx else ""
            esc = escape(txt)
            if bkind == "title":
                html_parts.append(f'<div style="font-size:20px;font-weight:700;color:#1E3A8A;margin-bottom:10px;">{esc}{c}</div>')
            elif bkind == "heading":
                html_parts.append(f'<div style="font-size:15px;font-weight:700;color:#0F172A;margin-top:10px;margin-bottom:4px;">{esc}{c}</div>')
            elif bkind == "bullet":
                html_parts.append(f'<div style="font-size:13px;color:#1E293B;margin:2px 0 2px 12px;">&#8226;&nbsp; {esc}{c}</div>')
            else:
                html_parts.append(f'<div style="font-size:13px;color:#334155;margin:4px 0;line-height:1.45;">{esc}{c}</div>')
        if not html_parts:
            html_parts.append(f'<div style="color:#94A3B8;font-size:13px;">Preparing Word page... {caret_html}</div>')
        self._page.setHtml("".join(html_parts))
        sb = self._page.verticalScrollBar()
        sb.setValue(sb.maximum())
