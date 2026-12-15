"""End-to-end verification tests for pill removal, local Ollama brain, unified tools, Stonic voice & UI bridge."""

from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import wave

import numpy as np

from heynova.config import APP_DIR, ASSETS_DIR, HeyNovaConfig, MODELS_DIR
from heynova.llm import LocalLLM
from heynova.ollama_service import (
    normalize_ollama_root,
    ollama_chat_stream,
    pick_best_installed_model,
    query_ollama_tags,
)
from heynova.tool_registry import (
    MERGED_TOOL_DECLARATIONS,
    dispatch_merged_tool,
    select_tools_for_query,
)
from heynova.voice_engine.local_expressive_tts import (
    ReplyChunkAggregator,
    infer_emotion_from_text,
    synthesize_local_expressive,
)
from heynova.voice_engine.turn_detector import SmartTurnDetector, find_smart_turn_path
from heynova.web_host import WebUIBridge


def test_pill_ui_completely_removed_and_logo_synced() -> None:
    assert not (APP_DIR / "heynova" / "pill.py").exists()
    assert (APP_DIR / "main_logo.png").is_file()
    assert (ASSETS_DIR / "main_logo.png").is_file()
    assert (ASSETS_DIR / "logo.png").is_file()
    assert (ASSETS_DIR / "logo.ico").is_file()
    assert (APP_DIR / "frontend" / "public" / "main_logo.png").is_file()

    cfg = HeyNovaConfig()
    for removed in ("show_pill", "pill_opacity", "pill_x", "pill_y", "idle_tuck_line", "notch_shape", "notch_color", "eye_color"):
        assert not hasattr(cfg, removed)

    forbidden = ("NovaMascotPill", "FloatingPill", "toggle_pill_requested", "show_pill")
    for py_path in (APP_DIR / "heynova").glob("*.py"):
        src = py_path.read_text(encoding="utf-8", errors="ignore")
        for needle in forbidden:
            assert needle not in src, f"{needle} still present in {py_path.name}"


def test_config_and_llm_default_to_local_ollama() -> None:
    cfg = HeyNovaConfig()
    assert cfg.ai_provider == "local"
    assert cfg.llm_model == "llama3.2:3b"
    assert cfg.num_ctx == 8192
    assert cfg.cloud_fallback_enabled is False
    assert cfg.voice_emotion_enabled is True

    llm = LocalLLM()
    assert llm.provider == "local"
    assert llm.model == "llama3.2:3b"
    assert llm.num_ctx == 8192
    assert llm.cloud_fallback_enabled is False


