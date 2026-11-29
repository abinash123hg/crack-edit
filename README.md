# CRACK EDIT v0.9.2

Local, CPU-based short-form video editor built with **FastAPI + FFmpeg**. It creates vertical MP4 edits from short clips and music, with beat analysis, prompt-selected effects, optional speech captions, optional person masking, and a keyframe speed-ramp pass.

> CRACK EDIT is a local editing pipeline, not an autonomous scene-understanding model or an After Effects replacement. Export time and quality depend on the computer, footage, selected profile, and enabled processing.

## Quick Edit: 3–12 clips + music

The browser interface is designed for this workflow:

1. Select **3–12 video clips**. Each clip must be about 6 seconds or shorter (backend limit: 6.15 seconds).
2. Add one music track.
3. Optionally add a voiceover, editing prompt, and on-screen text.
4. Choose Auto, Ultra Low-RAM, Student, or High-Power performance mode.
5. Click **Analyse beats & timeline** and review the returned plan.
6. Click **Create my edit**, then download the MP4 when rendering succeeds.

Limits enforced by the backend:

- 3–12 clips in the multi-clip workflow.
- 250 MB maximum per uploaded file.
- 72 seconds maximum combined raw clip duration.
- 60 seconds maximum planned/export timeline.
- Supported video extensions: MP4, MOV, MKV, WEBM, M4V.
- Supported audio extensions: MP3, WAV, M4A, AAC, OGG, FLAC.

The browser UI requires multiple clips and a music file. The API also accepts a single source video, with optional uploaded music.

## What the current pipeline does

- **Beat analysis:** FFmpeg decodes audio to mono PCM; the app estimates beat candidates, BPM, and confidence from changes in audio energy. These are estimates, not guaranteed musical beat labels.
- **Clip preparation:** Multi-clip inputs are normalized to the selected profile's vertical dimensions and frame rate, then concatenated. When BPM is detected, clip durations can be trimmed down to whole beat intervals; clips are never extended to hit a beat.
- **Edit planning:** Prompt keywords select supported cuts, transitions, motion, colour treatments, overlays, and creator-style effects. The generated plan is validated before rendering.
- **Video rendering:** FFmpeg applies the selected timeline segments, supported transitions, effects, text overlays, and H.264 encoding.
- **Speed ramp:** Prompts containing “speed ramp”, “speed ramping”, “speed-ramp”, or “velocity edit” create a keyframe curve. The active pass uses smoothstep interpolation and FFmpeg timestamp remapping; the default curve includes 1×, 2.8×, 0.4×, and 1× points, with output duration normalized to the original timeline.
- **Audio finishing:** Source audio, uploaded music, and optional voiceover can be mixed. The finishing stage supports speech-aware music ducking, loudness normalization, and peak limiting.
- **Text:** Eight FFmpeg drawtext templates are available. Kinetic Pop and Cyber Decode can reveal individual words against beat timings.
- **Optional person masking:** The text-behind-subject path uses MediaPipe Selfie Segmentation with OpenCV mask cleanup and feathering. It is not professional rotoscoping.
- **Optional captions:** Faster-Whisper can transcribe speech locally and burn Hindi/English subtitles into the export.
- **Export check:** The app probes the finished file and reports video/audio streams, codecs, duration, and portrait resolution checks.

## Performance profiles

The active profile is selected by available system RAM and CPU cores, or can be forced in the UI/API.

| Profile | Output | Frame rate | Encoder settings |
|---|---:|---:|---|
| Ultra Low-RAM | 480×854 | 24 FPS | x264 ultrafast, CRF 28, 1 thread |
| Student | 720×1280 | 24 FPS | x264 ultrafast, CRF 25, up to 2 threads |
| High-Power | 1080×1920 | 30 FPS | x264 fast, CRF 19, automatic thread count |

These are configured output profiles, not a promise that every computer can render at a particular speed. A 3 GB RAM machine should use Ultra Low-RAM mode and close other applications. Even short exports can take more than two minutes, especially with masking, captions, multiple re-encodes, or slower CPUs. No fixed render-time guarantee is made.

## Requirements

- Python 3.12 or newer.
- A full FFmpeg build with both ffmpeg and ffprobe available on PATH.
- Windows launcher: start_crack_edit.bat.
- Basic Python packages are listed in requirements.txt.
- Optional AI masking and speech captions are listed in requirements-pro.txt.

## Windows quick start

1. Install Python 3.12+ and FFmpeg. Ensure both ffmpeg and ffprobe work from Command Prompt.
2. Double-click start_crack_edit.bat.
3. Open http://127.0.0.1:8765.
4. Add 3–12 short clips and a music track.
5. Analyse the timeline, create the edit, and download the result.

Manual setup:

~~~powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
~~~

For optional captions and person masking:

~~~powershell
python -m pip install -r requirements-pro.txt
~~~

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Version, limits, local/CPU mode, detected profile and text templates |
| GET | /api/profile?mode=auto | Hardware profile; modes: auto, ultra_low, student, high |
| POST | /api/analyze | Upload source media, estimate beats, build plan, and return a reusable job_id |
| POST | /api/render | Render using the analysis job_id and plan, or upload media directly |
| GET | /api/download/{job_id} | Download a completed MP4 |

The browser reuses the analysis job for rendering, so it does not upload or join the same clips a second time after a successful analysis. Analysis jobs are temporary: old jobs are removed after 30 minutes, and the work directory keeps at most 10 jobs.

## Important implementation notes

- The active renderer is backend/core/render.py:render_video. It is FFmpeg-based and CPU-encoded with libx264.
- The smooth keyframe speed-ramp pass is implemented in backend/core/speed_ramp.py:apply_speed_ramp. The separate Bezier/optical-flow filter helper is not the active speed-ramp path.
- The interface currently exposes watermark-brand/style, camera-mode, and “Bezier Optical-Flow Speed Ramp” controls. In the current active render path these values are recorded in the plan but are **not applied as finished watermark/camera-rig/optical-flow effects**. Do not rely on those controls for an export until they are wired into the renderer.
- The optional MediaPipe masking path and Faster-Whisper captions need requirements-pro.txt; the base install does not include them.
- The text-behind-subject effect is an approximate person segmentation composite, not frame-perfect hair roto or object tracking.
- The eight typography templates are FFmpeg text/filter treatments. “3D” names describe layered visual styling, not a true 3D scene renderer.

## Tests

Run the unit suite with:

~~~powershell
python -m unittest discover -s tests -v
~~~

GitHub Actions installs the base requirements, imports the FastAPI app, and runs this unit suite. It does not benchmark export speed or perform a full end-to-end render on real user footage.

See LIMITATIONS.md for a detailed capability boundary.
