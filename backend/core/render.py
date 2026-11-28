from __future__ import annotations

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
        start, end = max(0.0, float(segment["start"])), min(duration, float(segment["end"]))
        if end > start:
            valid.append((start, end))
    if not valid:
        raise MediaError("The edit plan contains no valid video segments.")

    inputs = ["-i", str(video)]
    if audio:
        inputs += ["-i", str(audio)]
    filters: list[str] = []
    labels = "".join(f"[src{i}]" for i in range(len(valid)))
    filters.append("[0:v]null[src0]" if len(valid) == 1 else f"[0:v]split={len(valid)}{labels}")

    parts = []
    for i, (start, end) in enumerate(valid):
        filters.append(
            f"[src{i}]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS,"
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            f"pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1[v{i}]"
        )
        parts.append(f"[v{i}]")
    filters.append(f"{''.join(parts)}concat=n={len(parts)}:v=1:a=0[vbase]" if len(parts) > 1 else "[v0]null[vbase]")

    effects = set(plan.get("effects", []))
    base = "vbase"
    if "green_screen_key" in effects or "blue_screen_key" in effects:
        color = "0x00FF00" if "green_screen_key" in effects else "0x0000FF"
        filters.extend([
            f"[vbase]format=rgba,chromakey={color}:0.18:0.08[keyfg]",
            f"color=c=black:s=1280x720:d={duration:.3f}[keybg]",
            "[keybg][keyfg]overlay=shortest=1:format=auto[vkey]"
        ])
        base = "vkey"

    chain: list[str] = []
    if "contrast" in effects: chain.append("eq=contrast=1.12:saturation=1.18")
    elif plan.get("profile") == "energetic": chain.append("eq=contrast=1.06:saturation=1.10")
    if "monochrome" in effects: chain.append("hue=s=0")
    if "sepia" in effects: chain.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131")
    if "warm_tone" in effects: chain.append("colorbalance=rs=0.08:gs=0.02")
    if "cool_tone" in effects: chain.append("colorbalance=bs=0.08:gs=0.02")
    if "soft_blur" in effects: chain.append("gblur=sigma=1.5")
    if "film_grain" in effects: chain.append("noise=alls=8:allf=t")
    if "mirror" in effects: chain.append("hflip")
    if "flip_vertical" in effects: chain.append("vflip")
    if "sharpen" in effects: chain.append("unsharp=5:5:0.65:3:3:0.25")
    if "vignette" in effects: chain.append("vignette=PI/5")
    if "subtle_punch_zoom" in effects: chain.append("zoompan=z='min(zoom+0.0015,1.12)':d=1:s=1280x720:fps=30")
    if "zoom_out" in effects: chain.append("zoompan=z='if(eq(on,1),1.12,max(1.0,zoom-0.0015))':d=1:s=1280x720:fps=30")
    if "letterbox" in effects:
        chain.extend(["drawbox=x=0:y=0:w=iw:h=ih*0.09:color=black:t=fill",
                      "drawbox=x=0:y=ih*0.91:w=iw:h=ih*0.09:color=black:t=fill"])
    if plan.get("title"):
        title = _escape_drawtext(str(plan["title"])[:70])
        chain.append(f"drawtext=text='{title}':fontcolor=white:fontsize=52:borderw=3:bordercolor=black:x=(w-text_w)/2:y=h*0.12:enable='between(t,0,3)'")
    if "fade_in" in effects: chain.append("fade=t=in:st=0:d=0.5")
    if "fade_out" in effects: chain.append(f"fade=t=out:st={max(0.0,duration-0.8):.3f}:d=0.8")
    filters.append(f"[{base}]" + (",".join(chain) if chain else "null") + "[vout]")

    if audio:
        filters.append(f"[1:a]atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0,duration-0.5):.3f}:d=0.5[aout]")
        maps = ["-map", "[vout]", "-map", "[aout]"]
    else:
        maps = ["-map", "[vout]", "-map", "0:a?"]

    command = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), *maps,
               "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "ultrafast",
               "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
               "-movflags", "+faststart", str(output)]
    run(command, timeout=600)
    if not output.exists() or output.stat().st_size == 0:
        raise MediaError("FFmpeg finished without producing an output file.")
