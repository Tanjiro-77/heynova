# HeyNova — Project Plan & Task Split

**Project Name:** HeyNova (`"Hey Nova"` wake phrase)  
**Location:** `C:\Users\arnav\OneDrive\Desktop\HeyNova`

---

## Part 1: Things You Have to Do

1. **Confirm Name & Branding**
   - Decide if you want to keep **HeyNova** (`"Hey Nova"`) or change it to another name.
   - *(Optional)* Provide or pick a logo/icon (`.png` / `.ico`) and color theme for the floating pill.

2. **Choose Voice Output**
   - Pick how you want the assistant to speak back:
     - **Option A:** Auto-generate a `.wav` clip bank using a free local TTS (e.g., Piper TTS) — no manual recording needed.
     - **Option B:** Use Windows built-in `System.Speech` voices.
     - **Option C:** Record your own short `.wav` clips.

3. **Check Your Environment & Hardware**
   - Confirm Python 3.12 is installed (or let me know so we can set up a `.venv`).
   - Confirm whether you have a dedicated GPU (for Vulkan acceleration with `llama.cpp`) or will run on CPU.
   - Make sure your microphone works in Windows Desktop apps.

4. **Test & Give Feedback**
   - Once I build each stage, run it on your PC (microphone, hotkeys, dictation in Notepad/Chrome, screen actions) and tell me what needs tweaking.

---

## Part 2: Things I Have to Do

1. **Project Setup & Core Architecture**
   - Set up the Python 3.12 project structure, virtual environment, and dependencies (`PySide6`, `sounddevice`, `onnxruntime`, `onnx-asr`, `faster-whisper`, `llama-cpp` / `llama-server`, `pywinrt`, `Pillow`, `sqlite3`).

2. **Floating Pill UI & System Tray (`PySide6`)**
   - Build the draggable, always-on-top floating pill ("notch") with **Command**, **Dictate**, and **Write** modes, animations, settings window, and system tray menu.

3. **Audio Pipeline & Local Speech Recognition**
   - Implement microphone capture (`sounddevice`), **Silero VAD** for end-of-speech detection, optional local wake-phrase detection (`"Hey Nova"`), and local STT (**Parakeet TDT 0.6B v3** / **Faster-Whisper**).

4. **Local AI & Vision (`llama.cpp` + Qwen3.5)**
   - Integrate `llama-server` (Vulkan GPU + CPU fallback) for **Write** mode, **Polished** dictation cleanup, **Screen Q&A** (screenshot + vision), and **Agent** mode.

5. **Desktop Automation & Target-Checked Insertion**
   - Implement global hotkeys, safe target-checked text insertion (failing closed if window focus changes), and Windows UI Automation for on-screen actions (blocking destructive buttons like buy/pay/send/delete).

6. **Media, Tasks, Memory & MCP**
   - Add **Now Playing** media card (`winrt` + `lrclib.net` synced lyrics), local SQLite storage for tasks/notes/reminders/habits/memory, and an optional `--mcp` stdio server.

7. **Voice Clip Bank & Packaging**
   - Generate/wire up the `.wav` voice clip bank and package the app cleanly for Windows.
