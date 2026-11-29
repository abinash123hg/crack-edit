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
        chain.extend(["drawbox=x=iw*0.18:y=ih*0.38:w=iw*0.64:h=90:color=0x0A0A0A@0.92:t=fill", "drawbox=x=iw*0.18:y=ih*0.38:w=iw*0.64:h=90:color=0xC8FF55@0.7:t=3", _draw(headline.upper()[:18], 36, "0xC8FF55", y="h*0.42")])
    if "lower_third" in effects:
        chain.extend(["drawbox=x=0:y=ih*0.82:w=iw:h=ih*0.18:color=black@0.72:t=fill", _draw(headline[:32], 28, "white", y="h*0.88")])
    if "badge" in effects:
        chain.extend(["drawbox=x=iw*0.72:y=ih*0.08:w=iw*0.22:h=48:color=0xC8FF55@0.95:t=fill", _draw("NEW", 22, "black", x="w*0.76", y="h*0.11")])
    if "countdown" in effects:
        chain.append(_draw("3", 120, "white", y="h*0.38"))
    if "chapter" in effects:
        chain.extend([_draw("CHAPTER 01", 20, "0xB8EFFF", x="w*0.08", y="h*0.12"), _draw(headline.upper()[:24], 42, "white", x="w*0.08", y="h*0.18")])
    if "progress" in effects:
        chain.extend(["drawbox=x=iw*0.1:y=ih*0.92:w=iw*0.8:h=8:color=white@0.25:t=fill", "drawbox=x=iw*0.1:y=ih*0.92:w=iw*0.45:h=8:color=0xC8FF55@0.95:t=fill"])


