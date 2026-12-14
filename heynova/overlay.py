"""Native Win32 layered-window Desktop Shell overlay for HeyNova.

Provides an in-process, capture-excluded (WDA_EXCLUDEFROMCAPTURE) overlay
consisting of three synchronized components rendered at 60 fps via Win32
UpdateLayeredWindow (premultiplied 32-bpp BGRA DIBSection):

1. Aura   -- Breathing monitor-edge glow around the active screen.
2. Comet  -- Soft cursor glow blob with expanding click-ripple rings.
3. HUD    -- Top-center glass status card ("Nova Agent") with hover-expanded
             task/activity timeline via GetCursorPos polling.

Uses HeyNova's physical-only Escape hook (EscGuard) for emergency stop.
On non-Windows platforms all classes degrade cleanly to no-op stubs.
"""

from __future__ import annotations

import ctypes
import logging
import math
import os
import platform
import queue
import sys
import threading
import time
import traceback
from ctypes import wintypes
from typing import Any, Callable, Dict, List, Optional, Tuple

_IS_WINDOWS = platform.system() == "Windows"


def _dpi_aware() -> None:
    """Enable Per-Monitor v2 DPI awareness (fallback to Per-Monitor v1)."""
    if not _IS_WINDOWS:
        return
    try:
        u = ctypes.windll.user32
        u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        if u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:  # noqa: BLE001
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:  # noqa: BLE001
        pass


if _IS_WINDOWS:
    _dpi_aware()

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

log = logging.getLogger("heynova.overlay")

try:
    from heynova.esc_guard import EscGuard
except Exception:  # noqa: BLE001
    EscGuard = None  # type: ignore[assignment,misc]

# ---------------------------------------------------------------------------
# Color palettes & helpers (cross-platform pure math/PIL)
# ---------------------------------------------------------------------------

PALETTES: Dict[str, List[str]] = {
    "live": ["#0A84FF", "#3FA9FF", "#7CD4FF", "#2F8CFF", "#1467F5", "#4FB3FF"],
    "ok": ["#30D158", "#4ADE80", "#22C55E", "#5EEA8C", "#2FBF6B", "#3DD66E"],
    "warn": ["#FF9F0A", "#FFB340", "#FF9F0A", "#FFC069", "#FF9F0A", "#FFAD2E"],
    "bad": ["#FF453A", "#FF6961", "#FF375F", "#FF453A", "#FF7A70", "#FF5A50"],
}
ACCENT: Dict[str, str] = {
    "live": "#4FB3FF",
    "ok": "#3DD66E",
    "warn": "#FFB340",
    "bad": "#FF6961",
}

DONE_LABEL: Dict[str, Tuple[str, str]] = {
    "done": ("Done", "ok"),
    "failed": ("Couldn't finish", "bad"),
    "error": ("Error", "bad"),
    "stopped": ("Stopped", "warn"),
    "interrupted": ("Paused", "warn"),
    "max_steps": ("Step limit", "warn"),
}
SOURCE_LABEL: Dict[str, str] = {"voice": "via Voice", "hermes": "via Hermes"}
MAX_ROWS = 8
CARD_R = 20

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
WDA_EXCLUDEFROMCAPTURE = 0x11


