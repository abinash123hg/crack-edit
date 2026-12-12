# CRACK EDIT

**Local, CPU-first short-form video editor** built with FastAPI + FFmpeg.
Creates vertical MP4 edits from short clips + music with beat-aware cuts, creator effects, speed ramps, optional person masking, and loudness-normalised audio.

> Not an autonomous scene-understanding model or After Effects replacement. Export time and quality depend on your machine, footage, profile, and enabled processing.

---

## Quick Edit workflow (3–12 clips + music)

1. Select **3–12 video clips** (each ≈ ≤ 6 s; backend hard limit 6.15 s).
2. Add one music track.
3. Optionally add voiceover, editing prompt, and on-screen text.
4. Leave **Quality** on Full Quality (1080p, every effect); lower **Export Quality** only when the machine is slow.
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

The browser UI requires multiple clips + music. The API also accepts a single source video (optional music); a single upload of 8 s or longer is auto-split into short strong clips (see **Long-video auto-split**).

---

## Smart shot selection (v0.9.5)

Every multi-clip analyse now looks inside each upload instead of keeping its
opening seconds. `backend/core/visual_analysis.py` samples each clip and scores
candidate windows on motion energy, sharpness, face presence and subject
centrality, then blends them with style weights into one **interestingness**
score:

| Style | Motion | Sharpness | Face | Centrality |
|---|---|---|---|---|
| velocity_punch | 0.40 | 0.20 | 0.25 | 0.15 |
| anime_amv | 0.38 | 0.24 | 0.23 | 0.15 |
| cinematic_luxury | 0.15 | 0.40 | 0.30 | 0.15 |
| saas_motion | 0.30 | 0.35 | 0.10 | 0.25 |
| docu_storytelling | 0.10 | 0.25 | 0.45 | 0.20 |

The best 1.2–2.8 s window per clip is cut frame-accurately and those windows
are joined into the analysed source, so the plan and the render work on the
strongest footage. `/api/analyze` and `/api/render` accept
`smart_shot_selection=false` to keep the full clips, and the response exposes
`shot_selection` (per-shot start/end/score) plus `source.shot_selection`.

## Long-video auto-split (v0.9.7)

A single 2–3 minute upload used to be treated as one flat timeline. It is now
split automatically when it is at least `LONG_VIDEO_MIN_SECONDS` (8 s):
`backend/core/visual_analysis.py:plan_long_video_shots` samples the whole clip
densely (`MAX_SAMPLES` = 240) and greedily picks 8–9 **non-overlapping**,
highest-interestingness windows (motion + sharpness + face + centrality). Clip
lengths come from the music:

1. `backend/core/audio.py:analyze_beats` now also returns `drops`, `quantized`
   (the tempo grid) and `strong_beats`.
2. `select_cut_points` walks the track ~1.7 s at a time and keeps the strongest
   nearby beat — bass hits (the kick) score highest, and a beat on a drop gets a
   large bonus — so a phonk track yields 8–9 cuts, not a per-beat strobe.
3. The splitter trims each window to the gap between consecutive cut points, so
   the concatenated boundaries *are* the beats.
4. `build_plan(cut_points=…, beat_locked=True)` uses those boundaries verbatim
   (no forced hook cut, no niche `max_shot` sub-division) and still adds the
   drop flash double-cut on top.

The joined source is ~15 s and silent: every `trim_window`/`join_video_clips`
call uses `-an`, and the render maps only the supplied music. `long_video_mode`
(`auto` | `on` | `off`) controls it on `/api/analyze` and `/api/render`; `auto`
(default) only splits when the upload is ≥ 8 s, and `off` keeps the old
single-source behaviour. The response exposes `shot_selection.long_video` and,
per shot, start/end/score.

## Reference-edit memory (v0.9.8)

`reference/memory.py` measures the references the owner sends before a job, so
pacing comes from data instead of a guess:

~~~bash
python -m reference.memory --dir "C:/Users/me/Downloads/refs" --write   # measure + store
python -m reference.memory                                             # read the stored memory
~~~

