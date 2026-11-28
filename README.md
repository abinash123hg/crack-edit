# CRACK EDIT v0.4.0

**Free, local, 100% CPU-only video editor for short high-energy clips.**

Upload a video (max 30s) + optional music + a plain-language prompt.  
It detects beats, builds an edit plan, applies creator-style effects, and renders with pure **libx264** (no GPU, no NVENC, no CUDA).

Works on basic 4–8 GB student laptops and high-core machines.

---

## Key features (v0.4.0)

- **100% CPU-only** — never uses GPU encoders
- **Auto hardware profile**
  - Student mode (≤8 GB RAM or ≤4 cores) → 720p, ultrafast, low heat
  - High-power mode → 1080p, better quality, uses all CPU cores
- One-click launcher (`start_crack_edit.bat`)
- Auto storage cleaner (deletes jobs older than 30 minutes)
- Beat detection + camera punches, kinetic type, impact flashes, tactile look, etc.
- After Effects GHXZ companion toolkit included in `tools/ae/`

---

## Quick start

1. Double-click **`start_crack_edit.bat`**
2. Browser opens at http://127.0.0.1:8765
3. Upload video + music → choose performance mode → Analyse → Render

---

## Performance modes

| Mode | When | Output | FFmpeg |
|------|------|--------|--------|
| Auto | Default | Detects RAM + cores | — |
| Student | Low RAM / few cores | 720p, fast | `-preset ultrafast -crf 22 -threads 2` |
| High-Power | >8 GB + >4 cores | 1080p | `-preset fast -crf 17 -threads 0` |

Both modes use **libx264** only.

---

## Project structure

```
crack-edit/
├── backend/
│   ├── app.py
│   ├── hardware_profile.py   ← CPU/RAM detection
│   └── core/                 ← audio, planner, render
├── frontend/
├── tools/ae/                 ← After Effects GHXZ toolkit
├── tools/ffmpeg/             ← crisp export scripts
├── start_crack_edit.bat
└── requirements.txt
```

---

## Licence
MIT. FFmpeg is an external dependency.
