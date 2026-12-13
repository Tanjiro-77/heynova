# HeyNova v3.0 — Principal Windows Systems Architecture & Master Blueprint

**Status:** Locked at Run 1 Baseline  
**Target Platform:** Strictly **Windows-only** (Windows 10 Build `19041` / 2004+ and Windows 11, x64)  
**Design Mandate:** Clean-room original implementation achieving 100% Stonic-class desktop AI UX & latency parity while surpassing Stonic AI through zero-subscription local/BYOK sovereignty, 3x–5x lighter memory footprint, hybrid dense+FTS5 memory, UIA/CDP-first automation, and full preservation of all 161 v2.0.0 tools and exclusives.

---

## 1. Architectural Shift: v2.0.0 -> v3.0

| Dimension | HeyNova v2.0.0 (Baseline) | HeyNova v3.0 (Target Architecture) |
| :--- | :--- | :--- |
| **OS Scope** | Cross-platform shims (`win`/`macOS`/`Linux`) | **Windows-only** (`sys.platform == "win32"`, Build `19041+` verified) |
| **Primary UI** | `pill.py` (4,758-line QPainter Dynamic Notch) | **Retire `pill.py` as primary UI** -> Stonic-style **Desktop Stage Window + Floating Presence Mini-Bar + System Tray** |
| **Audio & Voice** | Blocking `SpeechRecorder` -> batch STT -> full TTS | Persistent ring-buffered Silero `SpeechGate` + AEC + streaming STT + Smart Turn + first-sentence solo TTS |
| **Floor & Awareness** | Responds to all speech; `hide_in_fullscreen` only | `<for-me>` / `<quiet:aside>` conversational floor + Win32 foreground/display watch + WASAPI call-aware auto-hide |
| **Automation HUD** | Qt `VisualActionOverlay` (visible in screenshots) | Win32 `UpdateLayeredWindow` + `WDA_EXCLUDEFROMCAPTURE` Aura/Comet/Pill HUD + `WH_KEYBOARD_LL` physical-only `EscGuard` + `UserTookMouse` |
| **Memory** | Flat `heynova.db` + 256-d BLAKE2b hash RAG | SQLite FTS5 (`unicode61` + `trigram` + `skel`) + **real quantized ONNX dense embeddings** + `MEMORY.md` vault + `Soul` consolidation + `UndoVault` |
| **Security** | Plaintext API keys in `config.json` | Windows DPAPI (`CryptProtectData`) vault + `PreToolUse` AST/path safety firewall + optional SFace Face Lock |
| **Remote** | LAN-only `pocket_remote.py` (HTTP + QR) | Zero-account LAN QR + mobile PWA + **WebRTC (`aiortc`) live voice calling** + optional E2EE tunnel |
| **v2.0.0 Exclusives** | 161 tools, Meeting Copilot, Word Live, Office Suite, X-Ray, Canvas, Deep Research, Undo Vault, Automations, MCP | **100% Preserved & Integrated** into v3.0 Stage & Voice pipelines |

---

## 2. Frontend Host Assessment (Grounded in Local Environment Audit)

Inspected on this development workstation (`C:\HeyNova`):
* **Python Virtualenv (`.venv`):** Python `3.14.10` (64-bit MSVC `1944`)
* **Installed Qt / Web Packages:** `PySide6==6.12.0`, `PySide6_Addons==6.12.0`, `PySide6_Essentials==6.12.0`, `PySide6_Pdf==6.12.0.140`, **`PySide6_WebEngine==6.12.0.140`** (`Qt6WebEngineCore.dll`, `Qt6WebEngineWidgets.dll`, `QtWebEngineProcess.exe`, `QWebChannel` verified importable)
* **Not Installed in `.venv`:** `pywebview`, `webview2`, `pythonnet`
* **Installed Node Toolchain:** **Node.js `v26.13.0`**, **npm `12.2.3`**
* **Installed OS Web Runtime:** **Microsoft Edge WebView2 Runtime `159.0.4402.55`** (`C:\Program Files (x86)\Microsoft\EdgeWebView\Application`)
* **Packager:** **`Nuitka==4.4`** + **`PyInstaller==6.22.3`** + Inno Setup 6 (`installer/HeyNova.iss`). *(Note: `nuitka-crash-report.xml` documents an earlier MSVC `cl.exe` heap exhaustion `C1002` on `yt_dlp.extractor.lazy_extractors.c` in `--onefile` mode; `--standalone` + Inno Setup or `--lto=no`/module optimization avoids single-translation-unit memory spikes.)*

