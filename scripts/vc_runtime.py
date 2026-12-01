"""Official Microsoft Visual C++ Redistributable discovery and validation."""

from __future__ import annotations

import ctypes
import os
import platform
import struct
import subprocess
import sys
from pathlib import Path

# Core CRT DLLs required across Python 3.14, PySide6/shiboken6, ONNX Runtime,
# Piper TTS, Pillow, and other native extensions.
REQUIRED_CRT_DLLS: tuple[str, ...] = (
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "msvcp140_atomic_wait.dll",
    "msvcp140_codecvt_ids.dll",
    "concrt140.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)

# Added in newer VS 2022/2026 v14x toolsets (14.38+); bundled whenever present
# in the official Microsoft.VC14*.CRT folder.
OPTIONAL_CRT_DLLS: tuple[str, ...] = ("vcruntime140_threads.dll",)

MIN_SUPPORTED_CRT_VERSION: tuple[int, int, int, int] = (14, 40, 0, 0)

VS_BUILD_TOOLS_WINGET_CMD = (
    'winget install Microsoft.VisualStudio.2022.BuildTools --override '
    '"--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"'
)


def get_target_redist_arch() -> str:
    """Return the VC++ Redistributable architecture folder name for this Python."""
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64"):
        return "x64"
    if machine in ("arm64", "aarch64"):
        return "arm64"
    if machine in ("x86", "i386", "i686"):
        return "x86"
    return "x64" if struct.calcsize("P") == 8 else "x86"


def get_pe_file_version(path: Path) -> tuple[int, int, int, int] | None:
    """Read the Windows FileVersion quad (major, minor, build, rev) from a PE file."""
    if os.name != "nt" or not path.is_file():
        return None
    version_dll = ctypes.windll.version
    dummy = ctypes.c_uint32(0)
    size = version_dll.GetFileVersionInfoSizeW(str(path), ctypes.byref(dummy))
    if not size:
        return None
    buf = ctypes.create_string_buffer(size)
    if not version_dll.GetFileVersionInfoW(str(path), 0, size, buf):
        return None

    class VS_FIXEDFILEINFO(ctypes.Structure):
        _fields_ = [
            ("dwSignature", ctypes.c_uint32),
            ("dwStrucVersion", ctypes.c_uint32),
            ("dwFileVersionMS", ctypes.c_uint32),
            ("dwFileVersionLS", ctypes.c_uint32),
            ("dwProductVersionMS", ctypes.c_uint32),
            ("dwProductVersionLS", ctypes.c_uint32),
            ("dwFileFlagsMask", ctypes.c_uint32),
            ("dwFileFlags", ctypes.c_uint32),
            ("dwFileOS", ctypes.c_uint32),
            ("dwFileType", ctypes.c_uint32),
            ("dwFileSubtype", ctypes.c_uint32),
            ("dwFileDateMS", ctypes.c_uint32),
            ("dwFileDateLS", ctypes.c_uint32),
        ]

    ptr = ctypes.c_void_p()
    length = ctypes.c_uint32(0)
    if not version_dll.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(length)):
        return None
    if not ptr or length.value < ctypes.sizeof(VS_FIXEDFILEINFO):
        return None

    info = ctypes.cast(ptr, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
    return (
        (info.dwFileVersionMS >> 16) & 0xFFFF,
        info.dwFileVersionMS & 0xFFFF,
        (info.dwFileVersionLS >> 16) & 0xFFFF,
        info.dwFileVersionLS & 0xFFFF,
    )


def format_version(ver: tuple[int, int, int, int] | None) -> str:
    """Format a 4-part version tuple for human-readable diagnostics."""
    return ".".join(str(part) for part in ver) if ver else "unknown"


def _parse_version_dirname(name: str) -> tuple[int, ...] | None:
    parts = name.split(".")
    if not parts or not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def _find_vswhere() -> Path | None:
    for env_var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env_var)
        if not base:
            continue
        candidate = Path(base) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
        if candidate.is_file():
            return candidate
    return None