For each file it probes the container (duration, resolution, fps, audio), finds
every visual cut with ffmpeg's scene detector (`select=gt(scene,0.25)` +
`metadata=print`, so the scene score is kept), derives shot lengths, the gap
median and how regular that gap is, then runs `audio.analyze_beats` and
`audio.select_cut_points` to score cut-to-beat, cut-to-kick and strong-beat
coverage. Measurements land in `reference/references.json` next to the module;
`summarise()` folds them into a target style and `to_edit_settings()` turns that
into CRACK EDIT settings (`style`, `pacing_density`, `max_shot_seconds`,
`quality`, `reframe`, `cc_preset`, `text_style`, `text_animation`,
`caption_style`, `watermark_brand`, `watermark_style`, `watermark_position`,
`grade`, `caption_hold_seconds`).

On-screen text/CC/watermark/text-motion/colour are read from the extracted
frames (Whisper transcripts carry audio only) and stored per reference plus an
aggregated `style` target. The owner's transcripts live in
`reference/transcripts/` (ref01/ref02/ref03). Refresh the style memory without
re-analysing audio:

~~~bash
python -m reference.memory --restyle --write
~~~

What the six stored references show (16–25 s, 30 fps, three 9:16 and three
16:9):

| Ref | Cuts | Cuts/s | Median shot | First cut | Notes |
|---|---|---|---|---|---|
| spiderman_dialogue | 17 | 0.68 | 1.23 s | 0.93 s | dialogue scene |
| cap_hero_dialogue | 16 | 0.65 | 0.83 s | 1.90 s | dialogue scene |
| i_will_find_you | 17 | 0.99 | 0.40 s | 0.03 s | trailer-style, 1 flash |
| ref04 | 19 | 1.06 | 0.42 s | 3.93 s | music-driven |
| ref05 | 16 | 0.86 | 0.80 s | 2.93 s | music-driven |
| ironman_armor | 23 | 1.43 | 0.52 s | 0.57 s | gaming capture |

The music-driven refs cut ~1.1 times per second with sub-second shots, which is
about 1.5x denser than the planner's default nine cut points at 1.667 s (the
12-clip media cap is the closest match). Cut-to-strong-beat coverage on the
references is low (~0.11) because their audio is speech and game SFX, not a
phonk grid, so a beat-locked render should beat those numbers rather than
match them. Honest limits: scene detection misses some speed ramps and can
split a flash into two cuts, and beat sync remains an energy estimate.

## Velocity edits: drops, transitions, logo intro, grade defaults (v0.9.6)

- **Drop detection** — `/api/analyze` runs `detect_drops()` (up to two drops,
  ≥3 s apart) plus an energy-delta onset grid, and returns `drop_time`,
  `drop2_time` and `onsets`. A **drop time override** form field (`drop_time`)
  wins for the first drop while onsets and `drop2_time` are still detected.
- **Double cut** — the drop and the frame two frames later are kept as a
  double-cut flash even though they are shorter than the normal minimum shot.
- **Velocity transitions** — the planner assigns one transition per cut
  (`liquid_smear`, `spin_90`, `speed_streak`, `flash_frame`), never the same
  twice in a row, and forces `speed_streak` on the drop cut with a flash on the
  paired frame. They render inline on each segment, so the exported filtergraph
  contains the real FFmpeg filters. The **Velocity transition style** picker can
  pin all cuts to one transition (`transition_style` form field).
- **Logo intro** — enable **Logo intro** (`logo_intro`) to open on 1.4 s of
  black plus a logo reveal; the first cut is pushed past the intro, the
  watermark is held back until it ends, and the hook/first-cut timings are
  measured from the end of the intro.
- **Velocity grade defaults** — for velocity/game styles the colour grade
  defaults to `teal_and_orange_pro` (`valorant_neon` / `cyber_tokyo_night` for
  game footage) with 4K clarity 0.6, halation 0.4 and vignette 0.3, unless you
  set them yourself. Exports stay 1080×1920, 30 fps, CRF 19.
- **QA gate** — `tools/qa/gate.py` additionally checks a flash/hit within 40 ms
  of each drop, cut-to-onset ≥85 %, cut-to-bass ≥70 %, watermark opacity (0.60)
  and safe-zone position, and beat-synced text timing. It always writes
  `qa_report.json`; on a miss `/api/render` adjusts the plan and re-renders once.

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
| **Style presets / Export profiles** | Complete - 4 pro CC presets + Enhance Suite |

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

## Effect modules (VFX batch)

Nine CPU-only modules in `backend/core/` build FFmpeg filter graphs for the
planner and renderer. Every function takes a params dict and returns a complete
`filter_complex` string that reads `[0:v]` and writes `[vout]` (two-input
helpers use `[1:v]`). Because the labels are parameters, graphs chain together.

