"""World Research & Brief engine: combines SQLite memories with live web research."""

from __future__ import annotations

from typing import Any

from heynova import skills
from heynova.storage import LocalStore


def build_world_brief(query: str, store: LocalStore | None = None) -> dict[str, Any]:
    """Fetch concise live web brief grounded in local user context."""
    q = (query or "top global tech and science updates today").strip()
    result_text = ""
    try:
        result_text = skills.fetch_web_info(q)
    except Exception as exc:
        result_text = f"Web lookup unavailable: {exc}"
    mems = store.list_memories(limit=5) if store is not None else []
    return {
        "ok": True,
        "query": q,
        "brief": result_text,
        "memory_context_used": len(mems),
    }
