# CRACK EDIT

**Local-first, prompt-assisted editing for videos up to 30 seconds.** Bring a source video, optional music/audio, and a plain-language edit prompt. CRACK EDIT analyses audio energy/beat candidates, creates an editable JSON timeline, and renders with FFmpeg.

> This is an original implementation. It does not copy Claude Video Effects or its code.

## MVP capabilities
- Local browser UI; no account, paid API, cloud upload, or AI API key.
- Video + optional separate music/audio upload; hard 30-second source limit.
- Beat candidate detection using FFmpeg PCM decoding and a lightweight Python energy/flux analyser (no neural model).
- Prompt rules for beat cuts, punch-in/pull-out zoom, speed changes, contrast/saturation, sharpen, vignette, fade, title overlays, and green-screen chroma key.
- JSON edit plan and FFmpeg render to MP4 (H.264/AAC when available).
- File size limits, extension checks, FFprobe validation, temporary job folders, and cleanup.

## Important limitations
- Beat detection is lightweight signal analysis, not a full musical understanding model. It estimates beat candidates; inspect the timeline before rendering.
- Subject/person cutout from arbitrary backgrounds is **not included** in this low-memory MVP. Chroma-key cutout works for green/blue-screen footage. Accurate AI rotoscoping needs a segmentation model and significantly more RAM/compute.
- Complex masks, keyframes, motion tracking, and multi-layer compositing are planned extensions, not claimed as complete features.
- Use media you own or have permission to edit.

## Requirements
- Windows 10/11, macOS, or Linux
- Python 3.11+
- FFmpeg + FFprobe installed and available on PATH
- 4 GB RAM minimum for basic short clips; 8 GB recommended. CPU-only supported.
- Keep source clips at 720p for smoother rendering on low-memory machines.

## Run on Windows
1. Install FFmpeg and make sure `ffmpeg -version` and `ffprobe -version` work in PowerShell.
2. Open this repository in PowerShell:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   uvicorn backend.app:app --host 127.0.0.1 --port 8765
   ```
3. Open http://127.0.0.1:8765

## Workflow
1. Upload one video (maximum 30 seconds) and optional audio track.
2. Describe the edit: e.g. "fast cinematic reel, cut on beats, punch zooms, high contrast, title at start, fade out".
3. Analyse to generate beat candidates and a JSON plan.
4. Render and download the MP4.

## API
- `GET /api/health`
- `POST /api/analyze` multipart fields: `video`, optional `audio`, `prompt`
- `POST /api/render` multipart fields: `video`, optional `audio`, `prompt`, optional `plan`
- `GET /api/download/{job_id}`

## Licence
MIT. FFmpeg is an external dependency; its own licensing depends on the build you install. No third-party source code is vendored here.
