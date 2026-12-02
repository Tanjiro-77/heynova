/**
 * HeyNova 3D Spatial Showcase Engine (Three.js WebGL + Graceful 2D Fallback)
 * Powers:
 *  - Global 3D ambient neural starfield (#bg3dCanvas)
 *  - Hero interactive 3D HeyNova Notch / Dynamic Island hardware & ecosystem (#hero3dCanvas)
 *  - Features 3D exploded 5-layer architecture stack (#arch3dCanvas)
 *  - Creator 3D engineering constellation (#creator3dCanvas)
 *  - Download 3D platform core (#download3dCanvas)
 */

import * as THREE from "./vendor/three.module.js";

const CAM_PRESETS = {
  hero: { theta: 0.22, phi: 1.45, dist: 6.95 },
  front: { theta: 0.0, phi: 1.54, dist: 6.3 },
  side: { theta: 1.12, phi: 1.42, dist: 6.4 },
  rear: { theta: Math.PI - 0.16, phi: 1.46, dist: 6.4 },
};

let _webglSupported = null;
function isWebGLSupported() {
  if (_webglSupported !== null) return _webglSupported;
  try {
    const probe = document.createElement("canvas");
    const gl = probe.getContext("webgl2") || probe.getContext("webgl");
    _webglSupported = Boolean(gl);
  } catch {
    _webglSupported = false;
  }
  return _webglSupported;
}

