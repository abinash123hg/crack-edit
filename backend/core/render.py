from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, probe, require_binary, run
from ..hardware_profile import detect_profile

# Optional imports for the new viral helpers (never break existing path)
try:
    from .speed_ramp import generate_bezier_speed_ramp_filter
except ImportError:
    generate_bezier_speed_ramp_filter = None  # type: ignore

try:
    from .camera_fx import build_ae_camera_rig_filter
except ImportError:
    build_ae_camera_rig_filter = None  # type: ignore


def _escape_drawtext(value: str) -> str:
    safe = value.replace("\\r", " ").replace("\\n", " ")
    return (
        safe.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace(",", "\\,")
        .replace(";", "\\;")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def _draw(text: str, size: int = 34, color: str = "white", x: str = "(w-text_w)/2", y: str = "h*0.12", extra: str = "") -> str:
    safe = _escape_drawtext(text[:70])
    return f"drawtext=text='{safe}':fontcolor={color}:fontsize={size}:borderw=2:bordercolor=black@0.65:x={x}:y={y}{extra}"


def _pick_motion(effects: set[str], profile: dict[str, Any]) -> str | None:
    w, h, fps = profile["width"], profile["height"], profile["fps"]
    if "camera_punch" in effects:
        return f"zoompan=z='min(zoom+0.0035,1.28)':d=1:s={w}x{h}:fps={fps}"
    if "rabbit_hole" in effects:
        return f"zoompan=z='min(zoom+0.0022,1.22)':d=1:s={w}x{h}:fps={fps}"
    if "whip_pan" in effects:
        return f"zoompan=z='min(zoom+0.0028,1.18)':x='iw/2-(iw/zoom/2)+sin(on/8)*40':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={fps}"
    if "lean_in" in effects:
        return f"zoompan=z='min(zoom+0.0012,1.10)':d=1:s={w}x{h}:fps={fps}"
    if "slow_push" in effects:
        return f"zoompan=z='min(zoom+0.0007,1.08)':d=1:s={w}x{h}:fps={fps}"
    if "subtle_punch_zoom" in effects:
        return f"zoompan=z='min(zoom+0.0015,1.12)':d=1:s={w}x{h}:fps={fps}"
    if "zoom_out" in effects:
        return f"zoompan=z='if(eq(on,1),1.12,max(1.0,zoom-0.0015))':d=1:s={w}x{h}:fps={fps}"
    return None


def _creator_overlays(chain: list[str], effects: set[str], duration: float, title: str | None) -> None:
    headline = title or "MAKE IT COUNT"
    if "dot_reveal" in effects:
        chain.append("drawgrid=w=42:h=42:t=1:c=white@0.16")
    if "locked_on" in effects:
        chain.extend(["drawbox=x=iw/2-2:y=ih/2-48:w=4:h=96:color=0x75F3FF@0.9:t=fill", "drawbox=x=iw/2-48:y=ih/2-2:w=96:h=4:color=0x75F3FF@0.9:t=fill", _draw("TARGET LOCKED", 22, "0x75F3FF", y="h*0.68")])
    if "huge_strike" in effects or "kinetic_type" in effects:
        size = 82 if "kinetic_type" in effects else 78
        chain.append(_draw(headline.upper(), size, "white", y="h*0.40", extra=":shadowcolor=black@0.85:shadowx=4:shadowy=4"))
        if "kinetic_type" in effects:
            chain.append(_draw(headline.upper(), 48, "0xC8FF55@0.55", y="h*0.52"))
    if "lineup" in effects:
        chain.extend([_draw("01  /  CREATE", 27, "white", x="w*0.12", y="h*0.24"), _draw("02  /  BUILD", 27, "white", x="w*0.12", y="h*0.34"), _draw("03  /  REPEAT", 27, "0xC8FF55", x="w*0.12", y="h*0.44")])
    if "glass_widgets" in effects:
        chain.extend(["drawbox=x=iw*0.06:y=ih*0.08:w=iw*0.38:h=82:color=0xB8EFFF@0.18:t=fill", "drawbox=x=iw*0.06:y=ih*0.08:w=iw*0.38:h=82:color=white@0.48:t=2", _draw("LIVE  /  CREATOR MODE", 20, "white", x="w*0.09", y="h*0.12")])
    if "pause_point" in effects:
        chain.extend(["drawbox=x=iw*0.34:y=ih*0.43:w=iw*0.32:h=76:color=black@0.58:t=fill", _draw("PAUSE  /  NOTICE THIS", 24, "white", y="h*0.47")])
    if "apple_toggles" in effects:
        chain.extend(["drawbox=x=iw*0.72:y=ih*0.12:w=100:h=42:color=white@0.92:t=fill", "drawbox=x=iw*0.72+58:y=ih*0.12+5:w=32:h=32:color=0x35C96B:t=fill", _draw("ON", 19, "0x35C96B", x="w*0.74", y="h*0.15")])
    if "messages" in effects:
        chain.extend(["drawbox=x=iw*0.07:y=ih*0.66:w=iw*0.56:h=54:color=0x28333D@0.92:t=fill", _draw("New idea? Let's make it happen.", 21, "white", x="w*0.10", y="h*0.69"), "drawbox=x=iw*0.32:y=ih*0.76:w=iw*0.60:h=54:color=0x176B58@0.94:t=fill", _draw("On it. Watch this.", 21, "white", x="w*0.36", y="h*0.79")])
    if "swipe" in effects:
        chain.extend(["drawbox=x=iw*0.16:y=ih*0.51:w=iw*0.68:h=5:color=0xC8FF55@0.9:t=fill", _draw("SWIPE  >>>", 24, "0xC8FF55", y="h*0.54")])
    if "shortcut_rain" in effects:
        chain.extend([_draw("CTRL + K     CMD + SHIFT + P", 24, "0xB8EFFF", x="w*0.08", y="h*0.18"), _draw("ALT + TAB      CTRL + ENTER", 24, "white", x="w*0.12", y="h*0.27"), _draw("SHORTCUTS  /  WORK SMARTER", 18, "0xC8FF55", x="w*0.08", y="h*0.36")])
    if "check_pills" in effects:
        chain.extend(["drawbox=x=iw*0.27:y=ih*0.78:w=iw*0.46:h=48:color=0x1C8B61@0.94:t=fill", _draw("DONE  /  APPROVED", 22, "white", y="h*0.80")])
    if "led_sign" in effects:
        chain.append(_draw(headline.upper(), 52, "0x67F5FF", y="h*0.16"))
    if "reel_frame" in effects:
        chain.extend(["drawbox=x=12:y=12:w=iw-24:h=ih-24:color=white@0.9:t=3", "drawbox=x=26:y=26:w=iw-52:h=ih-52:color=white@0.35:t=1"])
    if "backdrop_word" in effects:
        chain.append(_draw(headline.upper(), 68, "0xC8FF55@0.30", y="h*0.40"))
    if "spotlight" in effects or "depth_reveal" in effects:
        if "vignette" not in effects:
            chain.append("vignette=PI/6")
        chain.append("eq=brightness=0.03:contrast=1.05")
    if "wave_trim" in effects:
        chain.append("drawbox=x=0:y=ih-8:w=iw*0.72:h=5:color=0x68DCE5@0.9:t=fill")
    if "organic_motion" in effects:
        chain.append("noise=alls=4:allf=t+u")
    if "tactile" in effects:
        chain.extend(["noise=alls=10:allf=t", "eq=contrast=1.08:saturation=1.05"])
    if "soft_glow" in effects:
        chain.extend(["gblur=sigma=0.8", "eq=brightness=0.02"])
    if "lens_blur" in effects:
        chain.append("gblur=sigma=1.1")
    if "impact_flash" in effects:
        chain.append("fade=t=in:st=0:d=0.12:color=white")


def render_video(video: Path, audio: Path | None, output: Path, plan: dict[str, Any], performance_mode: str | None = None) -> dict[str, Any]:
    require_binary("ffmpeg")
    profile = detect_profile(performance_mode)
    duration = min(float(plan["duration"]), 60.0)
    segments = (plan.get("segments") or [{"start": 0.0, "end": duration}])[:19]
    valid = []
    for segment in segments:
        start = max(0.0, float(segment["start"]))
        end = min(duration, float(segment["end"]))
        if end > start:
            valid.append((start, end))
    if not valid:
        raise MediaError("The edit plan contains no valid video segments.")

    w, h, fps = profile["width"], profile["height"], profile["fps"]
    inputs = ["-i", str(video)]
    if audio:
        inputs += ["-i", str(audio)]
    filters: list[str] = []
    labels = "".join(f"[src{i}]" for i in range(len(valid)))
    filters.append("[0:v]null[src0]" if len(valid) == 1 else f"[0:v]split={len(valid)}{labels}")
    parts = []
    for i, (start, end) in enumerate(valid):
        filters.append(f"[src{i}]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS,scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1,settb=AVTB[v{i}]")
        parts.append(f"[v{i}]")
    if len(parts) > 1 and plan.get("transition", "cut") in ("fade", "dissolve", "wipe", "slide"):
        transition_name = {"fade": "fade", "dissolve": "dissolve", "wipe": "wipeleft", "slide": "slideleft"}[plan["transition"]]
        transition_duration = min(0.25, max(0.06, min(e - s for s, e in valid) * 0.35))
        current, accumulated = "v0", valid[0][1] - valid[0][0]
        for index in range(1, len(valid)):
            next_label = f"xf{index}"
            offset = max(0.0, accumulated - transition_duration)
            filters.append(f"[{current}][v{index}]xfade=transition={transition_name}:duration={transition_duration:.3f}:offset={offset:.3f}[{next_label}]")
            accumulated += (valid[index][1] - valid[index][0]) - transition_duration
            current = next_label
        filters.append(f"[{current}]null[vbase]")
    else:
        filters.append(f"{''.join(parts)}concat=n={len(parts)}:v=1:a=0[vbase]" if len(parts) > 1 else "[v0]null[vbase]")

    effects = set(plan.get("effects", []))
    base = "vbase"
    if "green_screen_key" in effects or "blue_screen_key" in effects:
        color = "0x00FF00" if "green_screen_key" in effects else "0x0000FF"
        filters.extend([f"[vbase]format=rgba,chromakey={color}:0.18:0.08[keyfg]", f"color=c=black:s={w}x{h}:d={duration:.3f}[keybg]", "[keybg][keyfg]overlay=shortest=1:format=auto[vkey]"])
        base = "vkey"

    chain: list[str] = []
    if "contrast" in effects:
        chain.append("eq=contrast=1.12:saturation=1.18")
    elif plan.get("profile") == "energetic":
        chain.append("eq=contrast=1.06:saturation=1.10")
    if "monochrome" in effects: chain.append("hue=s=0")
    if "sepia" in effects: chain.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131")
    if "warm_tone" in effects: chain.append("colorbalance=rs=0.08:gs=0.02")
    if "cool_tone" in effects: chain.append("colorbalance=bs=0.08:gs=0.02")
    if "soft_blur" in effects and "lens_blur" not in effects: chain.append("gblur=sigma=1.5")
    if "film_grain" in effects and "tactile" not in effects: chain.append("noise=alls=8:allf=t")
    if "mirror" in effects: chain.append("hflip")
    if "flip_vertical" in effects: chain.append("vflip")
    if "sharpen" in effects: chain.append("unsharp=5:5:0.65:3:3:0.25")
    if "vignette" in effects: chain.append("vignette=PI/5")
    motion = _pick_motion(effects, profile)
    if motion: chain.append(motion)
    if "letterbox" in effects:
        chain.extend(["drawbox=x=0:y=0:w=iw:h=ih*0.09:color=black:t=fill", "drawbox=x=0:y=ih*0.91:w=iw:h=ih*0.09:color=black:t=fill"])
    if plan.get("title") and "huge_strike" not in effects and "kinetic_type" not in effects:
        title = _escape_drawtext(str(plan["title"])[:70])
        chain.append(f"drawtext=text='{title}':fontcolor=white:fontsize=52:borderw=3:bordercolor=black:x=(w-text_w)/2:y=h*0.12:enable='between(t,0,3)'")
    _creator_overlays(chain, effects, duration, plan.get("title"))
    if "fade_in" in effects and "impact_flash" not in effects: chain.append("fade=t=in:st=0:d=0.5")
    if "fade_out" in effects: chain.append(f"fade=t=out:st={max(0.0, duration - 0.8):.3f}:d=0.8")
    filters.append(f"[{base}]" + (",".join(chain) if chain else "null") + "[vout]")

    if audio:
        filters.append(f"[1:a]atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, duration - 0.5):.3f}:d=0.5[aout]")
    else:
        has_source_audio = any(s.get("codec_type") == "audio" for s in probe(video)["streams"])
        if has_source_audio:
            filters.append(f"[0:a]atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0.0, duration - 0.5):.3f}:d=0.5[aout]")
        else:
            filters.append(f"anullsrc=r=44100:cl=stereo:d={duration:.3f}[aout]")
    maps = ["-map", "[vout]", "-map", "[aout]"]
    command = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), *maps, "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", profile["preset"], "-crf", str(profile["crf"]), "-threads", str(profile["threads"]), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", profile["audio_bitrate"], "-movflags", "+faststart", str(output)]
    run(command, timeout=900)
    if not output.exists() or output.stat().st_size == 0:
        raise MediaError("FFmpeg finished without producing an output file.")
    return profile


