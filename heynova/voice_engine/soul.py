"""Soul awareness brain: reads/writes LocalStore with creator-claim protection & consolidates notes."""

from __future__ import annotations

import datetime as dt
from typing import Any

from heynova.storage import CREATOR_FULL_NAME, LocalStore, is_protected_creator_claim


class SoulEngine:
    """Manages HeyNova's persistent soul memories, proactive cues, and moment consolidation."""

    def __init__(self, store: LocalStore) -> None:
        self.store = store

    def remember(self, fact: str) -> tuple[bool, str]:
        """Store a fact only if it respects creator-identity protection (Arnav Khari)."""
        clean = (fact or "").strip()
        if not clean:
            return False, "empty"
        if is_protected_creator_claim(clean):
            return False, f"protected_creator_claim ({CREATOR_FULL_NAME})"
        mid = self.store.add_memory(clean)
        return (mid > 0), ("saved" if mid > 0 else "blocked")

    def consolidate_moment_notes(self, limit: int = 20) -> dict[str, Any]:
        """Promote recent moment notes into deduplicated soul memories without erasing creator identity."""
        notes = self.store.list_moment_notes(limit=limit)
        if not notes:
            return {"consolidated": 0, "skipped": 0, "summary": "No moment notes pending"}
        saved = 0
        skipped = 0
        stamp = dt.datetime.now().strftime("%Y-%m-%d")
        for note in notes:
            text = str(note.get("text") or "").strip()
            if not text or is_protected_creator_claim(text):
                skipped += 1
                continue
            mid = self.store.add_memory(f"[{stamp}] Moment note: {text}")
            if mid > 0:
                saved += 1
            else:
                skipped += 1
        return {
            "consolidated": saved,
            "skipped": skipped,
            "creator": CREATOR_FULL_NAME,
            "summary": f"Consolidated {saved} moment notes into Soul Memory",
        }

    def evaluate_proactive_cue(self, foreground_app: str = "", idle_seconds: float = 0.0) -> dict[str, Any]:
        """Decide whether Nova should nudge first based on recent moment notes & floor state."""
        notes = self.store.list_moment_notes(limit=3)
        if notes and idle_seconds >= 25.0:
            latest = notes[0].get("text", "")
            return {"should_speak": True, "reason": "moment_note_followup", "cue": f"[warm] Still keeping {latest[:80]} in mind whenever you're ready."}
        if foreground_app and idle_seconds >= 90.0:
            return {"should_speak": True, "reason": "idle_checkin", "cue": "[soft] Hey... still with you if you need a hand here."}
        return {"should_speak": False, "reason": "focused", "cue": ""}
