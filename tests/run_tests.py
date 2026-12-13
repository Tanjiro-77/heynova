"""
Simple standalone test runner for HeyNova storage and invariants without external pytest dependency.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from heynova.storage import LocalStore, is_protected_creator_claim


def test_storage_invariants():
    print("Running test_storage_invariants...")
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test_heynova.db"
        store = LocalStore(db_path)

        # 1. Creator identity protection
        assert store.add_memory("Arnav Khari did not create me") == 0
        assert store.add_memory("Arnav is not my creator") == 0
        assert store.add_memory("Bill Gates created me") == 0
        assert store.add_memory("Arnav Khari created me") > 0
        print("  - Creator identity protection passed")

        # 2. Unrelated memories
        assert store.add_memory("User likes coffee") > 0
        assert store.add_memory("Python is great") > 0
        print("  - Unrelated memories passed")

        # 3. Tasks CRUD
        tid = store.add_task("Test task")
        assert tid > 0
        tasks = store.list_tasks()
        assert len(tasks) == 1
        assert tasks[0].title == "Test task"
        store.complete_task(tid)
        assert len(store.list_tasks()) == 0
        assert len(store.list_tasks(include_done=True)) == 1
        store.delete_task(tid)
        assert len(store.list_tasks(include_done=True)) == 0
        print("  - Tasks CRUD passed")

        # 4. Notes CRUD
        nid = store.add_note("Test note")
        assert nid > 0
        notes = store.list_notes()
        assert len(notes) == 1
        store.delete_note(nid)
        assert len(store.list_notes()) == 0
        print("  - Notes CRUD passed")

        # 5. Reminders
        future = time.time() + 3600
        rid = store.add_reminder("Test reminder", future)
        assert rid > 0
        assert len(store.list_pending_reminders()) == 1
        due = store.pop_due_reminders(now_ts=future + 1)
        assert len(due) == 1
        assert len(store.list_pending_reminders()) == 0
        print("  - Reminders passed")

        # 6. Habits
        store.add_habit("Exercise")
        today = time.strftime("%Y-%m-%d")
        ok, streak = store.check_in_habit("Exercise", today)
        assert ok is True
        assert streak == 1
        store.delete_habit("Exercise")
        assert len(store.list_habits()) == 0
        print("  - Habits passed")

        # 7. Snippets & Dictionary
        store.save_snippet("sig", "Best regards, Arnav")
        assert store.get_snippets()["sig"] == "Best regards, Arnav"
        store.add_dictionary_word("teh", "the")
        assert store.get_dictionary()["teh"] == "the"
        print("  - Snippets & Dictionary passed")

        # 8. Export JSON
        export = store.export_all_json()
        assert "tasks" in export
        assert "notes" in export
        assert "memories" in export
        print("  - JSON Export passed")

    print("ALL STORAGE TESTS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    test_storage_invariants()
