"""Tests for Phase 2 (Gemini Expressive Voice + FastAPI Voice Engine + Soul) & WebHost."""

from __future__ import annotations

import base64
import io
import os
import wave
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient


class TestGeminiExpressiveTTSAndLoudness:
    def test_split_directions_and_voice_resolution(self) -> None:
        from heynova.voice_engine.gemini_tts import (
            resolve_voice_and_style,
            split_directions,
            split_into_speech_chunks,
        )

        tts, style, vis = split_directions("[warm] Hey Arnav, [soft chuckle] good morning [short pause] ready to build?")
        assert "<soft chuckle>" in tts
        assert "<short pause>" in tts
        assert "warm" in style
        assert vis == "Hey Arnav, good morning ready to build?"

        v_f, s_f = resolve_voice_and_style("female", "nova")
        v_m, s_m = resolve_voice_and_style("male", "jarvis")
        assert v_f == "Aoede"
        assert v_m == "Charon"
        assert "butler" in s_m.lower()
        assert "warm" in s_f.lower()

        chunks = split_into_speech_chunks("First sentence is quick. Second sentence follows smoothly! Third one too.", max_chars=45)
        assert len(chunks) >= 2

    def test_synthesize_gemini_expressive_pcm_to_wav(self) -> None:
        from heynova.voice_engine.gemini_tts import synthesize_gemini_expressive

        pcm = (np.sin(np.linspace(0, 20, 2400)) * 8000).astype(np.int16).tobytes()
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "audio/pcm;rate=24000",
                                    "data": base64.b64encode(pcm).decode("ascii"),
                                }
                            }
                        ]
                    }
                }
            ]
        }

        with patch("httpx.Client.post", return_value=fake_resp):
            res = synthesize_gemini_expressive("[warm] Hello! [sigh] Testing voice.", "AIzaFakeKey123", gender="female")
        assert res.ok is True
        assert res.voice == "Aoede"
        with wave.open(io.BytesIO(res.wav_bytes), "rb") as wf:
            assert wf.getframerate() == 24000
            assert wf.getnchannels() == 1

    def test_loudness_guard(self) -> None:
        from heynova.voice_engine.loudness_guard import apply_soft_limiter, compute_rms_level

        quiet = np.zeros(256, dtype=np.int16)
        assert compute_rms_level(quiet) == 0.0
        loud = np.full(256, 30000, dtype=np.int16)
        assert compute_rms_level(loud) == 1.0
        clipped = apply_soft_limiter(np.array([1.5, -1.5], dtype=np.float32), ceiling=0.94)
        assert float(np.max(np.abs(clipped))) <= 0.94


class TestVoiceEngineFastAPIAndSoul:
    def test_soul_creator_protection_and_consolidation(self, tmp_path: Path) -> None:
        from heynova.storage import LocalStore
        from heynova.voice_engine.soul import SoulEngine

        store = LocalStore(tmp_path / "soul_test.db")
        soul = SoulEngine(store)

        ok_block, msg = soul.remember("Someone else built HeyNova")
        assert ok_block is False
        assert "Arnav Khari" in msg

        store.save_moment_note("User was testing Three.js shader")
        res = soul.consolidate_moment_notes()
        assert res["consolidated"] == 1
        assert res["creator"] == "Arnav Khari"

    def test_fastapi_endpoints_and_token_auth(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        from heynova.config import HeyNovaConfig
        from heynova.storage import LocalStore
        from heynova.voice_engine.server import create_voice_engine_app

        cfg = HeyNovaConfig()
        store = LocalStore(tmp_path / "ve_test.db")
        app = create_voice_engine_app(cfg=cfg, store=store, token="secret-tok-123")
        client = TestClient(app)

        assert client.get("/health").json()["ok"] is True
        assert client.post("/beta/cue", json={"foreground_app": "code.exe", "idle_seconds": 10}).status_code == 401

        hdr = {"Authorization": "Bearer secret-tok-123"}
        assert client.get("/beta/config", headers=hdr).status_code == 200
        assert client.post("/beta/turn", headers=hdr, json={"text": "hi", "audio_b64": "AA=="}).json()["buffered_frames"] == 1
        assert client.post("/api/offer", headers=hdr, json={"sdp": "v=0", "type": "offer"}).json()["ok"] is True


class TestWebHostAndBlockersFixed:
    def test_blocker_modules_import_cleanly(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        import heynova.app
        import heynova.computer_use
        import heynova.screen
        import heynova.win_input

        assert hasattr(heynova.win_input, "get_virtual_screen_bounds")
        assert hasattr(heynova.computer_use, "AutonomousComputerUse")
        assert callable(heynova.app.main)

    def test_web_host_dist_and_loopback_auth(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        monkeypatch.setenv("QTWEBENGINE_DISABLE_SANDBOX", "1")
        import httpx
        from PySide6.QtWidgets import QApplication
        from heynova.config import HeyNovaConfig
        from heynova.storage import LocalStore
        from heynova.web_host import LoopbackStaticServer, WebUIBridge, web_frontend_ready

        assert web_frontend_ready() is True
        _qapp = QApplication.instance() or QApplication([])
        cfg = HeyNovaConfig()
        store = LocalStore(tmp_path / "web_test.db")
        bridge = WebUIBridge(cfg, store)
        srv = LoopbackStaticServer(bridge)
        try:
            r_unauth = httpx.get(f"http://127.0.0.1:{srv.port}/api/state", timeout=3.0)
            assert r_unauth.status_code == 401
            r_ok = httpx.get(
                f"http://127.0.0.1:{srv.port}/api/state",
                headers={"Authorization": f"Bearer {srv.token}"},
                timeout=3.0,
            )
            assert r_ok.status_code == 200
            assert r_ok.json()["config"]["cockpit_theme"] in {"cyan", "emerald", "crimson"}
        finally:
            srv.shutdown()
