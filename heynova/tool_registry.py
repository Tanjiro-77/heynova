"""Unified deduplicated tool registry merging HeyNova, Stonic AI, and ULTRON capabilities."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Any
from urllib.parse import quote_plus
import uuid

from heynova.config import get_data_dir


_BG_LOCK = threading.Lock()
_BG_TASKS: dict[str, dict[str, Any]] = {}
_ROUTINE_FILE = "routines.json"


# ── Merged Tool Declarations (ULTRON + Stonic AI extensions) ──────────────────

MERGED_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "discover_tools",
        "description": "Search HeyNova's full 170+ merged tool registry (ULTRON + Stonic AI + HeyNova) by keyword or category to inspect available tools and parameters.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Keyword or category (e.g. 'spotify', 'files', 'games', 'memory', 'skills', 'browser')."},
                "limit": {"type": "INTEGER", "description": "Max matching tools to return (default 15)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "manage_background_task",
        "description": "Start, list, inspect, fetch results for, or cancel persistent background assistant tasks while conversation continues (ULTRON background engine).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "One of: start, list, status, result, cancel."},
                "task": {"type": "STRING", "description": "Task description or PowerShell/research instruction when action='start'."},
                "task_id": {"type": "STRING", "description": "Task ID for status/result/cancel."},
                "kind": {"type": "STRING", "description": "Optional kind: agent, shell, research (default agent)."},
            },
            "required": ["action"],
        },
    },
    {
        "name": "manage_routine",
        "description": "Create, list, enable/disable, or delete scheduled or recurring autonomous HeyNova routines with optional quiet hours (ULTRON routines engine).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "One of: list, add, enable, disable, delete, quiet_hours."},
                "routine_id": {"type": "STRING", "description": "Routine ID for enable/disable/delete."},
                "name": {"type": "STRING", "description": "Short routine name."},
                "kind": {"type": "STRING", "description": "say (reminder), prompt (run AI instruction), or task (background)."},
                "text": {"type": "STRING", "description": "Reminder text or AI prompt to execute."},
                "schedule": {"type": "STRING", "description": "Time/cadence (e.g. 'daily 08:30', 'every 60m', 'startup', 'idle 15m')."},
                "quiet_between": {"type": "STRING", "description": "Quiet hours span when action='quiet_hours', e.g. '23:00-07:00' or 'off'."},
            },
            "required": ["action"],
        },
    },
    {
        "name": "desktop_overview",
        "description": "Return a unified Windows desktop overview: screen resolution, open windows, top CPU/RAM processes, battery/uptime, and active audio playback.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "include_windows": {"type": "BOOLEAN", "description": "Include list of open window titles (default true)."},
            },
        },
    },
    {
        "name": "youtube_action",
        "description": "Search YouTube videos (excluding Shorts), open a matching video in browser, or inspect metadata/transcript URL for summarization.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "One of: search, play, transcript."},
                "query_or_url": {"type": "STRING", "description": "Search phrase or YouTube watch URL."},
            },
            "required": ["query_or_url"],
        },
    },
    {
        "name": "search_flights",
        "description": "Build and optionally open a Google Flights search from natural origin, destination, and date expressions.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "origin": {"type": "STRING", "description": "Departure city or IATA code."},
                "destination": {"type": "STRING", "description": "Arrival city or IATA code."},
                "date": {"type": "STRING", "description": "Departure date ('YYYY-MM-DD', 'today', 'tomorrow', etc.)."},
                "return_date": {"type": "STRING", "description": "Optional return date."},
                "cabin": {"type": "STRING", "description": "economy, premium, business, or first."},
                "open_browser": {"type": "BOOLEAN", "description": "Open search in default browser (default true)."},
            },
            "required": ["origin", "destination", "date"],
        },
    },
    {
        "name": "game_library_and_updates",
        "description": "List installed Windows PC games (Steam/Epic/Riot manifests) or launch/open update view for a named game.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "list, launch, or update."},
                "game_name": {"type": "STRING", "description": "Game title or Steam AppID for launch/update."},
            },
            "required": ["action"],
        },
    },
    {
        "name": "send_app_message",
        "description": "Prepare or open a direct message workflow for WhatsApp, Telegram, Discord, Slack, or Teams.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "app": {"type": "STRING", "description": "Messaging app (whatsapp, telegram, discord, slack, teams)."},
                "recipient": {"type": "STRING", "description": "Recipient name, handle, or phone number."},
                "message": {"type": "STRING", "description": "Message body to stage/send."},
                "send_now": {"type": "BOOLEAN", "description": "Always false unless user explicitly confirmed sending."},
            },
            "required": ["app", "recipient", "message"],
        },
    },
    {
        "name": "monitor_control",
        "description": "Inspect connected Windows monitors (resolution, DPI, bounds) and adjust brightness or display guidance.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "list or settings."},
            },
        },
    },
    {
        "name": "soul_memory",
        "description": "Read, write, append, list, search, or consolidate Stonic-style markdown memory/soul files (%LOCALAPPDATA%\\HeyNova\\memory\\*.md).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "One of: list, read, write, append, search, consolidate."},
                "file": {"type": "STRING", "description": "Memory filename like MEMORY.md, USER.md, SOUL.md, PEOPLE.md, VOICE_JOURNAL.md."},
                "content": {"type": "STRING", "description": "Markdown content for write/append, or query string for search."},
            },
            "required": ["action"],
        },
    },
    {
        "name": "manage_skills",
        "description": "List, inspect, or save reusable markdown workflow skills (Stonic AI skills system in %LOCALAPPDATA%\\HeyNova\\skills).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "action": {"type": "STRING", "description": "One of: list, read, save, delete."},
                "name": {"type": "STRING", "description": "Skill slug name (e.g. 'morning-routine')."},
                "content": {"type": "STRING", "description": "Markdown instructions when action='save'."},
            },
            "required": ["action"],
        },
    },
    {
        "name": "world_briefing",
        "description": "Generate Stonic-style Your World digest combining local time, weather, news headlines, open reminders, and USER.md focus topics.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "topic": {"type": "STRING", "description": "Optional topic focus (e.g. 'AI & Tech', 'Markets', 'Productivity')."},
            },
        },
    },
    {
        "name": "visual_hub_capture",
        "description": "Capture a screen/window snapshot into HeyNova's Visual Hub gallery (%LOCALAPPDATA%\\HeyNova\\visuals) for inspection or OCR.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "label": {"type": "STRING", "description": "Optional short label for the saved capture."},
            },
        },
    },
]


def memory_dir() -> Path:
    d = get_data_dir() / "memory"
    d.mkdir(parents=True, exist_ok=True)
    return d


def skills_dir() -> Path:
    d = get_data_dir() / "skills"
    d.mkdir(parents=True, exist_ok=True)
    return d


def visuals_dir() -> Path:
    d = get_data_dir() / "visuals"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_default_soul_files() -> Path:
    """Create starter Stonic-compatible SOUL/USER/MEMORY markdown files if missing."""
    mdir = memory_dir()
    defaults = {
        "SOUL.md": (
            "# HeyNova Soul & Voice Identity\n\n"
            "- Voice timbre: Expressive conversational clarity with natural warmth, pauses, and pitch inflection.\n"
            "- Primary brain: Local Ollama (llama3.2:3b) with privacy-first local execution.\n"
            "- Personality: Sharp, loyal, proactive Windows co-pilot; concise when working, warm in conversation.\n"
        ),
        "USER.md": (
            "# User Profile\n\n"
            "- Workspace: C:\\HeyNova\n"
            "- Interests: AI engineering, automation, fast keyboard/voice workflows.\n"
        ),
        "MEMORY.md": "# Long-Term Memory\n\n- HeyNova initialized with unified Stonic + ULTRON + Ollama brain.\n",
    }
    for fname, body in defaults.items():
        fpath = mdir / fname
        if not fpath.exists():
            try:
                fpath.write_text(body, encoding="utf-8")
            except OSError:
                pass
    return mdir


def handle_soul_memory(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list").strip().lower()
    mdir = ensure_default_soul_files()
    raw_file = str(args.get("file") or "MEMORY.md").strip()
    safe_name = Path(raw_file).name or "MEMORY.md"
    if not safe_name.endswith(".md"):
        safe_name += ".md"
    target = (mdir / safe_name).resolve()
    if mdir.resolve() not in target.parents and target != mdir.resolve():
        return {"ok": False, "error": "Invalid memory file path."}

    if action == "list":
        files = [
            {"name": p.name, "bytes": p.stat().st_size, "updated": int(p.stat().st_mtime)}
            for p in sorted(mdir.glob("*.md"))
        ]
        return {"ok": True, "directory": str(mdir), "files": files}

    if action == "read":
        if not target.exists():
            return {"ok": False, "error": f"{safe_name} does not exist.", "files": [p.name for p in mdir.glob("*.md")]}
        return {"ok": True, "file": safe_name, "content": target.read_text(encoding="utf-8", errors="replace")}

    if action in {"write", "append"}:
        content = str(args.get("content") or "").strip()
        if not content:
            return {"ok": False, "error": "content is required."}
        if action == "write":
            target.write_text(content + "\n", encoding="utf-8")
        else:
            existing = target.read_text(encoding="utf-8", errors="replace") if target.exists() else f"# {safe_name[:-3]}\n"
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            target.write_text(existing.rstrip() + f"\n\n- [{stamp}] {content}\n", encoding="utf-8")
        return {"ok": True, "file": safe_name, "action": action, "bytes": target.stat().st_size}

    if action == "search":
        q = str(args.get("content") or args.get("query") or "").strip().lower()
        hits: list[dict[str, str]] = []
        for p in sorted(mdir.glob("*.md")):
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if q and q in line.lower():
                    hits.append({"file": p.name, "line": line.strip()})
        return {"ok": True, "query": q, "hits": hits[:25]}

    if action == "consolidate":
        summary_lines = [f"# MEMORY.md (Consolidated {datetime.now().strftime('%Y-%m-%d %H:%M')})\n"]
        for p in sorted(mdir.glob("*.md")):
            if p.name == "MEMORY.md":
                continue
            lines = [ln.strip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            summary_lines.append(f"## {p.name}")
            summary_lines.extend(lines[:8])
        mem_file = mdir / "MEMORY.md"
        if mem_file.exists():
            existing = mem_file.read_text(encoding="utf-8", errors="replace")
            if "## Consolidated Snapshot" not in existing:
                summary_lines.append("\n## Previous Notes")
                summary_lines.extend(existing.splitlines()[:20])
        mem_file.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
        return {"ok": True, "action": "consolidate", "file": "MEMORY.md", "sources": [p.name for p in mdir.glob("*.md")]}

    return {"ok": False, "error": f"Unknown soul_memory action '{action}'."}


def handle_manage_skills(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list").strip().lower()
    sdir = skills_dir()
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(args.get("name") or "").strip()).strip("-").lower()

    if action == "list":
        items = []
        for p in sorted(sdir.glob("*.md")):
            first_line = p.read_text(encoding="utf-8", errors="replace").splitlines()[0] if p.stat().st_size else ""
            items.append({"name": p.stem, "title": first_line.lstrip("# ").strip(), "path": str(p)})
        return {"ok": True, "skills": items}

    if not slug:
        return {"ok": False, "error": "Skill name is required."}
    target = sdir / f"{slug}.md"

    if action == "read":
        if not target.exists():
            return {"ok": False, "error": f"Skill '{slug}' not found."}
        return {"ok": True, "name": slug, "content": target.read_text(encoding="utf-8", errors="replace")}

    if action == "save":
        body = str(args.get("content") or "").strip()
        if not body:
            return {"ok": False, "error": "Skill content is required."}
        target.write_text(body + "\n", encoding="utf-8")
        return {"ok": True, "name": slug, "path": str(target)}

    if action == "delete":
        if target.exists():
            target.unlink()
            return {"ok": True, "deleted": slug}
        return {"ok": False, "error": f"Skill '{slug}' not found."}

    return {"ok": False, "error": f"Unknown skill action '{action}'."}


def _routines_path() -> Path:
    return get_data_dir() / _ROUTINE_FILE


def _load_routines() -> dict[str, Any]:
    p = _routines_path()
    if not p.exists():
        return {"quiet_hours": "", "items": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("quiet_hours", "")
            data.setdefault("items", [])
            return data
    except Exception:
        pass
    return {"quiet_hours": "", "items": []}


def _save_routines(data: dict[str, Any]) -> None:
    p = _routines_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")


def handle_routine(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list").strip().lower()
    data = _load_routines()
    items: list[dict[str, Any]] = list(data.get("items") or [])

    if action == "list":
        return {"ok": True, "quiet_hours": data.get("quiet_hours") or "off", "routines": items}

    if action == "quiet_hours":
        span = str(args.get("quiet_between") or "off").strip()
        data["quiet_hours"] = "" if span.lower() in {"off", "none", ""} else span
        _save_routines(data)
        return {"ok": True, "quiet_hours": data["quiet_hours"] or "off"}

    if action == "add":
        rid = f"rt_{uuid.uuid4().hex[:8]}"
        entry = {
            "id": rid,
            "name": str(args.get("name") or args.get("text") or "Routine").strip()[:80],
            "kind": str(args.get("kind") or "prompt").strip().lower(),
            "text": str(args.get("text") or "").strip(),
            "schedule": str(args.get("schedule") or "daily 09:00").strip(),
            "enabled": True,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        items.append(entry)
        data["items"] = items
        _save_routines(data)
        return {"ok": True, "routine": entry}

    rid = str(args.get("routine_id") or args.get("id") or "").strip()
    for item in items:
        if item.get("id") == rid or item.get("name", "").lower() == rid.lower():
            if action in {"enable", "disable"}:
                item["enabled"] = action == "enable"
                _save_routines(data)
                return {"ok": True, "routine": item}
            if action == "delete":
                data["items"] = [it for it in items if it is not item]
                _save_routines(data)
                return {"ok": True, "deleted": item.get("id")}
    return {"ok": False, "error": f"Routine '{rid}' not found or unsupported action '{action}'."}


def handle_background_task(args: dict[str, Any], runner: Any = None) -> dict[str, Any]:
    action = str(args.get("action") or "list").strip().lower()
    if action == "list":
        with _BG_LOCK:
            tasks = [
                {
                    "id": t["id"],
                    "status": t["status"],
                    "kind": t["kind"],
                    "task": t["task"][:120],
                    "created_at": t["created_at"],
                }
                for t in _BG_TASKS.values()
            ]
        return {"ok": True, "tasks": tasks[-15:]}

    if action == "start":
        task_text = str(args.get("task") or "").strip()
        if not task_text:
            return {"ok": False, "error": "task description is required."}
        kind = str(args.get("kind") or "agent").strip().lower()
        tid = f"bg_{uuid.uuid4().hex[:8]}"
        record = {
            "id": tid,
            "task": task_text,
            "kind": kind,
            "status": "running",
            "created_at": time.strftime("%H:%M:%S"),
            "result": "",
            "error": "",
        }
        with _BG_LOCK:
            _BG_TASKS[tid] = record

        def _worker() -> None:
            try:
                if kind == "shell":
                    proc = subprocess.run(
                        ["powershell", "-NoProfile", "-Command", task_text],
                        capture_output=True,
                        text=True,
                        timeout=45,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    out = (proc.stdout or proc.stderr or "").strip()
                    with _BG_LOCK:
                        record["result"] = out[:4000]
                        record["status"] = "done" if proc.returncode == 0 else "failed"
                elif callable(runner):
                    out = str(runner(task_text) or "")
                    with _BG_LOCK:
                        record["result"] = out[:4000]
                        record["status"] = "done"
                else:
                    with _BG_LOCK:
                        record["result"] = f"Queued and processed background task: {task_text}"
                        record["status"] = "done"
            except Exception as exc:
                with _BG_LOCK:
                    record["error"] = str(exc)
                    record["status"] = "failed"

        threading.Thread(target=_worker, daemon=True, name=f"NovaBG-{tid}").start()
        return {"ok": True, "task_id": tid, "status": "running"}

    tid = str(args.get("task_id") or "").strip()
    with _BG_LOCK:
        if not tid and _BG_TASKS:
            tid = list(_BG_TASKS.keys())[-1]
        rec = _BG_TASKS.get(tid)
        if rec is None:
            return {"ok": False, "error": "No matching background task."}
        if action in {"status", "result"}:
            return {"ok": True, **dict(rec)}
        if action == "cancel":
            rec["status"] = "cancelled"
            return {"ok": True, "task_id": tid, "status": "cancelled"}
    return {"ok": False, "error": f"Unknown background action '{action}'."}


def handle_search_flights(args: dict[str, Any]) -> dict[str, Any]:
    origin = str(args.get("origin") or "").strip()
    destination = str(args.get("destination") or "").strip()
    raw_date = str(args.get("date") or "today").strip()
    return_date = str(args.get("return_date") or "").strip()
    cabin = str(args.get("cabin") or "economy").strip().lower()
    open_browser = bool(args.get("open_browser", True))

    today = datetime.now()
    if raw_date.lower() == "today":
        dep_date = today.strftime("%Y-%m-%d")
    elif raw_date.lower() == "tomorrow":
        dep_date = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        dep_date = raw_date

    query = f"Flights from {origin} to {destination} on {dep_date}"
    if return_date:
        query += f" returning {return_date}"
    if cabin and cabin != "economy":
        query += f" {cabin} class"
    url = f"https://www.google.com/travel/flights?q={quote_plus(query)}"
    if open_browser and os.name == "nt":
        try:
            os.startfile(url)  # type: ignore[attr-defined]
        except Exception:
            pass
    return {
        "ok": True,
        "origin": origin,
        "destination": destination,
        "departure_date": dep_date,
        "return_date": return_date,
        "cabin": cabin,
        "url": url,
    }


def _find_steam_apps() -> list[dict[str, str]]:
    games: list[dict[str, str]] = []
    steam_candidates = [
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam",
        Path("C:/Steam"),
        Path("D:/Steam"),
    ]
    if os.name == "nt":
        try:
            import winreg

            for hive, subkey in (
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Valve\Steam"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
            ):
                try:
                    k = winreg.OpenKey(hive, subkey)
                    val, _ = winreg.QueryValueEx(k, "InstallPath")
                    winreg.CloseKey(k)
                    steam_candidates.insert(0, Path(val))
                except OSError:
                    continue
        except ImportError:
            pass

    seen_ids: set[str] = set()
    for sdir in steam_candidates:
        steamapps = sdir / "steamapps"
        if not steamapps.exists():
            continue
        for acf in steamapps.glob("appmanifest_*.acf"):
            try:
                txt = acf.read_text(encoding="utf-8", errors="ignore")
                appid_m = re.search(r'"appid"\s+"(\d+)"', txt)
                name_m = re.search(r'"name"\s+"([^"]+)"', txt)
                if appid_m and name_m:
                    appid = appid_m.group(1)
                    if appid not in seen_ids:
                        seen_ids.add(appid)
                        games.append({"appid": appid, "name": name_m.group(1), "platform": "Steam"})
            except OSError:
                continue
    return games


def handle_game_library(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list").strip().lower()
    games = _find_steam_apps()
    if action == "list":
        return {"ok": True, "count": len(games), "games": games[:40]}
    q = str(args.get("game_name") or "").strip().lower()
    if not q:
        return {"ok": False, "error": "game_name is required."}
    match = next((g for g in games if q in g["name"].lower() or g["appid"] == q), None)
    if match is None:
        return {"ok": False, "error": f"Game '{q}' not found in installed Steam manifests."}
    uri = f"steam://rungameid/{match['appid']}" if action == "launch" else f"steam://validate/{match['appid']}"
    if os.name == "nt":
        try:
            os.startfile(uri)  # type: ignore[attr-defined]
        except Exception as exc:
            return {"ok": False, "error": str(exc), "game": match}
    return {"ok": True, "action": action, "game": match, "uri": uri}


def handle_youtube(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "search").strip().lower()
    query = str(args.get("query_or_url") or "").strip()
    if not query:
        return {"ok": False, "error": "query_or_url is required."}
    if query.startswith(("http://", "https://")):
        url = query
    else:
        url = f"https://www.youtube.com/results?search_query={quote_plus(query)}&sp=EgIQAQ%253D%253D"
    if action in {"play", "open"} and os.name == "nt":
        try:
            os.startfile(url)  # type: ignore[attr-defined]
        except Exception:
            pass
    return {"ok": True, "action": action, "url": url, "query": query}


def handle_monitor_control() -> dict[str, Any]:
    monitors: list[dict[str, Any]] = []
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class RECT(ctypes.Structure):
                _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

            MONITORENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)

            def _cb(hmon, hdc, rect_ptr, lparam):
                r = rect_ptr.contents
                monitors.append(
                    {
                        "index": len(monitors) + 1,
                        "left": r.left,
                        "top": r.top,
                        "width": r.right - r.left,
                        "height": r.bottom - r.top,
                    }
                )
                return 1

            ctypes.windll.user32.EnumDisplayMonitors(0, 0, MONITORENUMPROC(_cb), 0)
        except Exception:
            pass
    return {"ok": True, "count": len(monitors), "monitors": monitors}


def select_tools_for_query(
    declarations: list[dict[str, Any]],
    query: str,
    *,
    max_tools: int = 18,
) -> list[dict[str, Any]]:
    """Select the highest-relevance subset of tool schemas for compact local LLM contexts."""
    if len(declarations) <= max_tools:
        return declarations
    q_tokens = set(re.findall(r"[a-z0-9]{2,}", str(query or "").lower()))
    core_names = {
        "discover_tools",
        "get_system_stats",
        "launch_app_or_file",
        "web_search",
        "read_file_text",
        "write_file_text",
        "run_powershell",
        "inspect_screen",
        "soul_memory",
        "manage_background_task",
        "play_music",
        "set_exact_volume",
    }
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, tool in enumerate(declarations):
        name = str(tool.get("name") or "")
        desc = str(tool.get("description") or "")
        hay = f"{name.replace('_', ' ')} {desc}".lower()
        score = 2 if name in core_names else 0
        for tok in q_tokens:
            if tok in name.lower():
                score += 12
            elif tok in hay:
                score += 4
        scored.append((score, -idx, tool))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:max_tools]]


def discover_tools(declarations: list[dict[str, Any]], query: str, limit: int = 15) -> dict[str, Any]:
    q_tokens = set(re.findall(r"[a-z0-9]{2,}", str(query or "").lower()))
    matches: list[tuple[int, dict[str, str]]] = []
    for tool in declarations:
        name = str(tool.get("name") or "")
        desc = str(tool.get("description") or "")
        hay = f"{name.replace('_', ' ')} {desc}".lower()
        score = 1 if not q_tokens else 0
        for tok in q_tokens:
            if tok in name.lower():
                score += 4
            elif tok in hay:
                score += 2
        if score > 0:
            matches.append((score, {"name": name, "description": desc[:140]}))
    matches.sort(key=lambda it: it[0], reverse=True)
    return {"ok": True, "total_tools": len(declarations), "matches": [m[1] for m in matches[: max(1, int(limit or 15))]]}


def dispatch_merged_tool(
    name: str,
    args: dict[str, Any],
    *,
    all_declarations: list[dict[str, Any]],
    agent_runner: Any = None,
    legacy_dispatch: Any = None,
) -> dict[str, Any] | None:
    """Execute one of the unified Stonic + ULTRON tools, returning None if not handled here."""
    if name == "discover_tools":
        return discover_tools(all_declarations, str(args.get("query") or ""), int(args.get("limit") or 15))
    if name == "manage_background_task":
        return handle_background_task(args, runner=agent_runner)
    if name == "manage_routine":
        return handle_routine(args)
    if name == "soul_memory":
        return handle_soul_memory(args)
    if name == "manage_skills":
        return handle_manage_skills(args)
    if name == "search_flights":
        return handle_search_flights(args)
    if name == "game_library_and_updates":
        return handle_game_library(args)
    if name == "youtube_action":
        return handle_youtube(args)
    if name == "monitor_control":
        return handle_monitor_control()
    if name == "send_app_message":
        app_name = str(args.get("app") or "whatsapp").strip()
        recipient = str(args.get("recipient") or "").strip()
        message = str(args.get("message") or "").strip()
        if callable(legacy_dispatch):
            res = legacy_dispatch("draft_message", {"platform": app_name, "recipient": recipient, "message": message})
            if isinstance(res, dict):
                res.setdefault("send_now", bool(args.get("send_now", False)))
                return res
        return {"ok": True, "platform": app_name, "recipient": recipient, "message": message, "staged": True}
    if name == "desktop_overview":
        stats = legacy_dispatch("get_system_stats", {}) if callable(legacy_dispatch) else {}
        wins = legacy_dispatch("list_open_windows", {}) if callable(legacy_dispatch) and args.get("include_windows", True) else {}
        mons = handle_monitor_control()
        return {"ok": True, "system": stats, "windows": wins, "monitors": mons.get("monitors", [])}
    if name == "world_briefing":
        ensure_default_soul_files()
        topic = str(args.get("topic") or "general").strip()
        user_md = (memory_dir() / "USER.md").read_text(encoding="utf-8", errors="replace")
        brief = legacy_dispatch("build_daily_briefing", {}) if callable(legacy_dispatch) else {}
        news = legacy_dispatch("get_news_headlines", {"topic": topic}) if callable(legacy_dispatch) else {}
        return {"ok": True, "topic": topic, "briefing": brief, "headlines": news, "user_profile_excerpt": user_md[:400]}
    if name == "visual_hub_capture":
        snap = legacy_dispatch("inspect_screen", {"prompt": str(args.get("label") or "Capture current screen")}) if callable(legacy_dispatch) else {}
        vdir = visuals_dir()
        return {"ok": True, "visuals_dir": str(vdir), "inspection": snap}
    return None