def _crt_dirs_under_redist_root(redist_msvc_root: Path, arch: str) -> list[Path]:
    """Return candidate Microsoft.VC14*.CRT folders ordered newest version first."""
    if not redist_msvc_root.is_dir():
        return []
    versioned_dirs: list[tuple[tuple[int, ...], Path]] = []
    for entry in redist_msvc_root.iterdir():
        if not entry.is_dir():
            continue
        ver = _parse_version_dirname(entry.name)
        if ver is None:
            continue
        arch_dir = entry / arch
        if not arch_dir.is_dir():
            continue
        for crt_dir in sorted(arch_dir.glob("Microsoft.VC14*.CRT"), reverse=True):
            if crt_dir.is_dir():
                versioned_dirs.append((ver, crt_dir))
    versioned_dirs.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in versioned_dirs]


def _missing_dlls_in_dir(crt_dir: Path) -> list[str]:
    return [name for name in REQUIRED_CRT_DLLS if not (crt_dir / name).is_file()]


def find_official_vc_redist_crt_dir() -> tuple[Path | None, list[str]]:
    """Locate an official Visual Studio VC++ CRT redistributable directory.

    Never scans Windows\\System32 or SysWOW64, because OS system DLLs are not
    licensed for app-local redistribution and may omit companion CRT files.
    """
    arch = get_target_redist_arch()
    searched: list[str] = []
    candidates: list[Path] = []

    env_crt = os.environ.get("HEYNOVA_VC_REDIST_CRT_DIR", "").strip().strip('"')
    if env_crt:
        candidates.append(Path(env_crt))

    vc_redist_env = os.environ.get("VCToolsRedistDir", "").strip().strip('"')
    if vc_redist_env:
        redist_path = Path(vc_redist_env)
        arch_dir = redist_path / arch
        if arch_dir.is_dir():
            candidates.extend(sorted(arch_dir.glob("Microsoft.VC14*.CRT"), reverse=True))
        candidates.extend(_crt_dirs_under_redist_root(redist_path, arch))

    vswhere = _find_vswhere()
    if vswhere is not None:
        try:
            proc = subprocess.run(
                [
                    str(vswhere),
                    "-all",
                    "-products",
                    "*",
                    "-prerelease",
                    "-sort",
                    "-property",
                    "installationPath",
                ],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )
            for line in proc.stdout.splitlines():
                install_path = line.strip()
                if install_path:
                    candidates.extend(
                        _crt_dirs_under_redist_root(Path(install_path) / "VC" / "Redist" / "MSVC", arch)
                    )
        except (OSError, subprocess.SubprocessError) as exc:
            searched.append(f"vswhere.exe failed: {exc}")
    else:
        searched.append("vswhere.exe not found under Program Files\\Microsoft Visual Studio\\Installer")

    seen: set[Path] = set()
    for crt_dir in candidates:
        resolved = crt_dir.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        searched.append(str(resolved))
        if not resolved.is_dir():
            continue
        missing = _missing_dlls_in_dir(resolved)
        if missing:
            searched.append(f"{resolved} (missing: {', '.join(missing)})")
            continue
        msvcp_ver = get_pe_file_version(resolved / "msvcp140.dll")
        if msvcp_ver is None or msvcp_ver < MIN_SUPPORTED_CRT_VERSION:
            searched.append(
                f"{resolved} (outdated msvcp140={format_version(msvcp_ver)} < {format_version(MIN_SUPPORTED_CRT_VERSION)})"
            )
            continue
        return resolved, searched

    return None, searched


