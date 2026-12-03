<div align="center">

<img src="./logo.png" alt="HeyNova Logo" width="128" />

# HeyNova v2.0.0

**The expressive, voice-first Obsidian Liquid-Glass AI desktop companion that lives in your notch.**

[![Version](https://img.shields.io/badge/version-v2.0.0-22e8ff?style=for-the-badge)](https://github.com/Tanjiro-77/heynova/releases)
[![Website](https://img.shields.io/badge/website-heynova--website.vercel.app-000000?style=for-the-badge&logo=vercel)](https://heynova-website.vercel.app/)
[![Platforms](https://img.shields.io/badge/platforms-Windows%20%E2%80%A2%20macOS%20%E2%80%A2%20Linux-0ea5e9?style=for-the-badge)](#installation--all-9-editions)
[![Tools](https://img.shields.io/badge/tools-152%2B%20OS%20%26%20Office%20Tools-818cf8?style=for-the-badge)](#tool-ecosystem-152-tools)
[![Languages](https://img.shields.io/badge/languages-16%2B%20Supported-a855f7?style=for-the-badge)](#multilingual-voice--live-word-sync)
[![Privacy](https://img.shields.io/badge/privacy-100%25%20Local%20Storage-10b981?style=for-the-badge)](#local-first-privacy--legal)

**[Live 3D Website](https://heynova-website.vercel.app/)** &bull; **[Download Releases](https://github.com/Tanjiro-77/heynova/releases)** &bull; **[EULA](./docs/EULA.md)** &bull; **[Privacy Policy](./docs/PRIVACY.md)** &bull; Built by **[Arnav Khari](#creator)**

</div>

---

## Table of Contents

- [Why HeyNova?](#why-heynova)
- [Core Features & Capabilities](#core-features--capabilities)
  - [1. Living 60 FPS Cozmo OLED Notch & Liquid-Glass UI](#1-living-60-fps-cozmo-oled-notch--liquid-glass-ui)
  - [2. Multi-Provider AI Engine (BYOK + Local Ollama)](#2-multi-provider-ai-engine-byok--local-ollama)
  - [3. Deep Research, Canvas Studio & X-Ray Screen Coach](#3-deep-research-canvas-studio--x-ray-screen-coach)
  - [4. Full-Duplex Jarvis Call Mode](#4-full-duplex-jarvis-call-mode)
  - [5. Autonomous Computer Use, Browser CDP & Ghost Cursor](#5-autonomous-computer-use-browser-cdp--ghost-cursor)
  - [6. Meeting Copilot, Second-Brain RAG & Pocket Remote](#6-meeting-copilot-second-brain-rag--pocket-remote)
  - [7. Tool Ecosystem (152+ Tools)](#7-tool-ecosystem-152-tools)
  - [8. Multilingual Voice & Live Word Sync](#8-multilingual-voice--live-word-sync)
  - [9. Built-In GitHub Releases Auto-Updater](#9-built-in-github-releases-auto-updater)
- [Global Hotkeys & Voice Triggers](#global-hotkeys--voice-triggers)
- [Local-First Privacy & Legal](#local-first-privacy--legal)
- [Installation & All 9 Editions](#installation--all-9-editions)
- [Building from Source & Native Security Builds](#building-from-source--native-security-builds)
- [3D Showcase Website (`website/`)](#3d-showcase-website-website)
- [60 FPS Launch Video (`video/`)](#60-fps-launch-video-video)
- [Project Architecture](#project-architecture)
- [Creator](#creator)

---

## Why HeyNova?

HeyNova transforms the top edge of your display into a living **60 FPS Obsidian Liquid-Glass Dynamic Notch** (or detachable **Dynamic Island**) engineered for crisp rendering across any Windows DPI scaling (`100%`, `125%`, `150%`, `175%`+) without rectangular border artifacts.

Unlike generic chat sidebars, HeyNova is **voice-first by design**: it speaks responses cleanly without cluttering your screen with unwanted text drawers (optional text replies can still be toggled in Settings), tracks your cursor with **58 expressive OLED emotions**, executes **152+ system, office, browser, and coding tools**, automates multi-step desktop workflows safely, and keeps all memories, chats, tasks, and notes privately on your own machine.

---

## Core Features & Capabilities

### 1. Living 60 FPS Cozmo OLED Notch & Liquid-Glass UI
* **Obsidian Liquid-Glass Rendering ([`pill.py`](./heynova/pill.py), [`theme.py`](./heynova/theme.py)):** True transparent alpha compositing (`WA_TranslucentBackground`, `WA_NoSystemBackground`, `CompositionMode_Clear`) with smooth rounded clipping across standard and High-DPI displays.
* **Expressive OLED Face:** Glowing Cozmo-style rounded eyes with phosphor halos, natural upper-eyelid blinks, winks, cursor tracking, and a **head-patting gesture** (move your cursor back and forth across the notch for heart eyes and particles).
* **58 Built-In Expressions & 9 Outfits:** Reacts dynamically with `love`, `singing`, `dancing`, `celebrate`, `sleepy`, `idea`, `hacker`, `fire`, `magic`, and more &mdash; plus wearable outfits (`headphones`, `shades`, `glasses`, `bow`, `cat_ears`, `crown`, `halo`, `party_hat`).
* **Live Look Studio & Quick Grid:** Switch between **Notch** and **Dynamic Island**, **9 chassis finishes**, **8 eye glow colors**, **6 music visualizers** (`Wave`, `Line`, `Pixels`, `Bars`, `Spark`, `Hearts`), **Standby Sleep** (`"Hey Nova"` wake recovery), and a 13-tile quick action grid.

### 2. Multi-Provider AI Engine (BYOK + Local Ollama)
* **Unified Multi-Provider Router ([`llm.py`](./heynova/llm.py)):** Bring your own API keys (BYOK) for **Google Gemini** (automatic multi-key & model rotation), **OpenAI**, **Anthropic Claude**, **Groq**, **OpenRouter**, **xAI Grok**, **DeepSeek**, or any **Custom OpenAI-Compatible** endpoint.
* **100% Local Offline AI:** Automatic fallback to local **Ollama** models + local **ONNX ASR** ([`stt.py`](./heynova/stt.py)), **Silero VAD** ([`vad.py`](./heynova/vad.py)), and **Piper / Edge TTS** ([`voice.py`](./heynova/voice.py)).
* **Reasoning Effort Control:** Tune model depth (`low`, `medium`, `high`) directly from Settings.
* **5-Stage Interactive Onboarding ([`setup_wizard.py`](./heynova/setup_wizard.py)):** Automatically scans system RAM, free disk space, and GPU VRAM, installs local Ollama models in one click, provides a 22-bar live microphone level meter, and previews Notch Looks & voices before first launch.

### 3. Deep Research, Canvas Studio & X-Ray Screen Coach
* **Deep Research Agent ([`deep_research.py`](./heynova/deep_research.py)):** Plans multi-query research, gathers web sources, synthesizes structured citations, and compiles clean reports.
* **Canvas Studio ([`canvas_studio.py`](./heynova/canvas_studio.py)):** Interactive side-by-side workspace for live HTML/CSS/JS, Markdown, Python, and Mermaid artifacts with instant preview and iterative editing.
* **X-Ray Screen Coach ([`xray_coach.py`](./heynova/xray_coach.py)):** Real-time screen understanding and guided visual coaching over your active window.
* **10-Tab Productivity Dashboard ([`dashboard_ui.py`](./heynova/dashboard_ui.py)):** Manage Tasks, Notes, Habits, Memories, Chat History, Canvas, Deep Research, Automations, Atomic Undo Vault, and MCP/Skills in one unified interface.

### 4. Full-Duplex Jarvis Call Mode
* **Live Conversational Call ([`jarvis_call.py`](./heynova/jarvis_call.py)):** Enter continuous hands-free voice call mode with real-time VAD turn detection, instant barge-in interruption, and single-utterance deduplicated TTS playback.

### 5. Autonomous Computer Use, Browser CDP & Ghost Cursor
* **Observe &rarr; Plan &rarr; Act &rarr; Verify ([`computer_use.py`](./heynova/computer_use.py)):** Multi-step autonomous desktop & browser execution with built-in destructive-action guardrails (blocks accidental pay/send/delete actions).
* **Chrome / Edge DevTools Protocol ([`browser_cdp.py`](./heynova/browser_cdp.py)):** Live DOM inspection, element clicking, input filling, scrolling, and multi-tab control directly inside Chrome or Microsoft Edge.
* **Windows UI Automation & Ghost Cursor ([`uia_tools.py`](./heynova/uia_tools.py), [`live_visuals.py`](./heynova/live_visuals.py)):** Smooth animated Ghost Cursor trajectories, spotlight rings, and Doing/Not-Doing HUD overlays.

### 6. Meeting Copilot, Second-Brain RAG & Pocket Remote
* **Real-Time Meeting & Lecture Copilot ([`meeting_copilot.py`](./heynova/meeting_copilot.py)):** Captures system loopback + microphone audio for rolling transcription, live Q&A, and action-item extraction.
* **Local Second-Brain Semantic RAG ([`rag_brain.py`](./heynova/rag_brain.py)):** Fast semantic search across your local PC files, Notes, Memories, Chat History, and Clipboard History.
* **Pocket Remote ([`pocket_remote.py`](./heynova/pocket_remote.py)):** Pair your phone over local Wi-Fi via **QR / PIN** to send remote commands, beam notes, or control presentation slides.
* **Atomic Undo Vault & Event Automations ([`undo_vault.py`](./heynova/undo_vault.py), [`automations.py`](./heynova/automations.py)):** Safe reversible file operations and batch renames, plus schedule, folder-watcher, app-launch, and battery-trigger automations.
* **MCP Client, MCP Server & Outlook COM ([`mcp_client.py`](./heynova/mcp_client.py), [`mcp_server.py`](./heynova/mcp_server.py)):** Connect external stdio/HTTP Model Context Protocol servers, integrate Windows Outlook COM, or expose HeyNova tools over JSON-RPC 2.0.

### 7. Tool Ecosystem (152+ Tools)
HeyNova's [`agent.py`](./heynova/agent.py) orchestrates **152+ tools** across modular suites:
* **System & Window Control:** [`pc_tools.py`](./heynova/pc_tools.py), [`win_target.py`](./heynova/win_target.py), [`startup.py`](./heynova/startup.py)
* **Office & Document Studio:** [`office_tools.py`](./heynova/office_tools.py) (16:9 `.pptx` PowerPoint decks, formula-backed `.xlsx` Excel workbooks, `.docx` Word docs, Images &rarr; PDF)
* **Developer & Coding Suite:** [`coding_tools.py`](./heynova/coding_tools.py)
* **Extended Action Packs:** [`apex_tools.py`](./heynova/apex_tools.py), [`mega_tools.py`](./heynova/mega_tools.py), [`hyper_tools.py`](./heynova/hyper_tools.py), [`ultra_tools.py`](./heynova/ultra_tools.py), [`beast_tools.py`](./heynova/beast_tools.py), [`pro_tools.py`](./heynova/pro_tools.py), [`super_tools.py`](./heynova/super_tools.py), [`skills.py`](./heynova/skills.py)
* **Media, Focus & Stealth Teleprompter:** [`music_player.py`](./heynova/music_player.py), [`media.py`](./heynova/media.py) (synced lyrics, Rain/Brown/Pink/Ocean procedural soundscapes, Focus Timer, Stealth Capture-Excluded Teleprompter via `SetWindowDisplayAffinity`)

### 8. Multilingual Voice & Live Word Sync
* **16+ Languages:** **English**, **हिन्दी (Hindi)**, **日本語 (Japanese)**, **Español**, **Français**, **Deutsch**, **한국어**, **中文**, **العربية**, **Português**, **Русский**, **Italiano**, **বাংলা**, **தமிழ்**, **తెలుగు**, **मराठी**, plus **Auto-Detect**.
* **Voice &rarr; Microsoft Word Live Sync ([`word_live.py`](./heynova/word_live.py)):** Say *"...and write these lines in Word"* (or Hindi/Japanese/Spanish/French equivalents) to stream generated text live into Microsoft Word synchronized with spoken TTS.

### 9. Built-In GitHub Releases Auto-Updater
* **Automatic & On-Demand Updates ([`updater.py`](./heynova/updater.py)):** Checks `Tanjiro-77/heynova` GitHub Releases automatically in the background (throttled to every 24h on startup when enabled).
* **Multiple Entry Points:** Check manually anytime from the **System Tray** (`Check for Updates...`), **System Check** dialog, or by saying **`"check for updates"`**.
* **Smart Installer Selection:** Automatically picks the matching Windows edition (`User-Setup` vs standard `Setup` vs `Lite-Setup` vs `Portable`), displays release notes, downloads with live progress, and launches the installer cleanly.

---

## Global Hotkeys & Voice Triggers

| Trigger / Hotkey | Action |
| :--- | :--- |
| **`Ctrl + Alt + Space`** | Activate Ask / Voice Command |
| **`Ctrl + Alt + D`** | Dictate cleanly into your active text field |
| **`Ctrl + Alt + W`** | AI Write or Rewrite selected text |
| **`Ctrl + Alt + K`** | Open Spotlight inline Type Bar inside the notch |
| **`Ctrl + Alt + V`** | Magic Paste |
| **`"Hey Nova"`** | Hands-free wake word activation |
| **`"Check for updates"`** | Check GitHub Releases for a newer version |

---

## Local-First Privacy & Legal

All personal data stays locally on your device inside **`%LOCALAPPDATA%\HeyNova\`** on Windows (or `~/.local/share/HeyNova/` on Linux):
* `heynova.db` &mdash; Local SQLite WAL database for memories, chat history, tasks, notes, reminders, habits, snippets, custom dictionary, clipboard log, and app aliases.
* `config.json` &mdash; Preferences, language selection, API keys, hotkeys, auto-update toggle, and Notch Look settings.

> Upgrading or reinstalling HeyNova preserves `%LOCALAPPDATA%\HeyNova\` intact. Full terms are documented in [`docs/EULA.md`](./docs/EULA.md) and [`docs/PRIVACY.md`](./docs/PRIVACY.md).

---

## Installation & All 9 Editions

HeyNova builds **9 cross-platform packages** via [`.github/workflows/build-all.yml`](./.github/workflows/build-all.yml):

| # | Platform | Package |
| :-: | :--- | :--- |
| 1 | Windows | `HeyNova-Setup-2.0.0.exe` *(Standard Admin Installer)* |
| 2 | Windows | `HeyNova-User-Setup-2.0.0.exe` *(No-Admin User Installer)* |
| 3 | Windows | `HeyNova-Lite-Setup-2.0.0.exe` *(Low-End Lite Installer)* |
| 4 | Windows | `HeyNova-2.0.0-Win64-Portable.zip` *(Portable Full Edition)* |
| 5 | Windows | `HeyNova-2.0.0-Win64-Lite-Portable.zip` *(Portable Lite Edition)* |
| 6 | macOS | `HeyNova-2.0.0-macOS-AppleSilicon.dmg` |
| 7 | macOS | `HeyNova-2.0.0-macOS-Intel.dmg` |
| 8 | Linux | `HeyNova-2.0.0-x86_64.AppImage` |
| 9 | Linux | `HeyNova-2.0.0-amd64.deb` |

### Run from Source (Development)

```powershell
git clone https://github.com/Tanjiro-77/heynova.git
cd heynova
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m heynova.app
```

---

## Building from Source & Native Security Builds

### Windows Executables & Installers
Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) once (`winget install JRSoftware.InnoSetup`) to compile `.exe` setup installers locally:

```powershell
# 1. Most Secure Source Protection (Nuitka native C++ binary + Inno Setup):
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1 -Native

# 2. Native Nuitka .exe only (dist\HeyNova\HeyNova.exe):
.venv\Scripts\python.exe scripts\build_exe.py --nuitka

# 3. Standard PyInstaller + Inno Setup installer:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1

# 4. Build all 5 Windows packages (Standard, User, Lite, Portable ZIPs):
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1 -BuildAll
```

### Build All 9 Editions Automatically (CI / GitHub Releases)
Push a version tag to trigger [`.github/workflows/build-all.yml`](./.github/workflows/build-all.yml) across Windows, macOS (`arm64` & `x64`), and Ubuntu runners and attach all 9 packages to a GitHub Release:

```powershell
git tag v2.0.1
git push origin v2.0.1
```

### Code Signing (Eliminating Windows SmartScreen Warnings)
To remove `"Unknown Publisher"` warnings for end users, sign `dist\HeyNova\HeyNova.exe` and the Inno Setup installer `.exe` with a publicly trusted Authenticode certificate (e.g., **Microsoft Azure Trusted Signing**, an **OV/EV Code Signing Certificate**, or **SignPath Foundation** for open-source projects):

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a "dist\HeyNova\HeyNova.exe"
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a "dist\installer\*.exe"
```

---

## 3D Showcase Website (`website/`)

Live at **[https://heynova-website.vercel.app/](https://heynova-website.vercel.app/)**

The [`website/`](./website) directory is a 5-page **Three.js WebGL 3D** product showcase (`index.html`, `features.html`, `commands.html`, `creator.html`, `download.html`):
* Interactive 360&deg; 3D Notch & Dynamic Island configurator (9 chassis themes, 8 eye colors, 6 outfits, 9 states, cursor-tracking eyes)
* 3D 5-Layer Architecture Stack, Creator Constellation & Download Core
* Multilingual Voice &rarr; Word Live Simulator & Web Audio Soundscapes

```powershell
cd website
python -m http.server 3000
# Deploy to Vercel:
npx vercel --prod
```

---

## 60 FPS Launch Video (`video/`)

The [`video/`](./video) workspace contains a **Remotion** (`1920x1080`, `60 FPS`, `1800 frames` / `30s`) Liquid Glass launch film closing with an **About the Developer** spotlight for **Arnav Khari**:

```powershell
cd video
npm install
npx remotion studio src/index.ts
npx remotion render src/index.ts HeyNovaShowcase out/HeyNova-v2.0.0-LiquidGlass-60fps.mp4
```

---

## Project Architecture

```text
HeyNova/
├── heynova/                  # Core application package (53 modules)
│   ├── app.py                # Main controller, hotkeys, media loop, tray & updater hooks
│   ├── pill.py               # 60 FPS Liquid-Glass Dynamic Notch, 58 OLED emotions & Look Studio
│   ├── theme.py              # Glassmorphism palettes, DPI-safe rounded window & dialog theming
│   ├── config.py             # Config dataclass, paths & multi-language definitions
│   ├── updater.py            # GitHub Releases auto-updater, progress downloader & UpdateDialog
│   ├── agent.py              # 152+ tool schema & multi-provider tool-calling loop
│   ├── commands.py           # Deterministic voice/text router, Word sync & update commands
│   ├── llm.py                # Multi-provider BYOK router (Gemini/OpenAI/Claude/Groq/Ollama)
│   ├── deep_research.py      # Multi-step cited Deep Research engine
│   ├── canvas_studio.py      # Interactive side-by-side Canvas artifact workspace
│   ├── xray_coach.py         # Real-time X-Ray screen coaching & OCR guidance
│   ├── jarvis_call.py        # Full-duplex continuous voice call mode with barge-in
│   ├── computer_use.py       # Autonomous Observe -> Plan -> Act -> Verify engine
│   ├── browser_cdp.py        # Chrome/Edge DevTools Protocol (CDP) DOM automation
│   ├── uia_tools.py          # Windows UI Automation & destructive-action guardrails
│   ├── live_visuals.py       # Ghost Cursor trajectory & HUD spotlight overlays
│   ├── meeting_copilot.py    # Rolling meeting transcription, Q&A & action items
│   ├── rag_brain.py          # Local Second-Brain semantic RAG search
│   ├── pocket_remote.py      # QR/PIN mobile Wi-Fi companion & slide clicker
│   ├── undo_vault.py         # Atomic file rollback & batch-rename safety vault
│   ├── automations.py        # Scheduled & folder/battery/app event automations
│   ├── mcp_client.py         # stdio/HTTP MCP client + Windows Outlook COM connectors
│   ├── mcp_server.py         # JSON-RPC 2.0 stdio MCP server
│   ├── dashboard_ui.py       # 10-tab workspace (Tasks, Notes, Habits, Memories, Canvas, etc.)
│   ├── settings_ui.py        # Settings, System Check & local AI helper dialogs
│   ├── setup_wizard.py       # 5-stage 60 FPS interactive onboarding & hardware scan
│   ├── storage.py            # Local SQLite WAL storage manager
│   ├── voice.py / stt.py / vad.py / dictation.py / audio.py / word_live.py
│   └── *_tools.py            # PC, Office, Coding, Apex, Mega, Hyper, Ultra, Beast, Pro, Super & Skills
├── installer/HeyNova.iss     # Upgrade-safe Inno Setup installer script (v2.0.0)
├── scripts/                  # build_exe.py, build_installer.ps1, build_macos.sh, build_linux.sh
├── .github/workflows/        # GitHub Actions CI building all 9 editions
├── website/                  # Three.js 3D interactive multi-page Vercel showcase
├── video/                    # Remotion 30s 60 FPS Liquid Glass launch video project
├── docs/                     # EULA (.md/.txt) & Privacy Policy (.md/.txt)
└── requirements.txt
```

---

## Creator

<table>
  <tr>
    <td width="130">
      <img src="./website/assets/developer-photo.png" alt="Arnav Khari" width="120" style="border-radius: 16px;" />
    </td>
    <td>
      <h3>Arnav Khari</h3>
      <p>Creator &amp; Lead Developer of <strong>HeyNova</strong>.</p>
      <p>Designing fast, private, expressive desktop AI companions for Windows, macOS &amp; Linux.</p>
    </td>
  </tr>
</table>

See [`docs/EULA.md`](./docs/EULA.md) and [`docs/PRIVACY.md`](./docs/PRIVACY.md) for license and privacy details.
