---
name: crack-edit
description: Create and render short-form edits from user-provided video clips and music using the local CRACK EDIT application. Use when the user asks to edit footage, make Reels or Shorts, beat-sync cuts, apply creator effects, smooth speed ramps, captions, audio finishing, or export vertical MP4 video. Act as an automated After Effects Creative Director supporting styles velocity_punch, docu_storytelling, saas_motion, anime_amv, cinematic_luxury.
---

# CRACK EDIT workflow

CRACK EDIT is a local FastAPI + FFmpeg editor. The active render path uses CPU-based libx264 encoding. It does not require Ollama, a cloud model, GPU, or paid API.

## Before editing

1. Ask the user to identify the footage and music files if they have not provided them.
2. For browser Quick Edit, accept **3–12 raw clips**, each no longer than 6.15 seconds, plus one music track. Combined raw footage must be 72 seconds or less; the planned/export timeline is capped at 60 seconds.
3. The browser interface requires multiple clips and music. The API also supports a single source video; one upload of 8 s or longer can be auto-split into 8–9 strong 1.5–2.5 s clips (~15 s) with `long_video_mode` = `auto` (default) or `on`.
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

- POST /api/analyze: multipart fields clips (3–12 files) and audio, plus optional prompt and performance_mode. The API also accepts a single video, split automatically when it is 8 s or longer (`long_video_mode` = `auto` | `on` | `off`). Optional studio fields: style/niche/preset (niche preset id), cutout_mode (auto/mediapipe/contour/chroma/none), punch_intensity (0–2), safe_zone_preset (standard/compact), reframe (bool), watermark_brand, watermark_style, camera_mode, behind_text, enable_text_behind and quality. The response includes the plan, retention targets, beat markers, niche parameters and the list of supported presets.
- POST /api/render: optional job_id and plan to reuse analysis; otherwise source media can be uploaded directly. Other fields include prompt, performance_mode, long_video_mode, voiceover, captions, caption_language, text settings, masking settings and the same studio fields as analyse, plus hardware_accel, proxy and output_fps. The response includes encoder/fallback details, reframe mode, cutout result, audio mix, quality check and the QA gate report (written to qa_report.json).
- GET /api/download/{job_id}: download a completed export.
- GET /api/health and GET /api/profile: runtime diagnostics and hardware profile.

Each uploaded file is limited to 250 MB. Supported video extensions are MP4, MOV, MKV, WEBM and M4V. Supported audio extensions are MP3, WAV, M4A, AAC, OGG and FLAC.

## Editing capabilities connected to the active renderer

