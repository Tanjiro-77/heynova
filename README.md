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

### Dynamic Notch HUD & Right-Click Customizer
* **Expressive Living Eyes:** Smooth cursor-tracking eyes, serene upper-eyelid blinks & single-eye winks, violet thinking orbs, listening wave bars, lip-synced speaking mouth, and a cute `^ u ●` **"Nova is ready"** greeting.
* **Right-Click Menu Grid:** Right-click the notch anytime to open the 13-tile quick launcher (**History**, **New chat**, **Teleprompter**, **What Nova can do**, **Your sites**, **App names**, **Guide**, **System check**, **Privacy**, **Report a problem**, **Settings**, **Look**, and **Quit**).
* **In-Notch Look Panel:** Customize **Shape** (`Notch` / `Island`), **Colour** (9 dark themes), **Eyes** (5 glowing colors), **Song bar** (`Wave`, `Line`, `Pixels`, `Bars`, `Spark`, `Hearts`), **In the bar** (`Bars`, `Dots`, `Off`), and **Behind music** (`Album colours`, `Plain`).

### Multilingual Voice & Live Word Sync
* **16+ Languages:** Speak or type in **English**, **हिन्दी (Hindi)**, **日本語 (Japanese)**, **Español**, **Français**, **Deutsch**, **한국어**, **中文**, **العربية**, **Português**, **Русский**, **Italiano**, **বাংলা**, **தமிழ்**, **తెలుగు**, **मराठी**, or **Auto-Detect**.
* **Voice → Microsoft Word Live Typing:** End any question or prompt with `"...and write these lines in Word"` (or Hindi/Japanese equivalents) and watch Nova stream every word into Microsoft Word in real time synced to its voice playback.

### Full Windows, Office & Developer Copilot
* **Office Studio:** Generate styled 16:9 PowerPoint decks (`.pptx`), multi-sheet Excel workbooks with real formulas (`.xlsx`), and PDF/Word files on demand.
* **Music + Synced Lyrics & Focus Soundscapes:** Play music inside the notch with 3-line synced lyrics, or play zero-MP3 synthesized **Rain**, **Brown**, **Pink**, and **Ocean** focus audio alongside the built-in Focus Timer & Stopwatch.
* **Private Stealth Teleprompter:** Capture-excluded script teleprompter (`SetWindowDisplayAffinity`) invisible during screen shares and recordings.
* **Custom Spoken Shortcuts:** Add your own quick **Your sites** and **App names** from the right-click Menu and open them anytime by voice (`"open <name>"`).
* **System & Dev Power Tools:** Multi-file project scaffolding + test verification, Git inspection, TCP port finder, Wi-Fi password & QR generator, Windows power plans, OCR screen reader, expense tracker, habits, and journal.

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
1. Download and run **`HeyNova-Setup-1.2.3.exe`**.
2. Complete the installer wizard and pick your language & voice in the Welcome Tour.
3. Press **`Win`**, type **`HeyNova`**, and press Enter anytime.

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
Requires [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`):
```powershell
# Hardened PyInstaller single-file binary + Inno Setup installer:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1

# OR Native C/C++ compiled binary via Nuitka + Inno Setup installer:
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1 -Native
```
Installer output: `dist\installer\HeyNova-Setup-1.2.3.exe`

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
│   ├── menu_dialogs.py    # Interactive dialogs for What Nova Can Do, Sites, Apps, Guide, Privacy & Report
│   ├── commands.py        # Voice/text command router & live Word sync
│   ├── storage.py         # Local SQLite database manager
│   └── ...
├── installer/HeyNova.iss  # Inno Setup installer script (upgrade-safe, preserves user data)
├── scripts/               # Build & packaging automation (PyInstaller / Nuitka + ISCC)
├── website/               # Multi-page Vercel-ready showcase site
├── docs/                  # EULA & Privacy documentation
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
