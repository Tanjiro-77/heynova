"""Event-driven Automations Engine: schedule, folder watchers, app launches, battery & URL checks."""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Callable

import httpx

from heynova import pc_tools
from heynova.storage import LocalStore
from heynova.win_target import capture_foreground_target


class AutomationEngine:
    """Evaluates user-configured 'If This, Then Nova' triggers cleanly on a lightweight poll tick."""

    def __init__(
        self,
        store: LocalStore,
        on_trigger: Callable[[str, str, str], None],
    ) -> None:
        self.store = store
        self.on_trigger = on_trigger
        self._folder_seen: dict[int, set[str]] = {}
        self._last_fg_title: str = ""
        self._last_url_status: dict[int, int] = {}

    def tick(self) -> None:
        rules = self.store.list_automations(enabled_only=True)
        if not rules:
            return
        now = time.time()
        now_dt = dt.datetime.now()

        fg_title = ""
        try:
            tgt = capture_foreground_target()
            fg_title = (tgt.title if tgt else "").lower()
        except Exception:
            fg_title = ""

        bat = pc_tools.get_battery_status()

        for r in rules:
            rid = int(r["id"])
            name = str(r["name"])
            t_type = str(r["trigger_type"]).lower()
            t_val = str(r["trigger_value"]).strip()
            cmd = str(r["action_command"]).strip()
            last_ts = float(r.get("last_fired_ts") or 0.0)
            if not cmd:
                continue

            fired = False
            detail = ""

            if t_type == "schedule":
                # Supports 'HH:MM' daily, 'weekdays HH:MM', or 'every Nm'
                low_v = t_val.lower()
                if low_v.startswith("every ") and low_v.endswith("m"):
                    try:
                        mins = max(1, int(low_v[6:-1].strip()))
                        if now - last_ts >= mins * 60:
                            fired = True
                            detail = f"Scheduled interval ({t_val})"
                    except ValueError:
                        pass
                else:
                    weekdays_only = "weekday" in low_v
                    hhmm = low_v.replace("weekdays", "").replace("daily", "").strip()
                    if (not weekdays_only or now_dt.weekday() < 5) and hhmm == now_dt.strftime("%H:%M"):
                        if now - last_ts >= 90:
                            fired = True
                            detail = f"Scheduled time ({hhmm})"

            elif t_type == "folder_watch":
                # Value format: 'downloads' or 'downloads|pdf,png'
                parts = [p.strip() for p in t_val.split("|", 1)]
                folder_raw = parts[0].lower()
                exts = {
                    ("." + e.strip().lstrip(".")).lower()
                    for e in (parts[1].split(",") if len(parts) > 1 and parts[1].strip() else [])
                    if e.strip()
                }
                if folder_raw == "downloads":
                    folder = Path.home() / "Downloads"
                elif folder_raw == "desktop":
                    folder = Path.home() / "Desktop"
                elif folder_raw == "documents":
                    folder = Path.home() / "Documents"
                else:
                    folder = Path(parts[0]).expanduser()

                if folder.is_dir():
                    cur_files = {
                        str(p)
                        for p in folder.iterdir()
                        if p.is_file() and (not exts or p.suffix.lower() in exts)
                    }
                    prev = self._folder_seen.get(rid)
                    if prev is None:
                        self._folder_seen[rid] = cur_files
                    else:
                        new_files = sorted(cur_files - prev)
                        self._folder_seen[rid] = cur_files
                        if new_files and now - last_ts >= 5:
                            fired = True
                            newest = Path(new_files[0]).name
                            cmd = cmd.replace("{file}", new_files[0]).replace("{filename}", newest)
                            detail = f"New file '{newest}' in {folder.name}"

            elif t_type == "app_launch":
                kw = t_val.lower()
                if kw and kw in fg_title and kw not in self._last_fg_title and (now - last_ts >= 30):
                    fired = True
                    detail = f"Opened '{t_val}'"

            elif t_type == "battery_low":
                try:
                    thresh = int(t_val.rstrip("%").strip() or "20")
                except ValueError:
                    thresh = 20
                if bat.get("ok") and bat.get("has_battery") and not bat.get("ac_plugged"):
                    if int(bat["percent"]) <= thresh and (now - last_ts >= 600):
                        fired = True
                        detail = f"Battery at {bat['percent']}%"

            elif t_type == "url_watch":
                if now - last_ts >= 300:
                    url = t_val if "://" in t_val else f"https://{t_val}"
                    try:
                        with httpx.Client(timeout=4.0, follow_redirects=True) as client:
                            resp = client.head(url)
                            code = resp.status_code
                    except Exception:
                        code = 0
                    prev_code = self._last_url_status.get(rid)
                    self._last_url_status[rid] = code
                    if prev_code is not None and code != prev_code:
                        fired = True
                        detail = f"{url} status changed ({prev_code} -> {code})"
                    else:
                        self.store.mark_automation_fired(rid, now)

            if fired:
                self.store.mark_automation_fired(rid, now)
                self.on_trigger(name, detail, cmd)

        self._last_fg_title = fg_title
