from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .media import MediaError, require_binary, run


def render_video(video: Path, audio: Path | None, output: Path, plan: dict[str, Any]) -> None:
    require_binary("ffmpeg")
    duration = min(float(plan["duration"]), 30.0)
    segments = plan.get("segments") or [{"start": 0.0, "end": duration}]
    segments = segments[:19]
    inputs = ["-i", str(video)]
    if audio:
        inputs += ["-i", str(audio)]

    filters: list[str] = []
    labels: list[str] = []
    for index, segment in enumerate(segments):
        start = max(0.0, float(segment["start"]))
        end = min(duration, float(segment["end"]))
        if end <= start:
            continue
        label = f"v{index}"
        filters.append(
            f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS,"
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1"
            f"[{label}]"
        )
        labels.append(f"[{label}]")
    if not labels:
        raise MediaError("The edit plan contains no valid video segments.")

    if len(labels) == 1:
        filters.append(f"{labels[0]}null[vbase]")
    else:
        filters.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[vbase]")

    effects = set(plan.get("effects", []))
    chain: list[str] = []
    if "contrast" in effects:
        chain.append("eq=contrast=1.12:saturation=1.18")
    elif plan.get("profile") == "energetic":
        chain.append("eq=contrast=1.06:saturation=1.10")
    if "monochrome" in effects:
        chain.append("hue=s=0")
    if "sharpen" in effects:
        chain.append("unsharp=5:5:0.65:3:3:0.25")
    if "vignette" in effects:
        chain.append("vignette=PI/5")
    if "subtle_punch_zoom" in effects:
        chain.append("scale=iw*1.06:ih*1.06,crop=1280:720")
    if "green_screen_key" in effects:
        chain.append("chromakey=0x00FF00:0.18:0.08")
    if "blue_screen_key" in effects:
        chain.append("chromakey=0x0000FF:0.18:0.08")
    if plan.get("title"):
        safe = str(plan["title"]).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace("%", "\\%")
        chain.append(f"drawtext=text='{safe}':fontcolor=white:fontsize=52:borderw=3:bordercolor=black:x=(w-text_w)/2:y=h*0.12:enable='between(t,0,3)'")
    if "fade_out" in effects:
        fade_start = max(0.0, duration - 0.8)
        chain.append(f"fade=t=out:st={fade_start:.3f}:d=0.8")
    filters.append("[vbase]" + (",".join(chain) if chain else "null") + "[vout]")

    if audio:
        filters.append(f"[1:a]atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0,duration-0.5):.3f}:d=0.5[aout]")
        maps = ["-map", "[vout]", "-map", "[aout]"]
    else:
        # Preserve source audio when no external track was supplied.
        maps = ["-map", "[vout]", "-map", "0:a?"]

    command = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), *maps,
               "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "ultrafast",
               "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
               "-movflags", "+faststart", str(output)]
    run(command, timeout=600)
    if not output.exists() or output.stat().st_size == 0:
        raise MediaError("FFmpeg finished without producing an output file.")
