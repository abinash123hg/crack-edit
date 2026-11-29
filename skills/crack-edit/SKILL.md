---
name: crack-edit
description: Create and render short-form edits from user-provided video clips and music using the local CRACK EDIT application. Use when the user asks to edit footage, make Reels or Shorts, beat-sync cuts, apply creator effects, smooth speed ramps, captions, audio finishing, or export vertical MP4 video.
---

# CRACK EDIT workflow

CRACK EDIT is a local FastAPI + FFmpeg editor. The active render path uses CPU-based libx264 encoding. It does not require Ollama, a cloud model, GPU, or paid API.

## Before editing

1. Ask the user to identify the footage and music files if they have not provided them.
2. For browser Quick Edit, accept **3–12 raw clips**, each no longer than 6.15 seconds, plus one music track. Combined raw footage must be 72 seconds or less; the planned/export timeline is capped at 60 seconds.
3. The browser interface requires multiple clips and music. The API also supports a single source video.
4. Ask for a style/prompt only when the user has not described the desired result. Prefer varied, footage-appropriate effects instead of repeating one preset.
5. Preserve the original source files. Never overwrite user footage.
6. Do not claim an edit is complete until the render endpoint returns successfully and the exported file is checked and watched.

## Start the local application

From the repository root, install the basic requirements and start the server:

~~~bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
~~~

Open http://127.0.0.1:8765. On Windows, the user can also run start_crack_edit.bat. FFmpeg and ffprobe must be installed and available on PATH.

Optional local captions and person masking:

~~~bash
python -m pip install -r requirements-pro.txt
~~~

Check GET /api/health and GET /api/profile before rendering. The health endpoint reports the detected performance mode and hardware information.

## Render workflow

1. Use the web interface to upload 3–12 clips and one music track.
2. Analyse first. The app returns a job ID, beat markers, estimated BPM, confidence, source details and an edit plan.
3. Review the plan. Use prompt keywords for supported effects, transitions, and the smooth keyframe speed-ramp preset.
4. Render using the returned job_id and plan. The browser reuses the analysis job, avoiding a second upload and a second clip-join pass.
5. Confirm the render report's quality-check status, output resolution, duration, codecs, speed-ramp report, and audio mix.
6. Download the MP4 using the returned download_url.

Analysis jobs are temporary. They are cleaned up after 30 minutes, and the work directory retains at most 10 job folders. If a job expires, analyse the source again.

## API

- POST /api/analyze: multipart fields clips (3–12 files) and audio, plus optional prompt and performance_mode. The API also accepts a single video.
- POST /api/render: optional job_id and plan to reuse analysis; otherwise source media can be uploaded directly. Other fields include prompt, performance_mode, voiceover, captions, caption_language, text settings and masking settings.
- GET /api/download/{job_id}: download a completed export.
- GET /api/health and GET /api/profile: runtime diagnostics and hardware profile.

Each uploaded file is limited to 250 MB. Supported video extensions are MP4, MOV, MKV, WEBM and M4V. Supported audio extensions are MP3, WAV, M4A, AAC, OGG and FLAC.

## Editing capabilities connected to the active renderer

- Beat analysis estimates BPM and audio-energy beat markers. Clip boundaries can be trimmed down to whole beat intervals when a BPM estimate is available.
- Prompt-selected FFmpeg effects include supported camera/zoom motion, colour treatments, overlays, sharpening, fades and transitions.
- Smooth speed ramps are created from validated keyframes and smoothstep easing. The active pass remaps FFmpeg timestamps and normalizes the resulting duration. The separate Bezier/optical-flow helper is not the active speed-ramp implementation.
- Audio finishing supports source audio, uploaded music, optional voiceover, speech-aware music ducking, loudness normalization and peak limiting.
- Eight text templates use FFmpeg drawtext. Kinetic Pop and Cyber Decode can time individual words to detected beat markers.
- Optional text-behind-subject uses MediaPipe Selfie Segmentation and OpenCV. It requires the optional dependencies and is an approximate person mask, not professional rotoscoping.
- Optional Hindi/English auto-captions use Faster-Whisper on CPU and burn subtitles into the MP4. Install the optional dependencies first.
- The export quality check reports streams, codecs, duration and portrait dimensions.

## Hardware profiles and performance

- Ultra Low-RAM: 480×854 at 24 FPS, x264 ultrafast, one FFmpeg thread.
- Student: 720×1280 at 24 FPS, x264 ultrafast, up to two threads.
- High-Power: 1080×1920 at 30 FPS, x264 fast.
- Auto mode selects a profile from detected RAM and CPU cores. The user can force a mode, but a forced high-resolution profile can be too demanding for low-memory hardware.
- A 3 GB system should use Ultra Low-RAM mode, close unnecessary applications and keep optional AI features disabled where possible.
- Never promise a two-minute render or 1080p on every machine. Measure the actual export and inspect the returned profile.

## Visible controls not yet wired into the active render path

The current UI accepts watermark brand/style, camera-mode and Bezier/optical-flow speed-ramp values, but the active render_video function does not apply those values. The values are recorded in the plan only. Prompt-selected motion effects and the working smoothstep speed-ramp path are separate. Do not tell users these controls have completed their intended effect until the renderer is integrated and verified.

The separate build_master_viral_filtergraph and camera-rig/optical-flow helpers are not the standard route used by POST /api/render.

## Honest capability limits

- Beat synchronization is an audio-energy estimate, not semantic scene understanding.
- The project does not provide object-aware tracking, generative video, true 3D geometry, or advanced per-object compositing.
- MediaPipe person segmentation can produce artifacts around hair, motion blur, occlusions and fast movement.
- The speed ramp is an FFmpeg-rendered effect, not native After Effects keyframe automation.
- “3D” text treatments are layered 2D typography, not a true 3D renderer.
- It is not a full After Effects replacement. Always recommend watching the complete export before publishing.