def premul(img: Image.Image) -> np.ndarray:
    """Convert PIL RGBA (straight alpha) into premultiplied BGRA uint8 array."""
    a = np.asarray(img.convert("RGBA"), dtype=np.uint16)
    out = np.empty(a.shape, dtype=np.uint8)
    al = a[..., 3]
    out[..., 0] = (a[..., 2] * al // 255).astype(np.uint8)
    out[..., 1] = (a[..., 1] * al // 255).astype(np.uint8)
    out[..., 2] = (a[..., 0] * al // 255).astype(np.uint8)
    out[..., 3] = al.astype(np.uint8)
    return out


def hexrgb(h: str) -> Tuple[int, int, int]:
    """Parse #RRGGBB hex string into (r, g, b) tuple."""
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def make_lut(colors: List[str]) -> np.ndarray:
    """Build 256 x 3 float32 cyclic RGB lookup table."""
    pts = [hexrgb(c) for c in colors] + [hexrgb(colors[0])]
    n = len(pts) - 1
    lut = np.zeros((256, 3), np.float32)
    for i in range(256):
        f = i / 256 * n
        k = int(f)
        t = f - k
        a, b = pts[k], pts[k + 1]
        lut[i] = [a[j] + (b[j] - a[j]) * t for j in range(3)]
    return lut


def ease_out(t: float) -> float:
    """Cubic ease-out curve clamped to [0, 1]."""
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def rr_mask(w: int, h: int, r: float, ss: int = 4) -> Image.Image:
    """Supersampled anti-aliased rounded-rectangle alpha mask."""
    w = max(1, int(w))
    h = max(1, int(h))
    m = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle(
        [(0, 0), (w * ss - 1, h * ss - 1)],
        radius=max(0.0, r * ss),
        fill=255,
    )
    return m.resize((w, h), Image.LANCZOS)


def circle_mask(d: int, ss: int = 4) -> Image.Image:
    """Supersampled anti-aliased circle alpha mask."""
    d = max(1, int(d))
    m = Image.new("L", (d * ss, d * ss), 0)
    ImageDraw.Draw(m).ellipse([(0, 0), (d * ss - 1, d * ss - 1)], fill=255)
    return m.resize((d, d), Image.LANCZOS)


def angle_map(w: int, h: int, cx: float, cy: float) -> np.ndarray:
    """Quantized 0..255 angle map around (cx, cy)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return ((np.arctan2(yy - cy, xx - cx) / (2.0 * math.pi) + 0.5) * 256.0).astype(np.uint8)


def colorize(amap: np.ndarray, lut: np.ndarray, phase: int) -> Image.Image:
    """Colorize an angle map using a cyclic LUT and integer phase offset."""
    idx = amap + np.uint8(phase & 255)
    rgb = lut[idx].astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, np.full(amap.shape, 255, np.uint8)]), "RGBA")


_FONT_CACHE: Dict[Tuple[str, float], Any] = {}


def font(kind: str, size: float) -> Any:
    """Load and cache Segoe UI TrueType font variants."""
    key = (kind, round(size, 1))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    names = {
        "reg": ["segoeui.ttf", "arial.ttf"],
        "sb": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],
        "b": ["segoeuib.ttf", "arialbd.ttf"],
    }[kind]
    f = None
    fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for n in names:
        try:
            f = ImageFont.truetype(os.path.join(fonts_dir, n), size)
            break
        except OSError:
            continue
    if f is None:
        try:
            f = ImageFont.load_default(size=size)
        except TypeError:
            f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def ellipsize(text: str, fnt: Any, max_w: float) -> str:
    """Truncate text with an ellipsis so rendered width fits within max_w."""
    text = " ".join((text or "").split())
    if fnt.getlength(text) <= max_w:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fnt.getlength(text[:mid].rstrip() + "…") <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "…"


def wrap2(text: str, fnt: Any, max_w: float) -> List[str]:
    """Wrap text into at most two lines with ellipsis on overflow."""
    text = " ".join((text or "").split())
    if fnt.getlength(text) <= max_w:
        return [text]
    words = text.split(" ")
    line, i = "", 0
    while i < len(words) and fnt.getlength((line + " " + words[i]).strip()) <= max_w:
        line = (line + " " + words[i]).strip()
        i += 1
    rest = " ".join(words[i:])
    return [line, ellipsize(rest, fnt, max_w)] if rest else [line]


def wrap_lines(text: str, fnt: Any, max_w: float, max_lines: int) -> List[str]:
    """Word-wrap text up to max_lines, ellipsizing the final line if needed."""
    text = " ".join((text or "").split())
    if not text:
        return [""]
    words = text.split(" ")
    lines: List[str] = []
    i = 0
    while i < len(words) and len(lines) < max_lines:
        line = ""
        while i < len(words) and fnt.getlength((line + " " + words[i]).strip()) <= max_w:
            line = (line + " " + words[i]).strip()
            i += 1
        if not line:
            line = ellipsize(words[i], fnt, max_w)
            i += 1
        lines.append(line)
    if i < len(words):
        lines[-1] = ellipsize(lines[-1] + " " + " ".join(words[i:]), fnt, max_w)
    return lines


def mmss(ms: float) -> str:
    """Format milliseconds as m:ss."""
    s = max(0, int(ms // 1000))
    return f"{s // 60}:{s % 60:02d}"


def spaced_text(d: ImageDraw.ImageDraw, xy: Tuple[float, float], text: str, fnt: Any, fill: Any, sp: float) -> float:
    """Draw letter-spaced uppercase label text."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=fnt, fill=fill)
        x += fnt.getlength(ch) + sp
    return x


def alpha_scaled(img: Image.Image, k: float) -> Image.Image:
    """Scale an RGBA image's alpha channel by factor k."""
    out = img.copy()
    out.putalpha(Image.fromarray((np.asarray(out.split()[3], np.float32) * k).astype(np.uint8)))
    return out


def monitor_icon(px: int, color: Tuple[int, int, int], ss: int = 4) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """Render supersampled monitor icon and return (image, inner_screen_rect)."""
    u = px / 24 * ss
    im = Image.new("RGBA", (px * ss, px * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    stroke = max(1, round(1.75 * u))
    d.rounded_rectangle(
        [(1.5 * u, 2.5 * u), (22.5 * u, 16.5 * u)],
        radius=2.8 * u,
        fill=(6, 12, 24, 240),
        outline=color + (255,),
        width=stroke,
    )
    d.rectangle([(10.4 * u, 16.5 * u), (13.6 * u, 19.3 * u)], fill=color + (255,))
    d.rounded_rectangle([(6.5 * u, 19.3 * u), (17.5 * u, 21.3 * u)], radius=1.0 * u, fill=color + (255,))
    out = im.resize((px, px), Image.LANCZOS)
    inner = (
        int((1.5 * u + stroke) / ss) + 1,
        int((2.5 * u + stroke) / ss) + 1,
        int((22.5 * u - stroke) / ss) - 1,
        int((16.5 * u - stroke) / ss) - 1,
    )
    return out, inner


# ---------------------------------------------------------------------------
# Platform implementation: Win32 (Windows) vs no-op stubs (non-Windows)
# ---------------------------------------------------------------------------

if _IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    WS_EX_LAYERED = 0x00080000
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_TOPMOST = 0x00000008
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    WS_POPUP = 0x80000000
    SW_SHOWNOACTIVATE, SW_HIDE = 4, 0
    ULW_ALPHA = 0x02
    AC_SRC_OVER, AC_SRC_ALPHA = 0x00, 0x01
    HWND_TOPMOST = ctypes.c_void_p(-1)
    SWP_NOSIZE, SWP_NOMOVE, SWP_NOREDRAW, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0008, 0x0010
    PM_REMOVE = 0x0001
    IDC_ARROW = 32512

    LRESULT = getattr(wintypes, "LRESULT", ctypes.c_int64 if ctypes.sizeof(ctypes.c_size_t) == 8 else ctypes.c_long)

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_byte),
            ("BlendFlags", ctypes.c_byte),
            ("SourceConstantAlpha", ctypes.c_byte),
            ("AlphaFormat", ctypes.c_byte),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    HDC, HWND, HGDIOBJ = wintypes.HDC, wintypes.HWND, wintypes.HGDIOBJ
    user32.CreateWindowExW.restype = HWND
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.DefWindowProcW.restype = LRESULT
    user32.DefWindowProcW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetDC.restype = HDC
    user32.GetDC.argtypes = [HWND]
    user32.ReleaseDC.argtypes = [HWND, HDC]
    user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
    user32.DestroyWindow.argtypes = [HWND]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.SetWindowDisplayAffinity.argtypes = [HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        HWND, HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    user32.UpdateLayeredWindow.argtypes = [
        HWND, HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
        HDC, ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
        ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
    ]
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.LoadCursorW.restype = wintypes.HANDLE
    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    gdi32.CreateCompatibleDC.restype = HDC
    gdi32.CreateCompatibleDC.argtypes = [HDC]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.CreateDIBSection.argtypes = [
        HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
    ]
    gdi32.SelectObject.restype = HGDIOBJ
    gdi32.SelectObject.argtypes = [HDC, HGDIOBJ]
    gdi32.DeleteObject.argtypes = [HGDIOBJ]
    gdi32.DeleteDC.argtypes = [HDC]

    _HANDLERS: Dict[int, Any] = {}

    def _wndproc(hwnd: int, msg: int, wp: int, lp: int) -> int:
        h = _HANDLERS.get(hwnd)
        if h is not None:
            try:
                r = h(msg, wp, lp)
                if r is not None:
                    return r
            except Exception:  # noqa: BLE001
                log.error("wndproc: %s", traceback.format_exc())
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    _WNDPROC_REF = WNDPROC(_wndproc)
    _CLASS_NAME = "HeyNovaDesktopOverlay"
    _CLASS_LOCK = threading.Lock()
    _CLASS_DONE = False

    def _register_class() -> None:
        global _CLASS_DONE
        with _CLASS_LOCK:
            if _CLASS_DONE:
                return
            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
            wc.lpfnWndProc = _WNDPROC_REF
            wc.hInstance = kernel32.GetModuleHandleW(None)
            wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
            wc.lpszClassName = _CLASS_NAME
            if not user32.RegisterClassExW(ctypes.byref(wc)):
                err = ctypes.get_last_error()
                if err != 1410:  # ERROR_CLASS_ALREADY_EXISTS
                    raise ctypes.WinError(err)
            _CLASS_DONE = True

    def get_virtual_screen_bounds() -> Tuple[int, int, int, int]:
        """Return (left, top, width, height) of the full Windows virtual desktop."""
        vx = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
        vy = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
        vw = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)) or int(user32.GetSystemMetrics(SM_CXSCREEN)) or 1920
        vh = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)) or int(user32.GetSystemMetrics(SM_CYSCREEN)) or 1080
        return vx, vy, vw, vh

    def get_scale_factor() -> float:
        """Return system DPI scale factor via GetDpiForSystem / 96.0."""
        try:
            dpi = int(user32.GetDpiForSystem())
            if dpi > 0:
                return dpi / 96.0
        except Exception:  # noqa: BLE001
            pass
        return 1.0

    class LayeredWindow:
        """Per-pixel alpha Win32 layered window excluded from screen capture."""

        def __init__(self, w: int, h: int, x: int, y: int, click_through: bool = True, handler: Any = None) -> None:
            _register_class()
            self.w, self.h, self.x, self.y = max(1, int(w)), max(1, int(h)), int(x), int(y)
            ex = (
                WS_EX_LAYERED
                | WS_EX_TOPMOST
                | WS_EX_TOOLWINDOW
                | WS_EX_NOACTIVATE
                | (WS_EX_TRANSPARENT if click_through else 0)
            )
            self.hwnd = user32.CreateWindowExW(
                ex, _CLASS_NAME, None, WS_POPUP,
                self.x, self.y, self.w, self.h,
                None, None, kernel32.GetModuleHandleW(None), None,
            )
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            if handler is not None:
                _HANDLERS[int(self.hwnd)] = handler
            try:
                user32.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE)
            except Exception:  # noqa: BLE001
                pass
            self._screen_dc = user32.GetDC(None)
            self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = self.w
            bmi.bmiHeader.biHeight = -self.h  # top-down DIB
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            self._bits = ctypes.c_void_p()
            self._bitmap = gdi32.CreateDIBSection(
                self._screen_dc, ctypes.byref(bmi), 0, ctypes.byref(self._bits), None, 0,
            )
            self._old = gdi32.SelectObject(self._mem_dc, self._bitmap)
            self.visible = False
            self._destroyed = False

        def set_array(self, bgra_premul: np.ndarray) -> None:
            if self._destroyed or not self._bits:
                return
            arr = np.ascontiguousarray(bgra_premul)
            ctypes.memmove(self._bits, arr.ctypes.data, arr.nbytes)

        def flush(
            self,
            alpha: int = 255,
            x: Optional[int] = None,
            y: Optional[int] = None,
            h: Optional[int] = None,
        ) -> None:
            if self._destroyed:
                return
            if x is not None and y is not None:
                self.x, self.y = int(x), int(y)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, max(0, min(255, int(alpha))), AC_SRC_ALPHA)
            size = wintypes.SIZE(self.w, self.h if h is None else max(1, min(self.h, int(h))))
            src = wintypes.POINT(0, 0)
            dst = wintypes.POINT(self.x, self.y)
            user32.UpdateLayeredWindow(
                self.hwnd, self._screen_dc, ctypes.byref(dst), ctypes.byref(size),
                self._mem_dc, ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA,
            )

        def show(self) -> None:
            if self._destroyed:
                return
            if not self.visible:
                user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
                user32.SetWindowPos(
                    self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE,
                )
                self.visible = True

        def hide(self) -> None:
            if self._destroyed:
                return
            if self.visible:
                user32.ShowWindow(self.hwnd, SW_HIDE)
                self.visible = False

        def destroy(self) -> None:
            if self._destroyed:
                return
            self._destroyed = True
            _HANDLERS.pop(int(self.hwnd), None)
            try:
                gdi32.SelectObject(self._mem_dc, self._old)
                gdi32.DeleteObject(self._bitmap)
                gdi32.DeleteDC(self._mem_dc)
                user32.ReleaseDC(None, self._screen_dc)
                user32.DestroyWindow(self.hwnd)
            except Exception:  # noqa: BLE001
                pass

    class Aura:
        """Breathing monitor-edge glow rendered via SDF rounded-rect mask + cyclic LUT."""

        def __init__(self, sw: int, sh: int, S: float, x: int = 0, y: int = 0) -> None:
            self.sw, self.sh = int(sw), int(sh)
            self.win = LayeredWindow(self.sw, self.sh, x, y, click_through=True)
            self.buf = np.zeros((self.sh, self.sw, 4), np.uint8)
            yy, xx = np.mgrid[0:self.sh, 0:self.sw].astype(np.float32)
            r = 18.0 * S
            hx, hy = self.sw / 2.0, self.sh / 2.0
            qx = np.abs(xx + 0.5 - hx) - (hx - r)
            qy = np.abs(yy + 0.5 - hy) - (hy - r)
            sd = np.minimum(np.maximum(qx, qy), 0.0) + np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) - r
            d = np.maximum(-sd, 0.0)
            soft = np.clip(1.0 - d / (165.0 * S), 0.0, 1.0) ** 2.2 * 0.40
            core = np.clip(1.0 - d / (72.0 * S), 0.0, 1.0) ** 2.6 * 0.85
            rim = np.clip(1.0 - np.abs(d - 1.2 * S) / (1.9 * S), 0.0, 1.0) * 0.95
            cx = np.clip(1.0 - np.minimum(xx, self.sw - 1 - xx) / (260.0 * S), 0.0, 1.0)
            cy = np.clip(1.0 - np.minimum(yy, self.sh - 1 - yy) / (260.0 * S), 0.0, 1.0)
            w = np.clip((soft + core) * (1.0 + 0.5 * cx * cy) + rim, 0.0, 1.0)
            w8 = (w * 255.0).astype(np.uint8)
            amap = angle_map(self.sw, self.sh, hx, hy)
            B = max(1, min(int(175 * S), self.sw // 2, self.sh // 2))
            self.strips = []
            for sl in [
                (slice(0, B), slice(0, self.sw)),
                (slice(self.sh - B, self.sh), slice(0, self.sw)),
                (slice(B, self.sh - B), slice(0, B)),
                (slice(B, self.sh - B), slice(self.sw - B, self.sw)),
            ]:
                self.strips.append((sl, w8[sl].copy(), amap[sl].copy()))
                self.buf[sl][..., 3] = w8[sl]
            del yy, xx, qx, qy, sd, d, soft, core, rim, cx, cy, w, w8, amap
            self.tone = "live"
            self.lut_cur = make_lut(PALETTES["live"])
            self.lut_from = self.lut_cur.copy()
            self.lut_to = self.lut_cur.copy()
            self.mix_t0 = -1.0
            self.table = self._table(self.lut_cur)
            self.alpha = 0.0
            self.alpha_target = 0.0
            self.alpha_t0 = 0.0
            self.alpha_from = 0.0

        @staticmethod
        def _table(lut: np.ndarray) -> np.ndarray:
            wgt = np.arange(256, dtype=np.float32)[:, None, None] / 255.0
            bgr = lut[None, :, ::-1] * wgt
            return bgr.astype(np.uint8)

        def set_tone(self, tone: str, now: float) -> None:
            if tone == self.tone:
                return
            self.tone = tone
            self.lut_from = self.lut_cur.copy()
            self.lut_to = make_lut(PALETTES.get(tone, PALETTES["live"]))
            self.mix_t0 = now

        def take_over(self, old: "Aura") -> None:
            """Preserve tone, LUT crossfade, and fade alpha when moving to another monitor."""
            self.tone = old.tone
            self.lut_cur = old.lut_cur
            self.lut_from = old.lut_from
            self.lut_to = old.lut_to
            self.mix_t0 = old.mix_t0
            self.table = self._table(self.lut_cur)
            self.alpha = old.alpha
            self.alpha_target = old.alpha_target
            self.alpha_t0 = old.alpha_t0
            self.alpha_from = old.alpha_from

        def fade_to(self, target: float, now: float) -> None:
            if target != self.alpha_target:
                self.alpha_from, self.alpha_target, self.alpha_t0 = self.alpha, target, now

        def frame(self, now: float) -> None:
            if self.mix_t0 >= 0:
                k = min(1.0, (now - self.mix_t0) / 0.6)
                self.lut_cur = self.lut_from + (self.lut_to - self.lut_from) * k
                self.table = self._table(self.lut_cur)
                if k >= 1.0:
                    self.mix_t0 = -1.0
            dur = 0.9 if self.alpha_target > self.alpha_from else 1.4
            self.alpha = self.alpha_from + (self.alpha_target - self.alpha_from) * ease_out((now - self.alpha_t0) / dur)
            if self.alpha <= 0.001 and self.alpha_target == 0:
                self.win.hide()
                return
            phase = int((now / 16.0) * 256) & 255
            for sl, w8, amap in self.strips:
                self.buf[sl][..., :3] = self.table[w8, (amap + np.uint8(phase))]
            self.win.set_array(self.buf)
            wave = 0.66 + 0.34 * (0.5 + 0.5 * math.sin(now * 2.0 * math.pi / 3.6))
            self.win.show()
            self.win.flush(alpha=int(255 * wave * self.alpha))

    class Comet:
        """Soft cursor glow blob with 14-frame expanding click-ripple rings."""

        def __init__(self, S: float) -> None:
            self.size = max(16, int(170 * S))
            s = self.size
            r = s / 2.0
            yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
            d = np.sqrt((xx - r) ** 2 + (yy - r) ** 2) / r
            core = np.clip(1.0 - d / 0.14, 0.0, 1.0) ** 1.4
            c1 = np.clip(1.0 - d / 0.42, 0.0, 1.0) ** 1.8
            c2 = np.clip(1.0 - d / 0.70, 0.0, 1.0) ** 2.4
            img = np.zeros((s, s, 4), np.float32)
            white = np.array([255.0, 255.0, 255.0])
            sky = np.array([120.0, 205.0, 255.0])
            deep = np.array([20.0, 110.0, 245.0])
            col = (
                deep[None, None] * c2[..., None]
                + (sky - deep)[None, None] * c1[..., None]
                + (white - sky)[None, None] * core[..., None]
            )
            alpha = np.clip(core * 0.55 + c1 * 0.42 + c2 * 0.22, 0.0, 1.0)
            img[..., :3] = np.clip(col, 0.0, 255.0)
            img[..., 3] = alpha * 255.0
            self.base = Image.fromarray(img.astype(np.uint8), "RGBA").filter(ImageFilter.GaussianBlur(2.0 * S))
            self.base_pm = premul(self.base)
            self.rings: List[Image.Image] = []
            for i in range(14):
                t = i / 13.0
                sc = 0.35 + (3.2 - 0.35) * ease_out(t)
                rad = 13.0 * S * sc
                a = int(255 * (1.0 - t) ** 1.2)
                im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
                dr = ImageDraw.Draw(im)
                dr.ellipse(
                    [(r - rad, r - rad), (r + rad, r + rad)],
                    outline=(255, 255, 255, a),
                    width=max(1, int(2 * S)),
                )
                glow = im.filter(ImageFilter.GaussianBlur(3.0 * S))
                g = np.asarray(glow).astype(np.float32)
                g[..., 0], g[..., 1], g[..., 2] = 110.0, 195.0, 255.0
                self.rings.append(Image.alpha_composite(Image.fromarray(g.astype(np.uint8), "RGBA"), im))
            self.win = LayeredWindow(s, s, -s, -s, click_through=True)
            self.ripple_t0 = -1.0
            self.prev: Optional[Tuple[int, int]] = None
            self.pos = (-s, -s)

        def trigger_ripple(self, now: float) -> None:
            """Explicitly trigger an expanding click ripple."""
            self.ripple_t0 = now

        def frame(self, now: float, cur: Tuple[int, int], live: bool, ripple_ok: bool) -> None:
            if not live:
                self.win.hide()
                self.prev = None
                return
            if self.prev is not None and ripple_ok and math.hypot(cur[0] - self.prev[0], cur[1] - self.prev[1]) > 70.0:
                self.ripple_t0 = now
            self.prev = cur
            half = self.size // 2
            x, y = cur[0] - half, cur[1] - half
            if self.ripple_t0 >= 0 and now - self.ripple_t0 < 0.62:
                k = min(13, int((now - self.ripple_t0) / 0.62 * 14))
                self.win.set_array(premul(Image.alpha_composite(self.base, self.rings[k])))
            else:
                self.ripple_t0 = -1.0
                self.win.set_array(self.base_pm)
            wave = 0.5 + 0.5 * math.sin(now * 2.0 * math.pi / 3.6)
            self.win.show()
            self.win.flush(alpha=int(150 + 85 * wave), x=x, y=y)

    class Hud:
        """Top-center glass card with hover-expanded task and activity panel."""

        HOVER_GRACE_S = 0.6

        def __init__(self, sw: int, S: float, emit: Optional[Callable[..., None]] = None) -> None:
            self.S, self.sw = S, sw
            self.emit = emit or (lambda *args, **kwargs: None)
            self.ox, self.oy = 0, 0
            self.W = int(500 * S)
            self.WW = int(self.W + 80 * S)
            self.WH = int(660 * S)
            self.px, self.py = int(40 * S), int(16 * S)
            self.win = LayeredWindow(self.WW, self.WH, (sw - self.WW) // 2, 0, click_through=True)
            self.state: Dict[str, Any] = {"phase": "idle"}
            self.expanded = False
            self._away_t0 = -1.0
            self.static: Optional[Image.Image] = None
            self.layout: Dict[str, Any] = {}
            self.dirty = True
            self.show_t0 = -1.0
            self.leave_t0 = -1.0
            self.hint_t0 = -1.0
            self.esc_stop = False
            self.tone = "live"
            self.lut = make_lut(PALETTES["live"])
            self.H = int(84 * S)
            self.content_h = self.H
            self.icon_d = int(34 * S)
            self.icon_pad = int(26 * S)
            gd = self.icon_d + 2 * self.icon_pad
            gm = Image.new("L", (gd, gd), 0)
            cd = self.icon_d + int(6 * S)
            gm.paste(circle_mask(cd), ((gd - cd) // 2, (gd - cd) // 2))
            self.glow_mask = gm
            self._icons: Dict[Tuple[int, int, int], Tuple[Image.Image, Tuple[int, int, int, int]]] = {}

        @staticmethod
        def _in(rect: Any, x: int, y: int) -> bool:
            return bool(rect) and rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]

        def set_pointer(self, x: int, y: int, now: float) -> None:
            if self.state.get("phase", "idle") == "idle" or self.static is None:
                return
            lx, ly = x - self.win.x, y - self.win.y
            over = self._in(self.layout.get("pill_local"), lx, ly) or (
                self.expanded and self._in(self.layout.get("panel_local"), lx, ly)
            )
            if over:
                self._away_t0 = -1.0
                self.set_expanded(True)
            elif self.expanded:
                if self._away_t0 < 0:
                    self._away_t0 = now
                elif now - self._away_t0 > self.HOVER_GRACE_S:
                    self._away_t0 = -1.0
                    self.set_expanded(False)

        def place(self, left: int, top: int, width: int) -> None:
            if (self.ox, self.oy, self.sw) == (left, top, width):
                return
            self.ox, self.oy, self.sw = left, top, width
            self.dirty = True

        def set_expanded(self, value: bool) -> None:
            value = bool(value)
            if value != self.expanded:
                self.expanded = value
                self.dirty = True

        def set_esc_stop(self, value: bool) -> None:
            value = bool(value)
            if value != self.esc_stop:
                self.esc_stop = value
                self.dirty = True

        def set_state(self, s: Dict[str, Any], now: float) -> None:
            prev = self.state.get("phase")
            self.state = s
            ph = s.get("phase", "idle")
            if ph != "idle" and (prev == "idle" or self.show_t0 < 0):
                self.show_t0 = now
                self.leave_t0 = -1.0
                self.hint_t0 = now
                self._away_t0 = -1.0
            elif ph != "idle" and not s.get("leaving"):
                self.leave_t0 = -1.0
            if s.get("leaving") and self.leave_t0 < 0:
                self.leave_t0 = now
            self.dirty = True

        def hide(self) -> None:
            self.state = {"phase": "idle"}
            self.show_t0 = self.leave_t0 = self._away_t0 = -1.0
            self.expanded = False
            self.win.hide()

        def _card(
            self, img: Image.Image, x: int, y: int, w: int, h: int, r: float, top: Tuple[int, ...], bot: Tuple[int, ...], shadow: int = 135,
        ) -> Image.Image:
            S = self.S
            pm = rr_mask(w, h, r)
            sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
            sh_m = Image.new("L", img.size, 0)
            sh_m.paste(pm, (x, y + int(10 * S)))
            sh_m = sh_m.filter(ImageFilter.GaussianBlur(16 * S))
            sh.paste((0, 0, 0, shadow), (0, 0), sh_m)
            img = Image.alpha_composite(img, sh)
            grad = np.zeros((h, w, 4), np.float32)
            t = np.linspace(0, 1, h, dtype=np.float32)[:, None]
            grad[:] = np.array(top, np.float32) + (np.array(bot, np.float32) - np.array(top, np.float32)) * t[..., None]
            card = Image.fromarray(grad.astype(np.uint8), "RGBA")
            card.putalpha(Image.fromarray((np.asarray(pm, np.float32) * (np.asarray(card.split()[3], np.float32) / 255.0)).astype(np.uint8)))
            img.paste(card, (x, y), card)
            inner = rr_mask(w - 2, h - 2, r - 1)
            border_m = pm.copy()
            border_m.paste(Image.new("L", inner.size, 0), (1, 1), inner)
            img.paste(Image.new("RGBA", (w, h), (255, 255, 255, 30)), (x, y), border_m)
            hl_m = Image.new("L", (w, h), 0)
            hl_m.paste(pm.crop((0, 1, w, 2)), (0, 1))
            img.paste(Image.new("RGBA", (w, h), (255, 255, 255, 24)), (x, y), hl_m)
            return img

        def _icon(self, accent: Tuple[int, int, int]) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
            if accent not in self._icons:
                self._icons[accent] = monitor_icon(self.icon_d, accent)
            return self._icons[accent]

        def _render_static(self) -> None:
            S = self.S
            s = self.state
            ph = s.get("phase", "idle")
            done = ph == "done"
            label, tone = ("", "live")
            if done:
                label, tone = DONE_LABEL.get(s.get("status") or "", (s.get("status") or "Finished", "warn"))
            elif ph == "starting":
                label = "Starting"
            elif ph == "stopping":
                label = "Stopping"
            else:
                label = "Working"
            self.tone = tone
            self.lut = make_lut(PALETTES[tone])
            accent = hexrgb(ACCENT[tone])

            f_title, f_chip, f_small, f_body = font("sb", 13 * S), font("sb", 11 * S), font("reg", 11 * S), font("reg", 13 * S)
            f_lab, f_row, f_sub, f_num = font("sb", 9.5 * S), font("reg", 12.5 * S), font("reg", 10.5 * S), font("sb", 10.5 * S)
            W = self.W
            chev_d = int(24 * S)
            x0 = int(64 * S)
            body_right = W - int(16 * S)
            body_w = body_right - x0

            if done:
                text = s.get("summary") or s.get("task") or ""
                lines = wrap_lines(text, f_body, body_w, 2)
            elif ph == "starting":
                secs = int(s.get("loadingFor") or 0)
                lines = ["Waking up the agent…" if secs < 5 else f"Waking up the agent… {secs}s"]
            elif ph == "stopping":
                lines = ["Releasing the mouse…"]
            else:
                lines = [ellipsize(s.get("thought") or s.get("task") or "Looking at the screen…", f_body, body_w)]
            two = len(lines) > 1
            H = int((98 if two else 84) * S)
            self.H = H
            px, py = self.px, self.py
            white = (255, 255, 255)
            muted = (255, 255, 255, 150)

            gap = int(8 * S)
            pad = int(16 * S)
            panel_h = 0
            hist: List[Dict[str, Any]] = list(s.get("history") or [])
            rows = hist[-MAX_ROWS:]
            task_lines: List[str] = []
            row_h = int(36 * S)
            lab_h = int(16 * S)
            line_h = int(17 * S)
            if self.expanded:
                task_lines = wrap_lines(s.get("task") or "", f_row, W - 2 * pad, 3)
                panel_h = pad + lab_h + len(task_lines) * line_h + int(12 * S) + 1 + int(12 * S) + lab_h + int(6 * S)
                panel_h += len(rows) * row_h if rows else int(22 * S)
                panel_h += pad
            content_h = py + H + (gap + panel_h if self.expanded else 0)
            hint_h = int(24 * S)
            total_h = min(self.WH, content_h + int(8 * S) + hint_h + int(20 * S))
            img = Image.new("RGBA", (self.WW, total_h), (0, 0, 0, 0))

            img = self._card(img, px, py, W, H, CARD_R * S, (40, 40, 46, 240), (20, 20, 24, 245))
            d = ImageDraw.Draw(img)

            y1 = py + int(12 * S)
            d.text((px + x0, y1), "Nova Agent", font=f_title, fill=white + (240,))
            tw = f_title.getlength("Nova Agent")
            cx = px + x0 + int(tw + 8 * S)
            chip_h = int(18 * S)
            chip_w = int(f_chip.getlength(label) + 24 * S)
            chip_bg = (accent + (46,)) if done else (accent + (30,))
            chip_m = rr_mask(chip_w, chip_h, chip_h / 2)
            img.paste(Image.new("RGBA", (chip_w, chip_h), chip_bg), (cx, y1 - int(1 * S)), chip_m)
            chip_fsize = float(getattr(f_chip, "size", 11 * S))
            d.text(
                (cx + int(16 * S), y1 - int(1 * S) + (chip_h - chip_fsize) / 2 - 1 * S),
                label,
                font=f_chip,
                fill=(accent + (255,)) if done else (255, 255, 255, 205),
            )
            self.layout["dot"] = (cx + int(7 * S), y1 - int(1 * S) + chip_h // 2)

            chx, chy = px + body_right - chev_d, y1 - int(4 * S)
            cbg, cfg = ((255, 255, 255, 30), (255, 255, 255, 230)) if self.expanded else ((255, 255, 255, 14), (255, 255, 255, 165))
            img.paste(Image.new("RGBA", (chev_d, chev_d), cbg), (chx, chy), circle_mask(chev_d))
            d = ImageDraw.Draw(img)
            ccx, ccy = chx + chev_d / 2, chy + chev_d / 2
            a = 3.6 * S
            dy = -1.6 * S if self.expanded else 1.6 * S
            d.line([(ccx - a, ccy - dy), (ccx, ccy + dy), (ccx + a, ccy - dy)], fill=cfg, width=max(1, int(1.7 * S)), joint="curve")
            self.layout["chev_local"] = (chx, chy, chev_d, chev_d)

            src = SOURCE_LABEL.get(s.get("source") or "", "")
            if src:
                d.text((chx - int(8 * S) - f_small.getlength(src), y1 + int(1 * S)), src, font=f_small, fill=muted)

            yt = py + int(31 * S)
            for i, ln in enumerate(lines):
                d.text((px + x0, yt + i * line_h), ln, font=f_body, fill=white + (235,))

            if ph == "starting":
                meta = f"Up to {s.get('maxSteps')} steps" if s.get("maxSteps") else ""
            elif done:
                n = s.get("steps") if s.get("steps") is not None else (s.get("step") or 0)
                meta = f"{n} step{'' if n == 1 else 's'}"
            else:
                meta = f"Step {s.get('step') or 0} of {s.get('maxSteps')}" if s.get("maxSteps") else f"Step {s.get('step') or 0}"
            self.layout["meta_base"] = meta
            ym = py + H - int(20 * S)
            self.layout["meta_pos"] = (px + body_right, ym, f_small)
            bar_right = px + body_right - int(f_small.getlength(meta + " · 00:00") + 10 * S)
            self.layout["bar"] = (px + x0, ym + int(4 * S), max(int(40 * S), bar_right - (px + x0)), max(2, int(3 * S)))
            bx, by, bw, bh = self.layout["bar"]
            img.paste(Image.new("RGBA", (bw, bh), (255, 255, 255, 26)), (bx, by), rr_mask(bw, bh, bh / 2))

            self.layout["pill_local"] = (px, py, W, H)
            self.layout["icon"] = (px + int(15 * S), py + (H - self.icon_d) // 2)

            pm = rr_mask(W, H, CARD_R * S)
            inner = rr_mask(W - 2, H - 2, CARD_R * S - 1)
            ring_m = pm.copy()
            ring_m.paste(Image.new("L", inner.size, 0), (1, 1), inner)
            self.layout["ring_mask"] = ring_m
            self.layout["ring_amap"] = angle_map(W, H, W / 2, H / 2)

            self.layout["panel_local"] = None
            self.layout["live_dot"] = None
            if self.expanded:
                ptop = py + H + gap
                img = self._card(img, px, ptop, W, panel_h, CARD_R * S, (30, 30, 35, 242), (17, 17, 21, 246), shadow=110)
                d = ImageDraw.Draw(img)
                lab_col = accent + (215,)
                y = ptop + pad
                spaced_text(d, (px + pad, y + int(1 * S)), "TASK", f_lab, lab_col, 1.4 * S)
                y += lab_h
                for ln in task_lines:
                    d.text((px + pad, y), ln, font=f_row, fill=white + (225,))
                    y += line_h
                y += int(12 * S)
                d.line([(px + pad, y), (px + W - pad, y)], fill=(255, 255, 255, 22), width=1)
                y += 1 + int(12 * S)
                spaced_text(d, (px + pad, y + int(1 * S)), "ACTIVITY", f_lab, lab_col, 1.4 * S)
                count = f"{len(hist)} step{'' if len(hist) == 1 else 's'}" if hist else ""
                if count:
                    d.text((px + W - pad - f_small.getlength(count), y), count, font=f_small, fill=muted)
                y += lab_h + int(6 * S)
                if not rows:
                    d.text((px + pad, y + int(2 * S)), "Waiting for the first step…", font=f_row, fill=muted)
                else:
                    num_w = int(22 * S)
                    dot_x = px + pad + num_w + int(9 * S)
                    text_x = dot_x + int(16 * S)
                    if len(rows) > 1:
                        d.line(
                            [(dot_x, y + int(10 * S)), (dot_x, y + (len(rows) - 1) * row_h + int(10 * S))],
                            fill=(255, 255, 255, 30),
                            width=max(1, int(1 * S)),
                        )
                    for i, r in enumerate(rows):
                        last = i == len(rows) - 1
                        ry = y + i * row_h
                        num = str(r.get("step") or "")
                        d.text((px + pad + num_w - f_num.getlength(num), ry + int(1 * S)), num, font=f_num, fill=(255, 255, 255, 120 if not last else 200))
                        rr = 2.6 * S
                        if last and not done:
                            self.layout["live_dot"] = (dot_x, ry + int(10 * S))
                        else:
                            col = accent + (255,) if last else (255, 255, 255, 95)
                            d.ellipse([(dot_x - rr, ry + 10 * S - rr), (dot_x + rr, ry + 10 * S + rr)], fill=col)
                        tstr = mmss(r.get("at") or 0)
                        tw_ = f_sub.getlength(tstr)
                        d.text((px + W - pad - tw_, ry + int(19 * S)), tstr, font=f_sub, fill=(255, 255, 255, 110))
                        tmax = px + W - pad - text_x
                        th = ellipsize(r.get("thought") or "—", f_row, tmax)
                        d.text((text_x, ry), th, font=f_row, fill=white + (235 if last else 170,))
                        act = " ".join((r.get("action") or "").split())
                        if act:
                            d.text(
                                (text_x, ry + int(19 * S)),
                                ellipsize(act, f_sub, tmax - tw_ - int(10 * S)),
                                font=f_sub,
                                fill=(accent + (200,)) if last else (255, 255, 255, 105),
                            )
                self.layout["panel_local"] = (px, ptop, W, panel_h)

            hint = Image.new("RGBA", (self.WW, hint_h), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hint)
            stop_keys = [("Esc", "kbd")] if self.esc_stop else [("Ctrl", "kbd"), ("Alt", "kbd"), ("Esc", "kbd")]
            parts = [("Move your mouse to pause", None), ("·", None), *stop_keys, ("to stop", None)]
            f_h, f_k = font("reg", 11 * S), font("sb", 10 * S)
            total = 0.0
            widths: List[float] = []
            for txt, kind in parts:
                w_ = f_k.getlength(txt) + 10 * S if kind else f_h.getlength(txt)
                widths.append(w_)
                total += w_ + 5 * S
            hx = (self.WW - total) / 2
            fk_size = float(getattr(f_k, "size", 10 * S))
            for (txt, kind), w_ in zip(parts, widths):
                if kind:
                    km = rr_mask(int(w_), int(17 * S), 5 * S)
                    hint.paste(Image.new("RGBA", km.size, (255, 255, 255, 34)), (int(hx), int(3 * S)), km)
                    hd.text((hx + 5 * S, 3 * S + (17 * S - fk_size) / 2 - 1 * S), txt, font=f_k, fill=(255, 255, 255, 220))
                else:
                    hd.text((hx, 5 * S), txt, font=f_h, fill=(255, 255, 255, 165))
                hx += w_ + 5 * S
            self.layout["hint"] = hint
            self.content_h = content_h
            self.static = img
            self.dirty = False
            wx, wy = self.ox + (self.sw - self.WW) // 2, self.oy
            pl = self.layout["panel_local"]
            self.emit(
                "layout",
                pill=[wx + px, wy + py, W, H],
                panel=[wx + pl[0], wy + pl[1], pl[2], pl[3]] if pl else None,
            )

        def frame(self, now: float) -> Optional[Image.Image]:
            ph = self.state.get("phase", "idle")
            if ph == "idle":
                self.win.hide()
                return None
            if self.dirty or self.static is None:
                self._render_static()
            S = self.S
            img = self.static.copy()
            s = self.state
            done = ph == "done"
            live = not done
            phase = int((now / (9.0 if live else 30.0)) * 256) & 255
            breath = 0.5 + 0.5 * math.sin(now * 2.0 * math.pi / 2.6)
            acc = hexrgb(ACCENT[self.tone])

            rm, ram = self.layout["ring_mask"], self.layout["ring_amap"]
            ring = colorize(ram, self.lut, phase)
            ring.putalpha(Image.fromarray((np.asarray(rm, np.float32) * (0.62 if done else 0.45)).astype(np.uint8)))
            img.alpha_composite(ring, (self.px, self.py))

            ix, iy = self.layout["icon"]
            icon, inner = self._icon(acc)
            gd = self.icon_d + 2 * self.icon_pad
            glow = Image.new("RGBA", (gd, gd), acc + (255,))
            glow.putalpha(
                Image.fromarray(
                    (np.asarray(self.glow_mask, np.float32) * (0.62 * (0.6 + 0.4 * breath) if live else 0.42)).astype(np.uint8)
                )
            )
            glow = glow.filter(ImageFilter.GaussianBlur(9 * S))
            img.alpha_composite(glow, (ix - self.icon_pad, iy - self.icon_pad))
            img.alpha_composite(icon, (ix, iy))
            d = ImageDraw.Draw(img)
            x0_, y0_, x1_, y1_ = inner
            if live:
                t = (now % 1.7) / 1.7
                yy = y0_ + (y1_ - y0_) * t
                for k in range(4):
                    a = int(210 * (1 - k / 4) ** 1.6)
                    d.line([(ix + x0_ + 1, iy + yy - k * S), (ix + x1_ - 1, iy + yy - k * S)], fill=acc + (a,), width=max(1, int(1 * S)))
                d.line([(ix + x0_ + 1, iy + yy), (ix + x1_ - 1, iy + yy)], fill=(255, 255, 255, 200), width=max(1, int(1 * S)))
            else:
                cx, cy = ix + (x0_ + x1_) / 2, iy + (y0_ + y1_) / 2
                u = (x1_ - x0_) / 20
                wdt = max(2, int(2.2 * S))
                if self.tone == "ok":
                    d.line([(cx - 4.5 * u, cy + 0.2 * u), (cx - 1.5 * u, cy + 3 * u), (cx + 5 * u, cy - 3.5 * u)], fill=acc + (255,), width=wdt, joint="curve")
                elif self.tone == "bad":
                    d.line([(cx - 3.5 * u, cy - 3.5 * u), (cx + 3.5 * u, cy + 3.5 * u)], fill=acc + (255,), width=wdt)
                    d.line([(cx + 3.5 * u, cy - 3.5 * u), (cx - 3.5 * u, cy + 3.5 * u)], fill=acc + (255,), width=wdt)
                else:
                    d.rounded_rectangle([(cx - 4 * u, cy - 4 * u), (cx - 1.2 * u, cy + 4 * u)], radius=0.8 * u, fill=acc + (255,))
                    d.rounded_rectangle([(cx + 1.2 * u, cy - 4 * u), (cx + 4 * u, cy + 4 * u)], radius=0.8 * u, fill=acc + (255,))

            dx, dy = self.layout["dot"]
            r = 3 * S * (1 if done else (0.75 + 0.25 * breath))
            if live:
                gl = Image.new("RGBA", (int(20 * S), int(20 * S)), (0, 0, 0, 0))
                ImageDraw.Draw(gl).ellipse([(4 * S, 4 * S), (16 * S, 16 * S)], fill=acc + (int(140 * (0.45 + 0.55 * breath)),))
                gl = gl.filter(ImageFilter.GaussianBlur(3 * S))
                img.alpha_composite(gl, (int(dx - 10 * S), int(dy - 10 * S)))
                d = ImageDraw.Draw(img)
            d.ellipse([(dx - r, dy - r), (dx + r, dy + r)], fill=acc + (int(255 * (1 if done else (0.55 + 0.45 * breath))),))

            ld = self.layout.get("live_dot")
            if ld:
                lx, ly = ld
                gl = Image.new("RGBA", (int(22 * S), int(22 * S)), (0, 0, 0, 0))
                ImageDraw.Draw(gl).ellipse([(5 * S, 5 * S), (17 * S, 17 * S)], fill=acc + (int(150 * (0.4 + 0.6 * breath)),))
                gl = gl.filter(ImageFilter.GaussianBlur(3 * S))
                img.alpha_composite(gl, (int(lx - 11 * S), int(ly - 11 * S)))
                d = ImageDraw.Draw(img)
                rr = 2.8 * S
                d.ellipse([(lx - rr, ly - rr), (lx + rr, ly + rr)], fill=acc + (255,))

            bx, by, bw, bh = self.layout["bar"]
            if done:
                img.paste(Image.new("RGBA", (bw, bh), acc + (255,)), (bx, by), rr_mask(bw, bh, bh / 2))
            elif ph == "running" and s.get("step") and s.get("maxSteps"):
                fw = max(int(6 * S), int(bw * min(1.0, float(s["step"]) / float(s["maxSteps"]))))
                grad = np.zeros((bh, fw, 4), np.uint8)
                idx = np.linspace(0, 96, fw).astype(np.uint8)
                grad[..., :3] = self.lut[idx].astype(np.uint8)[None, :, :]
                grad[..., 3] = 255
                img.paste(Image.fromarray(grad, "RGBA"), (bx, by), rr_mask(fw, bh, bh / 2))
            else:
                segw = int(bw * 0.38)
                t = (now % 1.4) / 1.4
                sx = int(bx - segw + (bw + 2 * segw) * t)
                m = rr_mask(segw, bh, bh / 2)
                cl = Image.new("L", (bw, bh), 0)
                cl.paste(m, (sx - bx, 0))
                img.paste(Image.new("RGBA", (bw, bh), acc + (230,)), (bx, by), cl)

            mx, my, f_small = self.layout["meta_pos"]
            base = self.layout["meta_base"]
            end = s.get("finishedAt") or (time.time() * 1000.0)
            el = mmss(end - s["startedAt"]) if s.get("startedAt") else ""
            meta = " · ".join([p for p in (base, el) if p])
            d.text((mx - f_small.getlength(meta), my), meta, font=f_small, fill=(255, 255, 255, 150))

            if self.hint_t0 >= 0 and live and (self.content_h + int(8 * S) + self.layout["hint"].height) <= img.height:
                a = ease_out((now - self.hint_t0) / 0.5)
                hint = self.layout["hint"] if a >= 1 else alpha_scaled(self.layout["hint"], a)
                img.alpha_composite(hint, (0, self.content_h + int(8 * S)))

            k = ease_out((now - self.show_t0) / 0.48) if self.show_t0 >= 0 else 1.0
            alpha = ease_out((now - self.show_t0) / 0.32) if self.show_t0 >= 0 else 1.0
            if self.leave_t0 >= 0:
                kl = ease_out((now - self.leave_t0) / 0.35)
                k, alpha = 1.0 - kl, 1.0 - kl
            yoff = int(-28 * S * (1.0 - k))
            self.win.set_array(premul(img))
            self.win.show()
            self.win.flush(alpha=int(255 * alpha), x=self.ox + (self.sw - self.WW) // 2, y=self.oy + yoff, h=img.height)
            return img

    class DesktopShell:
        """In-process 60fps Win32 layered-window overlay controller for HeyNova."""

        ESC_REFRESH_S = 30.0
        _CURSOR_OVERRIDE_TTL_S = 1.5

        def __init__(
            self,
            on_stop: Optional[Callable[[], None]] = None,
            on_layout: Optional[Callable[..., None]] = None,
        ) -> None:
            self._on_stop = on_stop
            self._on_layout = on_layout
            self.q: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
            self.state: Dict[str, Any] = {"phase": "idle"}
            self.aura: Optional[Aura] = None
            self.comet: Optional[Comet] = None
            self.hud: Optional[Hud] = None
            self.sw = 1920
            self.sh = 1080
            self.S = 1.0
            self.virtual_area: Tuple[int, int, int, int] = (0, 0, 1920, 1080)
            self.main_area: Tuple[int, int, int, int] = (0, 0, 1920, 1080)
            self.area: Tuple[int, int, int, int] = (0, 0, 1920, 1080)
            self._running = False
            self._thread: Optional[threading.Thread] = None
            self._ready_ev = threading.Event()
            self._lock = threading.Lock()
            self._esc_armed_at = 0.0
            self.esc = EscGuard(lambda: self.q.put({"cmd": "esc_key"})) if EscGuard is not None else None
            self._run_started_at: Optional[float] = None
            self._auto_history: List[Dict[str, Any]] = []
            self._injected_cursor: Optional[Tuple[int, int]] = None
            self._injected_cursor_at: float = -1.0

        @property
        def is_running(self) -> bool:
            return self._running

        def start(self) -> None:
            """Start the 60fps overlay daemon thread (idempotent)."""
            with self._lock:
                if self._thread is not None and self._thread.is_alive():
                    return
                self._running = True
                self._ready_ev.clear()
                self._thread = threading.Thread(target=self._run, name="HeyNovaDesktopShell", daemon=True)
                self._thread.start()
            self._ready_ev.wait(timeout=2.0)

        def shutdown(self, timeout: float = 2.0) -> None:
            """Stop the render loop and destroy native Win32 resources cleanly."""
            with self._lock:
                t = self._thread
                self._running = False
                self.q.put({"cmd": "shutdown"})
                self.q.put(None)
            if t is not None and t.is_alive() and threading.current_thread() is not t:
                t.join(timeout=timeout)
            with self._lock:
                if self._thread is t:
                    self._thread = None

        def set_state(
            self,
            phase: str = "running",
            task: str = "",
            step: int = 0,
            max_steps: int = 0,
            thought: str = "",
            status: str = "",
            summary: str = "",
            area: Optional[Tuple[int, int, int, int]] = None,
            *,
            history: Optional[List[Dict[str, Any]]] = None,
            started_at: Optional[float] = None,
            finished_at: Optional[float] = None,
            leaving: bool = False,
            source: str = "",
            loading_for: int = 0,
            cursor: Optional[Tuple[int, int]] = None,
            click: bool = False,
        ) -> None:
            """Thread-safely update overlay state."""
            state: Dict[str, Any] = {
                "phase": phase,
                "task": task,
                "step": int(step or 0),
                "maxSteps": int(max_steps or 0),
                "thought": thought,
                "status": status,
                "summary": summary,
                "area": area,
                "leaving": bool(leaving),
                "source": source,
                "loadingFor": int(loading_for or 0),
            }
            if history is not None:
                state["history"] = list(history)
            if started_at is not None:
                state["startedAt"] = float(started_at)
            if finished_at is not None:
                state["finishedAt"] = float(finished_at)
            msg: Dict[str, Any] = {"cmd": "state", "state": state}
            if cursor is not None:
                msg["cursor"] = (int(cursor[0]), int(cursor[1]))
            if click:
                msg["click"] = True
            self.q.put(msg)

        def hide(self) -> None:
            """Immediately hide all overlay windows and disarm EscGuard."""
            self.q.put({"cmd": "hide"})

        def set_expanded(self, expanded: bool = True) -> None:
            """Expand or collapse the HUD details panel."""
            self.q.put({"cmd": "expand", "value": bool(expanded)})

        def inject_cursor(self, x: int, y: int, click: bool = False) -> None:
            """Inject cursor coordinates (and optional click ripple) for the Comet."""
            self.q.put({"cmd": "cursor", "x": int(x), "y": int(y), "click": bool(click)})

        def _guard(self, live: bool, now: float) -> None:
            if self.esc is None or self.hud is None:
                return
            if not live:
                if self.esc.is_active():
                    self.esc.stop()
                self.hud.set_esc_stop(False)
                return
            if self.esc.is_active() and now - self._esc_armed_at > self.ESC_REFRESH_S:
                self.esc.stop()
            if not self.esc.is_active():
                self._esc_armed_at = now
                ok = self.esc.start()
            else:
                ok = True
            self.hud.set_esc_stop(bool(ok))

        @staticmethod
        def _valid_area(value: Any) -> Optional[Tuple[int, int, int, int]]:
            if not isinstance(value, (list, tuple)) or len(value) != 4:
                return None
            try:
                left, top, width, height = (int(v) for v in value)
            except (TypeError, ValueError):
                return None
            if width < 200 or height < 200 or width > 20000 or height > 20000 or abs(left) > 50000 or abs(top) > 50000:
                return None
            return (left, top, width, height)

        def _place(self, area: Tuple[int, int, int, int]) -> None:
            if area == self.area or self.aura is None or self.hud is None:
                return
            left, top, width, height = area
            try:
                aura = Aura(width, height, self.S, left, top)
            except Exception:  # noqa: BLE001
                log.error("aura move: %s", traceback.format_exc())
                return
            aura.take_over(self.aura)
            old, self.aura = self.aura, aura
            old.win.destroy()
            self.hud.place(left, top, width)
            self.area = area

        def _apply(self, msg: Dict[str, Any], now: float) -> None:
            cmd = msg.get("cmd")
            if cmd == "state":
                s = dict(msg.get("state") or {"phase": "idle"})
                ph = str(s.get("phase") or "idle")
                live = ph in ("starting", "running", "stopping")
                if ph == "idle":
                    self._run_started_at = None
                    self._auto_history = []
                    self._injected_cursor = None
                else:
                    if s.get("startedAt") is None:
                        if self._run_started_at is None:
                            self._run_started_at = time.time() * 1000.0
                        s["startedAt"] = self._run_started_at
                    else:
                        self._run_started_at = float(s["startedAt"])
                    if ph == "done" and s.get("finishedAt") is None:
                        s["finishedAt"] = time.time() * 1000.0
                    if "history" in s and s["history"] is not None:
                        self._auto_history = list(s["history"])
                    else:
                        step_num = int(s.get("step") or 0)
                        thought = str(s.get("thought") or "")
                        if step_num > 0 and (
                            not self._auto_history
                            or self._auto_history[-1].get("step") != step_num
                            or self._auto_history[-1].get("thought") != thought
                        ):
                            elapsed_ms = max(0.0, time.time() * 1000.0 - float(s["startedAt"]))
                            self._auto_history.append({"step": step_num, "thought": thought, "action": "", "at": elapsed_ms})
                        s["history"] = list(self._auto_history)

                if "cursor" in msg and msg["cursor"] is not None:
                    cx, cy = msg["cursor"]
                    self._injected_cursor = (int(cx), int(cy))
                    self._injected_cursor_at = now
                if msg.get("click") and self.comet is not None:
                    self.comet.trigger_ripple(now)

                self.state = s
                if ph != "idle":
                    self._place(self._valid_area(s.get("area")) or self.main_area)
                self._guard(live, now)
                if self.hud is not None:
                    self.hud.set_state(s, now)
                if self.aura is not None:
                    if ph == "done":
                        _, tone = DONE_LABEL.get(str(s.get("status") or ""), ("", "warn"))
                        self.aura.set_tone(tone, now)
                        self.aura.fade_to(0.0, now)
                    elif live:
                        self.aura.set_tone("live", now)
                        self.aura.fade_to(1.0, now)
                    else:
                        self.aura.fade_to(0.0, now)
            elif cmd == "cursor":
                self._injected_cursor = (int(msg.get("x", 0)), int(msg.get("y", 0)))
                self._injected_cursor_at = now
                if msg.get("click") and self.comet is not None:
                    self.comet.trigger_ripple(now)
            elif cmd == "esc_key":
                if self.state.get("phase") in ("starting", "running") and self._on_stop is not None:
                    try:
                        self._on_stop()
                    except Exception:  # noqa: BLE001
                        log.error("on_stop callback failed:\n%s", traceback.format_exc())
            elif cmd == "hide":
                self.state = {"phase": "idle"}
                self._run_started_at = None
                self._auto_history = []
                self._injected_cursor = None
                self._guard(False, now)
                if self.hud is not None:
                    self.hud.hide()
                if self.aura is not None:
                    self.aura.alpha = self.aura.alpha_target = 0.0
                    self.aura.win.hide()
                if self.comet is not None:
                    self.comet.win.hide()
            elif cmd == "expand":
                if self.hud is not None:
                    self.hud.set_expanded(bool(msg.get("value", True)))
            elif cmd == "shutdown":
                self._running = False

        def _emit_layout(self, event: str, **fields: Any) -> None:
            if self._on_layout is not None:
                try:
                    self._on_layout(event, **fields)
                except Exception:  # noqa: BLE001
                    pass

        def _run(self) -> None:
            try:
                vx, vy, vw, vh = get_virtual_screen_bounds()
                sw = int(user32.GetSystemMetrics(SM_CXSCREEN)) or vw or 1920
                sh = int(user32.GetSystemMetrics(SM_CYSCREEN)) or vh or 1080
                self.sw, self.sh = sw, sh
                self.S = get_scale_factor()
                self.virtual_area = (vx, vy, vw, vh)
                self.main_area = (0, 0, sw, sh)
                self.area = self.main_area
                self.aura = Aura(sw, sh, self.S)
                self.comet = Comet(self.S)
                self.hud = Hud(sw, self.S, self._emit_layout)
            except Exception:  # noqa: BLE001
                log.error("DesktopShell init failed:\n%s", traceback.format_exc())
                self._running = False
                self._ready_ev.set()
                return

            self._ready_ev.set()
            msg = wintypes.MSG()
            pt = wintypes.POINT()
            n = 0
            t_prev = time.perf_counter()

            try:
                while self._running:
                    try:
                        while True:
                            m = self.q.get_nowait()
                            if m is None:
                                self._running = False
                                break
                            self._apply(m, time.perf_counter())
                    except queue.Empty:
                        pass
                    if not self._running:
                        break

                    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                        user32.TranslateMessage(ctypes.byref(msg))
                        user32.DispatchMessageW(ctypes.byref(msg))

                    now = time.perf_counter()
                    ph = self.state.get("phase", "idle")
                    live = ph in ("starting", "running", "stopping")
                    try:
                        if ph != "idle":
                            if n % 4 == 0:
                                self.aura.frame(now)
                            user32.GetCursorPos(ctypes.byref(pt))
                            self.hud.set_pointer(pt.x, pt.y, now)
                            if n % 2 == 0:
                                self.hud.frame(now)
                            if (
                                self._injected_cursor is not None
                                and now - self._injected_cursor_at <= self._CURSOR_OVERRIDE_TTL_S
                            ):
                                cur = self._injected_cursor
                            else:
                                cur = (pt.x, pt.y)
                            self.comet.frame(now, cur, live, ph == "running")
                        else:
                            self.comet.frame(now, (0, 0), False, False)
                            self.hud.frame(now)
                            self.aura.win.hide()
                    except Exception:  # noqa: BLE001
                        log.error("frame: %s", traceback.format_exc())

                    n += 1
                    elapsed = time.perf_counter() - t_prev
                    time.sleep(max(0.0, (1.0 / 60.0) - elapsed))
                    t_prev = time.perf_counter()
            finally:
                if self.esc is not None and self.esc.is_active():
                    self.esc.stop()
                for comp in (self.hud, self.comet, self.aura):
                    if comp is not None:
                        comp.win.destroy()

else:
    # Non-Windows no-op stubs (import-safe across Linux/macOS CI).
    def get_virtual_screen_bounds() -> Tuple[int, int, int, int]:
        return 0, 0, 1920, 1080

    def get_scale_factor() -> float:
        return 1.0

    class LayeredWindow:  # type: ignore[no-redef]
        def __init__(self, w: int, h: int, x: int, y: int, click_through: bool = True, handler: Any = None) -> None:
            self.w, self.h, self.x, self.y = w, h, x, y
            self.visible = False

        def set_array(self, bgra_premul: np.ndarray) -> None:
            pass

        def flush(self, alpha: int = 255, x: Optional[int] = None, y: Optional[int] = None, h: Optional[int] = None) -> None:
            pass

        def show(self) -> None:
            self.visible = True

        def hide(self) -> None:
            self.visible = False

        def destroy(self) -> None:
            pass

    class Aura:  # type: ignore[no-redef]
        def __init__(self, sw: int, sh: int, S: float, x: int = 0, y: int = 0) -> None:
            self.sw, self.sh = sw, sh
            self.win = LayeredWindow(sw, sh, x, y)
            self.tone = "live"
            self.alpha = 0.0
            self.alpha_target = 0.0

        def set_tone(self, tone: str, now: float) -> None:
            self.tone = tone

        def take_over(self, old: "Aura") -> None:
            self.tone = old.tone

        def fade_to(self, target: float, now: float) -> None:
            self.alpha_target = target

        def frame(self, now: float) -> None:
            pass

    class Comet:  # type: ignore[no-redef]
        def __init__(self, S: float) -> None:
            self.size = int(170 * S)
            self.win = LayeredWindow(self.size, self.size, 0, 0)

        def trigger_ripple(self, now: float) -> None:
            pass

        def frame(self, now: float, cur: Tuple[int, int], live: bool, ripple_ok: bool) -> None:
            pass

    class Hud:  # type: ignore[no-redef]
        def __init__(self, sw: int, S: float, emit: Optional[Callable[..., None]] = None) -> None:
            self.S, self.sw = S, sw
            self.win = LayeredWindow(1, 1, 0, 0)
            self.expanded = False

        def set_pointer(self, x: int, y: int, now: float) -> None:
            pass

        def place(self, left: int, top: int, width: int) -> None:
            pass

        def set_expanded(self, value: bool) -> None:
            self.expanded = bool(value)

        def set_esc_stop(self, value: bool) -> None:
            pass

        def set_state(self, s: Dict[str, Any], now: float) -> None:
            pass

        def hide(self) -> None:
            pass

        def frame(self, now: float) -> Optional[Image.Image]:
            return None

    class DesktopShell:  # type: ignore[no-redef]
        def __init__(self, on_stop: Optional[Callable[[], None]] = None, on_layout: Optional[Callable[..., None]] = None) -> None:
            self._on_stop = on_stop
            self.q: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
            self._running = False

        @property
        def is_running(self) -> bool:
            return self._running

        def start(self) -> None:
            self._running = True

        def shutdown(self, timeout: float = 2.0) -> None:
            self._running = False

        def set_state(self, *args: Any, **kwargs: Any) -> None:
            pass

        def hide(self) -> None:
            pass

        def set_expanded(self, expanded: bool = True) -> None:
            pass

        def inject_cursor(self, x: int, y: int, click: bool = False) -> None:
            pass


# ---------------------------------------------------------------------------
# Demo sequence (mirrors Stonic's _demo_sequence against DesktopShell)
# ---------------------------------------------------------------------------

def _demo_sequence(t0_ms: float) -> List[Tuple[float, Dict[str, Any]]]:
    """Return timed demo state steps matching Stonic's _demo_sequence."""
    task = "Open Notepad and type hello"
    h1 = [{"step": 1, "thought": "Open the Start menu and search for Notepad", "action": 'agent.click("Start button", 1, "left")', "at": 2600}]
    h2 = h1 + [{"step": 2, "thought": "Click into the text area and type the message", "action": 'agent.type("hello")', "at": 5100}]
    h3 = h2 + [{"step": 3, "thought": "Verify the text appears, then finish", "action": "agent.done()", "at": 8200}]
    base = {"task": task, "source": "voice", "max_steps": 50, "started_at": t0_ms}
    return [
        (0.0, {"cmd": "state", "kwargs": {**base, "phase": "starting", "step": 0, "history": []}}),
        (2.5, {"cmd": "state", "kwargs": {**base, "phase": "running", "step": 1, "thought": h1[-1]["thought"], "history": h1}}),
        (5.0, {"cmd": "state", "kwargs": {**base, "phase": "running", "step": 2, "thought": h2[-1]["thought"], "history": h2}}),
        (8.0, {"cmd": "state", "kwargs": {**base, "phase": "running", "step": 3, "thought": h3[-1]["thought"], "history": h3}}),
        (11.0, {"cmd": "state", "kwargs": {**base, "phase": "done", "step": 3, "status": "done", "history": h3,
                                          "summary": "Task completed in 3 steps. Final screen: Notepad shows hello.", "finished_at": t0_ms + 11000}}),
        (16.5, {"cmd": "state", "kwargs": {**base, "phase": "done", "leaving": True, "step": 3, "status": "done", "history": h3,
                                          "summary": "Task completed in 3 steps. Final screen: Notepad shows hello.", "finished_at": t0_ms + 11000}}),
        (17.0, {"cmd": "hide"}),
        (17.5, {"cmd": "shutdown"}),
    ]


def _demo() -> None:
    """Run the DesktopShell visual demo sequence."""
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=os.environ.get("HEYNOVA_OVERLAY_LOG", "INFO"),
            stream=sys.stderr,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    shell = DesktopShell()
    shell.start()
    seq = _demo_sequence(time.time() * 1000.0)
    start = time.perf_counter()
    sw, sh = shell.sw, shell.sh
    idx = 0
    try:
        while idx < len(seq):
            now_rel = time.perf_counter() - start
            while idx < len(seq) and now_rel >= seq[idx][0]:
                item = seq[idx][1]
                cmd = item["cmd"]
                if cmd == "state":
                    shell.set_state(**item["kwargs"])
                    if item["kwargs"].get("step") in (1, 2, 3):
                        cx = int(sw * (0.25 + 0.18 * item["kwargs"]["step"]))
                        cy = int(sh * (0.35 + 0.10 * item["kwargs"]["step"]))
                        shell.inject_cursor(cx, cy, click=True)
                elif cmd == "hide":
                    shell.hide()
                elif cmd == "shutdown":
                    shell.shutdown()
                idx += 1
            if 0.4 <= now_rel <= 10.8:
                # Smooth injected cursor arc across the screen so the Comet visibly glides
                t_norm = (now_rel - 0.4) / 10.4
                cx = int(sw * (0.20 + 0.55 * t_norm))
                cy = int(sh * (0.55 - 0.22 * math.sin(t_norm * math.pi)))
                shell.inject_cursor(cx, cy, click=False)
            time.sleep(0.025)
    finally:
        shell.shutdown()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        _demo()
    else:
        print("Usage: python -m heynova.overlay --demo")