function createRenderer(canvas, alpha = true) {
  if (!isWebGLSupported()) return null;
  try {
    const renderer = new THREE.WebGLRenderer({
      canvas,
      alpha,
      antialias: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    return renderer;
  } catch {
    return null;
  }
}

function attachDragOrbit(el, state) {
  let dragging = false;
  let lastX = 0;
  let lastY = 0;

  el.addEventListener("pointerdown", (ev) => {
    dragging = true;
    lastX = ev.clientX;
    lastY = ev.clientY;
    el.setPointerCapture?.(ev.pointerId);
  });

  window.addEventListener("pointermove", (ev) => {
    if (!dragging) return;
    const dx = ev.clientX - lastX;
    const dy = ev.clientY - lastY;
    lastX = ev.clientX;
    lastY = ev.clientY;
    state.targetTheta -= dx * 0.0085;
    state.targetPhi = Math.max(0.65, Math.min(2.35, state.targetPhi - dy * 0.0065));
    state.userInteracted = true;
  });

  window.addEventListener("pointerup", () => {
    dragging = false;
  });

  el.addEventListener("dblclick", () => {
    const p = CAM_PRESETS.hero;
    state.targetTheta = p.theta;
    state.targetPhi = p.phi;
    state.targetDist = p.dist;
    state.userInteracted = false;
  });
}

function roundedRectShape(w, h, r) {
  const s = new THREE.Shape();
  const x = -w / 2;
  const y = -h / 2;
  const rr = Math.min(r, w / 2, h / 2);
  s.moveTo(x + rr, y);
  s.lineTo(x + w - rr, y);
  s.quadraticCurveTo(x + w, y, x + w, y + rr);
  s.lineTo(x + w, y + h - rr);
  s.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
  s.lineTo(x + rr, y + h);
  s.quadraticCurveTo(x, y + h, x, y + h - rr);
  s.lineTo(x, y + rr);
  s.quadraticCurveTo(x, y, x + rr, y);
  return s;
}

function notchConcaveShape(w, h) {
  const s = new THREE.Shape();
  const hw = w / 2;
  const hh = h / 2;
  const ear = 0.28;
  const br = 0.42;
  s.moveTo(-hw - ear, hh);
  s.quadraticCurveTo(-hw, hh, -hw, hh - ear);
  s.lineTo(-hw, -hh + br);
  s.quadraticCurveTo(-hw, -hh, -hw + br, -hh);
  s.lineTo(hw - br, -hh);
  s.quadraticCurveTo(hw, -hh, hw, -hh + br);
  s.lineTo(hw, hh - ear);
  s.quadraticCurveTo(hw, hh, hw + ear, hh);
  s.closePath();
  return s;
}

function drawRoundRect(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function makeCardTexture(title, subtitle, accentHex, lines = []) {
  const c = document.createElement("canvas");
  c.width = 512;
  c.height = 320;
  const ctx = c.getContext("2d");

  ctx.fillStyle = "#080d1a";
  drawRoundRect(ctx, 8, 8, 496, 304, 28);
  ctx.fill();

  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 3;
  ctx.stroke();

  const grad = ctx.createLinearGradient(0, 0, 512, 320);
  grad.addColorStop(0, `${accentHex}33`);
  grad.addColorStop(1, "rgba(10,15,28,0)");
  ctx.fillStyle = grad;
  ctx.fill();

  ctx.fillStyle = accentHex;
  ctx.font = "700 22px 'JetBrains Mono', monospace";
  ctx.fillText(title, 34, 58);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 30px 'Plus Jakarta Sans', sans-serif";
  ctx.fillText(subtitle, 34, 102);

  ctx.fillStyle = "#94a3b8";
  ctx.font = "500 20px 'Inter', sans-serif";
  lines.forEach((line, idx) => {
    ctx.fillText(line, 34, 152 + idx * 34);
  });

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeRearSpecTexture() {
  const c = document.createElement("canvas");
  c.width = 1024;
  c.height = 440;
  const ctx = c.getContext("2d");

  ctx.fillStyle = "#080b13";
  ctx.fillRect(0, 0, c.width, c.height);

  ctx.strokeStyle = "rgba(34, 232, 255, 0.45)";
  ctx.lineWidth = 4;
  drawRoundRect(ctx, 28, 28, c.width - 56, c.height - 56, 48);
  ctx.stroke();

  ctx.fillStyle = "#22e8ff";
  ctx.font = "700 28px 'JetBrains Mono', monospace";
  ctx.textAlign = "center";
  ctx.fillText("HEYNOVA • EDITION v2.0.0", c.width / 2, 130);

  ctx.fillStyle = "#f8fafc";
  ctx.font = "800 54px 'Plus Jakarta Sans', sans-serif";
  ctx.fillText("DESIGNED BY ARNAV KHARI", c.width / 2, 212);

  ctx.fillStyle = "#94a3b8";
  ctx.font = "600 24px 'JetBrains Mono', monospace";
  ctx.fillText("152+ TOOLS • 16+ LANGUAGES • LOCAL SQLITE + RAG", c.width / 2, 286);

  ctx.fillStyle = "#34d399";
  ctx.font = "700 22px 'JetBrains Mono', monospace";
  ctx.fillText("HYBRID OLLAMA + GEMINI ENGINE • 60 FPS OLED", c.width / 2, 342);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/* ==========================================================================
   1. Ambient 3D Neural Starfield Background
   ========================================================================== */
export function initBg3D(canvas) {
  if (!canvas) return;
  const renderer = createRenderer(canvas, true);
  if (!renderer) return;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 100);
  camera.position.z = 12;

  const count = 420;
  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  const palette = [
    new THREE.Color("#22e8ff"),
    new THREE.Color("#818cf8"),
    new THREE.Color("#38bdf8"),
    new THREE.Color("#f472b6"),
  ];

  for (let i = 0; i < count; i++) {
    positions[i * 3] = (Math.random() - 0.5) * 28;
    positions[i * 3 + 1] = (Math.random() - 0.5) * 20;
    positions[i * 3 + 2] = (Math.random() - 0.5) * 16;
    const col = palette[i % palette.length];
    colors[i * 3] = col.r;
    colors[i * 3 + 1] = col.g;
    colors[i * 3 + 2] = col.b;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));

  const mat = new THREE.PointsMaterial({
    size: 0.08,
    vertexColors: true,
    transparent: true,
    opacity: 0.65,
    depthWrite: false,
  });

  const points = new THREE.Points(geo, mat);
  scene.add(points);

  let mx = 0;
  let my = 0;
  window.addEventListener("pointermove", (ev) => {
    mx = (ev.clientX / window.innerWidth - 0.5) * 1.4;
    my = (ev.clientY / window.innerHeight - 0.5) * 0.9;
  }, { passive: true });

  const resize = () => {
    const w = window.innerWidth;
    const h = window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
  };
  resize();
  window.addEventListener("resize", resize);

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clock = new THREE.Clock();

  function tick() {
    if (!reduced) {
      const t = clock.getElapsedTime();
      points.rotation.y = t * 0.025 + mx * 0.14;
      points.rotation.x = Math.sin(t * 0.12) * 0.04 - my * 0.12;
      const isLight = document.documentElement.getAttribute("data-theme") === "light";
      mat.opacity = isLight ? 0.32 : 0.62;
    }
    renderer.render(scene, camera);
    requestAnimationFrame(tick);
  }
  tick();
}

/* ==========================================================================
   2. Flagship Hero 3D HeyNova Device + Ecosystem Showcase
   ========================================================================== */
export function initHero3D(canvas, hooks = {}) {
  if (!canvas) return null;

  const state = {
    shape: "notch", // "notch" | "island"
    bodyColor: "#000000",
    eyeColor: "#22E8FF",
    outfit: "none", // "none" | "headphones" | "shades" | "crown" | "cat_ears" | "halo"
    mode: "idle", // "idle" | "listening" | "thinking" | "speaking" | "music" | "focus" | "love" | "celebrate" | "singing"
    lookX: 0,
    lookY: 0,
    targetLookX: 0,
    targetLookY: 0,
    targetTheta: CAM_PRESETS.hero.theta,
    targetPhi: CAM_PRESETS.hero.phi,
    targetDist: CAM_PRESETS.hero.dist,
    theta: CAM_PRESETS.hero.theta,
    phi: CAM_PRESETS.hero.phi,
    dist: CAM_PRESETS.hero.dist,
    userInteracted: false,
    blinkProgress: 0,
    nextBlinkAt: 2.8,
  };

  const renderer = createRenderer(canvas, true);
  if (!renderer) {
    return initHero2DFallback(canvas, state);
  }

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1.4, 0.1, 100);

  // Studio 3-Point Lighting + Cyan Rim
  const ambient = new THREE.AmbientLight(0xffffff, 0.72);
  scene.add(ambient);

  const keyLight = new THREE.DirectionalLight(0xffffff, 1.9);
  keyLight.position.set(4.5, 6.2, 7.2);
  scene.add(keyLight);

  const rimCyan = new THREE.PointLight(0x22e8ff, 12, 16);
  rimCyan.position.set(-4.2, 2.2, 3.2);
  scene.add(rimCyan);

  const rimIndigo = new THREE.PointLight(0x818cf8, 10, 16);
  rimIndigo.position.set(4.4, -2.0, -3.5);
  scene.add(rimIndigo);

  // Main Device Assembly
  const rootGroup = new THREE.Group();
  scene.add(rootGroup);

  const deviceGroup = new THREE.Group();
  rootGroup.add(deviceGroup);

  // Materials
  const bodyMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(state.bodyColor),
    metalness: 0.62,
    roughness: 0.24,
    clearcoat: 0.85,
    clearcoatRoughness: 0.14,
  });

  const rimMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color("#22e8ff"),
    emissive: new THREE.Color("#22e8ff"),
    emissiveIntensity: 0.85,
    metalness: 0.4,
    roughness: 0.2,
  });

  // Live OLED Screen Canvas Texture
  const oledCanvas = document.createElement("canvas");
  oledCanvas.width = 1024;
  oledCanvas.height = 440;
  const oledCtx = oledCanvas.getContext("2d");
  const oledTex = new THREE.CanvasTexture(oledCanvas);
  oledTex.colorSpace = THREE.SRGBColorSpace;

  const oledMat = new THREE.MeshBasicMaterial({ map: oledTex });
  const rearMat = new THREE.MeshStandardMaterial({
    map: makeRearSpecTexture(),
    metalness: 0.45,
    roughness: 0.35,
  });

  // Build both Notch & Island body shells inside chassisGroup
  const chassisNotch = new THREE.Mesh(
    new THREE.ExtrudeGeometry(notchConcaveShape(3.55, 1.48), {
      depth: 0.34,
      bevelEnabled: true,
      bevelThickness: 0.07,
      bevelSize: 0.06,
      bevelSegments: 5,
    }),
    bodyMat
  );
  chassisNotch.geometry.translate(0, 0, -0.17);

  const chassisIsland = new THREE.Mesh(
    new THREE.ExtrudeGeometry(roundedRectShape(3.55, 1.48, 0.72), {
      depth: 0.34,
      bevelEnabled: true,
      bevelThickness: 0.08,
      bevelSize: 0.06,
      bevelSegments: 6,
    }),
    bodyMat
  );
  chassisIsland.geometry.translate(0, 0, -0.17);
  chassisIsland.visible = false;

  // Metallic Glowing Perimeter Trim
  const notchTrim = new THREE.Mesh(
    new THREE.TorusGeometry(0.18, 0.015, 8, 48),
    rimMat
  );
  notchTrim.visible = false;

  const rimIslandRing = new THREE.Mesh(
    new THREE.ExtrudeGeometry(roundedRectShape(3.62, 1.54, 0.75), {
      depth: 0.04,
      bevelEnabled: false,
    }),
    rimMat
  );
  rimIslandRing.geometry.translate(0, 0, -0.02);
  rimIslandRing.scale.set(1.01, 1.01, 1);
  rimIslandRing.visible = false;

  // OLED Front Display Plane
  const oledGeo = new THREE.ShapeGeometry(roundedRectShape(3.26, 1.24, 0.52));
  // Normalize UVs on ShapeGeometry to [0, 1]
  const uvAttr = oledGeo.attributes.uv;
  const posAttr = oledGeo.attributes.position;
  for (let i = 0; i < posAttr.count; i++) {
    const px = posAttr.getX(i);
    const py = posAttr.getY(i);
    uvAttr.setXY(i, (px + 1.63) / 3.26, (py + 0.62) / 1.24);
  }
  const oledScreen = new THREE.Mesh(oledGeo, oledMat);
  oledScreen.position.z = 0.252;

  // Specular protective glass gloss layer
  const glassMesh = new THREE.Mesh(
    oledGeo,
    new THREE.MeshPhysicalMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.08,
      roughness: 0.05,
      metalness: 0.1,
      clearcoat: 1.0,
    })
  );
  glassMesh.position.z = 0.258;

  // Rear Spec Plate
  const rearPlate = new THREE.Mesh(oledGeo, rearMat);
  rearPlate.rotation.y = Math.PI;
  rearPlate.position.z = -0.252;

  // Subtle side neon accent bars
  const sideBarGeo = new THREE.BoxGeometry(0.05, 0.72, 0.14);
  const leftSideGlow = new THREE.Mesh(sideBarGeo, rimMat);
  leftSideGlow.position.set(-1.84, -0.05, 0);
  const rightSideGlow = new THREE.Mesh(sideBarGeo, rimMat);
  rightSideGlow.position.set(1.84, -0.05, 0);

  deviceGroup.add(
    chassisNotch,
    chassisIsland,
    rimIslandRing,
    oledScreen,
    glassMesh,
    rearPlate,
    leftSideGlow,
    rightSideGlow
  );

  // =========================================================================
  // 3D Outfits / Accessories attached cleanly to deviceGroup
  // =========================================================================
  const outfitGroups = {};

  // Headphones
  const hpGroup = new THREE.Group();
  const hpMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.8, roughness: 0.2 });
  const hpAccent = new THREE.MeshStandardMaterial({ color: 0x22e8ff, emissive: 0x22e8ff, emissiveIntensity: 0.9 });
  const hpBand = new THREE.Mesh(new THREE.TorusGeometry(1.92, 0.075, 16, 48, Math.PI), hpMat);
  hpBand.position.y = 0.22;
  const cupL = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 0.26, 28), hpMat);
  cupL.rotation.z = Math.PI / 2;
  cupL.position.set(-1.98, 0.02, 0);
  const cupR = cupL.clone();
  cupR.position.x = 1.98;
  const ringL = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.028, 12, 32), hpAccent);
  ringL.rotation.y = Math.PI / 2;
  ringL.position.set(-2.12, 0.02, 0);
  const ringR = ringL.clone();
  ringR.position.x = 2.12;
  hpGroup.add(hpBand, cupL, cupR, ringL, ringR);
  hpGroup.visible = false;
  deviceGroup.add(hpGroup);
  outfitGroups.headphones = hpGroup;

  // Shades
  const shadesGroup = new THREE.Group();
  const lensMat = new THREE.MeshPhysicalMaterial({
    color: 0x050914,
    metalness: 0.9,
    roughness: 0.08,
    clearcoat: 1.0,
    transparent: true,
    opacity: 0.88,
  });
  const frameMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.7, roughness: 0.25 });
  const lensGeo = new THREE.BoxGeometry(1.06, 0.56, 0.05);
  const lensL = new THREE.Mesh(lensGeo, lensMat);
  lensL.position.set(-0.62, 0.12, 0.34);
  const lensR = new THREE.Mesh(lensGeo, lensMat);
  lensR.position.set(0.62, 0.12, 0.34);
  const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.09, 0.06), frameMat);
  bridge.position.set(0, 0.22, 0.34);
  const brow = new THREE.Mesh(new THREE.BoxGeometry(2.38, 0.08, 0.06), frameMat);
  brow.position.set(0, 0.40, 0.34);
  shadesGroup.add(lensL, lensR, bridge, brow);
  shadesGroup.visible = false;
  deviceGroup.add(shadesGroup);
  outfitGroups.shades = shadesGroup;

  // Crown
  const crownGroup = new THREE.Group();
  const goldMat = new THREE.MeshStandardMaterial({
    color: 0xfacc15,
    emissive: 0xca8a04,
    emissiveIntensity: 0.35,
    metalness: 0.88,
    roughness: 0.18,
  });
  const crownBase = new THREE.Mesh(new THREE.CylinderGeometry(0.64, 0.54, 0.28, 12), goldMat);
  crownBase.position.set(0, 0.96, 0);
  crownGroup.add(crownBase);
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * Math.PI * 2;
    const spike = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.36, 8), goldMat);
    spike.position.set(Math.cos(a) * 0.52, 1.24, Math.sin(a) * 0.38);
    crownGroup.add(spike);
  }
  crownGroup.visible = false;
  deviceGroup.add(crownGroup);
  outfitGroups.crown = crownGroup;

  // Cat Ears
  const catGroup = new THREE.Group();
  const catShell = new THREE.MeshStandardMaterial({ color: 0x111827, metalness: 0.55, roughness: 0.3 });
  const catInner = new THREE.MeshStandardMaterial({ color: 0xf472b6, emissive: 0xf472b6, emissiveIntensity: 0.7 });
  [-1, 1].forEach((side) => {
    const ear = new THREE.Mesh(new THREE.ConeGeometry(0.34, 0.64, 4), catShell);
    ear.position.set(side * 1.18, 1.02, 0.02);
    ear.rotation.y = Math.PI / 4;
    ear.rotation.z = -side * 0.22;
    const inner = new THREE.Mesh(new THREE.ConeGeometry(0.18, 0.38, 4), catInner);
    inner.position.set(side * 1.18, 0.98, 0.13);
    inner.rotation.y = Math.PI / 4;
    inner.rotation.z = -side * 0.22;
    catGroup.add(ear, inner);
  });
  catGroup.visible = false;
  deviceGroup.add(catGroup);
  outfitGroups.cat_ears = catGroup;

  // Halo
  const haloGroup = new THREE.Group();
  const haloMat = new THREE.MeshStandardMaterial({
    color: 0xfde047,
    emissive: 0xfde047,
    emissiveIntensity: 1.15,
    metalness: 0.3,
    roughness: 0.15,
  });
  const haloMesh = new THREE.Mesh(new THREE.TorusGeometry(0.86, 0.055, 16, 48), haloMat);
  haloMesh.rotation.x = Math.PI / 2;
  haloMesh.position.set(0, 1.22, 0);
  haloGroup.add(haloMesh);
  haloGroup.visible = false;
  deviceGroup.add(haloGroup);
  outfitGroups.halo = haloGroup;

  // =========================================================================
  // 3D Floating Ecosystem Satellites Orbiting HeyNova
  // =========================================================================
  const satellites = new THREE.Group();
  rootGroup.add(satellites);

  // Word Sync Floating Card
  const wordCard = new THREE.Mesh(
    new THREE.PlaneGeometry(1.32, 0.82),
    new THREE.MeshBasicMaterial({
      map: makeCardTexture("VOICE → WORD", "Live Sync", "#38bdf8", [
        "16+ Spoken Languages",
        "Streams word-by-word",
        "Auto-detects CJK & Hindi",
      ]),
      transparent: true,
      opacity: 0.92,
      side: THREE.DoubleSide,
    })
  );
  wordCard.position.set(-2.12, 0.94, -0.75);
  wordCard.rotation.y = 0.34;
  satellites.add(wordCard);

  // Office Studio Floating Card
  const officeCard = new THREE.Mesh(
    new THREE.PlaneGeometry(1.32, 0.82),
    new THREE.MeshBasicMaterial({
      map: makeCardTexture("OFFICE & TOOLS", "152+ Actions", "#f97316", [
        "16:9 PowerPoint (.pptx)",
        "Formula Excel (.xlsx)",
        "Browser CDP + UIA",
      ]),
      transparent: true,
      opacity: 0.92,
      side: THREE.DoubleSide,
    })
  );
  officeCard.position.set(2.12, 0.84, -0.72);
  officeCard.rotation.y = -0.34;
  satellites.add(officeCard);

  // Pocket Remote / Local AI Floating Card
  const remoteCard = new THREE.Mesh(
    new THREE.PlaneGeometry(1.28, 0.78),
    new THREE.MeshBasicMaterial({
      map: makeCardTexture("HYBRID + POCKET", "Zero-Limit AI", "#34d399", [
        "Local Ollama + Gemini",
        "Phone QR Pocket Remote",
        "Meeting Copilot + RAG",
      ]),
      transparent: true,
      opacity: 0.92,
      side: THREE.DoubleSide,
    })
  );
  remoteCard.position.set(1.98, -0.98, 0.32);
  remoteCard.rotation.y = -0.28;
  satellites.add(remoteCard);

  // Neural Core Wireframe Icosahedron (Lower Left)
  const neuralGroup = new THREE.Group();
  neuralGroup.position.set(-2.05, -0.96, 0.28);
  const neuralWire = new THREE.Mesh(
    new THREE.IcosahedronGeometry(0.42, 1),
    new THREE.MeshBasicMaterial({ color: 0x22e8ff, wireframe: true, transparent: true, opacity: 0.75 })
  );
  const neuralInner = new THREE.Mesh(
    new THREE.SphereGeometry(0.20, 20, 20),
    new THREE.MeshStandardMaterial({ color: 0x818cf8, emissive: 0x22e8ff, emissiveIntensity: 1.2 })
  );
  neuralGroup.add(neuralWire, neuralInner);
  satellites.add(neuralGroup);

  // Orbiting Neon Ring around the entire device
  const orbitRing = new THREE.Mesh(
    new THREE.TorusGeometry(2.68, 0.012, 12, 96),
    new THREE.MeshBasicMaterial({ color: 0x22e8ff, transparent: true, opacity: 0.28 })
  );
  orbitRing.rotation.x = Math.PI / 2.28;
  orbitRing.rotation.y = 0.14;
  rootGroup.add(orbitRing);

  // 3D Dynamic Particle Burst Pool (hearts, notes, sparkles, orbs)
  const burstGroup = new THREE.Group();
  rootGroup.add(burstGroup);
  const burstItems = [];
  const orbGeo = new THREE.OctahedronGeometry(0.08, 0);
  for (let i = 0; i < 24; i++) {
    const m = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({ color: 0x22e8ff, transparent: true, opacity: 0.85 })
    );
    const angle = (i / 24) * Math.PI * 2;
    const rad = 2.0 + (i % 3) * 0.42;
    m.position.set(Math.cos(angle) * rad, Math.sin(angle) * 0.9, (Math.random() - 0.5) * 1.1);
    burstGroup.add(m);
    burstItems.push({ mesh: m, angle, rad, speed: 0.4 + (i % 4) * 0.18, yOff: (i % 5) * 0.2 });
  }

  // Cursor Tracking over Viewport & Window
  const vpEl = canvas.parentElement || canvas;
  attachDragOrbit(vpEl, state);

  window.addEventListener("mousemove", (ev) => {
    const rect = canvas.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    state.targetLookX = Math.max(-1, Math.min(1, (ev.clientX - cx) / 360));
    state.targetLookY = Math.max(-1, Math.min(1, (ev.clientY - cy) / 260));
  }, { passive: true });

  // Resize Handling
  const resize = () => {
    const rect = vpEl.getBoundingClientRect();
    const w = Math.max(300, rect.width);
    const h = Math.max(360, rect.height);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  const ro = new ResizeObserver(resize);
  ro.observe(vpEl);

  // =========================================================================
  // Dynamic 60 FPS OLED Face Renderer onto CanvasTexture
  // =========================================================================
  function renderOledFace(t, dt) {
    const ctx = oledCtx;
    const W = oledCanvas.width;
    const H = oledCanvas.height;

    ctx.fillStyle = "#04060c";
    ctx.fillRect(0, 0, W, H);

    // Subtle OLED radial ambient glow
    const accentMap = {
      idle: state.eyeColor,
      listening: "#f97316",
      thinking: "#a78bfa",
      speaking: "#22e8ff",
      music: "#fb7185",
      focus: "#ef4444",
      love: "#fb7185",
      celebrate: "#facc15",
      singing: "#38bdf8",
    };
    const glowHex = accentMap[state.mode] || state.eyeColor;

    const bgGlow = ctx.createRadialGradient(W / 2, H / 2, 20, W / 2, H / 2, W * 0.55);
    bgGlow.addColorStop(0, `${glowHex}26`);
    bgGlow.addColorStop(1, "rgba(4,6,12,0)");
    ctx.fillStyle = bgGlow;
    ctx.fillRect(0, 0, W, H);

    // Blink timing
    if (state.mode === "idle") {
      if (t >= state.nextBlinkAt) {
        state.blinkProgress += dt * 7.5;
        if (state.blinkProgress >= Math.PI) {
          state.blinkProgress = 0;
          state.nextBlinkAt = t + 2.6 + Math.random() * 2.4;
        }
      }
    } else {
      state.blinkProgress = 0;
    }

    const blinkScale = 1 - Math.sin(state.blinkProgress) * 0.88;
    const lx = state.lookX * 42;
    const ly = state.lookY * 26;

    // Top status pill bar inside OLED
    ctx.fillStyle = "rgba(255,255,255,0.08)";
    drawRoundRect(ctx, 44, 28, 224, 42, 21);
    ctx.fill();
    ctx.fillStyle = glowHex;
    ctx.beginPath();
    ctx.arc(68, 49, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "700 20px 'JetBrains Mono', monospace";
    ctx.textAlign = "left";
    ctx.fillText(state.mode.toUpperCase(), 88, 56);

    ctx.fillStyle = "#94a3b8";
    ctx.font = "600 20px 'JetBrains Mono', monospace";
    ctx.textAlign = "right";
    ctx.fillText("HEYNOVA OLED", W - 46, 56);

    // Mode-specific OLED graphics
    if (state.mode === "music") {
      // Sunset Album Art + Synced Lyrics
      const artGrad = ctx.createLinearGradient(80, 120, 260, 320);
      artGrad.addColorStop(0, "#fde047");
      artGrad.addColorStop(0.5, "#f97316");
      artGrad.addColorStop(1, "#7e22ce");
      ctx.fillStyle = artGrad;
      drawRoundRect(ctx, 84, 124, 196, 196, 28);
      ctx.fill();

      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "left";
      ctx.font = "800 38px 'Plus Jakarta Sans', sans-serif";
      ctx.fillText("Golden Hour", 316, 174);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "600 24px 'Inter', sans-serif";
      ctx.fillText("HeyNova Stream • Synced Lyrics", 316, 214);

      ctx.fillStyle = "#fb7185";
      ctx.font = "700 28px 'Plus Jakarta Sans', sans-serif";
      ctx.fillText("♪ And everything slows right down ♪", 316, 272);

      // Equalizer Bars
      for (let i = 0; i < 16; i++) {
        const bh = 16 + Math.abs(Math.sin(t * 6.2 + i * 0.55)) * 42;
        ctx.fillStyle = i % 2 === 0 ? "#22e8ff" : "#fb7185";
        drawRoundRect(ctx, 316 + i * 36, 344 - bh, 18, bh, 9);
        ctx.fill();
      }
    } else if (state.mode === "focus") {
      // Circular Pomodoro Ring
      const cx = 240;
      const cy = 245;
      ctx.strokeStyle = "rgba(239, 68, 68, 0.25)";
      ctx.lineWidth = 18;
      ctx.beginPath();
      ctx.arc(cx, cy, 88, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = "#ef4444";
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.arc(cx, cy, 88, -Math.PI / 2, -Math.PI / 2 + Math.PI * 1.62);
      ctx.stroke();

      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "center";
      ctx.font = "800 44px 'JetBrains Mono', monospace";
      ctx.fillText("24:58", cx, cy + 14);

      ctx.textAlign = "left";
      ctx.fillStyle = "#ffffff";
      ctx.font = "800 42px 'Plus Jakarta Sans', sans-serif";
      ctx.fillText("Deep Work Session", 390, 224);
      ctx.fillStyle = "#fca5a5";
      ctx.font = "600 25px 'Inter', sans-serif";
      ctx.fillText("Procedural Brown Noise Active • DND On", 390, 272);
    } else {
      // Expressive Cozmo/OLED Block Eyes
      const eyeY = state.mode === "listening" || state.mode === "speaking" ? 190 : 225;
      const eyeW = 76;
      const eyeH = Math.max(12, 128 * blinkScale);
      const eyeSep = 128;
      const exL = W / 2 - eyeSep + (state.mode === "thinking" ? Math.sin(t * 2.2) * 28 : lx);
      const exR = W / 2 + eyeSep + (state.mode === "thinking" ? Math.sin(t * 2.2) * 28 : lx);
      const ey = eyeY + (state.mode === "thinking" ? -18 : ly);

      if (state.mode === "love") {
        // Heart Eyes
        [exL, exR].forEach((hx) => {
          ctx.save();
          ctx.translate(hx, ey);
          const sc = 1 + Math.sin(t * 6) * 0.08;
          ctx.scale(sc, sc);
          ctx.shadowColor = "#fb7185";
          ctx.shadowBlur = 28;
          ctx.fillStyle = "#fb7185";
          ctx.beginPath();
          ctx.moveTo(0, 34);
          ctx.bezierCurveTo(-56, -8, -48, -56, 0, -24);
          ctx.bezierCurveTo(48, -56, 56, -8, 0, 34);
          ctx.fill();
          ctx.restore();
        });
      } else if (state.mode === "celebrate" || state.mode === "singing") {
        // Happy Crescent Arch Eyes (matching logo.png!)
        [exL, exR].forEach((ax) => {
          ctx.save();
          ctx.shadowColor = glowHex;
          ctx.shadowBlur = 24;
          ctx.strokeStyle = glowHex;
          ctx.lineWidth = 24;
          ctx.lineCap = "round";
          ctx.beginPath();
          ctx.arc(ax, ey + 24, 46, Math.PI * 1.12, Math.PI * 1.88);
          ctx.stroke();
          ctx.restore();
        });
      } else {
        // Glowing Cozmo Rounded Block Eyes
        [
          { x: exL, h: eyeH },
          { x: exR, h: state.mode === "thinking" ? eyeH * 0.72 : eyeH },
        ].forEach((eye) => {
          ctx.save();
          ctx.shadowColor = glowHex;
          ctx.shadowBlur = 32;
          ctx.fillStyle = glowHex;
          drawRoundRect(ctx, eye.x - eyeW / 2, ey - eye.h / 2, eyeW, eye.h, 28);
          ctx.fill();

          // Gloss highlight band
          ctx.fillStyle = "rgba(255,255,255,0.35)";
          drawRoundRect(ctx, eye.x - eyeW / 2 + 8, ey - eye.h / 2 + 6, eyeW - 16, Math.max(8, eye.h * 0.22), 10);
          ctx.fill();
          ctx.restore();
        });
      }

      // Lower Face Feature by Mode
      if (state.mode === "listening") {
        const bars = 11;
        for (let i = 0; i < bars; i++) {
          const bh = 18 + Math.abs(Math.sin(t * 7.5 + i * 0.6)) * 54;
          ctx.fillStyle = i >= 4 && i <= 6 ? "#fb923c" : "#f97316";
          drawRoundRect(ctx, W / 2 - (bars * 26) / 2 + i * 26, 355 - bh / 2, 14, bh, 7);
          ctx.fill();
        }
      } else if (state.mode === "thinking") {
        ctx.strokeStyle = "#e2e8f0";
        ctx.lineWidth = 10;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(W / 2 - 48, 345);
        ctx.quadraticCurveTo(W / 2, 315 + Math.sin(t * 3.5) * 14, W / 2 + 48, 345);
        ctx.stroke();

        // Floating Thought Orbs
        for (let i = 0; i < 4; i++) {
          const prog = ((t * 0.8 + i * 0.25) % 1);
          ctx.fillStyle = i % 2 === 0 ? `rgba(196, 181, 253, ${1 - prog})` : `rgba(34, 232, 255, ${1 - prog})`;
          ctx.beginPath();
          ctx.arc(W / 2 + 230 + i * 26, 290 - prog * 110, 8 + i * 2, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (state.mode === "speaking" || state.mode === "singing") {
        const jaw = 18 + Math.abs(Math.sin(t * 11.5)) * 42;
        ctx.fillStyle = "#ffffff";
        drawRoundRect(ctx, W / 2 - 46, 326 - jaw * 0.3, 92, jaw, 22);
        ctx.fill();
        ctx.fillStyle = "#fb7185";
        drawRoundRect(ctx, W / 2 - 24, 326 + jaw * 0.12, 48, Math.max(8, jaw * 0.4), 12);
        ctx.fill();
      }
    }

    // Subtle OLED scanlines
    ctx.fillStyle = "rgba(255,255,255,0.022)";
    for (let y = 0; y < H; y += 8) {
      ctx.fillRect(0, y, W, 2);
    }

    oledTex.needsUpdate = true;
  }

  // Update visual props when user customizes Look
  function syncVisualProps() {
    const isIsland = state.shape === "island";
    chassisNotch.visible = !isIsland;
    chassisIsland.visible = isIsland;
    rimIslandRing.visible = isIsland;
    bodyMat.color.set(state.bodyColor);

    const accentByMode = {
      listening: "#f97316",
      thinking: "#a78bfa",
      love: "#fb7185",
      celebrate: "#facc15",
      focus: "#ef4444",
    };
    const activeGlow = accentByMode[state.mode] || state.eyeColor;
    rimMat.color.set(activeGlow);
    rimMat.emissive.set(activeGlow);
    rimCyan.color.set(activeGlow);

    Object.entries(outfitGroups).forEach(([k, grp]) => {
      grp.visible = state.outfit === k;
    });
  }
  syncVisualProps();

  // Animation Loop
  const clock = new THREE.Clock();
  let lastT = 0;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function animate() {
    const t = clock.getElapsedTime();
    const dt = Math.min(0.05, t - lastT);
    lastT = t;

    state.lookX += (state.targetLookX - state.lookX) * 0.16;
    state.lookY += (state.targetLookY - state.lookY) * 0.16;

    // Smoothly orbit camera
    const autoYaw = state.userInteracted || reduced ? 0 : Math.sin(t * 0.45) * 0.16;
    state.theta += (state.targetTheta + autoYaw - state.theta) * 0.08;
    state.phi += (state.targetPhi - state.phi) * 0.08;
    state.dist += (state.targetDist - state.dist) * 0.08;

    camera.position.x = state.dist * Math.sin(state.phi) * Math.sin(state.theta);
    camera.position.y = state.dist * Math.cos(state.phi);
    camera.position.z = state.dist * Math.sin(state.phi) * Math.cos(state.theta);
    camera.lookAt(0, 0, 0);

    // Subtle pointer tilt on device
    if (!reduced) {
      deviceGroup.rotation.y = state.lookX * 0.16;
      deviceGroup.rotation.x = -state.lookY * 0.12;
      deviceGroup.position.y = Math.sin(t * 1.4) * 0.07;

      // Floating ecosystem cards
      wordCard.position.y = 0.86 + Math.sin(t * 1.15) * 0.09;
      officeCard.position.y = 0.72 + Math.cos(t * 1.05) * 0.09;
      remoteCard.position.y = -1.06 + Math.sin(t * 1.3 + 1.2) * 0.08;
      neuralGroup.position.y = -1.04 + Math.cos(t * 1.25) * 0.08;
      neuralWire.rotation.y = t * 0.55;
      neuralWire.rotation.x = t * 0.35;
      orbitRing.rotation.z = t * 0.18;

      if (haloGroup.visible) {
        haloGroup.position.y = Math.sin(t * 2.2) * 0.05;
      }

      const showBurst = ["thinking", "love", "celebrate", "singing", "music"].includes(state.mode);
      burstGroup.visible = showBurst;
      if (showBurst) {
        burstItems.forEach((b) => {
          const a = b.angle + t * b.speed;
          b.mesh.position.x = Math.cos(a) * b.rad;
          b.mesh.position.y = Math.sin(a * 1.5) * 0.85 + Math.sin(t * 2 + b.yOff) * 0.18;
          b.mesh.rotation.y = t * 2;
          b.mesh.material.color.set(
            state.mode === "love" ? 0xfb7185 : state.mode === "celebrate" ? 0xfacc15 : state.mode === "thinking" ? 0xa78bfa : 0x22e8ff
          );
        });
      }
    }

    renderOledFace(t, dt);
    renderer.render(scene, camera);
    requestAnimationFrame(animate);
  }
  animate();

  return {
    setShape(shape) {
      state.shape = shape === "island" ? "island" : "notch";
      syncVisualProps();
    },
    setBodyColor(hex) {
      state.bodyColor = hex || "#000000";
      syncVisualProps();
    },
    setEyeColor(hex) {
      state.eyeColor = hex || "#22E8FF";
      syncVisualProps();
    },
    setOutfit(outfit) {
      state.outfit = outfit || "none";
      syncVisualProps();
    },
    setMode(mode) {
      state.mode = mode || "idle";
      syncVisualProps();
      hooks.onModeChange?.(state.mode);
    },
    setCameraPreset(name) {
      const p = CAM_PRESETS[name] || CAM_PRESETS.hero;
      state.targetTheta = p.theta;
      state.targetPhi = p.phi;
      state.targetDist = p.dist;
      state.userInteracted = name !== "hero";
    },
  };
}

function initHero2DFallback(canvas, state) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  function draw() {
    const w = canvas.width = canvas.clientWidth || 640;
    const h = canvas.height = canvas.clientHeight || 420;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = state.bodyColor;
    drawRoundRect(ctx, w * 0.2, h * 0.3, w * 0.6, h * 0.4, state.shape === "island" ? 64 : 28);
    ctx.fill();
    ctx.strokeStyle = state.eyeColor;
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.fillStyle = state.eyeColor;
    drawRoundRect(ctx, w * 0.38, h * 0.43, 28, 48, 12);
    ctx.fill();
    drawRoundRect(ctx, w * 0.56, h * 0.43, 28, 48, 12);
    ctx.fill();
    requestAnimationFrame(draw);
  }
  draw();
  return {
    setShape: (s) => { state.shape = s; },
    setBodyColor: (c) => { state.bodyColor = c; },
    setEyeColor: (c) => { state.eyeColor = c; },
    setOutfit: (o) => { state.outfit = o; },
    setMode: (m) => { state.mode = m; },
    setCameraPreset: () => {},
  };
}

/* ==========================================================================
   3. Features Page: 3D Exploded 5-Layer Architecture Stack
   ========================================================================== */
export function initArch3D(canvas) {
  if (!canvas) return null;
  const renderer = createRenderer(canvas, true);
  if (!renderer) return null;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1.3, 0.1, 100);
  const orbit = { targetTheta: 0.62, targetPhi: 1.08, targetDist: 6.4, theta: 0.62, phi: 1.08, dist: 6.4, userInteracted: false };
  attachDragOrbit(canvas.parentElement || canvas, orbit);

  scene.add(new THREE.AmbientLight(0xffffff, 0.8));
  const dl = new THREE.DirectionalLight(0xffffff, 1.7);
  dl.position.set(4, 7, 5);
  scene.add(dl);

  const layerColors = [0x22e8ff, 0xf97316, 0xa78bfa, 0x34d399, 0xf472b6];
  const layerTitles = [
    "01 • 60 FPS Dynamic Notch & Cozmo OLED",
    "02 • Multilingual Voice + Silero VAD",
    "03 • Hybrid Ollama + Multi-Key Gemini + RAG",
    "04 • 152+ Tools + Computer Use + CDP",
    "05 • Local SQLite + Atomic Undo Vault",
  ];

  const plates = [];
  let activeLayer = 0;

  layerColors.forEach((col, idx) => {
    const tex = makeCardTexture(`LAYER 0${idx + 1}`, layerTitles[idx].split("• ")[1], `#${col.toString(16).padStart(6, "0")}`);
    const plate = new THREE.Mesh(
      new THREE.BoxGeometry(3.2, 0.16, 2.0),
      [
        new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35 }),
        new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35 }),
        new THREE.MeshStandardMaterial({ map: tex, roughness: 0.3, metalness: 0.25 }),
        new THREE.MeshStandardMaterial({ color: 0x090f1d }),
        new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35 }),
        new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35 }),
      ]
    );
    plate.position.y = (2 - idx) * 0.58;
    scene.add(plate);
    plates.push(plate);
  });

  const vp = canvas.parentElement || canvas;
  const resize = () => {
    const r = vp.getBoundingClientRect();
    const w = Math.max(280, r.width);
    const h = Math.max(320, r.height);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  new ResizeObserver(resize).observe(vp);

  const clock = new THREE.Clock();
  function animate() {
    const t = clock.getElapsedTime();
    orbit.theta += (orbit.targetTheta + (orbit.userInteracted ? 0 : Math.sin(t * 0.35) * 0.25) - orbit.theta) * 0.08;
    orbit.phi += (orbit.targetPhi - orbit.phi) * 0.08;
    camera.position.set(
      orbit.dist * Math.sin(orbit.phi) * Math.sin(orbit.theta),
      orbit.dist * Math.cos(orbit.phi),
      orbit.dist * Math.sin(orbit.phi) * Math.cos(orbit.theta)
    );
    camera.lookAt(0, 0, 0);

    plates.forEach((p, idx) => {
      const isSel = idx === activeLayer;
      const baseY = (2 - idx) * 0.56 + (idx < activeLayer ? 0.22 : idx > activeLayer ? -0.22 : 0);
      p.position.y += (baseY - p.position.y) * 0.1;
      const targetScale = isSel ? 1.09 : 0.96;
      p.scale.x += (targetScale - p.scale.x) * 0.12;
      p.scale.z += (targetScale - p.scale.z) * 0.12;
      p.position.x += ((isSel ? 0.28 : 0) - p.position.x) * 0.1;
    });

    renderer.render(scene, camera);
    requestAnimationFrame(animate);
  }
  animate();

  return {
    setLayer(idx) {
      activeLayer = Math.max(0, Math.min(4, idx));
    },
  };
}

