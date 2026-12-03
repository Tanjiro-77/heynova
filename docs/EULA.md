# HeyNova End-User License Agreement (EULA)

**Software:** HeyNova Desktop AI Companion  
**Version:** v2.0.0  
**Author / Publisher:** Arnav Khari  

Please read this End-User License Agreement ("Agreement") carefully before installing, configuring, or using **HeyNova v2.0.0** ("Software"). By toggling acceptance in the Setup Wizard, installing the Software, or running HeyNova on your device, you acknowledge that you have read, understood, and agreed to the terms below.

---

## 1. Grant of License
HeyNova v2.0.0 is licensed—not sold—to you free of charge for personal, educational, and internal productivity use on computers you own or are authorized to operate.

- You may install and run HeyNova across your personal Windows, macOS, or Linux workstations.
- You may configure external AI providers, local LLM runtimes (Ollama, llama.cpp, LM Studio), MCP tools, and custom automations for your own workflows.
- You may not redistribute HeyNova as your own proprietary product, remove copyright or author attribution notices, or bundle HeyNova with malware or unauthorized remote-access tools.

---

## 2. Local-First Execution & AI Providers
HeyNova v2.0.0 is designed around a **local-first, zero-backend architecture**:

- **Zero HeyNova Cloud Servers:** HeyNova does not operate hosted telemetry, account sync, analytics trackers, ad networks, or remote logging servers.
- **Local AI Engines:** When configured for Local AI, prompts, voice transcription (Whisper), and semantic search run directly on your CPU/GPU via local runtimes on your PC (`127.0.0.1`).
- **Bring-Your-Own Cloud Keys (BYOK):** When you enter a Google Gemini API key (or OpenAI-compatible API key), requests leave your PC **only** to reach the provider endpoint you selected, subject to that provider's own terms of service and privacy policy.

---

## 3. Desktop Automation, Computer Use & User Responsibility
HeyNova includes interactive automation tools including voice dictation, file & Office document authoring, shell/PowerShell execution, UI Automation (UIA), Chrome DevTools Protocol (CDP) browser control, and **Computer Use** (visual mouse movement, clicks, scrolling, and keyboard typing).

- **User Supervision Required:** You are solely responsible for reviewing confirmation dialogs and supervising automated actions before approving destructive operations (such as deleting files, terminating processes, changing system power states, sending external emails/messages, or modifying system configurations).
- **Atomic Undo Vault & Visual Transparency:** HeyNova v2.0.0 provides visual cursor/spotlight indicators while acting on screen and creates pre-edit snapshots in your local Undo Vault where supported; however, not all third-party applications or shell side effects can be automatically reversed.
- **Authorized Systems Only:** You agree not to use browser automation, OS automation, or voice macros to bypass security controls, spam services, scrape restricted endpoints, or interact with computers without the owner's explicit permission.

---

## 4. Microphone, Wake Word & Optional Capture Features
- **Microphone & Wake Word ("Hey Nova"):** Voice activity detection (`Silero VAD`) runs locally in RAM. Microphone buffers are kept transient in memory and discarded when idle.
- **Screen Vision & Meeting Copilot:** Screen captures or live system-audio meeting notes are only captured when explicitly invoked or enabled by you during a session.
- **Pocket Remote (LAN Control):** The optional Pocket Remote server binds to your local network using a user-configured PIN. Only enable Pocket Remote on trusted private Wi-Fi networks you control.

---

## 5. Intellectual Property & Open-Source Components
All original HeyNova source code, Dynamic Notch UI assets, 58 expressive avatar animations, and documentation are copyright Arnav Khari unless otherwise noted. HeyNova integrates third-party open-source Python packages and optional runtime libraries (such as PySide6, Silero VAD, Faster-Whisper, Playwright/CDP helpers), each governed by their respective open-source licenses.

---

## 6. Disclaimer of Warranties
HEYNOVA v2.0.0 IS PROVIDED **"AS IS"** AND **"AS AVAILABLE"**, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, ACCURACY OF AI-GENERATED OUTPUTS, OR NON-INFRINGEMENT. AI MODELS CAN GENERATE INACCURATE CODE, TEXT, OR ACTIONS; YOU AGREE TO VERIFY CRITICAL OUTPUTS BEFORE RELYING ON THEM.

---

## 7. Limitation of Liability
TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, THE AUTHOR (ARNAV KHARI) AND CONTRIBUTORS SHALL NOT BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, CONSEQUENTIAL, OR EXEMPLARY DAMAGES—INCLUDING LOSS OF DATA, CORRUPTED FILES, LOST PROFITS, API USAGE CHARGES, OR BUSINESS INTERRUPTION—ARISING OUT OF THE USE OR INABILITY TO USE HEYNOVA, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGES.

---

## 8. Termination & Removal
You may stop using HeyNova and terminate this Agreement at any time by exiting the app, uninstalling HeyNova, and deleting your local data directory (`%LOCALAPPDATA%\HeyNova`).
