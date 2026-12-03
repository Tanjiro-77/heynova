"""Mega feature suite for HeyNova: Wi-Fi inspector, power plans, startup apps, ambient sounds, expenses, alarms, and drafting."""

from __future__ import annotations

import atexit
import ctypes
import datetime as dt
import json
import math
import os
import random
import re
import socket
import subprocess
import threading
import time
import winreg
from pathlib import Path

from heynova import office_tools
from heynova.config import get_data_dir
from heynova.pc_tools import resolve_user_path
from heynova.win_target import _get_clipboard_text, _set_clipboard_text

_AMBIENT_LOCK = threading.Lock()
_AMBIENT_STREAM = None
_AMBIENT_KIND = ""

_QUOTES = [
    "Consistency beats intensity. Small daily progress compounds faster than bursts.",
    "Focus on the next clean step, not the whole mountain.",
    "Make it work, make it clean, then make it fast.",
    "Protect your attention like your most valuable resource.",
    "Done cleanly today beats perfected never.",
]

_DEV_TIPS = [
    "Measure performance before optimizing; guesswork optimizes the wrong bottleneck.",
    "Keep functions small and single-purpose with shallow nesting.",
    "Press Win plus V in Windows to open clipboard history anytime.",
    "Press Control Shift T in browsers to reopen the tab you just closed.",
    "Read error tracebacks from the bottom line upward to spot the root cause first.",
]

_JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "A SQL query walks into a bar, sees two tables, and asks: may I join you?",
    "There are only ten types of people in the world: those who understand binary, and those who don't.",
    "I told my computer I needed a break, and now it won't stop sending me Kit-Kat ads.",
]


def _expenses_file() -> Path:
    path = get_data_dir() / "expenses.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _load_expenses() -> list[dict[str, object]]:
    fp = _expenses_file()
    if not fp.exists():
        return []
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_expenses(rows: list[dict[str, object]]) -> None:
    _expenses_file().write_text(json.dumps(rows, indent=2), encoding="utf-8")


