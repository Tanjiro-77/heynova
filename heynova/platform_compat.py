"""
HeyNova Platform Compatibility Layer
Provides cross-platform abstractions for Windows-specific APIs.
Allows macOS and Linux paths to import cleanly and degrade gracefully.
"""

from __future__ import annotations

import sys
import os
import threading
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional
from pathlib import Path


# Platform detection
IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


class PlatformInterface(ABC):
    """Abstract interface for platform-specific operations."""

    @abstractmethod
    def register_hotkey(self, hotkey_id: int, modifiers: int, vk: int, callback: Callable) -> bool:
        """Register a global hotkey."""
        pass

    @abstractmethod
    def unregister_hotkey(self, hotkey_id: int) -> bool:
        """Unregister a global hotkey."""
        pass

    @abstractmethod
    def start_hotkey_listener(self) -> None:
        """Start the hotkey message loop."""
        pass

    @abstractmethod
    def stop_hotkey_listener(self) -> None:
        """Stop the hotkey message loop."""
        pass

    @abstractmethod
    def set_startup_enabled(self, enabled: bool) -> bool:
        """Enable/disable run-on-startup."""
        pass

    @abstractmethod
    def is_startup_enabled(self) -> bool:
        """Check if run-on-startup is enabled."""
        pass

    @abstractmethod
    def get_active_window_info(self) -> dict[str, Any] | None:
        """Get information about the currently active window."""
        pass

    @abstractmethod
    def simulate_key(self, vk: int, down: bool = True, up: bool = True) -> bool:
        """Simulate a key press/release."""
        pass

    @abstractmethod
    def simulate_text(self, text: str) -> bool:
        """Simulate typing text."""
        pass

    @abstractmethod
    def get_screen_size(self) -> tuple[int, int]:
        """Get primary screen size."""
        pass

    @abstractmethod
    def capture_screen(self, region: tuple[int, int, int, int] | None = None) -> bytes | None:
        """Capture screen as PNG bytes."""
        pass


