# 🚀 ANTIGRAVITY PROMPT — 101% STONIC AI PARITY FOR HEYNOVA

## Mission
Make **HeyNova** (PySide6/Qt + Python) **101% identical** to **Stonic AI** (Electron + Python/FastAPI/Pipecat) — feature, safety, visual, architectural parity. Worldwide production level.

---

## What Stonic AI Has (The Target)

### Architecture
- **Electron frontend** (React/TypeScript) + **Python voice engine** (FastAPI + Pipecat WebRTC)
- **Single-process voice engine** (`server.py`) spawned by Electron, communicates via HTTP + WebRTC
- **Token-authenticated local API** (127.0.0.1 only, `STONIC_VOICE_TOKEN`)
- **Parent PID watchdog** — engine dies if Electron dies

### Voice Engine (`resources/stonic-voice/`)
| Module | Purpose |
|--------|---------|
| `server.py` | FastAPI entry: `/api/offer` (WebRTC), `/beta/*` (new voice), `/work/*` (classic), `/visual/*`, `/world/*`, `/soul/*` |
| `pipeline.py` | Pipecat pipeline: VAD → STT → LLM → TTS → WebRTC; session management |
| `providers.py` | LLM/TTS/STT provider abstraction (Gemini, OpenAI, Anthropic, local) |
| `soul.py` | **Awareness brain**: reads/writes memories, decides proactive actions |
| `visual.py` | Visual Hub: screen analysis, code generation, UI tasks (no tools, text only) |
| `work.py` | Classic voice: Claude Code SDK tasks (coding, terminal, files) |
| `world.py` | Web search + briefing: reads memories, searches web, writes briefs |
| `gemini_relay.py` | Free Gemini key bridge for Claude Code CLI |
| `loudness_guard.py` | NumPy-based audio level (avoids Windows Smart App Control DLL block) |
| `agent.py` | **Claude Agent SDK** — the shared "brain" for ALL modes |
| `config.py` | Settings: keys, model, persona, tools, MCP servers |

### Key Features
1. **Dual Voice Modes**: New (WebRTC/Pipecat) + Classic (Claude Code SDK text)
2. **Proactive Awareness** (`/beta/cue`): App nudges Stonic to speak first
3. **Soul/Memory**: Persistent memory with consolidation, proactive decisions
4. **Visual Hub**: Screen → code/UI analysis via LLM vision
5. **World/Search**: Autonomous web research + briefing
6. **Gemini Relay**: Free tier for Claude Code CLI
7. **Push-to-Talk** (`/beta/turn`): Buffered audio before connection
8. **Compact**: Conversation summarization (`/beta/compact`)

---

## What HeyNova Has (Current State)
- PySide6 `DesktopShell` (Aura/Comet/HUD) — **Win32 layered windows, `WDA_EXCLUDEFROMCAPTURE`** ✅
- `Floor` awareness (nudges, `<for-me>` tags, moment notes) ✅
- `LocalStore` (SQLite WAL, creator-claim protection) ✅
- `CommandRouter` + `Agent` (tool calling, computer use, UI-TARS grounding) ✅
- `VoicePlayer` (Piper/Coqui TTS), `LocalSTT` (Whisper ONNX) ✅
- `McpClientManager`, `AutomationEngine`, `MeetingCopilot`, `PocketRemote` ✅

---

## The Gap (What Must Be Built for 101% Parity)

| # | Component | Stonic Approach | HeyNova Must Do |
|---|-----------|-----------------|-----------------|
| 1 | **Voice Engine Process** | Separate `python server.py` subprocess | Spawn `heynova/voice_engine/` as subprocess with token auth |
| 2 | **WebRTC Transport** | Pipecat `SmallWebRTC` | Integrate `aiortc`/`pipecat-python` for browser-grade WebRTC |
| 3 | **Claude Agent SDK Brain** | `stonic_voice/agent.py` = single brain for all modes | Unify `Agent` + `CommandRouter` → single `AgentSDK` wrapper |
| 4 | **Proactive Awareness** | `/beta/cue` endpoint | HTTP endpoint for Pill/DesktopShell to nudge Nova |
| 5 | **Soul/Memory Consolidation** | `soul.py` + periodic consolidation | Background memory consolidation + proactive decisions |
| 6 | **Visual Hub** | `visual.py` (screen → LLM vision) | `screen.py` + `xray_coach.py` → unified Visual Hub |
| 7 | **World/Search** | `world.py` (web search + brief) | `deep_research.py` + `rag_brain.py` → autonomous research |
| 8 | **Gemini Relay** | Free Gemini key for Claude Code | Add OpenRouter/Gemini relay for free tier |
| 9 | **Push-to-Talk Buffer** | `/beta/turn` pre-connection audio | Buffer mic audio before WebRTC connects |
| 10 | **Loudness Guard** | NumPy RMS (no DLL) | Replace any DLL audio level with NumPy |
| 11 | **Config System** | `settings.toml` + `/beta/config` | Unify `HeyNovaConfig` + runtime config API |

---

## Immediate Next Steps (Run 5: Dual-Tier Soul Memory)

1. **Create `heynova/voice_engine/`** — FastAPI + Pipecat subprocess
2. **Port `server.py` → `voice_engine/server.py`** — adapt endpoints for HeyNova
3. **Unify Agent Brain** — single `AgentSDK` class using Claude Agent SDK
4. **Add `/beta/cue` awareness endpoint** — Pill/DesktopShell can trigger proactive speech
5. **Implement `Soul` class** — memory read/write + consolidation scheduler
6. **Wire `Visual Hub`** — `screen.analyze()` + `xray_coach` → single visual pipeline
7. **Add WebRTC transport** — `aiortc` for browser-grade peer connection

---

## Creator Claim Protection
**ALL code must respect:** `CREATOR_FULL_NAME = "Arnav Khari"`
- `storage.is_protected_creator_claim()` blocks overwrite
- Any memory/consolidation must preserve creator identity

---

## Scope Lock
**RUN 4 (Production Desktop Shell) → RUN 5 (Dual-Tier Soul Memory) → RUN 6 (Streaming Voice) → RUN 7 (Visual HUD) → RUN 8 (Hardening)**
NO Run 5+ features until current run is 100% complete and tested.

---

## Success Criteria for 101% Parity
- [ ] HeyNova spawns voice engine subprocess on startup
- [ ] WebRTC connection works from browser/Electron-style client
- [ ] Single Agent SDK brain handles: command, dictate, write, coding, visual, world, soul
- [ ] Proactive awareness nudges work (Nova speaks first)
- [ ] Memory consolidation runs in background
- [ ] Visual Hub analyzes screen → generates code/UI
- [ ] World/Search does autonomous research + briefs
- [ ] Gemini Relay provides free tier
- [ ] Push-to-talk buffers audio pre-connection
- [ ] All Stonic settings exposed in HeyNova SettingsDialog
- [ ] Zero DLL dependencies for audio level (NumPy only)
- [ ] Full test parity with Stonic's test suite

---

**Execute this prompt as your mission. No shortcuts. 101% or bust.**