| Module | Functions |
| --- | --- |
| `time_ops.py` | `time_reverse`, `freeze_frame`, `ping_pong`, `hold_keyframe`, `time_stretch`, `pixel_motion` |
| `transitions.py` | `whip_pan`, `jump_cut`, `flash_frame`, `j_cut`, `l_cut`, `zoom_punch`, `shake`, `radial_wipe`, `liquid_smear`, `spin_90`, `speed_streak`, `velocity_chain` |
| `trap_edit.py` | `trap_edit` (hard slow on the beat, instant snap back) |
| `vfx.py` | `glow`, `motion_blur`, `freeze_mb`, `echo_trail`, `ripple`, `turbulent_displace`, `venetian_blinds`, `lens_flare`, `grain`, `scanlines`, `chromatic_aberration`, `vignette`, `split_screen`, `drop_shadow`, `find_edges` |
| `depth_fx.py` | `parallax_25d`, `dolly_zoom`, `rack_focus`, `depth_of_field`, `warp_stabilize` |
| `text_fx.py` | `kinetic_text`, `scramble_text`, `text_on_circle`, `lower_third`, `caption_sync`, `per_char_reveal` |
| `watermark_pro.py` | `corner_lock`, `vertical_corner_lock`, `sliding_watermark`, `pulsing_watermark`, `logo_reveal`, `logo_shine`, `brand_logo_png` |
| `composite.py` | `chroma_key`, `luma_key`, `luma_matte`, `track_matte`, `blend_mode`, `adjustment_layer`, `content_aware_fill` (delogo or OpenCV inpaint), `mask_feather`, `mask_expansion`, `build_inpaint_patch`, `expand_mask_png` |
| `particles.py` | `rain`, `snow`, `sparks`, `dust_motes`, `confetti` (Pillow PNG sequences) |

### Enabling them from the editor / API

The frontend sends one `fx_json` form field (a JSON object). Keys are module
function names; values are `true` for defaults or a params object:

```json
{
  "glow": {"intensity": 0.5},
  "grain": {"amount": 10},
  "trap_edit": {"beat_time": 1.8, "slow_speed": 0.1},
  "kinetic_text": {"style": "pop"},
  "rain": {"count": 60},
  "corner_lock": {"corner": "br", "brand_text": "EMERALD PULSE"}
}
```

`backend.core.planner.clean_fx` validates the object (known keys only, ≤16
effects, finite numbers). `/api/analyze`, `/api/render` and `/api/edit` all
accept `fx_json`; the validated object lands in `plan["fx"]`.

### Pre-generated assets (optional, faster renders)

Particle sequences are drawn with Pillow on first use.  Pre-render them once
and every later render reuses the frames instead of redrawing them:

```powershell
python generate_assets.py                          # 1080x1920 @ 30fps, 2s, all kinds
python generate_assets.py --size 720x1280 --fps 24 --kinds rain,snow,logo
python generate_assets.py --force                  # rebuild everything
```

Output goes to `assets/generated/` (git-ignored) with a `manifest.json` and a
`meta.json` per sequence.  `backend.core.particles` checks that folder whenever
`CRACK_EDIT_ASSETS` points at it (the default is `assets/generated`), and only
reuses a sequence whose width, height, fps and frame count match the request.

### Render order

The whole export is **one ffmpeg command** (`_build_single_pass`):

`segments/transitions → speed_ramp → camera_fx → time_ops/VFX/depth → grade → composite → text → particles/watermark`

Every filter reads the previous label in the same filtergraph, so the export is
encoded exactly once. `performance.pipeline` is `"single"` when that graph ran;
if a build rejects one of the filter combinations it falls back to the staged
passes and reports `"staged"`. `performance.fx.visual`, `performance.fx.overlay`,
`performance.fx.skipped` and `performance.fx.single_pass` report what ran.

Transitions are per-clip joins, so they resolve before the global speed and
camera passes; everything from VFX onwards is applied to the joined timeline,
which is what keeps the music locked to the picture.

### Time-warp sync (music-led edits)

- **Reverse**: the picture is reversed and the music is reversed with it, on the
  exact same `0…duration` window (`atrim` before `areverse`), so the two stay
  locked instead of running against each other. `audio_mode` accepts `reverse`
  (default), `keep` or `mute`.
- **Ping-pong**: both streams are mirrored and concatenated, so the loop length
  doubles for picture and sound alike.
