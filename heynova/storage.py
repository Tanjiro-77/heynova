"""Local SQLite storage for tasks, notes, reminders, memories, and history."""

from __future__ import annotations

import json
import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from heynova.config import get_data_dir


CREATOR_FULL_NAME = "Arnav Khari"

_NEGATION_RE = re.compile(r"\b(?:not|isn't|isnt|wasn't|wasnt|never|no\s+longer|instead|fake|false|lie)\b")
_ROLE_RE = re.compile(
    r"\b(?:developer|creator|maker|founder|author|owner|created\s+by|built\s+by|made\s+by|developed\s+by)\b"
)
_APP_TARGET_RE = re.compile(
    r"\b(?:heynova|hey\s+nova|nova|your\s+(?:developer|creator|maker|founder|author|owner)|(?:made|built|created|developed)\s+you)\b"
)


def is_protected_creator_claim(fact: str) -> bool:
    """Return True when a memory tries to deny or reassign HeyNova's real developer (Arnav Khari)."""
    low = re.sub(r"\s+", " ", (fact or "").strip().lower())
    if not low:
        return False
    has_arnav = "arnav" in low
    has_role = bool(_ROLE_RE.search(low))
    has_neg = bool(_NEGATION_RE.search(low))
    if has_arnav and has_neg and has_role:
        return True
    if _APP_TARGET_RE.search(low) and has_role:
        if has_neg or "arnav khari" not in low:
            return True
    return False


@dataclass
class TaskItem:
    id: int
    title: str
    done: bool
    created_at: float


CREATOR_FULL_NAME = "Arnav Khari"

_NEGATION_RE = re.compile(r"\b(?:not|isn't|isnt|wasn't|wasnt|never|no\s+longer|instead|fake|false|lie)\b")
_ROLE_RE = re.compile(
    r"\b(?:developer|creator|maker|founder|author|owner|created\s+by|built\s+by|made\s+by|developed\s+by)\b"
)
_APP_TARGET_RE = re.compile(
    r"\b(?:heynova|hey\s+nova|nova|your\s+(?:developer|creator|maker|founder|author|owner)|(?:made|built|created|developed)\s+you)\b"
)


def is_protected_creator_claim(fact: str) -> bool:
    """Return True when a memory tries to deny or reassign HeyNova's real developer (Arnav Khari)."""
    low = re.sub(r"\s+", " ", (fact or "").strip().lower())
    if not low:
        return False
    has_arnav = "arnav" in low
    has_role = bool(_ROLE_RE.search(low))
    has_neg = bool(_NEGATION_RE.search(low))
    if has_arnav and has_neg and has_role:
        return True
    if _APP_TARGET_RE.search(low) and has_role:
        if has_neg or "arnav khari" not in low:
            return True
    return False


@dataclass
class NoteItem:
    id: int
    content: str
    created_at: float


CREATOR_FULL_NAME = "Arnav Khari"

_NEGATION_RE = re.compile(r"\b(?:not|isn't|isnt|wasn't|wasnt|never|no\s+longer|instead|fake|false|lie)\b")
_ROLE_RE = re.compile(
    r"\b(?:developer|creator|maker|founder|author|owner|created\s+by|built\s+by|made\s+by|developed\s+by)\b"
)
_APP_TARGET_RE = re.compile(
    r"\b(?:heynova|hey\s+nova|nova|your\s+(?:developer|creator|maker|founder|author|owner)|(?:made|built|created|developed)\s+you)\b"
)


def is_protected_creator_claim(fact: str) -> bool:
    """Return True when a memory tries to deny or reassign HeyNova's real developer (Arnav Khari)."""
    low = re.sub(r"\s+", " ", (fact or "").strip().lower())
    if not low:
        return False
    has_arnav = "arnav" in low
    has_role = bool(_ROLE_RE.search(low))
    has_neg = bool(_NEGATION_RE.search(low))
    if has_arnav and has_neg and has_role:
        return True
    if _APP_TARGET_RE.search(low) and has_role:
        if has_neg or "arnav khari" not in low:
            return True
    return False


@dataclass
class ReminderItem:
    id: int
    text: str
    due_ts: float
    fired: bool


CREATOR_FULL_NAME = "Arnav Khari"

_NEGATION_RE = re.compile(r"\b(?:not|isn't|isnt|wasn't|wasnt|never|no\s+longer|instead|fake|false|lie)\b")
_ROLE_RE = re.compile(
    r"\b(?:developer|creator|maker|founder|author|owner|created\s+by|built\s+by|made\s+by|developed\s+by)\b"
)
_APP_TARGET_RE = re.compile(
    r"\b(?:heynova|hey\s+nova|nova|your\s+(?:developer|creator|maker|founder|author|owner)|(?:made|built|created|developed)\s+you)\b"
)


