# CRACK EDIT

**Local-first, prompt-assisted editing for videos up to 30 seconds.** Upload a video, optional music/audio, and a plain-language edit prompt. The app estimates beat candidates, creates an editable JSON timeline, and renders with FFmpeg.

This is an original implementation; it does not copy Claude Video Effects or its code.

## MVP features
- Local browser UI; no paid API, cloud upload, account, or AI API key.
- Video + optional separate music/audio upload; hard 30-second source limit.
- Lightweight audio beat-candidate detection (PCM energy/positive energy flux; no neural model).
- Prompt-driven beat cuts, punch zoom in/out, contrast/saturation, sharpen, vignette, fade in/out, title overlay, monochrome, sepia, blur, film grain, warm/cool tone, mirror/flip, letterbox bars, and green/blue-screen chroma key.
- Editable JSON plan and MP4 export using FFmpeg.
- Upload size/type checks, FFprobe validation, per-job temporary folders.

## Honest limitations
- Beat markers are estimates, not guaranteed musical downbeats; inspect the timeline before export.
- Green/blue-screen chroma key composites the keyed subject over black. Automatic person cutout from arbitrary backgrounds is not included.
- Advanced rotoscoping, arbitrary masks, object tracking, speed ramps, multi-layer timeline editing, and keyframe animation are future work.
- Prompt interpretation is rule-based in this lightweight offline version, not a generative AI model.
- Rendering uses CPU-friendly FFmpeg settings; 720p input is recommended on low-memory computers.

## Requirements
- Windows 10/11, macOS, or Linux; Python 3.11+
- FFmpeg and FFprobe installed and available on PATH
- CPU-only works. 4–6 GB RAM can run short 720p edits, though rendering may be slow; 8 GB recommended.

## Windows quick start
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```
Open http://127.0.0.1:8765

## Workflow
1. Upload a video no longer than 30 seconds and optional audio.
2. Describe the style (example: "fast cinematic reel, cut on beats, punch zooms, high contrast, title: 'AIFLUX', fade out").
3. Analyse, inspect the beat markers/edit plan, and render.

## API
- `GET /api/health`
- `POST /api/analyze` multipart: `video`, optional `audio`, `prompt`
- `POST /api/render` multipart: `video`, optional `audio`, `prompt`, optional `plan`
- `GET /api/download/{job_id}`

## Licence
MIT. FFmpeg is an external dependency; its own licensing depends on the build installed by the user. No third-party source code is vendored.