- **Trap edit**: the render enables `fit=True`, which slows the beat window and
  then speed-compensates the tail. The reel keeps its exact duration, the music
  is untouched, and later cuts stay on the beat grid instead of drifting late.
- **Freeze / hold**: the picture holds while the music keeps running, which is
  the intended editorial effect; the tail is compensated so nothing is lost.
- **Per-clip reverse**: `per_clip_fx=1:reverse,3:reverse` (or the editor field)
  reverses individual clips inside the timeline without touching its duration.

Measured by `tests/test_fx_wiring.py`: a click track at 0.2/0.6/1.4 s comes back
at 1.8/1.4/0.6 s after a reversed render, and unchanged after a trap edit.

### Tier-1 quality upgrades

**Optical flow speed ramps** - `backend/core/optical_flow.py`

The ramp interpolates *before* it retimes. `build_flow_speed_chain()` reads the
slowest keyframe, interpolates to `source_fps x N` (N = frames the dip needs,
capped at 4), applies the `setpts` curve, integrates the shutter blur, then
returns to the output rate. Interpolating after `setpts` (the old order) only
ever saw duplicate frames, so slow motion stayed stepped.

`plan["optical_flow_quality"]` accepts `auto`, `off`, `fast` (blend),
`balanced` (mci), `best` (aobmc + bidir + vsbmc + scene-cut detection) and
`rife`. `auto` resolves to `balanced` on every machine; only `off` skips interpolation.
RIFE is optional and never downloaded: set `CRACK_EDIT_RIFE` to a
`rife-ncnn-vulkan` binary and `CRACK_EDIT_RIFE_MODEL` to its model folder.

**Shutter-angle motion blur** - `backend/core/motion_blur.py`

A 180 degree shutter is half a frame of exposure, so the blur integrates
sub-frame samples with fractional coverage weights instead of mixing two whole
frames 1:0.35 (a ~900 degree exposure that ghosted). `plan["shutter_angle"]`
(1-360) is validated by the planner. `mode="directional"` uses `dblur` for a
true directional smear. Where sub-frame sampling is unavailable the fallback
still averages whole frames, but a shutter shorter than one frame interval
then over-blurs (documented in LIMITATIONS.md).

**Colour grading** - `backend/core/grade.py`

High-contrast presets now get a master tone curve (real toe/shoulder instead of
linear `eq` gain) and an opponent-colour split tone (`colorcontrast`). Optional
secondary correction (`cc.secondary`: `skin`, `sky`, `foliage`, `neon` via
`selectivecolor`) and a real `.cube` LUT (`cc.lut_path` -> `lut3d`, applied
before the numeric grade) are carried through plan validation. Each pass is
skipped cleanly when the local FFmpeg lacks that filter.

### Premium text engine

`backend/core/text_engine.py` renders titles with Pillow instead of `drawtext`.
Each glyph gets a gradient fill, stroke, soft shadow and glow, then is
transformed per frame (position, scale, rotation, opacity, tracking, blur) onto a
transparent RGBA plate. Plates are emitted as a PNG sequence and composited with
one `overlay`, so the export is still a single encode.

- 11 styles: gold luxe, neon tube, chrome, fire burn, glitch, karaoke caption,
  impact, editorial, gradient sunset, holographic, minimal.
- 11 animations: pop, slam, tracking, fade up, blur in, typewriter, karaoke,
  glitch, wave, flip, burn. Beat-locked when `beat_times` are present.
- Plan keys: `text_style`, `text_engine` (`auto`/`pillow`/`drawtext`),
  `text_animation`, `text_font_size`, plus the existing `text_template`
  (legacy ids are mapped onto the nearest premium style).
- `auto` always renders plates now; `text_engine="drawtext"` is an explicit
  cheap opt-out (and the automatic fallback if Pillow or a font is missing).
- Only the reveal plus ~3 s of hold are rasterised (max 240 frames); the last
  plate is cloned with `tpad` for the rest of the clip.

### Layer stack

`backend/core/layers.py` adds the compositing the single chain lacked:

- `plan["layers"]`: up to 6 overlay assets, each with `mode` (FFmpeg blend
  modes), `opacity`, `start`/`end`, `fit` (`cover`/`contain`) and an optional
  `matte` + `matte_mode` (`alpha`/`luma`) for a real track matte.
