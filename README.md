# CRACK EDIT

**Free, local, prompt-assisted video editor for high-energy short-form edits.**

Upload a video (max 30s) + optional music + a plain-language prompt → CRACK EDIT detects beats, builds a timeline, applies creator-style effects, and renders with FFmpeg. Everything runs on your machine. No paid APIs.

This is an original implementation inspired by the fast-paced style of high-retention YouTube channels. It does **not** copy any proprietary code.

---

## What’s inside

### 1. CRACK EDIT (main app)
Local web app (Python + FastAPI + FFmpeg)

- Beat detection from audio energy
- Automatic beat-based cuts
- Camera punches, whip pans, rabbit-hole, lean-in, slow-push
- Kinetic type, locked-on, glass widgets, impact flash, depth reveal
- Tactile film look, soft glow, organic motion, vignette, grain
- Green / blue screen chroma key
- Simple JSON edit plan you can inspect before rendering

**Run it:**
```
double-click start_crack_edit.bat
→ open http://127.0.0.1:8765
```

### 2. GHXZ Lightweight Toolkit (After Effects companion)
Located in `tools/ae/`

Native After Effects ScriptUI panel + expressions (zero plugins):

- Auto-detect beats → markers
- Marker-triggered shake + zoom punch expressions
- Beat impact flashes (Exposure)
- 4K Crisp master look layer (toggleable)

Also includes:
- Ready-to-paste expressions cheat sheet
- `crisp_export.bat` / `.sh` for final FFmpeg sharpen + high-bitrate encode

See `tools/ae/INSTALL.md` for installation.

---

## Quick start (CRACK EDIT)

**Requirements**
- Windows / macOS / Linux
- Python 3.11+
- FFmpeg + FFprobe on PATH

**Windows**
```powershell
double-click start_crack_edit.bat
```

**Manual**
```powershell
py -3.12 -m venv .venv
.\ .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Open → http://127.0.0.1:8765

---

## Example prompts

```
camera punch, kinetic type, impact flash, locked-on, title: 'AIFLUX', fade out
cinematic, depth reveal, tactile, soft glow, slow-push, vignette
whip pan, kinetic type, messages, check-pills, led-sign
organic motion, film grain, warm tone, letterbox
```

---

## Project structure

```
crack-edit/
├── backend/               # FastAPI + core engine
│   ├── app.py
│   └── core/
│       ├── audio.py       # beat detection
│       ├── media.py
│       ├── planner.py     # prompt → edit plan
│       └── render.py      # FFmpeg filter graph
├── frontend/              # simple local UI
├── tools/
│   ├── ae/                # After Effects GHXZ toolkit
│   └── ffmpeg/            # crisp post-export scripts
├── tests/
├── start_crack_edit.bat
└── requirements.txt
```

---

## Honest limitations

- Beat markers are energy-based estimates, not perfect musical downbeats
- Only one camera/zoom style is applied at a time (keeps filter graph stable)
- Green/blue key is basic colour removal — not AI person cutout
- No real 3D camera, track mattes, or advanced keyframing (yet)
- Prompt system is rule-based, not a large language model
- Designed for 720p short clips on normal laptops

---

## Version

**v0.3.0** — Local editor + full GHXZ After Effects companion toolkit

---

## Licence

MIT. FFmpeg is an external dependency (its licence depends on the build you install).
