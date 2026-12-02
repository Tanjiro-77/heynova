"""Global hotkeys using Win32 RegisterHotKey on Windows (with non-Windows safe fallback)."""

from __future__ import annotations

import ctypes
import sys
import threading

from PySide6.QtCore import QObject, Signal

if sys.platform == "win32":
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UnregisterHotKey.restype = wintypes.BOOL
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = wintypes.BOOL
    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostThreadMessageW.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
else:
    user32 = None  # type: ignore[assignment]
    kernel32 = None  # type: ignore[assignment]

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_VK_MAP = {
    "SPACE": 0x20,
    "RETURN": 0x0D,
    "ENTER": 0x0D,
    "TAB": 0x09,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
}


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    """Parse strings like 'Ctrl+Alt+Space' into (modifiers, vk_code)."""
    parts = [p.strip().upper() for p in spec.split("+") if p.strip()]
    if not parts:
        return None
    mods = MOD_NOREPEAT
    key_part = parts[-1]
    for mod in parts[:-1]:
        if mod in {"CTRL", "CONTROL"}:
            mods |= MOD_CONTROL
        elif mod == "ALT":
            mods |= MOD_ALT
        elif mod == "SHIFT":
            mods |= MOD_SHIFT
        elif mod in {"WIN", "SUPER"}:
            mods |= MOD_WIN
        else:
            return None

    if key_part in _VK_MAP:
        return mods, _VK_MAP[key_part]
    if len(key_part) == 1 and key_part.isalnum():
        return mods, ord(key_part)
    if key_part.startswith("F") and key_part[1:].isdigit():
        fn = int(key_part[1:])
        if 1 <= fn <= 24:
            return mods, 0x6F + fn
    return None


class HotkeyManager(QObject):
    """Registers global hotkeys on a dedicated Win32 message thread."""

    triggered = Signal(str)

    def __init__(self, bindings: dict[str, str]) -> None:
        super().__init__()
        self.bindings = bindings
        self.status: dict[str, bool] = {}
        self._thread_id: int | None = None
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._ready = threading.Event()

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(timeout=1.5)

    def stop(self) -> None:
        if user32 is not None and self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _run_loop(self) -> None:
        if user32 is None or kernel32 is None:
            for action in self.bindings:
                self.status[action] = False
            self._ready.set()
            return
        self._thread_id = kernel32.GetCurrentThreadId()
        id_to_action: dict[int, str] = {}

        for idx, (action, spec) in enumerate(self.bindings.items(), start=1):
            parsed = parse_hotkey(spec)
            if parsed is None:
                self.status[action] = False
                continue
            mods, vk = parsed
            ok = bool(user32.RegisterHotKey(None, idx, mods, vk))
            self.status[action] = ok
            if ok:
                id_to_action[idx] = action

        msg = wintypes.MSG()
        # Force creation of a Win32 message queue before signaling ready so stop() never races
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._ready.set()

        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                action = id_to_action.get(int(msg.wParam))
                if action:
                    self.triggered.emit(action)

        for hotkey_id in id_to_action:
            user32.UnregisterHotKey(None, hotkey_id)
