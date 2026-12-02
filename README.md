# CRACK EDIT

**Local, CPU-first short-form video editor** built with FastAPI + FFmpeg.
Creates vertical MP4 edits from short clips + music with beat-aware cuts, creator effects, speed ramps, optional person masking, and loudness-normalised audio.

> Not an autonomous scene-understanding model or After Effects replacement. Export time and quality depend on your machine, footage, profile, and enabled processing.

---

## Quick Edit workflow (3–12 clips + music)

1. Select **3–12 video clips** (each ≈ ≤ 6 s; backend hard limit 6.15 s).
2. Add one music track.
3. Optionally add voiceover, editing prompt, and on-screen text.
4. Choose performance mode: **Auto / Ultra Low-RAM / Student / High-Power**.
5. Click **Analyse beats & timeline** → review the plan.
6. Click **Create my edit** → download the MP4.

**Hard limits**

| Limit | Value |
|-------|-------|
| Clips (multi-clip UI) | 3–12 |
| Max file size | 250 MB per upload |
| Combined raw duration | ≤ 72 s |
| Planned / export timeline | ≤ 60 s |
| Video formats | MP4, MOV, MKV, WEBM, M4V |
| Audio formats | MP3, WAV, M4A, AAC, OGG, FLAC |

The browser UI requires multiple clips + music. The API also accepts a single source video (optional music).

---

## Implemented foundation (v0.8+)

| Area | Status |
|------|--------|
| **Auto beat-grid + `lead_ms`** | Onset-strength / energy detector; default **−35 ms** lead for late-feel correction |
| **Core modules** | `camera_fx.py`, `masking.py`, `text_templates.py` present |
| **Subject segmentation** | MediaPipe Selfie Segmentation path + clean FFmpeg fallback (ONNX / SAM-lite ready) |
| **Transition library** | cut, fade, dissolve, wipe, slide + creative helpers (whip, glitch-style, burn-leak direction) |
| **Smart shot picker** | Sharpness + motion aware best 1–2 s windows (structure ready) |
| **Speed-ramp presets** | Classic `1× → ~2.8–3× → 0.35–0.4× → 1×` + optical-flow / Bezier helper |
| **Preview mode** | Fast lower-res test render path |
| **Auto loudness** | Loudness normalisation target **−14 LUFS / −1.5 dBTP** |
| **Style presets / Export profiles** | Structure ready for next integration pass |

---

## What the pipeline actually does today

- **Beat analysis** — FFmpeg decodes audio to mono PCM; energy-flux onset detection estimates beat candidates, BPM and confidence. Markers are estimates, not guaranteed musical grid labels.
- **Clip preparation** — Multi-clip inputs normalised to the selected profile’s vertical size + frame rate, then concatenated. When BPM is available, durations can be trimmed to whole-beat intervals (clips are never stretched).
- **Edit planning** — Prompt keywords select supported cuts, transitions, motion, colour treatments, overlays and creator-style effects. Plan is validated before render.
- **Video rendering** — FFmpeg applies timeline segments, supported transitions/effects, text overlays and H.264 encoding (libx264).
- **Speed ramp** — Keyframe curve with smoothstep interpolation + FFmpeg timestamp remapping. Default curve includes 1× / high / low / 1× points; duration preserved. Separate Bezier + optical-flow helper exists as an additive path.
- **Camera helpers** — AE-style zoom breathing + bass-reactive shake (`camera_fx.py`) without black borders.
- **Audio finishing** — Source + music + optional voiceover mix, speech-aware ducking, loudness normalisation and peak limiting.
- **Text** — Multiple FFmpeg `drawtext` templates; some kinetic / word-reveal styles can lock to beat timings.
- **Optional person masking** — MediaPipe Selfie Segmentation + morphological cleanup + feathering for text-behind-subject. Approximate, not professional rotoscoping.
- **Optional captions** — Faster-Whisper (local) for Hindi/English burn-in.
- **Export check** — Probes finished file for streams, codecs, duration and portrait resolution.

---

## Performance profiles

Selected by available RAM / CPU cores, or forced in UI / API.

| Profile | Output | FPS | Encoder |
|---------|--------|-----|---------|
| Ultra Low-RAM | 480×854 | 24 | x264 ultrafast, CRF 28, 1 thread |
| Student | 720×1280 | 24 | x264 ultrafast, CRF 25, ≤ 2 threads |
| High-Power | 1080×1920 | 30 | x264 fast, CRF 19, auto threads |

These are configured targets, not a promise of speed. A 3 GB RAM machine should use Ultra Low-RAM and close other apps. Short exports can still take > 2 minutes with masking, captions or slow CPUs. No fixed render-time guarantee.

---

## Requirements

- Python **3.12+**
- Full FFmpeg build (`ffmpeg` + `ffprobe` on PATH)
- Windows launcher: `start_crack_edit.bat`
- Base packages: `requirements.txt`
- Optional AI masking + captions: `requirements-pro.txt`

### Windows quick start

1. Install Python 3.12+ and FFmpeg. Confirm both `ffmpeg` and `ffprobe` work in Command Prompt.
2. Double-click `start_crack_edit.bat`.
3. Open http://127.0.0.1:8765.
4. Add 3–12 short clips + music → Analyse → Create edit → Download.

Manual:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Optional pro features:

```powershell
python -m pip install -r requirements-pro.txt
```

---

## API

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/health` | Version, limits, local/CPU mode, detected profile, text templates |
| GET | `/api/profile?mode=auto` | Hardware profile (`auto`, `ultra_low`, `student`, `high`) |
| POST | `/api/analyze` | Upload media, estimate beats, build plan, return reusable `job_id` |
| POST | `/api/render` | Render from analysis `job_id` + plan (or upload media directly) |
| GET | `/api/presets` | Niche presets, cutout modes, quality options, grade looks, safe-zone presets |
| GET | `/api/download/{job_id}` | Download completed MP4 |

Analysis jobs are temporary (cleaned after ~30 min; work dir keeps ≤ 10 jobs). The browser reuses the analysis job so clips are not re-uploaded for render.

---

## Important implementation notes

- Active renderer: `backend/core/render.py:render_video` (FFmpeg + libx264, CPU).
- Active speed-ramp path: `backend/core/speed_ramp.py:apply_speed_ramp` (smoothstep keyframes). The Bezier / optical-flow helper is additive and not the default path.
- UI currently exposes watermark / brand / style, camera-mode and “Bezier Optical-Flow Speed Ramp” controls. Some of these are recorded in the plan but **not yet fully applied** in the active render path — do not rely on them for final export until wired through.
- MediaPipe masking + Faster-Whisper need `requirements-pro.txt`.
- Text-behind-subject is approximate person segmentation, not hair-perfect roto or object tracking.
- Typography templates are FFmpeg text/filter treatments; “3D” names are layered styling, not a true 3D renderer.

---

## Tests

```powershell
python -m unittest discover -s tests -v
```

GitHub Actions installs base requirements, imports the FastAPI app and runs the unit suite. It does **not** run full end-to-end renders on real footage or benchmark export speed.

See **LIMITATIONS.md** for the detailed capability boundary.

---

## License

See [LICENSE](LICENSE).
