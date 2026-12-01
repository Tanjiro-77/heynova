"""Extended power tools for HeyNova: DOCX reader, OCR, news, currency, Wikipedia, windows, Wi-Fi share."""

from __future__ import annotations

import ctypes
import http.server
import secrets
import socketserver
import string
import subprocess
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import httpx

from heynova.pc_tools import get_network_info, resolve_user_path
from heynova.win_target import _set_clipboard_text

_HTTP = httpx.Client(timeout=7.0, headers={"User-Agent": "HeyNova/1.0"})

_FILE_SERVER_LOCK = threading.Lock()
_FILE_SERVER: socketserver.TCPServer | None = None


def read_document_text(path: str, max_chars: int = 8000) -> dict[str, object]:
    """Read .docx, .txt, .md, .py, .json, .csv, .log, or .html files on the PC."""
    target = resolve_user_path(path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"File not found: {target}"}
    try:
        if target.suffix.lower() == ".docx":
            with zipfile.ZipFile(target) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
            content = " ".join(texts)
        else:
            content = target.read_text(encoding="utf-8", errors="replace")
        return {
            "ok": True,
            "path": str(target),
            "content": content[:max_chars],
            "truncated": len(content) > max_chars,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def convert_currency(amount: float, from_curr: str, to_curr: str) -> dict[str, object]:
    """Live currency conversion using open.er-api.com."""
    f = from_curr.strip().upper()
    t = to_curr.strip().upper()
    try:
        r = _HTTP.get(f"https://open.er-api.com/v6/latest/{urllib.parse.quote(f)}")
        if r.status_code != 200:
            return {"ok": False, "error": "Currency API unavailable."}
        rates = r.json().get("rates") or {}
        if t not in rates:
            return {"ok": False, "error": f"Unknown target currency: {t}"}
        converted = round(float(amount) * float(rates[t]), 2)
        return {"ok": True, "amount": amount, "from": f, "to": t, "result": converted}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def get_news_headlines(topic: str = "") -> dict[str, object]:
    """Fetch top live news headlines via Google News RSS without opening a browser."""
    q = topic.strip()
    if q:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote_plus(q)}&hl=en-US&gl=US&ceid=US:en"
    else:
        url = "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"
    try:
        r = _HTTP.get(url)
        if r.status_code != 200:
            return {"ok": False, "error": "Could not fetch news."}
        root = ET.fromstring(r.text)
        titles = []
        for item in root.findall("./channel/item")[:6]:
            t_el = item.find("title")
            if t_el is not None and t_el.text:
                titles.append(t_el.text.strip())
        return {"ok": True, "topic": q or "top", "headlines": titles}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def wiki_summary(topic: str) -> dict[str, object]:
    """Fetch a concise Wikipedia summary for any topic."""
    slug = urllib.parse.quote(topic.strip().replace(" ", "_"))
    try:
        r = _HTTP.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}")
        if r.status_code != 200:
            return {"ok": False, "error": f"No Wikipedia summary found for '{topic}'."}
        data = r.json()
        return {
            "ok": True,
            "title": data.get("title", topic),
            "summary": str(data.get("extract", ""))[:1200],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def top_processes(limit: int = 6) -> dict[str, object]:
    """List top CPU/memory processes on Windows."""
    ps = (
        f"Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First {int(limit)} "
        "Name, @{N='RAM_MB';E={[math]::Round($_.WorkingSet64/1MB,1)}}, "
        "@{N='CPU_s';E={[math]::Round($_.CPU,1)}} | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=7,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            return {"ok": False, "error": res.stderr.strip()}
        return {"ok": True, "processes": res.stdout.strip()}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def window_action(action: str) -> dict[str, object]:
    """Control active or desktop windows: minimize_all, show_desktop, snap_left, snap_right, maximize, minimize, switch_app."""
    from ctypes import wintypes

    act = action.strip().lower().replace(" ", "_")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
    user32.keybd_event.restype = None
    VK_LWIN = 0x5B
    VK_ALT = 0x12
    VK_TAB = 0x09
    KEYUP = 0x0002

    def _combo(mod: int, key: int) -> None:
        user32.keybd_event(mod, 0, 0, 0)
        user32.keybd_event(key, 0, 0, 0)
        time.sleep(0.03)
        user32.keybd_event(key, 0, KEYUP, 0)
        user32.keybd_event(mod, 0, KEYUP, 0)

    if act in {"show_desktop", "minimize_all"}:
        _combo(VK_LWIN, 0x44)  # Win+D
        return {"ok": True, "action": act}
    if act == "snap_left":
        _combo(VK_LWIN, 0x25)
        return {"ok": True, "action": act}
    if act == "snap_right":
        _combo(VK_LWIN, 0x27)
        return {"ok": True, "action": act}
    if act == "switch_app":
        _combo(VK_ALT, VK_TAB)
        return {"ok": True, "action": act}
    hwnd = user32.GetForegroundWindow()
    if hwnd and act == "maximize":
        user32.ShowWindow(hwnd, 3)
        return {"ok": True, "action": act}
    if hwnd and act == "minimize":
        user32.ShowWindow(hwnd, 6)
        return {"ok": True, "action": act}
    return {"ok": False, "error": f"Unknown window action: {action}"}


def open_windows_settings(panel: str) -> dict[str, object]:
    """Open a Windows Settings page (bluetooth, wifi, display, sound, battery, update, privacy, nightlight)."""
    uri_map = {
        "bluetooth": "ms-settings:bluetooth",
        "wifi": "ms-settings:network-wifi",
        "network": "ms-settings:network-status",
        "display": "ms-settings:display",
        "nightlight": "ms-settings:nightlight",
        "sound": "ms-settings:sound",
        "battery": "ms-settings:batterysaver",
        "update": "ms-settings:windowsupdate",
        "microphone": "ms-settings:privacy-microphone",
        "apps": "ms-settings:appsfeatures",
    }
    key = panel.strip().lower().replace(" ", "")
    uri = uri_map.get(key, f"ms-settings:{key}")
    try:
        import os

        os.startfile(uri)  # noqa: S606
        return {"ok": True, "opened": uri}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def generate_password(length: int = 16, copy_to_clipboard: bool = True) -> dict[str, object]:
    """Generate a strong random password and copy it to the clipboard."""
    n = max(8, min(64, int(length)))
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*_-+"
    pwd = "".join(secrets.choice(alphabet) for _ in range(n))
    if copy_to_clipboard:
        _set_clipboard_text(pwd)
    return {"ok": True, "password": pwd, "copied": copy_to_clipboard}


def share_folder_wifi(folder: str = "desktop", start: bool = True, port: int = 8765) -> dict[str, object]:
    """Start or stop a temporary local Wi-Fi HTTP file server for sharing files with your phone."""
    global _FILE_SERVER
    with _FILE_SERVER_LOCK:
        if not start:
            if _FILE_SERVER is not None:
                _FILE_SERVER.shutdown()
                _FILE_SERVER.server_close()
                _FILE_SERVER = None
            return {"ok": True, "stopped": True}

        if _FILE_SERVER is not None:
            _FILE_SERVER.shutdown()
            _FILE_SERVER.server_close()
            _FILE_SERVER = None

        target = resolve_user_path(folder)
        if not target.exists() or not target.is_dir():
            return {"ok": False, "error": f"Folder not found: {target}"}

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(target), **kwargs)

            def log_message(self, format, *args):
                pass

        class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        srv = None
        bound_port = port
        for cand in range(port, port + 12):
            try:
                srv = ThreadedHTTPServer(("0.0.0.0", cand), Handler)
                bound_port = cand
                break
            except OSError:
                continue
        if srv is None:
            return {"ok": False, "error": "No available local port for Wi-Fi sharing."}
        _FILE_SERVER = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        ip = str(get_network_info().get("local_ip") or "127.0.0.1")
        if ip in {"", "Unknown"}:
            ip = "127.0.0.1"
        return {"ok": True, "url": f"http://{ip}:{bound_port}", "folder": str(target)}
