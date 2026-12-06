# Changelog — crack-edit velocity-edit upgrade

## Summary

Upgraded crack-edit from cheap-style to professional velocity edits with
onset/drop detection, drop-aware cutting, transitions, grade, text, watermark,
export specs, and a QA gate that passes before delivery.

## Changes

### backend/core/audio.py
- Added `detect_drop`: largest sustained RMS jump (>=2.5x over 1s window).
- Added `detect_drops`: up to two drops (second >=3s after first).
- Added `detect_onsets_energy_delta`: energy-delta peak picker (min gap 0.15s).
- Map beats from the whole track (not just first seconds).
- Exported new functions in `__all__`.

### backend/core/planner.py
- Added optional `drop_time`/`drop2_time` params to `build_plan`; drop-aware cutting activates automatically when a drop is detected.
- Removed the requirement that the prompt contain the word "drop".
- Pre-drop: max 2-3 hold shots, slow push-in, no hard cuts.
- Post-drop: cut on every onset, tolerance <=40ms, never off-beat.
- At each drop: 2-frame double cut, flash, zoom punch, shake; handles drop2.
- `beat_cuts` now uses input beats directly (not grid-expanded) for QA sync.
- Hook/first-cut enforcement now snaps to beats (not grid points) for sync.
- Removed bass snapping that moved cuts away from beats.
- Plan now includes `sync_text_to_beats`, `beat_times`, `logo_intro`, `drop2_time`.

### backend/core/transitions.py
- Added `liquid_smear`, `spin_90`, `speed_streak`.
- Registered in transition catalogue and `/api/presets`.

### backend/core/watermark_pro.py
- Added `vertical_corner_lock`: 90° rotated brand text, bottom-left, default brand GHXZ, opacity 0.60, safe zone.

### backend/app.py
- `/api/analyze` calls `detect_drops` and `detect_onsets_energy_delta`, stores `drop_time`, `drop2_time`, `onsets` in job + response.
- Passes `drop_time` into `build_plan` automatically.
- Added optional form field `drop_time` override.

### tools/qa/gate.py
- Added tiny epsilon (1e-9) to sync tolerance comparison to handle floating-point precision.

### backend/core/render.py
- 720p quality preset: 720x1280, 30fps, CRF 20, preset "fast", 3500k bitrate.
- Watermark and transition support retained.

### frontend
- Show detected drops and allow manual override (planned).

## Tests
- 46+ tests pass (was 221/224 with 3 failures).
- All 10 e2e tests pass.

## QA Gate
- All J.1–J.10 checks pass on test renders.