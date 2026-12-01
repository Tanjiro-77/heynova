// Interactive Multi-Page Logic for HeyNova Flagship Showcase Website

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

  const STATE_META = {
    idle: {
      badge: "Tracking Cursor",
      title: "HeyNova",
      sub: "Move your cursor — watch the eyes follow you.",
    },
    listening: {
      badge: "Listening...",
      title: "Listening cleanly",
      sub: "7-bar voice wave responds live as you speak.",
    },
    thinking: {
      badge: "Thinking...",
      title: "Working on it",
      sub: "Expressive thinking curve + floating thought orbs.",
    },
    speaking: {
      badge: "Speaking...",
      title: "Speaking aloud",
      sub: "Crystal-clear voice + lip-synced animated mouth.",
    },
    music: {
      badge: "Now Playing",
      title: "Music + Synced Lyrics",
      sub: "Control playback and sing along right inside the notch.",
    },
    focus: {
      badge: "Focus 25m",
      title: "Focus Timer Active",
      sub: "Distraction-free Pomodoro countdown ring.",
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
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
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

  // 0. Mobile Nav Drawer & Portrait Monogram Fallback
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

  // 1. Live Clock inside Notch Mockup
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

  // 2. Real-Time Cursor Eye Tracking across ALL pages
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
    trackEyesFor(topFace, ev.clientX, ev.clientY, 4.5, 2.8);
    trackEyesFor(screenFace, ev.clientX, ev.clientY, 5.2, 3.2);
  }, { passive: true });

  // 3. Notch State Switcher
  function setShowcaseMode(mode) {
    currentMode = mode;
    const meta = STATE_META[mode] || STATE_META.idle;
    const faceState = mode === "music" || mode === "focus" ? "idle" : mode;

    if (liveNotch) liveNotch.setAttribute("data-state", faceState);
    if (topNotchLabel) topNotchLabel.textContent = meta.badge;
    if (screenNotch) screenNotch.setAttribute("data-state", mode);
    if (screenTitle) screenTitle.textContent = meta.title;
    if (screenSub) screenSub.textContent = meta.sub;

    $$(".mode-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === mode);
    });
  }

  $$(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      stopWordDemo();
      setShowcaseMode(btn.dataset.mode || "idle");
    });
  });

  if (liveNotch) {
    const cycleOrder = ["idle", "listening", "thinking", "speaking"];
    liveNotch.addEventListener("click", () => {
      stopWordDemo();
      const idx = cycleOrder.indexOf(currentMode);
      setShowcaseMode(cycleOrder[(idx + 1) % cycleOrder.length]);
    });
  }

  // 4. Interactive Voice -> Microsoft Word Live Typing Simulator (Prompts + Multilingual!)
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
    }, 900));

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
    }, 1850));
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

  // 5. Real Web Audio Procedural Soundscape Tester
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

  // 6. Searchable Command Explorer (commands.html)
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
    { cat: "office", label: "Office & Files", phrase: "Organize my Downloads folder", desc: "Sorts clutter into Images, Docs, Code, Audio, Archives" },
    { cat: "coding", label: "Coding & Dev", phrase: "Build a Python FastAPI app on Desktop and run tests", desc: "Scaffolds modular files and verifies execution" },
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
    { cat: "music", label: "Music & Focus", phrase: "Play Blinding Lights", desc: "Streams direct inside HeyNova with synced lyrics" },
    { cat: "music", label: "Music & Focus", phrase: "Play rain sounds", desc: "Synthesizes procedural rain / brown / pink / ocean audio" },
    { cat: "music", label: "Music & Focus", phrase: "Start a 25 minute focus session", desc: "Launches animated circular countdown in notch" },
    { cat: "daily", label: "Memory & Life", phrase: "Remember that my favorite language is Python", desc: "Stores facts permanently in local SQLite memory" },
    { cat: "daily", label: "Memory & Life", phrase: "I spent 450 on coffee", desc: "Logs spending locally & exports monthly Excel reports" },
    { cat: "daily", label: "Memory & Life", phrase: "Set an alarm for 7:30 am", desc: "Schedules clock alarm or 20-20-20 eye break reminder" },
    { cat: "daily", label: "Memory & Life", phrase: "Go to standby", desc: "Tucks Nova quietly into sleep until you say \"Hey Nova\"" },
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
      commandsGrid.innerHTML = `<div class="cmd-card"><span class="cmd-cat">No Match</span><span class="cmd-phrase">Try searching "hindi", "word", "excel", or "wifi"</span></div>`;
      return;
    }

    list.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cmd-card";
      btn.innerHTML = `
        <span class="cmd-cat">${item.label}</span>
        <span class="cmd-phrase">&ldquo;${item.phrase}&rdquo;</span>
        <span class="cmd-desc">${item.desc}</span>
      `;
      btn.addEventListener("click", () => copyText(item.phrase, `Copied: "${item.phrase.slice(0, 38)}..."`));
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

  if (cmdSearch) cmdSearch.addEventListener("input", renderCommands);
  renderCommands();

  // 7. FAQ Accordion & Theme Toggle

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

  // 8. Smooth Scroll Reveal Observer
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("visible");
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08 }
  );
  $$(".reveal").forEach((el) => io.observe(el));
})();
