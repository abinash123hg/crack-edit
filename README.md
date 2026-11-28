# CRACK EDIT v0.6.0

**Private, local, CPU-rendered video editor for creator Reels and short-form videos.**

Upload source footage, optional Hindi/English voiceover and music, describe the edit, analyse beat candidates, build a creator-style plan, render, mix audio, optionally generate captions, and run export QC.

## v0.6.0 professional pipeline

- Keeps the original lightweight prompt-driven effects and Windows launcher.
- Supports source audio + separate voiceover + music in one finishing mix.
- Music ducking under speech, loudness normalization and peak limiting.
- Optional Hindi/English auto-captions using local Faster-Whisper (CPU int8).
- Caption burn-in and export quality checks.
- Beat analysis reports estimated BPM and confidence, not just raw energy peaks.
- 60-second source limit for longer Reels and short-form edits.
- No cloud processing or paid API. Video encoding remains CPU-based with FFmpeg/libx264.

## Quick start (Windows)

1. Install Python 3.12+ and a full FFmpeg build (both \`ffmpeg\` and \`ffprobe\` must be on PATH).
2. Double-click \`start_crack_edit.bat\`.
3. Open http://127.0.0.1:8765.
4. Upload video, optional voiceover and optional music.
5. Describe the edit, analyse, then render.

### Optional auto-captions

Install the optional transcription dependency once:

\`\`\`powershell
.venv\\Scripts\\python.exe -m pip install -r requirements-pro.txt
\`\`\`

The first transcription run downloads the selected Whisper model. Captions run locally on CPU. If the optional package is not installed, the app explains the install command and does not pretend captions were created.

## Audio behaviour

- Original source audio is retained when no separate voiceover is supplied.
- A supplied voiceover is mixed with optional music.
- Music is ducked beneath speech and the final mix is normalized and peak-limited.
- If no speech or music exists, a valid silent audio stream is generated.
- Beat/BPM values are estimates from audio energy; review the edit before export.

## Important limits

- This is a lightweight creator editor, not a pixel-identical After Effects replacement.
- Person cutout / rotoscoping, optical-flow tracking, generative video and advanced per-object compositing are not claimed as built-in features.
- CPU-only 1080p rendering can take time, especially with long clips and captions.
- The QC report checks stream presence, codecs, duration and minimum resolution. Always watch the exported video before publishing.

## Licence

MIT. Private repository.