- Beat analysis estimates BPM and audio-energy beat markers, plus `drops`, the `quantized` tempo grid and `strong_beats` (bass hits weighted highest). Clip boundaries can be trimmed down to whole beat intervals when a BPM estimate is available.
- Long-video auto-split: one upload of 8 s or longer is cut into 8–9 non-overlapping high-interest windows of ~1.5–2.5 s (`visual_analysis.plan_long_video_shots`, `LONG_VIDEO_MIN_SECONDS` = 8 s). `audio.select_cut_points` chooses cuts ~1.7 s apart on the strongest nearby beat (drop beats get a bonus), the splitter trims each window to the gap between those points, and `build_plan(cut_points=…, beat_locked=True)` uses them verbatim without re-subdividing on the niche `max_shot`. The joined source is silent (`-an`) and only the supplied music reaches the export, so pass a phonk/trap track. `long_video_mode` = `auto` (default) | `on` | `off`; `off` keeps the old single-source behaviour and the 3–12 clip workflow is unchanged. Responses expose `shot_selection.long_video` and `shot_selection.method`.
- Prompt-selected FFmpeg effects include supported camera/zoom motion, colour treatments, overlays, sharpening, fades and transitions.
- Smooth speed ramps are created from validated keyframes and smoothstep easing, and slow sections are retimed with motion-compensated optical flow (`backend/core/optical_flow.py`) before the shutter-blur pass (`backend/core/motion_blur.py`). Optical flow no longer turns itself off on slower hardware: `optical_flow_quality` accepts `auto`, `off`, `fast`, `balanced`, `best` or `rife`, and `auto` always means `balanced`.
- Audio finishing supports source audio, uploaded music, optional voiceover, speech-aware music ducking, loudness normalization and peak limiting.
- Titles render as Pillow plates (`backend/core/text_engine.py`), not drawtext: gradient fill, stroke, soft shadow, glow and per-glyph transform (position, scale, rotation, opacity, tracking, blur), composited with one `overlay`.
- Plan keys for titles: `video_text`, `text_style` (17 premium styles), `text_animation` (16 animations), `text_engine` (`auto` → always plates; `drawtext` is an explicit cheap opt-out), `text_font_size`, `text_placement`, `sync_text_to_beats`, `beat_times`.
- Styles: `gold_luxe`, `neon_tube`, `chrome`, `fire_burn`, `glitch`, `karaoke_caption`, `impact`, `editorial`, `gradient_sunset`, `holographic`, `minimal`, plus the AE LIKE TEXT PACK styles `ridge_red_3d`, `stark_thunder`, `ridge_amber`, `ridge_ice`, `edge_blue_glow`, `red_punch`. Animations: `pop`, `slam`, `tracking`, `fade_up`, `blur_in`, `typewriter`, `karaoke`, `glitch`, `wave`, `flip`, `burn`, `scatter_in`, `stretch_slam`, `wipe_reveal`, `bend_snap`, `reveal_lr`.
- `plan["layers"]` composites up to six extra assets: each layer takes `asset`, `mode` (FFmpeg blend mode), `opacity`, `start`, `end`, `fit` (`cover`/`contain`) and optional `matte` + `matte_mode` (`alpha`/`luma`) for a real track matte. Assets must sit inside the job folder.
- `fx.adjustment_layer` accepts `start`, `end` and `duration`, so a grade can be applied to a time window instead of the whole clip.
- GET /api/presets returns the live catalogue: `text_styles`, `text_animations`, `text_engines`, `blend_modes`, `optical_flow_tiers`, `shutter_angles`, `render_profiles`, `cc_presets`, `cc_enhancers`. Read it instead of guessing ids.
- Optional text-behind-subject uses MediaPipe Selfie Segmentation and OpenCV. It requires the optional dependencies and is an approximate person mask, not professional rotoscoping.
- Optional Hindi/English auto-captions use Faster-Whisper on CPU and burn subtitles into the MP4. Install the optional dependencies first.
- The export quality check reports streams, codecs, duration and portrait dimensions.

## Quality: one full tier

- Every render runs the full pipeline: Pillow titles, optical flow, full shutter blur, all effects. The old Ultra Low-RAM / Student / High-Power quality tiers were removed; `performance_mode` is still accepted for compatibility but no longer downgrades anything (the response reports `mode: "high"` and the value you sent as `requested_mode`).
- Defaults: 1080×1920 at 30 FPS, x264 `fast`, CRF 19, auto threads, 192 kbps audio.
- To go lighter, change the **export**, not the renderer: `quality` accepts `1080p60`, `1080p30`, `720p`, `480p`, `proxy` (540×960); `proxy=true` also works. Only resolution/encoder cost changes — titles, optical flow and blur still run.
- Never promise a fixed render time or 1080p on every machine. Measure the actual export and inspect `performance.encoder` and the profile in the response.

## What the plan can drive (all wired)

Everything below reaches the active single-pass renderer and is reported back in `performance`:

| Control | Plan / API field | Applied by |
|---------|------------------|------------|
| Titles | `video_text`, `text_style`, `text_animation`, `text_engine`, `text_font_size` | `render._build_text_stage` |
| Layers, mattes, blends | `layers[]` | `render._build_layer_stage` |
| Grade windows | `fx.adjustment_layer` with `start`/`end` | `composite.adjustment_layer_range` |
| Speed ramps | `speed_ramp` keyframes + easing | timestamp remap |
| Optical flow | `optical_flow_quality`, `shutter_angle` | `optical_flow` / `motion_blur` |
| CC + Enhance | `cc_preset`, `cc_intensity`, `enhance_*` | `grade.build_cc_chain` |
| Camera / shake / vignette | prompt FX + `camera_mode` | `_build_fx_graph` |
| Watermark, cutout, reframe, punch | studio fields | reframe + overlay stages |

The separate `build_master_viral_filtergraph` helper is not the route used by POST /api/render; do not claim it is.

## Honest capability limits

- Beat synchronization is an audio-energy estimate, not semantic scene understanding.
- The project does not provide object-aware tracking, generative video, true 3D geometry, or advanced per-object compositing.
- MediaPipe person segmentation can produce artifacts around hair, motion blur, occlusions and fast movement.
- The speed ramp is an FFmpeg-rendered effect, not native After Effects keyframe automation.
- “3D” text treatments are layered 2D typography, not a true 3D renderer.
- It is not a full After Effects replacement. Always recommend watching the complete export before publishing.

