# Changelog — crack-edit velocity-edit upgrade

## Summary

Completed the velocity-edit upgrade: real drop detection + double-cut flash,
four real transitions wired through the planner and the render graph, a
frame-aware vertical watermark, an extended QA gate with a one-shot re-render,
a logo intro, velocity grade/export defaults, and the matching frontend
controls. Public API contracts are unchanged; user source files are never
overwritten.

## Long-video pipeline (added)

- **Auto-splitter** (`backend/core/visual_analysis.py:plan_long_video_shots`) —
  a single upload of 8 s or longer is sampled densely and cut into 8–9
  non-overlapping, highest-interestingness windows of ~1.5–2.5 s, targeting a
  ~15 s timeline. Falls back to evenly spaced windows without OpenCV.
- **Silent source** — long-video windows are trimmed and joined with `-an`; the
  original audio never reaches the export when a music track is supplied.
- **Strong beat analysis** (`audio.py:analyze_beats`) — now returns `drops`,
  `quantized` (the tempo grid) and `strong_beats` alongside `beats`,
  `bass_hits` and `confidence`, with bass hits weighted highest.
- **Beat-synced placement** (`audio.py:select_cut_points`) — picks cuts ~1.7 s
  apart on the strongest nearby beat, with a bonus for beats that land on a
  drop, so cuts sit on the kick instead of on every onset.
- **Beat-locked planner** (`planner.py:build_plan(cut_points=…, beat_locked=True)`)
  — uses the chosen boundaries verbatim (no forced 1 s hook cut, no niche
  max-shot sub-division) and still adds the drop flash double cut.
- **API** — `long_video_mode` (`auto` | `on` | `off`) on `/api/analyze` and
  `/api/render`; `auto` (default) splits single videos of 8 s or longer, `off`
  preserves the old behaviour, so the multi-clip workflow is unchanged.
- Tests: `tests/test_long_video_pipeline.py` (8 tests) covers the splitter, the
  strong-beat picker, the beat-locked plan, the muted output and the API flag.

## Bugs fixed

### 1. `speed_streak` used a non-existent filter (`backend/core/transitions.py`)
`radialblur` is not an FFmpeg filter, so the render failed with rc 8. Replaced
with a real graph: `zoompan` zoom-in → `gblur` → `noise` speed-lines →
`tblend` motion blur → `crop`. Verified: the graph runs on a testsrc colour
clip with `ffmpeg` rc 0 (`tests/test_velocity_upgrade.py::SpeedStreakTests`).

### 2. `vertical_corner_lock` overlay used overlay size instead of frame (`backend/core/watermark_pro.py`)
FFmpeg's overlay `w`/`h` are the overlay clip's size, not the frame. The
position now uses the frame (`main_w`/`main_h`): `x = main_w*0.13`,
`y = main_h - overlay_h - main_h*0.22`, keeping the 90° rotation, brand GHXZ
and opacity 0.60. Verified by rendering on a black 1080×1920 frame and asserting
the watermark bbox lands in the bottom-left safe zone
(`VerticalCornerLockTests`).

### 3. Drop double cut was removed by min-shot-length (`backend/core/planner.py`)
`_build_segments` now takes `drop_times` and `fps`, and exempts the drop and the
frame two frames later (and the same for `drop2`) from the minimum-shot filter.
Plan fps is threaded through (no hard-coded 30). Verified: a plan for
`drop_time=8.0`, `drop2_time=12.0` at 30 fps contains cuts at 8.0, 8.067, 12.0,
12.067 (`DoubleCutTests`).

### 4. Transitions were never used (`planner.py`, `render.py`)
The planner now assigns one velocity transition per cut
(`liquid_smear`, `spin_90`, `speed_streak`, `flash_frame`), never the same twice
in a row, with `speed_streak` on the drop cut and a `flash_frame` on its paired
double cut. `render_video` appends the transition filter chain inline on each
segment and forces the concat path, so the exported filtergraph contains the
real filters (exposed as `result["filtergraph"]`). The plan validator accepts
the new names. Verified by rendering and inspecting the filtergraph
(`TransitionWiringTests`). A real render's filtergraph contained `gblur=sigma=6`,
`rotate=` and `noise=alls` per cut.

### 5. Real `liquid_smear` / `spin_90` (`transitions.py`)
- `liquid_smear` honours `direction` (horizontal/vertical), `frames` (3–5) and
  `at_time`, using directional `gblur` plus a colour-channel tint.
