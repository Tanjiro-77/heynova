# HeyNova v3.0 — 12-Run Execution Ledger & Tool Preservation Manifest

## Part 1: 12-Run Execution Checklist

### Run 1 — Baseline Audit, Blueprint Lock, Windows-Only CI & Crash/Logging Core
- [x] **[DONE + VERIFIED]** Inspect codebase entry points, dependencies, `.venv`, Node/Vite/WebView2, and catalog all 161 tools in `heynova/agent.py`.
- [x] **[DONE + VERIFIED]** Create `docs/HEYNOVA_V3_BLUEPRINT.md` with finalized Windows-only architecture & Frontend Host Assessment.
- [x] **[DONE + VERIFIED]** Create `docs/BUILD_STATE.md` with 12-Run ledger and complete 161-tool v2.0.0 preservation manifest.
- [x] **[DONE + VERIFIED]** Create `heynova/win_boot.py` (Windows OS enforcement, build `>= 19041` check + `WDA_EXCLUDEFROMCAPTURE` flag, Per-Monitor DPI v2, Win32 single-instance Mutex, `--heynova-quiet-launch` CLI parser) and wire into `heynova/app.py`.
- [x] **[DONE + VERIFIED]** Create `heynova/logging_setup.py` (5 MB x 3 UTF-8 rotating logs under `%LOCALAPPDATA%\HeyNova\logs\heynova.log`, `SecretRedactionFilter`, `sys.excepthook` & `threading.excepthook`) and wire into `heynova/observability.py` & `heynova/app.py`.
- [x] **[DONE + VERIFIED]** Update `.github/workflows/build-all.yml` to Windows-only build & test jobs.
- [x] **[DONE + VERIFIED]** Create and pass `tests/test_run1_foundation.py` + placeholder scan.

### Run 2 — Security Vault & PreToolUse Safety Firewall
- [x] **[DONE + VERIFIED]** Create `heynova/security.py` (Windows DPAPI `CryptProtectData` / `CryptUnprotectData` + `CRYPTPROTECT_UI_FORBIDDEN` + `APP_ENTROPY = b"HeyNova-DPAPI-v1"` + guaranteed `LocalFree` cleanup in `finally`).
- [x] **[DONE + VERIFIED]** Wire `security.py` into `heynova/config.py` (auto-migrate single API keys, `gemini_fallback_keys`, and nested `mcp_servers` secrets on load with one-time `config.json.pre-dpapi.bak` backup + atomic temp write + manual plaintext re-encryption), and fix `tests/test_storage.py` `TestConfigRoundTrip.test_config_import_works`.
- [x] **[DONE + VERIFIED]** Create `heynova/safety.py` (PreToolUse command/file firewall with backtick + `%ENV%`/`$env:` de-obfuscation, canonical path normalization, `DISK_BOOT_WIPE`/`CREDENTIAL_HARVEST`/`ROOT_WIPE`/`REMOTE_CODE_EXEC` deny rules, confirmation tier, and read-only `Parser::ParseInput` `preflight_powershell_ast`).
- [x] **[DONE + VERIFIED]** Wire `safety.py` + `preflight_powershell_ast` into `heynova/agent.py` (`NovaAgent._dispatch_tool`), `heynova/pc_tools.py`, and `heynova/coding_tools.py`.
- [x] **[DONE + VERIFIED]** Create and pass `tests/test_run2_security_safety.py` + re-run `tests/test_run1_foundation.py` & `tests/test_storage.py` (78 passed) + clean placeholder scan.

