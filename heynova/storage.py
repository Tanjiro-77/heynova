"""Local SQLite storage for tasks, notes, reminders, memories, and history."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from heynova.config import get_data_dir


@dataclass
class TaskItem:
    id: int
    title: str
    done: bool
    created_at: float


@dataclass
class NoteItem:
    id: int
    content: str
    created_at: float


@dataclass
class ReminderItem:
    id: int
    text: str
    due_ts: float
    fired: bool


@dataclass
class MemoryItem:
    id: int
    fact: str
    created_at: float


class LocalStore:
    """Thread-safe SQLite wrapper for HeyNova user data."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (get_data_dir() / "heynova.db")
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    due_ts REAL NOT NULL,
                    fired INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fact TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mode TEXT NOT NULL,
                    user_text TEXT NOT NULL,
                    reply_text TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS habits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    streak INTEGER NOT NULL DEFAULT 0,
                    last_done_date TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS routines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    steps_text TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS snippets (
                    trigger TEXT PRIMARY KEY,
                    expansion TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dictionary_words (
                    wrong_lower TEXT PRIMARY KEY,
                    correct_word TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS clipboard_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_sites (
                    name TEXT PRIMARY KEY,
                    url TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_apps (
                    name TEXT PRIMARY KEY,
                    target TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS automations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    trigger_type TEXT NOT NULL,
                    trigger_value TEXT NOT NULL,
                    action_command TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_fired_ts REAL NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                """
            )
            cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(clipboard_history)").fetchall()}
            if "pinned" not in cols:
                conn.execute("ALTER TABLE clipboard_history ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")

    # --- Tasks ---
    def add_task(self, title: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO tasks (title, done, created_at) VALUES (?, 0, ?)",
                (title.strip(), time.time()),
            )
            return int(cur.lastrowid)

    def list_tasks(self, include_done: bool = False) -> list[TaskItem]:
        query = "SELECT id, title, done, created_at FROM tasks"
        if not include_done:
            query += " WHERE done = 0"
        query += " ORDER BY id DESC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [TaskItem(r["id"], r["title"], bool(r["done"]), r["created_at"]) for r in rows]

    def complete_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    def toggle_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE tasks SET done = CASE WHEN done = 0 THEN 1 ELSE 0 END WHERE id = ?",
                (task_id,),
            )
            return cur.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    # --- Notes ---
    def add_note(self, content: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO notes (content, created_at) VALUES (?, ?)",
                (content.strip(), time.time()),
            )
            return int(cur.lastrowid)

    def list_notes(self, query_text: str = "") -> list[NoteItem]:
        with self._connect() as conn:
            if query_text.strip():
                rows = conn.execute(
                    "SELECT id, content, created_at FROM notes WHERE content LIKE ? ORDER BY id DESC",
                    (f"%{query_text.strip()}%",),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, content, created_at FROM notes ORDER BY id DESC LIMIT 20"
                ).fetchall()
        return [NoteItem(r["id"], r["content"], r["created_at"]) for r in rows]

    def delete_note(self, note_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            return cur.rowcount > 0

    # --- Reminders ---
    def add_reminder(self, text: str, due_ts: float) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO reminders (text, due_ts, fired, created_at) VALUES (?, ?, 0, ?)",
                (text.strip(), due_ts, time.time()),
            )
            return int(cur.lastrowid)

    def pop_due_reminders(self, now_ts: float | None = None) -> list[ReminderItem]:
        now = now_ts or time.time()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, text, due_ts, fired FROM reminders WHERE fired = 0 AND due_ts <= ?",
                (now,),
            ).fetchall()
            if rows:
                ids = [(r["id"],) for r in rows]
                conn.executemany("UPDATE reminders SET fired = 1 WHERE id = ?", ids)
        return [ReminderItem(r["id"], r["text"], r["due_ts"], True) for r in rows]

    def list_pending_reminders(self) -> list[ReminderItem]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, text, due_ts, fired FROM reminders WHERE fired = 0 ORDER BY due_ts ASC"
            ).fetchall()
        return [ReminderItem(r["id"], r["text"], r["due_ts"], bool(r["fired"])) for r in rows]

    # --- Memories ---
    def add_memory(self, fact: str) -> int:
        clean = fact.strip()
        if not clean:
            return 0
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM memories WHERE LOWER(fact) = ?", (clean.lower(),)
            ).fetchone()
            if existing:
                return int(existing["id"])
            cur = conn.execute(
                "INSERT INTO memories (fact, created_at) VALUES (?, ?)",
                (clean, time.time()),
            )
            return int(cur.lastrowid)

    def list_memories(self, limit: int = 50) -> list[MemoryItem]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, fact, created_at FROM memories ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [MemoryItem(r["id"], r["fact"], r["created_at"]) for r in rows]

    def forget_memory(self, keyword: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM memories WHERE LOWER(fact) LIKE ?",
                (f"%{keyword.strip().lower()}%",),
            )
            return cur.rowcount

    def delete_memory_by_id(self, memory_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            return cur.rowcount > 0

    # --- History ---
    def log_turn(self, mode: str, user_text: str, reply_text: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO history (mode, user_text, reply_text, created_at) VALUES (?, ?, ?, ?)",
                (mode, user_text, reply_text, time.time()),
            )

    def recent_history(self, limit: int = 20) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, mode, user_text, reply_text, created_at FROM history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def search_history(self, query: str, limit: int = 20) -> list[dict[str, object]]:
        """Keyword-ranked search across ALL saved conversations (never limited to a single exact substring)."""
        import datetime as _dt
        import re as _re

        stop = {
            "what", "when", "where", "who", "why", "how", "did", "does", "you", "that",
            "this", "about", "with", "from", "have", "just", "were", "tell", "remember",
            "said", "talk", "talked", "talking", "nova", "heynova", "earlier", "before",
            "last", "our", "the", "and", "for", "are", "was", "mean", "all",
        }
        tokens = [
            w for w in _re.findall(r"[^\W_]+", query.lower()) if len(w) >= 2 and w not in stop
        ]
        if not tokens:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, mode, user_text, reply_text, created_at FROM history ORDER BY id DESC LIMIT 2000"
            ).fetchall()

        scored: list[tuple[int, int, dict[str, object]]] = []
        for r in rows:
            d = dict(r)
            hay = f"{d.get('user_text', '')} {d.get('reply_text', '')}".lower()
            score = sum(1 for tok in tokens if tok in hay)
            if score > 0:
                ts = float(d.get("created_at") or 0.0)
                if ts:
                    d["when"] = _dt.datetime.fromtimestamp(ts).strftime("%b %d %I:%M %p")
                scored.append((score, int(d["id"]), d))

        if tokens:
            scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[:limit]]

    # --- Habits ---
    def add_habit(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO habits (name, streak, last_done_date, created_at) VALUES (?, 0, '', ?)",
                (name.strip(), time.time()),
            )

    def check_in_habit(self, name: str, today_iso: str) -> tuple[bool, int]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, streak, last_done_date FROM habits WHERE LOWER(name) LIKE ?",
                (f"%{name.strip().lower()}%",),
            ).fetchone()
            if not row:
                return False, 0
            streak = int(row["streak"])
            if row["last_done_date"] != today_iso:
                streak += 1
                conn.execute(
                    "UPDATE habits SET streak = ?, last_done_date = ? WHERE id = ?",
                    (streak, today_iso, row["id"]),
                )
            return True, streak

    def list_habits(self) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, streak, last_done_date FROM habits ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_habit(self, name: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM habits WHERE LOWER(name) = ?", (name.strip().lower(),))
            return cur.rowcount > 0

    # --- Routines ---
    def save_routine(self, name: str, steps_text: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO routines (name, steps_text, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET steps_text = excluded.steps_text",
                (name.strip().lower(), steps_text.strip(), time.time()),
            )

    def get_routine(self, name: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT steps_text FROM routines WHERE LOWER(name) = ?",
                (name.strip().lower(),),
            ).fetchone()
        return str(row["steps_text"]) if row else None

    def list_routines(self) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, name, steps_text FROM routines ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    # --- Snippets & Dictionary ---
    def save_snippet(self, trigger: str, expansion: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO snippets (trigger, expansion) VALUES (?, ?) "
                "ON CONFLICT(trigger) DO UPDATE SET expansion = excluded.expansion",
                (trigger.strip().lower(), expansion.strip()),
            )

    def get_snippets(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT trigger, expansion FROM snippets").fetchall()
        return {str(r["trigger"]): str(r["expansion"]) for r in rows}

    def add_dictionary_word(self, wrong_lower: str, correct_word: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO dictionary_words (wrong_lower, correct_word) VALUES (?, ?) "
                "ON CONFLICT(wrong_lower) DO UPDATE SET correct_word = excluded.correct_word",
                (wrong_lower.strip().lower(), correct_word.strip()),
            )

    def get_dictionary(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT wrong_lower, correct_word FROM dictionary_words").fetchall()
        return {str(r["wrong_lower"]): str(r["correct_word"]) for r in rows}

    # --- Clipboard History ---
    def save_clipboard_entry(self, text: str) -> None:
        clean = text.strip()
        if not clean:
            return
        with self._connect() as conn:
            last = conn.execute(
                "SELECT text FROM clipboard_history ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if last and str(last["text"]) == clean:
                return
            conn.execute(
                "INSERT INTO clipboard_history (text, created_at) VALUES (?, ?)",
                (clean[:8000], time.time()),
            )
            conn.execute(
                "DELETE FROM clipboard_history WHERE pinned = 0 AND id NOT IN "
                "(SELECT id FROM clipboard_history ORDER BY pinned DESC, id DESC LIMIT 30)"
            )

    def list_clipboard_history(self, limit: int = 20) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, text, pinned, created_at FROM clipboard_history "
                "ORDER BY pinned DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def toggle_clipboard_pin(self, entry_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT pinned FROM clipboard_history WHERE id = ?", (entry_id,)).fetchone()
            if row is None:
                return False
            new_val = 0 if int(row["pinned"]) else 1
            conn.execute("UPDATE clipboard_history SET pinned = ? WHERE id = ?", (new_val, entry_id))
            return bool(new_val)

    def clear_clipboard(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM clipboard_history")

    def clear_history(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM history")

    # --- Custom Sites & App Aliases ---
    def save_custom_site(self, name: str, url: str) -> None:
        clean_name = name.strip().lower()
        clean_url = url.strip()
        if not clean_name or not clean_url:
            return
        if "://" not in clean_url:
            clean_url = f"https://{clean_url}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO custom_sites (name, url) VALUES (?, ?) "
                "ON CONFLICT(name) DO UPDATE SET url = excluded.url",
                (clean_name, clean_url),
            )

    def delete_custom_site(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM custom_sites WHERE LOWER(name) = ?", (name.strip().lower(),))

    def get_custom_sites(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name, url FROM custom_sites ORDER BY name").fetchall()
        return {str(r["name"]): str(r["url"]) for r in rows}

    def save_custom_app(self, name: str, target: str) -> None:
        clean_name = name.strip().lower()
        clean_target = target.strip()
        if not clean_name or not clean_target:
            return
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO custom_apps (name, target) VALUES (?, ?) "
                "ON CONFLICT(name) DO UPDATE SET target = excluded.target",
                (clean_name, clean_target),
            )

    def delete_custom_app(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM custom_apps WHERE LOWER(name) = ?", (name.strip().lower(),))

    def get_custom_apps(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name, target FROM custom_apps ORDER BY name").fetchall()
        return {str(r["name"]): str(r["target"]) for r in rows}

    # --- Event-Driven Automations ---
    def add_automation(self, name: str, trigger_type: str, trigger_value: str, action_command: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO automations (name, trigger_type, trigger_value, action_command, enabled, last_fired_ts, created_at) "
                "VALUES (?, ?, ?, ?, 1, 0, ?)",
                (
                    name.strip() or "Automation",
                    trigger_type.strip().lower(),
                    trigger_value.strip(),
                    action_command.strip(),
                    time.time(),
                ),
            )
            return int(cur.lastrowid)

    def list_automations(self, enabled_only: bool = False) -> list[dict[str, object]]:
        q = "SELECT id, name, trigger_type, trigger_value, action_command, enabled, last_fired_ts, created_at FROM automations"
        if enabled_only:
            q += " WHERE enabled = 1"
        q += " ORDER BY id DESC"
        with self._connect() as conn:
            rows = conn.execute(q).fetchall()
        return [dict(r) for r in rows]

    def toggle_automation(self, auto_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT enabled FROM automations WHERE id = ?", (auto_id,)).fetchone()
            if row is None:
                return False
            new_val = 0 if int(row["enabled"]) else 1
            conn.execute("UPDATE automations SET enabled = ? WHERE id = ?", (new_val, auto_id))
            return bool(new_val)

    def delete_automation(self, auto_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM automations WHERE id = ?", (auto_id,))
            return cur.rowcount > 0

    def mark_automation_fired(self, auto_id: int, ts: float | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE automations SET last_fired_ts = ? WHERE id = ?",
                (ts if ts is not None else time.time(), auto_id),
            )

    def export_all_json(self) -> dict[str, object]:
        return {
            "tasks": [dict(id=t.id, title=t.title, done=t.done) for t in self.list_tasks(include_done=True)],
            "notes": [dict(id=n.id, content=n.content) for n in self.list_notes()],
            "memories": [dict(id=m.id, fact=m.fact) for m in self.list_memories()],
            "habits": self.list_habits(),
            "routines": self.list_routines(),
            "snippets": self.get_snippets(),
            "dictionary": self.get_dictionary(),
            "custom_sites": self.get_custom_sites(),
            "custom_apps": self.get_custom_apps(),
            "automations": self.list_automations(),
            "history": self.recent_history(100),
        }
