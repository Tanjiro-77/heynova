"""Windows-only startup guard, Per-Monitor DPI v2, single-instance Mutex, and CLI flags."""

from __future__ import annotations

import argparse
import atexit
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import logging
import sys
from typing import Sequence

MIN_WINDOWS_BUILD = 19041  # Windows 10 v2004: minimum build supporting WDA_EXCLUDEFROMCAPTURE (0x11)
DEFAULT_MUTEX_NAME = r"Local\HeyNova_v3_SingleInstance"

_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
_PROCESS_PER_MONITOR_DPI_AWARE = 2
_ERROR_ALREADY_EXISTS = 183
_ERROR_ACCESS_DENIED = 5


class UnsupportedPlatformError(RuntimeError):
    """Raised when HeyNova v3.0 is launched on a non-Windows operating system."""


@dataclass(frozen=True)
class WindowsBuildInfo:
    """Detected Windows kernel version and feature capability flags."""

    major: int
    minor: int
    build: int
    platform_id: int = 2
    csd_version: str = ""
    meets_min_build: bool = False
    supports_exclude_from_capture: bool = False

    @classmethod
    def from_version(
        cls,
        major: int,
        minor: int,
        build: int,
        *,
        platform_id: int = 2,
        csd_version: str = "",
    ) -> WindowsBuildInfo:
        supported = int(major) > 10 or (int(major) == 10 and int(build) >= MIN_WINDOWS_BUILD)
        return cls(
            major=int(major),
            minor=int(minor),
            build=int(build),
            platform_id=int(platform_id),
            csd_version=str(csd_version or ""),
            meets_min_build=supported,
            supports_exclude_from_capture=supported,
        )


@dataclass(frozen=True)
class DpiAwarenessResult:
    """Outcome of Windows DPI awareness initialization."""

    enabled: bool
    mode: str
    error: str | None = None


@dataclass(frozen=True)
class CliFlags:
    """Parsed startup flags for HeyNova v3.0."""

    quiet_launch: bool = False
    mcp_mode: bool = False
    setup_mode: bool = False
    remaining_args: tuple[str, ...] = ()


@dataclass
class WinBootContext:
    """Runtime context established at startup before GUI/storage initialization."""

    build_info: WindowsBuildInfo
    dpi_result: DpiAwarenessResult
    cli_flags: CliFlags
    mutex: SingleInstanceMutex | None = field(default=None)


class _OSVERSIONINFOEXW(ctypes.Structure):
    _fields_ = [
        ("dwOSVersionInfoSize", wintypes.DWORD),
        ("dwMajorVersion", wintypes.DWORD),
        ("dwMinorVersion", wintypes.DWORD),
        ("dwBuildNumber", wintypes.DWORD),
        ("dwPlatformId", wintypes.DWORD),
        ("szCSDVersion", wintypes.WCHAR * 128),
        ("wServicePackMajor", wintypes.WORD),
        ("wServicePackMinor", wintypes.WORD),
        ("wSuiteMask", wintypes.WORD),
        ("wProductType", ctypes.c_byte),
        ("wReserved", ctypes.c_byte),
    ]


def ensure_windows_platform(platform_name: str | None = None) -> None:
    """Fail fast if HeyNova v3.0 is executed outside Windows."""
    actual = sys.platform if platform_name is None else platform_name
    if actual != "win32":
        raise UnsupportedPlatformError(
            f"HeyNova v3.0 is strictly Windows-only (detected platform: {actual!r})."
        )


def detect_windows_build(
    version_override: tuple[int, int, int] | None = None,
) -> WindowsBuildInfo:
    """Return Windows major/minor/build numbers and WDA_EXCLUDEFROMCAPTURE capability."""
    if version_override is not None:
        return WindowsBuildInfo.from_version(*version_override)

    ensure_windows_platform()
    try:
        ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
        rtl_get_version = ntdll.RtlGetVersion
        rtl_get_version.argtypes = [ctypes.POINTER(_OSVERSIONINFOEXW)]
        rtl_get_version.restype = ctypes.c_long

        info = _OSVERSIONINFOEXW()
        info.dwOSVersionInfoSize = ctypes.sizeof(_OSVERSIONINFOEXW)
        status = rtl_get_version(ctypes.byref(info))
        if status == 0:
            return WindowsBuildInfo.from_version(
                info.dwMajorVersion,
                info.dwMinorVersion,
                info.dwBuildNumber,
                platform_id=info.dwPlatformId,
                csd_version=info.szCSDVersion,
            )
    except (OSError, AttributeError):
        pass

    ver = sys.getwindowsversion()
    return WindowsBuildInfo.from_version(
        ver.major,
        ver.minor,
        ver.build,
        platform_id=getattr(ver, "platform", 2),
        csd_version=getattr(ver, "service_pack", ""),
    )


