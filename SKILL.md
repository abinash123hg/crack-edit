---
name: crack-edit
description: Use CRACK EDIT to create short-form edits from raw clips and music, with beat-aware cuts, creator effects, smooth speed ramps, audio finishing, optional captions and vertical MP4 export.
---

# CRACK EDIT plugin

This plugin provides the CRACK EDIT video-editing workflow. Read [the full skill guide](./skills/crack-edit/SKILL.md) for startup commands, API usage, editing capabilities, hardware profiles, and limitations.

CRACK EDIT runs locally with FastAPI and FFmpeg. It does not upload footage to a cloud AI service and does not require Ollama or a paid API. Ask for the user's footage, music, and desired style; analyse the media, review the generated edit plan, render, and verify the export report before claiming completion.

The browser Quick Edit workflow requires **3–12 clips**, each no longer than about 6 seconds, plus one music track. Combined raw footage is limited to 72 seconds; the planned export timeline is capped at 60 seconds. The API also supports a single source video.

High-Power mode is configured for 1080×1920 at 30 FPS. Student mode is 720×1280 at 24 FPS, and Ultra Low-RAM mode is 480×854 at 24 FPS. Never promise a fixed render time or 1080p on every machine.

Optional MediaPipe person masking and Faster-Whisper captions require requirements-pro.txt. The visible watermark, camera-mode, and Bezier/optical-flow controls are not yet fully connected to the active renderer; check the full guide and limitations before describing them as available export features.