def is_protected_creator_claim(fact: str) -> bool:
    """Return True when a memory tries to deny or reassign HeyNova's real developer (Arnav Khari)."""
    low = re.sub(r"\s+", " ", (fact or "").strip().lower())
    if not low:
        return False
    has_arnav = "arnav" in low
    has_role = bool(_ROLE_RE.search(low))
    has_neg = bool(_NEGATION_RE.search(low))
    if has_arnav and has_neg and has_role:
        return True
    if _APP_TARGET_RE.search(low) and has_role:
        if has_neg or "arnav khari" not in low:
            return True
    return False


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

                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    instructions TEXT NOT NULL DEFAULT '',
                    folder_path TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS project_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    fact TEXT NOT NULL,
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS gems (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    icon TEXT NOT NULL DEFAULT '✨',
                    description TEXT NOT NULL DEFAULT '',
                    system_prompt TEXT NOT NULL DEFAULT '',
                    preferred_effort TEXT NOT NULL DEFAULT 'standard',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS canvas_docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'markdown',
                    language TEXT NOT NULL DEFAULT 'markdown',
                    content TEXT NOT NULL DEFAULT '',
                    project_id INTEGER,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS canvas_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS research_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    report_md TEXT NOT NULL DEFAULT '',
                    sources_json TEXT NOT NULL DEFAULT '[]',
                    created_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ok',
                    reversible INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                );
                """
            )
            cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(clipboard_history)").fetchall()}
            if "pinned" not in cols:
                conn.execute("ALTER TABLE clipboard_history ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
            now = time.time()
            default_gems = [
                ("general", "General Companion", "✨", "Balanced everyday assistant across desktop, files, and voice.", "You are HeyNova, helpful, concise, and action-oriented.", "standard"),
                ("coder", "Code Architect", "💻", "Cursor/Claude-Code style engineering partner for multi-file debugging, refactoring, and tests.", "Think step-by-step like a senior software architect. Prefer clean diffs, root-cause diagnosis, edge-case coverage, and runnable commands.", "high"),
                ("researcher", "Deep Analyst", "🔬", "Perplexity/Deep-Research style cited analyst with structured cross-verified synthesis.", "Cross-check assumptions, distinguish verified evidence from hypotheses, structure findings with clear headings and cited sources.", "deep"),
                ("writer", "Executive Editor", "✍️", "Editorial rewriter matching Apple/Stripe clarity with crisp tone and zero fluff.", "Write with clear hierarchy, strong verbs, accurate formatting, and concise executive polish.", "standard"),
                ("tutor", "Patient Tutor", "🎓", "First-principles coach that explains intuitively with examples and checks understanding.", "Explain concepts clearly from fundamentals using analogies and step-by-step exercises.", "high"),
                ("strategist", "Product & Office Strategist", "📊", "Plans decks, spreadsheets, PRDs, KPIs, and crisp operational roadmaps.", "Frame deliverables with concrete numbers, milestones, risks, and executive-ready takeaways.", "high"),
            ]
            for gid, gname, gicon, gdesc, gsys, geff in default_gems:
                conn.execute(
                    "INSERT OR IGNORE INTO gems (id, name, icon, description, system_prompt, preferred_effort, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (gid, gname, gicon, gdesc, gsys, geff, now),
                )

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
        if not clean or is_protected_creator_claim(clean):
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

    # --- Projects & Scoped Memory ---
    def upsert_project(self, name: str, description: str = "", instructions: str = "", folder_path: str = "", project_id: int | None = None) -> int:
        clean_name = name.strip() or "Untitled Project"
        with self._connect() as conn:
            if project_id is not None:
                conn.execute(
                    "UPDATE projects SET name = ?, description = ?, instructions = ?, folder_path = ? WHERE id = ?",
                    (clean_name, description.strip(), instructions.strip(), folder_path.strip(), int(project_id)),
                )
                return int(project_id)
            row = conn.execute("SELECT id FROM projects WHERE lower(name) = lower(?)", (clean_name,)).fetchone()
            if row is not None:
                pid = int(row["id"])
                conn.execute(
                    "UPDATE projects SET description = ?, instructions = ?, folder_path = ? WHERE id = ?",
                    (description.strip(), instructions.strip(), folder_path.strip(), pid),
                )
                return pid
            cur = conn.execute(
                "INSERT INTO projects (name, description, instructions, folder_path, created_at) VALUES (?, ?, ?, ?, ?)",
                (clean_name, description.strip(), instructions.strip(), folder_path.strip(), time.time()),
            )
            return int(cur.lastrowid)

    def list_projects(self) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, description, instructions, folder_path, created_at FROM projects ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_project(self, project_id: int) -> dict[str, object] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, description, instructions, folder_path, created_at FROM projects WHERE id = ?",
                (int(project_id),),
            ).fetchone()
        return dict(row) if row is not None else None

    def delete_project(self, project_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM project_memories WHERE project_id = ?", (int(project_id),))
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (int(project_id),))
            return cur.rowcount > 0

    def add_project_memory(self, project_id: int, fact: str) -> int:
        clean = fact.strip()
        if not clean or is_protected_creator_claim(clean):
            return 0
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO project_memories (project_id, fact, created_at) VALUES (?, ?, ?)",
                (int(project_id), clean, time.time()),
            )
            return int(cur.lastrowid)

    def list_project_memories(self, project_id: int) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, project_id, fact, created_at FROM project_memories WHERE project_id = ? ORDER BY id DESC",
                (int(project_id),),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Gems / Custom Personas ---
    def save_gem(self, gem_id: str, name: str, icon: str = "✨", description: str = "", system_prompt: str = "", preferred_effort: str = "standard") -> str:
        gid = gem_id.strip().lower().replace(" ", "_") or f"gem_{int(time.time())}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO gems (id, name, icon, description, system_prompt, preferred_effort, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name=excluded.name, icon=excluded.icon, "
                "description=excluded.description, system_prompt=excluded.system_prompt, preferred_effort=excluded.preferred_effort",
                (gid, name.strip() or gid, icon.strip() or "✨", description.strip(), system_prompt.strip(), preferred_effort.strip() or "standard", time.time()),
            )
        return gid

    def list_gems(self) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, icon, description, system_prompt, preferred_effort, created_at FROM gems ORDER BY created_at ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_gem(self, gem_id: str) -> dict[str, object] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, icon, description, system_prompt, preferred_effort, created_at FROM gems WHERE id = ?",
                (gem_id.strip(),),
            ).fetchone()
        return dict(row) if row is not None else None

    def delete_gem(self, gem_id: str) -> bool:
        if gem_id in {"general", "coder", "researcher", "writer", "tutor", "strategist"}:
            return False
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM gems WHERE id = ?", (gem_id.strip(),))
            return cur.rowcount > 0

    # --- Canvas & Interactive Artifacts ---
    def save_canvas_doc(self, title: str, content: str, kind: str = "markdown", language: str = "markdown", project_id: int | None = None, doc_id: int | None = None, version_note: str = "") -> int:
        now = time.time()
        with self._connect() as conn:
            if doc_id is not None:
                conn.execute(
                    "UPDATE canvas_docs SET title = ?, kind = ?, language = ?, content = ?, project_id = ?, updated_at = ? WHERE id = ?",
                    (title.strip() or "Untitled Canvas", kind, language, content, project_id, now, int(doc_id)),
                )
                did = int(doc_id)
            else:
                cur = conn.execute(
                    "INSERT INTO canvas_docs (title, kind, language, content, project_id, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (title.strip() or "Untitled Canvas", kind, language, content, project_id, now),
                )
                did = int(cur.lastrowid)
            conn.execute(
                "INSERT INTO canvas_versions (doc_id, content, note, created_at) VALUES (?, ?, ?, ?)",
                (did, content, version_note or "Snapshot", now),
            )
            return did

    def list_canvas_docs(self, limit: int = 30) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, kind, language, content, project_id, updated_at FROM canvas_docs ORDER BY updated_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_canvas_versions(self, doc_id: int, limit: int = 20) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, doc_id, content, note, created_at FROM canvas_versions WHERE doc_id = ? ORDER BY id DESC LIMIT ?",
                (int(doc_id), int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Deep Research Runs & Enterprise Audit Log ---
    def add_research_run(self, query: str, report_md: str, sources: list[dict[str, str]]) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO research_runs (query, report_md, sources_json, created_at) VALUES (?, ?, ?, ?)",
                (query.strip(), report_md, json.dumps(sources), time.time()),
            )
            return int(cur.lastrowid)

    def list_research_runs(self, limit: int = 25) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, query, report_md, sources_json, created_at FROM research_runs ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def log_audit(self, category: str, action: str, detail: str = "", status: str = "ok", reversible: bool = False) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO audit_logs (category, action, detail, status, reversible, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (category.strip(), action.strip(), detail.strip()[:500], status.strip(), 1 if reversible else 0, time.time()),
            )
            return int(cur.lastrowid)

    def list_audit_logs(self, limit: int = 80) -> list[dict[str, object]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, category, action, detail, status, reversible, created_at FROM audit_logs ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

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
            "projects": self.list_projects(),
            "gems": self.list_gems(),
            "canvas_docs": self.list_canvas_docs(),
            "research_runs": self.list_research_runs(),
            "audit_logs": self.list_audit_logs(),
            "history": self.recent_history(100),
        }