def enable_per_monitor_dpi_v2() -> DpiAwarenessResult:
    """Enable Per-Monitor DPI Awareness v2 prior to creating any window."""
    if sys.platform != "win32":
        return DpiAwarenessResult(enabled=False, mode="non_windows", error="Not on Windows")

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        set_ctx = user32.SetProcessDpiAwarenessContext
        set_ctx.argtypes = [ctypes.c_void_p]
        set_ctx.restype = wintypes.BOOL
        if set_ctx(ctypes.c_void_p(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
            return DpiAwarenessResult(enabled=True, mode="per_monitor_v2")
        err = ctypes.get_last_error()
        if err == _ERROR_ACCESS_DENIED:
            return DpiAwarenessResult(
                enabled=True,
                mode="per_monitor_v2",
                error="DPI awareness already configured by process host",
            )
    except (OSError, AttributeError):
        pass

    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        set_awareness = shcore.SetProcessDpiAwareness
        set_awareness.argtypes = [ctypes.c_int]
        set_awareness.restype = ctypes.c_long
        hr = set_awareness(_PROCESS_PER_MONITOR_DPI_AWARE)
        # S_OK (0) or E_ACCESSDENIED (0x80070005 -> signed -2147024891) if already set
        if hr in (0, -2147024891):
            return DpiAwarenessResult(enabled=True, mode="per_monitor_v1")
        return DpiAwarenessResult(
            enabled=False,
            mode="unavailable",
            error=f"SetProcessDpiAwareness returned HRESULT {hr}",
        )
    except (OSError, AttributeError) as exc:
        return DpiAwarenessResult(enabled=False, mode="unavailable", error=str(exc))


class SingleInstanceMutex:
    """Win32 named mutex preventing concurrent HeyNova instances from corrupting local state."""

    def __init__(self, name: str = DEFAULT_MUTEX_NAME) -> None:
        self.name = name
        self._handle: int | None = None
        self._owns_mutex = False
        self._kernel32 = (
            ctypes.WinDLL("kernel32", use_last_error=True)
            if sys.platform == "win32"
            else None
        )
        if self._kernel32 is not None:
            self._kernel32.CreateMutexW.argtypes = [
                ctypes.c_void_p,
                wintypes.BOOL,
                wintypes.LPCWSTR,
            ]
            self._kernel32.CreateMutexW.restype = wintypes.HANDLE
            self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            self._kernel32.CloseHandle.restype = wintypes.BOOL

    @property
    def is_owner(self) -> bool:
        return self._owns_mutex and self._handle is not None

    def acquire(self) -> bool:
        """Attempt to acquire the named mutex. Returns False if another instance holds it."""
        ensure_windows_platform()
        if self._owns_mutex and self._handle is not None:
            return True

        assert self._kernel32 is not None
        ctypes.set_last_error(0)
        handle = self._kernel32.CreateMutexW(None, False, self.name)
        last_err = ctypes.get_last_error()
        if not handle:
            raise OSError(last_err, f"CreateMutexW failed for {self.name!r}")

        if last_err == _ERROR_ALREADY_EXISTS:
            self._kernel32.CloseHandle(handle)
            self._handle = None
            self._owns_mutex = False
            return False

        self._handle = int(handle)
        self._owns_mutex = True
        atexit.register(self.release)
        return True

    def release(self) -> None:
        """Close the Win32 mutex handle cleanly if held by this instance."""
        handle = self._handle
        self._handle = None
        self._owns_mutex = False
        if handle and self._kernel32 is not None:
            self._kernel32.CloseHandle(wintypes.HANDLE(handle))

    def __enter__(self) -> SingleInstanceMutex:
        if not self.acquire():
            raise RuntimeError(f"Another HeyNova instance already holds mutex {self.name!r}")
        return self

    def __exit__(self, _exc_type, _exc_val, _exc_tb) -> None:
        self.release()


def parse_cli_flags(argv: Sequence[str] | None = None) -> CliFlags:
    """Parse HeyNova CLI flags cleanly while preserving unknown/Qt arguments."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--heynova-quiet-launch", action="store_true", dest="quiet_launch")
    parser.add_argument("--mcp", action="store_true", dest="mcp_mode")
    parser.add_argument("--setup", action="store_true", dest="setup_mode")
    ns, unknown = parser.parse_known_args(raw_args)
    return CliFlags(
        quiet_launch=bool(ns.quiet_launch),
        mcp_mode=bool(ns.mcp_mode),
        setup_mode=bool(ns.setup_mode),
        remaining_args=tuple(unknown),
    )


def log_boot_diagnostics(
    ctx: WinBootContext,
    logger: logging.Logger | None = None,
) -> None:
    """Emit structured Windows boot diagnostics and legacy-build capability warnings."""
    log = logger or logging.getLogger("heynova.win_boot")
    b = ctx.build_info
    log.info(
        "Windows environment: %d.%d.%d (meets_min_build=%s, supports_exclude_from_capture=%s)",
        b.major,
        b.minor,
        b.build,
        b.meets_min_build,
        b.supports_exclude_from_capture,
    )
    if not b.meets_min_build:
        log.warning(
            "Windows build %d is below minimum supported build %d; "
            "WDA_EXCLUDEFROMCAPTURE overlay capture-exclusion is unavailable.",
            b.build,
            MIN_WINDOWS_BUILD,
        )
    log.info(
        "DPI awareness: enabled=%s mode=%s%s",
        ctx.dpi_result.enabled,
        ctx.dpi_result.mode,
        f" ({ctx.dpi_result.error})" if ctx.dpi_result.error else "",
    )
    log.info(
        "CLI flags: quiet_launch=%s mcp_mode=%s setup_mode=%s",
        ctx.cli_flags.quiet_launch,
        ctx.cli_flags.mcp_mode,
        ctx.cli_flags.setup_mode,
    )
