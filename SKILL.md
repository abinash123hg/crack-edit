---
name: crack-edit
description: Use CRACK EDIT to create short-form edits from raw clips and music, with beat-aware cuts, creator effects, smooth speed ramps, audio finishing, optional captions and vertical MP4 export.
---

# CRACK EDIT plugin

This plugin provides the CRACK EDIT video-editing workflow. Read [the full skill guide](./skills/crack-edit/SKILL.md) for startup commands, API usage, editing capabilities, hardware profiles, and limitations.

CRACK EDIT runs locally with FastAPI and FFmpeg. It does not upload footage to a cloud AI service. Ask for the user's footage, music, and desired style; analyse the media, review the generated edit plan, render, and verify the export report before claiming completion.

Quick Edit requires 3–6 clips (each up to 6 seconds) and one music track. High-Power mode supports 1080×1920 portrait output when the hardware profile allows it.