### Host Comparison: `PySide6_WebEngine` vs. Native Win32 Edge WebView2

| Criterion | Option A: `PySide6_WebEngine` (`QWebEngineView` + `QWebChannel`) | Option B: Native Win32 Edge WebView2 (`WebView2Loader.dll` + `ICoreWebView2`) |
| :--- | :--- | :--- |
| **Local Readiness** | **Ready today** — `PySide6_WebEngine==6.12.0.140` & `QWebChannel` are already installed & verified in `.venv` | **Not installed** — requires adding `pywebview` or custom C++/COM `WebView2Loader.dll` bindings |
| **React/Vite/Tailwind/WebGL2** | Full Chromium Blink engine, WebGL2, AudioWorklet, MediaPipe WASM, WebRTC | Full Edge Chromium engine, WebGL2, AudioWorklet, MediaPipe WASM, WebRTC |
| **Nuitka Compatibility** | First-party `--enable-plugin=pyside6` handles Qt plugins/resources/locales natively | Requires custom DLL bundling & COM apartment threading (`STA`) management |
| **Per-Pixel Transparency & DPI** | Native `QWidget` `WA_TranslucentBackground` + `QGuiApplication` Per-Monitor DPI v2 | `ICoreWebView2Controller2.DefaultBackgroundColor` transparency works, but child-HWND alpha & Win32 message loops add custom complexity |
| **Distribution Size** | Bundles `Qt6WebEngineCore.dll` (~150 MB) inside installer | Uses OS Edge WebView2 (`159.0.4402.55`), ~5 MB loader overhead |

### Final Decision (Locked)
* **UI Stack:** **React + TypeScript + Vite + Tailwind CSS + Custom WebGL2 / GLSL Shaders + Canvas2D** compiled by Node `v26.13.0` / npm `12.2.3` into `heynova/web_dist/`.
* **Desktop Host (Primary):** **`PySide6_WebEngine` (`QWebEngineView` + `QWebChannel` + custom `heynova-media://` `QWebEngineUrlSchemeHandler`)** inside `PySide6` frameless Windows surfaces, keeping 100% single-process Python/Nuitka cohesion with zero unverified COM bridges.
* **Win32 Escape Hatch (Intentional Separation):** Any overlay that **must** be invisible to agent screenshots (`WDA_EXCLUDEFROMCAPTURE` + `WS_EX_TRANSPARENT`) is rendered via **native Win32 `UpdateLayeredWindow`** (`ctypes` + `user32`/`gdi32` + NumPy/Pillow), *not* inside WebEngine/Chromium, preventing the black-window capture artifact observed in Electron/Chromium layered windows.

---

## 3. Clean-Room 12-Run Execution Architecture

