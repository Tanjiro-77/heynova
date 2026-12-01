"""Apex power tools: disk analyzer, Bluetooth & services, battery health, voice memos,
image-to-PDF & color palette extraction, deterministic clipboard transforms,
file checksums, website/REST API checker, port killer, and daily briefing.
"""

from __future__ import annotations

import collections
import ctypes
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import wave
from pathlib import Path
from typing import Callable

import httpx
import numpy as np
import sounddevice as sd
from PIL import Image, ImageGrab

from heynova import skills, super_tools
from heynova.pc_tools import resolve_user_path
from heynova.win_target import _get_clipboard_text, _set_clipboard_text

_HTTP = httpx.Client(timeout=8.0, follow_redirects=True, headers={"User-Agent": "HeyNova/1.0"})
_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def _run_ps(ps_script: str, timeout: int = 8) -> tuple[bool, str]:
    """Run a hidden PowerShell snippet and return (ok, stdout_or_err)."""
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out = (res.stdout or "").strip()
        err = (res.stderr or "").strip()
        if res.returncode != 0:
            return False, err or out or f"PowerShell exited with code {res.returncode}"
        return True, out
    except Exception as exc:
        return False, str(exc)


def _unique_output_path(folder: str, stem: str, ext: str) -> Path:
    """Resolve destination folder safely and return a non-colliding file path."""
    base_dir = resolve_user_path(folder or "desktop")
    if base_dir.exists() and not base_dir.is_dir():
        base_dir = resolve_user_path("desktop")
    base_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip(" ._") or "HeyNova_Output"
    candidate = base_dir / f"{safe_stem}{ext}"
    idx = 2
    while candidate.exists():
        candidate = base_dir / f"{safe_stem}_{idx}{ext}"
        idx += 1
    return candidate


# ---------------------------------------------------------------------------
# 1. Storage, Bluetooth, Services & Battery Diagnostics
# ---------------------------------------------------------------------------


def analyze_disk_drives() -> dict[str, object]:
    """Inspect all mounted fixed/removable Windows drives with used/free GB and percent."""
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_unicode_buffer(512)
    length = kernel32.GetLogicalDriveStringsW(len(buf), buf)
    if not length:
        return {"ok": False, "error": "Could not enumerate Windows drives."}

    raw_drives = [d for d in buf[:length].split("\x00") if d]
    drives: list[dict[str, object]] = []
    parts_spoken: list[str] = []

    for drv in raw_drives:
        dtype = int(kernel32.GetDriveTypeW(drv))
        if dtype not in (2, 3):  # 2=Removable, 3=Fixed
            continue
        try:
            usage = shutil.disk_usage(drv)
        except OSError:
            continue
        label_buf = ctypes.create_unicode_buffer(128)
        kernel32.GetVolumeInformationW(drv, label_buf, len(label_buf), None, None, None, None, 0)
        label = label_buf.value.strip() or ("Removable" if dtype == 2 else "Local Disk")
        total_gb = round(usage.total / (1024**3), 1)
        free_gb = round(usage.free / (1024**3), 1)
        used_pct = round((usage.used / usage.total) * 100.0, 1) if usage.total else 0.0
        drives.append(
            {
                "drive": drv.rstrip("\\"),
                "label": label,
                "type": "Removable" if dtype == 2 else "Fixed",
                "total_gb": total_gb,
                "free_gb": free_gb,
                "used_percent": used_pct,
            }
        )
        parts_spoken.append(f"{drv.rstrip('\\')} ({label}) has {free_gb} GB free of {total_gb} GB")

    if not drives:
        return {"ok": False, "error": "No readable drives found."}
    return {"ok": True, "drives": drives, "summary": "; ".join(parts_spoken) + "."}


