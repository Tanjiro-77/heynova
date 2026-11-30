"""Windows target capture, safe text insertion, and media/system key simulation."""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

VK_CONTROL = 0x11
VK_C = 0x43
VK_V = 0x56
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


@dataclass
class TargetWindow:
    hwnd: int
    title: str


def get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def capture_foreground_target(exclude_hwnds: set[int] | None = None) -> TargetWindow | None:
    """Capture the active target window (falling back to top non-excluded window if pill was clicked)."""
    excl = exclude_hwnds or set()
    hwnd = user32.GetForegroundWindow()
    if hwnd and hwnd not in excl:
        return TargetWindow(hwnd=hwnd, title=get_window_title(hwnd))

    # If the notch itself was clicked, walk down Z-order for the real target app underneath
    cur = user32.GetTopWindow(0)
    GW_HWNDNEXT = 2
    for _ in range(80):
        if not cur:
            break
        if cur not in excl and user32.IsWindowVisible(cur):
            title = get_window_title(cur)
            if title and title not in {"HeyNova", "Program Manager", "Windows Input Experience"}:
                return TargetWindow(hwnd=cur, title=title)
        cur = user32.GetWindow(cur, GW_HWNDNEXT)
    return None


def _focus_target(hwnd: int) -> bool:
    if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
        return False
    if user32.GetForegroundWindow() == hwnd:
        return True
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
    attached_fg = bool(fg_tid and fg_tid != cur_tid and user32.AttachThreadInput(cur_tid, fg_tid, True))
    attached_tgt = bool(tgt_tid and tgt_tid != cur_tid and user32.AttachThreadInput(cur_tid, tgt_tid, True))
    try:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE if minimized
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
    finally:
        if attached_tgt:
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
    time.sleep(0.08)
    return user32.GetForegroundWindow() == hwnd


def _open_clipboard_retry(retries: int = 5) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.025)
    return False


def _get_clipboard_text() -> str | None:
    if not _open_clipboard_retry():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _set_clipboard_text(text: str) -> bool:
    data = (text + "\0").encode("utf-16-le")
    if not _open_clipboard_retry():
        return False
    try:
        user32.EmptyClipboard()
        h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h_mem:
            return False
        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            kernel32.GlobalFree(h_mem)
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h_mem)
        user32.SetClipboardData(CF_UNICODETEXT, h_mem)
        return True
    finally:
        user32.CloseClipboard()


def _send_ctrl_key(vk_code: int) -> None:
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(vk_code, 0, 0, 0)
    time.sleep(0.02)
    user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def insert_text_safely(target: TargetWindow | None, text: str) -> tuple[bool, str]:
    """Verify the target window is still focused (or restore it) and paste text safely."""
    if not text:
        return False, "Nothing to insert."
    if target is None:
        return False, "No target text field was captured."
    if not _focus_target(target.hwnd):
        return False, "Target window is closed or could not be refocused."

    prev_clip = _get_clipboard_text()
    if not _set_clipboard_text(text):
        return False, "Could not access the Windows clipboard."

    _send_ctrl_key(VK_V)
    time.sleep(0.18)

    if prev_clip is not None:
        _set_clipboard_text(prev_clip)

    return True, f"Inserted into {target.title or 'active window'}."


def read_selected_text(target: TargetWindow | None) -> str:
    """Copy currently selected text from the target window without losing clipboard."""
    if target is None or not _focus_target(target.hwnd):
        return ""
    prev_clip = _get_clipboard_text()
    _set_clipboard_text("")
    _send_ctrl_key(VK_C)
    time.sleep(0.09)
    selected = _get_clipboard_text() or ""
    if prev_clip is not None:
        _set_clipboard_text(prev_clip)
    return selected.strip()


def send_virtual_key(vk_code: int, repeat: int = 1) -> None:
    for _ in range(max(1, repeat)):
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)
