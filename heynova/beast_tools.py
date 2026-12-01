"""Beast-mode desktop, math, world clock, network speed, clipboard AI, and macro utilities."""

from __future__ import annotations

import ast
import ctypes
import datetime as dt
import math
import operator
import os
import random
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from heynova.win_target import _get_clipboard_text, _send_ctrl_key, _set_clipboard_text, send_virtual_key

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_CITY_TZ = {
    "london": "Europe/London",
    "uk": "Europe/London",
    "new york": "America/New_York",
    "nyc": "America/New_York",
    "est": "America/New_York",
    "los angeles": "America/Los_Angeles",
    "la": "America/Los_Angeles",
    "pst": "America/Los_Angeles",
    "san francisco": "America/Los_Angeles",
    "chicago": "America/Chicago",
    "toronto": "America/Toronto",
    "tokyo": "Asia/Tokyo",
    "japan": "Asia/Tokyo",
    "dubai": "Asia/Dubai",
    "singapore": "Asia/Singapore",
    "paris": "Europe/Paris",
    "berlin": "Europe/Berlin",
    "sydney": "Australia/Sydney",
    "delhi": "Asia/Kolkata",
    "mumbai": "Asia/Kolkata",
    "india": "Asia/Kolkata",
    "beijing": "Asia/Shanghai",
    "seoul": "Asia/Seoul",
    "utc": "UTC",
    "gmt": "UTC",
}


def _safe_eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval_ast(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left = _safe_eval_ast(node.left)
        right = _safe_eval_ast(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > 100 or (abs(left) > 1000 and abs(right) > 12):
                raise ValueError("Exponent too large")
        val = _OPS[type(node.op)](left, right)
        if isinstance(val, complex) or not math.isfinite(val):
            raise ValueError("Non-real or infinite result")
        return float(val)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn_name = node.func.id.lower()
        args = [_safe_eval_ast(a) for a in node.args]
        if fn_name == "sqrt" and len(args) == 1:
            return math.sqrt(args[0])
        if fn_name == "cbrt" and len(args) == 1:
            return math.copysign(abs(args[0]) ** (1.0 / 3.0), args[0])
        if fn_name == "abs" and len(args) == 1:
            return abs(args[0])
    raise ValueError("Unsupported math expression")


def calculate_or_convert(query: str) -> tuple[bool, str]:
    """Safely evaluate spoken math, percentages, or common unit conversions."""
    low = query.lower().strip(" .?!")
    m_pct = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)\s+(?:of|on)\s+(\d+(?:\.\d+)?)", low)
    if m_pct:
        p, base = float(m_pct.group(1)), float(m_pct.group(2))
        val = round(base * (p / 100.0), 4)
        out = int(val) if val.is_integer() else round(val, 2)
        return True, f"{p:g} percent of {base:g} is {out}."

    m_unit = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(km|kilometers?|miles?|mi|kg|kilograms?|pounds?|lbs?|celsius|fahrenheit|c|f|gb|mb)\s+(?:to|in)\s+(km|kilometers?|miles?|mi|kg|kilograms?|pounds?|lbs?|celsius|fahrenheit|c|f|gb|mb)\b",
        low,
    )
    if m_unit:
        v = float(m_unit.group(1))
        u1, u2 = m_unit.group(2)[0], m_unit.group(3)[0]
        raw_u1, raw_u2 = m_unit.group(2), m_unit.group(3)
        res: float | None = None
        if raw_u1.startswith("km") and raw_u2.startswith("mi"):
            res = v * 0.621371
        elif raw_u1.startswith("mi") and raw_u2.startswith("km"):
            res = v * 1.60934
        elif raw_u1.startswith("kg") and raw_u2.startswith(("lb", "p")):
            res = v * 2.20462
        elif raw_u1.startswith(("lb", "p")) and raw_u2.startswith("kg"):
            res = v * 0.453592
        elif u1 == "c" and u2 == "f":
            res = (v * 9.0 / 5.0) + 32.0
        elif u1 == "f" and u2 == "c":
            res = (v - 32.0) * 5.0 / 9.0
        elif raw_u1 == "gb" and raw_u2 == "mb":
            res = v * 1024.0
        elif raw_u1 == "mb" and raw_u2 == "gb":
            res = v / 1024.0
        if res is not None:
            return True, f"{v:g} {raw_u1} is {round(res, 2):g} {raw_u2}."

    expr = re.sub(r"^(?:calculate|compute|evaluate|solve|math|what is|what's|whats|how much is|find)\s+(?:the\s+)?", "", low)
    expr = expr.replace("²", "**2").replace("³", "**3").replace("÷", "/")
    expr = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", " * ", expr)
    expr = re.sub(r"\bhalf of\s+(-?[0-9.]+)", r"((\1)/2)", expr)
    expr = re.sub(r"\b(?:double|twice)\s+(?:of\s+)?(-?[0-9.]+)", r"(2*(\1))", expr)
    expr = re.sub(r"\btriple\s+(?:of\s+)?(-?[0-9.]+)", r"(3*(\1))", expr)
    expr = re.sub(r"\bsquare root of\s+(-?[0-9.]+)", r"sqrt(\1)", expr)
    expr = re.sub(r"\bcube root of\s+(-?[0-9.]+)", r"cbrt(\1)", expr)
    expr = re.sub(r"\broot of\s+(-?[0-9.]+)", r"sqrt(\1)", expr)
    expr = re.sub(r"√\s*(-?[0-9.]+)", r"sqrt(\1)", expr)
    expr = re.sub(r"\bsquare of\s+(-?[0-9.]+)", r"(\1)**2", expr)
    expr = re.sub(r"\bcube of\s+(-?[0-9.]+)", r"(\1)**3", expr)
    expr = re.sub(r"(-?[0-9.]+)\s*(?:squared|square)\b", r"(\1)**2", expr)
    expr = re.sub(r"(-?[0-9.]+)\s*(?:cubed|cube)\b", r"(\1)**3", expr)
    expr = re.sub(r"\b(?:raised\s+to\s+(?:the\s+)?power\s+(?:of\s+)?|to\s+the\s+power\s+(?:of\s+)?|power)\b", "**", expr)
    expr = re.sub(r"\b(?:multiplied\s+by|multiplied\s+with|times|into)\b", "*", expr)
    expr = re.sub(r"\b(?:divided\s+by|over)\b", "/", expr)
    expr = re.sub(r"\b(?:plus)\b", "+", expr)
    expr = re.sub(r"\b(?:minus)\b", "-", expr)
    expr = re.sub(r"\b(?:modulo|mod)\b", "%", expr)
    expr = expr.replace("^", "**")
    expr = expr.replace("sqrt(", "\x01(").replace("abs(", "\x02(").replace("cbrt(", "\x03(")
    expr = re.sub(r"[^0-9+\-*/().%\s\x01\x02\x03]", "", expr).strip()
    expr = expr.replace("\x01(", "sqrt(").replace("\x02(", "abs(").replace("\x03(", "cbrt(")
    if not expr or not (any(op in expr for op in "+-*/%") or "sqrt(" in expr or "abs(" in expr or "cbrt(" in expr):
        return False, ""
    try:
        val = _safe_eval_ast(ast.parse(expr, mode="eval"))
        out = int(val) if val.is_integer() else round(val, 4)
        return True, f"The answer is {out}."
    except Exception:
        return False, ""


