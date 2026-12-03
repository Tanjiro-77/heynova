# HeyNova Privacy Notice (v2.0.0)

**Effective Version:** HeyNova v2.0.0  
**Architecture:** 100% Local-First (No HeyNova Backend Server)  

HeyNova was engineered so your assistant knows your workflow without exposing your life to third-party trackers.

---

## 1. What Data Stays Strictly on Your PC
All personal application state is stored exclusively inside your local OS profile (`%LOCALAPPDATA%\HeyNova` on Windows):

- **`heynova.db`:** Tasks, notes, reminders, habits, routines, snippets, chat history, clipboard studio history, memories, and custom app/site aliases.
- **`config.json`:** Your theme, Dynamic Notch look, hotkey bindings, mic selection, and API key configuration.
- **Semantic Second-Brain Index & Undo Vault:** Document embeddings (when indexed from folders you choose) and pre-edit atomic safety backups.

Nothing from `%LOCALAPPDATA%\HeyNova` is ever uploaded to any HeyNova server—because **HeyNova has no backend server**.

---

## 2. How Voice, Screen & AI Requests Are Handled
- **Microphone Audio:** Processed transiently in RAM. Silero VAD filters silence locally before any speech segment is processed. With Local STT (`Whisper`), audio never leaves your machine. With Gemini Audio STT, only the active spoken phrase is sent directly to Google's API using your personal key.
- **Screen Vision & UI Automation:** Screenshots and UI trees are captured **only** when you invoke screen inspection, highlight targeting, or visual Computer Use tasks.
- **API Keys:** Stored locally in your user config directory and automatically redacted from exported diagnostic reports.

---

## 3. Data We Never Collect
HeyNova never collects, sells, rents, or transmits:
- Usage telemetry, crash dumps sent silently, advertising IDs, hardware fingerprints, or background keylogging.

---

## 4. Your Controls & Deletion Rights
You retain 100% ownership and control over your data at all times:
- **Export Anytime:** Use **Menu → Privacy & Data → Export JSON Backup** to take your entire database with you.
- **Selective Cleanup:** Clear chat history, clipboard logs, or specific memories with one click inside Privacy & Data.
- **Disable Sensors Anytime:** Toggle off Wake Word, Live Visual Actions, or Pocket Remote instantly from the Notch menu or Settings Studio.
- **Complete Removal:** Delete `%LOCALAPPDATA%\HeyNova` to permanently erase every trace locally.
