"""Pro desktop utilities for HeyNova: color picker, QR generator, large file finder, media downloader, stats."""

from __future__ import annotations

import ctypes
import os
import urllib.parse
from pathlib import Path

import httpx
from PIL import ImageGrab

from heynova.pc_tools import resolve_user_path
from heynova.storage import LocalStore
from heynova.win_target import _set_clipboard_text


def pick_cursor_color() -> dict[str, object]:
    """Read the RGB and HEX color under the current mouse cursor and copy HEX to clipboard."""
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    try:
        pt = POINT()
        if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return {"ok": False, "error": "Could not read mouse cursor position."}
        img = ImageGrab.grab(bbox=(pt.x, pt.y, pt.x + 1, pt.y + 1), all_screens=True)
        r, g, b = img.getpixel((0, 0))[:3]
        hex_code = f"#{r:02X}{g:02X}{b:02X}"
        _set_clipboard_text(hex_code)
        return {"ok": True, "x": pt.x, "y": pt.y, "hex": hex_code, "rgb": [r, g, b], "copied": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def find_largest_files(folder: str = "downloads", count: int = 8) -> dict[str, object]:
    """Find the largest files in a folder (e.g. 'downloads', 'desktop', 'documents')."""
    root = resolve_user_path(folder)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    entries: list[tuple[int, str]] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        low = dirpath.lower()
        if any(skip in low for skip in ("\\.venv", "\\node_modules", "\\.git")):
            continue
        for fn in filenames:
            fp = Path(dirpath) / fn
            try:
                entries.append((fp.stat().st_size, str(fp)))
            except OSError:
                continue
    entries.sort(key=lambda x: x[0], reverse=True)
    top = [
        {"path": p, "size_mb": round(sz / (1024 * 1024), 2)}
        for sz, p in entries[: max(1, min(20, int(count)))]
    ]
    return {"ok": True, "folder": str(root), "largest_files": top}


def create_qr_code(text_or_url: str, filename: str = "heynova_qr.png") -> dict[str, object]:
    """Generate a QR code PNG for any text or URL and save it to Desktop."""
    data = text_or_url.strip()
    if not data:
        return {"ok": False, "error": "Provide text or URL for the QR code."}
    url = f"https://api.qrserver.com/v1/create-qr-code/?size=360x360&data={urllib.parse.quote(data)}"
    try:
        with httpx.Client(timeout=8.0) as client:
            r = client.get(url)
            if r.status_code != 200:
                return {"ok": False, "error": "QR generation service unavailable."}
        import re

        desktop = resolve_user_path("desktop")
        desktop.mkdir(parents=True, exist_ok=True)
        raw_name = Path(filename or "heynova_qr.png").name
        safe_name = re.sub(r'[<>:"/\\|?*]+', "_", raw_name).strip(" .") or "heynova_qr.png"
        if not safe_name.lower().endswith(".png"):
            safe_name += ".png"
        dest = desktop / safe_name
        dest.write_bytes(r.content)
        try:
            os.startfile(str(dest))  # noqa: S606
        except OSError:
            pass
        return {"ok": True, "saved_to": str(dest), "data": data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def download_media(query_or_url: str, audio_only: bool = True) -> dict[str, object]:
    """Download audio (m4a) or video (mp4) into Downloads using yt-dlp."""
    try:
        import yt_dlp
    except ImportError:
        return {"ok": False, "error": "yt-dlp is not installed."}

    dl_dir = resolve_user_path("downloads")
    dl_dir.mkdir(parents=True, exist_ok=True)
    target = query_or_url.strip()
    if not target.startswith(("http://", "https://")):
        target = f"ytsearch1:{target}"

    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio" if audio_only else "best[ext=mp4]/best",
        "outtmpl": str(dl_dir / "%(title).80s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(target, download=True)
            entries = info.get("entries") if isinstance(info, dict) else None
            entry = next(iter(entries), info) if entries is not None else info
            title = str(entry.get("title", "media")) if isinstance(entry, dict) else "media"
            return {"ok": True, "title": title, "folder": str(dl_dir), "audio_only": audio_only}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def get_productivity_stats(store: LocalStore) -> dict[str, object]:
    """Return a summary of tasks, notes, habits, memories, and conversations."""
    all_tasks = store.list_tasks(include_done=True)
    done_tasks = [t for t in all_tasks if t.done]
    open_tasks = [t for t in all_tasks if not t.done]
    habits = store.list_habits()
    return {
        "ok": True,
        "open_tasks": len(open_tasks),
        "completed_tasks": len(done_tasks),
        "notes_count": len(store.list_notes()),
        "habits_count": len(habits),
        "best_habit_streak": max((int(h["streak"]) for h in habits), default=0),
        "memories_count": len(store.list_memories(limit=500)),
        "recent_turns": len(store.recent_history(limit=500)),
    }