# Windows Implementation
if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes
    import winreg

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    class WindowsPlatform(PlatformInterface):
        """Windows implementation using Win32 APIs."""

        def __init__(self) -> None:
            self._hotkey_callbacks: dict[int, Callable] = {}
            self._listener_thread: Optional[threading.Thread] = None
            self._running = False

        def register_hotkey(self, hotkey_id: int, modifiers: int, vk: int, callback: Callable) -> bool:
            """Register a global hotkey using RegisterHotKey."""
            result = user32.RegisterHotKey(None, hotkey_id, modifiers, vk)
            if result:
                self._hotkey_callbacks[hotkey_id] = callback
            return bool(result)

        def unregister_hotkey(self, hotkey_id: int) -> bool:
            """Unregister a global hotkey."""
            result = user32.UnregisterHotKey(None, hotkey_id)
            if hotkey_id in self._hotkey_callbacks:
                del self._hotkey_callbacks[hotkey_id]
            return bool(result)

        def start_hotkey_listener(self) -> None:
            """Start the hotkey message loop in a background thread."""
            self._running = True

            def message_loop():
                msg = wintypes.MSG()
                while self._running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                    if msg.message == 0x0312:  # WM_HOTKEY
                        hotkey_id = msg.wParam
                        callback = self._hotkey_callbacks.get(hotkey_id)
                        if callback:
                            try:
                                callback()
                            except Exception:
                                pass  # Swallow callback errors
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))

            self._listener_thread = threading.Thread(target=message_loop, daemon=True)
            self._listener_thread.start()

        def stop_hotkey_listener(self) -> None:
            """Stop the hotkey message loop."""
            self._running = False
            if self._listener_thread:
                user32.PostThreadMessageW(self._listener_thread.ident or 0, 0x0012, 0, 0)  # WM_QUIT

        def set_startup_enabled(self, enabled: bool) -> bool:
            """Enable/disable run-on-startup via Registry."""
            try:
                key = winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run",
                    0,
                    winreg.KEY_SET_VALUE
                )
                if enabled:
                    exe_path = sys.executable
                    if exe_path.endswith("python.exe") or exe_path.endswith("pythonw.exe"):
                        # Running from source - use the main script
                        main_script = Path(__file__).parent.parent / "heynova" / "app.py"
                        if main_script.exists():
                            exe_path = f'"{sys.executable}" "{main_script}"'
                    winreg.SetValueEx(key, "HeyNova", 0, winreg.REG_SZ, exe_path)
                else:
                    try:
                        winreg.DeleteValue(key, "HeyNova")
                    except FileNotFoundError:
                        pass
                winreg.CloseKey(key)
                return True
            except Exception:
                return False

        def is_startup_enabled(self) -> bool:
            """Check if run-on-startup is enabled."""
            try:
                key = winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run",
                    0,
                    winreg.KEY_READ
                )
                winreg.QueryValueEx(key, "HeyNova")
                winreg.CloseKey(key)
                return True
            except FileNotFoundError:
                return False
            except Exception:
                return False

        def get_active_window_info(self) -> dict[str, Any] | None:
            """Get active window info using GetForegroundWindow."""
            try:
                hwnd = user32.GetForegroundWindow()
                if not hwnd:
                    return None

                # Get window title
                length = user32.GetWindowTextLengthW(hwnd)
                if length == 0:
                    title = ""
                else:
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buffer, length + 1)
                    title = buffer.value

                # Get process name
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                process_name = ""
                if pid.value:
                    try:
                        h_process = kernel32.OpenProcess(0x0400 | 0x0010, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ
                        if h_process:
                            buffer = ctypes.create_unicode_buffer(260)
                            size = wintypes.DWORD(260)
                            if kernel32.GetModuleBaseNameW(h_process, None, buffer, size):
                                process_name = buffer.value
                            kernel32.CloseHandle(h_process)
                    except Exception:
                        pass

                # Get window rect
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))

                return {
                    "hwnd": hwnd,
                    "title": title,
                    "process_name": process_name,
                    "pid": pid.value,
                    "rect": (rect.left, rect.top, rect.right, rect.bottom),
                }
            except Exception:
                return None

        def simulate_key(self, vk: int, down: bool = True, up: bool = True) -> bool:
            """Simulate key press using SendInput."""
            try:
                from ctypes import wintypes
                INPUT_KEYBOARD = 1
                KEYEVENTF_KEYUP = 0x0002

                class KEYBDINPUT(ctypes.Structure):
                    _fields_ = [
                        ("wVk", wintypes.WORD),
                        ("wScan", wintypes.WORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", wintypes.ULONG_PTR),
                    ]

                class INPUT(ctypes.Structure):
                    _fields_ = [
                        ("type", wintypes.DWORD),
                        ("ki", KEYBDINPUT),
                    ]

                inputs = []
                if down:
                    inputs.append(INPUT(INPUT_KEYBOARD, KEYBDINPUT(vk, 0, 0, 0, 0)))
                if up:
                    inputs.append(INPUT(INPUT_KEYBOARD, KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP, 0, 0)))

                arr = (INPUT * len(inputs))(*inputs)
                result = user32.SendInput(len(inputs), ctypes.byref(arr), ctypes.sizeof(INPUT))
                return result == len(inputs)
            except Exception:
                return False

        def simulate_text(self, text: str) -> bool:
            """Simulate typing text using SendInput with Unicode."""
            try:
                from ctypes import wintypes
                INPUT_KEYBOARD = 1
                KEYEVENTF_UNICODE = 0x0004
                KEYEVENTF_KEYUP = 0x0002

                class KEYBDINPUT(ctypes.Structure):
                    _fields_ = [
                        ("wVk", wintypes.WORD),
                        ("wScan", wintypes.WORD),
                        ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", wintypes.ULONG_PTR),
                    ]

                class INPUT(ctypes.Structure):
                    _fields_ = [
                        ("type", wintypes.DWORD),
                        ("ki", KEYBDINPUT),
                    ]

                inputs = []
                for char in text:
                    code = ord(char)
                    inputs.append(INPUT(INPUT_KEYBOARD, KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)))
                    inputs.append(INPUT(INPUT_KEYBOARD, KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)))

                arr = (INPUT * len(inputs))(*inputs)
                result = user32.SendInput(len(inputs), ctypes.byref(arr), ctypes.sizeof(INPUT))
                return result == len(inputs)
            except Exception:
                return False

        def get_screen_size(self) -> tuple[int, int]:
            """Get primary screen size."""
            width = user32.GetSystemMetrics(0)  # SM_CXSCREEN
            height = user32.GetSystemMetrics(1)  # SM_CYSCREEN
            return (width, height)

        def capture_screen(self, region: tuple[int, int, int, int] | None = None) -> bytes | None:
            """Capture screen using BitBlt."""
            try:
                from ctypes import wintypes
                import io

                hwnd = user32.GetDesktopWindow()
                hdc = user32.GetDC(hwnd)

                if region:
                    left, top, right, bottom = region
                    width = right - left
                    height = bottom - top
                else:
                    left = top = 0
                    width = user32.GetSystemMetrics(0)
                    height = user32.GetSystemMetrics(1)

                hdc_mem = gdi32.CreateCompatibleDC(hdc)
                hbmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
                gdi32.SelectObject(hdc_mem, hbmp)
                gdi32.BitBlt(hdc_mem, 0, 0, width, height, hdc, left, top, 0x00CC0020)  # SRCCOPY

                # Convert to PNG bytes using PIL if available
                try:
                    from PIL import Image
                    bmp_info = wintypes.BITMAP()
                    gdi32.GetObjectW(hbmp, ctypes.sizeof(bmp_info), ctypes.byref(bmp_info))
                    bits = ctypes.create_string_buffer(bmp_info.bmWidthBytes * bmp_info.bmHeight)
                    gdi32.GetBitmapBits(hbmp, len(bits), bits)
                    img = Image.frombuffer(
                        "RGB",
                        (bmp_info.bmWidth, bmp_info.bmHeight),
                        bits.raw,
                        "raw",
                        "BGRX",
                        0,
                        1
                    )
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    png_bytes = buf.getvalue()
                finally:
                    gdi32.DeleteObject(hbmp)
                    gdi32.DeleteDC(hdc_mem)
                    user32.ReleaseDC(hwnd, hdc)

                return png_bytes
            except Exception:
                return None


    # Load GDI32 for screen capture
    gdi32 = ctypes.windll.gdi32