def get_wifi_details(include_password: bool = True) -> dict[str, object]:
    """Return active Wi-Fi SSID, signal %, link speed, and optionally saved Wi-Fi password."""
    try:
        res = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return {"ok": False, "error": str(exc)}
    if res.returncode != 0:
        return {"ok": False, "error": "Could not query Wi-Fi interface."}
    out = res.stdout
    m_ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.MULTILINE)
    m_sig = re.search(r"^\s*Signal\s*:\s*(.+)$", out, re.MULTILINE)
    m_rx = re.search(r"^\s*Receive rate \(Mbps\)\s*:\s*(.+)$", out, re.MULTILINE)
    ssid = m_ssid.group(1).strip() if m_ssid else ""
    signal = m_sig.group(1).strip() if m_sig else ""
    rx_mbps = m_rx.group(1).strip() if m_rx else ""
    if not ssid:
        return {"ok": False, "error": "Not currently connected to a Wi-Fi network."}

    password = ""
    if include_password:
        try:
            res_pw = subprocess.run(
                ["netsh", "wlan", "show", "profile", f"name={ssid}", "key=clear"],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            m_pw = re.search(r"Key Content\s*:\s*(.+)", res_pw.stdout)
            if m_pw:
                password = m_pw.group(1).strip()
                _set_clipboard_text(password)
        except (subprocess.SubprocessError, OSError):
            password = ""

    return {
        "ok": True,
        "ssid": ssid,
        "signal": signal,
        "receive_mbps": rx_mbps,
        "password": password,
        "copied": bool(password),
    }


def repair_network_dns() -> dict[str, object]:
    """Flush Windows DNS resolver cache and verify DNS/TCP connectivity."""
    try:
        res = subprocess.run(
            ["ipconfig", "/flushdns"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        flushed = res.returncode == 0
    except (subprocess.SubprocessError, OSError):
        flushed = False
    t0 = time.perf_counter()
    reachable = False
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=3.0):
            reachable = True
    except OSError:
        reachable = False
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "ok": flushed,
        "dns_flushed": flushed,
        "internet_reachable": reachable,
        "latency_ms": latency_ms,
    }


def manage_power_plan(mode: str = "status") -> dict[str, object]:
    """Get active Windows power plan or switch between balanced, high_performance, and power_saver."""
    try:
        res = subprocess.run(
            ["powercfg", "/list"],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return {"ok": False, "error": str(exc)}
    if res.returncode != 0:
        return {"ok": False, "error": "Could not inspect Windows power plans."}

    plans: list[tuple[str, str, bool]] = []
    for line in res.stdout.splitlines():
        m = re.search(r"Power Scheme GUID:\s*([0-9a-fA-F-]+)\s*\(([^)]+)\)\s*(\*?)", line)
        if m:
            plans.append((m.group(1), m.group(2).strip(), bool(m.group(3))))

    active = next((name for _g, name, is_act in plans if is_act), "Unknown")
    req = mode.strip().lower().replace("-", "_").replace(" ", "_")
    if req in {"", "status", "list", "current"}:
        return {
            "ok": True,
            "active_plan": active,
            "available": [name for _g, name, _a in plans],
        }

    aliases = {
        "high_performance": ("high performance", "ultimate performance", "performance", "gaming"),
        "performance": ("high performance", "ultimate performance", "performance"),
        "power_saver": ("power saver", "battery saver", "eco", "saver"),
        "battery_saver": ("power saver", "battery saver", "saver"),
        "balanced": ("balanced",),
    }
    terms = aliases.get(req, (req.replace("_", " "),))
    chosen = None
    for guid, name, _act in plans:
        low_n = name.lower()
        if any(t in low_n for t in terms):
            chosen = (guid, name)
            break

    if not chosen:
        return {
            "ok": False,
            "error": f"No Windows power plan matching '{mode}'. Available: {[n for _g, n, _a in plans]}",
        }
    try:
        sw = subprocess.run(
            ["powercfg", "/setactive", chosen[0]],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if sw.returncode != 0:
            return {"ok": False, "error": sw.stderr.strip() or "Failed to switch power plan."}
        return {"ok": True, "active_plan": chosen[1], "guid": chosen[0]}
    except (subprocess.SubprocessError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def list_startup_apps() -> dict[str, object]:
    """List Windows startup applications from HKCU/HKLM Run keys and user Startup folder."""
    items: list[dict[str, str]] = []
    keys = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "User"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "Machine"),
    ]
    for hive, subkey, scope in keys:
        try:
            with winreg.OpenKey(hive, subkey) as k:
                idx = 0
                while True:
                    try:
                        name, val, _t = winreg.EnumValue(k, idx)
                        items.append({"name": str(name), "scope": scope, "command": str(val)[:140]})
                        idx += 1
                    except OSError:
                        break
        except OSError:
            continue

    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    startup_dir = Path(appdata) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    if startup_dir.exists():
        try:
            for entry in startup_dir.iterdir():
                if not entry.name.lower().endswith(".ini"):
                    items.append({"name": entry.stem, "scope": "StartupFolder", "command": str(entry)})
        except OSError:
            pass
    return {"ok": True, "count": len(items), "startup_apps": items[:25]}


def empty_recycle_bin(confirm_cb=None) -> dict[str, object]:
    """Empty the Windows Recycle Bin safely after user confirmation."""
    if confirm_cb is None or not confirm_cb(
        "Empty Recycle Bin",
        "Permanently delete all files currently in the Windows Recycle Bin?",
    ):
        return {"ok": False, "error": "Cancelled by user."}
    try:
        from ctypes import wintypes

        s32 = ctypes.WinDLL("shell32", use_last_error=True)
        s32.SHEmptyRecycleBinW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.DWORD]
        s32.SHEmptyRecycleBinW.restype = ctypes.c_long
        # Flags: SHERB_NOCONFIRMATION (1) | SHERB_NOPROGRESSUI (2) | SHERB_NOSOUND (4)
        rc = s32.SHEmptyRecycleBinW(None, None, 0x07)
        rc_u32 = rc & 0xFFFFFFFF
        if rc_u32 not in (0, 0x8000FFFF):
            return {"ok": False, "error": f"SHEmptyRecycleBinW failed (0x{rc_u32:08X})."}
        already_empty = rc_u32 == 0x8000FFFF
        return {
            "ok": True,
            "emptied": rc_u32 == 0,
            "note": "Recycle Bin is now empty." if rc_u32 == 0 else "Recycle Bin was already empty.",
            "already_empty": already_empty,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _stop_ambient_locked() -> str:
    global _AMBIENT_STREAM, _AMBIENT_KIND
    was = _AMBIENT_KIND
    if _AMBIENT_STREAM is not None:
        try:
            _AMBIENT_STREAM.stop()
            _AMBIENT_STREAM.close()
        except Exception:
            pass
        _AMBIENT_STREAM = None
    _AMBIENT_KIND = ""
    return was


def start_ambient_sound(kind: str = "rain") -> dict[str, object]:
    """Start procedural soothing ambient focus audio (rain, brown, pink, ocean, white) using sounddevice."""
    global _AMBIENT_STREAM, _AMBIENT_KIND

    try:
        import numpy as np
        import sounddevice as sd
    except ImportError:
        return {"ok": False, "error": "sounddevice or numpy is not available for ambient sound."}

    style = kind.strip().lower()
    if style not in {"rain", "brown", "pink", "ocean", "white", "focus"}:
        style = "rain"
    if style == "focus":
        style = "brown"

    sr = 24000
    state = {"last_l": 0.0, "last_r": 0.0, "phase": 0.0, "b": [0.0] * 7}

    def _callback(outdata, frames, _time_info, _status) -> None:
        white_l = np.random.normal(0.0, 1.0, frames).astype(np.float32)
        white_r = np.random.normal(0.0, 1.0, frames).astype(np.float32)
        if style == "white":
            outdata[:, 0] = white_l * 0.045
            outdata[:, 1] = white_r * 0.045
            return

        if style in {"brown", "ocean", "rain"}:
            out_l = np.empty(frames, dtype=np.float32)
            out_r = np.empty(frames, dtype=np.float32)
            ll = state["last_l"]
            lr = state["last_r"]
            decay = 0.985 if style == "brown" else (0.975 if style == "ocean" else 0.93)
            drive = 0.032 if style in {"brown", "ocean"} else 0.08
            for i in range(frames):
                ll = (ll * decay) + float(white_l[i]) * drive
                lr = (lr * decay) + float(white_r[i]) * drive
                out_l[i] = ll
                out_r[i] = lr
            state["last_l"] = ll
            state["last_r"] = lr

            if style == "ocean":
                t = state["phase"] + np.arange(frames, dtype=np.float64) / sr
                state["phase"] = float((t[-1] + 1.0 / sr) % (1.0 / 0.14))
                env = 0.45 + 0.55 * (0.5 + 0.5 * np.sin(2.0 * math.pi * 0.14 * t))
                out_l *= env.astype(np.float32)
                out_r *= env.astype(np.float32)
            elif style == "rain":
                # Mix crisp high-frequency droplets gently into warm low noise
                out_l = out_l * 0.72 + white_l * 0.022
                out_r = out_r * 0.72 + white_r * 0.022

            gain = 0.35 if style in {"brown", "ocean"} else 0.30
            outdata[:, 0] = np.clip(out_l * gain, -0.35, 0.35)
            outdata[:, 1] = np.clip(out_r * gain, -0.35, 0.35)
            return

        # Pink approximation
        out_l = np.empty(frames, dtype=np.float32)
        b = state["b"]
        for i in range(frames):
            w = float(white_l[i])
            b[0] = 0.99886 * b[0] + w * 0.0555179
            b[1] = 0.99332 * b[1] + w * 0.0750759
            b[2] = 0.96900 * b[2] + w * 0.1538520
            out_l[i] = (b[0] + b[1] + b[2] + w * 0.1848) * 0.035
        outdata[:, 0] = np.clip(out_l, -0.3, 0.3)
        outdata[:, 1] = np.clip(out_l * 0.96 + white_r * 0.008, -0.3, 0.3)

    with _AMBIENT_LOCK:
        _stop_ambient_locked()
        try:
            stream = sd.OutputStream(samplerate=sr, channels=2, dtype="float32", callback=_callback, blocksize=1024)
            stream.start()
            _AMBIENT_STREAM = stream
            _AMBIENT_KIND = style
            return {"ok": True, "playing": style}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


def stop_ambient_sound() -> dict[str, object]:
    """Stop any currently playing ambient soundscape."""
    with _AMBIENT_LOCK:
        was = _stop_ambient_locked()
    return {"ok": True, "stopped": was or "none"}


atexit.register(stop_ambient_sound)


def find_recent_files(hours: int = 24, folder: str = "") -> dict[str, object]:
    """Find files created or modified within the last N hours across Desktop, Documents, Downloads."""
    roots = (
        [resolve_user_path(folder)]
        if folder.strip()
        else [
            resolve_user_path("downloads"),
            resolve_user_path("desktop"),
            resolve_user_path("documents"),
        ]
    )
    cutoff = time.time() - max(1, int(hours)) * 3600
    found: list[tuple[float, str, int]] = []
    for root in roots:
        if not root.exists():
            continue
        for dirpath, _dirs, files in os.walk(root):
            low = dirpath.lower()
            if any(s in low for s in ("\\.venv", "\\node_modules", "\\.git", "\\__pycache__")):
                continue
            for fn in files:
                fp = Path(dirpath) / fn
                try:
                    st = fp.stat()
                    if st.st_mtime >= cutoff:
                        found.append((st.st_mtime, str(fp), st.st_size))
                except OSError:
                    continue
    found.sort(key=lambda x: x[0], reverse=True)
    def _fmt_ts(mt: float) -> str:
        try:
            return dt.datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, ValueError):
            return "Unknown"

    items = [
        {
            "name": Path(p).name,
            "path": p,
            "modified": _fmt_ts(mt),
            "size_kb": round(sz / 1024, 1),
        }
        for mt, p, sz in found[:20]
    ]
    return {"ok": True, "hours": hours, "count": len(items), "files": items}


def batch_rename_files(
    folder: str,
    prefix: str = "",
    replace_from: str = "",
    replace_to: str = "",
    numbered: bool = False,
    confirm_cb=None,
) -> dict[str, object]:
    """Batch rename files inside a single folder (prefix, search/replace, or sequential numbering)."""
    root = resolve_user_path(folder)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    files = sorted([p for p in root.iterdir() if p.is_file()], key=lambda p: p.name.lower())
    if not files:
        return {"ok": False, "error": "No files to rename in that folder."}

    clean_prefix = re.sub(r'[<>:"/\\|?*]+', "_", prefix)
    clean_rep_to = re.sub(r'[<>:"/\\|?*]+', "_", replace_to)
    plan: list[tuple[Path, Path]] = []
    for idx, fp in enumerate(files, 1):
        stem = fp.stem
        if replace_from:
            stem = stem.replace(replace_from, clean_rep_to)
        if numbered:
            new_stem = f"{clean_prefix}{idx:02d}_{stem}" if clean_prefix else f"{idx:02d}_{stem}"
        else:
            new_stem = f"{clean_prefix}{stem}" if clean_prefix else stem
        new_name = re.sub(r'[<>:"/\\|?*]+', "_", f"{new_stem}{fp.suffix}").strip()
        if new_name and new_name != fp.name:
            plan.append((fp, fp.with_name(new_name)))

    if not plan:
        return {"ok": True, "renamed": 0, "note": "No filenames needed changes."}

    if confirm_cb is None:
        return {"ok": False, "error": "Cancelled: batch rename requires user confirmation."}
    sample = ", ".join(f"{a.name} -> {b.name}" for a, b in plan[:3])
    ok = confirm_cb("Batch Rename Files", f"Rename {len(plan)} file(s) in {root}?\nExample: {sample}")
    if not ok:
        return {"ok": False, "error": "Cancelled by user."}

    done = 0
    moves: list[tuple[Path, Path]] = []
    for src, dst in plan:
        try:
            same_file_case_rename = dst.exists() and src.resolve() == dst.resolve()
        except OSError:
            same_file_case_rename = False
        if dst.exists() and not same_file_case_rename:
            continue
        try:
            src.rename(dst)
            moves.append((src, dst))
            done += 1
        except OSError:
            continue
    if moves:
        from heynova.undo_vault import get_undo_vault

        get_undo_vault().record_moves(f"Batch rename in {root.name}", moves)
    return {"ok": True, "renamed": done, "folder": str(root)}


def read_clipboard_for_speech(max_chars: int = 1000) -> tuple[bool, str]:
    """Read current clipboard text cleanly for spoken playback."""
    raw = (_get_clipboard_text() or "").strip()
    if not raw:
        return False, "Your clipboard is empty."
    cleaned = re.sub(r"\s+", " ", raw)
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0] + ". Clipboard truncated."
    return True, cleaned


