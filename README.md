# CRACK EDIT

**Local-first, prompt-assisted editing for videos up to 30 seconds.**  
Upload a video, optional music/audio, and a plain-language edit prompt. The app estimates beat candidates, creates an editable JSON timeline, and renders with FFmpeg.

This is an original implementation. It does not copy Claude Video Effects or its code.

## Editing effects (v0.3.0)

### Core & camera motion
- Beat cuts, subtle punch zoom, **camera punch**, rabbit-hole, lean-in, slow-push, zoom-out, **whip-pan**

### Creator graphics
- Dot reveal, locked-on, huge-strike, **kinetic type**, lineup, glass-widgets, pause-point, apple-toggles, messages, swipe, shortcut-rain, check-pills, LED-sign, reel-frame, backdrop-word

### Look & texture
- **Depth reveal**, spotlight, **organic motion**, **tactile** (film grain + contrast), **soft glow**, **lens blur**, **impact flash**, contrast, vignette, sharpen, fade in/out, monochrome, sepia, blur, film grain, warm/cool tone, mirror/flip, letterbox

### Keying
- Green / blue screen chroma key (basic colour removal)

All effects are selected by plain-language prompt keywords.

## Honest limitations
- Beat markers are estimates from audio energy, not guaranteed musical downbeats.
- Creator overlays are original FFmpeg graphics — not pixel-identical copies of any reference edit.
- Only **one** camera/zoom motion style is applied (prevents broken filter graphs).
- Green/blue chroma key is basic colour removal, **not** AI person segmentation.
- No true After Effects-style expressions, 3D cameras, track mattes, or advanced keyframing yet.
- Prompt interpretation is rule-based (offline), not a generative model.
- CPU rendering — 720p recommended on 4–6 GB RAM machines.

## Requirements
- Windows 10/11, macOS, or Linux
- Python 3.11+
- FFmpeg + FFprobe on PATH
- 4–6 GB RAM works for short 720p; 8 GB better

## Quick start (Windows)
Double-click `start_crack_edit.bat`  
or:
```powershell
py -3.12 -m venv .venv
.\ .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```
Open http://127.0.0.1:8765

## Example prompts
```
camera punch, kinetic type, impact flash, locked-on, title: 'AIFLUX', fade out
cinematic, depth reveal, tactile, soft glow, slow-push, vignette
whip pan, kinetic type, messages, check-pills, led-sign
organic motion, film grain, warm tone, letterbox
```

## API
- `GET /api/health`
- `POST /api/analyze`
- `POST /api/render`
- `GET /api/download/{job_id}`

## Licence
MIT. FFmpeg is an external dependency.