- `spin_90` animates a `rotate` filter over 4–6 frames at 1080×1920 with
  `scale`/`crop` to fill and motion blur; no `transpose`, no resolution change.
Both run through `ffmpeg` rc 0; the exported `spin_90` keeps 1080:1920 and
contains no `transpose` (`TransitionWiringTests`).

### 6. `detect_drop` dead code, planner fps, app override (`audio.py`, `planner.py`, `app.py`)
- Deleted the unreachable body after `return drops[0] if drops else None`.
- The planner reads `fps` from the plan / parameter instead of hard-coding 30.
- When a `drop_time` override is supplied, `/api/analyze` still computes the
  onset grid and detects `drop2_time` (the override only pins the first drop).

## Features implemented

### 7. Extended QA gate (`tools/qa/gate.py`, `backend/app.py`)
New checks: `drop_hit` (a cut and a flash within 40 ms of each drop),
`watermark_position` (bottom-left/right safe zone), and `text_timing`
(beat-synced text starts on an onset). `cut_to_onset >= 85%` and
`cut_to_bass >= 70%` remain. Intentional double-cut flash frames (`flash_frames`
in the plan) are excluded from the sync denominator because they are a visual
effect, not a musical cut. The gate always writes `qa_report.json`. On a miss
`/api/render` calls `_adjust_plan_for_qa` (snaps segment starts onto onsets,
forces the drop flash) and re-renders once; the response reports
`qa_adjustment` and the final report.

### 8. Logo intro (`planner.py`, `render.py`)
`logo_intro=true` opens on 1.4 s of black plus a fading logo reveal; the first
cut is pushed past the intro, the watermark is suppressed until the intro ends
(`enable='gte(t,1.4)'`), and the retention hook / first-cut timings are measured
from the end of the intro (`plan["intro"]`).

### 9. Velocity grade / export defaults (`backend/app.py`)
For `velocity_punch` / `anime_amv` (and game styles) the colour grade defaults
to `teal_and_orange_pro` (`valorant_neon` / `cyber_tokyo_night` for game) with
4K clarity 0.6, halation 0.4 and vignette 0.3, unless the user sets them. Export
stays 1080×1920, 30 fps, CRF 19 (unchanged profile). Landscape sources are
reframed to 9:16 with the subject centred via `reframe_to_portrait`.

### 10. Frontend (`frontend/app.js`, `frontend/index.html`) and docs
- Show detected `drop` / `drop2` and onset count after analysis.
- **Drop time override** number field (`drop_time`).
- **Logo intro** checkbox (`logo_intro`).
- **Velocity transition style** picker (`transition_style`).
- README documents drops, double cuts, velocity transitions, logo intro, grade
  defaults and the QA gate.

## Tests

- Full suite: **240 passed** (`python -m pytest tests/ -q`), 0 failures.
  The 225 pre-existing tests plus 15 new tests in `tests/test_velocity_upgrade.py`.
- New tests cover: speed_streak/vertical_corner_lock/double-cut/transition
  wiring/liquid_smear+spin_90 with `ffmpeg` rc 0, dead-code + override detection,
  the QA gate checks + report, logo intro timings, velocity defaults, and the
  frontend/endpoint field wiring.

## Verified end-to-end

- `/api/render` on **3 clips + music** returned 200 and produced `final.mp4`;
  `tools/qa/gate.py` PASSED on the exported MP4 (100% onset/bass sync, 0 black
  frames, −14.4 LUFS; `drop_hit` N/A).
- With a `drop_time=4.0` override the same render PASSED with `drop_hit` True,
  cuts at 4.0 and 4.067 (double cut preserved), `speed_streak` on the drop and
  93.8% onset/bass sync.
- Sample artifacts: `docs/velocity_sample/sample_render.mp4`,
  `docs/velocity_sample/qa_report.json`, `docs/velocity_sample/plan.json`.

## Reference-edit style memory (v0.9.8)

- `reference/memory.py` now stores per-reference on-screen style (CC text,
  watermark text/style/position/opacity, text style/motion, colour grade,
  aspect, caption hold) read from extracted frames, plus dialogue timing from
  the supplied transcripts (`reference/transcripts/`).
- Added `load_transcript`, `dialogue_stats`, `STYLES`, `style_target`,
  `--restyle` (refresh style/dialogue without re-analysing audio).
- `summarise` now includes a `style` target (majority vote); `to_edit_settings`
  now emits `caption_style`, `watermark_brand`, `watermark_style`,
  `watermark_position`, `grade`, `caption_hold_seconds`.
- Tests: 16 passing in `tests/test_reference_memory.py`.
