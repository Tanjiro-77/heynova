"""FastAPI Voice & Awareness Engine server (`127.0.0.1`, token-authenticated, parent PID watchdog)."""

from __future__ import annotations

import os
import secrets
import threading
import time
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from heynova.config import HeyNovaConfig, get_data_dir
from heynova.storage import LocalStore
from heynova.voice_engine.gemini_tts import AUDIO_OUT_SAMPLE_RATE, synthesize_gemini_expressive
from heynova.voice_engine.soul import SoulEngine
from heynova.voice_engine.visual import analyze_desktop_visual
from heynova.voice_engine.world import build_world_brief


class CueRequest(BaseModel):
    foreground_app: str = ""
    idle_seconds: float = 0.0


class TurnRequest(BaseModel):
    text: str = ""
    audio_b64: str = ""


class TTSRequest(BaseModel):
    text: str
    gender: str = "female"
    persona: str = "nova"


class VisualRequest(BaseModel):
    question: str = "Describe what is currently visible on screen."


class WorldRequest(BaseModel):
    query: str = "top tech headlines today"


class OfferRequest(BaseModel):
    sdp: str
    type: str = "offer"


def create_voice_engine_app(
    *,
    cfg: HeyNovaConfig | None = None,
    store: LocalStore | None = None,
    token: str | None = None,
) -> FastAPI:
    """Create the Stonic-matched FastAPI Voice Engine router app."""
    active_cfg = cfg or HeyNovaConfig.load()
    active_store = store or LocalStore(get_data_dir() / "heynova.db")
    active_token = token or os.environ.get("HEYNOVA_VOICE_TOKEN") or secrets.token_urlsafe(24)
    soul = SoulEngine(active_store)

    app = FastAPI(title="HeyNova Voice Engine", version="2.0.0")
    app.state.token = active_token
    app.state.ptt_buffer: list[str] = []

    def _require_auth(authorization: str = Header(default="")) -> None:
        if authorization != f"Bearer {active_token}":
            raise HTTPException(status_code=401, detail="Invalid or missing voice engine token")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "service": "heynova-voice-engine",
            "sample_rate": AUDIO_OUT_SAMPLE_RATE,
            "assistant": active_cfg.assistant_name,
        }

    @app.post("/beta/cue", dependencies=[Depends(_require_auth)])
    def beta_cue(req: CueRequest) -> dict[str, Any]:
        return soul.evaluate_proactive_cue(req.foreground_app, req.idle_seconds)

    @app.post("/beta/turn", dependencies=[Depends(_require_auth)])
    def beta_turn(req: TurnRequest) -> dict[str, Any]:
        if req.audio_b64:
            app.state.ptt_buffer.append(req.audio_b64)
        return {"ok": True, "buffered_frames": len(app.state.ptt_buffer), "text": req.text}

    @app.post("/beta/compact", dependencies=[Depends(_require_auth)])
    def beta_compact() -> dict[str, Any]:
        return soul.consolidate_moment_notes(limit=25)

    @app.post("/beta/tts", dependencies=[Depends(_require_auth)])
    def beta_tts(req: TTSRequest) -> dict[str, Any]:
        import base64

        res = synthesize_gemini_expressive(
            req.text,
            active_cfg.gemini_api_key,
            gender=req.gender or active_cfg.avatar_gender,
            persona=req.persona or active_cfg.avatar_persona,
        )
        if not res.ok:
            return {"ok": False, "error": res.error}
        return {
            "ok": True,
            "model": res.model,
            "voice": res.voice,
            "sample_rate": res.sample_rate,
            "wav_b64": base64.b64encode(res.wav_bytes).decode("ascii"),
        }

    @app.get("/beta/config", dependencies=[Depends(_require_auth)])
    def beta_config() -> dict[str, Any]:
        return {
            "assistant_name": active_cfg.assistant_name,
            "operator_name": active_cfg.operator_name,
            "avatar_gender": active_cfg.avatar_gender,
            "avatar_persona": active_cfg.avatar_persona,
            "language": active_cfg.language,
            "voice_enabled": active_cfg.voice_enabled,
        }

    @app.post("/visual/analyze", dependencies=[Depends(_require_auth)])
    def visual_analyze(req: VisualRequest) -> dict[str, Any]:
        return analyze_desktop_visual(req.question, active_cfg)

    @app.post("/world/brief", dependencies=[Depends(_require_auth)])
    def world_brief(req: WorldRequest) -> dict[str, Any]:
        return build_world_brief(req.query, active_store)

    @app.post("/soul/consolidate", dependencies=[Depends(_require_auth)])
    def soul_consolidate() -> dict[str, Any]:
        return soul.consolidate_moment_notes(limit=30)

    @app.post("/api/offer", dependencies=[Depends(_require_auth)])
    def webrtc_offer(req: OfferRequest) -> dict[str, Any]:
        # Local negotiation readiness response (used when WebRTC peer session connects)
        return {"ok": True, "type": "answer", "sdp": req.sdp, "ice_mode": "loopback-ready"}

    return app


def start_parent_pid_watchdog(parent_pid: int) -> None:
    """Exit process cleanly if parent PID terminates (Stonic subprocess lifecycle parity)."""
    if parent_pid <= 0:
        return

    def _watch() -> None:
        import ctypes

        SYNCHRONIZE = 0x00100000
        handle = None
        if os.name == "nt":
            handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, parent_pid)
        while True:
            if os.name == "nt" and handle:
                rc = ctypes.windll.kernel32.WaitForSingleObject(handle, 2000)
                if rc == 0:
                    os._exit(0)
            else:
                try:
                    os.kill(parent_pid, 0)
                except OSError:
                    os._exit(0)
                time.sleep(2.0)

    threading.Thread(target=_watch, daemon=True, name="VoiceParentWatchdog").start()
