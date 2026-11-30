"""Manage Windows per-user Run-on-Startup registration (windowless via pythonw)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from heynova.config import ASSETS_DIR, PROJECT_ROOT, get_data_dir

_REG_PATH = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "HeyNova"


def _pythonw_executable() -> Path:
    exe = Path(sys.executable)
    pw = exe.with_name("pythonw.exe")
    return pw if pw.exists() else exe


def _launcher_vbs_path() -> Path:
    return get_data_dir() / "launch_heynova.vbs"


def is_startup_enabled() -> bool:
    ps = f"(Get-ItemProperty -Path '{_REG_PATH}' -Name '{_VALUE_NAME}' -ErrorAction SilentlyContinue).{_VALUE_NAME}"
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return bool(res.stdout.strip())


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
    """Create a Start Menu shortcut so Windows Search finds and launches HeyNova like any installed app."""
    common_lnk = (
        Path(os.environ.get("ProgramData", r"C:\ProgramData"))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "HeyNova.lnk"
    )
    if getattr(sys, "frozen", False) and common_lnk.exists():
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

    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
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

    def _q(val: str) -> str:
        return val.replace("'", "''")

    ps = (
        "$sh = New-Object -ComObject WScript.Shell; "
        f"$sc = $sh.CreateShortcut('{_q(str(lnk_path))}'); "
        f"$sc.TargetPath = '{_q(target_path)}'; "
        f"$sc.Arguments = '{_q(arguments)}'; "
        f"$sc.WorkingDirectory = '{_q(work_dir)}'; "
        f"$sc.IconLocation = '{_q(icon_loc)},0'; "
        "$sc.Description = 'HeyNova AI Voice Assistant'; "
        "$sc.Save()"
    )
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


def set_startup_enabled(enabled: bool) -> tuple[bool, str]:
    if enabled:
        if getattr(sys, "frozen", False):
            cmd_val = f'"{Path(sys.executable).resolve()}"'
        else:
            vbs_path = _ensure_source_vbs()
            cmd_val = f'wscript.exe "{vbs_path}"'
        ps = f"Set-ItemProperty -Path '{_REG_PATH}' -Name '{_VALUE_NAME}' -Value '{cmd_val}'"
    else:
        ps = f"Remove-ItemProperty -Path '{_REG_PATH}' -Name '{_VALUE_NAME}' -ErrorAction SilentlyContinue"

    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=5,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if res.returncode == 0:
        return True, "Enabled on Windows startup." if enabled else "Disabled on Windows startup."
    return False, res.stderr.strip() or "Failed to update startup setting."


if __name__ == "__main__":
    if "--register-shortcut" in sys.argv:
        ok, info = register_start_menu_shortcut()
        print(f"Start Menu shortcut: {ok} -> {info}")
