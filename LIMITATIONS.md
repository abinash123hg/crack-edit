# CRACK EDIT v0.9.5 — Capabilities & Limitations

This document describes the implementation that is currently connected to the active FastAPI and FFmpeg render path. It distinguishes working features from helper code or UI controls that are not yet wired into the export.

## Supported workflow

- Browser Quick Edit: 3–12 clips, each no longer than 6.15 seconds, plus one music track.
- Combined raw clip duration: up to 72 seconds.
- Planned/export timeline: up to 60 seconds.
- Per-file upload limit: 250 MB.
- API additionally supports a single source video.
- Portrait export profiles: 480×854 at 24 FPS, 720×1280 at 24 FPS, or 1080×1920 at 30 FPS.

## Features connected to the active pipeline

| Feature | Current behavior |
|---|---|
| Beat analysis | Estimates beat markers, BPM and confidence from decoded audio energy. |
| Beat-aware clip joins | Can trim clip endings down to whole beat intervals when BPM is estimated. |
| Prompt-based edit plan | Selects supported effects, cuts and transitions from prompt keywords. |
| Timeline transitions | Cut, fade, dissolve, wipe and slide transitions are implemented in FFmpeg. |
| Creator overlays | Several lightweight text, line, card and graphic overlays are generated with FFmpeg filters. |
| Camera-style motion | Prompt-selected zoom/punch/whip-style motion paths are available; the separate UI camera-mode selector is not connected. |
| Keyframe speed ramp | Prompt-triggered smoothstep keyframes are applied by the active FFmpeg timestamp-remapping pass. |
| Audio finishing | Supports source audio, uploaded music, optional voiceover, ducking, loudness normalization and limiting. |
| Typography | Pillow-rendered plate titles with 11 premium styles and 11 per-glyph animations (beat-locked optional); `drawtext` templates remain as the Student fallback. |
| Compositing | Layer stack with blend modes, track mattes (alpha/luma) and time-ranged adjustment layers, on top of the single-pass graph. |
| Person masking | Optional MediaPipe Selfie Segmentation + OpenCV compositing for text-behind-subject. |
| Auto captions | Optional Faster-Whisper local transcription and subtitle burn-in. |
| Export quality check | Reports stream presence, codecs, duration and portrait dimensions. |

## Controls and helper code not yet connected

The current UI includes controls that can look more complete than the active renderer:

- **Master viral filtergraph helper:** build_master_viral_filtergraph is an additive helper; the active `render_video` route builds its own single filtergraph (`_build_single_pass`) instead.

Watermark brand/style, the camera-rig mode and the Bezier speed ramp are wired
into the active plan and render path (the finish stage and the single-pass
graph). Limits of those effects are described under *Quality boundaries*.

## Smart shot selection boundaries

- Frames are sampled (14 per clip by default), not every frame; a very short
  action beat between samples can be missed.
- Face presence uses OpenCV Haar cascades: profiles, heavy occlusion and very
  small faces are often undetected, in which case centrality falls back to a
gradient-mass proxy.
- The selected window replaces the clip in the joined source, so the edit is
  built from 1.2–2.8 s per clip and is shorter than the raw upload total.
- Without OpenCV, or if a clip will not decode, the full clip is kept with
  `method="fallback"` instead of failing the analysis.

## Optional dependencies

The base requirements.txt installs FastAPI, Uvicorn and multipart upload support. The following features require the additional requirements-pro.txt install:

- Faster-Whisper for local speech transcription/captions.
- MediaPipe, OpenCV and NumPy for person masking/text-behind-subject.

These optional packages can increase installation size, memory use and processing time. Captions and person masking are not enabled by the base install alone.

## Quality boundaries