def add_expense(amount: float, category: str = "general", note: str = "") -> dict[str, object]:
    """Log an expense entry locally."""
    try:
        raw_val = float(amount)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Invalid amount."}
    if not math.isfinite(raw_val) or raw_val <= 0:
        return {"ok": False, "error": "Amount must be greater than zero."}
    val = round(raw_val, 2)
    if val <= 0:
        return {"ok": False, "error": "Amount must be greater than zero."}
    rows = _load_expenses()
    entry = {
        "ts": time.time(),
        "date": dt.date.today().isoformat(),
        "amount": val,
        "category": (category or "general").strip().lower(),
        "note": note.strip(),
    }
    rows.append(entry)
    _save_expenses(rows)
    return {"ok": True, "entry": entry, "total_entries": len(rows)}


def get_expense_summary(period: str = "month", export_excel: bool = False) -> dict[str, object]:
    """Summarize tracked expenses for 'today', 'week', 'month', or 'all', optionally exporting to Excel."""
    rows = _load_expenses()
    now = dt.date.today()
    p = period.strip().lower()
    if p == "today":
        cutoff = now
    elif p == "week":
        cutoff = now - dt.timedelta(days=7)
    elif p == "all":
        cutoff = dt.date(1970, 1, 1)
    else:
        cutoff = now.replace(day=1)

    filtered = []
    by_cat: dict[str, float] = {}
    total = 0.0
    for r in rows:
        try:
            d = dt.date.fromisoformat(str(r.get("date", "")))
        except ValueError:
            continue
        if d >= cutoff:
            amt = float(r.get("amount", 0))
            cat = str(r.get("category", "general"))
            total += amt
            by_cat[cat] = round(by_cat.get(cat, 0.0) + amt, 2)
            filtered.append(r)

    excel_path = ""
    if export_excel and filtered:
        sheet_rows = [
            [r.get("date", ""), r.get("category", ""), r.get("note", ""), float(r.get("amount", 0))]
            for r in filtered
        ]
        res_xl = office_tools.create_excel_workbook(
            title=f"Expenses_{p.title()}",
            sheets=[{"name": "Expenses", "headers": ["Date", "Category", "Note", "Amount"], "rows": sheet_rows}],
            filename=f"HeyNova_Expenses_{now.isoformat()}.xlsx",
        )
        excel_path = str(res_xl.get("path", ""))

    return {
        "ok": True,
        "period": p,
        "total": round(total, 2),
        "count": len(filtered),
        "by_category": by_cat,
        "excel_saved_to": excel_path,
    }


