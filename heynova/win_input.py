"""Windows-only Input Utilities: SendInput, EnumDisplayMonitors, DPI coordinate normalization.

Provides low-level Windows input simulation with multi-monitor and DPI awareness.
Essential for reliable cursor positioning and input across virtual desktop configurations.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import List, Optional, Tuple, NamedTuple

# Win32 API loading with proper error handling
try:
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
except OSError:
    _user32 = None  # type: ignore
    _gdi32 = None  # type: ignore


# Constants from Win32 API
# SendInput flags
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x0100

# Virtual key codes
VK_ESCAPE = 0x1B
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_CONTROL_R = 0xA3
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2

# GetSystemMetrics constants
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
SM_CXDIGISCR = 90
SM_CYDESK = 2

# EnumDisplayMonitors constants
MONITOR_DEFAULTTODEVICE = 2

# Monitor flags
MONITORINFOF_PRIMARY = 0x00000001
MONITORINFOF_ALL = 0x00000002


class RECT(ctypes.Structure):
    """Win32 RECT structure."""
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class POINT(ctypes.Structure):
    """Win32 POINT structure."""
    _fields_ = [
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    """Mouse low-level hook structure (not used here but defined for completeness)."""
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MONITORINFO(ctypes.Structure):
    """Win32 MONITORINFO structure for monitor information."""
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class MONITORINFOEX(ctypes.Structure):
    """Extended MONITORINFO with device name."""
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class INPUT(ctypes.Structure):
    """Win32 INPUT structure for SendInput."""
    _fields_ = [
        ("type", wintypes.DWORD),
        ("mi", ctypes.c_ulong * 24),  # MouseInput union - size enough for all fields
    ]


class DPI_Aware_ScreenInfo(NamedTuple):
    """Information about screen configuration for DPI-aware operations."""
    virtual_screen_left: int
    virtual_screen_top: int
    virtual_screen_width: int
    virtual_screen_height: int
    dpi_x: int
    dpi_y: int


def _ensure_user32() -> bool:
    """Check if user32.dll is available."""
    return _user32 is not None


def get_virtual_screen_bounds() -> Tuple[int, int, int, int]:
    """Get virtual screen bounds (left, top, width, height).

    Returns:
        Tuple of (left, top, width, height) in virtual screen coordinates.
        Virtual screen spans all monitors including extended areas.
    """
    if not _ensure_user32():
        return 0, 0, 1920, 1080

    left = _user32.GetSystemMetric(SM_XVIRTUALSCREEN)
    top = _user32.GetSystemMetric(SM_YVIRTUALSCREEN)
    width = _user32.GetSystemMetric(SM_CXVIRTUALSCREEN)
    height = _user32.GetSystemMetric(SM_CYVIRTUALSCREEN)

    return int(left), int(top), int(width), int(height)


def get_virtual_screen_rect() -> RECT:
    """Get the virtual screen rectangle."""
    if not _ensure_user32():
        result = RECT()
        result.left, result.top, result.right, result.bottom = 0, 0, 1920, 1080
        return result

    rect = RECT()
    _user32.SystemParametersInfoW(0x3F, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA doesn't work for virtual screen

    # Use GetSystemMetrics for virtual screen
    rect.left = _user32.GetSystemMetric(SM_XVIRTUALSCREEN)
    rect.top = _user32.GetSystemMetric(SM_YVIRTUALSCREEN)
    rect.right = rect.left + _user32.GetSystemMetric(SM_CXVIRTUALSCREEN)
    rect.bottom = rect.top + _user32.GetSystemMetric(SM_CYVIRTUALSCREEN)

    return rect


def get_monitor_count() -> int:
    """Get the number of active monitors."""
    if not _ensure_user32():
        return 1

    count = 0
    def enum_monitors_proc(hmonitor, hdc, lprcMonitor, dwData) -> int:
        nonlocal count
        count += 1
        return 1  # Continue enumeration

    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(RECT), ctypes.c_ulong)
    cb = callback_type(enum_monitors_proc)

    _user32.EnumDisplayMonitors(None, None, cb, 0)
    return count


def get_monitor_info(index: int = 0, include_device_name: bool = False) -> Optional[MONITORINFOEX if include_device_name else MONITORINFO]:
    """Get information about a specific monitor by index.

    Args:
        index: Monitor index (0-based). Primary monitor is typically 0.
        include_device_name: Whether to include device name in the result.

    Returns:
        MONITORINFO or MONITORINFOEX structure, or None if not found.
    """
    if not _ensure_user32():
        return None

    monitors = get_all_monitors()
    if index >= len(monitors):
        return None

    info: MONITORINFOEX if include_device_name else MONITORINFO
    if include_device_name:
        info = MONITORINFOEX()
        info.cbSize = ctypes.sizeof(MONITORINFOEX)
    else:
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)

    hmonitor = monitors[index].hmonitor
    if _user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
        return info
    return None


class MonitorInfo(NamedTuple):
    """Information about a single monitor."""
    left: int
    top: int
    right: int  # exclusive
    bottom: int  # exclusive
    width: int
    height: int
    device_name: str
    is_primary: bool


def get_all_monitors() -> List[MonitorInfo]:
    """Get information about all active monitors.

    Returns:
        List of MonitorInfo structures for each monitor.
    """
    monitors = []

    if not _ensure_user32():
        # Return a single default monitor
        return [MonitorInfo(0, 0, 1920, 1080, 1920, 1080, "Default", True)]

    class MonitorData(ctypes.Structure):
        _fields_ = [
            ("hmonitor", ctypes.c_void_p),
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("device_name", wintypes.WCHAR * 32),
        ]

    # Use a wrapper structure to collect monitor info during enumeration
    monitor_list: List[MonitorInfo] = []

    def enum_proc(hmonitor, hdc, lprcMonitor, dwData) -> int:
        # Get monitor info
        mi = MONITORINFOEX()
        mi.cbSize = ctypes.sizeof(MONITORINFOEX)

        if _user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
            is_primary = bool(mi.dwFlags & MONITORINFOF_PRIMARY)
            left, top = mi.rcMonitor.left, mi.rcMonitor.top
            right, bottom = mi.rcMonitor.right, mi.rcMonitor.bottom

            monitor_list.append(MonitorInfo(
                left=left,
                top=top,
                right=right,
                bottom=bottom,
                width=right - left,
                height=bottom - top,
                device_name=mi.szDevice,
                is_primary=is_primary
            ))
        return 1  # Continue enumeration

    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(RECT), ctypes.c_ulong)
    cb = callback_type(enum_proc)

    _user32.EnumDisplayMonitors(None, None, cb, 0)

    # Sort by primary monitor first, then by position
    monitor_list.sort(key=lambda m: (not m.is_primary, m.left, m.top))

    return monitor_list


def get_primary_monitor() -> Optional[MonitorInfo]:
    """Get information about the primary monitor."""
    monitors = get_all_monitors()
    for m in monitors:
        if m.is_primary:
            return m
    return monitors[0] if monitors else None


def pixel_to_virtual_absolute(x: int, y: int) -> Tuple[int, int]:
    """Convert pixel coordinates to SendInput absolute coordinates.

    SendInput uses absolute coordinates normalized to [0, 65535] across the
    entire virtual screen (all monitors combined).

    Args:
        x, y: Pixel coordinates in virtual screen space.

    Returns:
        Tuple of (abs_x, abs_y) in the 0-65535 range for SendInput.
    """
    left, top, width, height = get_virtual_screen_bounds()

    if width <= 0 or height <= 0:
        return 0, 0

    # Normalize to 0-65535 range
    # The coordinate is calculated as: (x - left) * 65535 / (width - 1)
    abs_x = int((x - left) * 65535 / max(width - 1, 1))
    abs_y = int((y - top) * 65535 / max(height - 1, 1))

    # Clamp to valid range
    abs_x = max(0, min(65535, abs_x))
    abs_y = max(0, min(65535, abs_y))

    return abs_x, abs_y


def virtual_absolute_to_pixel(abs_x: int, abs_y: int) -> Tuple[int, int]:
    """Convert SendInput absolute coordinates back to pixel coordinates.

    Args:
        abs_x, abs_y: Absolute coordinates in [0, 65535] range.

    Returns:
        Tuple of (x, y) in virtual screen pixel coordinates.
    """
    left, top, width, height = get_virtual_screen_bounds()

    if width <= 0 or height <= 0:
        return 0, 0

    x = left + int(abs_x * (width - 1) / 65535)
    y = top + int(abs_y * (height - 1) / 65535)

    return x, y


def pixel_to_monitor_coords(x: int, y: int) -> Tuple[int, int, int, int]:
    """Convert pixel coordinates to per-monitor normalized coordinates.

    For use with MOUSEEVENTF_ABSOLUTE without MOUSEEVENTF_VIRTUALDESK,
    which uses the primary monitor's coordinate space.

    Args:
        x, y: Pixel coordinates in virtual screen space.

    Returns:
        Tuple of (norm_x, norm_y, monitor_width, monitor_height) where
        norm_x and norm_y are in [0, 65535] for the primary monitor.
    """
    primary = get_primary_monitor()
    if primary is None:
        return 0, 0, 1920, 1080

    # Translate to primary monitor coordinates
    px = x - primary.left
    py = y - primary.top

    # Normalize to primary monitor dimensions
    pw = max(primary.width - 1, 1)
    ph = max(primary.height - 1, 1)

    norm_x = int(px * 65535 / pw)
    norm_y = int(py * 65535 / ph)

    return max(0, min(65535, norm_x)), max(0, min(65535, norm_y)), primary.width, primary.height


def get_current_cursor_pos() -> Tuple[int, int]:
    """Get current cursor position in virtual screen pixel coordinates.

    Returns:
        Tuple of (x, y) pixel coordinates.
    """
    if not _ensure_user32():
        return 0, 0

    pt = POINT()
    if _user32.GetCursorPos(ctypes.byref(pt)):
        left, top, _, _ = get_virtual_screen_bounds()
        return int(pt.x - left), int(pt.y - top)
    return 0, 0


def set_cursor_pos(x: int, y: int) -> bool:
    """Move cursor to specified pixel coordinates in virtual screen space.

    Uses MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK for virtual desktop
    coordinate space, supporting multi-monitor setups.

    Args:
        x, y: Target pixel coordinates in virtual screen space.

    Returns:
        True if cursor was moved successfully.
    """
    if not _ensure_user32():
        return False

    left, top, width, height = get_virtual_screen_bounds()

    # Convert to absolute coordinates
    abs_x, abs_y = pixel_to_virtual_absolute(x, y)

    # Build SENDINPUT structure manually
    # MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
    # Since we can't use the INPUT union easily with ctypes, we use the lower-level approach

    # Set cursor position via SetCursorPos is simpler and works with screen coordinates
    # But for virtual desktop, we need to offset by virtual screen origin
    screen_x = x + left
    screen_y = y + top

    return bool(_user32.SetCursorPos(screen_x, screen_y))


def send_mouse_move(x: int, y: int, absolute: bool = True, virtual_desk: bool = True) -> bool:
    """Move the mouse cursor using SendInput.

    Args:
        x, y: Target coordinates.
        absolute: If True, treat as absolute coordinates. If False, relative movement.
        virtual_desk: Use virtual desktop coordinate space (spanning all monitors).

    Returns:
        True if the input was sent successfully.
    """
    if not _ensure_user32():
        return False

    flags = MOUSEEVENTF_MOVE

    if absolute:
        flags |= MOUSEEVENTF_ABSOLUTE

    if virtual_desk and absolute:
        flags |= MOUSEEVENTF_VIRTUALDESK

    if absolute:
        abs_x, abs_y = pixel_to_virtual_absolute(x, y)
    else:
        abs_x, abs_y = x, y

    # Use the lower-level SendInput via direct calls
    # We need to use INPUT structure

    # Define MOUSEINPUT structure
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    # Define INPUT union
    class INPUT_U(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
        ]

    class INPUT_STRUCT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("u", INPUT_U),
        ]

    # Set up the input
    input = INPUT_STRUCT()
    input.type = 0  # INPUT_MOUSE
    input.u.mi.dx = abs_x
    input.u.mi.dy = abs_y
    input.u.mi.mouseData = 0
    input.u.mi.dwFlags = flags
    input.u.mi.time = 0
    input.u.mi.dwExtraInfo = 0

    # Call SendInput
    n_inputs = 1
    input_array = (INPUT_STRUCT * n_inputs)(input)

    if hasattr(_user32, 'SendInput'):
        result = _user32.SendInput(n_inputs, input_array, ctypes.sizeof(INPUT_STRUCT))
        return result == n_inputs

    return False


def send_mouse_click(button: str = "left", relative_to: Optional[Tuple[int, int]] = None) -> bool:
    """Send a mouse click using SendInput.

    Args:
        button: Which button to click - "left", "right", or "middle".
        relative_to: Optional (x, y) to move cursor before clicking. If None, clicks at current position.

    Returns:
        True if the click was sent successfully.
    """
    if not _ensure_user32():
        return False

    if relative_to is not None:
        send_mouse_move(relative_to[0], relative_to[1])

    # Get click flags
    if button == "left":
        down_flag = MOUSEEVENTF_LEFTDOWN
        up_flag = MOUSEEVENTF_LEFTUP
    elif button == "right":
        down_flag = MOUSEEVENTF_RIGHTDOWN
        up_flag = MOUSEEVENTF_RIGHTUP
    elif button == "middle":
        down_flag = MOUSEEVENTF_MIDDLEDOWN
        up_flag = MOUSEEVENTF_MIDDLEUP
    else:
        return False

    # Build click sequence
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class INPUT_U(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
        ]

    class INPUT_STRUCT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("u", INPUT_U),
        ]

    inputs = []

    # Mouse down
    down = INPUT_STRUCT()
    down.type = 0
    down.u.mi.dwFlags = down_flag
    inputs.append(down)

    # Mouse up
    up = INPUT_STRUCT()
    up.type = 0
    up.u.mi.dwFlags = up_flag
    inputs.append(up)

    input_array = (INPUT_STRUCT * len(inputs))(*inputs)

    if hasattr(_user32, 'SendInput'):
        result = _user32.SendInput(len(inputs), input_array, ctypes.sizeof(INPUT_STRUCT))
        return result == len(inputs)

    return False


def get_dpi_for_monitor(monitor_index: int = 0) -> Tuple[int, int]:
    """Get DPI for a specific monitor.

    Args:
        monitor_index: Index of the monitor (0 = primary).

    Returns:
        Tuple of (dpi_x, dpi_y). Returns (96, 96) if detection fails.
    """
    monitors = get_all_monitors()
    if monitor_index >= len(monitors):
        monitor_index = 0

    # Get monitor handle
    if not _ensure_user32():
        return 96, 96

    def enum_proc(hmonitor, hdc, lprcMonitor, dwData) -> int:
        monitors.append((hmonitor, hdc))
        return 1

    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(RECT), ctypes.c_ulong)

    # Find the monitor
    target_idx = 0
    found_hmonitor = None

    def find_monitor(hmonitor, hdc, lprcMonitor, dwData) -> int:
        nonlocal found_hmonitor, target_idx
        if target_idx == monitor_index:
            found_hmonitor = hmonitor
            return 0  # Stop enumeration
        target_idx += 1
        return 1  # Continue

    cb = callback_type(find_monitor)
    _user32.EnumDisplayMonitors(None, None, cb, 0)

    if found_hmonitor is None:
        return 96, 96

    # Get DPI using GetDpiForMonitor (available on Windows 8.1+)
    # We need to load it dynamically since it may not be available on older versions
    try:
        # Try to get shcore.dll for per-monitor DPI
        try:
            _shcore = ctypes.windll.shcore
        except OSError:
            # Fall back to system DPI
            return 96, 96

        # Define GetDpiForMonitor
        # DPI_AWARENESS_CONTEXT can be DT_NONE = -1, or explicit awareness levels
        MDT_EFFECTIVE_DPI = 0

        _shcore.GetDpiForMonitor.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        _shcore.GetDpiForMonitor.restype = ctypes.c_int

        dpi_x = ctypes.c_int(96)
        dpi_y = ctypes.c_int(96)

        result = _shcore.GetDpiForMonitor(found_hmonitor, MDT_EFFECTIVE_DPI, ctypes.byref(dpi_x), ctypes.byref(dpi_y))

        if result == 0:
            return dpi_x.value, dpi_y.value
    except Exception:
        pass

    return 96, 96


def get_system_dpi() -> Tuple[int, int]:
    """Get system DPI (horizontal, vertical).

    Returns:
        DPI values, typically 96, 120, 144, or similar.
    """
    if not _ensure_user32():
        return 96, 96

    # Get DPI for the primary monitor
    return get_dpi_for_monitor(0)


def normalize_coords_to_dpi(x: int, y: int, source_dpi: Tuple[int, int] = (96, 96), target_dpi: Tuple[int, int] = (96, 96)) -> Tuple[int, int]:
    """Convert coordinates from one DPI scale to another.

    Args:
        x, y: Original coordinates.
        source_dpi: DPI of the source (e.g., (96, 96) for 100% scaling).
        target_dpi: Target DPI scale.

    Returns:
        Coordinates normalized to target DPI.
    """
    dpi_x_ratio = target_dpi[0] / max(source_dpi[0], 1)
    dpi_y_ratio = target_dpi[1] / max(source_dpi[1], 1)

    return int(x * dpi_x_ratio), int(y * dpi_y_ratio)


# Convenience functions for common operations
def move_and_click(x: int, y: int, button: str = "left", duration_ms: float = 0.0) -> bool:
    """Move cursor to position and click.

    Args:
        x, y: Target coordinates.
        button: Button to click.
        duration_ms: Optional smooth movement time in milliseconds.

    Returns:
        True if operation succeeded.
    """
    if not send_mouse_move(x, y):
        return False

    if duration_ms > 0:
        time.sleep(duration_ms / 1000.0)

    return send_mouse_click(button)


# Import time for sleep functionality
import time