from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from .media import MediaError, require_binary, run


def _escape_drawtext(value: str) -> str:
    return (value.replace("\\", "\\\\").replace(":", "\\:")
            .replace("'", "\\'").replace("%", "\\%").replace(",", "\\,"))


def render_video(video: Path, audio: Path | None, output: Path, plan: dict[str, Any]) -> None:
    require_binary("ffmpeg")
    duration = min(float(plan["duration"]), 30.0)
    segments = (plan.get("segments") or [{"start": 0.0, "end": duration}])[:19]
    valid = []
    for segment in segments:
        start = max(0.0, float(segment["start"]))
        end = min(duration, float(segment["end"]))
        if end > start:
            valid.append((start, end))
    if not valid:
        raise MediaError("The edit plan contains no valid video segments.")

    inputs = ["-i", str(video)]
    if audio:
        inputs += ["-i", str(audio)]

    filters: list[str] = []
    source_labels = "".join(f"[src{i}]" for i in range(len(valid)))
    if len(valid) == 1:
        filters.append("[0:v]null[src0]")
    else:
        filters.append(f"[0:v]split={len(valid)}{source_labels}")

    segment_labels: list[str] = []
    for index, (start, end) in enumerate(valid):
        label = f"v{index}"
        filters.append(
            f"[src{index}]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS,"
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1"
            f"[{label}]"
        )
        segment_labels.append(f"[{label}]")

    if len(segment_labels) == 1:
        filters.append(f"{segment_labels[0]}null[vbase]")
    else:
        filters.append("".join(segment_labels) + f"concat=n={len(segment_labels)}:v=1:a=0[vbase]")

    effects = set(plan.get("effects", []))
    base = "vbase"
    if "green_screen_key" in effects or "blue_screen_key" in effects:
        key_color = "0x00FF00" if "green_screen_key" in effects else "0x0000FF"
        filters.append(f"[vbase]format=rgba,chromakey={key_color}:0.18:0.08[keyfg]")
        filters.append(f"color=c=black:s=1280x720:d={duration:.3f}[keybg]")
        filters.append("[keybg][keyfg]overlay=shortest=1:format=auto[vkey]")
        base = "vkey"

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
        chain.append("zoompan=z='min(zoom+0.0015,1.12)':d=1:s=1280x720:fps=30")
    if "zoom_out" in effects:
        chain.append("zoompan=z='if(eq(on,1),1.12,max(1.0,zoom-0.0015))':d=1:s=1280x720:fps=30")
    if plan.get("title"):
        title = _escape_drawtext(str(plan["title"])[:70])
        chain.append(f"drawtext=text='{title}':fontcolor=white:fontsize=52:borderw=3:bordercolor=black:x=(w-text_w)/2:y=h*0.12:enable='between(t,0,3)'")
    if "fade_out" in effects:
        chain.append(f"fade=t=out:st={max(0.0, duration-0.8):.3f}:d=0.8")
    filters.append(f"[{base}]" + (",".join(chain) if chain else "null") + "[vout]")

    if audio:
        filters.append(
            f"[1:a]atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=out:st={max(0.0, duration-0.5):.3f}:d=0.5[aout]"
        )
        maps = ["-map", "[vout]", "-map", "[aout]"]
    else:
        maps = ["-map", "[vout]", "-map", "0:a?"]

    command = [
        "ffmpeg", "-y", "-v", "error", *inputs,
        "-filter_complex", ";".join(filters), *maps,
        "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "ultrafast",
        "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(output)
    ]
    run(command, timeout=600)
    if not output.exists() or output.stat().st_size == 0:
        raise MediaError("FFmpeg finished without producing an output file.")
