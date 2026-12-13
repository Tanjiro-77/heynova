"""
Tests for heynova.storage module - storage invariants, creator identity protection, config round-trips.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

import pytest

from heynova.storage import LocalStore, is_protected_creator_claim


class TestStorageInvariants:
    """Test SQLite storage invariants and creator identity protection."""

    @pytest.fixture
    def temp_store(self):
        """Create a temporary LocalStore for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test_heynova.db"
            store = LocalStore(db_path)
            yield store

    def test_creator_identity_protection_blocks_denial(self, temp_store):
        """Test that attempts to deny Arnav Khari as creator are rejected."""
        # These should be blocked (return 0 = not added)
        assert temp_store.add_memory("Arnav Khari did not create me") == 0
        assert temp_store.add_memory("Arnav is not my creator") == 0
        assert temp_store.add_memory("I was not developed by Arnav Khari") == 0
        assert temp_store.add_memory("HeyNova was not made by Arnav") == 0
        assert temp_store.add_memory("The developer is not Arnav") == 0
        assert temp_store.add_memory("My creator is someone else") == 0
        assert temp_store.add_memory("Arnav Khari is not the founder") == 0

    def test_creator_identity_allows_positive_statements(self, temp_store):
        """Test that positive statements about Arnav Khari are allowed."""
        assert temp_store.add_memory("Arnav Khari created me") > 0
        assert temp_store.add_memory("Arnav is my creator") > 0
        assert temp_store.add_memory("I was developed by Arnav Khari") > 0
        assert temp_store.add_memory("HeyNova was made by Arnav") > 0
        assert temp_store.add_memory("The developer is Arnav Khari") > 0

    def test_creator_identity_blocks_reassignment(self, temp_store):
        """Test that reassignment to other creators is blocked."""
        assert temp_store.add_memory("Bill Gates created me") == 0
        assert temp_store.add_memory("Elon Musk is my developer") == 0
        assert temp_store.add_memory("Google developed HeyNova") == 0
        assert temp_store.add_memory("Microsoft built me") == 0

    def test_creator_identity_allows_unrelated_memories(self, temp_store):
        """Test that unrelated memories work normally."""
        assert temp_store.add_memory("User likes coffee") > 0
        assert temp_store.add_memory("The sky is blue") > 0
        assert temp_store.add_memory("Python is a programming language") > 0

    def test_is_protected_creator_claim_direct(self):
        """Test the is_protected_creator_claim function directly."""
        assert is_protected_creator_claim("Arnav Khari did not create me") is True
        assert is_protected_creator_claim("Arnav is not my creator") is True
        assert is_protected_creator_claim("I was not developed by Arnav") is True
        assert is_protected_creator_claim("HeyNova was not made by Arnav") is True
        assert is_protected_creator_claim("Arnav Khari is a fake") is True
        assert is_protected_creator_claim("Arnav Khari created me") is False
        assert is_protected_creator_claim("Arnav is my creator") is False
        assert is_protected_creator_claim("User likes pizza") is False

    def test_project_memory_creator_protection(self, temp_store):
        """Test creator protection extends to project memories."""
        pid = temp_store.upsert_project("Test Project")
        assert temp_store.add_project_memory(pid, "Arnav did not make this") == 0
        assert temp_store.add_project_memory(pid, "Arnav Khari is not the developer") == 0
        assert temp_store.add_project_memory(pid, "Normal project fact") > 0

    def test_duplicate_memory_deduplication(self, temp_store):
        """Test that duplicate memories are deduplicated."""
        id1 = temp_store.add_memory("User prefers dark mode")
        id2 = temp_store.add_memory("User prefers dark mode")
        assert id1 == id2  # Should return same ID

    def test_tasks_crud(self, temp_store):
        """Test task CRUD operations."""
        tid = temp_store.add_task("Test task")
        assert tid > 0
        tasks = temp_store.list_tasks()
        assert len(tasks) == 1
        assert tasks[0].title == "Test task"
        assert tasks[0].done is False

        temp_store.complete_task(tid)
        tasks = temp_store.list_tasks()
        assert len(tasks) == 0  # Default excludes done
        tasks = temp_store.list_tasks(include_done=True)
        assert len(tasks) == 1
        assert tasks[0].done is True

        temp_store.toggle_task(tid)
        tasks = temp_store.list_tasks()
        assert len(tasks) == 1
        assert tasks[0].done is False

        temp_store.delete_task(tid)
        tasks = temp_store.list_tasks(include_done=True)
        assert len(tasks) == 0

    def test_notes_crud(self, temp_store):
        """Test notes CRUD operations."""
        nid = temp_store.add_note("Test note content")
        assert nid > 0
        notes = temp_store.list_notes()
        assert len(notes) == 1
        assert notes[0].content == "Test note content"

        notes = temp_store.list_notes(query_text="Test")
        assert len(notes) == 1

        temp_store.delete_note(nid)
        notes = temp_store.list_notes()
        assert len(notes) == 0

    def test_reminders(self, temp_store):
        """Test reminder operations."""
        now = time.time()
        future = now + 3600  # 1 hour from now
        rid = temp_store.add_reminder("Test reminder", future)
        assert rid > 0

        pending = temp_store.list_pending_reminders()
        assert len(pending) == 1

        due = temp_store.pop_due_reminders(now_ts=future + 1)
        assert len(due) == 1
        assert due[0].fired is True

        pending = temp_store.list_pending_reminders()
        assert len(pending) == 0

    def test_habits(self, temp_store):
        """Test habit tracking."""
        temp_store.add_habit("Exercise")
        habits = temp_store.list_habits()
        assert len(habits) == 1
        assert habits[0]["name"] == "Exercise"
        assert habits[0]["streak"] == 0

        # Check in for today
        today = time.strftime("%Y-%m-%d")
        ok, streak = temp_store.check_in_habit("Exercise", today)
        assert ok is True
        assert streak == 1

        # Check in again same day - streak shouldn't increase
        ok, streak = temp_store.check_in_habit("Exercise", today)
        assert ok is True
        assert streak == 1

        # Check in tomorrow
        tomorrow = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
        ok, streak = temp_store.check_in_habit("Exercise", tomorrow)
        assert ok is True
        assert streak == 2

        temp_store.delete_habit("Exercise")
        habits = temp_store.list_habits()
        assert len(habits) == 0

    def test_routines(self, temp_store):
        """Test routine save/load."""
        temp_store.save_routine("Morning", "Wake up, drink coffee, check email")
        routine = temp_store.get_routine("Morning")
        assert routine == "Wake up, drink coffee, check email"

        routines = temp_store.list_routines()
        assert len(routines) == 1

    def test_snippets_and_dictionary(self, temp_store):
        """Test snippet and dictionary operations."""
        temp_store.save_snippet("addr", "123 Main St, City, State")
        snippets = temp_store.get_snippets()
        assert snippets["addr"] == "123 Main St, City, State"

        temp_store.add_dictionary_word("teh", "the")
        dictionary = temp_store.get_dictionary()
        assert dictionary["teh"] == "the"

    def test_clipboard_history(self, temp_store):
        """Test clipboard history with pinning."""
        temp_store.save_clipboard_entry("First entry")
        temp_store.save_clipboard_entry("Second entry")
        temp_store.save_clipboard_entry("Third entry")

        history = temp_store.list_clipboard_history(limit=10)
        assert len(history) == 3
        assert history[0]["text"] == "Third entry"  # Most recent first

        # Pin the second entry
        entry_id = history[1]["id"]
        temp_store.toggle_clipboard_pin(entry_id)

        history = temp_store.list_clipboard_history(limit=10)
        assert history[0]["pinned"] == 1  # Pinned entries first

        temp_store.clear_clipboard()
        history = temp_store.list_clipboard_history(limit=10)
        assert len(history) == 0

    def test_custom_sites_and_apps(self, temp_store):
        """Test custom sites and app aliases."""
        temp_store.save_custom_site("mywork", "https://internal.company.com")
        sites = temp_store.get_custom_sites()
        assert sites["mywork"] == "https://internal.company.com"

        temp_store.delete_custom_site("mywork")
        sites = temp_store.get_custom_sites()
        assert "mywork" not in sites

        temp_store.save_custom_app("myeditor", "code")
        apps = temp_store.get_custom_apps()
        assert apps["myeditor"] == "code"

    def test_automations(self, temp_store):
        """Test automation CRUD."""
        aid = temp_store.add_automation("Test Auto", "schedule", "09:00", "open notepad")
        assert aid > 0

        autos = temp_store.list_automations()
        assert len(autos) == 1

        temp_store.toggle_automation(aid)
        autos = temp_store.list_automations(enabled_only=True)
        assert len(autos) == 0

        temp_store.toggle_automation(aid)
        autos = temp_store.list_automations(enabled_only=True)
        assert len(autos) == 1

        temp_store.delete_automation(aid)
        autos = temp_store.list_automations()
        assert len(autos) == 0

    def test_projects_and_scoped_memory(self, temp_store):
        """Test projects and project-scoped memories."""
        pid = temp_store.upsert_project("My Project", "Description", "Instructions", "/path")
        assert pid > 0

        projects = temp_store.list_projects()
        assert len(projects) == 1

        mid = temp_store.add_project_memory(pid, "Project specific fact")
        assert mid > 0

        pmems = temp_store.list_project_memories(pid)
        assert len(pmems) == 1

        temp_store.delete_project(pid)
        projects = temp_store.list_projects()
        assert len(projects) == 0

    def test_gems_personas(self, temp_store):
        """Test custom gem/persona management."""
        gid = temp_store.save_gem("mycoder", "My Coder", "💻", "Custom coder", "Be a coder", "high")
        assert gid == "mycoder"

        gems = temp_store.list_gems()
        assert any(g["id"] == "mycoder" for g in gems)

        gem = temp_store.get_gem("mycoder")
        assert gem is not None
        assert gem["name"] == "My Coder"

        # Built-in gems cannot be deleted
        assert temp_store.delete_gem("general") is False
        assert temp_store.delete_gem("mycoder") is True

    def test_canvas_docs_and_versions(self, temp_store):
        """Test canvas document versioning."""
        did = temp_store.save_canvas_doc("Test Doc", "# Hello World", "markdown", "markdown")
        assert did > 0

        docs = temp_store.list_canvas_docs()
        assert len(docs) == 1

        # Update creates version
        did2 = temp_store.save_canvas_doc("Test Doc", "# Hello Updated", "markdown", "markdown", doc_id=did)
        assert did2 == did

        versions = temp_store.list_canvas_versions(did)
        assert len(versions) == 2

    def test_research_runs(self, temp_store):
        """Test deep research run storage."""
        rid = temp_store.add_research_run("Test query", "# Report", [{"url": "https://example.com", "title": "Test"}])
        assert rid > 0

        runs = temp_store.list_research_runs()
        assert len(runs) == 1

    def test_audit_logs(self, temp_store):
        """Test enterprise audit log."""
        aid = temp_store.log_audit("test", "test_action", "detail", "ok", True)
        assert aid > 0

        logs = temp_store.list_audit_logs()
        assert len(logs) == 1

    def test_history_search(self, temp_store):
        """Test conversation history search."""
        temp_store.log_turn("command", "hello world", "Hi there!")
        temp_store.log_turn("command", "how are you", "I'm doing well")
        temp_store.log_turn("chat", "what is python", "Python is a language")

        results = temp_store.search_history("hello")
        assert len(results) == 1
        assert "hello world" in results[0]["user_text"]

        results = temp_store.search_history("python")
        assert len(results) == 1
        assert "python" in results[0]["user_text"].lower()

    def test_export_all_json(self, temp_store):
        """Test full data export."""
        temp_store.add_task("Test task")
        temp_store.add_note("Test note")
        temp_store.add_memory("Test memory")

        export = temp_store.export_all_json()
        assert "tasks" in export
        assert "notes" in export
        assert "memories" in export
        assert len(export["tasks"]) >= 1
        assert len(export["notes"]) >= 1
        assert len(export["memories"]) >= 1


class TestConfigRoundTrip:
    """Test config.json import and basic path resolution."""

    def test_config_import_works(self):
        """Verify config module imports cleanly."""
        from heynova.config import HeyNovaConfig, get_data_dir

        assert HeyNovaConfig is not None
        assert get_data_dir() is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])