"""Manage Windows per-user Run-on-Startup registration (windowless via pythonw)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from heynova.config import ASSETS_DIR, PROJECT_ROOT, get_data_dir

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
    if sys.platform == "darwin":
        return (Path.home() / "Library" / "LaunchAgents" / "com.heynova.assistant.plist").exists()
    if sys.platform != "win32":
        return (Path.home() / ".config" / "autostart" / "heynova.desktop").exists()
    ps = f"(Get-ItemProperty -Path '{_REG_PATH}' -Name '{_VALUE_NAME}' -ErrorAction SilentlyContinue).{_VALUE_NAME}"
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return bool(res.stdout.strip())
    except (subprocess.SubprocessError, OSError):
        return False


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
    if sys.platform == "darwin":
        return True, "macOS Applications"
    if sys.platform != "win32":
        apps_dir = Path.home() / ".local" / "share" / "applications"
        apps_dir.mkdir(parents=True, exist_ok=True)
        desk = apps_dir / "heynova.desktop"
        exec_cmd = str(_packaged_executable()) if _is_packaged() else f"{sys.executable} -m heynova.app"
        desk.write_text(
            f"[Desktop Entry]\nType=Application\nName=HeyNova\nExec={exec_cmd}\nTerminal=false\nCategories=Utility;AudioVideo;\n",
            encoding="utf-8",
        )
        return True, str(desk)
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


def set_startup_enabled(enabled: bool) -> tuple[bool, str]:
    if sys.platform == "darwin":
        plist = Path.home() / "Library" / "LaunchAgents" / "com.heynova.assistant.plist"
        if enabled:
            plist.parent.mkdir(parents=True, exist_ok=True)
            prog = str(_packaged_executable()) if _is_packaged() else sys.executable
            args_xml = f"<string>{prog}</string>" if _is_packaged() else f"<string>{prog}</string><string>-m</string><string>heynova.app</string>"
            plist.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                '<plist version="1.0"><dict><key>Label</key><string>com.heynova.assistant</string>'
                f'<key>ProgramArguments</key><array>{args_xml}</array><key>RunAtLoad</key><true/></dict></plist>\n',
                encoding="utf-8",
            )
            return True, "Enabled on macOS login."
        if plist.exists():
            plist.unlink(missing_ok=True)
        return True, "Disabled on macOS login."

    if sys.platform != "win32":
        desk = Path.home() / ".config" / "autostart" / "heynova.desktop"
        if enabled:
            desk.parent.mkdir(parents=True, exist_ok=True)
            exec_cmd = str(_packaged_executable()) if _is_packaged() else f"{sys.executable} -m heynova.app"
            desk.write_text(
                f"[Desktop Entry]\nType=Application\nName=HeyNova\nExec={exec_cmd}\nX-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
            return True, "Enabled on Linux login."
        if desk.exists():
            desk.unlink(missing_ok=True)
        return True, "Disabled on Linux login."

    if enabled:
        if _is_packaged():
            cmd_val = f'"{_packaged_executable()}"'
        else:
            vbs_path = _ensure_source_vbs()
            cmd_val = f'wscript.exe "{vbs_path}"'
        ps = (
            f"if (-not (Test-Path '{_REG_PATH}')) {{ New-Item -Path '{_REG_PATH}' -Force | Out-Null }}; "
            f"Set-ItemProperty -Path '{_REG_PATH}' -Name '{_VALUE_NAME}' -Value '{_ps_quote(cmd_val)}'"
        )
    else:
        ps = f"Remove-ItemProperty -Path '{_REG_PATH}' -Name '{_VALUE_NAME}' -ErrorAction SilentlyContinue"

    try:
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
    except (subprocess.SubprocessError, OSError) as exc:
        return False, str(exc)


if __name__ == "__main__":
    if "--register-shortcut" in sys.argv:
        ok, info = register_start_menu_shortcut()
        print(f"Start Menu shortcut: {ok} -> {info}")
