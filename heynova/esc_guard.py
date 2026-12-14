"""Physical-only Escape key Emergency Stop (EscGuard) using WH_KEYBOARD_LL hook.

This module provides a low-level keyboard hook that ONLY responds to
physically pressed Escape keys - ignoring injected/automated events
like those from SendInput. This is critical for safety when running
autonomous computer-use tasks.
"""

from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional

# LRESULT is a signed pointer-sized integer (LONG_PTR: c_longlong on 64-bit, c_long on 32-bit)
LRESULT = getattr(wintypes, "LRESULT", ctypes.c_int64 if ctypes.sizeof(ctypes.c_size_t) == 8 else ctypes.c_long)

# 64-bit Windows uses c_size_t size of 8 bytes
# The hook proc signature is the same for 32/64-bit, but we keep this check for consistency
if ctypes.sizeof(ctypes.c_size_t) == 8:
    # 64-bit Windows
    _HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
else:
    # 32-bit Windows
    _HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

# Win32 constants
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
VK_ESCAPE = 0x1B

# Keyboard LL hook flags
LLKHF_INJECTED = 0x00000010
LLKHF_LOWER_IL_INJECTED = 0x00000040

# GetSystemMetrics constants
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


class KBDLLHOOKSTRUCT(ctypes.Structure):
    """Low-level keyboard input structure."""
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class EscGuard:
    """Physical-only Escape key emergency stop controller.

    Uses WH_KEYBOARD_LL hook to intercept keyboard events at the system level.
    Filters out injected key events to respond ONLY to physical key presses.

    Thread-safe and can be started/stopped dynamically.
    """

    def __init__(self, on_escape_callback: Optional[Callable[[], None]] = None) -> None:
        self._callback = on_escape_callback
        self._hook_handle: Optional[int] = None
        self._hook_thread: Optional[threading.Thread] = None
        self._running = False
        self._lock = threading.Lock()
        self._user32 = ctypes.windll.user32 if ctypes.windll else None  # type: ignore

        if self._user32 is not None:
            # Set up Win32 function signatures
            self._user32.SetWindowsHookExW.argtypes = [
                ctypes.c_int,  # idHook
                _HOOKPROC,     # lpfn
                ctypes.c_void_p,  # hMod
                wintypes.DWORD,   # dwThreadId
            ]
            self._user32.SetWindowsHookExW.restype = wintypes.HHOOK

            self._user32.CallNextHookEx.argtypes = [wintypes.HHOOK, wintypes.LPARAM]
            self._user32.CallNextHookEx.restype = LRESULT

            self._user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
            self._user32.UnhookWindowsHookEx.restype = wintypes.BOOL

            self._user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.WORD, wintypes.WORD]
            self._user32.GetMessageW.restype = wintypes.BOOL

            self._user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.WORD, wintypes.WORD, wintypes.DWORD]
            self._user32.PeekMessageW.restype = wintypes.BOOL

            self._user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
            self._user32.TranslateMessage.restype = wintypes.BOOL

            self._user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
            self._user32.DispatchMessageW.restype = LRESULT

            self._user32.GetMessageExtraInfo.argtypes = []
            self._user32.GetMessageExtraInfo.restype = ctypes.c_ulong

        # Define the hook procedure
        def _keyboard_proc(nCode: int, wParam: wintypes.WPARAM, lParam: wintypes.LPARAM) -> int:
            return self._on_keyboard_event(nCode, wParam, lParam)

        self._hook_proc = _HOOKPROC(_keyboard_proc)

    def _on_keyboard_event(self, nCode: int, wParam: wintypes.WPARAM, lParam: wintypes.LPARAM) -> int:
        """Low-level keyboard event handler."""
        if not self._running:
            return self._user32.CallNextHookEx(None, nCode, wParam, lParam)  # type: ignore

        if nCode >= 0:
            # Check for Escape key press
            if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                kbd_struct = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents

                # ONLY respond to physical Escape key presses
                # Ignore LLKHF_INJECTED (events injected by SendInput, etc.)
                # Also ignore LLKHF_LOWER_IL_INJECTED (UI Automation injections)
                if kbd_struct.vkCode == VK_ESCAPE:
                    flags = kbd_struct.flags
                    if not (flags & LLKHF_INJECTED) and not (flags & LLKHF_LOWER_IL_INJECTED):
                        # Physical Escape key detected - trigger emergency stop
                        with self._lock:
                            if self._callback is not None:
                                try:
                                    self._callback()
                                except Exception:
                                    pass  # Swallow callback errors to prevent crashes
                        return 1  # Block the key from further processing

        return self._user32.CallNextHookEx(None, nCode, wParam, lParam)  # type: ignore

    def start(self) -> bool:
        """Start the WH_KEYBOARD_LL hook. Returns True if successful."""
        with self._lock:
            if self._running:
                return True

            if self._user32 is None:
                return False

            # Get the current process ID for the hook
            thread_id = 0  # 0 means the hook applies to all threads in the process

            # Install the global keyboard hook
            hook_handle = self._user32.SetWindowsHookExW(
                WH_KEYBOARD_LL,
                self._hook_proc,  # type: ignore
                None,  # hMod - use current process
                thread_id
            )

            if not hook_handle:
                return False

            self._hook_handle = int(hook_handle)
            self._running = True

            # Start message loop in a daemon thread
            self._hook_thread = threading.Thread(target=self._message_loop, daemon=True)
            self._hook_thread.start()

            return True

    def _message_loop(self) -> None:
        """Message loop for the hook thread."""
        msg = wintypes.MSG()
        while self._running:
            # Pump messages to keep the hook alive
            if self._user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) != 0:
                self._user32.TranslateMessage(ctypes.byref(msg))
                self._user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.001)  # Small sleep to prevent CPU spinning

    def stop(self) -> bool:
        """Stop the WH_KEYBOARD_LL hook. Returns True if successful."""
        with self._lock:
            if not self._running or self._hook_handle is None:
                return True

            self._running = False

            success = self._user32.UnhookWindowsHookEx(wintypes.HHOOK(self._hook_handle))
            self._hook_handle = None

            # Wait for the message loop thread to exit
            if self._hook_thread is not None and self._hook_thread.is_alive():
                # Post WM_QUIT to the hook thread's message queue
                time.sleep(0.05)  # Brief wait for unhook to take effect

            return bool(success)

    def is_active(self) -> bool:
        """Check if the hook is currently active."""
        return self._running

    def set_callback(self, callback: Optional[Callable[[], None]]) -> None:
        """Set or update the escape key callback."""
        with self._lock:
            self._callback = callback