else:
    # macOS/Linux stub implementations
    class WindowsPlatform(PlatformInterface):
        """Stub implementation for non-Windows platforms."""

        def register_hotkey(self, hotkey_id: int, modifiers: int, vk: int, callback: Callable) -> bool:
            return False

        def unregister_hotkey(self, hotkey_id: int) -> bool:
            return False

        def start_hotkey_listener(self) -> None:
            pass

        def stop_hotkey_listener(self) -> None:
            pass

        def set_startup_enabled(self, enabled: bool) -> bool:
            return False

        def is_startup_enabled(self) -> bool:
            return False

        def get_active_window_info(self) -> dict[str, Any] | None:
            return None

        def simulate_key(self, vk: int, down: bool = True, up: bool = True) -> bool:
            return False

        def simulate_text(self, text: str) -> bool:
            return False

        def get_screen_size(self) -> tuple[int, int]:
            return (1920, 1080)

        def capture_screen(self, region: tuple[int, int, int, int] | None = None) -> bytes | None:
            return None


# Global platform instance
_platform: PlatformInterface | None = None


def get_platform() -> PlatformInterface:
    """Get the platform interface singleton."""
    global _platform
    if _platform is None:
        _platform = WindowsPlatform()
    return _platform


# Convenience functions
def register_hotkey(hotkey_id: int, modifiers: int, vk: int, callback: Callable) -> bool:
    return get_platform().register_hotkey(hotkey_id, modifiers, vk, callback)


def unregister_hotkey(hotkey_id: int) -> bool:
    return get_platform().unregister_hotkey(hotkey_id)


def start_hotkey_listener() -> None:
    get_platform().start_hotkey_listener()


def stop_hotkey_listener() -> None:
    get_platform().stop_hotkey_listener()


def set_startup_enabled(enabled: bool) -> bool:
    return get_platform().set_startup_enabled(enabled)


def is_startup_enabled() -> bool:
    return get_platform().is_startup_enabled()


def get_active_window_info() -> dict[str, Any] | None:
    return get_platform().get_active_window_info()


def simulate_key(vk: int, down: bool = True, up: bool = True) -> bool:
    return get_platform().simulate_key(vk, down, up)


def simulate_text(text: str) -> bool:
    return get_platform().simulate_text(text)


def get_screen_size() -> tuple[int, int]:
    return get_platform().get_screen_size()


def capture_screen(region: tuple[int, int, int, int] | None = None) -> bytes | None:
    return get_platform().capture_screen(region)