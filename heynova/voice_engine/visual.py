"""Visual Hub pipeline: screen capture + Vision analysis via Gemini/Local LLM."""

from __future__ import annotations

from typing import Any

from heynova.config import HeyNovaConfig
from heynova.llm import LocalLLM
from heynova.screen import capture_screen_png_b64


def analyze_desktop_visual(
    question: str,
    cfg: HeyNovaConfig,
    *,
    llm: LocalLLM | None = None,
) -> dict[str, Any]:
    """Capture capture-excluded desktop screenshot and analyze via Vision LLM."""
    q = (question or "Summarize what is visible on the user's screen concisely.").strip()
    png_b64 = capture_screen_png_b64(max_dim=1280)
    if not png_b64:
        return {"ok": False, "answer": "Could not capture screen.", "has_image": False}
    client = llm or LocalLLM.from_config(cfg) if hasattr(LocalLLM, "from_config") else None
    if client is None:
        return {"ok": True, "answer": "Screen captured cleanly; configure an AI key for visual reasoning.", "has_image": True}
    ans = client.ask_with_image(q, png_b64, max_tokens=420) or "Visual check completed."
    return {"ok": True, "answer": ans, "has_image": True}
