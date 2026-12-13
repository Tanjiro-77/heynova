"""PC, file system, process, and desktop control tools for HeyNova."""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path

from heynova import safety

from heynova.win_target import (
    VK_VOLUME_DOWN,
    VK_VOLUME_MUTE,
    VK_VOLUME_UP,
    _get_clipboard_text,
    _send_ctrl_key,
    _set_clipboard_text,
    VK_V,
    send_virtual_key,
)

_PROTECTED_PROCS = {
    "system",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "dwm.exe",
    "explorer.exe",
}

_BLOCKED_UI_WORDS = ("buy", "pay", "purchase", "checkout", "place order", "send", "delete", "remove")


def resolve_user_path(raw_path: str) -> Path:
    """Resolve friendly shortcuts ('desktop', 'documents', 'downloads', 'pictures') or full paths."""
    cleaned = raw_path.strip().strip('"').strip("'")
    low = cleaned.lower().replace("\\", "/")

    home = Path.home()
    onedrive = Path(os.environ.get("OneDrive") or str(home / "OneDrive"))

    desktop = onedrive / "Desktop" if (onedrive / "Desktop").exists() else home / "Desktop"
    documents = onedrive / "Documents" if (onedrive / "Documents").exists() else home / "Documents"
    pictures = onedrive / "Pictures" if (onedrive / "Pictures").exists() else home / "Pictures"
    downloads = home / "Downloads"

    roots = {
        "desktop": desktop,
        "documents": documents,
        "downloads": downloads,
        "pictures": pictures,
        "home": home,
    }

    for alias, root in roots.items():
        if low == alias:
            return root
        if low.startswith(alias + "/"):
            sub = cleaned[len(alias) + 1 :].lstrip("/\\")
            return root / sub if sub else root

    p = Path(cleaned).expanduser()
    if not p.is_absolute():
        return desktop / p
    return p


def list_directory(path: str = "desktop") -> dict[str, object]:
    dec = safety.evaluate_file_access(path, "list")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    target = resolve_user_path(path)
    if not target.exists():
        return {"ok": False, "error": f"Path not found: {target}"}
    if not target.is_dir():
        return {"ok": False, "error": f"Not a directory: {target}"}

    def _sort_key(entry: Path) -> tuple[bool, str]:
        try:
            is_d = entry.is_dir()
        except OSError:
            is_d = False
        return (not is_d, entry.name.lower())

    items = []
    try:
        entries = sorted(target.iterdir(), key=_sort_key)[:60]
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    for entry in entries:
        try:
            is_d = entry.is_dir()
            sz = entry.stat().st_size if (not is_d and entry.is_file()) else 0
        except OSError:
            is_d = False
            sz = 0
        items.append({"name": entry.name, "type": "dir" if is_d else "file", "size": sz})
    return {"ok": True, "path": str(target), "items": items}


def find_files(query: str, folder: str = "") -> dict[str, object]:
    if folder.strip():
        dec = safety.evaluate_file_access(folder, "list")
        if dec.action == "deny":
            return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    search_roots = (
        [resolve_user_path(folder)]
        if folder.strip()
        else [
            resolve_user_path("desktop"),
            resolve_user_path("documents"),
            resolve_user_path("downloads"),
        ]
    )
    q = query.lower().strip()
    matches: list[str] = []
    for root in search_roots:
        if not root.exists():
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            # Skip deep virtualenvs / git / node_modules
            low_dir = dirpath.lower()
            if any(skip in low_dir for skip in ("\\.venv", "\\node_modules", "\\.git", "\\__pycache__")):
                continue
            for fn in filenames:
                if q in fn.lower():
                    cand = str(Path(dirpath) / fn)
                    if safety.evaluate_file_access(cand, "read").action == "deny":
                        continue
                    matches.append(cand)
                    if len(matches) >= 25:
                        return {"ok": True, "matches": matches}
    return {"ok": True, "matches": matches}


