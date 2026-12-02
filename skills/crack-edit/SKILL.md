---
name: crack-edit
description: Create and render short-form edits from user-provided video clips and music using the local CRACK EDIT application. Use when the user asks to edit footage, make Reels or Shorts, beat-sync cuts, apply creator effects, smooth speed ramps, captions, audio finishing, or export vertical MP4 video. Claude acts as an automated After Effects Creative Director supporting styles: velocity_punch, docu_storytelling, saas_motion, anime_amv, cinematic_luxury.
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

- POST /api/analyze: multipart fields clips (3–12 files) and audio, plus optional prompt and performance_mode. The API also accepts a single video. Optional studio fields: style/niche/preset (niche preset id), cutout_mode (auto/mediapipe/contour/chroma/none), punch_intensity (0–2), safe_zone_preset (standard/compact), reframe (bool), watermark_brand, watermark_style, camera_mode, behind_text, enable_text_behind and quality. The response includes the plan, retention targets, beat markers, niche parameters and the list of supported presets.
- POST /api/render: optional job_id and plan to reuse analysis; otherwise source media can be uploaded directly. Other fields include prompt, performance_mode, voiceover, captions, caption_language, text settings, masking settings and the same studio fields as analyse, plus hardware_accel, proxy and output_fps. The response includes encoder/fallback details, reframe mode, cutout result, audio mix, quality check and the QA gate report (written to qa_report.json).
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

## Niche presets and Creative Director parameters

Claude acts as an automated After Effects Creative Director. Supported styles and their parameters:

| Style | Pacing Density | Cutout FX | Velocity Curve | Camera Impact | Typography | Sound Design | Safe‑Zone | Reframe |
|-------|---------------|-----------|---------------|--------------|------------|-------------|-----------|---------|
| `velocity_punch` | dense (cuts every 1–2 s) | neon/saber edge glow | aggressive (1000% spikes) | strong (scale 115‑130%, shake) | kinetic_bounce, frosted glass | risers, whooshes, impact on bass, sub‑drop | standard (14%/22%/12%) | on |
| `docu_storytelling` | moderate (cuts every 3–4 s) | subtle glow, halation | moderate (600% spikes) | moderate (scale 105‑115%, drift) | editorial_serif, glass cards | voice‑ducking, low‑level SFX | standard | on |
| `saas_motion` | light (cuts every 5–6 s) | none | gentle (300% spikes) | weak (scale 102‑108%) | kinetic_viral_pop, glassmorphic UI | sidechain‑ducked music, minimal SFX | standard | on |
| `anime_amv` | very dense (cuts every 0.5–1 s) | saber, chromatic split | very aggressive (1200% spikes) | intense (scale 120‑140%, strong shake) | decode_typewriter, cyber accents | fast risers, anime‑style whooshes | compact (top‑safe only) | on |
| `cinematic_luxury` | moderate‑sparse (cuts every 4–5 s) | halation, film grain, .cube LUT | cinematic (800% slow‑mo into 1×) | subtle (scale 103‑107%, gentle drift) | luxury_glass, serif gold | orchestral risers, sub‑drop, sidechain | standard | on |

**Parameter schema Claude should use:**

```json
{
  "style": "velocity_punch | docu_storytelling | saas_motion | anime_amv | cinematic_luxury",
  "pacing_density": "enum: dense, moderate, light, very_dense, moderate_sparse",
  "cutout_fx_mode": "enum: none, neon_glow, saber_glow, halftone_border, paper_tear",
  "velocity_curve_aggressiveness": "float: 0.5 (gentle) – 2.0 (extreme), default 1.0",
  "camera_impact_strength": "float: 0.0 – 2.0, default 1.0 (multiplies scale punch & shake)",
  "typography_style": "enum: kinetic_bounce, editorial_serif, decode_typewriter, luxury_glass, neon_saber",
  "sound_design_intensity": "float: 0.0 – 2.0, default 1.0 (multiplies SFX density)",
  "safe_zone_preset": "enum: standard (14%/22%/12%), compact (top‑safe only)",
  "reframe": "bool: true (always output 9:16), false (output source aspect)"
}
```

**QA gate (section J) – Claude must run on every render:**

- J.1 Resolution & aspect: output is 1080×1920 (high‑Power), 720×1280 (student), or 480×854 (ultra‑low). Correct reframe applied.
- J.2 First visual hit ≤ 1.0 s and first audio hit ≤ 1.0 s from start.
- J.3 First cut ≤ 1.5 s from start.
- J.4 Cut‑to‑onset sync % ≥ 85% (cuts within 40 ms of an audio onset).
- J.5 Cut‑to‑bass sync % ≥ 70% (strong bass hits carrying a visual punch).
- J.6 Black frame count ≤ 0.5 s total; no pure black stretches > 4 frames except intentional fades.
- J.7 Integrated loudness −14 LUFS ± 1 LU; LRA ≤ 6 LU; true‑peak ≤ −1 dBTP.
- J.8 Text contrast & safe‑zone: no text in top 14% / bottom 22% / right 12%; minimum 6% frame height; 2 px outline + soft shadow; contrast checked against background.
- J.9 Watermark: fixed corner, 60% opacity, inside safe zone, never moves or changes colour; auto‑moves if it overlaps a face.
- J.10 Audio‑visual sync report included in API response (beat/bass hit timestamps, visual impact timestamps).

**Post‑render verification**

After download, always verify the MP4 with the QA gate (section J). If any target is missed, fix the failure before delivering the edit to the user. Report the QA findings in the API response under a new `"qa_report"` field.

---
