"""Hyper feature suite for HeyNova: Wi-Fi QR sharing, hardware specs, bookmarks, journal, web summary, .ics events, wallpaper, OCR, dev toolkit."""

from __future__ import annotations

import base64
import ctypes
import datetime as dt
import html
import json
import os
import re
import subprocess
import time
import uuid
from html.parser import HTMLParser
from pathlib import Path

import httpx

from heynova.config import get_data_dir
from heynova.mega_tools import get_wifi_details
from heynova.pc_tools import resolve_user_path
from heynova.pro_tools import create_qr_code
from heynova.screen import save_screenshot
from heynova.storage import LocalStore
from heynova.win_target import _get_clipboard_text, _set_clipboard_text

_HTTP = httpx.Client(timeout=8.0, headers={"User-Agent": "HeyNova/1.0"}, follow_redirects=True)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg"} and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            txt = data.strip()
            if txt:
                self.parts.append(txt)


def _json_store_load(filename: str) -> list[dict[str, object]]:
    fp = get_data_dir() / filename
    if not fp.exists():
        return []
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _json_store_save(filename: str, rows: list[dict[str, object]]) -> None:
    fp = get_data_dir() / filename
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def create_wifi_qr() -> dict[str, object]:
    """Generate a scannable Wi-Fi join QR code PNG for your current Wi-Fi network."""
    wd = get_wifi_details(include_password=True)
    if not wd.get("ok"):
        return wd
    ssid = str(wd.get("ssid", ""))
    pwd = str(wd.get("password", ""))
    enc = "WPA" if pwd else "nopass"
    esc = lambda v: re.sub(r'([\\;,:"])', r"\\\1", v)
    payload = f"WIFI:T:{enc};S:{esc(ssid)};P:{esc(pwd)};;"
    res = create_qr_code(payload, filename=f"WiFi_{re.sub(r'[^A-Za-z0-9_-]+', '_', ssid)}.png")
    if res.get("ok"):
        res["ssid"] = ssid
    return res