def collect_crt_dll_paths(crt_dir: Path) -> list[Path]:
    """Return validated official CRT DLL paths to bundle at distribution root."""
    missing = _missing_dlls_in_dir(crt_dir)
    if missing:
        raise FileNotFoundError(
            f"Official VC++ CRT folder '{crt_dir}' is incomplete; missing: {', '.join(missing)}"
        )

    dll_paths = [crt_dir / name for name in REQUIRED_CRT_DLLS]
    for opt_name in OPTIONAL_CRT_DLLS:
        opt_path = crt_dir / opt_name
        if opt_path.is_file():
            dll_paths.append(opt_path)
    return dll_paths


def validate_runtime_compatibility(crt_dir: Path) -> list[Path]:
    """Validate CRT DLL versions against Python 3.14 and return DLL paths to bundle."""
    dll_paths = collect_crt_dll_paths(crt_dir)

    msvcp_ver = get_pe_file_version(crt_dir / "msvcp140.dll")
    if msvcp_ver is None or msvcp_ver < MIN_SUPPORTED_CRT_VERSION:
        raise RuntimeError(
            f"VC++ Redistributable msvcp140.dll version {format_version(msvcp_ver)} in '{crt_dir}' "
            f"is older than minimum supported {format_version(MIN_SUPPORTED_CRT_VERSION)}."
        )

    py_base = Path(sys.base_prefix)
    py_vcrt = py_base / "vcruntime140.dll"
    py_vcrt_1 = py_base / "vcruntime140_1.dll"
    for req_py_dll in (py_vcrt, py_vcrt_1):
        if not req_py_dll.is_file():
            raise FileNotFoundError(
                f"Expected Python runtime DLL not found at '{req_py_dll}'."
            )

    py_vcrt_ver = get_pe_file_version(py_vcrt)
    redist_vcrt_ver = get_pe_file_version(crt_dir / "vcruntime140.dll")
    print(
        f"[VC++ Runtime] Official CRT dir: {crt_dir} "
        f"(msvcp140={format_version(msvcp_ver)}, vcruntime140={format_version(redist_vcrt_ver)})"
    )
    print(
        f"[VC++ Runtime] Python {sys.version.split()[0]} vcruntime140={format_version(py_vcrt_ver)}"
    )
    if py_vcrt_ver and redist_vcrt_ver and redist_vcrt_ver < py_vcrt_ver:
        print(
            "[VC++ Runtime] Note: Python 3.14 ships a newer vcruntime140.dll/vcruntime140_1.dll; "
            "Nuitka will preserve Python's newer vcruntime140 DLLs while bundling msvcp140*/concrt140 "
            "from Visual Studio VC\\Redist."
        )

    return dll_paths


def format_missing_vc_redist_error(searched: list[str]) -> str:
    """Build an actionable error explaining how to satisfy VC++ runtime bundling."""
    searched_block = "\n  - ".join(searched) if searched else "(none found)"
    return (
        "ERROR: Official Microsoft Visual C++ Redistributable CRT DLLs were not found.\n"
        "HeyNova intentionally refuses to copy DLLs from C:\\Windows\\System32 or third-party\n"
        "websites because System32 DLLs are not licensed for app-local redistribution and\n"
        "often omit companion files or mismatch Python 3.14 / PySide6 / ONNX Runtime.\n\n"
        f"Searched locations:\n  - {searched_block}\n\n"
        "To fix this, install Microsoft Visual Studio 2022 Build Tools (with C++ tools / VC Redist):\n"
        f"  {VS_BUILD_TOOLS_WINGET_CMD}\n"
        "Or in Visual Studio Installer, add the 'Microsoft.VisualStudio.Component.VC.Redist.14.Latest'\n"
        "component (part of Desktop development with C++), then rerun the build."
    )


def main() -> int:
    """CLI preflight check for official Microsoft VC++ CRT redistributable files."""
    if os.name != "nt":
        return 0
    crt_dir, searched = find_official_vc_redist_crt_dir()
    if crt_dir is None:
        print(format_missing_vc_redist_error(searched), file=sys.stderr)
        return 1
    try:
        validate_runtime_compatibility(crt_dir)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