## Niche presets and Creative Director parameters

Act as an automated After Effects Creative Director. Supported styles and their parameters:

| Style | Pacing Density | Cutout FX | Velocity Curve | Camera Impact | Typography | Sound Design | Safe‑Zone | Reframe |
|-------|---------------|-----------|---------------|--------------|------------|-------------|-----------|---------|
| `velocity_punch` | dense (cuts every 1–2 s) | neon/saber edge glow | aggressive (1000% spikes) | strong (scale 115‑130%, shake) | kinetic_bounce, frosted glass | risers, whooshes, impact on bass, sub‑drop | standard (14%/22%/12%) | on |
| `docu_storytelling` | moderate (cuts every 3–4 s) | subtle glow, halation | moderate (600% spikes) | moderate (scale 105‑115%, drift) | editorial_serif, glass cards | voice‑ducking, low‑level SFX | standard | on |
| `saas_motion` | light (cuts every 5–6 s) | none | gentle (300% spikes) | weak (scale 102‑108%) | kinetic_viral_pop, glassmorphic UI | sidechain‑ducked music, minimal SFX | standard | on |
| `anime_amv` | very dense (cuts every 0.5–1 s) | saber, chromatic split | very aggressive (1200% spikes) | intense (scale 120‑140%, strong shake) | decode_typewriter, cyber accents | fast risers, anime‑style whooshes | compact (top‑safe only) | on |
| `cinematic_luxury` | moderate‑sparse (cuts every 4–5 s) | halation, film grain, .cube LUT | cinematic (800% slow‑mo into 1×) | subtle (scale 103‑107%, gentle drift) | luxury_glass, serif gold | orchestral risers, sub‑drop, sidechain | standard | on |

**Parameter schema the agent should use:**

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

### CC presets (50) and the Enhance Suite

`backend/core/grade.py` keeps the 50 most-used editor CCs as a data-driven
registry (`CC_PRESETS`: five categories of ten). Every preset scales with one
`intensity` value, `0.0` (neutral – no grade) to `1.0` (full look). Any of the
six Enhance Suite parts can be stacked on top of any preset.

| Category | Presets |
|----------|---------|
| Dark, Moody & Phonk | obsidian_phonk, midnight_teal, abyss_cobalt, blood_moon, shadow_chrome, dark_emerald_noir, graphite_matte, crimson_night, cold_steel_4k, void_contrast |
| Gaming, Fragmovie & High-Contrast 4K | valorant_neon, 4k_crystal_sharp, hyper_saturation, cyber_glitch_violet, esports_broadcast, warzone_tactical, apex_vibrant, neon_overdrive, ultra_hdr_pop, clean_montage_pro |
| Anime / AMV & Velocity Edits | amv_dream_glow, sakura_warmth, emerald_aura, velvet_violet, manga_ink_contrast, shonen_fire, icy_katana, sunset_nostalgia_amv, cyber_tokyo_night, pastel_cloud |
| Cinematic Reels, Vlogs & Social Viral | teal_and_orange_pro, clean_luxury_reel, golden_hour_glow, moody_travel_vlog, arctic_clean, warm_coffee_aesthetic, sunset_drive, editorial_fashion, tropical_aqua, soft_portrait_skin |
| Film Emulation, Vintage & Retro | kodak_gold_2383, kodak_portra_400, cinestill_800t, fuji_superia_400, vintage_vhs_90s, bleach_bypass_cinema, bw_noir_silver, bw_soft_documentary, sepia_archive, retro_70s_sunfade |

**Prompt → preset mapping** (`planner.resolve_cc_preset`, longest keyword wins;
an explicit preset id always overrides the prompt):

| Prompt says | Preset |
|-------------|--------|
| phonk, dark, obsidian | `obsidian_phonk` |
| car edit, cold steel, icy | `cold_steel_4k` |
| valorant, fragmovie | `valorant_neon` |
| 4k crystal / 4k sharp | `4k_crystal_sharp` |
| esports, tournament | `esports_broadcast` |
| warzone, tactical | `warzone_tactical` |
| anime, amv, anime glow | `amv_dream_glow` |
| cyber tokyo, neon city night | `cyber_tokyo_night` |
| teal and orange | `teal_and_orange_pro` |
| viral reel, clean luxury | `clean_luxury_reel` |
| vlog, travel | `moody_travel_vlog` |
| film, film emulation | `kodak_portra_400` |
| kodak gold | `kodak_gold_2383` |
| cinestill, halation film | `cinestill_800t` |
| vhs | `vintage_vhs_90s` |
| bw, black and white, noir | `bw_noir_silver` |
| vintage, retro, sunfade | `retro_70s_sunfade` |