def read_file_text(path: str, max_chars: int = 8000) -> dict[str, object]:
    dec = safety.evaluate_file_access(path, "read")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    target = resolve_user_path(path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"File not found: {target}"}
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
        truncated = len(text) > max_chars
        return {
            "ok": True,
            "path": str(target),
            "content": text[:max_chars],
            "truncated": truncated,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def write_file_text(path: str, content: str, append: bool = False) -> dict[str, object]:
    dec = safety.evaluate_file_access(path, "write")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    target = resolve_user_path(path)
    try:
        from heynova.undo_vault import get_undo_vault

        get_undo_vault().record_backups(f"Write {target.name}", [target])
        target.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if append else "w"
        with target.open(mode, encoding="utf-8") as fh:
            fh.write(content)
        return {"ok": True, "path": str(target), "bytes": len(content.encode("utf-8"))}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def open_in_explorer(path: str) -> dict[str, object]:
    dec = safety.evaluate_file_access(path, "read")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    target = resolve_user_path(path)
    if not target.exists():
        return {"ok": False, "error": f"Not found: {target}"}
    try:
        if target.is_file():
            subprocess.Popen(["explorer", "/select,", str(target)])
        else:
            subprocess.Popen(["explorer", str(target)])
        return {"ok": True, "path": str(target)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def launch_app_or_file(target: str) -> dict[str, object]:
    t = target.strip()
    if not t:
        return {"ok": False, "blocked": True, "rule_id": "EMPTY_TARGET", "error": "Empty launch target rejected."}
    if t.lower().rstrip(":") in {"spotify", "spotify.exe"}:
        from heynova.skills import is_spotify_installed

        if not is_spotify_installed():
            webbrowser.open("https://open.spotify.com")
            return {"ok": True, "opened": "https://open.spotify.com", "note": "Spotify desktop app not installed; opened Spotify Web."}
    if t.startswith(("http://", "https://")):
        try:
            webbrowser.open(t)
            return {"ok": True, "opened": t}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    resolved = resolve_user_path(t)
    if resolved.exists():
        fdec = safety.evaluate_file_access(str(resolved), "read")
        if fdec.action == "deny":
            return {"ok": False, "blocked": True, "rule_id": fdec.rule_id, "error": fdec.reason}
        try:
            os.startfile(str(resolved))  # noqa: S606
            return {"ok": True, "opened": str(resolved)}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
    sdec = safety.evaluate_shell_command(t, shell="cmd")
    if sdec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": sdec.rule_id, "error": sdec.reason}
    try:
        os.startfile(t)  # noqa: S606
        return {"ok": True, "opened": t}
    except Exception:
        try:
            subprocess.Popen(t, shell=True)  # noqa: S602
            return {"ok": True, "opened": t}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


def close_app(process_name: str) -> dict[str, object]:
    name = process_name.strip().lower()
    if not name.endswith(".exe"):
        name += ".exe"
    if name in _PROTECTED_PROCS:
        return {"ok": False, "error": f"Refused to close protected system process {name}."}
    res = subprocess.run(
        ["taskkill", "/IM", name, "/F"],
        capture_output=True,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if res.returncode == 0:
        return {"ok": True, "closed": name}
    return {"ok": False, "error": res.stderr.strip() or res.stdout.strip() or f"Could not close {name}"}


def _sample_cpu_percent(interval: float = 0.25) -> float:
    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]

    def _to_int(ft: FILETIME) -> int:
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

    def _times() -> tuple[int, int, int]:
        idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
        ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        )
        return _to_int(idle), _to_int(kernel), _to_int(user)

    i1, k1, u1 = _times()
    time.sleep(interval)
    i2, k2, u2 = _times()

    idle_d = i2 - i1
    total_d = (k2 - k1) + (u2 - u1)
    if total_d <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (1.0 - idle_d / total_d) * 100.0)), 1)


