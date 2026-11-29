---
name: crack-edit
description: Create and render short-form edits from user-provided video clips and music using the local CRACK EDIT application. Use when the user asks to edit footage, make Reels or Shorts, beat-sync cuts, apply creator effects, smooth speed ramps, captions, audio finishing, or export vertical MP4 video.
---

# CRACK EDIT workflow

CRACK EDIT is a local FastAPI + FFmpeg video editor. It processes uploaded footage on the user's machine; it does not require Ollama, a cloud model, GPU, or paid API.

## Before editing

1. Ask the user to identify the footage and music files if they have not provided them.
2. For Quick Edit, accept 3–6 raw clips, each no longer than 6 seconds, plus one music track. Combined raw footage must be 36 seconds or less.
3. Ask for a style/prompt only when the user has not described the desired result. Prefer varied, footage-appropriate effects instead of repeating one preset.
4. Preserve the original source files. Never overwrite user footage.
5. Do not claim an edit is complete until the render endpoint returns successfully and the exported file is checked.

## Start the local application

From the repository root, install the basic requirements and start the server:

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765. On Windows, the user can also run `start_crack_edit.bat`. FFmpeg and ffprobe must be installed and available on PATH.

Check `GET /api/health` and `GET /api/profile` before rendering. The health endpoint reports the detected performance mode and hardware information.

## Render workflow

1. Use the web interface to upload clips and music.
2. Analyse first. The app returns a job ID, beat markers, estimated BPM, confidence, and an edit plan.
3. Review the plan. Use the supplied prompt to select effects, transitions, and the smooth speed-ramp preset.
4. Render with the same source inputs and returned plan.
5. Confirm the render report's quality-check status, output resolution, duration, codecs, speed-ramp report, and audio mix.
6. Download the MP4 using the returned `download_url`.

The API supports:
- `POST /api/analyze`: multipart fields `clips` (3–6 files) and `audio`, plus optional `prompt`.
- `POST /api/render`: the same source fields, optional `plan`, `prompt`, `performance_mode`, `voiceover`, `captions`, and `caption_language`.
- `GET /api/download/{job_id}`: download a completed export.
- `GET /api/health` and `GET /api/profile`: runtime diagnostics.

## Editing capabilities

- Beat analysis estimates BPM and audio-energy beat markers. Clip boundaries can be trimmed to whole beat intervals.
- Prompt-selected effects include camera punch, whip pan, kinetic type, match cut, slow push, film grain, glow, impact flash, transitions, colour treatments, and other lightweight FFmpeg effects.
- Smooth speed ramps use normalized keyframes and smoothstep easing. The documented default curve is 1× → 2.8× → 0.4× → 1×, with duration preservation.
- Audio finishing supports source audio, music, optional voiceover, ducking, loudness normalization, and peak limiting.
- Optional Hindi/English captions use Faster-Whisper when the optional dependencies and model are installed.
- Vertical exports support performance profiles. High-Power mode can retain 1080×1920; Student mode targets 720×1280; Ultra Low-RAM mode trades resolution for stability.

## Resource-aware behavior

- Prefer Auto or Student mode on modest hardware. Ultra Low-RAM mode is intended for systems with 4 GB RAM or less and exports at 480×854, 24 FPS, one FFmpeg thread, and the ultrafast preset.
- A 3 GB system may still struggle; close unnecessary applications and keep source clips short.
- Never promise 1080p on every machine. Confirm the actual output resolution in the render report.

## Honest capability limits

- Beat synchronization is an audio-energy estimate, not semantic scene understanding.
- The project does not provide AI rotoscoping/person cutout, optical-flow object tracking, generative video, or advanced per-object compositing.
- It is not a full After Effects replacement. Describe its keyframe speed ramp as a smooth FFmpeg-rendered effect, not as native After Effects project automation.
- Always recommend watching the export before publishing.
