<div align="center">

<img src="./logo.png" alt="HeyNova Logo" width="110" />

# HeyNova

**The expressive, multilingual Windows AI assistant that lives in your top notch.**

[![Version](https://img.shields.io/badge/version-v1.2.3-38bdf8?style=for-the-badge)](https://github.com/Tanjiro-77/heynova)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0ea5e9?style=for-the-badge)](#installation)
[![Languages](https://img.shields.io/badge/languages-16%2B%20Supported-a855f7?style=for-the-badge)](#multilingual-voice--live-word-sync)
[![Privacy](https://img.shields.io/badge/privacy-100%25%20Local%20Storage-10b981?style=for-the-badge)](#local-first-privacy)

Built by **[Arnav Khari](#creator)**

</div>

---

## Why HeyNova?

HeyNova turns the top edge of your Windows screen into a living **60 FPS Dynamic Notch** (or detachable floating Island) that listens, thinks, speaks, writes live inside Microsoft Word, builds Office documents, controls Windows apps, and keeps your personal memories privately on your own PC.

---

## Signature Highlights

### 5-Stage Interactive Onboarding & Branded Windows Setup
* **Live Interactive Showcase (`setup_wizard.py`):** 60 FPS cross-fade onboarding with a clickable 5-stage stepper bar and 7 interactive Notch capability pills (*Meet Nova*, *Smart Peek*, *Float Pill*, *Voice*, *Office & Code*, *Live Music*, *Dictate*).
* **Live Notch & Voice Personalization:** Preview **Notch** vs **Dynamic Island**, 9 body colors, and 5 glowing eye colors in real time, choose how Nova addresses you (*No Title* / *Sir* / *Ma'am*), pick from 16+ languages, and test spoken voice samples.
* **Real-Time Microphone Studio & Privacy Gate:** 22-bar live `sounddevice` input visualizer with signal detection check, wake-word & Windows startup toggles, and interactive Terms & Privacy notice.
* **Smart PC-Aware AI Brain Setup:** Visual mode selector (*Hybrid Zero-Limit*, *100% Local Offline*, *Gemini Cloud Only*) with automatic RAM/Disk/GPU detection, 1-click Ollama + model installer, multi-key Gemini rotation, and latency-timed connection tester.
* **First-Launch Notch Handoff:** Completing setup immediately docks HeyNova at the top of your screen with a spoken & visual welcome card.

### Dynamic Notch HUD, Standby Mode, Searchable Dashboard & Customizer
* **Expressive Living Eyes & Standby Sleep:** Smooth cursor-tracking eyes, serene upper-eyelid blinks & single-eye winks, status pill badge (`READY` / `LISTENING` / `THINKING` / `SPEAKING`), **Standby sleep mode** with instant `"Hey Nova"` wake-word recovery, 1-click quick-action chips, `↑/↓` Spotlight Type Bar command history, copy feedback, and hover-pause reply drawer.
* **Searchable Dashboard (HeyNova Hub):** Filter across **Tasks**, **Notes**, **Habits**, **Routines**, **Snippets**, **Memories**, **Chat History**, and **Clipboard Log** with live count pills and inline toggle/complete/delete controls.
* **Right-Click Menu Grid & Look Panel:** Open the 13-tile quick launcher or customize **Shape** (`Notch` / `Island`), **Colour** (9 dark themes), **Eyes** (5 glowing colors), **Song bar** (`Wave`, `Line`, `Pixels`, `Bars`, `Spark`, `Hearts`), **In the bar** (`Bars`, `Dots`, `Off`), and **Behind music** (`Album colours`, `Plain`).

### Hybrid Unlimited AI Engine (Local Ollama + Multi-Key Gemini)
* **Hardware-Aware Setup:** Automatically checks RAM, free disk space, and NVIDIA GPU VRAM during setup/Settings and recommends the best local Ollama model for your PC (or seamlessly defaults to Gemini on lightweight laptops).
* **Zero-Limit Automatic Fallback:** Rotates across multiple Gemini API keys and models automatically, and falls back smoothly to local **Ollama / OpenAI-compatible** models + local **ONNX ASR** speech recognition if cloud quotas run out.
* **Full Tool Calling Everywhere:** All 120+ PC, Office, Coding, and Utility tools work identically across both Google Gemini and local AI models.

### Multilingual Voice & Live Word Sync
* **16+ Languages:** Speak or type in **English**, **हिन्दी (Hindi)**, **日本語 (Japanese)**, **Español**, **Français**, **Deutsch**, **한국어**, **中文**, **العربية**, **Português**, **Русский**, **Italiano**, **বাংলা**, **தமிழ்**, **తెలుగు**, **मराठी**, or **Auto-Detect**.
* **Voice → Microsoft Word Live Typing:** End any question or prompt with `"...and write these lines in Word"` (or Hindi/Japanese equivalents) and watch Nova stream every word into Microsoft Word in real time synced to its voice playback.

### Full Windows, Office, Dev & Apex Power Tools
* **Office Studio:** Generate styled 16:9 PowerPoint decks (`.pptx`), multi-sheet Excel workbooks with real formulas (`.xlsx`), Word docs (`.docx`), PDFs, and **Images → Multi-Page PDF**.
* **Media, Focus & Audio Memos:** Play in-app music with 3-line synced lyrics, procedural **Rain**, **Brown**, **Pink**, and **Ocean** focus soundscapes alongside Focus Timer & Stopwatch, or record `.wav` voice memos right to Desktop.
* **Apex System & Dev Tools:** Personal **Daily Briefing** (tasks + reminders + weather + news), multi-drive **Disk Analyzer**, **Bluetooth** & **Windows Services** inspector, detailed **Battery Health**, screen/image **HEX Color Palette** extractor, deterministic **Clipboard Transforms**, **File Checksums** (MD5/SHA-1/SHA-256), **Website & REST API tester**, **Confirmed TCP Port Killer**, Git inspection, Wi-Fi password & QR generator, OCR screen reader, expense tracker, habits, and journal.
* **Private Stealth Teleprompter:** Capture-excluded script teleprompter (`SetWindowDisplayAffinity`) invisible during screen shares and recordings.
* **Custom Spoken Shortcuts:** Add your own quick **Your sites** and **App names** from the right-click Menu and open them anytime by voice (`"open <name>"`).

---

## Global Hotkeys

| Hotkey | Action |
| :--- | :--- |
| **`Ctrl + Alt + Space`** | Ask / Voice Command |
| **`Ctrl + Alt + D`** | Voice Dictate cleanly into your active app |
| **`Ctrl + Alt + W`** | AI Write or Rewrite selected text |
| **`Ctrl + Alt + K`** | Open Spotlight inline Type Bar inside the notch |
| **`"Hey Nova"`** | Hands-free wake word activation |

---

## Local-First Privacy

All personal user data lives exclusively inside **`%LOCALAPPDATA%\HeyNova\`** on your PC:
* `heynova.db` — SQLite WAL storage for memories, chat history, tasks, notes, reminders, habits, snippets, custom dictionary, clipboard log, custom sites, and app aliases.
* `config.json` — Preferences, language selection, hotkeys, and Notch Look customizations.

> Upgrading or reinstalling HeyNova with `HeyNova-Setup-1.2.3.exe` cleanly removes previous program binaries while **keeping `%LOCALAPPDATA%\HeyNova\` completely intact**.

---

## Installation

### End-Users (One-Click Windows Setup)
1. Download and run **`HeyNova-Setup-1.2.3.exe`** (branded Inno Setup installer that safely preserves user data on upgrades).
2. Complete the **5-stage interactive setup wizard** — preview your Notch/Island look, test your microphone live, and auto-configure Local Ollama or Gemini AI.
3. Press **`Win`**, type **`HeyNova`**, and press Enter anytime (or say **`"Hey Nova"`**).

### Preview Setup Wizard from Source
```powershell
.\.venv\Scripts\python.exe -m heynova.app --setup
```

### Run from Source (Development)
```powershell
git clone https://github.com/Tanjiro-77/heynova.git
cd heynova
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m heynova.app
```

### Build Protected Standalone Installer (`v1.2.3`)
Requires [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`). For `-Native` Nuitka builds, Visual Studio Build Tools with C++ & VC++ Redistributable CRT DLLs must also be installed.
```powershell
# Hardened PyInstaller single-file binary + Inno Setup installer:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1

# OR Native C/C++ compiled binary via Nuitka + Inno Setup installer:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1 -Native
```
Outputs: `dist\HeyNova\HeyNova.exe` and `dist\installer\HeyNova-Setup-1.2.3.exe`

---

## Showcase Website (Vercel Ready)

The [`website/`](./website) folder contains a 5-page interactive showcase (`index.html`, `features.html`, `commands.html`, `creator.html`, `download.html`) featuring a live cursor-tracking Dynamic Notch simulator, real Web Audio focus soundscapes, and a Voice → Word typing preview.

```powershell
cd website
npx vercel --prod
```

---

## Project Structure

```text
HeyNova/
├── heynova/               # Core Windows application package (PySide6, Voice, LLM, Tools)
│   ├── app.py             # Main controller, hotkeys, media loop & tray integration
│   ├── pill.py            # 60 FPS Dynamic Notch, Menu grid & Look customizer
│   ├── dashboard_ui.py    # Searchable Tasks, Notes, Habits, Memories & History UI
│   ├── settings_ui.py     # Preferences dialog, AI Engine & System Check
│   ├── setup_wizard.py    # First-run onboarding & PC-aware Ollama/Gemini setup
│   ├── menu_dialogs.py    # Interactive dialogs for What Nova Can Do, Sites, Apps, Guide & Privacy
│   ├── llm.py             # Hybrid AI router, key/model rotation & Ollama installer
│   ├── agent.py           # 123-tool schema & Gemini/OpenAI tool-calling loop
│   ├── commands.py        # Instant zero-latency voice/text router & live Word sync
│   ├── storage.py         # Local SQLite WAL storage manager
│   └── *_tools.py         # PC, Office, Coding, Mega, Hyper, Ultra & Apex power tools
├── installer/HeyNova.iss  # Inno Setup installer script (upgrade-safe, preserves user data)
├── scripts/               # Build & packaging automation (PyInstaller / Nuitka + VC CRT + ISCC)
├── website/               # Multi-page Vercel-ready showcase site
├── docs/                  # EULA (.md/.txt) & Privacy (.md/.txt) documentation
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
      <p>Designing fast, private, expressive desktop AI companions for Windows.</p>
    </td>
  </tr>
</table>

See [`docs/EULA.md`](./docs/EULA.md) and [`docs/PRIVACY.md`](./docs/PRIVACY.md) for license and privacy details.