# ---------------------------------------------------------------------------
# NEW: Master Viral Filtergraph (additive helper – does not replace render_video)
# ---------------------------------------------------------------------------

def build_master_viral_filtergraph(
    beat_times: Sequence[float] | None = None,
    watermark_text: str = "EMERALD PULSE",
    zoom_mode: str = "pulse_in_out",
    font_path: str = "/Windows/Fonts/arialbd.ttf",
) -> str:
    """
    Unified FFmpeg filtergraph that chains:
    - Bezier speed ramp + optical flow
    - AE Null Camera Rig (zoom + bass shake)
    - Beat-synced RGB split + Contrast Adaptive Sharpening
    - Luxury Red & Green Studio Watermark
    - Subtle vignette + Instagram 1080x1920 lock

    Use this when you want the full "viral reel" look in one pass.
    """
    beat_times = list(beat_times or [])
    safe_wm = watermark_text.replace(":", "\\:").replace("'", "\\'")

    ramp_f = "null"
    if generate_bezier_speed_ramp_filter is not None:
        ramp_f = generate_bezier_speed_ramp_filter(beat_times)

    cam_f = "null"
    if build_ae_camera_rig_filter is not None:
        cam_f = build_ae_camera_rig_filter(beat_times, zoom_mode=zoom_mode)

    beat_rgb_cond = (
        "+".join(f"between(t,{b:.3f},{b + 0.12:.3f})" for b in beat_times)
        if beat_times else "0"
    )

    chain = [
        # 1. Bezier Speed Ramp + Optical Flow
        f"[0:v]{ramp_f}[v_ramp]",
        # 2. AE Null Camera Zoom & Bass Shake
        f"[v_ramp]{cam_f}[v_cam]",
        # 3. Beat-Synced RGB Split + Contrast Adaptive Sharpening
        f"[v_cam]rgbashift=rh=-5:gh=5:enable='{beat_rgb_cond}',cas=0.55[v_fx]",
        # 4. Luxury Red & Green Studio Watermark (Bottom Right)
        f"[v_fx]drawtext=fontfile='{font_path}':text='{safe_wm}':fontcolor=0xFF143C@0.8:fontsize=h*0.026:x=w-tw-(w*0.05)-3:y=h-th-(h*0.05)[v_wmr]",
        f"[v_wmr]drawtext=fontfile='{font_path}':text='{safe_wm}':fontcolor=0x00FF85@0.8:fontsize=h*0.026:x=w-tw-(w*0.05)+3:y=h-th-(h*0.05)[v_wmg]",
        f"[v_wmg]drawtext=fontfile='{font_path}':text='{safe_wm}':fontcolor=white@0.92:fontsize=h*0.026:x=w-tw-(w*0.05):y=h-th-(h*0.05)[v_wm]",
        # 5. Subtle Vignette & Instagram 1080x1920 Lock
        "[v_wm]vignette=PI/5,scale=1080:1920:flags=lanczos,fps=60[outv]",
    ]
    return ";".join(chain)