def get_system_stats() -> dict[str, object]:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", ctypes.c_ubyte),
            ("BatteryFlag", ctypes.c_ubyte),
            ("BatteryLifePercent", ctypes.c_ubyte),
            ("SystemStatusFlag", ctypes.c_ubyte),
            ("BatteryLifeTime", ctypes.c_ulong),
            ("BatteryFullLifeTime", ctypes.c_ulong),
        ]

    mem = MEMORYSTATUSEX()
    mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))

    pwr = SYSTEM_POWER_STATUS()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(pwr))

    cpu_pct = _sample_cpu_percent(0.25)
    disk = shutil.disk_usage(Path.home().drive or "C:\\")
    return {
        "ok": True,
        "cpu_usage_percent": cpu_pct,
        "cpu_cores": os.cpu_count() or 1,
        "ram_used_percent": int(mem.dwMemoryLoad),
        "ram_total_gb": round(mem.ullTotalPhys / (1024**3), 1),
        "ram_free_gb": round(mem.ullAvailPhys / (1024**3), 1),
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "disk_total_gb": round(disk.total / (1024**3), 1),
        "battery_percent": None if pwr.BatteryLifePercent == 255 else int(pwr.BatteryLifePercent),
        "plugged_in": pwr.ACLineStatus == 1,
    }


def paste_text_into_active(text: str, live_typing: bool | None = None) -> dict[str, object]:
    from heynova.live_visuals import emit_visual_event, is_visual_actions_enabled, type_text_live

    use_live = is_visual_actions_enabled() if live_typing is None else bool(live_typing)
    if use_live and 0 < len(text) <= 220:
        ok_t = type_text_live(
            text,
            label="Typing into active window",
            not_doing="Not clicking or touching other apps",
        )
        return {"ok": ok_t, "chars": len(text), "live_typed": True}
    if not _set_clipboard_text(text):
        return {"ok": False, "error": "Clipboard access failed."}
    emit_visual_event(
        "typing_done",
        status="typing",
        doing=f"Pasting {len(text)} chars into active app",
        not_doing="Not editing other windows",
    )
    time.sleep(0.05)
    _send_ctrl_key(VK_V)
    return {"ok": True, "chars": len(text), "live_typed": False}


def press_shortcut_key(key_name: str) -> dict[str, object]:
    """Press a single key or modifier combo like 'enter', 'alt+tab', 'ctrl+shift+t', 'win+d', or 'f5'."""
    from heynova.win_target import KEYEVENTF_KEYUP, user32

    vk_table = {
        "enter": 0x0D,
        "return": 0x0D,
        "tab": 0x09,
        "escape": 0x1B,
        "esc": 0x1B,
        "space": 0x20,
        "backspace": 0x08,
        "delete": 0x2E,
        "del": 0x2E,
        "insert": 0x2D,
        "home": 0x24,
        "end": 0x23,
        "pageup": 0x21,
        "pgup": 0x21,
        "pagedown": 0x22,
        "pgdn": 0x22,
        "up": 0x26,
        "down": 0x28,
        "left": 0x25,
        "right": 0x27,
        "printscreen": 0x2C,
        "prtsc": 0x2C,
    }
    for fn in range(1, 13):
        vk_table[f"f{fn}"] = 0x6F + fn

    mod_map = {
        "ctrl": 0x11,
        "control": 0x11,
        "alt": 0x12,
        "shift": 0x10,
        "win": 0x5B,
        "super": 0x5B,
    }

    raw = (key_name or "").strip().lower()
    if not raw:
        return {"ok": False, "error": "Empty key expression."}

    parts = [p.strip() for p in raw.split("+") if p.strip()]
    mods: list[int] = []
    main_vk: int | None = None
    for part in parts:
        if part in mod_map and len(parts) > 1:
            mods.append(mod_map[part])
        elif part in vk_table:
            main_vk = vk_table[part]
        elif len(part) == 1 and part.isalnum():
            main_vk = ord(part.upper())
        elif part in mod_map:
            main_vk = mod_map[part]
        else:
            return {"ok": False, "error": f"Unsupported key: {key_name}"}

    if main_vk is None:
        return {"ok": False, "error": f"No primary key specified in: {key_name}"}

    if not mods:
        send_virtual_key(main_vk)
        return {"ok": True, "pressed": raw}

    if user32 is None:
        return {"ok": False, "error": "Modifier key combos require Windows user32."}

    for mk in mods:
        user32.keybd_event(mk, 0, 0, 0)
    user32.keybd_event(main_vk, 0, 0, 0)
    time.sleep(0.025)
    user32.keybd_event(main_vk, 0, KEYEVENTF_KEYUP, 0)
    for mk in reversed(mods):
        user32.keybd_event(mk, 0, KEYEVENTF_KEYUP, 0)
    return {"ok": True, "pressed": raw}