# Global singleton instance
_esc_guard: Optional[EscGuard] = None
_esc_lock = threading.Lock()


def get_esc_guard() -> EscGuard:
    """Get or create the global EscGuard singleton."""
    global _esc_guard
    with _esc_lock:
        if _esc_guard is None:
            _esc_guard = EscGuard()
        return _esc_guard


def start_esc_guard(callback: Optional[Callable[[], None]] = None) -> EscGuard:
    """Start the global EscGuard with optional callback."""
    guard = get_esc_guard()
    if callback is not None:
        guard.set_callback(callback)
    guard.start()
    return guard


def stop_esc_guard() -> bool:
    """Stop the global EscGuard."""
    global _esc_guard
    with _esc_lock:
        if _esc_guard is not None:
            result = _esc_guard.stop()
            _esc_guard = None
            return result
        return True


def is_esc_guard_active() -> bool:
    """Check if the global EscGuard is active."""
    with _esc_lock:
        return _esc_guard is not None and _esc_guard.is_active()


def set_escape_callback(callback: Callable[[], None]) -> None:
    """Set the escape key callback for the global EscGuard."""
    get_esc_guard().set_callback(callback)


def get_cursor_pos() -> tuple[int, int]:
    """Get the current cursor position in virtual screen coordinates."""
    if ctypes.windll is None:
        return 0, 0

    class POINT(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

    pt = POINT()
    if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
        vx = ctypes.windll.user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        vy = ctypes.windll.user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        return int(pt.x) - vx, int(pt.y) - vy
    return 0, 0


def get_virtual_screen_bounds() -> tuple[int, int, int, int]:
    """Get virtual screen bounds (left, top, width, height)."""
    if ctypes.windll is None:
        return 0, 0, 1920, 1080

    user32 = ctypes.windll.user32
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return int(vx), int(vy), int(vw), int(vh)


class UserTookMouse:
    """Detects user mouse movement during autonomous computer-use tasks.

    Monitors cursor position and triggers a callback if the user moves
    the mouse significantly (beyond a configurable threshold), indicating
    they want to take control back.
    """

    def __init__(
        self,
        on_user_interaction: Optional[Callable[[int, int], None]] = None,
        distance_threshold: float = 6.0,  # Minimum movement in pixels to trigger
        check_interval: float = 0.15,  # How often to check cursor position
    ) -> None:
        self._callback = on_user_interaction
        self._threshold = distance_threshold
        self._interval = check_interval
        self._last_x = 0.0
        self._last_y = 0.0
        self._monitoring = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _monitor_cursor(self) -> None:
        """Background thread that monitors cursor movement."""
        # Initialize last position
        self._last_x, self._last_y = get_cursor_pos()

        while self._monitoring:
            time.sleep(self._interval)

            if not self._monitoring:
                break

            cur_x, cur_y = get_cursor_pos()
            dx = cur_x - self._last_x
            dy = cur_y - self._last_y
            dist_sq = dx * dx + dy * dy

            if dist_sq > self._threshold * self._threshold:
                # User moved the mouse - trigger callback
                with self._lock:
                    cb = self._callback
                if cb is not None:
                    try:
                        cb(int(cur_x), int(cur_y))
                    except Exception:
                        pass
                self._last_x, self._last_y = cur_x, cur_y
                # Reset threshold - require significant movement again
                self._threshold = 6.0

    def start(self) -> None:
        """Start monitoring mouse movement."""
        with self._lock:
            if self._monitoring:
                return
            self._monitoring = True
            self._thread = threading.Thread(target=self._monitor_cursor, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Stop monitoring mouse movement."""
        with self._lock:
            if not self._monitoring:
                return
            self._monitoring = False
            if self._thread is not None:
                self._thread.join(timeout=0.2)
                self._thread = None

    def is_monitoring(self) -> bool:
        """Check if monitoring is active."""
        return self._monitoring

    def set_callback(self, callback: Optional[Callable[[int, int], None]]) -> None:
        """Set or update the user interaction callback."""
        with self._lock:
            self._callback = callback

    def set_threshold(self, pixels: float) -> None:
        """Update the distance threshold for triggering."""
        with self._lock:
            self._threshold = max(1.0, pixels)


# Convenience functions for global UserTookMouse
_user_took_mouse: Optional[UserTookMouse] = None
_user_mouse_lock = threading.Lock()


def get_user_took_mouse() -> UserTookMouse:
    """Get or create the global UserTookMouse instance."""
    global _user_took_mouse
    with _user_mouse_lock:
        if _user_took_mouse is None:
            _user_took_mouse = UserTookMouse()
        return _user_took_mouse


def start_user_took_mouse(callback: Callable[[int, int], None], threshold: float = 6.0) -> UserTookMouse:
    """Start user mouse monitoring with callback and threshold."""
    monitor = get_user_took_mouse()
    monitor.set_callback(callback)
    monitor.set_threshold(threshold)
    monitor.start()
    return monitor


def stop_user_took_mouse() -> None:
    """Stop the global UserTookMouse monitoring."""
    global _user_took_mouse
    with _user_mouse_lock:
        if _user_took_mouse is not None:
            _user_took_mouse.stop()
            _user_took_mouse = None


def check_user_took_mouse(dx: float = 6.0, dy: float = 6.0) -> bool:
    """Quick check: did the user move the mouse by more than threshold?

    This is a simpler inline check for use in hot paths.
    Returns True if significant mouse movement detected.
    """
    cur_x, cur_y = get_cursor_pos()
    # We need to track last position - use a simple file-based cache
    import os
    import json
    from pathlib import Path

    cache_file = Path.home() / "AppData" / "Local" / "HeyNova" / ".mouse_cache.json"

    try:
        if cache_file.exists():
            with open(cache_file, "r") as f:
                data = json.load(f)
            last_x, last_y = data.get("last_x", cur_x), data.get("last_y", cur_y)
        else:
            last_x, last_y = cur_x, cur_y
    except Exception:
        last_x, last_y = cur_x, cur_y

    dist_sq = (cur_x - last_x) ** 2 + (cur_y - last_y) ** 2

    # Save current position
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        with open(cache_file, "w") as f:
            json.dump({"last_x": cur_x, "last_y": cur_y}, f)
    except Exception:
        pass

    return dist_sq > (dx * dx + dy * dy)