1. **Run 1 — Baseline Audit, Blueprint Lock, Windows-Only CI & Crash/Logging Core:** `win_boot.py` (Win10 19041+ check, Per-Monitor DPI v2, single-instance Win32 Mutex, `--heynova-quiet-launch`), `logging_setup.py` (rotating UTF-8 logs, `SecretRedactionFilter`, `sys`/`threading` crash hooks), Windows-only CI, `HEYNOVA_V3_BLUEPRINT.md`, `BUILD_STATE.md`.
2. **Run 2 — Security Vault & PreToolUse Safety Firewall:** `security.py` (Windows DPAPI `CryptProtectData` encrypted key storage + config migration), `safety.py` (command AST/regex & sensitive path firewall for `.ssh`, browser `Login Data`/`Cookies`, `.env`, `diskpart`, `irm | iex`, backup preservation).
3. **Run 3 — Win32 Native Hooks (`EscGuard`, `WASAPI`, `SendInput`, `RegisterHotKey`):** `esc_guard.py` (`WH_KEYBOARD_LL` filtering `LLKHF_INJECTED`), `awareness_win32.py` (WASAPI `IAudioSessionManager2` call-aware mic monitor, `EnumDisplayMonitors`, `DwmGetWindowAttribute(14)` desktop coverage, `GetForegroundWindow`, `CallNtPowerInformation`), `hotkeys.py` hold-vs-tap PTT timing, `SendInput` `MOUSEEVENTF_VIRTUALDESK` + `UserTookMouse`.
4. **Run 4 — Capture-Excluded Win32 Takeover HUD & Dual-Tier Computer Use:** Native Win32 `UpdateLayeredWindow` + `WDA_EXCLUDEFROMCAPTURE` Aura/Comet/Pill overlay replacing `QWidget` `VisualActionOverlay`; UIA + CDP *first*, Vision/UI-TARS fallback inside `computer_use.py`.
5. **Run 5 — Real-Time Streaming Voice & Audio Pipeline:** Persistent ring-buffered Silero `SpeechGate`, WebRTC/loopback AEC, streaming STT (live WebSocket + local `onnx-asr`), `turns.py` Smart Turn + multilingual `sounds_finished()`, first-sentence solo streaming TTS (`tts_stream.py`) with emotion-tag stripping/mapping, `floor.py` (`<for-me>`/`<quiet:aside>`).
6. **Run 6 — Unified Memory v2, Hybrid Vector+FTS5 RAG & Proactive Soul:** Upgrade `storage.py` (`sessions`, `turns`, `episodes`, `memories`, `memory_evidence`, `entities`, `intentions`, 3 FTS5 tables), upgrade `rag_brain.py` to real quantized ONNX dense embeddings + RRF fusion, add `memory_vault.py` (`MEMORY.md` sync + `photo-memory/`) and `soul.py` (`moment` + `sleep` consolidation with `.soul-backup/`).
7. **Run 7 — React/Vite/WebGL Frontend Host & Design System (`pill.py` Retirement):** Build `frontend/` (React + Vite + Tailwind + custom GLSL WebGL particle/orb avatar + Canvas2D + Sci-Fi SFX player), host via `QWebEngineView` + `QWebChannel` + `heynova-media://` scheme, introduce Floating Presence Mini-Bar + System Tray + Main Stage Window (retiring `pill.py` as primary UI).
8. **Run 8 — Personas, Relationship Clock, Multi-Language & Onboarding Cinema:** `personas.py` (10+ rich personas, custom character studio, `.talks.json` relationship continuity), 78-language STT/TTS routing, First-Contact animated onboarding + audio tour.
9. **Run 9 — Your World Brief, Visual Hub & v2.0.0 Exclusive Tool Integration:** `world_brief.py` (daily 3-pick brief + weather + news), wire all 161 tools, Meeting Copilot, Word Live Sync, Office Generator, X-Ray Coach, Canvas Studio, Deep Research, Undo Vault, Automations, and MCP Client/Server cleanly into the v3.0 WebEngine Stage UI.
10. **Run 10 — Biometric Face Lock & Air Gesture Control:** `facelock.py` (MediaPipe face landmarks + `sface.onnx` 128-d embeddings + PIN lockout), `gestures.py` (`Ctrl+Alt+G` local hand-tracking cursor/click/scroll/volume).
11. **Run 11 — Remote Companion v3 (LAN QR + WebRTC Voice + Tunnel):** Upgrade `pocket_remote.py` to mobile-installable PWA with `aiortc` WebRTC live voice calling, phone photo beaming, and optional E2EE tunnel.
12. **Run 12 — Staged Atomic Updater, Nuitka/Inno Packaging & Full Regression Suite:** Atomic staged updater (`swap-helper` pattern), Inno Setup v3.0.0 installer, full 161-tool & end-to-end verification suite.
