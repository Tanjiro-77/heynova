<div align="center">

<img src="./logo.png" alt="HeyNova Logo" width="118" />

# HeyNova v2.0.0

**The expressive, multilingual 3D-inspired AI desktop assistant that lives in your notch.**

[![Version](https://img.shields.io/badge/version-v2.0.0-22e8ff?style=for-the-badge)](https://github.com/Tanjiro-77/heynova)
[![Website](https://img.shields.io/badge/website-heynova--website.vercel.app-000000?style=for-the-badge&logo=vercel)](https://heynova-website.vercel.app/)
[![Platforms](https://img.shields.io/badge/platforms-Windows%20%E2%80%A2%20macOS%20%E2%80%A2%20Linux-0ea5e9?style=for-the-badge)](#installation--all-9-editions)
[![Tools](https://img.shields.io/badge/tools-152%2B%20OS%20%26%20Office%20Tools-818cf8?style=for-the-badge)](#what-makes-v200-special)
[![Languages](https://img.shields.io/badge/languages-16%2B%20Supported-a855f7?style=for-the-badge)](#multilingual-voice--live-word-sync)
[![Privacy](https://img.shields.io/badge/privacy-100%25%20Local%20Storage-10b981?style=for-the-badge)](#local-first-privacy)

**[Live 3D Website](https://heynova-website.vercel.app/)** &bull; Built by **[Arnav Khari](#creator)**

</div>

---

## Why HeyNova?

HeyNova turns the top edge of your screen into a living **60 FPS Cozmo/OLED Dynamic Notch** (or detachable floating **Dynamic Island**) that tracks your cursor, reacts with **58 expressive emotions**, listens & speaks in **16+ languages**, streams answers live into **Microsoft Word**, generates styled **PowerPoint / Excel / PDF** files, automates apps & browsers via **Autonomous Computer Use + Browser CDP**, captures meetings with **Meeting Copilot**, searches your PC with **Local Second-Brain Semantic RAG**, and keeps every memory privately on your own machine.

---

## What Makes v2.0.0 Special

### Living Cozmo OLED Notch, 58 Emotions & Look Studio
* **60 FPS QPainter OLED Face (`pill.py`):** Glowing rounded Cozmo-style block eyes with phosphor halos, natural upper-eyelid blinks, single-eye winks, cursor tracking, and a **head-patting gesture** (move cursor back & forth across the notch for heart eyes & particles).
* **58 Built-In Expressions & 9 Outfits:** Reacts with `love`, `singing`, `dancing`, `celebrate`, `sleepy`, `idea`, `hacker`, `fire`, `magic`, and more &mdash; plus wearable outfits (`headphones`, `shades`, `glasses`, `bow`, `cat_ears`, `crown`, `halo`, `party_hat`) and seasonal looks.
* **Live Look Customizer & Menu Grid:** Toggle **Notch vs Dynamic Island**, **9 chassis themes**, **8 glowing eye swatches**, **6 song-bar visualizers** (`Wave`, `Line`, `Pixels`, `Bars`, `Spark`, `Hearts`), **Standby sleep** (`"Hey Nova"` wake recovery), and the 13-tile quick launcher.

### Autonomous Computer Use, Browser CDP & Live Ghost Cursor
* **Observe &rarr; Plan &rarr; Act &rarr; Verify (`computer_use.py`):** Multi-step autonomous desktop & browser execution with built-in destructive-action guardrails (blocks unsafe pay/send/delete clicks).
* **Chrome / Edge DevTools Protocol (`browser_cdp.py`):** Live DOM reading, element clicking, input filling, scrolling, and multi-tab control directly in Chrome or Microsoft Edge.
* **Windows UI Automation & Live Visuals (`uia_tools.py`, `live_visuals.py`):** Smooth Ghost Cursor trajectories, visual spotlight rings, and Doing/Not-Doing HUD overlays.

### Meeting Copilot, Second-Brain RAG & Pocket Remote
* **Real-Time Meeting & Lecture Copilot (`meeting_copilot.py`):** Loopback + mic audio capture with rolling transcription, live Q&A, and action-item extraction.
* **Local Second-Brain Semantic RAG (`rag_brain.py`):** Fast semantic vector search across local PC files, Notes, Memories, Chat History, and Clipboard History.
* **Pocket Remote (`pocket_remote.py`):** Pair your phone over local Wi-Fi via **QR / PIN** to send remote voice/text commands, beam notes, or act as a presentation slide clicker.
* **Atomic Undo Vault & Automations (`undo_vault.py`, `automations.py`):** Reversible file edits, batch renames, folder cleanup rollbacks, plus event-driven schedule, folder-watcher, app-launch, and battery automations.
* **MCP Client, MCP Server & Outlook COM (`mcp_client.py`, `mcp_server.py`):** Connect external stdio/HTTP MCP servers, read/send via Windows Outlook COM, or expose HeyNova tasks, notes & memories over stdio JSON-RPC 2.0.

### Hybrid Unlimited AI Engine (Local Ollama + Multi-Key Gemini)
* **5-Stage Interactive Onboarding (`setup_wizard.py`):** Scans your RAM, free disk space, and NVIDIA GPU VRAM automatically, installs local **Ollama** models in 1 click, provides a 22-bar live microphone level meter, and lets you test Notch Look & voice samples before launching.
* **Zero-Limit Fallback:** Automatically rotates across multiple Gemini API keys and models, and falls back smoothly to local **Ollama / OpenAI-compatible** models + local **ONNX Parakeet ASR** & **Silero VAD**.
* **152 Tools Everywhere (`agent.py`):** All 152 PC, Office, Coding, Browser CDP, UIA, RAG, Apex, Mega, Hyper, Ultra, Beast & Pro tools work seamlessly across both Gemini and local AI models.

### Multilingual Voice & Live Word Sync
* **16+ Languages:** Speak or type in **English**, **हिन्दी (Hindi)**, **日本語 (Japanese)**, **Español**, **Français**, **Deutsch**, **한국어**, **中文**, **العربية**, **Português**, **Русский**, **Italiano**, **বাংলা**, **தமிழ்**, **తెలుగు**, **मराठी**, or **Auto-Detect**.
* **Voice &rarr; Microsoft Word Live Typing (`word_live.py`):** End any question with `"...and write these lines in Word"` (or Hindi/Japanese/Spanish/French equivalents) to stream words live into Microsoft Word synced to spoken TTS audio.

### Office Studio, Media, Focus & Stealth Teleprompter
* **Office & File Power Suite:** Styled 16:9 PowerPoint decks (`.pptx`), multi-sheet Excel workbooks with real formulas (`.xlsx`), Word docs (`.docx`), **Images &rarr; Multi-Page PDF**, expense logs, habits, and Downloads organization.
* **Music Player & Procedural Soundscapes:** In-app music playback with 3-line synced lyrics alongside synthesized **Rain**, **Brown**, **Pink**, and **Ocean** focus noise, Focus Timer, Stopwatch, and `.wav` Desktop voice memos.
* **Private Stealth Teleprompter:** Capture-excluded script overlay (`SetWindowDisplayAffinity`) invisible during Zoom, Meet, Teams, and OBS screen recordings.

---

## Global Hotkeys

| Hotkey | Action |
| :--- | :--- |
| **`Ctrl + Alt + Space`** | Ask / Voice Command |
| **`Ctrl + Alt + D`** | Voice Dictate cleanly into your active app |
| **`Ctrl + Alt + W`** | AI Write or Rewrite selected text |
| **`Ctrl + Alt + K`** | Open Spotlight inline Type Bar inside the notch |
| **`Ctrl + Alt + V`** | Magic Paste |
| **`"Hey Nova"`** | Hands-free wake word activation |

---

## Local-First Privacy

All personal user data lives exclusively inside **`%LOCALAPPDATA%\HeyNova\`** on Windows (or `~/.local/share/HeyNova/` on Linux):
* `heynova.db` &mdash; SQLite WAL storage for memories, chat history, tasks, notes, reminders, habits, snippets, custom dictionary, clipboard log, custom sites, and app aliases.
* `config.json` &mdash; Preferences, language selection, hotkeys, and Notch Look customizations.

> Upgrading or reinstalling HeyNova with `HeyNova-Setup-2.0.0.exe` cleanly updates program binaries while **preserving `%LOCALAPPDATA%\HeyNova\` completely intact**.

---

## Installation & All 9 Editions

HeyNova builds **9 cross-platform release packages** automatically via [`.github/workflows/build-all.yml`](./.github/workflows/build-all.yml):
1. **Windows Standard Installer** (`HeyNova-Setup-2.0.0.exe`)
2. **Windows No-Admin User Installer** (`HeyNova-User-Setup-2.0.0.exe`)
3. **Windows Lite Installer** (`HeyNova-Lite-Setup-2.0.0.exe`)
4. **Windows Portable ZIP** (`HeyNova-2.0.0-Win64-Portable.zip`)
5. **Windows Lite Portable ZIP** (`HeyNova-2.0.0-Win64-Lite-Portable.zip`)
6. **macOS Apple Silicon DMG** (`HeyNova-2.0.0-macOS-AppleSilicon.dmg`)
7. **macOS Intel DMG** (`HeyNova-2.0.0-macOS-Intel.dmg`)
8. **Linux Universal AppImage** (`HeyNova-2.0.0-x86_64.AppImage`)
9. **Linux Debian/Ubuntu Package** (`HeyNova-2.0.0-amd64.deb`)

### Run from Source (Development)
```powershell
git clone https://github.com/Tanjiro-77/heynova.git
cd heynova
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m heynova.app
```

### Build Windows Installers (`v2.0.0`)
Requires [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`).
```powershell
# Standard PyInstaller + Inno Setup installer:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1

# Build all 5 Windows editions (Standard, User, Lite, Portable ZIPs):
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1 -BuildAll

# Native C/C++ compiled binary via Nuitka + Inno Setup:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1 -Native
```

---

## 3D Showcase Website (`website/`)

Live at **[https://heynova-website.vercel.app/](https://heynova-website.vercel.app/)**

The [`website/`](./website) directory is a 5-page **Three.js WebGL 3D** product showcase (`index.html`, `features.html`, `commands.html`, `creator.html`, `download.html`):
* **Interactive 3D Notch & Dynamic Island Stage:** Drag to orbit 360&deg;, customize 9 chassis finishes, 8 eye glow colors, 6 3D outfits, 9 live states, and cursor-tracking Cozmo OLED eyes.
* **3D 5-Layer Architecture Stack, Creator Constellation & Download Core** across subpages.
* **Multilingual Voice &rarr; Word Live Simulator** and **Web Audio Procedural Soundscapes**.

```powershell
cd website
python -m http.server 3000
# Deploy to Vercel:
npx vercel --prod
```

---

## 30s 60 FPS Liquid Glass Video (`video/`)

The [`video/`](./video) workspace contains a **Remotion** (`1920x1080`, `60 FPS`, `1800 frames` / `30s`) Liquid Glass launch film showcasing HeyNova v2.0.0 and closing with an **About the Developer** spotlight for **Arnav Khari**.

```powershell
cd video
npm install

# Open interactive Remotion Studio preview:
npx remotion studio src/index.ts

# Bundle Remotion project:
npx remotion bundle src/index.ts

# Render final 30s 60 FPS MP4 video:
npx remotion render src/index.ts HeyNovaShowcase out/HeyNova-v2.0.0-LiquidGlass-60fps.mp4
```

---

## Project Structure

```text
HeyNova/
├── heynova/                  # Core application package (PySide6, Voice, LLM, Tools)
│   ├── app.py                # Main controller, hotkeys, media loop & tray integration
│   ├── pill.py               # 60 FPS Dynamic Notch, Cozmo OLED face (58 emotions) & Look panel
│   ├── agent.py              # 152-tool schema & Gemini/Ollama tool-calling loop
│   ├── commands.py           # Instant deterministic voice/text router & live Word sync
│   ├── computer_use.py       # Autonomous Observe -> Plan -> Act -> Verify engine
│   ├── browser_cdp.py        # Chrome/Edge DevTools Protocol (CDP) DOM automation
│   ├── uia_tools.py          # Windows UI Automation clicking & safety guardrails
│   ├── live_visuals.py       # Ghost Cursor trajectory & HUD spotlight overlays
│   ├── meeting_copilot.py    # Rolling meeting transcription, Q&A & action items
│   ├── rag_brain.py          # Local Second-Brain semantic RAG search
│   ├── pocket_remote.py      # QR/PIN mobile Wi-Fi companion & slide clicker
│   ├── undo_vault.py         # Atomic file rollback & batch-rename safety vault
│   ├── automations.py        # Scheduled & event-driven folder/battery/app watchers
│   ├── mcp_client.py         # stdio/HTTP MCP client + Windows Outlook COM connectors
│   ├── mcp_server.py         # JSON-RPC 2.0 stdio MCP server
│   ├── llm.py                # Hybrid AI router, key/model rotation & Ollama installer
│   ├── dashboard_ui.py       # Searchable Tasks, Notes, Habits, Memories & History UI
│   ├── setup_wizard.py       # 5-stage 60 FPS interactive onboarding & hardware scan
│   ├── storage.py            # Local SQLite WAL storage manager
│   └── *_tools.py            # PC, Office, Coding, Apex, Mega, Hyper, Ultra, Beast, Pro & Super tools
├── installer/HeyNova.iss     # Upgrade-safe Inno Setup installer script (v2.0.0)
├── scripts/                  # Windows (PyInstaller/Nuitka/ISCC), macOS (.dmg) & Linux (.AppImage/.deb) builders
├── .github/workflows/        # GitHub Actions CI building all 9 editions
├── website/                  # Three.js 3D interactive multi-page Vercel showcase
├── video/                    # Remotion 30s 60 FPS Liquid Glass launch video project
├── docs/                     # EULA (.md/.txt) & Privacy (.md/.txt) documentation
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