/* ==========================================================================
   4. Creator Page: 3D Engineering Constellation
   ========================================================================== */
export function initCreator3D(canvas) {
  if (!canvas) return null;
  const renderer = createRenderer(canvas, true);
  if (!renderer) return null;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1.4, 0.1, 100);
  camera.position.set(0, 0.9, 5.4);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 0.7));
  const pl = new THREE.PointLight(0x22e8ff, 14, 16);
  pl.position.set(2, 3, 4);
  scene.add(pl);

  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(0.95, 1),
    new THREE.MeshStandardMaterial({
      color: 0x0ea5e9,
      emissive: 0x22e8ff,
      emissiveIntensity: 0.45,
      wireframe: true,
    })
  );
  const inner = new THREE.Mesh(
    new THREE.SphereGeometry(0.55, 24, 24),
    new THREE.MeshStandardMaterial({ color: 0x090f1d, emissive: 0x818cf8, emissiveIntensity: 0.55 })
  );
  scene.add(core, inner);

  const nodes = [];
  const nodeColors = [0x22e8ff, 0xf97316, 0x34d399, 0xa78bfa, 0xf472b6, 0xfacc15];
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(2.05, 0.015, 10, 80),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.4 })
  );
  ring.rotation.x = 1.1;
  scene.add(ring);

  nodeColors.forEach((col, i) => {
    const n = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.16, 0),
      new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.85 })
    );
    scene.add(n);
    nodes.push({ mesh: n, offset: (i / nodeColors.length) * Math.PI * 2 });
  });

  const vp = canvas.parentElement || canvas;
  const resize = () => {
    const r = vp.getBoundingClientRect();
    const w = Math.max(260, r.width);
    const h = Math.max(260, r.height);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  new ResizeObserver(resize).observe(vp);

  const clock = new THREE.Clock();
  function animate() {
    const t = clock.getElapsedTime();
    core.rotation.y = t * 0.4;
    core.rotation.x = Math.sin(t * 0.5) * 0.25;
    nodes.forEach((n) => {
      const a = t * 0.55 + n.offset;
      n.mesh.position.set(Math.cos(a) * 2.05, Math.sin(a) * 0.9, Math.sin(a) * 1.45);
      n.mesh.rotation.y = t * 1.4;
    });
    renderer.render(scene, camera);
    requestAnimationFrame(animate);
  }
  animate();
  return {};
}