def render_video(
    video: Path,
    audio: Path | None,
    output: Path,
    plan: dict[str, Any],
    performance_mode: str | None = None,
) -> dict[str, Any]:
    require_binary("ffmpeg")
    profile = detect_profile(performance_mode)
    width = int(profile["width"])
    height = int(profile["height"])
    fps = int(profile["fps"])
    crf = int(profile.get("crf", 23))
    preset = str(profile.get("preset", "veryfast"))

    segments = plan.get("segments") or []
    if not segments:
        raise MediaError("Plan has no segments to render.")

    studio = plan.get("studio") or {}
    effects: set[str] = set()
    for seg in segments:
        for e in (seg.get("effects") or []):
            effects.add(str(e).lower())
    for e in (plan.get("effects") or []):
        effects.add(str(e).lower())

    title = plan.get("title") or studio.get("title") or None
    duration = float(plan.get("duration") or sum(float(s.get("duration") or 0) for s in segments) or 8.0)

    # Build per-segment filter then xfade chain
    filter_parts: list[str] = []
    labels: list[str] = []

    for i, seg in enumerate(segments):
        start = float(seg.get("start") or 0)
        dur = float(seg.get("duration") or 1.5)
        seg_effects = set(str(e).lower() for e in (seg.get("effects") or []))
        chain: list[str] = []

        chain.append(
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}"
        )

        speed_kf = seg.get("speed_keyframes") or seg.get("speed_ramp")
        if speed_kf and generate_bezier_speed_ramp_filter:
            try:
                ramp = generate_bezier_speed_ramp_filter(speed_kf, dur)
                if ramp:
                    chain.append(ramp)
            except Exception:
                pass

        motion = _pick_motion(seg_effects | effects, profile)
        has_prompt_motion = motion is not None
        if motion:
            chain.append(motion)

        # Studio camera rig (only if no prompt motion already)
        if not has_prompt_motion and studio and build_ae_camera_rig_filter:
            cam_mode = str(studio.get("camera_mode") or "").strip().lower()
            if cam_mode and cam_mode not in ("none", "off", "disabled", ""):
                try:
                    filt = build_ae_camera_rig_filter(
                        [1.0, 2.0, 3.0], zoom_mode=cam_mode or "pulse_in_out"
                    )
                    if filt:
                        chain.append(filt)
                except Exception:
                    pass

        _creator_overlays(chain, seg_effects | effects, dur, title)

        # Studio watermark
        brand = str(studio.get("watermark_brand") or "").strip()[:40]
        if brand:
            style = str(studio.get("watermark_style") or "subtle").lower()
            if style in ("bold", "chroma_red_green"):
                chain.append(_draw(brand.upper(), 26, "white@0.92", x="w*0.06", y="h*0.92"))
            elif style == "neon":
                chain.append(
                    _draw(
                        brand.upper(),
                        24,
                        "0xC8FF55@0.95",
                        x="w*0.06",
                        y="h*0.92",
                        extra=":shadowcolor=0xC8FF55@0.4:shadowx=0:shadowy=0",
                    )
                )
            else:
                chain.append(_draw(brand, 18, "white@0.55", x="w*0.06", y="h*0.93"))

        label = f"v{i}"
        filter_parts.append(
            f"[0:v]trim=start={start}:duration={dur},setpts=PTS-STARTPTS,"
            + ",".join(chain)
            + f"[{label}]"
        )
        labels.append(label)

    # XFADE map (planner validates these names)
    XFADE_MAP = {
        "fade": "fade",
        "dissolve": "dissolve",
        "wipeleft": "wipeleft",
        "wiperight": "wiperight",
        "wipeup": "wipeup",
        "wipedown": "wipedown",
        "slideleft": "slideleft",
        "slideright": "slideright",
        "slideup": "slideup",
        "slidedown": "slidedown",
        "circlecrop": "circlecrop",
        "rectcrop": "rectcrop",
        "distance": "distance",
        "fadeblack": "fadeblack",
        "fadewhite": "fadewhite",
        "radial": "radial",
        "smoothleft": "smoothleft",
        "smoothright": "smoothright",
        "smoothup": "smoothup",
        "smoothdown": "smoothdown",
        "circleopen": "circleopen",
        "circleclose": "circleclose",
        "vertopen": "vertopen",
        "vertclose": "vertclose",
        "horzopen": "horzopen",
        "horzclose": "horzclose",
        "pixelize": "pixelize",
        "diagtl": "diagtl",
        "diagtr": "diagtr",
        "diagbl": "diagbl",
        "diagbr": "diagbr",
        "hlslice": "hlslice",
        "hrslice": "hrslice",
        "vuslice": "vuslice",
        "vdslice": "vdslice",
        "hblur": "hblur",
        "fadegrays": "fadegrays",
        "wipetl": "wipetl",
        "wipetr": "wipetr",
        "wipebl": "wipebl",
        "wipebr": "wipebr",
        "squeezeh": "squeezeh",
        "squeezev": "squeezev",
        "zoomin": "zoomin",
        "fadefast": "fadefast",
        "fadeslow": "fadeslow",
        "hlwind": "hlwind",
        "hrwind": "hrwind",
        "vuwind": "vuwind",
        "vdwind": "vdwind",
        "coverleft": "coverleft",
        "coverright": "coverright",
        "coverup": "coverup",
        "coverdown": "coverdown",
        "revealleft": "revealleft",
        "revealright": "revealright",
        "revealup": "revealup",
        "revealdown": "revealdown",
        "iris": "circleopen",
        "tv_close": "vertclose",
        "glitch": "pixelize",
        "wipe": "wipeleft",
        "cut": None,
    }

    if len(labels) == 1:
        filter_complex = filter_parts[0].replace(f"[{labels[0]}]", "[vout]")
    else:
        prev = labels[0]
        offset = float(segments[0].get("duration") or 1.5) - 0.35
        xfades = []
        for i in range(1, len(labels)):
            tr_name = (
                segments[i].get("transition")
                or segments[i - 1].get("transition")
                or plan.get("transition")
                or "fade"
            ).lower()
            xfade_type = XFADE_MAP.get(tr_name, "fade")
            if xfade_type is None:
                xfade_type = "fade"
                duration_xf = 0.01
            else:
                duration_xf = 0.35
            out_label = f"vx{i}" if i < len(labels) - 1 else "vout"
            xfades.append(
                f"[{prev}][{labels[i]}]xfade=transition={xfade_type}:duration={duration_xf}:offset={max(0.05, offset)}[{out_label}]"
            )
            prev = out_label
            offset += float(segments[i].get("duration") or 1.5) - duration_xf
        filter_complex = ";".join(filter_parts + xfades)

    audio_args: list[str] = []
    if audio and Path(audio).exists():
        audio_filter = "loudnorm=I=-14:TP=-1.5:LRA=11"
        audio_args = [
            "-i",
            str(audio),
            "-filter:a",
            audio_filter,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
        ]
    else:
        audio_args = ["-an"]

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
    ] + audio_args + [
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output),
    ]

    run(cmd)
    info = probe(output)
    return {
        "path": str(output),
        "duration": float(info.get("duration") or duration),
        "width": width,
        "height": height,
        "fps": fps,
        "profile": profile.get("mode"),
    }


def build_master_viral_filtergraph(
    beat_times: Sequence[float],
    watermark_text: str = "EMERALD PULSE",
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
) -> str:
    """Standalone viral filtergraph used by unit tests and optional master path."""
    safe_wm = watermark_text.replace(":", "\\:").replace("'", "\\'")
    chain = [
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[vbase]",
        "[vbase]rgbashift=rh=2:bh=-2[vshift]",
        f"[vshift]drawtext=text='{safe_wm}':fontcolor=white@0.7:fontsize=28:"
        f"borderw=2:bordercolor=black@0.6:x=w*0.06:y=h*0.92[v_wm]",
        "[v_wm]vignette=PI/5,scale=1080:1920:flags=lanczos,fps=60[outv]",
    ]
    return ";".join(chain)
