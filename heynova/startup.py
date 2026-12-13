"""Manage cross-platform Run-on-Startup registration."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from heynova.config import ASSETS_DIR, PROJECT_ROOT, get_data_dir
from heynova.platform_compat import IS_WINDOWS, IS_MACOS, IS_LINUX, get_platform
from heynova.observability import app_log

_REG_PATH = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "HeyNova"


def _is_packaged() -> bool:
    return bool(getattr(sys, "frozen", False) or "__compiled__" in globals())


def _packaged_executable() -> Path:
    if "__compiled__" in globals():
        onefile_bin = os.environ.get("NUITKA_ONEFILE_BINARY", "").strip()
        if onefile_bin:
            cand_bin = Path(onefile_bin)
            if cand_bin.exists():
                return cand_bin.resolve()
        orig_argv0 = getattr(globals()["__compiled__"], "original_argv0", None)
        onefile_dir = os.environ.get("NUITKA_ONEFILE_DIRECTORY")
        if onefile_dir:
            exe_name = Path(orig_argv0).name if orig_argv0 else Path(sys.executable).name
            candidate = Path(onefile_dir) / exe_name
            if candidate.exists():
                return candidate.resolve()
        if orig_argv0:
            candidate = Path(orig_argv0).resolve()
            if candidate.exists():
                return candidate
    return Path(sys.executable).resolve()


def _ps_quote(val: str) -> str:
    return val.replace("'", "''")


def _pythonw_executable() -> Path:
    exe = Path(sys.executable)
    pw = exe.with_name("pythonw.exe")
    return pw if pw.exists() else exe


def _launcher_vbs_path() -> Path:
    return get_data_dir() / "launch_heynova.vbs"


def is_startup_enabled() -> bool:
    """Check if run-on-startup is enabled using platform abstraction."""
    platform = get_platform()
    return platform.is_startup_enabled()


def _ensure_source_vbs() -> Path:
    vbs_path = _launcher_vbs_path()
    pyw = _pythonw_executable()
    vbs_content = (
        'Set sh = CreateObject("WScript.Shell")\n'
        f'sh.CurrentDirectory = "{PROJECT_ROOT}"\n'
        f'sh.Run """{pyw}"" -m heynova.app", 0, False\n'
    )
    vbs_path.write_text(vbs_content, encoding="utf-8")
    return vbs_path


def register_start_menu_shortcut() -> tuple[bool, str]:
    """Create a Start Menu / Applications shortcut so OS Search launches HeyNova cleanly."""
    if IS_MACOS:
        return True, "macOS Applications"
    if IS_LINUX:
        apps_dir = Path.home() / ".local" / "share" / "applications"
        apps_dir.mkdir(parents=True, exist_ok=True)
        desk = apps_dir / "heynova.desktop"
        exec_cmd = str(_packaged_executable()) if _is_packaged() else f"{sys.executable} -m heynova.app"
        desk.write_text(
            f"[Desktop Entry]\nType=Application\nName=HeyNova\nExec={exec_cmd}\nTerminal=false\nCategories=Utility;AudioVideo;\n",
            encoding="utf-8",
        )
        return True, str(desk)
    if IS_WINDOWS:
        common_lnk = (
            Path(os.environ.get("ProgramData", r"C:\ProgramData"))
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "HeyNova.lnk"
        )
        if _is_packaged() and common_lnk.exists():
            return True, str(common_lnk)

        programs_dir = (
            Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
        )
        programs_dir.mkdir(parents=True, exist_ok=True)
        lnk_path = programs_dir / "HeyNova.lnk"

        if _is_packaged():
            exe_path = _packaged_executable()
            target_path = str(exe_path)
            arguments = ""
            work_dir = str(exe_path.parent)
            icon_loc = str(exe_path)
        else:
            vbs_path = _ensure_source_vbs()
            target_path = "wscript.exe"
            arguments = f'"{vbs_path}"'
            work_dir = str(PROJECT_ROOT)
            ico_file = ASSETS_DIR / "logo.ico"
            icon_loc = str(ico_file) if ico_file.exists() else str(_pythonw_executable())

        ps = (
            "$sh = New-Object -ComObject WScript.Shell; "
            f"$sc = $sh.CreateShortcut('{_ps_quote(str(lnk_path))}'); "
            f"$sc.TargetPath = '{_ps_quote(target_path)}'; "
            f"$sc.Arguments = '{_ps_quote(arguments)}'; "
            f"$sc.WorkingDirectory = '{_ps_quote(work_dir)}'; "
            f"$sc.IconLocation = '{_ps_quote(icon_loc)},0'; "
            "$sc.Description = 'HeyNova AI Voice Assistant'; "
            "$sc.Save()"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and lnk_path.exists():
                return True, str(lnk_path)
            return False, res.stderr.strip() or "Failed to create Start Menu shortcut."
        except (subprocess.SubprocessError, OSError) as exc:
            return False, str(exc)
    return False, "Unsupported platform"


def set_startup_enabled(enabled: bool) -> tuple[bool, str]:
    """Enable/disable run-on-startup using platform abstraction."""
    platform = get_platform()
    ok = platform.set_startup_enabled(enabled)
    if ok:
        return True, f"{'Enabled' if enabled else 'Disabled'} on startup."
    return False, f"Failed to {'enable' if enabled else 'disable'} startup."


if __name__ == "__main__":
    if "--register-shortcut" in sys.argv:
        ok, info = register_start_menu_shortcut()
        app_log().info("Start Menu shortcut: %s -> %s", ok, info)
        print(f"Start Menu shortcut: {ok} -> {info}")