/* ==========================================================================
   5. Download Page: 3D Cross-Platform Build Crystal
   ========================================================================== */
export function initDownload3D(canvas) {
  if (!canvas) return null;
  const renderer = createRenderer(canvas, true);
  if (!renderer) return null;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1.2, 0.1, 100);
  camera.position.set(0, 0.6, 4.6);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 0.75));
  const dl = new THREE.DirectionalLight(0xffffff, 1.8);
  dl.position.set(3, 5, 4);
  scene.add(dl);

  const crystalMat = new THREE.MeshPhysicalMaterial({
    color: 0x22e8ff,
    emissive: 0x0284c7,
    emissiveIntensity: 0.35,
    metalness: 0.25,
    roughness: 0.12,
    transmission: 0.3,
    clearcoat: 1.0,
  });
  const crystal = new THREE.Mesh(new THREE.OctahedronGeometry(1.05, 0), crystalMat);
  const cage = new THREE.Mesh(
    new THREE.OctahedronGeometry(1.28, 0),
    new THREE.MeshBasicMaterial({ color: 0xffffff, wireframe: true, transparent: true, opacity: 0.22 })
  );
  const haloRing = new THREE.Mesh(
    new THREE.TorusGeometry(1.65, 0.02, 12, 72),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.5 })
  );
  haloRing.rotation.x = Math.PI / 2.4;
  scene.add(crystal, cage, haloRing);

  const osColors = {
    windows: 0x22e8ff,
    macos: 0xa78bfa,
    linux: 0x34d399,
  };

  const vp = canvas.parentElement || canvas;
  const resize = () => {
    const r = vp.getBoundingClientRect();
    const w = Math.max(240, r.width);
    const h = Math.max(240, r.height);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  resize();
  new ResizeObserver(resize).observe(vp);

  const clock = new THREE.Clock();
  function animate() {
    const t = clock.getElapsedTime();
    crystal.rotation.y = t * 0.55;
    crystal.position.y = Math.sin(t * 1.6) * 0.1;
    cage.rotation.y = -t * 0.32;
    cage.position.y = crystal.position.y;
    haloRing.rotation.z = t * 0.35;
    renderer.render(scene, camera);
    requestAnimationFrame(animate);
  }
  animate();

  return {
    setOS(os) {
      const col = osColors[os] || osColors.windows;
      crystalMat.color.setHex(col);
      crystalMat.emissive.setHex(col);
      haloRing.material.color.setHex(col);
    },
  };
}