### Run 3 — Win32 Native Hooks (`EscGuard`, `WASAPI`, `SendInput`, `RegisterHotKey` PTT)
- [x] **[DONE + VERIFIED]** Create `heynova/esc_guard.py` (`WH_KEYBOARD_LL` filtering `LLKHF_INJECTED` physical-only `Esc`).
- [x] **[DONE + VERIFIED]** Create `heynova/win_input.py` (Multi-Monitor DPI Virtual Desktop `SendInput` + `EnumDisplayMonitors` integration).
- [x] **[DONE + VERIFIED]** Integrate `UserTookMouse` & `voice_player` (`is_speaking` check) in `heynova/computer_use.py`.
- [x] **[DONE + VERIFIED]** Apply `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` to capture-excluded HUD in `heynova/live_visuals.py`.
- [x] **[DONE + VERIFIED]** Create `tests/test_run3_native_hands.py` with comprehensive test suite.

### Run 4 — Capture-Excluded Win32 Takeover HUD & Dual-Tier Computer Use
- [ ] Create `heynova/overlay_hud_win32.py` (`UpdateLayeredWindow` + `WDA_EXCLUDEFROMCAPTURE` + `WS_EX_TRANSPARENT` Aura/Comet/Pill).
- [ ] Upgrade `heynova/computer_use.py` to prefer UIA/CDP before Vision/UI-TARS + `UserTookMouse` & `EscGuard` integration.
- [ ] Required tests: `tests/test_run4_overlay_cu.py`.

### Run 5 — Real-Time Streaming Voice, AEC, Smart Turn & Conversational Floor
- [ ] Upgrade `heynova/audio.py` & `heynova/vad.py` with 45s ring buffer, Silero `SpeechGate`, and AEC.
- [ ] Upgrade `heynova/stt.py` (streaming STT + WebSocket rotation) & add `heynova/turns.py` (Smart Turn v3 + `sounds_finished()`).
- [ ] Upgrade `heynova/voice.py` (first-sentence solo streaming TTS + `[style]`/`<sound>` handling) & add `heynova/floor.py` (`<for-me>` / `<quiet:aside>`).
- [ ] Required tests: `tests/test_run5_voice_pipeline.py`.

### Run 6 — Unified Memory v2, Hybrid ONNX Vector + FTS5 RAG & Soul Consolidation
- [ ] Upgrade `heynova/storage.py` (`sessions`, `turns`, `episodes`, `memories`, `memory_evidence`, `entities`, `intentions`, FTS5 `unicode61`/`trigram`/`skel`).
- [ ] Upgrade `heynova/rag_brain.py` to quantized ONNX dense embeddings + RRF hybrid search.
- [ ] Create `heynova/memory_vault.py` (`MEMORY.md` sync + `photo-memory/`) & `heynova/soul.py` (`moment`/`sleep` consolidation + `.soul-backup/`).
- [ ] Required tests: `tests/test_run6_memory_v2.py`.

### Run 7 — React/Vite/WebGL Frontend Host & Floating Presence Bar (`pill.py` Retirement)
- [ ] Scaffold `frontend/` (React + TypeScript + Vite + Tailwind + custom WebGL2 shaders + Canvas2D + Sci-Fi SFX).
- [ ] Create `heynova/web_host.py` (`QWebEngineView` + `QWebChannel` + `heynova-media://` scheme + Floating Presence Bar + System Tray).
- [ ] Retire `heynova/pill.py` as primary UI while keeping `heynova/app.py` signals/controllers intact.
- [ ] Required tests: `tests/test_run7_web_host.py`.

### Run 8 — Personas, Relationship Clock, Multi-Language & Onboarding Cinema
- [ ] Create `heynova/personas.py` (10+ personas, custom character builder, `.talks.json` relationship tracker).
- [ ] Expand `heynova/config.py` / `stt.py` / `voice.py` for 78 languages + roman/native/latin script modes + First-Contact onboarding.
- [ ] Required tests: `tests/test_run8_personas_onboarding.py`.

### Run 9 — Your World Daily Brief, Visual Hub & All 161 v2.0.0 Exclusive Tools
- [ ] Create `heynova/world_brief.py` (daily 3-pick brief + weather + news).
- [ ] Wire Meeting Copilot, Word Live, Office Tools, X-Ray Coach, Canvas Studio, Deep Research, Undo Vault, Automations, and MCP Hub into the v3.0 WebEngine Stage UI.
- [ ] Required tests: `tests/test_run9_exclusives_world.py`.