def draft_message(llm, kind: str, topic: str, tone: str = "professional", copy_to_clipboard: bool = True) -> dict[str, object]:
    """Draft a polished email, WhatsApp message, LinkedIn post, or letter and copy to clipboard."""
    prompt = (
        f"Write a concise, clear, ready-to-send {kind or 'email'} about '{topic}'. "
        f"Tone: {tone}. Output plain text with natural formatting only, no commentary."
    )
    text = llm.chat("You write crisp, natural, human-sounding messages.", prompt, max_tokens=450) if llm is not None else ""
    if not text:
        text = (
            f"Subject: {topic.title()}\n\n"
            f"Hi,\n\nI wanted to reach out regarding {topic}. "
            "Please let me know a good time to connect or if you need any details.\n\nBest regards"
        )
    if copy_to_clipboard:
        _set_clipboard_text(text)
    return {"ok": True, "kind": kind, "draft": text, "copied": copy_to_clipboard}


def generate_study_deck(llm, topic: str, count: int = 6, save_excel: bool = False) -> dict[str, object]:
    """Generate study flashcards (question & answer pairs) for any topic and optionally export to Excel."""
    n = max(3, min(15, int(count)))
    prompt = (
        f"Generate exactly {n} concise study flashcards about '{topic}'. "
        "Format each line strictly as: Q: <question> | A: <short clear answer>"
    )
    raw = llm.chat("You create high-yield study flashcards.", prompt, max_tokens=700) or ""
    cards: list[dict[str, str]] = []
    for line in raw.splitlines():
        if "|" in line and "Q:" in line:
            q_part, a_part = line.split("|", 1)
            q = q_part.replace("Q:", "").strip(" -•\t")
            a = a_part.replace("A:", "").strip(" -•\t")
            if q and a:
                cards.append({"question": q, "answer": a})
    if not cards:
        cards = [{"question": f"Key concept {i} of {topic}", "answer": f"Review definition and example for {topic}."} for i in range(1, n + 1)]

    saved_to = ""
    if save_excel:
        xl = office_tools.create_excel_workbook(
            title=f"{topic} Flashcards",
            sheets=[{"name": "Flashcards", "headers": ["Question", "Answer"], "rows": [[c["question"], c["answer"]] for c in cards]}],
        )
        saved_to = str(xl.get("path", ""))
    return {"ok": True, "topic": topic, "cards": cards, "excel_saved_to": saved_to}