press_key_combo = press_shortcut_key


def click_ui_control(control_name: str) -> dict[str, object]:
    """Find and invoke a button/link by name in the foreground window via Windows UI Automation."""
    clean = control_name.strip()
    if any(word in clean.lower() for word in _BLOCKED_UI_WORDS):
        return {"ok": False, "error": f"Blocked unsafe action on '{clean}' for safety."}

    escaped = clean.replace("'", "''")
    ps_script = f"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::FocusedElement
if ($null -eq $root) {{ Write-Output "ERR:No focused window"; exit 1 }}
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
while ($root -ne $null -and $root.Current.ControlType -ne [System.Windows.Automation.ControlType]::Window) {{
    $parent = $walker.GetParent($root)
    if ($null -eq $parent -or $parent -eq [System.Windows.Automation.AutomationElement]::RootElement) {{ break }}
    $root = $parent
}}
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
foreach ($el in $all) {{
    $n = $el.Current.Name
    if ($n -and $n.ToLower().Contains('{escaped.lower()}')) {{
        $pat = $null
        if ($el.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pat)) {{
            $pat.Invoke()
            Write-Output "OK:$n"
            exit 0
        }}
    }}
}}
Write-Output "ERR:Control not found"
exit 1
"""
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out = res.stdout.strip()
        if out.startswith("OK:"):
            return {"ok": True, "clicked": out[3:]}
        return {"ok": False, "error": out[4:] if out.startswith("ERR:") else (res.stderr.strip() or "Click failed")}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def web_search(query: str) -> dict[str, object]:
    url = f"https://duckduckgo.com/?q={urllib.parse.quote_plus(query.strip())}"
    webbrowser.open(url)
    return {"ok": True, "url": url}


def _primary_screen_size() -> tuple[int, int]:
    user32 = ctypes.windll.user32
    return max(1, int(user32.GetSystemMetrics(0))), max(1, int(user32.GetSystemMetrics(1)))


def _virtual_screen_bounds() -> tuple[int, int, int, int]:
    user32 = ctypes.windll.user32
    vw = int(user32.GetSystemMetrics(78))
    vh = int(user32.GetSystemMetrics(79))
    if vw > 0 and vh > 0:
        vx = int(user32.GetSystemMetrics(76))
        vy = int(user32.GetSystemMetrics(77))
        return vx, vy, vw, vh
    sw, sh = _primary_screen_size()
    return 0, 0, sw, sh


def move_cursor_to_pixel(target_x: int, target_y: int, label: str = "") -> dict[str, object]:
    """Glide the mouse cursor smoothly to physical pixel (target_x, target_y) without clicking."""
    from heynova.live_visuals import _move_os_cursor, clear_visual_state, get_cursor_pos, smooth_move_cursor

    vx, vy, vw, vh = _virtual_screen_bounds()
    tx = max(vx, min(vx + vw - 1, int(target_x)))
    ty = max(vy, min(vy + vh - 1, int(target_y)))
    smooth_move_cursor(
        tx,
        ty,
        label=label or f"Moving cursor to ({tx}, {ty})",
        not_doing="Not clicking or pressing keys",
    )
    moved_ok = _move_os_cursor(tx, ty)
    clear_visual_state(
        f"Cursor moved to ({tx}, {ty})" if moved_ok else "Cursor move blocked by OS",
        "Not clicking anything",
        status="idle" if moved_ok else "blocked",
    )
    ax, ay = get_cursor_pos()
    if not moved_ok:
        return {"ok": False, "error": "OS denied cursor movement (an elevated window may be focused).", "x": ax, "y": ay}
    return {"ok": True, "x": ax, "y": ay, "target_x": tx, "target_y": ty}


def move_cursor_normalized(x_norm: float, y_norm: float, label: str = "") -> dict[str, object]:
    """Move cursor visibly using normalized 0..1000 screen coordinates without clicking."""
    sw, sh = _primary_screen_size()
    px = max(0, min(sw - 1, int(round((float(x_norm) / 1000.0) * sw))))
    py = max(0, min(sh - 1, int(round((float(y_norm) / 1000.0) * sh))))
    return move_cursor_to_pixel(px, py, label=label or f"Moving cursor to ({px}, {py})")


def move_cursor_direction(direction: str = "", pixels: int = 240) -> dict[str, object]:
    """Move cursor visibly by direction/region (left, right, up, down, center, corners) or default step."""
    from heynova.live_visuals import get_cursor_pos

    sw, sh = _primary_screen_size()
    sx, sy = get_cursor_pos()
    d = re.sub(r"[\s\-]+", "_", (direction or "").strip().lower())
    step = max(20, min(max(sw, sh), int(pixels or 240)))

    if d in {"center", "middle", "centre"}:
        tx, ty = sw // 2, sh // 2
        if abs(tx - sx) < 18 and abs(ty - sy) < 18:
            tx = min(sw - 60, sx + 180)
        return move_cursor_to_pixel(tx, ty, label="Moving cursor to center")

    presets: dict[str, tuple[int, int]] = {
        "top_left": (80, 80),
        "upper_left": (80, 80),
        "top_right": (sw - 80, 80),
        "upper_right": (sw - 80, 80),
        "bottom_left": (80, sh - 80),
        "lower_left": (80, sh - 80),
        "bottom_right": (sw - 80, sh - 80),
        "lower_right": (sw - 80, sh - 80),
        "top": (sx, 70),
        "top_edge": (sw // 2, 70),
        "bottom": (sx, sh - 70),
        "bottom_edge": (sw // 2, sh - 70),
        "left_edge": (70, sy),
        "right_edge": (sw - 70, sy),
    }
    if d in presets:
        tx, ty = presets[d]
        return move_cursor_to_pixel(tx, ty, label=f"Moving cursor to {d.replace('_', ' ')}")

    dx, dy = 0, 0
    if "left" in d:
        dx -= step
    if "right" in d:
        dx += step
    if "up" in d:
        dy -= step
    if "down" in d:
        dy += step

    if dx == 0 and dy == 0:
        # Generic "move the cursor" -> always perform a clear visible glide
        dx = step if sx < sw - step - 40 else -step
        dy = -min(90, step // 2) if sy > 120 else min(90, step // 2)
        lbl = "Moving cursor"
    else:
        lbl = f"Moving cursor {d.replace('_', ' ')}"

    return move_cursor_to_pixel(sx + dx, sy + dy, label=lbl)


def mouse_click_normalized(
    x_norm: float, y_norm: float, button: str = "left", double: bool = False
) -> dict[str, object]:
    """Move cursor visibly and click using normalized 0..1000 screen coordinates."""
    from heynova.live_visuals import clear_visual_state, smooth_click_at

    sw, sh = _primary_screen_size()
    px = max(0, min(sw - 1, int(round((float(x_norm) / 1000.0) * sw))))
    py = max(0, min(sh - 1, int(round((float(y_norm) / 1000.0) * sh))))

    smooth_click_at(
        px,
        py,
        button=button,
        double=double,
        label=f"{'Double-click' if double else f'{button.capitalize()}-click'} ({px}, {py})",
        not_doing="Not pressing keyboard shortcuts",
    )
    clear_visual_state(f"Clicked ({px}, {py})", "Not holding mouse buttons")

    return {"ok": True, "x": px, "y": py, "button": button, "double": double}


_DANGEROUS_PS = ("format ", "format-volume", "clear-disk", "stop-computer", "remove-item c:\\")
_RISKY_PS_KEYWORDS = (
    "remove-item",
    "del ",
    "erase ",
    "rm ",
    "rmdir",
    "stop-process",
    "taskkill",
    "restart-computer",
    "shutdown",
    "set-executionpolicy",
    "reg ",
    "winget ",
    "pip ",
    "npm ",
    "move-item",
    "rename-item",
)


def run_powershell(command: str, confirm_cb=None) -> dict[str, object]:
    """Run a PowerShell command, asking user confirmation for modifying/risky actions."""
    cmd = command.strip()
    low = cmd.lower()
    dec = safety.evaluate_shell_command(cmd, shell="powershell")
    if dec.action == "deny":
        return {
            "ok": False,
            "blocked": True,
            "rule_id": dec.rule_id,
            "error": f"Blocked by safety firewall [{dec.rule_id}]: {dec.reason}",
        }
    if any(bad in low for bad in _DANGEROUS_PS):
        return {"ok": False, "error": "Blocked potentially destructive system command."}

    ast_res = safety.preflight_powershell_ast(cmd)
    if not ast_res.ok:
        return {
            "ok": False,
            "syntax_error": True,
            "line": ast_res.line,
            "column": ast_res.column,
            "error": (
                f"PowerShell syntax error (line {ast_res.line}, col {ast_res.column}): "
                f"{ast_res.message}. Hint: {ast_res.hint}"
            ),
        }

    needs_confirm = (dec.action == "ask") or any(kw in low for kw in _RISKY_PS_KEYWORDS)
    if needs_confirm:
        if confirm_cb is None:
            return {"ok": False, "error": "Confirmation handler unavailable for risky command."}
        approved = bool(
            confirm_cb(
                "HeyNova — Confirm PowerShell Command",
                f"HeyNova wants to run this PowerShell command:\n\n{cmd}\n\nAllow execution?",
            )
        )
        if not approved:
            return {"ok": False, "error": "User declined command execution."}

    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out = (res.stdout or "").strip()
        err = (res.stderr or "").strip()
        return {
            "ok": res.returncode == 0,
            "returncode": res.returncode,
            "stdout": out[:4000],
            "stderr": err[:1500],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def move_or_copy_path(src: str, dst: str, copy: bool = False) -> dict[str, object]:
    """Move, rename, or copy a file or directory."""
    src_dec = safety.evaluate_file_access(src, "read" if copy else "delete")
    if src_dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": src_dec.rule_id, "error": src_dec.reason}
    dst_dec = safety.evaluate_file_access(dst, "write")
    if dst_dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dst_dec.rule_id, "error": dst_dec.reason}
    src_p = resolve_user_path(src)
    dst_p = resolve_user_path(dst)
    if not src_p.exists():
        return {"ok": False, "error": f"Source not found: {src_p}"}
    try:
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        if copy:
            if src_p.is_dir():
                shutil.copytree(src_p, dst_p, dirs_exist_ok=True)
            else:
                shutil.copy2(src_p, dst_p)
        else:
            shutil.move(str(src_p), str(dst_p))
        return {"ok": True, "src": str(src_p), "dst": str(dst_p), "copied": copy}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def delete_path_confirmed(path: str, confirm_cb=None) -> dict[str, object]:
    """Delete a file or directory only after user confirmation."""
    dec = safety.evaluate_file_access(path, "delete")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    target = resolve_user_path(path)
    if not target.exists():
        return {"ok": False, "error": f"Path not found: {target}"}
    if len(target.parts) <= 2:
        return {"ok": False, "error": "Refused to delete a root-level directory."}
    if confirm_cb is None:
        return {"ok": False, "error": "Confirmation handler unavailable."}
    approved = bool(
        confirm_cb(
            "HeyNova — Confirm Delete",
            f"Permanently delete:\n\n{target}\n\nAre you sure?",
        )
    )
    if not approved:
        return {"ok": False, "error": "User cancelled deletion."}
    try:
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"ok": True, "deleted": str(target)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def list_open_windows() -> dict[str, object]:
    """Return visible top-level window titles on Windows."""
    from ctypes import wintypes

    titles: list[dict[str, object]] = []
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
    u32.EnumWindows.restype = wintypes.BOOL
    u32.IsWindowVisible.argtypes = [wintypes.HWND]
    u32.IsWindowVisible.restype = wintypes.BOOL
    u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    u32.GetWindowTextLengthW.restype = ctypes.c_int
    u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.GetWindowTextW.restype = ctypes.c_int

    def cb(hwnd, _lparam):
        if hwnd and u32.IsWindowVisible(hwnd):
            n = u32.GetWindowTextLengthW(hwnd)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(hwnd, buf, n + 1)
                t = buf.value.strip()
                if t and t != "HeyNova":
                    titles.append({"hwnd": int(hwnd), "title": t})
        return True

    u32.EnumWindows(EnumWindowsProc(cb), 0)
    return {"ok": True, "windows": titles[:30]}


def focus_window_by_title(query: str) -> dict[str, object]:
    """Bring any open window matching query to the foreground."""
    from ctypes import wintypes

    q = query.strip().lower()
    res = list_open_windows()
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.IsIconic.argtypes = [wintypes.HWND]
    u32.IsIconic.restype = wintypes.BOOL
    u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u32.ShowWindow.restype = wintypes.BOOL
    u32.SetForegroundWindow.argtypes = [wintypes.HWND]
    u32.SetForegroundWindow.restype = wintypes.BOOL

    for win in res.get("windows", []):
        if q in str(win["title"]).lower():
            hwnd = int(win["hwnd"])
            if u32.IsIconic(hwnd):
                u32.ShowWindow(hwnd, 9)
            u32.SetForegroundWindow(hwnd)
            return {"ok": True, "focused": win["title"]}
    return {"ok": False, "error": f"No open window matching '{query}'."}


def set_brightness(percent: int) -> dict[str, object]:
    """Set laptop screen brightness (0-100) via WMI."""
    pct = max(0, min(100, int(percent)))
    ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {pct})"
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode == 0:
            return {"ok": True, "brightness_percent": pct}
        return {"ok": False, "error": res.stderr.strip() or "Brightness control unsupported on this display."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_web_info(query_or_url: str) -> dict[str, object]:
    """Fetch live info from a URL or DuckDuckGo search without opening a browser."""
    import re
    import httpx

    raw = query_or_url.strip()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        with httpx.Client(timeout=8.0, follow_redirects=True, headers=headers) as client:
            if raw.startswith(("http://", "https://")):
                r = client.get(raw)
                txt = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<[^>]+>", " ", r.text)
                txt = re.sub(r"\s+", " ", txt).strip()
                return {"ok": True, "url": raw, "content": txt[:4000]}
            r = client.get(
                "https://html.duckduckgo.com/html/",
                params={"q": raw},
            )
            snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', r.text, re.S)
            clean_snips = [re.sub(r"<[^>]+>", "", s).strip() for s in snippets[:5]]
            return {"ok": True, "query": raw, "results": clean_snips}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def system_power(action: str, confirm_cb=None) -> dict[str, object]:
    """Lock, sleep, restart, or shut down Windows (asks confirmation for sleep/restart/shutdown)."""
    act = action.strip().lower()
    if act == "lock":
        ctypes.windll.user32.LockWorkStation()
        return {"ok": True, "action": "locked"}
    if act not in {"sleep", "restart", "shutdown"}:
        return {"ok": False, "error": f"Unknown power action: {action}"}
    if confirm_cb is None or not confirm_cb("HeyNova — System Power", f"Are you sure you want to {act} the PC?"):
        return {"ok": False, "error": "Cancelled by user."}
    if act == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "3"])
    elif act == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "3"])
    else:
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
    return {"ok": True, "action": act}


def get_clipboard() -> dict[str, object]:
    text = _get_clipboard_text() or ""
    return {"ok": True, "text": text[:6000]}


def set_clipboard(text: str) -> dict[str, object]:
    ok = _set_clipboard_text(text)
    return {"ok": ok, "chars": len(text)}


def set_exact_volume(percent: int) -> dict[str, object]:
    """Set Windows master volume (0..100) by stepping from 0 using hardware volume keys."""
    pct = max(0, min(100, int(percent)))
    # Step down 50 times (100% -> 0%), then step up pct // 2 times (each step is 2%)
    send_virtual_key(VK_VOLUME_DOWN, repeat=50)
    if pct > 0:
        send_virtual_key(VK_VOLUME_UP, repeat=max(1, pct // 2))
    return {"ok": True, "volume_percent": pct}


def toggle_windows_dark_mode(dark: bool) -> dict[str, object]:
    """Switch Windows App & System light/dark theme via registry."""
    val = 0 if dark else 1
    ps = (
        f"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' "
        f"-Name AppsUseLightTheme -Value {val}; "
        f"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' "
        f"-Name SystemUsesLightTheme -Value {val}"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return {"ok": res.returncode == 0, "dark_mode": dark}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def get_network_info() -> dict[str, object]:
    """Get Wi-Fi SSID and local IPv4 address."""
    ps = (
        "$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -notlike '127.*' -and $_.PrefixOrigin -ne 'WellKnown'} | Select-Object -First 1 -ExpandProperty IPAddress); "
        "$m = (netsh wlan show interfaces | Select-String '^\\s*SSID\\s+:' | Select-Object -First 1); "
        "$wlan = if ($m) { $m.ToString() } else { '' }; "
        "Write-Output \"$ip|$wlan\""
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        parts = (res.stdout or "").strip().split("|", 1)
        ip = parts[0].strip() if parts else ""
        ssid_line = parts[1].strip() if len(parts) > 1 else ""
        ssid = ssid_line.split(":", 1)[1].strip() if ":" in ssid_line else ""
        return {"ok": True, "local_ip": ip or "Unknown", "wifi_ssid": ssid or "Not on Wi-Fi / Ethernet"}
    except Exception as exc:
        return {"ok": False, "local_ip": "Unknown", "wifi_ssid": "Unavailable", "error": str(exc)}


def draft_email(to: str = "", subject: str = "", body: str = "") -> dict[str, object]:
    """Open Gmail compose with pre-filled fields (never auto-sends)."""
    url = (
        "https://mail.google.com/mail/?view=cm&fs=1"
        f"&to={urllib.parse.quote(to)}"
        f"&su={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(body)}"
    )
    webbrowser.open(url)
    return {"ok": True, "draft_opened": True, "to": to, "subject": subject}


def empty_recycle_bin(confirm_cb=None) -> dict[str, object]:
    """Empty the Windows Recycle Bin after user confirmation."""
    if confirm_cb is None or not confirm_cb(
        "HeyNova — Empty Recycle Bin",
        "Are you sure you want to permanently empty the Recycle Bin?",
    ):
        return {"ok": False, "error": "Cancelled by user."}
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return {"ok": res.returncode == 0}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_uint32),
        ("BatteryFullLifeTime", ctypes.c_uint32),
    ]


def get_battery_status() -> dict[str, object]:
    """Read AC charger & battery percent natively via Win32 GetSystemPowerStatus."""
    st = _SYSTEM_POWER_STATUS()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return {"ok": False}
        has_battery = st.BatteryFlag != 128 and st.BatteryFlag != 255
        pct = int(st.BatteryLifePercent) if st.BatteryLifePercent <= 100 else 100
        return {
            "ok": True,
            "has_battery": has_battery,
            "ac_plugged": st.ACLineStatus == 1,
            "percent": pct,
        }
    except Exception:
        return {"ok": False}


def is_fullscreen_app_active() -> bool:
    """Detect active fullscreen games/videos/slideshows via Win32 SHQueryUserNotificationState."""
    try:
        state = ctypes.c_int(0)
        hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        # 2=QUNS_BUSY, 3=QUNS_RUNNING_D3D_FULL_SCREEN, 4=QUNS_PRESENTATION_MODE
        return hr == 0 and state.value in (2, 3, 4)
    except Exception:
        return False


def adjust_brightness(delta: int | None = None, level: int | None = None) -> dict[str, object]:
    """Read or set laptop display brightness cleanly via Windows WMI."""
    ps = (
        "$b = (Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness; "
        "if ($null -eq $b) { Write-Output 'UNSUPPORTED'; exit 1 }; "
    )
    if level is not None:
        ps += f"$target = [Math]::Max(5, [Math]::Min(100, {int(level)})); "
    elif delta is not None:
        ps += f"$target = [Math]::Max(5, [Math]::Min(100, [int]$b + ({int(delta)}))); "
    else:
        ps += "$target = [int]$b; "
    ps += (
        "$m = Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods | Select-Object -First 1; "
        "$m.WmiSetBrightness(1, $target) | Out-Null; "
        "Write-Output $target"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out = (res.stdout or "").strip()
        if res.returncode == 0 and out.isdigit():
            return {"ok": True, "brightness": int(out)}
        return {"ok": False, "error": "Display brightness control unsupported on this monitor."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