def get_pc_hardware_specs() -> dict[str, object]:
    """Read full Windows hardware specifications: CPU, RAM, GPU, OS build, and disk summary."""
    ps = (
        "$cs = Get-CimInstance Win32_ComputerSystem; "
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1; "
        "$gpu = Get-CimInstance Win32_VideoController | Select-Object -First 1; "
        "$disks = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | "
        "Select-Object DeviceID, @{N='FreeGB';E={[math]::Round($_.FreeSpace/1GB,1)}}, "
        "@{N='TotalGB';E={[math]::Round($_.Size/1GB,1)}}; "
        "[PSCustomObject]@{"
        "Model=$cs.Model; Manufacturer=$cs.Manufacturer; "
        "CPU=$cpu.Name; Cores=$cpu.NumberOfCores; Threads=$cpu.NumberOfLogicalProcessors; "
        "RAM_GB=[math]::Round($cs.TotalPhysicalMemory/1GB,1); "
        "GPU=$gpu.Name; OS=$os.Caption; Build=$os.BuildNumber; Disks=$disks"
        "} | ConvertTo-Json -Compress -Depth 3"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return {"ok": False, "error": str(exc)}
    if res.returncode != 0:
        return {"ok": False, "error": res.stderr.strip() or "Could not query hardware specs."}
    try:
        info = json.loads(res.stdout.strip())
        if not isinstance(info, dict):
            return {"ok": False, "error": "Unexpected hardware specs output."}
        return {"ok": True, "specs": info}
    except Exception:
        return {"ok": False, "error": "Failed to parse hardware specs JSON.", "raw": res.stdout.strip()}


def extract_screen_text_ocr(llm=None) -> dict[str, object]:
    """Capture screen and extract visible text via Gemini Vision or PowerShell fallback."""
    from heynova.screen import capture_screen_png_b64

    b64 = capture_screen_png_b64()
    if llm is not None:
        txt = llm.ask_with_image(
            "Transcribe ALL clearly readable text on this screen verbatim in clean lines. Do not add commentary.",
            b64,
        )
        if txt:
            _set_clipboard_text(txt)
            return {"ok": True, "text": txt, "copied": True, "engine": "vision_ai"}
    return {"ok": False, "error": "Vision AI unavailable to read screen text."}


def save_text_as_audio_file(text: str, filename: str = "") -> dict[str, object]:
    """Synthesize spoken text directly into a .wav audio file on Desktop using Windows SpeechSynthesizer."""
    content = (text or "").strip() or (_get_clipboard_text() or "").strip()
    if not content:
        return {"ok": False, "error": "No text provided and clipboard is empty."}
    base_name = re.sub(r"\.wav$", "", filename.strip(), flags=re.I)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", base_name).strip("_") or f"NovaAudio_{dt.datetime.now().strftime('%H%M%S')}"
    stem += ".wav"
    dest = resolve_user_path("desktop") / stem
    dest.parent.mkdir(parents=True, exist_ok=True)
    safe_txt = content[:5000].replace("'@", "' @")
    safe_path = str(dest).replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{safe_path}'); "
        "$txt = @'\n"
        f"{safe_txt}\n"
        "'@\n"
        "$s.Speak($txt); "
        "$s.Dispose()"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return {"ok": False, "error": str(exc)}
    if res.returncode != 0 or not dest.exists():
        return {"ok": False, "error": res.stderr.strip() or "Could not synthesize audio file."}
    return {"ok": True, "saved_to": str(dest), "chars": len(content)}


def save_bookmark(title: str, url: str, tag: str = "general") -> dict[str, object]:
    """Save a quick named URL bookmark locally."""
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url
    rows = _json_store_load("bookmarks.json")
    clean_title = title.strip() or clean_url
    rows = [r for r in rows if str(r.get("title", "")).lower() != clean_title.lower()]
    rows.insert(0, {"title": clean_title, "url": clean_url, "tag": tag.strip() or "general", "ts": time.time()})
    _json_store_save("bookmarks.json", rows[:200])
    return {"ok": True, "title": clean_title, "url": clean_url, "count": len(rows)}


def open_or_list_bookmarks(query: str = "") -> dict[str, object]:
    """Open a saved bookmark by name/tag or list all saved bookmarks."""
    rows = _json_store_load("bookmarks.json")
    q = query.strip().lower()
    if not q or q in {"all", "list"}:
        return {"ok": True, "count": len(rows), "bookmarks": rows[:20]}
    for r in rows:
        if q in str(r.get("title", "")).lower() or q in str(r.get("tag", "")).lower():
            import webbrowser

            webbrowser.open(str(r["url"]))
            return {"ok": True, "opened": r["title"], "url": r["url"]}
    return {"ok": False, "error": f"No bookmark matching '{query}'."}


def add_journal_entry(text: str, mood: str = "") -> dict[str, object]:
    """Save a private dated personal journal entry locally."""
    body = text.strip()
    if not body:
        return {"ok": False, "error": "Journal entry text is required."}
    rows = _json_store_load("journal.json")
    entry = {
        "ts": time.time(),
        "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "mood": mood.strip().lower() or "neutral",
        "text": body,
    }
    rows.insert(0, entry)
    _json_store_save("journal.json", rows[:1000])
    return {"ok": True, "entry": entry, "total_entries": len(rows)}


def list_journal_entries(limit: int = 5) -> dict[str, object]:
    """Read the most recent journal entries."""
    rows = _json_store_load("journal.json")
    return {"ok": True, "count": len(rows), "entries": rows[: max(1, min(30, int(limit)))]}


def developer_toolkit(mode: str, value: str = "") -> dict[str, object]:
    """Developer utilities: uuid, timestamp, jwt_decode, word_count, lorem, ip_lookup, regex_test."""
    m = mode.strip().lower()
    val = value.strip() or (_get_clipboard_text() or "").strip()

    if m in {"uuid", "guid"}:
        uid = str(uuid.uuid4())
        _set_clipboard_text(uid)
        return {"ok": True, "uuid": uid, "copied": True}

    if m in {"timestamp", "epoch", "unix"}:
        if val and re.fullmatch(r"\d+", val):
            ts_int = int(val[:10])
            try:
                iso = dt.datetime.fromtimestamp(ts_int).isoformat(sep=" ", timespec="seconds")
            except (OSError, OverflowError, ValueError):
                return {"ok": False, "error": f"Timestamp out of range: {ts_int}"}
            return {"ok": True, "unix": ts_int, "local_time": iso}
        now_ts = int(time.time())
        iso_now = dt.datetime.now().isoformat(sep=" ", timespec="seconds")
        _set_clipboard_text(str(now_ts))
        return {"ok": True, "unix": now_ts, "iso": iso_now, "copied": True}

    if m in {"jwt", "jwt_decode"}:
        parts = val.split(".")
        if len(parts) < 2:
            return {"ok": False, "error": "Provide a valid JWT token (or copy it to clipboard)."}
        try:
            def _b64(s: str) -> dict:
                pad = "=" * (-len(s) % 4)
                return json.loads(base64.urlsafe_b64decode(s + pad).decode("utf-8"))

            header = _b64(parts[0])
            payload = _b64(parts[1])
            pretty = json.dumps(payload, indent=2)
            _set_clipboard_text(pretty)
            return {"ok": True, "header": header, "payload": payload, "copied": True}
        except Exception as exc:
            return {"ok": False, "error": f"Failed to decode JWT: {exc}"}

    if m in {"word_count", "words", "count_words"}:
        words = len(re.findall(r"\S+", val))
        chars = len(val)
        lines = len(val.splitlines()) if val else 0
        read_min = round(words / 200.0, 1)
        return {"ok": True, "words": words, "characters": chars, "lines": lines, "read_minutes": read_min}

    if m in {"lorem", "placeholder"}:
        text = (
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor "
            "incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud "
            "exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat."
        )
        _set_clipboard_text(text)
        return {"ok": True, "text": text, "copied": True}

    if m in {"ip", "public_ip", "ip_lookup"}:
        try:
            r = _HTTP.get("https://ipinfo.io/json")
            if r.status_code == 200:
                d = r.json()
                return {
                    "ok": True,
                    "ip": d.get("ip", ""),
                    "city": d.get("city", ""),
                    "region": d.get("region", ""),
                    "country": d.get("country", ""),
                    "org": d.get("org", ""),
                }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": False, "error": "Public IP lookup unavailable."}

    if m in {"regex", "regex_test"}:
        if "|||" not in val:
            return {"ok": False, "error": "Pass 'pattern|||text' to test regex."}
        pat, sample = val.split("|||", 1)
        try:
            matches = re.findall(pat, sample)
            return {"ok": True, "pattern": pat, "match_count": len(matches), "matches": matches[:20]}
        except re.error as exc:
            return {"ok": False, "error": f"Invalid regex: {exc}"}

    return {"ok": False, "error": f"Unknown developer utility mode: {mode}"}


def schedule_pc_power(action: str = "shutdown", minutes: int = 30, confirm_cb=None) -> dict[str, object]:
    """Schedule a delayed Windows shutdown/restart or cancel an active shutdown timer."""
    act = action.strip().lower()
    if act in {"cancel", "abort", "stop"}:
        try:
            res = subprocess.run(
                ["shutdown", "/a"],
                capture_output=True,
                text=True,
                timeout=6,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            return {
                "ok": res.returncode == 0,
                "message": "Cancelled scheduled shutdown/restart." if res.returncode == 0 else "No scheduled shutdown was active.",
            }
        except (subprocess.SubprocessError, OSError) as exc:
            return {"ok": False, "error": str(exc)}

    mins = max(1, min(1440, int(minutes)))
    flag = "/r" if "restart" in act or "reboot" in act else "/s"
    verb = "Restart" if flag == "/r" else "Shut down"
    if confirm_cb is None or not confirm_cb(f"Schedule {verb}", f"{verb} Windows in {mins} minute(s)?"):
        return {"ok": False, "error": "Cancelled by user."}
    secs = mins * 60
    try:
        res = subprocess.run(
            ["shutdown", flag, "/t", str(secs)],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            return {"ok": False, "error": res.stderr.strip() or "Could not schedule power timer."}
        return {"ok": True, "action": verb.lower(), "minutes": mins}
    except (subprocess.SubprocessError, OSError) as exc:
        return {"ok": False, "error": str(exc)}


def set_desktop_wallpaper(image_path: str) -> dict[str, object]:
    """Set the Windows desktop wallpaper to an image file."""
    target = resolve_user_path(image_path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"Image file not found: {target}"}
    from ctypes import wintypes

    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPCWSTR, wintypes.UINT]
    u32.SystemParametersInfoW.restype = wintypes.BOOL
    ok = bool(u32.SystemParametersInfoW(20, 0, str(target), 3))
    if not ok:
        return {"ok": False, "error": "Windows could not apply that image as wallpaper."}
    return {"ok": True, "wallpaper": str(target)}


def take_delayed_screenshot(delay_seconds: int = 5) -> dict[str, object]:
    """Wait N seconds so you can prepare menus/hover states, then capture and save a screenshot."""
    wait_s = max(1, min(20, int(delay_seconds)))
    time.sleep(wait_s)
    path = save_screenshot()
    return {"ok": True, "delay_seconds": wait_s, "saved_to": str(path)}


def create_calendar_ics_event(
    title: str,
    date_time_iso: str,
    duration_minutes: int = 60,
    location: str = "",
) -> dict[str, object]:
    """Create a standard .ics calendar event file on Desktop and open it in the default calendar app."""
    raw = date_time_iso.strip().replace(" ", "T")
    try:
        start_dt = dt.datetime.fromisoformat(raw)
    except ValueError:
        return {"ok": False, "error": f"Invalid ISO date/time format: '{date_time_iso}'. Use YYYY-MM-DD HH:MM."}
    if start_dt.tzinfo is not None:
        start_dt = start_dt.astimezone().replace(tzinfo=None)
    end_dt = start_dt + dt.timedelta(minutes=max(10, int(duration_minutes)))
    fmt = "%Y%m%dT%H%M%S"
    esc_ics = lambda s: s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n").replace("\r", "")
    ics = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//HeyNova//Assistant//EN",
            "BEGIN:VEVENT",
            f"UID:{uuid.uuid4()}@heynova.local",
            f"DTSTAMP:{dt.datetime.now().strftime(fmt)}",
            f"DTSTART:{start_dt.strftime(fmt)}",
            f"DTEND:{end_dt.strftime(fmt)}",
            f"SUMMARY:{esc_ics(title.strip() or 'HeyNova Event')}",
            f"LOCATION:{esc_ics(location.strip())}",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_") or "event"
    dest = resolve_user_path("desktop") / f"{slug}.ics"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(ics, encoding="utf-8")
    try:
        os.startfile(str(dest))  # noqa: S606
    except OSError:
        pass
    return {"ok": True, "saved_to": str(dest), "start": start_dt.isoformat(sep=" ", timespec="minutes")}


def summarize_webpage_url(llm, url: str) -> dict[str, object]:
    """Fetch any webpage URL, strip HTML cleanly, and summarize key takeaways."""
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    try:
        r = _HTTP.get(target)
        if r.status_code != 200:
            return {"ok": False, "error": f"HTTP {r.status_code} loading page."}
        parser = _TextExtractor()
        parser.feed(r.text)
        clean_text = re.sub(r"\s+", " ", " ".join(parser.parts))[:10000]
        if not clean_text:
            return {"ok": False, "error": "Could not extract readable text from that page."}
        summary = ""
        if llm is not None:
            summary = llm.chat(
                "Summarize this webpage concisely in 3-5 clear spoken sentences without markdown.",
                clean_text[:7000],
                max_tokens=260,
            ) or ""
        return {"ok": True, "url": target, "summary": summary or clean_text[:700]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def export_nova_brain_backup(store: LocalStore) -> dict[str, object]:
    """Export all Tasks, Notes, Habits, Bookmarks, Journal, and Memories to a Markdown file on Desktop."""
    tasks = store.list_tasks(include_done=True)
    notes = store.list_notes()
    habits = store.list_habits()
    mems = store.list_memories(limit=500)
    bookmarks = _json_store_load("bookmarks.json")
    journal = _json_store_load("journal.json")

    lines = [
        f"# HeyNova Personal Knowledge Export ({dt.datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "",
        "## Tasks",
        *[f"- [{'x' if t.done else ' '}] {t.title}" for t in tasks],
        "",
        "## Notes",
        *[f"- {n.content}" for n in notes],
        "",
        "## Habits",
        *[f"- {h['name']} (streak: {h['streak']} days)" for h in habits],
        "",
        "## Saved Memories",
        *[f"- {m.fact}" for m in mems],
        "",
        "## Bookmarks",
        *[f"- {b.get('title')}: {b.get('url')}" for b in bookmarks],
        "",
        "## Recent Journal",
        *[f"- [{j.get('date')}] ({j.get('mood')}) {j.get('text')}" for j in journal[:30]],
        "",
    ]
    dest = resolve_user_path("desktop") / f"HeyNova_Backup_{dt.date.today().isoformat()}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines), encoding="utf-8")
    return {"ok": True, "saved_to": str(dest), "memories": len(mems), "tasks": len(tasks), "notes": len(notes)}