def test_ollama_service_tags_selection_and_streaming() -> None:
    assert normalize_ollama_root("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434"
    assert pick_best_installed_model("qwen2.5:7b", ["llama3.2:3b"]) == "llama3.2:3b"
    assert pick_best_installed_model("llama3.2:3b", ["llama3.2:3b", "mistral:7b"]) == "llama3.2:3b"

    fake_tags = json.dumps(
        {"models": [{"name": "llama3.2:3b", "size": 2019393189, "details": {"parameter_size": "3.2B", "quantization_level": "Q4_K_M"}}]}
    ).encode("utf-8")

    class _FakeResp:
        def __init__(self, raw_bytes: bytes) -> None:
            self._lines = [ln + b"\n" for ln in raw_bytes.splitlines() if ln]
            self._raw = raw_bytes

        def read(self) -> bytes:
            return self._raw

        def __iter__(self):
            return iter(self._lines)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch("urllib.request.urlopen", return_value=_FakeResp(fake_tags)):
        tags = query_ollama_tags("http://127.0.0.1:11434", use_cache=False)
    assert tags["online"] is True
    assert tags["model_names"] == ["llama3.2:3b"]

    ndjson = b"\n".join(
        [
            json.dumps({"message": {"role": "assistant", "content": "Hello "}, "done": False}).encode(),
            json.dumps(
                {
                    "message": {
                        "role": "assistant",
                        "content": "world!",
                        "tool_calls": [{"function": {"name": "get_system_stats", "arguments": {}}}],
                    },
                    "done": True,
                    "done_reason": "stop",
                }
            ).encode(),
        ]
    )
    deltas: list[str] = []
    with patch("urllib.request.urlopen", return_value=_FakeResp(ndjson)):
        res = ollama_chat_stream(
            base_url="http://127.0.0.1:11434",
            model="llama3.2:3b",
            messages=[{"role": "user", "content": "hi"}],
            num_ctx=8192,
            on_delta=deltas.append,
        )
    assert res["ok"] is True
    assert res["content"] == "Hello world!"
    assert deltas == ["Hello ", "world!"]
    assert res["tool_calls"][0]["function"]["name"] == "get_system_stats"


def test_unified_tool_registry_and_compact_selection(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from heynova.agent import TOOL_DECLARATIONS

    names = [t["name"] for t in TOOL_DECLARATIONS]
    assert len(names) == len(set(names))
    for t in MERGED_TOOL_DECLARATIONS:
        assert t["name"] in names

    subset = select_tools_for_query(TOOL_DECLARATIONS, "check my steam games and memory", max_tools=16)
    sub_names = {t["name"] for t in subset}
    assert len(subset) == 16
    assert "game_library_and_updates" in sub_names
    assert "soul_memory" in sub_names

    w = dispatch_merged_tool("soul_memory", {"action": "append", "file": "USER.md", "content": "Loves local AI"}, all_declarations=TOOL_DECLARATIONS)
    assert w and w["ok"] is True
    r = dispatch_merged_tool("soul_memory", {"action": "read", "file": "USER.md"}, all_declarations=TOOL_DECLARATIONS)
    assert r and "Loves local AI" in r["content"]

    sk = dispatch_merged_tool("manage_skills", {"action": "save", "name": "focus-mode", "content": "# Focus Mode\nRun timer"}, all_declarations=TOOL_DECLARATIONS)
    assert sk and sk["ok"] is True
    sk_list = dispatch_merged_tool("manage_skills", {"action": "list"}, all_declarations=TOOL_DECLARATIONS)
    assert any(s["name"] == "focus-mode" for s in sk_list["skills"])


def test_stonic_local_expressive_tts_and_smart_turn() -> None:
    assert infer_emotion_from_text("[warm, excited] Great job today!").name in {"warm", "excited"}
    assert infer_emotion_from_text("I'm really sorry that happened.").name == "empathetic"

    agg = ReplyChunkAggregator(first_min_chars=20, next_min_chars=40)
    chunks = agg.feed("Hello there, nice to see you! ") + agg.feed("Let's build something awesome today.")
    tail = agg.flush()
    assert len(chunks) >= 1
    assert tail or len(chunks) >= 2

    piper_model = MODELS_DIR / "en_US-lessac-medium.onnx"
    if piper_model.exists():
        from piper import PiperVoice

        pv = PiperVoice.load(str(piper_model))
        synth = synthesize_local_expressive(pv, "[warm] Hey Arnav, [pause] local neural voice is online!")
        assert synth["ok"] is True
        assert synth["emotion"] == "warm"
        assert synth["duration_s"] > 0.3
        with wave.open(io.BytesIO(synth["wav_bytes"]), "rb") as wf:
            assert wf.getnframes() > 1000
    else:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes((np.sin(np.linspace(0, 40, 4000)) * 5000).astype(np.int16).tobytes())
        mock_pv = MagicMock()
        mock_pv.synthesize_wav.side_effect = lambda txt, wf, **kw: (
            wf.setnchannels(1),
            wf.setsampwidth(2),
            wf.setframerate(22050),
            wf.writeframes(np.zeros(2205, dtype=np.int16).tobytes()),
        )
        synth = synthesize_local_expressive(mock_pv, "[calm] Testing local TTS.")
        assert synth["ok"] is True
        assert synth["emotion"] == "calm"

    assert find_smart_turn_path() is not None
    td = SmartTurnDetector()
    out = td.evaluate_turn(np.zeros(16000, dtype=np.float32), silence_secs=0.4)
    assert "complete" in out and "probability" in out


def test_web_bridge_exposes_ollama_and_emotion_state(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cfg = HeyNovaConfig()
    bridge = WebUIBridge(cfg, store=None, view_mode="cockpit")
    snap = bridge.snapshot()
    assert snap["config"]["llm_model"] == "llama3.2:3b"
    assert snap["config"]["ai_provider"] == "local"
    assert snap["config"]["cloud_fallback_enabled"] is False
    assert snap["telemetry"]["voice_emotion"] == "neutral"

    bridge.dispatch_action("switch_model", {"model": "llama3.2:3b"})
    bridge.dispatch_action("toggle_cloud_fallback", {"enabled": True})
    snap2 = bridge.snapshot()
    assert snap2["config"]["llm_model"] == "llama3.2:3b"
    assert snap2["config"]["cloud_fallback_enabled"] is True

    # Stonic React UI backend panel API checks
    assert bridge.dispatch_action("memory_list", {})["ok"] is True
    assert bridge.dispatch_action("memory_save", {"file": "USER.md", "content": "Test Stonic UI"})["ok"] is True
    assert bridge.dispatch_action("skills_save", {"name": "stonic-ui-test", "content": "# Test"})["ok"] is True
    assert any(s["name"] == "stonic-ui-test" for s in bridge.dispatch_action("skills_list", {})["skills"])
    tools_res = bridge.dispatch_action("discover_tools", {"query": "memory", "limit": 10})
    assert tools_res["ok"] is True and tools_res["total_tools"] >= 170
    rt_res = bridge.dispatch_action("routines_action", {"action": "add", "name": "Standup", "schedule": "daily 09:30"})
    assert rt_res["ok"] is True
    assert bridge.dispatch_action("save_settings", {"num_ctx": 16384, "operator_name": "Arnav"})["ok"] is True
    assert cfg.num_ctx == 16384


def test_stonic_dist_and_electron_shell_present() -> None:
    fe = APP_DIR / "frontend"
    assert (fe / "dist" / "index.html").is_file()
    assert (fe / "dist" / "videos" / "light-female-1.mp4").is_file()
    assert (fe / "dist" / "audio" / "04_ui_click.wav").is_file()
    assert (fe / "dist" / "fonts" / "barlow-condensed-latin-400-normal.woff2").is_file()
    assert (fe / "electron" / "main.cjs").is_file()
    assert (fe / "electron" / "preload.cjs").is_file()
    assert (fe / "node_modules" / "electron" / "dist" / "electron.exe").is_file()
    assert (APP_DIR / "run_heynova_electron.bat").is_file()


def test_agent_local_ollama_loop_dispatches_merged_tool(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from heynova.agent import NovaAgent
    from heynova.storage import LocalStore

    cfg = HeyNovaConfig()
    llm = LocalLLM(model="llama3.2:3b", provider="local", num_ctx=8192)
    llm.is_local_online = lambda: True  # type: ignore[method-assign]
    llm._allow_local_fallback = lambda: True  # type: ignore[method-assign]

    calls = iter(
        [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "soul_memory", "arguments": '{"action": "list"}'},
                    }
                ],
            },
            {"role": "assistant", "content": "Listed your soul memory files."},
        ]
    )
    llm.openai_generate_raw = lambda **kw: next(calls)  # type: ignore[method-assign]

    agent = NovaAgent(llm=llm, store=LocalStore(db_path=tmp_path / "agent.db"), cfg=cfg)
    reply = agent.run("List my soul memory files.")
    assert reply == "Listed your soul memory files."
