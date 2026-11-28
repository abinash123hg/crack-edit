# CRACK EDIT v0.5.0

**Private, local, 100% CPU-only video editor for high-energy short clips.**

Upload a video (max 30s) + optional music + a plain-language prompt → beat detection → creator effects → FFmpeg render.

No cloud. No paid API. No Claude required. Runs on student laptops.

---

## Why this exists

Viprasol’s Claude Video Editing Skills is a powerful full editor (95 skills, transcription, mattes, platform delivery).  
**CRACK EDIT** is the opposite: extremely lightweight, private, double-click, and focused on fast 15–30 second high-energy edits.

Use Viprasol when you need a full AI pipeline with Claude.  
Use CRACK EDIT when you just want quick, punchy results on any laptop.

---

## Features (v0.5.0)

- 100% CPU (`libx264` only)
- Auto Student / High-Power mode
- Strong creator styles: camera punch, kinetic type, glass, neon, chaos, impact flash, tactile film look
- Beat-aware cuts
- One-click Windows launcher
- Auto cleanup of old jobs (30 min)
- After Effects GHXZ companion toolkit included

---

## Quick start

```bash
git pull
# then double-click:
start_crack_edit.bat
```

Browser opens at http://127.0.0.1:8765

---

## Example prompts

```
camera punch, kinetic type, impact flash, glass, title: 'AIFLUX'
cinematic, slow-push, depth reveal, tactile, soft glow
whip pan, neon, kinetic type, led-sign
chaos, kinetic type, camera punch, sharpen
glass, clean minimal, letterbox, fade out
```

---

## Structure

```
crack-edit/
├── backend/          # FastAPI + planner + render
├── frontend/         # simple UI
├── tools/ae/         # After Effects GHXZ toolkit
├── tools/ffmpeg/     # crisp export scripts
└── start_crack_edit.bat
```

---

## Licence
MIT. Private repo — only you have access.