**Enhance Suite** (`grade.ENHANCERS`) – all optional, all stackable:

| Field | Range | What it does |
|-------|-------|--------------|
| `enhance_4k_clarity` | 0.0–1.0 | Multi-scale `unsharp` + micro-contrast for a crisp 4K feel |
| `enhance_halation` | 0.0–1.0 | Highlight bloom (`split` → `gblur` → screen `blend`) |
| `enhance_denoise` | 0.0–1.0 | `hqdn3d` cleanup before sharpening |
| `enhance_deband` | bool / 0–1 | `deband` to kill banding in dark gradients |
| `enhance_film_grain` | 0.0–1.0 | Luminance grain (`noise`) for film/vintage CCs |
| `enhance_vignette` | 0.0–1.0 | Smooth edge darkening (`vignette`) |

Auto-enable rules (applied when the caller sends `-1`): dark/phonk presets get
`deband_clean` + `film_grain` (+ `cinematic_vignette`), gaming/4K presets get
`4k_clarity_enhance`, AMV presets get `deband_clean` + `highlight_halation`,
film presets get `film_grain` (`cinestill_800t` also gets `highlight_halation`).
A prompt that asks for "4k enhance", "glow", "grain", "deband", "vignette" or
"denoise" switches that enhancer on regardless of the preset.

API fields for `/api/analyze`, `/api/render` and `/api/edit`: `cc_preset`
(id or empty for auto), `cc_intensity` (0.0–1.0) and the six `enhance_*`
fields, where `-1` means "keep the planner default" and `0` switches the part
off. `/api/presets` returns `cc_presets`, `cc_categories` and `cc_enhancers`.

### After Effects text bundle (54 presets)

The companion panel `tools/ae/GHXZ_Lightweight_Toolkit.jsx` (section 9) builds
one animated text layer at the playhead from 54 native presets in 11
categories. Everything is native: text animators, Glow, Drop Shadow, Bevel
Alpha, Turbulent Displace, Wave Warp, Venetian Blinds, Linear Wipe and Fill.

| Category | Presets |
|----------|---------|
| Kinetic & Typography | Kinetic Pop, Word Slam, Rapid Fire, Tracking Expand, Stagger Reveal, Elastic Drop |
| Cinematic & Title | Trailer Title, Movie Credit, Elegant Fade, Gold Reveal, Letter Spacing Title, Slow Zoom Title |
| Social & Viral | Viral Pop, Neon Pulse, Shake Impact, Color Cycle, Highlight Bar, Sticker Pop |
| Glitch & Cyber | Glitch Slice, RGB Split, Scanline Type, Terminal Type, Hologram Flicker, Cyber Glow |
| Minimal & Lower Third | Minimal Fade, Thin Uppercase, Lower Third, Quote Italic, Date Stamp, Caption Bar |
| Fire & Burn | Burn Ember, Inferno Title, Laser Burn, Scorch Shadow |
| Neon, Glow & Shade | Glow Shade, Neon Tube, Dual Shadow, Soft Halo |
| Chrome, Foil & Gradient | Chrome Polish, Holographic Foil, Gold Foil, Gradient Shimmer |
| Captions & Karaoke | Karaoke Color, Karaoke Box, Beast Caption, Subtitle Pop |
| Flip, Stretch & Wave | Flipboard, Stretch In, Bounce In, Liquid Wave |
| Retro & Echo | VHS Track, CRT Scan, Echo Trail, Super 8 Flicker |

Usage: category → preset → type the text → set the size → **Add Premium Text
Layer**. Animation is keyframed on text animators, so it retimes normally.

Honest limits: styling uses `Arial-BoldMT` (and `Times-Italic` for Quote
Italic); effects that an AE build does not expose are skipped one by one;
Trailer Title and Echo Trail create extra `_DEPTH*` / `_ECHO*` layers. These presets are **After Effects only**. The FFmpeg render path has its own 11 styles in `backend/core/text_engine.py` (listed above); the two libraries are different, so never claim `/api/render` can produce these 54 AE presets or that the AE panel uses the Pillow engine.

**QA gate (section J) – must run on every render:**

- J.1 Resolution & aspect: output is 1080×1920 by default, or the explicit `quality` request (`1080p60`, `720p`, `480p`, `proxy`). Correct reframe applied.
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