def world_clock(city: str) -> tuple[bool, str]:
    """Return local time in any major city or timezone."""
    key = city.strip().lower().rstrip(".!?")
    tz_name = _CITY_TZ.get(key)
    if not tz_name:
        for k, v in _CITY_TZ.items():
            if re.search(rf"\b{re.escape(k)}\b", key):
                tz_name = v
                break
    if not tz_name:
        return False, ""
    try:
        now = dt.datetime.now(ZoneInfo(tz_name))
        return True, f"In {city.strip().title()}, it's {now.strftime('%I:%M %p on %A')}."
    except Exception:
        return False, ""


def get_pc_uptime() -> dict[str, object]:
    """Read native Windows system uptime via 64-bit GetTickCount64."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetTickCount64.argtypes = []
    k32.GetTickCount64.restype = ctypes.c_ulonglong
    ms = int(k32.GetTickCount64())
    secs = ms // 1000
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    parts.append(f"{mins} minute{'s' if mins != 1 else ''}")
    return {"ok": True, "uptime": ", ".join(parts)}


def check_network_speed() -> dict[str, object]:
    """Quick HTTP latency & download speed test."""
    try:
        t0 = time.perf_counter()
        with httpx.Client(timeout=8.0) as client:
            r = client.get("https://speed.cloudflare.com/__down?bytes=250000")
        dt_s = max(0.01, time.perf_counter() - t0)
        mbps = round((len(r.content) * 8) / (dt_s * 1_000_000), 1)
        return {"ok": True, "download_mbps": mbps, "latency_ms": int(dt_s * 1000)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def clean_temp_files(confirm_cb=None) -> dict[str, object]:
    """Safely remove stale temporary files in %TEMP% after user confirmation."""
    temp_dir = Path(os.environ.get("TEMP", ""))
    if not temp_dir.exists():
        return {"ok": False, "error": "Temp directory unavailable."}
    if confirm_cb is None or not confirm_cb(
        "HeyNova — Clean Temp Files",
        f"Clean temporary files inside:\n{temp_dir}\n\n(Active files in use will be skipped.)",
    ):
        return {"ok": False, "error": "Cancelled by user."}
    freed = 0
    removed = 0
    for p in temp_dir.iterdir():
        try:
            if p.is_file():
                sz = p.stat().st_size
                p.unlink()
                freed += sz
                removed += 1
        except OSError:
            continue
    return {"ok": True, "removed_files": removed, "freed_mb": round(freed / (1024 * 1024), 2)}


def quick_macro(action: str) -> dict[str, object]:
    """Trigger instant desktop productivity macros (scroll, tab, zoom, snip, emoji, lock)."""
    act = action.strip().lower().replace(" ", "_")
    u32 = ctypes.windll.user32
    KEYUP = 0x0002

    def _chord(mod: int, key: int) -> None:
        u32.keybd_event(mod, 0, 0, 0)
        u32.keybd_event(key, 0, 0, 0)
        time.sleep(0.03)
        u32.keybd_event(key, 0, KEYUP, 0)
        u32.keybd_event(mod, 0, KEYUP, 0)

    if act == "scroll_down":
        u32.mouse_event(0x0800, 0, 0, -480, 0)
        return {"ok": True, "action": act}
    if act == "scroll_up":
        u32.mouse_event(0x0800, 0, 0, 480, 0)
        return {"ok": True, "action": act}
    if act == "new_tab":
        _send_ctrl_key(0x54)  # Ctrl+T
        return {"ok": True, "action": act}
    if act == "close_tab":
        _send_ctrl_key(0x57)  # Ctrl+W
        return {"ok": True, "action": act}
    if act == "reopen_tab":
        u32.keybd_event(0x11, 0, 0, 0)
        u32.keybd_event(0x10, 0, 0, 0)
        u32.keybd_event(0x54, 0, 0, 0)
        time.sleep(0.03)
        u32.keybd_event(0x54, 0, KEYUP, 0)
        u32.keybd_event(0x10, 0, KEYUP, 0)
        u32.keybd_event(0x11, 0, KEYUP, 0)
        return {"ok": True, "action": act}
    if act == "zoom_in":
        _send_ctrl_key(0xBB)  # Ctrl+=
        return {"ok": True, "action": act}
    if act == "zoom_out":
        _send_ctrl_key(0xBD)  # Ctrl+-
        return {"ok": True, "action": act}
    if act == "emoji_picker":
        _chord(0x5B, 0xBE)  # Win+.
        return {"ok": True, "action": act}
    if act == "snip_screen":
        u32.keybd_event(0x5B, 0, 0, 0)
        u32.keybd_event(0x10, 0, 0, 0)
        u32.keybd_event(0x53, 0, 0, 0)
        time.sleep(0.03)
        u32.keybd_event(0x53, 0, KEYUP, 0)
        u32.keybd_event(0x10, 0, KEYUP, 0)
        u32.keybd_event(0x5B, 0, KEYUP, 0)
        return {"ok": True, "action": act}
    if act == "task_view":
        _chord(0x5B, 0x09)  # Win+Tab
        return {"ok": True, "action": act}
    if act == "undo":
        _send_ctrl_key(0x5A)
        return {"ok": True, "action": act}
    return {"ok": False, "error": f"Unknown macro: {action}"}


def transform_clipboard_ai(llm, mode: str, language: str = "English") -> tuple[bool, str]:
    """Summarize, explain, or translate the Windows clipboard text with AI."""
    clip = (_get_clipboard_text() or "").strip()
    if not clip:
        return False, "Your clipboard is empty."
    if mode == "translate":
        sys_p = f"Translate the text accurately into {language}. Return only concise plain translated text."
    elif mode == "explain":
        sys_p = "Explain this text or code clearly in 2 short plain spoken sentences."
    else:
        sys_p = "Summarize this text concisely in 2 plain spoken sentences."
    ans = llm.chat(sys_p, clip[:4000], max_tokens=220)
    if not ans:
        return False, llm.last_error or "AI unavailable right now."
    if mode == "translate":
        _set_clipboard_text(ans)
    return True, ans


def flip_or_roll(kind: str) -> str:
    if "coin" in kind:
        return f"It landed on {random.choice(['heads', 'tails'])}."
    if "dice" in kind or "die" in kind:
        return f"You rolled a {random.randint(1, 6)}."
    return f"Random number: {random.randint(1, 100)}."
