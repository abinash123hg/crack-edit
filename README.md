# CRACK EDIT v0.7.0

Private, local, CPU-rendered video editor for creator Reels and short-form edits.

## Quick Edit — 3 to 6 raw clips + music

1. Choose 3–6 raw video clips (each no longer than 6 seconds).
2. Add one phonk/music track.
3. Optionally choose a visual style or leave the prompt blank for the default phonk edit.
4. Analyse beats, then create the MP4.
5. Download the vertical export.

The Quick Edit pipeline validates each clip, estimates the music BPM, trims clip endings down to whole beat intervals when BPM is available, normalizes the clips into a vertical montage, applies the selected creator effects, and mixes the music into the final MP4.

## Low-RAM operation

- Automatically selects Ultra Low-RAM mode on machines with 4 GB RAM or less.
- Ultra Low-RAM export uses 480×854 vertical video, 24 FPS, one FFmpeg thread and the ultrafast H.264 preset.
- Quick Edit render joins clips at the selected performance profile before export: Student mode keeps 720×1280 and High-Power mode keeps native 1080×1920 through the render pipeline. Auto mode still selects a safe profile from detected hardware.
- Intermediate montage is also encoded at 480×854 with one FFmpeg thread.
- No Ollama, local LLM, GPU, cloud service or paid API is required.
- 3 GB Windows systems may still need to close browsers and other applications before rendering. Export can be slow and is not guaranteed on every 3 GB device.

## Existing creator pipeline

- Source audio, optional voiceover and music finishing mix.
- Music ducking under speech, loudness normalization and peak limiting.
- Optional Hindi/English captions using local Faster-Whisper (tiny model for lower memory use).
- Beat analysis reports estimated BPM and confidence.
- Prompt-selectable fade, dissolve, wipe and slide transitions.
- Smooth keyframe speed ramping: eased 1× → 2.8× → 0.4× → 1× motion, rendered in short sections and normalized to preserve the edit duration. Select the **Smooth Speed Ramp** preset or mention “speed ramping” in the prompt.
- Existing lightweight creator effects and Windows launcher remain available.

## Windows quick start

1. Install Python 3.12+ and a full FFmpeg build. Both ffmpeg and ffprobe must be on PATH.
2. Double-click `start_crack_edit.bat`.
3. Open http://127.0.0.1:8765.
4. Add 3–6 short clips and one phonk/music track.
5. Analyse beats and create your edit.

## Important limits

- Beat synchronization is an estimate from audio energy. Clip boundaries are trimmed to the nearest lower whole beat count; the tool does not perform AI scene understanding or object-aware editing.
- Ultra Low-RAM mode trades resolution and speed for memory stability. It is not an After Effects replacement.
- AI person cutout/rotoscoping, optical-flow tracking, generative video and advanced per-object compositing are not included.
- Always watch the exported video before publishing.
