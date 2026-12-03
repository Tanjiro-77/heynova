/**
 * HeyNova Multi-Page 3D Interactive Controller
 * Connects Three.js 3D stages with the sticky Dynamic Notch, Look Customizer,
 * Voice -> Word Live Simulator, Web Audio Soundscapes, and Page Explorers.
 */

import {
  initBg3D,
  initHero3D,
  initArch3D,
  initCreator3D,
  initDownload3D,
} from "./3d-showcase.js";

(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const liveNotch = $("#liveNotch");
  const topFace = $("#topFace");
  const topNotchLabel = $("#topNotchLabel");
  const screenNotch = $("#screenNotch");
  const screenFace = $("#screenFace");
  const screenTitle = $("#screenTitle");
  const screenSub = $("#screenSub");
  const mockClock = $("#mockClock");
  const wordOutput = $("#wordOutput");
  const wordSyncBadge = $("#wordSyncBadge");
  const toastEl = $("#toast");
  const heroStatePill = $("#heroStatePill");
  const heroStageCaption = $("#heroStageCaption");

  const STATE_META = {
    idle: {
      badge: "Tracking Cursor",
      title: "HeyNova",
      sub: "Move your cursor — watch the Cozmo OLED eyes follow you.",
      caption: "<strong>OLED Cursor Tracking</strong> — Drag to orbit 360°, or move your pointer to guide Nova's eyes.",
    },
    listening: {
      badge: "Listening...",
      title: "Listening cleanly",
      sub: "Silero VAD + 16-language voice spectrum responds live.",
      caption: "<strong>Listening Wave</strong> — Silero VAD detects speech start & end with sub-second response.",
    },
    thinking: {
      badge: "Thinking...",
      title: "Hybrid AI Routing",
      sub: "Local Ollama + Multi-Key Gemini + Semantic RAG Brain.",
      caption: "<strong>Thinking Orbs</strong> — Routing across 152+ PC, Office, Browser & Dev tools.",
    },
    speaking: {
      badge: "Speaking...",
      title: "Speaking aloud",
      sub: "Crystal-clear Piper / Neural TTS + lip-synced mouth.",
      caption: "<strong>Speaking Mode</strong> — Real-time voice playback synchronized with Microsoft Word typing.",
    },
    music: {
      badge: "Now Playing",
      title: "Music + Synced Lyrics",
      sub: "Control playback and sing along right inside the notch.",
      caption: "<strong>Live Music Card</strong> — Album backdrop, visualizer bars, and synced 3-line lyrics.",
    },
    focus: {
      badge: "Focus 25m",
      title: "Focus Timer Active",
      sub: "Distraction-free Pomodoro ring + procedural soundscapes.",
      caption: "<strong>Focus Ring</strong> — Circular Pomodoro timer paired with zero-MP3 ambient audio.",
    },
    love: {
      badge: "Loved ♥",
      title: "Happy Nova!",
      sub: "Scrub your cursor across the notch anytime to pet Nova.",
      caption: "<strong>Heart Eyes</strong> — Expressive OLED emotion + particle burst triggered!",
    },
    celebrate: {
      badge: "Celebrate ✨",
      title: "Task Completed!",
      sub: "58 built-in Cozmo/OLED animations react to every action.",
      caption: "<strong>Celebration Mode</strong> — Crescent happy eyes with 3D neon particles.",
    },
    singing: {
      badge: "Singing ♪",
      title: "Vibing Along",
      sub: "Dancing eyes & rhythmic voice bars while music plays.",
      caption: "<strong>Singing Mode</strong> — Crescent musical eyes synced to active audio playback.",
    },
  };

  let currentMode = "idle";
  let wordDemoTimerIds = [];
  let toastTimer = null;

  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2200);
  }

  function copyText(text, toastMsg = "Copied to clipboard!") {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => showToast(toastMsg)).catch(() => fallbackCopy(text, toastMsg));
    } else {
      fallbackCopy(text, toastMsg);
    }
  }

  function fallbackCopy(text, toastMsg) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      showToast(toastMsg);
    } catch {
      showToast("Press Ctrl+C to copy");
    }
    document.body.removeChild(ta);
  }

  // 0. Initialize 3D Ambient Starfield Background across all pages
  initBg3D($("#bg3dCanvas"));

  // Mobile Menu Drawer & Portrait Fallback
  const mobileMenuBtn = $("#mobileMenuBtn");
  const mobileDrawer = $("#mobileDrawer");
  if (mobileMenuBtn && mobileDrawer) {
    mobileMenuBtn.addEventListener("click", () => mobileDrawer.classList.toggle("open"));
  }

  $$("img[data-fallback-target]").forEach((img) => {
    const target = document.getElementById(img.dataset.fallbackTarget || "");
    if (!target) return;
    const markMissing = () => target.classList.add("no-photo");
    img.addEventListener("error", markMissing);
    if (img.complete && img.naturalWidth === 0) markMissing();
  });

  // 1. Live Clock inside Bloom Laptop Mockup
  function updateClock() {
    if (!mockClock) return;
    const now = new Date();
    const day = now.toLocaleDateString(undefined, { weekday: "short" });
    const hh = String(now.getHours()).padStart(2, "0");
    const mm = String(now.getMinutes()).padStart(2, "0");
    mockClock.textContent = `${day} ${hh}:${mm}`;
  }
  updateClock();
  setInterval(updateClock, 20000);

  // 2. Cursor Eye Tracking & Sticky Notch Petting Gesture
  function trackEyesFor(faceEl, clientX, clientY, maxX, maxY) {
    if (!faceEl) return;
    const rect = faceEl.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const dx = Math.max(-1, Math.min(1, (clientX - cx) / 220)) * maxX;
    const dy = Math.max(-1, Math.min(1, (clientY - cy) / 140)) * maxY;
    faceEl.style.setProperty("--look-x", `${dx.toFixed(2)}px`);
    faceEl.style.setProperty("--look-y", `${dy.toFixed(2)}px`);
  }

  window.addEventListener("mousemove", (ev) => {
    trackEyesFor(topFace, ev.clientX, ev.clientY, 4.6, 2.8);
    trackEyesFor(screenFace, ev.clientX, ev.clientY, 5.4, 3.2);
  }, { passive: true });

  // Petting Easter Egg on Sticky Top Notch (mirrors heynova/pill.py)
  if (liveNotch) {
    let lastX = null;
    let lastDir = 0;
    let flips = 0;
    let winStart = 0;
    let petCooldownUntil = 0;
    liveNotch.addEventListener("mousemove", (ev) => {
      const now = performance.now();
      if (now < petCooldownUntil) return;
      if (lastX !== null) {
        const dx = ev.clientX - lastX;
        if (Math.abs(dx) >= 5) {
          const dir = dx > 0 ? 1 : -1;
          if (now - winStart > 1300) {
            winStart = now;
            flips = 0;
          }
          if (lastDir !== 0 && dir !== lastDir) {
            flips += 1;
            if (flips >= 4) {
              flips = 0;
              petCooldownUntil = now + 2600;
              setShowcaseMode("love");
              showToast("Nova loves the head-pats! ♥");
            }
          }
          lastDir = dir;
          lastX = ev.clientX;
        }
      } else {
        lastX = ev.clientX;
        winStart = now;
      }
    });
  }

  // 3. 3D Perspective Card Tilt & Specular Cursor Spotlight
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reducedMotion) {
    $$(".bento-card, .tilt-3d").forEach((card) => {
      card.addEventListener("mousemove", (ev) => {
        const r = card.getBoundingClientRect();
        const px = (ev.clientX - r.left) / Math.max(1, r.width);
        const py = (ev.clientY - r.top) / Math.max(1, r.height);
        card.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
        card.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
        const rx = (0.5 - py) * 5.2;
        const ry = (px - 0.5) * 6.2;
        card.style.setProperty("--rx", `${rx.toFixed(2)}deg`);
        card.style.setProperty("--ry", `${ry.toFixed(2)}deg`);
      });
      card.addEventListener("mouseleave", () => {
        card.style.setProperty("--rx", "0deg");
        card.style.setProperty("--ry", "0deg");
      });
    });
  }

  // 4. Hero 3D Stage & Bidirectional State Synchronization
  const hero3D = initHero3D($("#hero3dCanvas"));

  function setShowcaseMode(mode) {
    currentMode = mode;
    const meta = STATE_META[mode] || STATE_META.idle;
    const topState = ["music", "focus", "celebrate", "singing"].includes(mode)
      ? (mode === "singing" ? "speaking" : "idle")
      : mode;

    if (liveNotch) liveNotch.setAttribute("data-state", topState);
    if (topNotchLabel) topNotchLabel.textContent = meta.badge;
    if (heroStatePill) heroStatePill.textContent = meta.badge;
    if (heroStageCaption) heroStageCaption.innerHTML = meta.caption;

    const screenState = ["love", "celebrate", "singing"].includes(mode) ? "speaking" : mode;
    if (screenNotch) screenNotch.setAttribute("data-state", screenState);
    if (screenTitle) screenTitle.textContent = meta.title;
    if (screenSub) screenSub.textContent = meta.sub;

    if (hero3D) hero3D.setMode(mode);

    $$(".mode-btn, .studio-mode-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === mode);
    });
  }

  $$(".mode-btn, .studio-mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      stopWordDemo();
      setShowcaseMode(btn.dataset.mode || "idle");
    });
  });

  if (liveNotch) {
    const cycleOrder = ["idle", "listening", "thinking", "speaking", "love"];
    liveNotch.addEventListener("click", () => {
      stopWordDemo();
      const idx = cycleOrder.indexOf(currentMode);
      setShowcaseMode(cycleOrder[(idx + 1) % cycleOrder.length]);
    });
  }

  // Hero 3D Look Customizer (Shape, Body Color, Eye Color, Outfits, Camera Presets)
  $$(".shape-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const shape = btn.dataset.shape || "notch";
      $$(".shape-btn").forEach((b) => b.classList.toggle("active", b === btn));
      hero3D?.setShape(shape);
    });
  });

  $$(".body-swatch").forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.dataset.color || "#000000";
      $$(".body-swatch").forEach((b) => b.classList.toggle("active", b === btn));
      hero3D?.setBodyColor(col);
    });
  });

  $$(".eye-swatch").forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.dataset.color || "#22E8FF";
      $$(".eye-swatch").forEach((b) => b.classList.toggle("active", b === btn));
      document.documentElement.style.setProperty("--eye-glow", col);
      hero3D?.setEyeColor(col);
    });
  });

  $$(".outfit-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const outfit = btn.dataset.outfit || "none";
      $$(".outfit-btn").forEach((b) => b.classList.toggle("active", b === btn));
      hero3D?.setOutfit(outfit);
    });
  });

  $$(".cam-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const preset = btn.dataset.cam || "hero";
      $$(".cam-btn").forEach((b) => b.classList.toggle("active", b === btn));
      hero3D?.setCameraPreset(preset);
    });
  });

  // 5. Interactive Voice -> Microsoft Word Live Typing Simulator
  const WORD_DEMOS = {
    ai: {
      prompt: "Explain AI in simple words and write these lines in Word",
      text: "Artificial intelligence enables computers to recognize patterns, understand language, and automate everyday tasks. With tools like HeyNova, voice commands turn directly into documents, code, and structured insights on your PC.",
    },
    leave: {
      prompt: "Write a short sick leave note and write it in Word",
      text: "Subject: Sick Leave Request Today\n\nHi Team,\nI am unwell with a fever today and need to take the day off to rest and recover. I will check urgent messages briefly and resume regular work tomorrow.\n\nThank you,\nArnav",
    },
    tips: {
      prompt: "Tell me 5 focus tips and type them in Microsoft Word",
      text: "Five Quick Focus Habits:\n1. Silence phone notifications for 25 minutes.\n2. Keep only the current project tab open.\n3. Play low-frequency brown noise or rain.\n4. Take a 20-second eye break every 20 minutes.\n5. Write down the next single action before stopping.",
    },
    lang_en: {
      prompt: "Speak in English — HeyNova ready",
      text: "Hello! HeyNova is listening, speaking clearly, and ready to build presentations, spreadsheets, code, or live Word documents.",
    },
    lang_hi: {
      prompt: "सौर ऊर्जा के बारे में बताओ और इसे वर्ड में लिखो",
      text: "सौर ऊर्जा सूर्य से मिलने वाली स्वच्छ और नवीकरणीय ऊर्जा है। सोलर पैनल धूप को बिजली में बदलते हैं, जिससे प्रदूषण कम होता है और बिजली का खर्च बचता है।",
    },
    lang_ja: {
      prompt: "AIについて簡単に説明してワードに書いて",
      text: "人工知能はコンピュータが言葉を学び、パターンを理解して作業を自動化する技術です。ヘイノヴァを使えば声だけで文書やコードを作成できます。",
    },
    lang_es: {
      prompt: "Explica la energía solar y escríbelo en Word",
      text: "La energía solar transforma la luz del sol en electricidad limpia y renovable, ayudando a reducir costos y cuidar el planeta.",
    },
    lang_fr: {
      prompt: "Explique l'intelligence artificielle et écris ça dans Word",
      text: "L'intelligence artificielle aide les ordinateurs à comprendre le langage naturel, automatiser les tâches et créer des documents instantanément.",
    },
    lang_ko: {
      prompt: "인공지능에 대해 설명하고 워드에 작성해 줘",
      text: "인공지능은 컴퓨터가 언어를 이해하고 패턴을 학습하여 문서 작성과 코딩을 빠르고 정확하게 도와주는 기술입니다.",
    },
  };

  function stopWordDemo() {
    wordDemoTimerIds.forEach((id) => clearTimeout(id));
    wordDemoTimerIds = [];
    if (wordSyncBadge) wordSyncBadge.textContent = "Ready";
  }

  function tokenizeDemoText(text) {
    const out = [];
    for (const rawTok of text.replace(/\n/g, " \n ").split(" ")) {
      if (!rawTok) continue;
      if (rawTok === "\n") {
        out.push("\n");
        continue;
      }
      const hasCJK = /[\u3040-\u9FFF\uAC00-\uD7AF]/.test(rawTok);
      if (hasCJK && rawTok.length > 3) {
        for (let i = 0; i < rawTok.length; i += 2) {
          out.push(rawTok.slice(i, i + 2));
        }
      } else {
        out.push(rawTok);
      }
    }
    return out;
  }

  function runWordDemo(key) {
    const item = WORD_DEMOS[key];
    if (!item || !wordOutput) return;
    stopWordDemo();

    wordOutput.textContent = "";
    if (wordSyncBadge) wordSyncBadge.textContent = "Listening...";
    setShowcaseMode("listening");
    if (screenSub) screenSub.textContent = `"${item.prompt}"`;

    wordDemoTimerIds.push(setTimeout(() => {
      setShowcaseMode("thinking");
      if (wordSyncBadge) wordSyncBadge.textContent = "Thinking...";
    }, 850));

    wordDemoTimerIds.push(setTimeout(() => {
      setShowcaseMode("speaking");
      if (wordSyncBadge) wordSyncBadge.textContent = "Speaking + Typing Live";

      const tokens = tokenizeDemoText(item.text);
      let elapsed = 0;
      tokens.forEach((tok, idx) => {
        const curCJK = /[\u3040-\u9FFF]/.test(tok);
        const nxt = tokens[idx + 1] || "";
        const nxtCJK = /[\u3040-\u9FFF]/.test(nxt);
        const noSpace = tok === "\n" || idx === tokens.length - 1 || nxt === "\n" || (curCJK && nxtCJK);
        const piece = tok === "\n" ? "\n" : (noSpace ? tok : `${tok} `);
        const id = setTimeout(() => {
          wordOutput.textContent += piece;
          if (idx === tokens.length - 1) {
            if (wordSyncBadge) wordSyncBadge.textContent = "Synced Complete";
            wordDemoTimerIds.push(setTimeout(() => setShowcaseMode("idle"), 900));
          }
        }, elapsed);
        wordDemoTimerIds.push(id);
        const pause = /[.!?।。]$/.test(tok) ? 160 : /[,;:、]$/.test(tok) ? 105 : 68;
        elapsed += Math.min(240, 38 + tok.length * 13 + pause * 0.4);
      });
    }, 1750));
  }

  $$(".demo-prompt-btn").forEach((btn) => {
    btn.addEventListener("click", () => runWordDemo(btn.dataset.prompt || "ai"));
  });

  $$(".lang-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      $$(".lang-chip").forEach((c) => c.classList.toggle("active", c === chip));
      runWordDemo(`lang_${chip.dataset.lang || "en"}`);
    });
  });

  // 6. Real Web Audio Procedural Soundscape Tester
  let audioCtx = null;
  let activeSoundNodes = null;
  const ambientStatus = $("#ambientStatus");

  function stopBrowserAmbient() {
    if (activeSoundNodes) {
      try {
        activeSoundNodes.gain.gain.setTargetAtTime(0.0001, audioCtx.currentTime, 0.08);
        setTimeout(() => {
          try {
            activeSoundNodes.source.stop();
            if (activeSoundNodes.lfo) activeSoundNodes.lfo.stop();
          } catch {}
        }, 120);
      } catch {}
      activeSoundNodes = null;
    }
    $$(".ambient-btn").forEach((b) => b.classList.remove("active"));
    if (ambientStatus) ambientStatus.textContent = "Sound off • Click any style to preview";
  }

  function startBrowserAmbient(kind) {
    stopBrowserAmbient();
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) {
      showToast("Web Audio unavailable in this browser");
      return;
    }
    if (!audioCtx) audioCtx = new Ctx();
    if (audioCtx.state === "suspended") audioCtx.resume();

    const bufferSize = audioCtx.sampleRate * 3;
    const buffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
    const data = buffer.getChannelData(0);
    let lastOut = 0;
    for (let i = 0; i < bufferSize; i++) {
      const white = Math.random() * 2 - 1;
      if (kind === "brown" || kind === "ocean") {
        lastOut = (lastOut + 0.03 * white) / 1.03;
        data[i] = lastOut * 2.8;
      } else {
        lastOut = (lastOut + 0.09 * white) / 1.09;
        data[i] = lastOut * 1.4 + white * 0.12;
      }
    }

    const source = audioCtx.createBufferSource();
    source.buffer = buffer;
    source.loop = true;

    const filter = audioCtx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = kind === "brown" ? 360 : kind === "ocean" ? 580 : 2100;

    const gain = audioCtx.createGain();
    gain.gain.value = 0.001;
    gain.gain.setTargetAtTime(kind === "rain" ? 0.14 : 0.22, audioCtx.currentTime, 0.25);

    let lfo = null;
    if (kind === "ocean") {
      lfo = audioCtx.createOscillator();
      const lfoGain = audioCtx.createGain();
      lfo.frequency.value = 0.15;
      lfoGain.gain.value = 0.09;
      lfo.connect(lfoGain);
      lfoGain.connect(gain.gain);
      lfo.start();
    }

    source.connect(filter);
    filter.connect(gain);
    gain.connect(audioCtx.destination);
    source.start();

    activeSoundNodes = { source, gain, lfo };
    const labels = {
      rain: "Playing synthesized Rain preview",
      brown: "Playing synthesized Brown Noise preview",
      ocean: "Playing synthesized Ocean Waves preview",
    };
    if (ambientStatus) ambientStatus.textContent = labels[kind] || "Playing ambient sound";
  }

  $$(".ambient-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const kind = btn.dataset.sound;
      if (kind === "stop") {
        stopBrowserAmbient();
        return;
      }
      startBrowserAmbient(kind);
      $$(".ambient-btn").forEach((b) => b.classList.toggle("active", b === btn));
    });
  });

  // 7. Features Page: 3D Architecture Stack Switcher
  const arch3D = initArch3D($("#arch3dCanvas"));
  $$(".arch-layer-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.layer || 0);
      $$(".arch-layer-btn").forEach((b) => b.classList.toggle("active", b === btn));
      arch3D?.setLayer(idx);
    });
  });

  // 8. Creator & Download 3D Modules
  initCreator3D($("#creator3dCanvas"));
  const download3D = initDownload3D($("#download3dCanvas"));

  const OS_DATA = {
    windows: {
      tag: "WINDOWS 10 & 11 (5 PACKAGES)",
      title: "HeyNova-Setup-2.0.0.exe",
      desc: "Branded one-click Inno Setup installer with zero Python or terminal steps. Upgrades replace binaries cleanly while preserving %LOCALAPPDATA%\\HeyNova\\ completely intact.",
      items: [
        "✓ Standard, User (no-admin), Lite & Portable ZIP editions",
        "✓ 5-stage interactive setup with live 3D-feel Notch Look studio",
        "✓ Real-time 22-bar microphone level check & voice test",
        "✓ PC hardware scan for 1-click Local Ollama or Gemini AI",
        "✓ Press Win → HeyNova or Ctrl+Alt+Space anytime",
      ],
      actionsHtml: `
        <a class="btn btn-cyan btn-lg" href="https://github.com/Tanjiro-77/heynova/releases/download/heynova_v2.0.0/HeyNova-Setup-2.0.0.exe" download>
          <span>Download HeyNova-Setup-2.0.0.exe</span>
        </a>
        <a class="btn btn-ghost btn-sm" href="https://github.com/Tanjiro-77/heynova/releases/download/heynova_v2.0.0/HeyNova-User-Setup-2.0.0.exe" download>User Setup (No Admin)</a>
        <a class="btn btn-ghost btn-sm" href="https://github.com/Tanjiro-77/heynova/releases/download/heynova_v2.0.0/HeyNova-Lite-Setup-2.0.0.exe" download>Lite Setup</a>
      `,
    },
    macos: {
      tag: "MACOS APPLE SILICON & INTEL",
      title: "HeyNova-2.0.0-macOS.dmg",
      desc: "Native macOS app bundle compiled via GitHub Actions for both Apple Silicon (arm64) and Intel (x64) Macs with full Dynamic Notch HUD & PortAudio voice capture.",
      items: [
        "✓ Dedicated arm64 (M1–M4) & x86_64 Intel DMG builds",
        "✓ Native MacBook notch alignment & floating Island mode",
        "✓ Full Local Ollama + Gemini + Multilingual voice support",
        "✓ Drag to Applications and launch from Spotlight",
      ],
      actionsHtml: `
        <a class="btn btn-cyan btn-lg" href="https://github.com/Tanjiro-77/heynova/releases/tag/heynova_v2.0.0" target="_blank" rel="noopener noreferrer">
          <span>View Release Builds on GitHub &nearr;</span>
        </a>
      `,
    },
    linux: {
      tag: "LINUX X64 (APPIMAGE & DEB)",
      title: "HeyNova-2.0.0-x86_64.AppImage / .deb",
      desc: "Portable AppImage and Ubuntu/Debian .deb installers built for modern Linux desktops with Qt XCB + PortAudio audio pipeline.",
      items: [
        "✓ Universal AppImage + native .deb desktop package",
        "✓ Full 152+ tool engine, Coding Copilot & Semantic RAG",
        "✓ Local SQLite memory stored safely in ~/.local/share/HeyNova",
        "✓ Pocket Remote QR pairing & MCP stdio/HTTP connectors",
      ],
      actionsHtml: `
        <a class="btn btn-cyan btn-lg" href="https://github.com/Tanjiro-77/heynova/releases/tag/heynova_v2.0.0" target="_blank" rel="noopener noreferrer">
          <span>View Release Builds on GitHub &nearr;</span>
        </a>
      `,
    },
  };

  $$(".os-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const os = tab.dataset.os || "windows";
      $$(".os-tab").forEach((t) => t.classList.toggle("active", t === tab));
      download3D?.setOS(os);
      const d = OS_DATA[os];
      if (!d) return;
      if ($("#osTag")) $("#osTag").textContent = d.tag;
      if ($("#osTitle")) $("#osTitle").textContent = d.title;
      if ($("#osDesc")) $("#osDesc").textContent = d.desc;
      if ($("#osChecklist")) {
        $("#osChecklist").innerHTML = d.items.map((x) => `<li>${x}</li>`).join("");
      }
      if ($("#osDownloadActions") && d.actionsHtml) {
        $("#osDownloadActions").innerHTML = d.actionsHtml;
      }
    });
  });

  // 9. Searchable Command Encyclopedia (commands.html)
  const COMMANDS = [
    { cat: "multi", label: "Multilingual", phrase: "Speak in Hindi", desc: "Switches Nova live to Hindi voice & replies (works for 16+ languages)" },
    { cat: "multi", label: "Multilingual", phrase: "Speak in Japanese", desc: "Switches Nova live to Japanese 日本語 speech & recognition" },
    { cat: "multi", label: "Multilingual", phrase: "Auto language", desc: "Auto-detects whatever language you speak each turn" },
    { cat: "word", label: "Voice → Word", phrase: "Explain black holes and write these lines in Word", desc: "Answers aloud while streaming words live into MS Word" },
    { cat: "word", label: "Voice → Word", phrase: "सौर ऊर्जा के बारे में बताओ और इसे वर्ड में लिखो", desc: "Hindi spoken answer streamed live into Microsoft Word" },
    { cat: "word", label: "Voice → Word", phrase: "AIについて説明してワードに書いて", desc: "Japanese spoken answer streamed chunk-by-chunk into MS Word" },
    { cat: "office", label: "Office & Files", phrase: "Make a 6-slide PowerPoint on AI trends in 2026", desc: "Generates a styled 16:9 widescreen .pptx presentation" },
    { cat: "office", label: "Office & Files", phrase: "Create an Excel monthly budget with SUM formulas", desc: "Creates multi-sheet .xlsx with live Excel formulas" },
    { cat: "office", label: "Office & Files", phrase: "Create a Word document on healthy morning habits", desc: "Builds styled .docx reports natively" },
    { cat: "office", label: "Office & Files", phrase: "Screenshots to PDF", desc: "Combines Desktop/folder screenshots into a clean multi-page PDF" },
    { cat: "office", label: "Office & Files", phrase: "Organize my Downloads folder", desc: "Sorts clutter into Images, Docs, Code, Audio, Archives (reversible in Undo Vault)" },
    { cat: "auto", label: "Computer Use & CDP", phrase: "Open Chrome and read the active tab", desc: "Uses Browser DevTools Protocol (CDP) to inspect live DOM & multi-tab context" },
    { cat: "auto", label: "Computer Use & CDP", phrase: "Click the Submit button on screen", desc: "Uses Windows UI Automation + Ghost Cursor with destructive-action guardrails" },
    { cat: "auto", label: "Computer Use & CDP", phrase: "Automate: watch Downloads and sort PDFs", desc: "Creates event-driven folder watchers & scheduled automations" },
    { cat: "rag", label: "Meeting & RAG", phrase: "Start Meeting Copilot", desc: "Live rolling meeting/lecture transcription with instant Q&A & action items" },
    { cat: "rag", label: "Meeting & RAG", phrase: "Search my Second Brain for project notes", desc: "Semantic RAG search across local PC files, Notes, Memories & Clipboard" },
    { cat: "rag", label: "Meeting & RAG", phrase: "Open Pocket Remote", desc: "Launches QR/PIN paired mobile Wi-Fi remote for commands & slide clicker" },
    { cat: "rag", label: "Deep Research", phrase: "Deep research quantum computing trends in 2026", desc: "Runs multi-step cited research and compiles a structured report" },
    { cat: "coding", label: "Canvas Studio", phrase: "Open Canvas Studio", desc: "Side-by-side live HTML, Python, Markdown & Mermaid preview workspace" },
    { cat: "auto", label: "X-Ray Coach", phrase: "Start X-Ray Screen Coach", desc: "Live OCR & visual step-by-step coaching over your active window" },
    { cat: "daily", label: "Jarvis Call", phrase: "Start Jarvis call mode", desc: "Full-duplex hands-free voice call with instant barge-in interruption" },
    { cat: "system", label: "Auto-Updater", phrase: "Check for updates", desc: "Queries GitHub Releases, shows release notes & downloads the installer" },
    { cat: "coding", label: "Coding & Dev", phrase: "Build a Python FastAPI app on Desktop and run tests", desc: "Scaffolds modular files and verifies execution automatically" },
    { cat: "coding", label: "Coding & Dev", phrase: "Check what is running on port 8000", desc: "Inspects owning PID & Windows process name (with confirmed kill)" },
    { cat: "coding", label: "Coding & Dev", phrase: "Check github.com", desc: "Tests website availability, HTTP status & latency (or REST APIs)" },
    { cat: "coding", label: "Coding & Dev", phrase: "Format JSON", desc: "Prettifies and validates JSON on clipboard" },
    { cat: "coding", label: "Coding & Dev", phrase: "Generate UUID", desc: "Creates a fresh UUIDv4 & copies to clipboard" },
    { cat: "system", label: "Windows & Wi-Fi", phrase: "What is my Wi-Fi password?", desc: "Reads active SSID, signal & copies saved key" },
    { cat: "system", label: "Windows & Wi-Fi", phrase: "Share Wi-Fi QR", desc: "Generates a scannable guest Wi-Fi QR image" },
    { cat: "system", label: "Windows & Wi-Fi", phrase: "Flush DNS and check my internet", desc: "Clears DNS cache & checks live latency" },
    { cat: "system", label: "Windows & Wi-Fi", phrase: "Switch to high performance mode", desc: "Switches Windows powercfg plan dynamically" },
    { cat: "system", label: "Windows & Wi-Fi", phrase: "Read screen text", desc: "Runs Vision OCR & copies screen text cleanly" },
    { cat: "apex", label: "Apex & Briefing", phrase: "Daily briefing", desc: "Summarizes your tasks, reminders, live weather & top headlines" },
    { cat: "apex", label: "Apex & Briefing", phrase: "Check disk space", desc: "Inspects multi-drive free & total storage across your PC" },
    { cat: "apex", label: "Apex & Briefing", phrase: "Bluetooth devices", desc: "Lists paired & connected Bluetooth peripherals" },
    { cat: "apex", label: "Apex & Briefing", phrase: "Battery health", desc: "Reports battery capacity, cycle wear & AC charging status" },
    { cat: "apex", label: "Apex & Briefing", phrase: "Extract screen colors", desc: "Captures dominant HEX color palette from screen or image" },
    { cat: "apex", label: "Apex & Briefing", phrase: "Record voice memo for 6 seconds", desc: "Saves a crisp .wav voice memo straight to your Desktop" },
    { cat: "music", label: "Music & Focus", phrase: "Play Blinding Lights", desc: "Streams direct inside HeyNova with synced 3-line lyrics" },
    { cat: "music", label: "Music & Focus", phrase: "Play rain sounds", desc: "Synthesizes procedural rain / brown / pink / ocean audio" },
    { cat: "music", label: "Music & Focus", phrase: "Start a 25 minute focus session", desc: "Launches animated circular countdown in notch" },
    { cat: "daily", label: "Memory & Undo", phrase: "Remember that my favorite language is Python", desc: "Stores facts permanently in local SQLite WAL memory" },
    { cat: "daily", label: "Memory & Undo", phrase: "Undo my last file cleanup", desc: "Rolls back batch renames & file edits safely from Undo Vault" },
    { cat: "daily", label: "Memory & Undo", phrase: "I spent 450 on coffee", desc: "Logs spending locally & exports monthly Excel reports" },
    { cat: "daily", label: "Memory & Undo", phrase: "Set an alarm for 7:30 am", desc: "Schedules clock alarm or 20-20-20 eye break reminder" },
    { cat: "daily", label: "Memory & Undo", phrase: "Go to standby", desc: "Tucks Nova quietly into sleep until you say \"Hey Nova\"" },
  ];

  const commandsGrid = $("#commandsGrid");
  const cmdSearch = $("#cmdSearch");
  let activeCat = "all";

  function renderCommands() {
    if (!commandsGrid) return;
    const q = (cmdSearch ? cmdSearch.value : "").trim().toLowerCase();
    const list = COMMANDS.filter((c) => {
      const catOk = activeCat === "all" || c.cat === activeCat;
      const textOk = !q || c.phrase.toLowerCase().includes(q) || c.desc.toLowerCase().includes(q) || c.label.toLowerCase().includes(q);
      return catOk && textOk;
    });

    commandsGrid.innerHTML = "";
    if (!list.length) {
      commandsGrid.innerHTML = `<div class="cmd-card"><span class="cmd-cat">No Match</span><span class="cmd-phrase">Try searching "hindi", "word", "pocket", "rag", or "wifi"</span></div>`;
      return;
    }

    list.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cmd-card";
      btn.innerHTML = `
        <div class="cmd-card-top">
          <span class="cmd-cat">${item.label}</span>
          <span class="cmd-copy-tag">Click to copy</span>
        </div>
        <span class="cmd-phrase">&ldquo;${item.phrase}&rdquo;</span>
        <span class="cmd-desc">${item.desc}</span>
      `;
      btn.addEventListener("click", () => {
        copyText(item.phrase, `Copied: "${item.phrase.slice(0, 38)}..."`);
        setShowcaseMode("listening");
        setTimeout(() => setShowcaseMode("speaking"), 550);
        setTimeout(() => setShowcaseMode("idle"), 1500);
      });
      commandsGrid.appendChild(btn);
    });
  }

  $$("#cmdTabs .cat-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      activeCat = tab.dataset.cat || "all";
      $$("#cmdTabs .cat-tab").forEach((t) => t.classList.toggle("active", t === tab));
      renderCommands();
    });
  });

  if (cmdSearch) {
    cmdSearch.addEventListener("input", renderCommands);
    window.addEventListener("keydown", (ev) => {
      if (ev.key === "/" && document.activeElement !== cmdSearch) {
        ev.preventDefault();
        cmdSearch.focus();
      }
    });
  }
  renderCommands();

  // 10. FAQ Accordion & Theme Toggle
  $$(".faq-q").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".faq-item");
      if (item) item.classList.toggle("open");
    });
  });

  const themeToggle = $("#themeToggle");
  const savedTheme = localStorage.getItem("heynova_theme");
  if (savedTheme === "light" || savedTheme === "dark") {
    document.documentElement.setAttribute("data-theme", savedTheme);
  }
  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("heynova_theme", next);
    });
  }

  // 11. Launch Film Cinema Player & Scene Chapters
  const showcaseVideo = $("#showcaseVideo");
  const videoPlayOverlay = $("#videoPlayOverlay");
  const videoFullscreenBtn = $("#videoFullscreenBtn");
  const videoStatusPill = $("#videoStatusPill");
  const chapterBtns = $$(".chapter-btn");

  if (showcaseVideo) {
    let pendingSeek = null;

    const startPlayback = () => {
      videoPlayOverlay?.classList.add("hidden");
      showcaseVideo.play().catch(() => {});
    };

    showcaseVideo.addEventListener("loadedmetadata", () => {
      if (pendingSeek !== null) {
        showcaseVideo.currentTime = pendingSeek;
        pendingSeek = null;
      }
    });

    videoPlayOverlay?.addEventListener("click", startPlayback);

    showcaseVideo.addEventListener("play", () => {
      videoPlayOverlay?.classList.add("hidden");
      if (videoStatusPill) videoStatusPill.textContent = "Playing • 60 FPS";
    });

    showcaseVideo.addEventListener("pause", () => {
      if (videoStatusPill && !showcaseVideo.ended) {
        videoStatusPill.textContent = "Paused • 60 FPS";
      }
    });

    showcaseVideo.addEventListener("ended", () => {
      videoPlayOverlay?.classList.remove("hidden");
      if (videoStatusPill) videoStatusPill.textContent = "Replay • 0:30";
    });

    showcaseVideo.addEventListener("timeupdate", () => {
      const t = showcaseVideo.currentTime || 0;
      let activeBtn = chapterBtns[0];
      chapterBtns.forEach((btn) => {
        const mark = Number(btn.dataset.time || 0);
        if (t >= mark - 0.15) activeBtn = btn;
      });
      chapterBtns.forEach((btn) => btn.classList.toggle("active", btn === activeBtn));
    });

    chapterBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetTime = Number(btn.dataset.time || 0);
        if (showcaseVideo.readyState >= 1) {
          showcaseVideo.currentTime = targetTime;
        } else {
          pendingSeek = targetTime;
        }
        chapterBtns.forEach((b) => b.classList.toggle("active", b === btn));
        startPlayback();
      });
    });

    videoFullscreenBtn?.addEventListener("click", () => {
      const vp = $("#cinemaViewport") || showcaseVideo;
      if (vp.requestFullscreen) {
        vp.requestFullscreen().catch(() => {});
      } else if (showcaseVideo.webkitEnterFullscreen) {
        showcaseVideo.webkitEnterFullscreen();
      }
    });
  }

  // 12. Smooth Scroll Reveal Observer
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("visible");
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.06 }
  );
  $$(".reveal").forEach((el) => io.observe(el));
})();
