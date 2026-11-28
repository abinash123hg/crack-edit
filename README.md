# CRACK EDIT

**Local-first, prompt-assisted editing for videos up to 30 seconds.**  
Upload a video, optional music/audio, and a plain-language edit prompt. The app estimates beat candidates, creates an editable JSON timeline, and renders with FFmpeg.

This is an original implementation. It does not copy Claude Video Effects or its code.

## Editing effects
- Beat cuts, punch zoom in/out, slow push, lean-in, rabbit-hole zoom, match-cut timing.
- Dot reveal grid, locked-on crosshair, huge-strike headline, lineup typography, glass-widget panels.
- Pause-point marker, Apple-style toggle graphic, message bubbles, swipe marker, shortcut-rain typography, check pills, LED-sign headline, reel frame.
- Backdrop word, spotlight, wave-trim progress line, contrast/saturation, sharpen, vignette, fade in/out, monochrome, sepia, blur, film grain, warm/cool tone, mirror/flip, letterbox bars, and green/blue-screen chroma key.
- Effects are selected by plain-language prompt keywords and appear in the editable JSON plan.

## Honest limitations
- Beat markers are estimates, not guaranteed musical downbeats; inspect beat cuts before export.
- Named creator effects are original graphic overlays / FFmpeg filter treatments, not pixel-identical copies of any reference edit.
- Pause-point is a visual pause callout, not a true freeze-frame; swipe is a graphic swipe marker, not a multi-scene transition.
- Green/blue-screen chroma key removes a selected color over black. Automatic person cutout from arbitrary backgrounds is **not** included.
- Advanced rotoscoping, arbitrary animated masks, object tracking, speed ramps, keyframe animation, and multi-layer timeline editing are future work.
- Prompt interpretation is rule-based in this lightweight offline version, not a generative AI model.
- Rendering uses CPU-friendly FFmpeg settings; 720p input is recommended on low-memory computers.
- Only **one** zoom style is applied even if multiple zoom keywords appear (prevents broken filter graphs).

## Requirements
- Windows 10/11, macOS, or Linux
- Python 3.11+
- FFmpeg and FFprobe installed and available on PATH
- CPU-only works. 4–6 GB RAM can run short 720p edits (slow); 8 GB recommended.

## Windows quick start
```powershell
py -3.12 -m venv .venv
.\ .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```
Or just double-click `start_crack_edit.bat`.

Open http://127.0.0.1:8765

## Workflow
1. Upload a video no longer than 30 seconds and optional audio.
2. Describe the style (example: `fast reel, dot-reveal, locked-on, glass-widgets, rabbit-hole, check-pills, title: 'AIFLUX', fade out`).
3. Analyse → inspect the beat markers / edit plan → Render.

## API
- `GET /api/health`
- `POST /api/analyze`  multipart: `video`, optional `audio`, `prompt`
- `POST /api/render`   multipart: `video`, optional `audio`, `prompt`, optional `plan`
- `GET /api/download/{job_id}`

## v0.2.0 changes
- Fixed stacked zoompan filters (only one zoom style applied).
- More robust audio mapping (handles missing original audio gracefully).
- Automatic cleanup of old temporary job folders.
- Version consistency across backend, frontend, and README.
- Slightly improved title parsing and frontend error handling.

## Licence
MIT. FFmpeg is an external dependency; its own licensing depends on the build installed by the user.