### Run 10 — Biometric Face Lock & Air Gesture Control
- [ ] Create `heynova/facelock.py` (MediaPipe face landmarks + `sface.onnx` + PIN lockout) and `heynova/gestures.py` (`Ctrl+Alt+G` hand tracking).
- [ ] Required tests: `tests/test_run10_biometrics_gestures.py`.

### Run 11 — Remote Companion v3 (LAN QR + WebRTC Voice + Tunnel)
- [ ] Upgrade `heynova/pocket_remote.py` into installable PWA + `aiortc` WebRTC live voice call + phone photo upload + optional E2EE tunnel.
- [ ] Required tests: `tests/test_run11_remote.py`.

### Run 12 — Staged Atomic Updater, Nuitka/Inno Packaging & Full Regression Suite
- [ ] Upgrade `heynova/updater.py` with SHA-256 staged manifest + atomic swap helper.
- [ ] Update `scripts/build_exe.py` & `installer/HeyNova.iss` for HeyNova v3.0.0 (`frontend/dist` bundling + Nuitka standalone/Inno verification). **Build note (carry forward):** include Nuitka `--nofollow-import-to=yt_dlp.extractor.lazy_extractors` / exclude monolithic generated extractors if MSVC hits `C1002` compiler out-of-heap-space when freezing `yt_dlp`.
- [ ] Required tests: `tests/test_run12_release_regression.py` (full 161-tool preservation + end-to-end smoke).

---

## Part 2: v2.0.0 Tool Preservation Manifest (161 Tools in `heynova/agent.py`)

Every tool below MUST remain registered and functional across all v3.0 runs:

| # | Tool Name | Dispatch Module |
| :-: | :--- | :--- |
| 001 | `list_directory` | `pc_tools` |
| 002 | `find_files` | `pc_tools` |
| 003 | `read_file_text` | `pc_tools` |
| 004 | `write_file_text` | `pc_tools` |
| 005 | `open_in_explorer` | `pc_tools` |
| 006 | `launch_app_or_file` | `pc_tools` |
| 007 | `close_app` | `pc_tools` |
| 008 | `get_system_stats` | `pc_tools` |
| 009 | `paste_text_into_active` | `pc_tools` |
| 010 | `press_shortcut_key` | `pc_tools` |
| 011 | `click_ui_control` | `pc_tools` |
| 012 | `web_search` | `pc_tools` |
| 013 | `add_task` | `storage.LocalStore` |
| 014 | `list_tasks` | `storage.LocalStore` |
| 015 | `add_note` | `storage.LocalStore` |
| 016 | `inspect_screen` | `screen` |
| 017 | `move_cursor` | `pc_tools` |
| 018 | `move_cursor_normalized` | `pc_tools` |
| 019 | `mouse_click_normalized` | `pc_tools` |
| 020 | `run_powershell` | `pc_tools` |
| 021 | `play_music` | `music_player` |
| 022 | `control_music` | `music_player` |
| 023 | `get_weather` | `agent.py` |
| 024 | `move_or_copy_path` | `pc_tools` |
| 025 | `delete_path_confirmed` | `pc_tools` |
| 026 | `list_open_windows` | `pc_tools` |
| 027 | `focus_window_by_title` | `pc_tools` |
| 028 | `set_brightness` | `pc_tools` |
| 029 | `fetch_web_info` | `pc_tools` |
| 030 | `system_power` | `pc_tools` |
| 031 | `get_clipboard` | `pc_tools` |
| 032 | `set_clipboard` | `pc_tools` |
| 033 | `set_exact_volume` | `pc_tools` |
| 034 | `toggle_windows_dark_mode` | `pc_tools` |
| 035 | `get_network_info` | `pc_tools` |
| 036 | `draft_email` | `pc_tools` |
| 037 | `empty_recycle_bin` | `mega_tools` |
| 038 | `start_focus_timer` | `agent.py` |
| 039 | `add_habit` | `storage.LocalStore` |
| 040 | `check_in_habit` | `storage.LocalStore` |
| 041 | `save_snippet` | `storage.LocalStore` |
| 042 | `save_memory` | `storage.LocalStore` |
| 043 | `search_history` | `storage.LocalStore` |
| 044 | `read_document_text` | `super_tools` |
| 045 | `convert_currency` | `super_tools` |
| 046 | `get_news_headlines` | `super_tools` |
| 047 | `wiki_summary` | `super_tools` |
| 048 | `top_processes` | `super_tools` |
| 049 | `window_action` | `super_tools` |
| 050 | `open_windows_settings` | `super_tools` |
| 051 | `generate_password` | `super_tools` |
| 052 | `share_folder_wifi` | `super_tools` |
| 053 | `get_clipboard_history` | `storage.LocalStore` |
| 054 | `pick_cursor_color` | `pro_tools` |
| 055 | `find_largest_files` | `pro_tools` |
| 056 | `create_qr_code` | `pro_tools` |
| 057 | `download_media` | `pro_tools` |
| 058 | `get_productivity_stats` | `pro_tools` |
| 059 | `calculate_or_convert` | `beast_tools` |
| 060 | `world_clock` | `beast_tools` |
| 061 | `get_pc_uptime` | `beast_tools` |
| 062 | `check_network_speed` | `beast_tools` |
| 063 | `clean_temp_files` | `beast_tools` |
| 064 | `quick_macro` | `beast_tools` |
| 065 | `transform_clipboard_ai` | `beast_tools` |
| 066 | `create_powerpoint` | `office_tools` |
| 067 | `create_excel_workbook` | `office_tools` |
| 068 | `scaffold_code_project` | `coding_tools` |
| 069 | `patch_code_file` | `coding_tools` |
| 070 | `inspect_code_tree` | `coding_tools` |
| 071 | `search_codebase` | `coding_tools` |
| 072 | `run_code_command` | `coding_tools` |
| 073 | `create_word_document` | `ultra_tools` |
| 074 | `create_pdf_document` | `ultra_tools` |
| 075 | `convert_image_or_compress` | `ultra_tools` |
| 076 | `convert_data_file` | `ultra_tools` |
| 077 | `zip_or_unzip` | `ultra_tools` |
| 078 | `organize_folder` | `ultra_tools` |
| 079 | `find_duplicate_files` | `ultra_tools` |
| 080 | `inspect_port` | `ultra_tools` |
| 081 | `git_inspect` | `ultra_tools` |
| 082 | `hash_or_base64` | `ultra_tools` |
| 083 | `define_word` | `ultra_tools` |
| 084 | `get_crypto_price` | `ultra_tools` |
| 085 | `days_until` | `ultra_tools` |
| 086 | `get_wifi_details` | `mega_tools` |
| 087 | `repair_network_dns` | `mega_tools` |
| 088 | `manage_power_plan` | `mega_tools` |
| 089 | `list_startup_apps` | `mega_tools` |
| 090 | `start_ambient_sound` | `mega_tools` |
| 091 | `stop_ambient_sound` | `mega_tools` |
| 092 | `find_recent_files` | `mega_tools` |
| 093 | `batch_rename_files` | `mega_tools` |
| 094 | `add_expense` | `mega_tools` |
| 095 | `get_expense_summary` | `mega_tools` |
| 096 | `draft_message` | `mega_tools` |
| 097 | `generate_study_deck` | `mega_tools` |
| 098 | `translate_text_quick` | `mega_tools` |
| 099 | `create_wifi_qr` | `hyper_tools` |
| 100 | `get_pc_hardware_specs` | `hyper_tools` |
| 101 | `extract_screen_text_ocr` | `hyper_tools` |
| 102 | `save_text_as_audio_file` | `hyper_tools` |
| 103 | `save_bookmark` | `hyper_tools` |
| 104 | `open_or_list_bookmarks` | `hyper_tools` |
| 105 | `add_journal_entry` | `hyper_tools` |
| 106 | `list_journal_entries` | `hyper_tools` |
| 107 | `developer_toolkit` | `hyper_tools` |
| 108 | `schedule_pc_power` | `hyper_tools` |
| 109 | `set_desktop_wallpaper` | `hyper_tools` |
| 110 | `create_calendar_ics_event` | `hyper_tools` |
| 111 | `summarize_webpage_url` | `hyper_tools` |
| 112 | `export_nova_brain_backup` | `hyper_tools` |
| 113 | `analyze_disk_drives` | `apex_tools` |
| 114 | `list_bluetooth_devices` | `apex_tools` |
| 115 | `list_windows_services_summary` | `apex_tools` |
| 116 | `get_battery_health_detail` | `apex_tools` |
| 117 | `record_voice_memo` | `apex_tools` |
| 118 | `images_to_pdf` | `apex_tools` |
| 119 | `extract_image_palette` | `apex_tools` |
| 120 | `transform_clipboard_text` | `apex_tools` |
| 121 | `file_checksums` | `apex_tools` |
| 122 | `check_website_status` | `apex_tools` |
| 123 | `quick_http_request` | `apex_tools` |
| 124 | `kill_process_on_port` | `apex_tools` |
| 125 | `build_daily_briefing` | `apex_tools` |
| 126 | `uia_click_control` | `uia_tools` |
| 127 | `uia_fill_control` | `uia_tools` |
| 128 | `uia_highlight_control` | `uia_tools` |
| 129 | `uia_list_controls` | `uia_tools` |
| 130 | `undo_last_action` | `agent.py` |
| 131 | `list_undo_history` | `agent.py` |
| 132 | `index_second_brain` | `agent.py` |
| 133 | `search_second_brain` | `agent.py` |
| 134 | `browser_launch_copilot` | `browser_cdp` |
| 135 | `browser_list_tabs` | `browser_cdp` |
| 136 | `browser_read_page` | `browser_cdp` |
| 137 | `browser_click_element` | `browser_cdp` |
| 138 | `browser_fill_input` | `browser_cdp` |
| 139 | `browser_scroll_tab` | `browser_cdp` |
| 140 | `run_computer_use_task` | `agent.py` |
| 141 | `mcp_list_servers` | `agent.py` |
| 142 | `mcp_discover_tools` | `agent.py` |
| 143 | `mcp_call_tool` | `agent.py` |
| 144 | `outlook_list_calendar` | `mcp_client` |
| 145 | `outlook_send_email` | `mcp_client` |
| 146 | `create_automation` | `storage.LocalStore` |
| 147 | `list_automations` | `storage.LocalStore` |
| 148 | `toggle_automation` | `storage.LocalStore` |
| 149 | `delete_automation` | `storage.LocalStore` |
| 150 | `start_meeting_copilot` | `agent.py` |
| 151 | `stop_meeting_copilot` | `agent.py` |
| 152 | `ask_meeting_copilot` | `agent.py` |
| 153 | `start_pocket_remote` | `agent.py` |
| 154 | `stop_pocket_remote` | `agent.py` |
| 155 | `run_deep_research` | `deep_research` |
| 156 | `create_canvas_artifact` | `canvas_studio` |
| 157 | `save_project_memory` | `storage.LocalStore` |
| 158 | `set_active_persona_or_mode` | `storage.LocalStore` |
| 159 | `speak_app_into_existence` | `canvas_studio` |
| 160 | `open_xray_screen_hud` | `screen` |
| 161 | `teach_me_step_by_step` | `agent.py` |