- Beat detection is based on audio energy changes. It can miss beats, identify non-beat transients, or estimate an incorrect BPM.
- Beat-snapped clip boundaries trim down; they do not create a frame-accurate music edit or analyse the visual content of each shot.
- Speed ramps are FFmpeg `setpts` curves, not After Effects keyframe data. Optical flow is now available (`optical_flow_quality` = `fast`/`balanced`/`best`) and runs before the retime, but `minterpolate` is not Twixtor: fast crossings, occlusion and hands over a face warp, and it costs roughly 10-25x a plain ramp. Student/Ultra Low-RAM profiles default to `off`.
- RIFE is supported but never bundled. Without `CRACK_EDIT_RIFE`/`CRACK_EDIT_RIFE_MODEL`, `quality="rife"` silently falls back to `minterpolate` (`rife_error` in the render report).
- Motion blur is a shutter-angle integral over sub-frame samples at 4x by default. With whole-frame samples only (no `minterpolate`), a shutter shorter than one frame interval over-blurs rather than producing a physically correct partial exposure.
- Grading tone curves are master-only. There is no per-channel curve editor, no 3D LUT generation, no colour-managed pipeline (Rec.709 only) and secondary correction is limited to four families (`skin`, `sky`, `foliage`, `neon`). A supplied `.cube` is applied at full strength only.
- MediaPipe Selfie Segmentation is a person-mask approximation. Hair, motion blur, occlusion, multiple people and fast movement can produce mask artifacts.
- Titles are rendered by Pillow into a transparent plate sequence
  (`backend/core/text_engine.py`): gradient fill, stroke, soft shadow, glow and
  per-glyph transform are real pixels, but the layer is baked. It is not a text
  engine with live type, per-glyph 3D geometry, variable fonts or transcription-
  synced karaoke. Student/Ultra Low-RAM profiles fall back to `drawtext`, which
  is flat by comparison.
- The layer stack (`backend/core/layers.py`) supports up to 6 overlay assets,
  `overlay`/`blend` modes, per-layer opacity, `cover`/`contain` fit, time
  windows and alpha/luma track mattes. Blend modes are RGB-only, so a matted
  layer uses `overlay` rather than a blend, adjustment-layer ranges end in hard
  cuts, and there is no nesting, no per-layer animation curves and no rotoscoped
  matte. Assets must live inside the job folder.
- FFmpeg overlays and transitions are preset/filter-based. They do not reproduce paid After Effects plugins such as Saber, Deep Glow, Trapcode or Twitch.
- Instagram/TikTok may recompress the exported file.
- A successful quality-check report verifies technical properties; it does not judge visual quality or creative storytelling.

## Performance limits

- Ultra Low-RAM: 480×854, 24 FPS, x264 ultrafast, one thread.
- Student: 720×1280, 24 FPS, x264 ultrafast, up to two threads.
- High-Power: 1080×1920, 30 FPS, x264 fast.
- Filters are CPU-rendered. The final encode tries `h264_nvenc`/`h264_qsv`/`h264_amf`/`h264_videotoolbox` first and falls back to libx264; intermediate passes are always libx264.
- There is no guaranteed two-minute export time. Masking, captions, speed ramps, text overlays, multiple encoding passes, input codec and CPU performance all affect duration.
- On a 3 GB RAM machine, use Ultra Low-RAM mode, keep other applications closed, and expect longer processing.

## Recommended workflow

1. Start with 3–12 short clips and one music track.
2. Analyse the timeline and check the estimated BPM and beat confidence.
3. Use a concise prompt for effects; add a speed-ramp phrase only when you want the keyframe speed pass.
4. Add optional voiceover, captions or person masking only when needed.
5. Render, inspect the quality-check report, and watch the complete MP4 before publishing.

## Bottom line

CRACK EDIT can automate a useful first-pass short-form edit: media normalization, estimated beat-aware clip trimming, prompt-selected FFmpeg effects, keyframe speed changes, audio finishing, typography, optional captions and optional person masking.

It is not a one-click replacement for a professional editor. Some visible controls and advanced helper functions still need integration into the active render route.