- Assets are resolved with the renderer's `_safe_asset`, so a plan can only read
  files inside the job folder; anything else is reported in
  `performance.fx.skipped` instead of failing the render.
- `absolute` adjustment layers: `composite.adjustment_layer` accepts `start`,
  `end` and `duration` and splits the timeline into before/during/after slices,
  so a grade can affect only that window.

### Honest limits

- Optical flow cannot invent occluded detail: fast crossings, hands over a
  face and hard cuts produce warping. `best` uses scene-cut detection to
  duplicate frames at cuts instead of smearing them.
- RIFE is not bundled. Without the binary, `quality="rife"` falls back to
  `minterpolate` and the render reports `rife_error`.
- `minterpolate` is the most expensive filter here (roughly 10-25x the cost of
  `blend`). It runs on every render now; pass `optical_flow_quality="off"`
  to skip it deliberately.
- Time-warp effects (`reverse`, `freeze`, `trap`, `ping_pong`) re-time video
  only; the mixed audio track is not time-warped. Output is trimmed back to the
  plan duration, so `trap_edit` shifts later frames instead of extending the reel.
- Two-stream effects (`blend_mode`, `track_matte`, `split_screen`, `whip_pan`,
  `j_cut`/`l_cut`, `parallax_25d`, `warp_stabilize`, `chroma_key`) need a second
  video input. The single-timeline renderer reports them under `skipped` instead
  of pretending they ran.
- `lens_flare`, logo watermarking and `scramble_text` need an asset or Pillow.
  A logo is auto-generated from the brand text when `logo_path` is absent, and
  all asset paths must live inside the job folder.
- `scramble_text`, the particle generators and `brand_logo_png` require Pillow
  (listed in `requirements.txt`).

## After Effects companion panel

`tools/ae/GHXZ_Lightweight_Toolkit.jsx` is a dockable After Effects panel that
mirrors the app's finishing looks using native effects only (no plugins):

- Beat detection to layer markers, shake/zoom expressions, impact flashes.
- 4K crisp master look, studio watermark, cutout rig (text behind subject).
- **4 pro CC presets + Enhance Suite** applied as one adjustment layer.
- **54 premium text presets** in 11 categories: kinetic, cinematic, social,
  glitch, minimal, fire & burn, neon glow & shade, chrome/foil/gradient,
  karaoke captions, flip/stretch/wave, and retro/echo.

Installation and workflow: [`tools/ae/INSTALL.md`](tools/ae/INSTALL.md).

## Quality

There is one tier, and it is the full one: 1080×1920 at 30 FPS, x264 `fast`,
CRF 19, auto threads, 192 kbps audio. Every render gets Pillow titles, optical
flow, full shutter blur and the complete effect set. The old Ultra Low-RAM /
Student / High-Power quality tiers are removed; `performance_mode` is still
accepted so old clients keep working, but it no longer downgrades anything.

To go lighter, choose a lower **Export Quality** (`1080p60`, `1080p30`, `720p`,
`480p`, `proxy` = 540×960) or `proxy=true`. That changes resolution and encoder
cost only — never which effects run. These are configured targets, not a
promise of speed: masking, captions, optical flow and slow CPUs can still make a
short export take more than two minutes.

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
| GET | `/api/profile?mode=auto` | Render profile (one full-quality tier; legacy `ultra_low`/`student`/`high` names are accepted and ignored) |
| POST | `/api/analyze` | Upload media, estimate beats, build plan, return reusable `job_id` (`long_video_mode=auto|on|off`) |
| POST | `/api/render` | Render from analysis `job_id` + plan (or upload media directly) |
| GET | `/api/presets` | Niche presets, cutout modes, quality options, grade looks, safe-zone presets, text styles/animations/engines, blend modes, optical-flow tiers, shutter angles |
| GET | `/api/download/{job_id}` | Download completed MP4 |

Analysis jobs are temporary (cleaned after ~30 min; work dir keeps ≤ 10 jobs). The browser reuses the analysis job so clips are not re-uploaded for render.

---

## Important implementation notes

- Active renderer: `backend/core/render.py:render_video` (FFmpeg + libx264/hardware H.264, CPU filters).
- Active speed-ramp path: `backend/core/speed_ramp.py:apply_speed_ramp`, which delegates its chain to `backend/core/optical_flow.py:build_flow_speed_chain` (interpolate -> retime -> shutter blur -> output fps). `smoothstep`/`bezier`/`damped` keyframe easing is unchanged.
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
