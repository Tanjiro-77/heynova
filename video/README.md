# HeyNova v2.0.0 — Remotion Liquid Glass Launch Video

A 30-second (`1800 frames`), **60 FPS** (`1920x1080`) Liquid Glass animated showcase for **HeyNova v2.0.0**, featuring the expressive Cozmo OLED Dynamic Notch, Multilingual Voice &rarr; Microsoft Word live sync, 152+ desktop &amp; Office superpowers, all 9 OS editions, and a closing **About the Developer** finale spotlighting **Arnav Khari**.

## Composition Details
- **Composition ID:** `HeyNovaShowcase`
- **Resolution:** `1920 x 1080`
- **Frame Rate:** `60 FPS`
- **Duration:** `1800 frames` (`30.0 seconds`)
- **Developer Photo:** `video/public/developer-photo.png`
- **Logo:** `video/public/logo.png`

## Commands to Preview, Bundle, or Render Yourself

```powershell
cd C:\Users\arnav\OneDrive\Desktop\HeyNova\video

# 1. Install dependencies (if not already installed):
npm install

# 2. Preview interactively in Remotion Studio:
npx remotion studio src/index.ts

# 3. Render final 30s 60 FPS MP4 video:
npx remotion render src/index.ts HeyNovaShowcase out/HeyNova-v2.0.0-LiquidGlass-60fps.mp4

# OR 4. Bundle the Remotion site bundle into ./build:
npx remotion bundle src/index.ts
```
