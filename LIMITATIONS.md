# CRACK EDIT — Capabilities & Limitations

Honest guide for users who only upload **3–6 raw clips + one phonk track** (+ optional text / watermark name).

---

## What works well automatically

| Feature | Quality |
|---------|---------|
| Beat detection + clip join near beats | Strong |
| Auto edit plan (cuts, effects, transitions) | Strong |
| Speed ramps (smoothstep + optional bezier/optical-flow helper) | Good |
| Camera-style motion (pulse / zoom / whip) | Good |
| Studio watermarks (red/green chroma styles) | Strong |
| 8 text templates (gold, neon, glass, extrude, etc.) | Good |
| **Per-word beat-synced kinetic / cyber text** | Improved |
| AI text-behind-subject (MediaPipe) | Good on clear subjects |
| Softer mask edges (morphology + temporal blend) | Improved |
| Auto-mask when template/placement is “behind subject” | Yes |
| Audio mix + optional captions | Strong |
| Instagram-oriented export settings | Strong |

---

## What was improved (this update)

1. **Per-word kinetic / cyber text** — words timed to beat timestamps (or even pacing), not only one static line.
2. **Mask edges** — morphological open/close, larger Gaussian feather, light frame-to-frame blend to reduce flicker.
3. **Behind-subject path** — selecting `behind_subject_3d` template or `behind_subject` placement triggers AI mask when text is provided.
4. **Clear docs** — this file states remaining hard limits.

---

## Remaining hard limitations (cannot be fully fixed in this stack)

| Limitation | Why |
|------------|-----|
| True Cinema 4D / real 3D extrusion + camera fly | FFmpeg has no 3D renderer; multi-layer “fake 3D” only |
| Plugin looks (Saber, Deep Glow, Trapcode, Twitch) | Need After Effects + those plugins; panel has native fallbacks |
| Broadcast-perfect hair/motion-blur masks | MediaPipe is real-time selfie quality, not rotoscope |
| Frame-perfect creative storytelling cuts | Automation snaps to beats; taste-driven cuts still need a human |
| Live AE-quality preview in browser | Offline CPU render only |
| Platform re-encode (Instagram/TikTok) | We export high quality; apps still recompress |
| Long-form / multi-scene narrative | Product is short 3–6 clip viral reels |

---

## Recommended workflow

1. Upload 3–6 clips + phonk → set watermark + text template → **Create my edit**.
2. If you need true 3D, Saber, or per-character AE animators → open the export (or source) in After Effects and use **GHXZ Lightweight Toolkit** one-click tools.
3. For final polish on a hero shot → manual mask/roto in AE still wins.

---

## Bottom line

The repo removes most repetitive work (beats, basic cuts, text, watermark, speed, camera motion, optional AI cutout).  
It does **not** replace a motion designer for high-end commercial 3D type or perfect rotoscope.  
Use it for fast viral drafts and AE for final craft when needed.
