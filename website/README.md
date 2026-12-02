# HeyNova 3D Multi-Page Website (Vercel Ready)

Flagship interactive **3D WebGL** showcase for **HeyNova v2.0.0** — built by **Arnav Khari**.

## Pages Included
- `index.html` (`/`) — Interactive **3D HeyNova Notch / Dynamic Island** WebGL Stage (drag to orbit, cursor-tracking Cozmo OLED eyes, 9 chassis finishes, 8 eye glows, 6 3D outfits, 9 states/emotions) + Multilingual Voice &rarr; Word Live Simulator &amp; Bento Overview
- `features.html` (`/features`) — Interactive **3D 5-Layer Architecture Stack**, 152+ Tools, Computer Use, Browser CDP, Meeting Copilot, Local Semantic RAG, Pocket Remote, Undo Vault &amp; Web Audio Soundscapes
- `commands.html` (`/commands`) — Searchable Command Encyclopedia with `/` quick focus &amp; 1-click copy across 10 categories
- `creator.html` (`/creator`) — Meet **Arnav Khari**, interactive **3D Engineering Constellation**, and 4-phase milestones
- `download.html` (`/download`) — Interactive **3D Platform Core**, OS selector across all **9 Editions** (Windows, macOS, Linux), and FAQ

## Bundled Assets
- `website/vendor/three.module.js` &amp; `three.core.js` — Local Three.js WebGL runtime (zero external CDN dependency)
- `website/assets/logo.png` &amp; `website/assets/developer-photo.png`

## Preview Locally or Deploy to Vercel
```powershell
cd C:\Users\arnav\OneDrive\Desktop\HeyNova\website
python -m http.server 3000
```
Deploy live:
```powershell
cd C:\Users\arnav\OneDrive\Desktop\HeyNova\website
npx vercel --prod
```
*(Or set **Root Directory** to `website` when importing the Git repo on Vercel.)*