def translate_text_quick(llm, text: str, target_lang: str) -> tuple[bool, str]:
    """Translate any text into a target language and copy the translation to clipboard."""
    src = text.strip()
    if not src:
        return False, "Tell me what text to translate."
    out = llm.chat(
        f"You are an accurate translator. Translate the user's text cleanly into {target_lang}. Output ONLY the translation.",
        src,
        max_tokens=300,
    )
    if not out:
        return False, "AI engine is unavailable to translate right now."
    _set_clipboard_text(out.strip())
    return True, out.strip()


def parse_clock_alarm_seconds(time_expr: str) -> tuple[int, str] | None:
    """Parse clock time like '7:30 am', '7:30 p.m.', '18:00', or '9 pm' into (seconds_from_now, formatted_time)."""
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?(?!\w)", time_expr.lower())
    if not m:
        return None
    hr = int(m.group(1))
    mn = int(m.group(2) or 0)
    mer = (m.group(3) or "").replace(".", "")
    if mn > 59 or hr > 23:
        return None
    if mer and (hr < 1 or hr > 12):
        return None
    if mer == "pm" and hr < 12:
        hr += 12
    elif mer == "am" and hr == 12:
        hr = 0

    now = dt.datetime.now()
    target = now.replace(hour=hr, minute=mn, second=0, microsecond=0)
    if target <= now:
        target += dt.timedelta(days=1)
    secs = max(5, int((target - now).total_seconds()))
    return secs, target.strftime("%I:%M %p").lstrip("0")


def get_daily_spark(kind: str = "quote") -> str:
    """Return an instant quote, developer tip, or joke."""
    k = kind.strip().lower()
    if "joke" in k or "funny" in k:
        return random.choice(_JOKES)
    if "tip" in k or "code" in k or "hack" in k:
        return random.choice(_DEV_TIPS)
    return random.choice(_QUOTES)
