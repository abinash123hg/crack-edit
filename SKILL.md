---
name: crack-edit
description: Use CRACK EDIT to create short-form edits from raw clips and music, with 4 pro CC presets (vibrance_glow, haze_contrast, dark_film_vignette, warm_math_glow), beat-aware cuts, creator effects, smooth speed ramps, audio finishing, optional captions and vertical MP4 export.
---

# CRACK EDIT plugin

This plugin provides the CRACK EDIT video-editing workflow. Read [the full skill guide](./skills/crack-edit/SKILL.md) for startup commands, API usage, editing capabilities, quality settings and limitations.

CRACK EDIT runs locally with FastAPI and FFmpeg. It does not upload footage to a cloud AI service and does not require Ollama or a paid API. Ask for the user's footage, music, and desired style; analyse the media, review the generated edit plan, render, and verify the export report before claiming completion.

The browser Quick Edit workflow requires **3–12 clips**, each no longer than about 6 seconds, plus one music track. Combined raw footage is limited to 72 seconds; the planned export timeline is capped at 60 seconds. The API also supports a single source video: an upload of 8 s or longer is auto-split into 8–9 strong 1.5–2.5 s clips (~15 s), placed on the strongest beats and muted under the supplied music (`long_video_mode` = `auto` | `on` | `off`, default `auto`).

There is one full-quality tier: 1080×1920 at 30 FPS, x264 `fast`, CRF 19, with Pillow titles, optical flow and full shutter blur on every render. `performance_mode` is still accepted for old clients but no longer downgrades anything; pass `quality` (`1080p60`, `1080p30`, `720p`, `480p`, `proxy`) when a lighter export is needed. Never promise a fixed render time or 1080p on every machine.

Optional MediaPipe person masking and Faster-Whisper captions require requirements-pro.txt. The watermark, camera-mode, cutout, reframe and punch controls are connected to the active renderer and are reported in the render response.

## Long-video auto-split

One long upload (a 2–3 minute raw take) is split automatically when it is at
least `LONG_VIDEO_MIN_SECONDS` (8 s): `visual_analysis.plan_long_video_shots`
samples the whole file densely and picks 8–9 non-overlapping,
highest-interestingness windows. `audio.analyze_beats` returns `drops`,
`quantized` and `strong_beats`; `audio.select_cut_points` walks the track ~1.7 s
at a time on the strongest nearby beat (bass hits weighted highest, a bonus for
drop beats); the splitter trims each window to the gap between cut points, so
the clip boundaries *are* the beats. `planner.build_plan(cut_points=…, beat_locked=True)`
uses those boundaries verbatim and still adds the drop flash double cut.

The joined source is ~15 s and silent (`trim_window`/`join_video_clips` use
`-an`); only the music track reaches the export. `long_video_mode` (`auto` |
`on` | `off`) is accepted by `/api/analyze`, `/api/render` and `/api/edit`;
`off` restores the old single-source behaviour, and the 3–12 clip workflow is
unchanged. The response exposes `shot_selection.long_video` and
`shot_selection.method`. Beat sync is still an energy estimate, so always watch
the export before delivering it.

A companion After Effects panel ships in `tools/ae/`: a 4-preset pro CC pack with
an Enhance Suite, and 54 native premium text presets (kinetic, cinematic,
social, glitch, fire & burn, neon glow & shade, chrome/foil, karaoke captions,
flip/stretch/wave, retro/echo). Those are After Effects tools only. The FFmpeg
render path has its own title engine (`backend/core/text_engine.py`, 11
styles/11 animations) plus a layer stack with blends and track mattes; GET
`/api/presets` lists every id it accepts.

## Niche presets

Pass `style` (also accepted as `niche` or `preset`) to `/api/analyze`, `/api/render` or `/api/edit`:

| Preset | Pacing | Cutout FX | Camera | Typography | Safe zone | Reframe |
|--------|--------|-----------|--------|------------|-----------|---------|
| `velocity_punch` | dense 1–2 s | neon/saber glow | punch 115–130 %, shake | kinetic_bounce, frosted glass | standard | on |
| `docu_storytelling` | moderate 3–4 s | soft halo | drift 105–115 % | editorial_serif, glass cards | standard | on |
| `saas_motion` | light 5–6 s | none | 102–108 % | kinetic_viral_pop, glass UI | standard | on |
| `anime_amv` | very dense 0.5–1 s | saber, chromatic split | 120–140 %, strong shake | decode_typewriter, cyber | compact | on |
| `cinematic_luxury` | sparse 4–5 s | halation, grain, LUT | 103–107 %, drift | luxury_glass, serif gold | standard | on |

Per-preset controls: `pacing_density`, `cutout_fx_mode` (`none`, `neon_glow`, `saber_glow`, `halftone_border`, `paper_tear`), `velocity_curve_aggressiveness` (0.5–2.0), `camera_impact_strength` (0.0–2.0), `typography_style`, `sound_design_intensity` (0.0–2.0), `safe_zone_preset` (`standard` or `compact`), `reframe` (bool).

## CC presets (4) — name + prompt is enough

The colour grade is driven by **the CC name plus the user's prompt**. Pass
`cc_preset` (the exact id **or** the display name, e.g. `Vibrance Glow CC`),
`cc_intensity` (0.0–1.0) and optional `cc_params` (JSON slider object). If no CC
is named, `planner.resolve_cc_preset` reads the prompt and picks the matching
mood automatically; the fallback is `vibrance_glow`.

| CC id | Look | Sliders (`cc_params`) |
|-------|------|-----------------------|
| `vibrance_glow` | crisp sharpening, punchy S-curve, vibrance, highlight bloom | `sharpen_intensity`, `contrast_punch`, `highlight_glow` |
| `haze_contrast` | micro-contrast, filmic curve, atmospheric haze | `sharpen_intensity`, `filmic_contrast`, `haze_amount` |
| `dark_film_vignette` | dramatic contrast, compressed highlights, glow, vignette, grain | `highlight_compression`, `glow_intensity`, `grain_amount` |
| `warm_math_glow` | warm golden split-tone, strong glow, deep vignette | `golden_warmth`, `glow_intensity`, `vignette_strength` |

Prompt keywords: **vibrant / bright / clean / social / phonk / gaming / anime**
→ `vibrance_glow`; **haze / filmic / cinematic / documentary / dreamy / travel**
→ `haze_contrast`; **dark / noir / horror / night / thriller / grunge** →
`dark_film_vignette`; **warm / gold / sunset / amber / luxury / fashion** →
`warm_math_glow`. An explicit `cc_preset` always overrides the prompt.

Example: `cc_preset=dark_film_vignette`, `cc_intensity=0.85`,
`cc_params={"glow_intensity":0.2,"grain_amount":8}` plus the normal prompt
("moody night drive, hard cuts on the bass") is the whole request — the planner,
grade, render and QA all follow from it.

## QA gate — run on every render

The render response includes `qa_report` (also written by `tools/qa/gate.py`). Targets:

1. Output 1080×1920 (high), 720×1280 (student) or 480×854 (ultra-low); correct reframe.
2. First visual hit ≤ 1.0 s and first audio hit ≤ 1.0 s.
3. First cut ≤ 1.5 s.
4. Cut-to-onset sync ≥ 85 % (cuts within 40 ms of an onset).
5. Cut-to-bass sync ≥ 70 % (bass hit carries a visual punch).
6. Black frames ≤ 0.5 s total and no pure-black stretch longer than 4 frames.
7. Integrated loudness −14 LUFS ± 1 LU; LRA ≤ 6 LU; true peak ≤ −1 dBTP.
8. No text in the top 14 %, bottom 22 % or right 12 % (standard safe zone); minimum 6 % frame height; 2 px outline + shadow; contrast checked.
9. Fixed corner watermark at 60 % opacity inside the safe zone; auto-moves away from a detected face.
10. Audio-visual sync report included in the API response.

If a target is missed the gate exits non-zero. Never deliver a render while the gate fails.
