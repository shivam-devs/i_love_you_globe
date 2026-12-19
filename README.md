# I Love You Globe — 189 Languages in 3D

> **"I Love You"** rendered across **189 languages (23,733 phrases)** on an interactive 3D Earth in Three.js & Python — with HarfBuzz multilingual typography atlases and an India regional fly-in showcase.

**Live globe:** [Open the interactive 3D globe](https://shivam-devs.github.io/i_love_you_globe/)

![Python](https://img.shields.io/badge/Python-3.15-3776AB?style=flat-square&logo=python&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-WebGL-000000?style=flat-square&logo=threedotjs&logoColor=white)
![Pygame-CE](https://img.shields.io/badge/Pygame--CE-2.5.8-00D4FF?style=flat-square)
[![Instagram](https://img.shields.io/badge/Instagram-%40shubham__bramhane16-E4405F?style=flat-square&logo=instagram&logoColor=white)](https://www.instagram.com/shubham_bramhane16/)

---

## Highlights

- **189 Languages · 23,733 Sentences:** Full localized translations in [globe_data.py](./globe_data.py) and [languages.json](./languages.json), spanning Devanagari, Arabic, CJK, Cyrillic, Tamil, Telugu, Kannada, Gujarati, Bengali, and more.
- **Zero-Tofu Multilingual Atlases:** Built via HarfBuzz text shaping in [atlas_builder.py](./atlas_builder.py) (`cache/*.png` + `geo_data/countries.geojson`).
- **3 Complete Demos:**
  1. `demo1_world_globe.py` — Python split-screen code + rotating 3D globe preview
  2. `demo2_india_love_globe.py` — Focused India regional showcase (`मैं तुमसे प्यार करता हूँ`, `माझं तुझ्यावर प्रेम आहे`, `నేను నిన్ను ప్రేమిస్తున్నాను`, `ನಾನು ನಿನ್ನನ್ನು ಪ್ರೀತಿಸುತ್ತೇನೆ`)
  3. `demo3_interactive_web/` — Interactive Three.js WebGL globe (`index.html`, `app.js`, custom GLSL shaders, OrbitControls)

---

## Tech Stack

- **Python 3.15** · **Pygame-CE 2.5.8** · **NumPy** · **Pillow** · **Three.js (WebGL)**

## Quick Start

```bash
git clone https://github.com/shivam-devs/i_love_you_globe.git
cd i_love_you_globe
pip install pygame-ce numpy pillow
```

### Run Python Globe Demos

```bash
python demo1_world_globe.py
python demo2_india_love_globe.py
```

### Run Interactive 3D WebGL Globe (`Demo 3`)

```bash
python -m http.server 8765
```
Open `http://127.0.0.1:8765/` in Chrome to drag, zoom, and rotate the 3D globe live. The root page redirects to `demo3_interactive_web/`.

### Deploy to GitHub Pages

Every push to `main` deploys the static globe automatically via the **Deploy globe to GitHub Pages** workflow. The published site is [shivam-devs.github.io/i_love_you_globe](https://shivam-devs.github.io/i_love_you_globe/). The web demo uses Three.js from unpkg and loads its textures and language data from this repository.

---

## Project Files

| File / Folder | Purpose |
| --- | --- |
| `globe_data.py` / `languages.json` | 189-language dataset (`23,733` love phrases) & country coordinates |
| `atlas_builder.py` | High-DPI multilingual texture atlas generator |
| `globe_engine.py` | 3D sphere projection, camera fly-in & particle glow renderer |
| `demo1_world_globe.py` | Split-screen Python globe + JSON editor showcase |
| `demo2_india_love_globe.py` | India linguistic diversity fly-in showcase |
| `demo3_interactive_web/` | Interactive Three.js WebGL app + reel export harness |
| `geo_data/countries.geojson` | World coastline & country geometry |
| `cache/*.png` | Pre-rendered multilingual atlas & land-mask textures |

---

## Connect

Built by **Shubham Bramhane** — follow **[@shubham_bramhane16](https://www.instagram.com/shubham_bramhane16/)** on Instagram for more Python creative coding & 3D particle reels.