def list_bluetooth_devices() -> dict[str, object]:
    """List paired/present Bluetooth devices and whether Windows sees them as OK/Error."""
    ps = (
        "Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | "
        "Where-Object { $_.FriendlyName -and $_.FriendlyName -notmatch 'Enumerator|Adapter|Radio|Transport|RFCOMM' } | "
        "Select-Object -First 15 FriendlyName, Status | ConvertTo-Json -Compress"
    )
    ok, out = _run_ps(ps, timeout=8)
    if not ok:
        return {"ok": False, "error": out}
    if not out:
        return {"ok": True, "devices": [], "summary": "No Bluetooth devices were detected."}
    try:
        parsed = json.loads(out)
        items = parsed if isinstance(parsed, list) else [parsed]
        devices = [
            {"name": str(d.get("FriendlyName", "")).strip(), "status": str(d.get("Status", "")).strip()}
            for d in items
            if str(d.get("FriendlyName", "")).strip()
        ]
        summary = ", ".join(f"{d['name']} ({d['status']})" for d in devices[:8])
        return {"ok": True, "devices": devices, "summary": summary or "No Bluetooth devices found."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def list_windows_services_summary(
    filter_text: str = "",
    status_filter: str = "Running",
    limit: int = 15,
) -> dict[str, object]:
    """Query Windows services filtered cleanly by status and/or keyword."""
    lim = max(1, min(40, int(limit)))
    sf = status_filter.strip().lower()
    filt = re.sub(r"[^a-zA-Z0-9 _.-]", "", filter_text.strip())
    clauses = []
    if sf in {"running", "stopped", "paused"}:
        clauses.append(f"$_.Status -eq '{sf.title()}'")
    if filt:
        clauses.append(f"($_.Name -like '*{filt}*' -or $_.DisplayName -like '*{filt}*')")
    where_block = f"Where-Object {{ {' -and '.join(clauses)} }} | " if clauses else ""
    ps = (
        f"Get-Service | {where_block}"
        f"Select-Object -First {lim} Name, DisplayName, @{{N='Status';E={{$_.Status.ToString()}}}} | "
        "ConvertTo-Json -Compress"
    )
    ok, out = _run_ps(ps, timeout=8)
    if not ok:
        return {"ok": False, "error": out}
    if not out:
        return {"ok": True, "services": [], "summary": "No matching Windows services found."}
    try:
        parsed = json.loads(out)
        items = parsed if isinstance(parsed, list) else [parsed]
        return {"ok": True, "count": len(items), "services": items}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def get_battery_health_detail() -> dict[str, object]:
    """Read AC status, battery charge, power saver mode, estimated runtime, and health status."""
    status = _SystemPowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return {"ok": False, "error": "Could not read Windows power status."}

    if (status.BatteryFlag & 128) != 0:
        return {
            "ok": True,
            "has_battery": False,
            "ac_connected": status.ACLineStatus == 1,
            "summary": "This PC is running on AC desktop power with no internal battery.",
        }

    pct = None if status.BatteryLifePercent == 255 else int(status.BatteryLifePercent)
    ac = status.ACLineStatus == 1
    saver = status.SystemStatusFlag == 1
    mins = (
        None
        if status.BatteryLifeTime == 0xFFFFFFFF
        else round(int(status.BatteryLifeTime) / 60)
    )

    ok_wmi, out_wmi = _run_ps(
        "Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | "
        "Select-Object -First 1 Name, Status, EstimatedRunTime | ConvertTo-Json -Compress",
        timeout=5,
    )
    wmi_info: dict[str, object] = {}
    if ok_wmi and out_wmi:
        try:
            parsed_wmi = json.loads(out_wmi)
            wmi_info = parsed_wmi if isinstance(parsed_wmi, dict) else {}
        except Exception:
            wmi_info = {}

    parts = [f"Battery is at {pct}%"] if pct is not None else ["Battery level unknown"]
    parts.append("plugged in" if ac else "on battery")
    if saver:
        parts.append("Battery Saver is ON")
    if mins is not None and not ac:
        hrs, rem = divmod(mins, 60)
        parts.append(f"about {hrs}h {rem}m remaining" if hrs else f"about {rem}m remaining")
    if wmi_info.get("Status"):
        parts.append(f"health status: {wmi_info['Status']}")

    return {
        "ok": True,
        "has_battery": True,
        "percent": pct,
        "ac_connected": ac,
        "battery_saver": saver,
        "estimated_minutes": mins,
        "wmi": wmi_info,
        "summary": ", ".join(parts) + ".",
    }


# ---------------------------------------------------------------------------
# 2. Voice Memo Recorder, Images-to-PDF & Color Palette Extractor
# ---------------------------------------------------------------------------


def record_voice_memo(
    seconds: int = 8,
    folder: str = "desktop",
    filename: str = "",
) -> dict[str, object]:
    """Record microphone audio cleanly into a standard .wav file without external tools."""
    dur = max(2, min(60, int(seconds)))
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = filename.removesuffix(".wav").strip() if filename.strip() else f"VoiceMemo_{stamp}"
    dest = _unique_output_path(folder, stem, ".wav")

    try:
        dev = sd.query_devices(kind="input")
        default_sr = int(float(dev.get("default_samplerate") or 16000))
    except Exception:
        default_sr = 16000

    last_err = "No working microphone sample rate found."
    for sr in (16000, default_sr, 44100):
        try:
            frames = int(dur * sr)
            audio = sd.rec(frames, samplerate=sr, channels=1, dtype="float32")
            sd.wait()
            pcm = (np.clip(audio[:, 0], -1.0, 1.0) * 32767.0).astype(np.int16)
            with wave.open(str(dest), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())
            size_kb = round(dest.stat().st_size / 1024.0, 1)
            return {
                "ok": True,
                "path": str(dest),
                "duration_seconds": dur,
                "sample_rate": sr,
                "size_kb": size_kb,
            }
        except Exception as exc:
            last_err = str(exc)
    return {"ok": False, "error": f"Could not record microphone audio: {last_err}"}


def _to_rgb_page(path: Path) -> Image.Image:
    """Open an image file, apply EXIF rotation, and flatten transparency onto a white RGB page."""
    from PIL import ImageOps

    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA", "P", "RGBa"):
            rgba = im.convert("RGBA")
            canvas = Image.new("RGB", rgba.size, "white")
            canvas.paste(rgba, mask=rgba.split()[3])
            return canvas
        return im.convert("RGB")


def images_to_pdf(
    folder_or_paths: str,
    output_name: str = "Combined_Images.pdf",
    dest_folder: str = "desktop",
    open_after: bool = True,
) -> dict[str, object]:
    """Combine a folder of images or comma-separated image paths into one multi-page PDF."""
    raw = folder_or_paths.strip()
    if not raw:
        return {"ok": False, "error": "Provide a folder path or image paths to combine."}

    img_paths: list[Path] = []
    if "," in raw or ";" in raw:
        for chunk in re.split(r"[,;]", raw):
            p = resolve_user_path(chunk.strip())
            if p.is_file() and p.suffix.lower() in _IMG_EXTS:
                img_paths.append(p)
    else:
        target = (
            Path.home() / "Pictures" / "Screenshots"
            if raw.lower() in {"screenshots", "screenshot"}
            else resolve_user_path(raw)
        )
        if target.is_file() and target.suffix.lower() in _IMG_EXTS:
            img_paths = [target]
        elif target.is_dir():
            img_paths = sorted(
                p for p in target.iterdir() if p.is_file() and p.suffix.lower() in _IMG_EXTS
            )

    if not img_paths:
        return {"ok": False, "error": f"No supported images found in '{raw}'."}

    stem = output_name.strip().removesuffix(".pdf") or "Combined_Images"
    dest = _unique_output_path(dest_folder, stem, ".pdf")
    pages: list[Image.Image] = []
    try:
        for p in img_paths[:100]:
            pages.append(_to_rgb_page(p))
        pages[0].save(str(dest), "PDF", resolution=150.0, save_all=True, append_images=pages[1:])
        if open_after:
            try:
                os.startfile(str(dest))  # noqa: S606
            except OSError:
                pass
        return {"ok": True, "path": str(dest), "pages": len(pages)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        for pg in pages:
            pg.close()


def extract_image_palette(image_path: str = "") -> dict[str, object]:
    """Extract the top 5 dominant HEX colors from an image file (or the current screen)."""
    try:
        if image_path.strip():
            src = resolve_user_path(image_path.strip())
            if not src.is_file():
                return {"ok": False, "error": f"Image not found: {src}"}
            with Image.open(src) as im:
                rgb = im.convert("RGB")
        else:
            rgb = ImageGrab.grab().convert("RGB")

        rgb.thumbnail((160, 160), Image.Resampling.BILINEAR)
        quant = rgb.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
        palette = quant.getpalette() or []
        counts = quant.getcolors(maxcolors=256) or []
        total_px = sum(c for c, _ in counts) or 1
        counts.sort(key=lambda pair: pair[0], reverse=True)

        colors: list[dict[str, object]] = []
        seen: set[str] = set()
        for cnt, idx in counts:
            base = idx * 3
            if base + 2 >= len(palette):
                continue
            r, g, b = palette[base], palette[base + 1], palette[base + 2]
            hx = f"#{r:02X}{g:02X}{b:02X}"
            if hx in seen:
                continue
            seen.add(hx)
            colors.append({"hex": hx, "percent": round((cnt / total_px) * 100.0, 1)})
            if len(colors) >= 5:
                break

        hex_list = [str(c["hex"]) for c in colors]
        _set_clipboard_text(", ".join(hex_list))
        return {
            "ok": True,
            "source": image_path.strip() or "current screen",
            "colors": colors,
            "hex_list": hex_list,
            "copied": True,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 3. Deterministic Clipboard Transforms, Checksums, HTTP/API & Port Killer
# ---------------------------------------------------------------------------


def transform_clipboard_text(mode: str) -> dict[str, object]:
    """Transform clipboard text instantly: uppercase, lowercase, titlecase, snake_case,
    camel_case, sort_lines, dedupe_lines, reverse_lines, strip_blank_lines,
    extract_urls, extract_emails, or word_stats.
    """
    raw = _get_clipboard_text()
    if not raw or not raw.strip():
        return {"ok": False, "error": "Your clipboard is empty."}

    m = mode.strip().lower().replace("-", "_").replace(" ", "_")
    lines = raw.splitlines()
    transformed: str | None = None

    if m in {"upper", "uppercase"}:
        transformed = raw.upper()
    elif m in {"lower", "lowercase"}:
        transformed = raw.lower()
    elif m in {"title", "titlecase"}:
        transformed = raw.title()
    elif m in {"snake", "snake_case"}:
        words = re.findall(r"[A-Za-z0-9]+", raw)
        transformed = "_".join(w.lower() for w in words)
    elif m in {"camel", "camel_case"}:
        words = [w for w in re.findall(r"[A-Za-z0-9]+", raw) if w]
        transformed = words[0].lower() + "".join(w.capitalize() for w in words[1:]) if words else ""
    elif m in {"sort", "sort_lines"}:
        transformed = "\n".join(sorted(lines, key=str.casefold))
    elif m in {"sort_desc", "sort_lines_desc"}:
        transformed = "\n".join(sorted(lines, key=str.casefold, reverse=True))
    elif m in {"dedupe", "dedupe_lines", "unique_lines"}:
        transformed = "\n".join(dict.fromkeys(lines))
    elif m in {"reverse", "reverse_lines"}:
        transformed = "\n".join(reversed(lines))
    elif m in {"strip", "strip_blank_lines", "remove_blank_lines"}:
        transformed = "\n".join(ln.strip() for ln in lines if ln.strip())
    elif m in {"extract_urls", "urls"}:
        found = list(dict.fromkeys(re.findall(r"https?://[^\s<>\"')]+", raw)))
        if not found:
            return {"ok": False, "error": "No URLs found in the clipboard text."}
        transformed = "\n".join(found)
    elif m in {"extract_emails", "emails"}:
        found = list(dict.fromkeys(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw)))
        if not found:
            return {"ok": False, "error": "No email addresses found in the clipboard text."}
        transformed = "\n".join(found)
    elif m in {"word_stats", "stats", "word_count"}:
        words = re.findall(r"\b\w+\b", raw.lower())
        top = collections.Counter(words).most_common(5)
        return {
            "ok": True,
            "mode": "word_stats",
            "lines": len(lines),
            "words": len(words),
            "characters": len(raw),
            "top_words": [{"word": w, "count": c} for w, c in top],
        }
    else:
        return {"ok": False, "error": f"Unknown transform mode: {mode}"}

    _set_clipboard_text(transformed)
    return {
        "ok": True,
        "mode": m,
        "preview": transformed[:300],
        "copied": True,
    }


def file_checksums(path: str) -> dict[str, object]:
    """Compute exact MD5, SHA-1, and SHA-256 hashes + size for any local file."""
    target = resolve_user_path(path.strip())
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"File not found: {target}"}

    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    try:
        with target.open("rb") as fh:
            while chunk := fh.read(65536):
                md5.update(chunk)
                sha1.update(chunk)
                sha256.update(chunk)
        sha_hex = sha256.hexdigest()
        _set_clipboard_text(sha_hex)
        st = target.stat()
        return {
            "ok": True,
            "path": str(target),
            "size_bytes": st.st_size,
            "size_mb": round(st.st_size / (1024 * 1024), 2),
            "md5": md5.hexdigest(),
            "sha1": sha1.hexdigest(),
            "sha256": sha_hex,
            "sha256_copied": True,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _normalize_url(raw_url: str) -> str:
    clean = raw_url.strip()
    if clean and not re.match(r"^https?://", clean, re.IGNORECASE):
        clean = f"https://{clean}"
    return clean


def check_website_status(url: str) -> dict[str, object]:
    """Check if a website/endpoint is reachable, returning HTTP status, final URL, and latency."""
    target = _normalize_url(url)
    if not target:
        return {"ok": False, "error": "Provide a URL or domain to check."}
    t0 = time.perf_counter()
    try:
        resp = _HTTP.head(target)
        if resp.status_code in (405, 501):
            resp = _HTTP.get(target)
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "ok": True,
            "up": 200 <= resp.status_code < 400,
            "status_code": resp.status_code,
            "reason": resp.reason_phrase,
            "final_url": str(resp.url),
            "latency_ms": ms,
        }
    except Exception as exc:
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {"ok": False, "up": False, "url": target, "latency_ms": ms, "error": str(exc)}


def quick_http_request(
    url: str,
    method: str = "GET",
    headers_json: str = "",
    body: str = "",
) -> dict[str, object]:
    """Run a clean HTTP API request (GET/POST/PUT/DELETE/PATCH) and return status, latency & body."""
    target = _normalize_url(url)
    verb = method.strip().upper() or "GET"
    if verb not in {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD"}:
        return {"ok": False, "error": f"Unsupported HTTP method: {verb}"}
    if not target:
        return {"ok": False, "error": "URL is required."}

    headers: dict[str, str] = {}
    if headers_json.strip():
        try:
            loaded = json.loads(headers_json)
            if isinstance(loaded, dict):
                headers = {str(k): str(v) for k, v in loaded.items()}
        except Exception as exc:
            return {"ok": False, "error": f"Invalid headers JSON: {exc}"}

    req_kwargs: dict[str, object] = {"headers": headers}
    if body and verb in {"POST", "PUT", "PATCH", "DELETE"}:
        stripped = body.lstrip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                req_kwargs["json"] = json.loads(body)
            except Exception:
                req_kwargs["content"] = body.encode("utf-8")
        else:
            req_kwargs["content"] = body.encode("utf-8")

    t0 = time.perf_counter()
    try:
        resp = _HTTP.request(verb, target, **req_kwargs)
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "ok": True,
            "status_code": resp.status_code,
            "latency_ms": ms,
            "content_type": resp.headers.get("content-type", ""),
            "body_preview": resp.text[:2500],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def kill_process_on_port(
    port: int,
    confirm_cb: Callable[[str, str], bool] | None = None,
) -> dict[str, object]:
    """Find the Windows process listening on a TCP port and stop it after confirmation."""
    try:
        p = int(port)
    except (TypeError, ValueError):
        return {"ok": False, "error": f"Invalid TCP port: {port}"}
    if p <= 0 or p > 65535:
        return {"ok": False, "error": f"Invalid TCP port: {p}"}

    ps = (
        f"Get-NetTCPConnection -LocalPort {p} -ErrorAction SilentlyContinue | "
        "Where-Object { $_.OwningProcess -gt 4 } | Select-Object -First 1 -ExpandProperty OwningProcess"
    )
    ok, pid_out = _run_ps(ps, timeout=6)
    if not ok or not pid_out.strip().isdigit():
        return {"ok": False, "error": f"No user process is listening on TCP port {p}."}

    pid = int(pid_out.strip())
    ok_name, name_out = _run_ps(
        f"(Get-Process -Id {pid} -ErrorAction SilentlyContinue).ProcessName",
        timeout=5,
    )
    proc_name = (name_out if ok_name and name_out else f"PID {pid}").strip()

    if confirm_cb is None or not confirm_cb(
        "HeyNova — Stop Process on Port",
        f"Stop {proc_name} (PID {pid}) listening on port {p}?",
    ):
        return {"ok": False, "cancelled": True, "error": "Cancelled by user."}

    try:
        res = subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            return {"ok": False, "error": (res.stderr or res.stdout).strip()}
        return {"ok": True, "port": p, "pid": pid, "process": proc_name}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 4. Daily Personal Briefing
# ---------------------------------------------------------------------------


def build_daily_briefing(
    store,
    city: str = "",
    save_to_desktop: bool = False,
) -> dict[str, object]:
    """Compile open tasks, pending reminders, habit streaks, live weather, and top headlines."""
    now = dt.datetime.now()
    hour = now.hour
    greeting = "Good morning" if hour < 12 else ("Good afternoon" if hour < 17 else "Good evening")

    tasks = store.list_tasks(include_done=False)
    reminders = store.list_pending_reminders()
    habits = store.list_habits()

    wx_ok, wx_text = skills.fetch_weather(city)
    news_res = super_tools.get_news_headlines("")
    headlines = list(news_res.get("headlines") or [])[:3] if news_res.get("ok") else []

    due_today = [
        r for r in reminders
        if dt.datetime.fromtimestamp(r.due_ts).date() <= now.date()
    ]

    spoken_bits = [f"{greeting}! Today is {now.strftime('%A, %B %d')}."]
    if wx_ok:
        spoken_bits.append(wx_text)
    if tasks:
        top_tasks = ", ".join(t.title for t in tasks[:3])
        spoken_bits.append(f"You have {len(tasks)} open task{'s' if len(tasks) != 1 else ''}, starting with {top_tasks}.")
    else:
        spoken_bits.append("You have zero pending tasks.")
    if due_today:
        spoken_bits.append(f"{len(due_today)} reminder{'s are' if len(due_today) != 1 else ' is'} due today.")
    if headlines:
        spoken_bits.append(f"Top headline: {headlines[0]}.")

    saved_path = ""
    if save_to_desktop:
        dest = _unique_output_path("desktop", f"HeyNova_Briefing_{now.strftime('%Y-%m-%d')}", ".md")
        md_lines = [
            f"# {greeting} — {now.strftime('%A, %B %d, %Y')}",
            "",
            "## Weather",
            wx_text if wx_ok else "Unavailable right now.",
            "",
            f"## Open Tasks ({len(tasks)})",
            *(f"- [ ] {t.title}" for t in tasks[:15]),
            "",
            f"## Pending Reminders ({len(reminders)})",
            *(f"- {r.text} ({dt.datetime.fromtimestamp(r.due_ts).strftime('%b %d %I:%M %p')})" for r in reminders[:10]),
            "",
            f"## Habits ({len(habits)})",
            *(f"- {h['name']}: {h['streak']} day streak" for h in habits[:10]),
            "",
            "## Top Headlines",
            *(f"- {h}" for h in headlines),
        ]
        dest.write_text("\n".join(md_lines), encoding="utf-8")
        saved_path = str(dest)

    return {
        "ok": True,
        "date": now.strftime("%Y-%m-%d"),
        "open_tasks_count": len(tasks),
        "top_tasks": [t.title for t in tasks[:5]],
        "due_today_count": len(due_today),
        "habits_count": len(habits),
        "weather": wx_text if wx_ok else "",
        "headlines": headlines,
        "saved_path": saved_path,
        "summary": " ".join(spoken_bits),
    }
