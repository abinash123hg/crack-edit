from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from . import composite, depth_fx, particles, text_fx, time_ops, trap_edit, transitions, vfx, watermark_pro
from .media import MediaError, probe, require_binary, run
from ..hardware_profile import detect_profile

# ---------------------------------------------------------------------------
# Hardware encoding with a guaranteed CPU fallback
# ---------------------------------------------------------------------------

_HW_ENCODERS: list[tuple[str, list[str]]] = [
    ("h264_nvenc", ["-preset", "p4", "-rc", "vbr", "-cq", "20", "-spatial-aq", "1"]),
    ("h264_qsv", ["-preset", "veryfast", "-global_quality", "22"]),
    ("h264_amf", ["-quality", "balanced", "-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]),
    ("h264_videotoolbox", ["-q:v", "65"]),
]


@lru_cache(maxsize=1)
def _available_encoders() -> frozenset[str]:
    """Parse `ffmpeg -encoders` once per process."""
    ffmpeg = require_binary("ffmpeg")
    try:
        proc = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=15,
        )
    except (subprocess.TimeoutExpired, OSError):
        return frozenset({"libx264"})
    text = (proc.stdout or "") + (proc.stderr or "")
    return frozenset(
        name for name, _ in _HW_ENCODERS if name in text
    ) | frozenset({"libx264"})


def detect_hardware_encoder(prefer: str = "auto") -> dict[str, Any]:
    """Return the best available H.264 encoder, falling back to libx264."""
    available = _available_encoders()
    order = [name for name, _ in _HW_ENCODERS] if prefer in ("", "auto") else [prefer]
    for name, args in _HW_ENCODERS:
        if name in order and name in available:
            return {
                "encoder": name,
                "args": list(args),
                "hardware": True,
                "available": sorted(available),
            }
    return {
        "encoder": "libx264",
        "args": [],
        "hardware": False,
        "available": sorted(available),
    }


def _color_tag_args() -> list[str]:
    """Tag every export as Rec.709 SDR so players do not guess.

    FFmpeg writes untagged H.264 by default, which is why phone uploads of a
    correctly graded reel can shift contrast and saturation.  Tagging the
    encode is free and makes the grade survive the platform transcode.
    """
    return [
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-color_range", "tv",
    ]


_QUALITY_PRESETS: dict[str, dict[str, Any]] = {
    "1080p60": {"width": 1080, "height": 1920, "fps": 60, "preset": "fast", "crf": 19},
    "1080p30": {"width": 1080, "height": 1920, "fps": 30, "preset": "fast", "crf": 19},
    "720p": {"width": 720, "height": 1280, "fps": 30, "preset": "fast", "crf": 20, "bitrate": "3500k"},
    "480p": {"width": 480, "height": 854, "fps": 24, "preset": "ultrafast", "crf": 27},
    "proxy": {"width": 540, "height": 960, "fps": 24, "preset": "ultrafast", "crf": 30},
}


def resolve_quality(quality: str | None, proxy: bool = False) -> dict[str, Any] | None:
    """Resolve a named quality preset (1080p60, 720p, 480p, proxy)."""
    if proxy:
        return dict(_QUALITY_PRESETS["proxy"])
    if not quality:
        return None
    return dict(_QUALITY_PRESETS.get(str(quality).lower(), {})) or None


def make_proxy(
    input_video: str | Path,
    output_video: str | Path,
    *,
    width: int = 540,
    height: int = 960,
    fps: int = 24,
    crf: int = 30,
) -> dict[str, Any]:
    """Render a fast, small preview proxy (always libx264, ultrafast)."""
    require_binary("ffmpeg")
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    if not input_video.exists():
        raise MediaError(f"Input video does not exist: {input_video}")
    command = [
        "ffmpeg", "-y", "-v", "error", "-i", str(input_video),
        "-vf", (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}"
        ),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
        "-movflags", "+faststart", str(output_video),
    ]
    run(command, timeout=900)
    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("Proxy render did not produce output.")
    return {
        "path": str(output_video),
        "proxy": True,
        "width": width,
        "height": height,
        "fps": fps,
        "encoder": "libx264",
    }

# Optional imports for the new viral helpers (never break existing path)
try:
    from .speed_ramp import apply_speed_ramp
except ImportError:
    apply_speed_ramp = None  # type: ignore

try:
    from .camera_fx import (
        apply_camera_fx,
        build_ae_camera_rig_filter,
        build_bass_camera_fx_filter,
        build_dolly_zoom_filter,
        build_mirrored_whip_pan_filter,
        validate_camera_filter,
    )
except ImportError:
    apply_camera_fx = None  # type: ignore
    build_ae_camera_rig_filter = None  # type: ignore
    build_bass_camera_fx_filter = None  # type: ignore
    build_dolly_zoom_filter = None  # type: ignore
    build_mirrored_whip_pan_filter = None  # type: ignore
    validate_camera_filter = None  # type: ignore

try:
    from .grade import build_cc_grade_filter, build_grade_filter
except ImportError:
    build_grade_filter = None  # type: ignore
    build_cc_grade_filter = None  # type: ignore

try:
    from .text_templates import build_text_filtergraph, check_text_layout
except ImportError:
    build_text_filtergraph = None  # type: ignore
    check_text_layout = None  # type: ignore


def _probe_fps(path: Path | str, fallback: int) -> int:
    """Source frame rate from the first video stream (``fallback`` on error)."""
    try:
        info = probe(Path(path))
    except Exception:
        return max(12, int(fallback))
    video = next(
        (s for s in (info.get("streams") or []) if s.get("codec_type") == "video"), {}
    )
    numerator, _, denominator = str(video.get("avg_frame_rate") or "").partition("/")
    try:
        value = float(numerator) / float(denominator or 1)
    except (TypeError, ValueError, ZeroDivisionError):
        return max(12, int(fallback))
    return max(12, min(120, int(round(value)) or int(fallback)))


def _seg_duration(seg: dict[str, Any]) -> float:
    """Segment length from duration, or end-start when the validator stripped it."""
    try:
        value = float(seg.get("duration") or 0)
    except (TypeError, ValueError):
        value = 0.0
    if value <= 0:
        try:
            value = float(seg.get("end") or 0) - float(seg.get("start") or 0)
        except (TypeError, ValueError):
            value = 0.0
    return value if value > 0 else 1.5


def _ramp_keyframes(value: Any) -> list[dict[str, float]]:
    """Normalise a speed-ramp plan/segment value into sorted keyframes."""
    if not value:
        return []
    if isinstance(value, dict):
        if value.get("enabled") is False:
            return []
        value = value.get("keyframes") or []
    if not isinstance(value, (list, tuple)):
        return []
    cleaned: list[dict[str, float]] = []
    for keyframe in value:
        if not isinstance(keyframe, dict):
            continue
        try:
            point = float(keyframe["time"])
            speed = float(keyframe["speed"])
        except (KeyError, TypeError, ValueError):
            continue
        cleaned.append({
            "time": max(0.0, min(1.0, point)),
            "speed": max(0.05, min(8.0, speed)),
        })
    cleaned.sort(key=lambda item: item["time"])
    deduped: list[dict[str, float]] = []
    for keyframe in cleaned:
        if not deduped or abs(deduped[-1]["time"] - keyframe["time"]) > 1e-4:
            deduped.append(keyframe)
    return deduped


def _build_speed_ramp(plan: dict[str, Any], per_segment: list[tuple[float, float, list[dict[str, float]]]], duration: float) -> dict[str, Any] | None:
    """Combine the top-level plan ramp with per-segment keyframes.

    Per-segment keyframes are expressed in 0..1 segment-local time and are
    projected onto the global timeline so a single apply_speed_ramp() pass can
    drive the whole export while keeping the audio duration intact.
    """
    keyframes = _ramp_keyframes(plan.get("speed_ramp"))
    if not keyframes and per_segment:
        for start, seg_duration, local in per_segment:
            if not local:
                continue
            for keyframe in local:
                global_time = (start + keyframe["time"] * seg_duration) / max(duration, 1e-6)
                keyframes.append({
                    "time": max(0.0, min(1.0, global_time)),
                    "speed": keyframe["speed"],
                })
        keyframes.sort(key=lambda item: item["time"])
        deduped: list[dict[str, float]] = []
        for keyframe in keyframes:
            if not deduped or abs(deduped[-1]["time"] - keyframe["time"]) > 1e-4:
                deduped.append(keyframe)
        keyframes = deduped[:24]
        if keyframes:
            if keyframes[0]["time"] > 0:
                keyframes.insert(0, {"time": 0.0, "speed": keyframes[0]["speed"]})
            if keyframes[-1]["time"] < 1:
                keyframes.append({"time": 1.0, "speed": keyframes[-1]["speed"]})
    if len(keyframes) < 2:
        return None
    return {"enabled": True, "keyframes": keyframes}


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


@lru_cache(maxsize=1)
def _drawtext_fontfile() -> str | None:
    """Locate a usable bold font so drawtext works without fontconfig."""
    candidates = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arialbd.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeuib.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/Library/Fonts/Arial Bold.ttf"),
    ]
    for candidate in candidates:
        try:
            if candidate.exists():
                return str(candidate)
        except OSError:
            continue
    return None


def _draw(text: str, size: int = 34, color: str = "white", x: str = "(w-text_w)/2", y: str = "h*0.12", extra: str = "") -> str:
    safe = _escape_drawtext(text[:70])
    font = _drawtext_fontfile()
    font_part = ""
    if font:
        escaped = font.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        font_part = f"fontfile='{escaped}':"
    return f"drawtext={font_part}text='{safe}':fontcolor={color}:fontsize={size}:borderw=2:bordercolor=black@0.65:x={x}:y={y}{extra}"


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


def _text_inner_filter(plan: dict[str, Any], height: int, duration: float) -> str:
    """Build the text layer for the finish pass (safe-zone/contrast aware)."""
    text = str(plan.get("video_text") or plan.get("title") or "").strip()
    if not text:
        return ""
    text = text[:70]
    template = str(plan.get("text_template") or "royal_gold")
    placement = str(plan.get("text_placement") or "center_3d")
    preset = str(plan.get("safe_zone_preset") or "standard")
    sync = bool(plan.get("sync_text_to_beats", True))
    beats = [
        float(value)
        for value in (plan.get("beat_times") or plan.get("beat_cuts") or [])
        if isinstance(value, (int, float))
    ]
    if build_text_filtergraph is not None:
        try:
            if check_text_layout is not None:
                layout = check_text_layout(
                    text, template, placement, height=height, preset=preset
                )
                if not layout.get("contrast_ok") or not layout.get("skin_tone_safe"):
                    # High-contrast white template avoids skin-tone collisions.
                    template = "3d_extrude_fly"
            font = _drawtext_fontfile() or "/Windows/Fonts/arialbd.ttf"
            font = font.replace("\\", "/").replace(":", "\\:")
            graph = build_text_filtergraph(
                text, template, placement, beats, sync, duration, font
            )
            inner = graph
            if inner.startswith("[0:v]"):
                inner = inner[len("[0:v]"):]
            if inner.endswith("[vtext]"):
                inner = inner[: -len("[vtext]")]
            if inner.strip():
                return inner
        except Exception:
            pass
    # Legacy drawtext fallback (kept so a text helper failure never breaks a render).
    return _draw(
        text.upper(), 58, "white", y="h*0.40",
        extra=":shadowcolor=black@0.85:shadowx=4:shadowy=4",
    )


#: Legacy ``text_template`` ids mapped onto the premium plate styles.
_TEMPLATE_STYLE_MAP = {
    "royal_gold": "gold_luxe",
    "serif_gold": "gold_luxe",
    "3d_extrude_fly": "chrome",
    "neon_saber": "neon_tube",
    "glass_card": "editorial",
    "editorial_serif": "editorial",
    "kinetic_bounce": "impact",
    "decode_typewriter": "glitch",
    "behind_mask": "minimal",
}


def _text_style_for_plan(plan: dict[str, Any]) -> str:
    """Resolve ``text_style`` (new) or map the legacy ``text_template``."""
    from .text_engine import TEXT_STYLES

    explicit = str(plan.get("text_style") or "").strip().lower()
    if explicit in TEXT_STYLES:
        return explicit
    template = str(plan.get("text_template") or "").strip().lower()
    return _TEMPLATE_STYLE_MAP.get(template, "gold_luxe")


def _build_text_stage(
    plan: dict[str, Any],
    *,
    width: int,
    height: int,
    duration: float,
    fps: int,
    workdir: Path,
    in_label: str,
    out_label: str,
    input_index: int,
    profile: dict[str, Any] | None = None,
) -> tuple[str, list[list[str]], dict[str, Any]]:
    """Build the title layer as Pillow plates, with a drawtext fallback.

    Returns ``(graph, extra_inputs, info)``. ``graph`` is a complete labelled
    graph fragment that reads ``in_label`` and the plate sequence and writes
    ``out_label``. When the plate engine is unavailable (no Pillow, no font,
    Student profile) this falls back to the original drawtext chain and says so
    in ``info["engine"]``.
    """
    text = str(plan.get("video_text") or plan.get("title") or "").strip()[:90]
    if not text:
        return "", [], {"engine": "none"}

    from .text_engine import plan_text_engine, render_text_frames

    decision = plan_text_engine(profile, str(plan.get("text_engine") or "auto"))
    info: dict[str, Any] = dict(decision)

    if decision["engine"] == "pillow":
        try:
            plate = render_text_frames(
                text=text,
                style=_text_style_for_plan(plan),
                width=width,
                height=height,
                fps=fps,
                duration=float(duration),
                workdir=workdir,
                font_size=plan.get("text_font_size"),
                beats=[
                    float(value)
                    for value in (plan.get("beat_times") or plan.get("beat_cuts") or [])
                    if isinstance(value, (int, float))
                ],
                sync_to_beats=bool(plan.get("sync_text_to_beats", True)),
                animation=plan.get("text_animation"),
            )
            hold = max(0.0, float(duration) - plate["count"] / plate["fps"])
            graph = (
                f"[{in_label}]format=yuv420p[tx_base];"
                f"[{input_index}:v]format=rgba,"
                f"tpad=stop_mode=clone:stop_duration={hold:.3f}[tx_plate];"
                f"[tx_base][tx_plate]overlay=x=0:y=0:format=auto,"
                f"format=yuv420p[{out_label}]"
            )
            inputs = [[
                "-framerate", str(plate["fps"]),
                "-start_number", "0",
                "-i", str(Path(plate["frames_dir"]) / "%04d.png"),
            ]]
            info.update(plate)
            info["engine"] = "pillow"
            info["fallback_text"] = False
            return graph, inputs, info
        except Exception as exc:
            info["error"] = str(exc)[:300]

    inner = _text_inner_filter(plan, height, duration)
    if not inner:
        return "", [], info
    info["engine"] = "drawtext"
    info["fallback_text"] = True
    return f"[{in_label}]{inner}[{out_label}]", [], info


def _build_layer_stage(
    plan: dict[str, Any],
    *,
    width: int,
    height: int,
    fps: int,
    duration: float,
    workdir: Path,
    in_label: str,
    out_label: str,
    input_index: int,
) -> tuple[str, list[list[str]], dict[str, Any]]:
    """Composite ``plan["layers"]`` with blend modes and track mattes.

    Asset paths are resolved through :func:`_safe_asset`, so a layer can only
    read a file inside the job folder. A broken layer is reported instead of
    failing the export.
    """
    from .layers import build_layer_stack_stage

    try:
        return build_layer_stack_stage(
            plan,
            width=width,
            height=height,
            fps=fps,
            duration=duration,
            resolve=lambda value: _safe_asset(value, workdir),
            in_label=in_label,
            out_label=out_label,
            input_index=input_index,
        )
    except Exception as exc:
        return "", [], {
            "applied": [],
            "skipped": [{"layers": str(exc)[:200]}],
            "layers": 0,
            "error": str(exc)[:200],
        }


def _grade_filter_for_plan(plan: dict[str, Any]) -> str:
    """CC preset + Enhance Suite when the plan carries one, else the niche look."""
    cc = plan.get("cc") or {}
    preset_id = str(cc.get("preset") or "").strip()
    if preset_id and build_cc_grade_filter is not None:
        enhancers = cc.get("enhancers") or {}
        return build_cc_grade_filter(
            preset_id,
            cc.get("intensity", 1.0),
            params=cc.get("params"),
            enable_4k_clarity=enhancers.get("4k_clarity_enhance", 0.0),
            enable_halation=enhancers.get("highlight_halation", 0.0),
            enable_denoise=enhancers.get("denoise_smooth", 0.0),
            enable_deband=enhancers.get("deband_clean", 0.0),
            enable_film_grain=enhancers.get("film_grain", 0.0),
            enable_vignette=enhancers.get("cinematic_vignette", 0.0),
            secondary=cc.get("secondary"),
            lut_path=cc.get("lut_path"),
        )
    if build_grade_filter is None:
        return ""
    return build_grade_filter(
        str(plan.get("style") or plan.get("niche") or "vibrance_glow")
    )


def _build_finish_graph(
    plan: dict[str, Any],
    height: int,
    duration: float,
    *,
    width: int | None = None,
    fps: int = 30,
    workdir: Path | None = None,
    profile: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], list[list[str]]]:
    """Grade + text finish pass graph with per-step fallbacks.

    Returns ``(graph, info, extra_inputs)``; the text plate sequence is an
    extra input when the premium engine ran.
    """
    parts: list[str] = []
    extra_inputs: list[list[str]] = []
    info: dict[str, Any] = {"grade": False, "text": False, "fallback_text": False}
    grade = ""
    if plan.get("enable_grade", True):
        try:
            grade = _grade_filter_for_plan(plan)
            info["grade"] = bool(grade)
            info["cc_preset"] = (plan.get("cc") or {}).get("preset")
        except Exception:
            grade = ""
    base = "[0:v]"
    if grade:
        parts.append(f"[0:v]{grade}[vgrade]")
        base = "[vgrade]"

    text_graph, text_inputs, text_info = _build_text_stage(
        plan,
        width=int(width or 1080),
        height=height,
        duration=duration,
        fps=fps,
        workdir=Path(workdir or "."),
        in_label=base.strip("[]"),
        out_label="vtext",
        input_index=1,
        profile=profile,
    )
    info["text"] = text_info.get("engine") not in (None, "none")
    info["fallback_text"] = bool(text_info.get("fallback_text"))
    info["text_engine"] = text_info.get("engine")
    info["text_style"] = text_info.get("style")
    info["text_frames"] = text_info.get("count")
    if text_info.get("error"):
        info["text_error"] = text_info["error"]
    if text_graph:
        parts.append(text_graph)
        extra_inputs.extend(text_inputs)
        parts.append("[vtext]null[vout]")
    else:
        parts.append(f"{base}null[vout]")
    return ";".join(parts), info, extra_inputs


def _apply_finish_pass(
    output: Path,
    plan: dict[str, Any],
    *,
    height: int,
    duration: float,
    fps: int,
    preset: str,
    crf: int,
    width: int | None = None,
) -> dict[str, Any]:
    """Render the grade + text pass; never fail the whole export."""
    graph, info, extra_inputs = _build_finish_graph(
        plan, height, duration, width=width, fps=fps, workdir=output.parent
    )
    if not info.get("grade") and not info.get("text"):
        return info
    temp = output.with_name(output.stem + ".finish.mp4")
    extra_args = [part for group in extra_inputs for part in group]
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(output),
        *extra_args,
        "-filter_complex", graph,
        "-map", "[vout]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-c:a", "copy",
        *_color_tag_args(),
        "-movflags", "+faststart", str(temp),
    ]
    try:
        run(cmd, timeout=1800)
        if temp.exists() and temp.stat().st_size > 0:
            temp.replace(output)
            info["applied"] = True
        else:
            info["applied"] = False
    except Exception as exc:
        info["applied"] = False
        info["error"] = str(exc)[:300]
    finally:
        temp.unlink(missing_ok=True)
    return info


# ---------------------------------------------------------------------------
# Effect-module pass (time ops, VFX, depth, text FX, composite, particles,
# watermark).  Effects come from the validated ``plan["fx"]`` object.
# ---------------------------------------------------------------------------

_FX_BUILDERS = {
    "time_reverse": time_ops.time_reverse,
    "freeze_frame": time_ops.freeze_frame,
    "ping_pong": time_ops.ping_pong,
    "hold_keyframe": time_ops.hold_keyframe,
    "time_stretch": time_ops.time_stretch,
    "trap_edit": trap_edit.trap_edit,
    "glow": vfx.glow,
    "motion_blur": vfx.motion_blur,
    "echo_trail": vfx.echo_trail,
    "ripple": vfx.ripple,
    "turbulent_displace": vfx.turbulent_displace,
    "venetian_blinds": vfx.venetian_blinds,
    "grain": vfx.grain,
    "scanlines": vfx.scanlines,
    "chromatic_aberration": vfx.chromatic_aberration,
    "vignette": vfx.vignette,
    "drop_shadow": vfx.drop_shadow,
    "find_edges": vfx.find_edges,
    "dolly_zoom": depth_fx.dolly_zoom,
    "rack_focus": depth_fx.rack_focus,
    "depth_of_field": depth_fx.depth_of_field,
    "kinetic_text": text_fx.kinetic_text,
    "text_on_circle": text_fx.text_on_circle,
    "lower_third": text_fx.lower_third,
    "caption_sync": text_fx.caption_sync,
    "per_char_reveal": text_fx.per_char_reveal,
    "adjustment_layer": composite.adjustment_layer,
    "content_aware_fill": composite.content_aware_fill,
    "mask_feather": composite.mask_feather,
    "mask_expansion": composite.mask_expansion,
}

# Effects that need a second video stream (two clips, matte, blend).
_FX_MULTI_INPUT = {
    "whip_pan", "j_cut", "l_cut", "split_screen", "blend_mode",
    "track_matte", "parallax_25d", "warp_stabilize", "chroma_key", "luma_key",
}

_FX_PARTICLE = {"rain", "snow", "sparks", "dust_motes", "confetti"}

_FX_LOGO = {"corner_lock", "sliding_watermark", "pulsing_watermark", "logo_reveal", "logo_shine"}

_FX_VISUAL_GROUP = (
    "time_reverse", "freeze_frame", "ping_pong", "hold_keyframe", "time_stretch",
    "trap_edit", "glow", "motion_blur", "echo_trail", "ripple",
    "turbulent_displace", "venetian_blinds", "grain", "scanlines",
    "chromatic_aberration", "vignette", "drop_shadow", "find_edges",
    "dolly_zoom", "rack_focus", "depth_of_field", "kinetic_text",
    "text_on_circle", "lower_third", "caption_sync", "per_char_reveal",
)

_FX_COMPOSITE_GROUP = (
    "adjustment_layer", "content_aware_fill", "mask_feather", "mask_expansion",
)

_FX_WATERMARK_GROUP = (
    "rain", "snow", "sparks", "dust_motes", "confetti",
    "corner_lock", "sliding_watermark", "pulsing_watermark", "logo_reveal",
    "logo_shine",
)

_FX_OVERLAY_GROUP = _FX_COMPOSITE_GROUP + _FX_WATERMARK_GROUP


def _safe_asset(value: Any, workdir: Path) -> Path | None:
    """Only accept asset paths inside the job folder (no arbitrary reads)."""
    if not value:
        return None
    try:
        candidate = Path(str(value)).expanduser().resolve()
    except (OSError, ValueError):
        return None
    try:
        candidate.relative_to(Path(workdir).resolve())
    except ValueError:
        return None
    return candidate if candidate.exists() else None


def _fx_params(plan: dict[str, Any], params: Any) -> dict[str, Any]:
    merged: dict[str, Any] = {} if params is True else dict(params or {})
    text = str(plan.get("video_text") or plan.get("title") or "").strip()
    if text:
        merged.setdefault("text", text)
    beats = plan.get("beat_times") or plan.get("beat_cuts") or []
    if beats and not merged.get("beats"):
        merged["beats"] = beats
    return merged


def _build_fx_graph(
    plan: dict[str, Any],
    group: Sequence[str],
    *,
    width: int,
    height: int,
    fps: int,
    duration: float,
    workdir: Path,
    in_label: str = "0:v",
    out_label: str = "vout",
    first_input: int = 1,
) -> tuple[str, list[list[str]], list[str], list[dict[str, str]]]:
    """``first_input`` is the ffmpeg input index of the first extra plate/logo.

    It used to be an offset that every label added one to again, which put
    particle and logo plates one stream past their real input as soon as audio
    was present, and the whole single-pass encode then failed and silently fell
    back to the staged pipeline.
    """
    fx = plan.get("fx") or {}
    if not isinstance(fx, dict):
        return "", [], [], [{"fx": "settings are not an object"}]
    names = [name for name in fx if name in group]
    segments: list[str] = []
    extra_inputs: list[list[str]] = []
    applied: list[str] = []
    skipped: list[dict[str, str]] = []
    current = in_label.strip("[]")

    for index, name in enumerate(names):
        params = _fx_params(plan, fx[name])
        # Label prefix keeps the historical fx<N>_stage_<i> names stable.
        stage_label = f"fx{max(0, first_input - 1)}_stage_{index}"
        params.setdefault("in_label", current)
        params.setdefault("out_label", stage_label)
        # The audio side of reverse / ping-pong is mapped once by the finishing
        # pass; letting the module emit [aout] too would duplicate the label.
        if name in ("time_reverse", "ping_pong"):
            params["with_audio"] = False
        if name == "trap_edit":
            # Music-led edits keep the beat grid: compress the tail instead of
            # letting the slow window push the rest of the reel late.
            params.setdefault("fit", True)

        if name in _FX_MULTI_INPUT:
            skipped.append({name: "needs a second video stream"})
            continue
        if name == "time_reverse" and duration > 20.0:
            skipped.append({name: "reverse is limited to 20s clips (RAM)"})
            continue

        try:
            if name in _FX_PARTICLE:
                params.setdefault("workdir", workdir)
                params.setdefault("width", width)
                params.setdefault("height", height)
                params.setdefault("fps", min(30, fps))
                params.setdefault("duration", duration)
                params.setdefault("frames_label", f"{first_input + len(extra_inputs)}:v")
                spec = getattr(particles, name)(params)
                segments.append(spec["graph"])
                extra_inputs.append(
                    ["-framerate", str(spec["fps"]), "-i",
                     str(Path(spec["frames_dir"]) / "%04d.png")]
                )
            elif name in _FX_LOGO:
                logo = _safe_asset(params.get("logo_path"), workdir)
                if logo is None:
                    brand = str(
                        params.get("brand_text")
                        or (plan.get("studio") or {}).get("watermark_brand")
                        or plan.get("watermark_brand")
                        or ""
                    ).strip()
                    if brand:
                        try:
                            logo = watermark_pro.brand_logo_png(brand, workdir)
                        except Exception as exc:
                            skipped.append({name: f"logo render failed: {exc}"})
                            continue
                if logo is None:
                    skipped.append({name: "needs logo_path inside the job folder"})
                    continue
                params.setdefault("logo_label", f"{first_input + len(extra_inputs)}:v")
                if name == "logo_shine":
                    shine = _safe_asset(params.get("shine_path", logo), workdir)
                    if shine is None:
                        skipped.append({name: "needs shine_path"})
                        continue
                    segments.append(
                        watermark_pro.logo_shine(
                            {**params, "shine_label": f"{first_input + len(extra_inputs)}:v"}
                        )
                    )
                    extra_inputs.append(["-loop", "1", "-i", str(shine)])
                else:
                    segments.append(getattr(watermark_pro, name)(params))
                extra_inputs.append(["-loop", "1", "-i", str(logo)])
            elif name == "scramble_text":
                params.setdefault("workdir", workdir)
                params.setdefault("width", width)
                params.setdefault("height", height)
                params.setdefault("duration", min(4.0, duration))
                params.setdefault("frames_label", f"{first_input + len(extra_inputs)}:v")
                spec = text_fx.scramble_text(params)
                segments.append(spec["graph"])
                extra_inputs.append(
                    ["-framerate", str(spec["fps"]), "-i",
                     str(Path(spec["frames_dir"]) / "%04d.png")]
                )
            else:
                builder = _FX_BUILDERS.get(name)
                if builder is None:
                    skipped.append({name: "no render binding"})
                    continue
                for key in ("at_time", "transition_at"):
                    if key in params and params[key] is None:
                        params[key] = duration * 0.5
                params.setdefault("duration", duration)
                params.setdefault("width", width)
                params.setdefault("height", height)
                params.setdefault("fps", fps)
                segments.append(builder(params))
            applied.append(name)
            current = str(params.get("out_label") or stage_label)
        except Exception as exc:  # one bad effect must not kill the export
            skipped.append({name: str(exc)[:200]})

    if not applied:
        return "", extra_inputs, applied, skipped
    segments.append(f"[{current}]format=yuv420p[{out_label.strip('[]')}]")
    return ";".join(segments), extra_inputs, applied, skipped


def _apply_fx_pass(
    output: Path,
    plan: dict[str, Any],
    group: Sequence[str],
    *,
    width: int,
    height: int,
    duration: float,
    fps: int,
    preset: str,
    crf: int,
) -> dict[str, Any]:
    """Render one effect stage; never fail the whole export."""
    graph, extra_inputs, applied, skipped = _build_fx_graph(
        plan, group,
        width=width, height=height, fps=fps, duration=duration,
        workdir=output.parent,
        # The staged pass reads the encoded file as input 0, so plates start at 1.
        first_input=1,
    )
    info: dict[str, Any] = {
        "applied": False, "effects": applied, "skipped": skipped,
    }
    if not graph:
        return info
    temp = output.with_name(output.stem + ".fx.mp4")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(output)]
    for args in extra_inputs:
        cmd.extend(args)
    cmd.extend([
        "-filter_complex", graph,
        "-map", "[vout]", "-map", "0:a?",
        "-t", f"{max(0.1, float(duration)):.3f}",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-c:a", "copy",
        *_color_tag_args(),
        "-movflags", "+faststart", str(temp),
    ])
    try:
        run(cmd, timeout=1800)
        if temp.exists() and temp.stat().st_size > 0:
            temp.replace(output)
            info["applied"] = True
        else:
            info["error"] = "empty output"
    except Exception as exc:
        info["error"] = str(exc)[:300]
    finally:
        temp.unlink(missing_ok=True)
    return info


def _build_audio_warp(
    plan: dict[str, Any],
    duration: float,
    *,
    in_audio: str = "0:a",
    loudnorm: bool = False,
) -> tuple[str, str] | None:
    """Mirror time-warp edits in the audio so picture never fights the music."""
    fx = plan.get("fx") or {}
    norm = ",loudnorm=I=-14:TP=-1.5:LRA=11" if loudnorm else ""
    source = in_audio.strip("[]")
    reverse = fx.get("time_reverse")
    if reverse is not None and reverse is not False:
        params = reverse if isinstance(reverse, dict) else {}
        mode = str(params.get("audio_mode") or "reverse").lower()
        if mode == "reverse":
            return (
                f"[{source}]atrim=start=0:end={duration:.3f},asetpts=PTS-STARTPTS,"
                f"areverse,asetpts=PTS-STARTPTS{norm}[aout]",
                "aout",
            )
        if mode == "mute":
            return (
                "anullsrc=r=48000:cl=stereo,"
                f"atrim=start=0:end={duration:.3f},asetpts=PTS-STARTPTS{norm}[aout]",
                "aout",
            )
    ping_pong = fx.get("ping_pong")
    if ping_pong is not None and ping_pong is not False:
        return (
            f"[{source}]asplit=2[pp_af][pp_ar];"
            "[pp_ar]areverse,asetpts=PTS-STARTPTS[pp_aback];"
            f"[pp_af][pp_aback]concat=n=2:v=0:a=1{norm}[aout]",
            "aout",
        )
    return None


def _build_master_finish_graph(
    plan: dict[str, Any],
    *,
    width: int,
    height: int,
    duration: float,
    fps: int,
    workdir: Path,
    in_label: str = "0:v",
    out_label: str = "vout",
    first_input: int = 1,
    profile: dict[str, Any] | None = None,
) -> tuple[str, list[list[str]], dict[str, Any]]:
    """VFX → depth → grade → composite → text → watermark in one graph."""
    parts: list[str] = []
    inputs: list[list[str]] = []
    visual_effects: list[str] = []
    overlay_effects: list[str] = []
    skipped: list[dict[str, str]] = []
    current = in_label.strip("[]")

    graph, extra, applied, notes = _build_fx_graph(
        plan, _FX_VISUAL_GROUP,
        width=width, height=height, fps=fps, duration=duration,         workdir=workdir,
        in_label=current, out_label="stage_visual",
        first_input=first_input + len(inputs),
    )
    skipped.extend(notes)
    if graph:
        parts.append(graph)
        inputs.extend(extra)
        visual_effects = applied
        current = "stage_visual"

    grade = ""
    if plan.get("enable_grade", True):
        try:
            grade = _grade_filter_for_plan(plan)
        except Exception:
            grade = ""
    if grade:
        parts.append(f"[{current}]{grade}[stage_grade]")
        current = "stage_grade"

    layer_graph, layer_inputs, layer_info = _build_layer_stage(
        plan,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        workdir=workdir,
        in_label=current,
        out_label="stage_layers",
        input_index=first_input + len(inputs),
    )
    if layer_graph:
        parts.append(layer_graph)
        inputs.extend(layer_inputs)
        overlay_effects.extend(
            f"layer:{item.get('mode')}" for item in layer_info.get("applied", [])
        )
        current = "stage_layers"
    skipped.extend(layer_info.get("skipped") or [])

    graph, extra, applied, notes = _build_fx_graph(
        plan, _FX_COMPOSITE_GROUP,
        width=width, height=height, fps=fps, duration=duration,         workdir=workdir,
        in_label=current, out_label="stage_composite",
        first_input=first_input + len(inputs),
    )
    skipped.extend(notes)
    if graph:
        parts.append(graph)
        inputs.extend(extra)
        overlay_effects.extend(applied)
        current = "stage_composite"

    text_graph, text_inputs, text_info = _build_text_stage(
        plan,
        width=width,
        height=height,
        duration=duration,
        fps=fps,
        workdir=workdir,
        in_label=current,
        out_label="stage_text",
        input_index=first_input + len(inputs),
        profile=profile,
    )
    if text_graph:
        parts.append(text_graph)
        inputs.extend(text_inputs)
        current = "stage_text"

    graph, extra, applied, notes = _build_fx_graph(
        plan, _FX_WATERMARK_GROUP,
        width=width, height=height, fps=fps, duration=duration, workdir=workdir,
        in_label=current, out_label=out_label.strip("[]"),
        first_input=first_input + len(inputs),
    )
    skipped.extend(notes)
    if graph:
        parts.append(graph)
        inputs.extend(extra)
        overlay_effects.extend(applied)
        current = "vout"

    info: dict[str, Any] = {
        "applied": bool(parts),
        "layers": layer_info,
        "visual": {"applied": bool(visual_effects), "effects": visual_effects, "skipped": []},
        "overlay": {"applied": bool(overlay_effects), "effects": overlay_effects, "skipped": []},
        "skipped": skipped,
        "finish": {
            "grade": bool(grade),
            "text": text_info.get("engine") not in (None, "none"),
            "text_engine": text_info.get("engine"),
            "text_style": text_info.get("style"),
            "text_animation": text_info.get("animation"),
            "text_frames": text_info.get("count"),
            "text_error": text_info.get("error"),
            "fallback_text": bool(text_info.get("fallback_text")),
            "applied": False,
        },
    }
    if not parts:
        return "", inputs, info
    final_label = out_label.strip("[]")
    if current != final_label:
        parts.append(f"[{current}]format=yuv420p[{final_label}]")
    info["finish"]["applied"] = bool(
        grade or text_info.get("engine") not in (None, "none")
    )
    return ";".join(parts), inputs, info


_SLASH_FILTERS: bool | None = None


def _slash_filter_support() -> bool:
    """FFmpeg 7+ reads options from files with ``-/filter_complex path``."""
    global _SLASH_FILTERS
    if _SLASH_FILTERS is None:
        try:
            import re
            import subprocess

            out = subprocess.run(
                ["ffmpeg", "-version"], capture_output=True, text=True, timeout=20
            ).stdout
            match = re.search(r"ffmpeg version n?(\d+)", out)
            _SLASH_FILTERS = bool(match and int(match.group(1)) >= 7)
        except Exception:
            _SLASH_FILTERS = False
    return _SLASH_FILTERS


def _filter_complex_args(graph_text: str, workdir: Path) -> list[str]:
    """Pass long graphs through a script file.

    Windows caps a process command line at ~32k characters and a full export
    graph (timeline + speed + camera + finishing) can exceed that, which shows
    up as ``WinError 206: filename or extension is too long``.  FFmpeg 7+ can
    read the graph from disk with ``-/filter_complex``.
    """
    if len(graph_text) <= 6000 or not _slash_filter_support():
        return ["-filter_complex", graph_text]
    script = Path(workdir) / "filtergraph.txt"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(graph_text, encoding="utf-8")
    return ["-/filter_complex", str(script)]


def _apply_master_finish(
    output: Path,
    plan: dict[str, Any],
    *,
    width: int,
    height: int,
    duration: float,
    fps: int,
    preset: str,
    crf: int,
) -> dict[str, Any]:
    """Render VFX, grade, composite, text and watermark in ONE ffmpeg command."""
    graph, extra_inputs, info = _build_master_finish_graph(
        plan, width=width, height=height, duration=duration, fps=fps,
        workdir=output.parent,
    )
    if not graph:
        return info
    temp = output.with_name(output.stem + ".finish.mp4")
    audio = _build_audio_warp(plan, duration)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(output)]
    for args in extra_inputs:
        cmd.extend(args)
    filter_complex = graph if audio is None else graph + ";" + audio[0]
    cmd.extend([*_filter_complex_args(filter_complex, output.parent), "-map", "[vout]"])
    if audio is None:
        cmd.extend(["-map", "0:a?", "-c:a", "copy"])
    else:
        cmd.extend(["-map", f"[{audio[1]}]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"])
    cmd.extend([
        "-t", f"{max(0.1, float(duration)):.3f}",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", *_color_tag_args(),
        "-movflags", "+faststart", str(temp),
    ])
    try:
        run(cmd, timeout=1800)
        if temp.exists() and temp.stat().st_size > 0:
            temp.replace(output)
            info["applied"] = True
        else:
            info["applied"] = False
            info["error"] = "empty output"
    except Exception as exc:
        info["applied"] = False
        info["error"] = str(exc)[:400]
    finally:
        temp.unlink(missing_ok=True)
    return info


def _build_single_pass(
    plan: dict[str, Any],
    filter_complex: str,
    per_segment_ramps: list[tuple[float, float, list[dict[str, float]]]],
    *,
    width: int,
    height: int,
    duration: float,
    fps: int,
    bass_hits: Sequence[float],
    punch_scale: float,
    enable_whip: bool,
    enable_dolly: bool,
    audio_present: bool,
    workdir: Path,
    source_fps: int = 0,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Fold speed → camera → vfx → depth → grade → comp → text → wm into the
    same filtergraph as the timeline, so the whole export is one ffmpeg run."""
    parts: list[str] = [filter_complex]
    current = "vout"
    added = False

    speed_info: dict[str, Any] = {"enabled": False}
    ramp = _build_speed_ramp(plan, per_segment_ramps, duration)
    if ramp:
        try:
            from .optical_flow import build_flow_speed_chain, plan_optical_flow
            from .speed_ramp import _speed_time_expression

            easing = str(plan.get("speed_ramp_easing") or "smoothstep").lower()
            if easing not in ("smoothstep", "bezier", "damped"):
                easing = "smoothstep"
            expression, warped = _speed_time_expression(
                ramp["keyframes"], duration, style=easing
            )
            scale = duration / warped if warped > 0 else 1.0
            requested = str(
                plan.get("optical_flow_quality")
                or plan.get("speed_ramp_quality")
                or "auto"
            )
            decision = plan_optical_flow(
                profile, requested, keyframes=ramp["keyframes"]
            )
            try:
                shutter = float(plan.get("shutter_angle") or 180.0)
            except (TypeError, ValueError):
                shutter = 180.0
            chain, flow_info = build_flow_speed_chain(
                expression=expression,
                duration_scale=scale,
                source_fps=int(source_fps or fps),
                output_fps=fps,
                quality=decision["quality"],
                keyframes=ramp["keyframes"],
                motion_blur=True,
                shutter_angle=shutter,
            )
            parts.append(f"[{current}]{chain}[vspeed]")
            current = "vspeed"
            added = True
            speed_info = {
                "enabled": True,
                "keyframes": ramp["keyframes"],
                "easing": easing,
                "duration_preserved": True,
                "optical_flow": bool(flow_info.get("engine") not in (None, "none")),
                "optical_flow_quality": flow_info.get("quality"),
                "optical_flow_factor": flow_info.get("factor"),
                "optical_flow_order": flow_info.get("order"),
                "motion_blur": True,
                "motion_blur_info": flow_info.get("motion_blur"),
                "source_fps": int(source_fps or fps),
                "decision": decision,
                "single_pass": True,
            }
        except Exception as exc:
            speed_info = {"enabled": False, "error": str(exc)[:200]}

    camera_info: dict[str, Any] = {"applied": False}
    if bass_hits and build_bass_camera_fx_filter is not None:
        try:
            chain = build_bass_camera_fx_filter(
                bass_hits,
                fps=fps,
                width=width,
                height=height,
                punch_scale=punch_scale,
                duration=duration,
            )
            if enable_whip and build_mirrored_whip_pan_filter is not None:
                chain += "," + build_mirrored_whip_pan_filter(
                    fps=fps, width=width, height=height
                )
            if enable_dolly and build_dolly_zoom_filter is not None:
                chain += "," + build_dolly_zoom_filter(
                    fps=fps, width=width, height=height
                )
            parts.append(f"[{current}]{chain}[vcam]")
            current = "vcam"
            added = True
            camera_info = {
                "applied": True,
                "bass_hits": len(bass_hits),
                "mirror_whip": enable_whip,
                "dolly_zoom": enable_dolly,
                "punch_scale": punch_scale,
                "single_pass": True,
                "filter": chain,
                "validation": (
                    validate_camera_filter(chain, fps)
                    if validate_camera_filter is not None
                    else {}
                ),
            }
        except Exception as exc:
            camera_info = {"applied": False, "error": str(exc)[:200]}

    finish_graph, finish_inputs, finish_info = _build_master_finish_graph(
        plan,
        width=width,
        height=height,
        duration=duration,
        fps=fps,
        workdir=workdir,
        in_label=current,
        out_label="vfinal",
        # Input 0 is the video; the music/voiceover, when present, is input 1,
        # so overlay assets (titles, layers, logos) start at 2.
        first_input=1 + (1 if audio_present else 0),
        profile=profile,
    )
    if finish_graph:
        parts.append(finish_graph)
        current = "vfinal"
        added = True

    if not added:
        return None

    audio_warp = (
        _build_audio_warp(plan, duration, in_audio="1:a", loudnorm=True)
        if audio_present
        else None
    )
    if audio_warp is not None:
        parts.append(audio_warp[0])

    return {
        "graph": ";".join(parts),
        "label": current,
        "inputs": finish_inputs,
        "speed": speed_info,
        "camera": camera_info,
        "finish": finish_info,
        "audio": audio_warp,
    }


def render_video(
    video: Path,
    audio: Path | None,
    output: Path,
    plan: dict[str, Any],
    performance_mode: str | None = None,
    *,
    hardware_accel: bool = True,
    proxy: bool = False,
    quality: str | None = None,
    output_fps: int | None = None,
) -> dict[str, Any]:
    require_binary("ffmpeg")
    profile = detect_profile(performance_mode)
    width = int(profile["width"])
    height = int(profile["height"])
    fps = int(profile["fps"])
    crf = int(profile.get("crf", 23))
    preset = str(profile.get("preset", "veryfast"))

    # Explicit quality preset (1080p60, 1080p30, 720p, 480p) or proxy.
    override = resolve_quality(quality, proxy)
    if override:
        width = int(override["width"])
        height = int(override["height"])
        fps = int(override["fps"])
        crf = int(override["crf"])
        preset = str(override["preset"])
    if output_fps:
        fps = max(12, min(120, int(output_fps)))
    render_profile = {**profile, "width": width, "height": height, "fps": fps}
    source_fps = _probe_fps(video, fps)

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
    intro_meta = plan.get("intro") or {}
    try:
        intro_seconds = float(intro_meta.get("seconds") or 0.0) if plan.get("logo_intro") else 0.0
    except (TypeError, ValueError):
        intro_seconds = 0.0
    intro_seconds = max(0.0, min(intro_seconds, duration))

    # Build per-segment filter then xfade chain
    filter_parts: list[str] = []
    labels: list[str] = []
    per_segment_ramps: list[tuple[float, float, list[dict[str, float]]]] = []
    bass_hits = [float(hit) for hit in (plan.get("bass_hits") or []) if float(hit) >= 0.0]
    niche_params = plan.get("niche_params") or {}
    try:
        punch_strength = float(niche_params.get("camera_impact_strength") or 1.0)
    except (TypeError, ValueError):
        punch_strength = 1.0
    punch_scale = min(0.30, max(0.15, 0.12 + 0.06 * punch_strength))
    style = str(plan.get("style") or plan.get("niche") or "").lower()
    energetic_niche = style in ("velocity_punch", "anime_amv")
    # The full suite (including whip and dolly) is requested whenever the plan
    # carries bass hits; high-energy niches get it even for sparse hits.
    enable_whip = bool(bass_hits) or energetic_niche
    enable_dolly = bool(bass_hits) or energetic_niche

    for i, seg in enumerate(segments):
        start = float(seg.get("start") or 0)
        dur = _seg_duration(seg)
        seg_effects = set(str(e).lower() for e in (seg.get("effects") or []))
        chain: list[str] = []

        chain.append(
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}"
        )

        # Read per-segment speed keyframes and remember them for the global
        # ramp pass (applied with apply_speed_ramp() after encoding).
        seg_ramp_keyframes = _ramp_keyframes(
            seg.get("speed_keyframes") or seg.get("speed_ramp")
        )
        per_segment_ramps.append((start, dur, seg_ramp_keyframes))

        motion = _pick_motion(seg_effects | effects, render_profile)
        has_prompt_motion = motion is not None
        if motion:
            chain.append(motion)

        # Studio camera rig (only if no prompt motion already); the full
        # bass-reactive suite is applied globally after encoding.
        if not has_prompt_motion and studio and build_ae_camera_rig_filter:
            # Studio camera rig (only if no prompt motion / bass suite already)
            cam_mode = str(studio.get("camera_mode") or "").strip().lower()
            if cam_mode and cam_mode not in ("none", "off", "disabled", ""):
                try:
                    filt = build_ae_camera_rig_filter(
                        [1.0, 2.0, 3.0], zoom_mode=cam_mode or "pulse_in_out"
                    )
                    if filt:
                        chain.append(filt)
                        # The rig's zoom changes frame dimensions every frame;
                        # normalise back to the export size before drawtext.
                        chain.append(
                            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                            f"crop={width}:{height},setsar=1"
                        )
                except Exception:
                    pass

        _creator_overlays(chain, seg_effects | effects, dur, title)

        # logo_intro: the opening 1.4s is black with a logo reveal and no
        # watermark; the mark only appears once the intro has finished.
        if i == 0 and intro_seconds > 0:
            chain.append(
                f"drawbox=x=0:y=0:w=iw:h=ih:color=black@1:t=fill:"
                f"enable='lt(t,{intro_seconds:.3f})'"
            )
            intro_brand = str(studio.get("watermark_brand") or "").strip()[:40] or "GHXZ"
            reveal_start = max(0.0, intro_seconds - 0.4)
            chain.append(
                _draw(
                    intro_brand.upper(),
                    64,
                    "white@0.95",
                    x="(w-text_w)/2",
                    y="(h-text_h)/2",
                    extra=(
                        f":alpha='min(1,max(0,(t-{reveal_start:.3f})/0.4))'"
                        f":enable='between(t,{reveal_start:.3f},{intro_seconds:.3f})'"
                    ),
                )
            )
        wm_enable = f":enable='gte(t,{intro_seconds:.3f})'" if (i == 0 and intro_seconds > 0) else ""
        # Studio watermark
        brand = str(studio.get("watermark_brand") or "").strip()[:40]
        if brand:
            watermark_style = str(studio.get("watermark_style") or "subtle").lower()
            if watermark_style in ("bold", "chroma_red_green"):
                chain.append(_draw(brand.upper(), 26, "white@0.92", x="w*0.06", y="h*0.92", extra=wm_enable))
            elif watermark_style == "neon":
                chain.append(
                    _draw(
                        brand.upper(),
                        24,
                        "0xC8FF55@0.95",
                        x="w*0.06",
                        y="h*0.92",
                        extra=":shadowcolor=0xC8FF55@0.4:shadowx=0:shadowy=0" + wm_enable,
                    )
                )
            else:
                chain.append(_draw(brand, 18, "white@0.55", x="w*0.06", y="h*0.93", extra=wm_enable))

        # Velocity transition assigned by the planner (one per cut, never the
        # same twice in a row).  Rendered inline on this segment so the
        # exported filtergraph contains the real transition filters.
        transition_name = str(seg.get("transition") or "").lower()
        if i > 0 and transition_name in transitions.VELOCITY_TRANSITIONS:
            try:
                chain.append(
                    transitions.velocity_chain(
                        transition_name, width=width, height=height, fps=fps
                    )
                )
            except Exception:
                pass

        label = f"v{i}"
        # Per-clip reverse is timing-neutral, so it can run inside the segment
        # chain before the scale/pad stage without disturbing xfade offsets.
        segment_fx = seg.get("fx") or {}
        segment_prefix = "reverse,setpts=PTS-STARTPTS," if segment_fx.get("reverse") else ""
        filter_parts.append(
            f"[0:v]trim=start={start}:duration={dur},setpts=PTS-STARTPTS,"
            + segment_prefix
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
        segment_durations = [_seg_duration(seg) for seg in segments]
        short_cut = any(
            min(segment_durations[i - 1], segment_durations[i]) < 0.45
            for i in range(1, len(segment_durations))
        )
        hard_cut = str(plan.get("transition") or "").lower() == "cut"
        inline_velocity = any(
            str(seg.get("transition") or "").lower() in transitions.VELOCITY_TRANSITIONS
            for seg in segments
        )
        if hard_cut or short_cut or inline_velocity or len(labels) > 12:
            # Dense beat edits are hard-cut concatenations: exact timeline
            # length, no drift, and no sub-frame crossfade collapse.
            joined = "".join(f"[{label}]" for label in labels)
            filter_complex = (
                ";".join(filter_parts)
                + f";{joined}concat=n={len(labels)}:v=1:a=0[vout]"
            )
        else:
            prev = labels[0]
            cursor = _seg_duration(segments[0])
            xfades = []
            for i in range(1, len(labels)):
                tr_name = (
                    segments[i].get("transition")
                    or segments[i - 1].get("transition")
                    or plan.get("transition")
                    or "fade"
                ).lower()
                xfade_type = XFADE_MAP.get(tr_name, "fade")
                prev_dur = _seg_duration(segments[i - 1])
                cur_dur = _seg_duration(segments[i])
                if xfade_type is None:
                    xfade_type = "fade"
                    duration_xf = 0.01
                else:
                    duration_xf = min(0.35, max(0.05, min(prev_dur, cur_dur) / 3.0))
                offset = max(0.05, cursor - duration_xf)
                out_label = f"vx{i}" if i < len(labels) - 1 else "vout"
                xfades.append(
                    f"[{prev}][{labels[i]}]xfade=transition={xfade_type}:duration={duration_xf}:offset={offset}[{out_label}]"
                )
                prev = out_label
                cursor = offset + _seg_duration(segments[i])
            filter_complex = ";".join(filter_parts + xfades)

    audio_present = bool(audio and Path(audio).exists())
    audio_input_args: list[str] = ["-i", str(audio)] if audio_present else []
    audio_output_args: list[str] = (
        [
            "-map", "1:a:0",
            "-filter:a", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
        ]
        if audio_present
        else ["-an"]
    )

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    # One command for the whole export: timeline + transitions + speed ramp +
    # camera + vfx + depth + grade + composite + text + watermark.
    single = _build_single_pass(
        plan,
        filter_complex,
        per_segment_ramps,
        width=width,
        height=height,
        duration=duration,
        fps=fps,
        bass_hits=bass_hits,
        punch_scale=punch_scale,
        enable_whip=enable_whip,
        enable_dolly=enable_dolly,
        audio_present=audio_present,
        workdir=output.parent,
        source_fps=source_fps,
        profile=render_profile,
    )

    # Try a hardware encoder first (when enabled), then always fall back to
    # libx264 so a render never fails because of a missing GPU.
    attempts: list[dict[str, Any]] = []
    hw = detect_hardware_encoder() if (hardware_accel and not proxy) else {
        "encoder": "libx264", "args": [], "hardware": False, "available": []
    }
    if hw.get("hardware"):
        attempts.append(hw)
    attempts.append({
        "encoder": "libx264",
        "args": ["-preset", preset, "-crf", str(crf)],
        "hardware": False,
    })

    def _encode(
        graph_text: str,
        map_label: str,
        extra_inputs: Sequence[Sequence[str]],
        audio_args: Sequence[str],
        trim: bool,
    ) -> tuple[dict[str, Any] | None, list[str]]:
        cmd_base = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video),
            *audio_input_args,
        ]
        for extra in extra_inputs:
            cmd_base.extend(extra)
        cmd_base.extend([
            *_filter_complex_args(graph_text, output.parent),
            "-map", f"[{map_label}]",
            *audio_args,
        ])
        if trim:
            cmd_base.extend(["-t", f"{max(0.1, float(duration)):.3f}"])
        local_failures: list[str] = []
        for attempt in attempts:
            encode_args = list(attempt.get("args") or [])
            if attempt["encoder"] == "libx264" and not encode_args:
                encode_args = ["-preset", preset, "-crf", str(crf)]
            cmd = cmd_base + [
                "-c:v", attempt["encoder"], *encode_args,
                "-pix_fmt", "yuv420p",
                *_color_tag_args(),
                "-movflags", "+faststart",
                str(output),
            ]
            try:
                run(cmd, timeout=1800)
                if output.exists() and output.stat().st_size > 0:
                    return attempt, local_failures
            except MediaError as exc:
                local_failures.append(f"{attempt['encoder']}: {str(exc)[:300]}")
            output.unlink(missing_ok=True)
        return None, local_failures

    failures: list[str] = []
    used: dict[str, Any] | None = None
    single_applied = False
    if single is not None:
        single_audio = (
            ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
            if single.get("audio")
            else audio_output_args
        )
        used, failures = _encode(
            single["graph"], single["label"], single["inputs"], single_audio, True
        )
        single_applied = used is not None

    if used is None:
        # Fall back to the staged pipeline if a user filter combination is
        # rejected by this FFmpeg build.
        used, more = _encode(filter_complex, "vout", [], audio_output_args, False)
        failures += more
        single_applied = False
    if used is None:
        raise MediaError("Render failed for every encoder: " + " | ".join(failures))

    # Full bass-reactive camera suite applied to the finished timeline so every
    # bass hit drives punch / shake / flash / rgbashift / bulge / Dutch / drift
    # (plus whip and dolly). It preserves duration and audio.
    camera_info: dict[str, Any] = (
        single["camera"] if single_applied and single is not None else {"applied": False}
    )
    if not single_applied and bass_hits and apply_camera_fx:
        camera_out = output.with_name(output.stem + ".camera.mp4")
        try:
            camera_info = apply_camera_fx(
                output,
                camera_out,
                bass_hits,
                fps=fps,
                width=width,
                height=height,
                mirror_whip=enable_whip,
                dolly_zoom=enable_dolly,
                punch_scale=punch_scale,
            )
            if camera_out.exists() and camera_out.stat().st_size > 0:
                camera_out.replace(output)
                camera_info["applied"] = True
                used = {"encoder": "libx264", "args": [], "hardware": False}
        except Exception as exc:
            camera_info = {"applied": False, "error": str(exc)[:300]}
        finally:
            camera_out.unlink(missing_ok=True)

    # Apply the combined speed ramp as a dedicated pass. apply_speed_ramp()
    # normalises the warped timeline back to the original duration, so the
    # encoded audio stays in sync (its length is preserved).
    speed_ramp = _build_speed_ramp(plan, per_segment_ramps, duration)
    speed_info: dict[str, Any] = (
        single["speed"] if single_applied and single is not None else {"enabled": False}
    )
    if not single_applied and speed_ramp and apply_speed_ramp:
        easing = str(plan.get("speed_ramp_easing") or "smoothstep").lower()
        if easing not in ("smoothstep", "bezier", "damped"):
            easing = "smoothstep"
        try:
            speed_info = apply_speed_ramp(
                output,
                speed_ramp,
                {
                    **profile,
                    "fps": fps,
                    "preset": preset,
                    "crf": crf,
                },
                easing=easing,
                optical_flow_quality=str(
                    plan.get("optical_flow_quality")
                    or plan.get("speed_ramp_quality")
                    or "auto"
                ),
                source_fps=source_fps,
            )
            if speed_info.get("enabled"):
                used = {"encoder": "libx264", "args": [], "hardware": False}
        except Exception as exc:
            speed_info = {"enabled": False, "error": str(exc)[:300]}

    # One finishing command: time ops + VFX + depth → grade → composite →
    # text → particles/watermark.  Every stage shares a single encode so the
    # look never goes through three generations of compression.
    if single_applied and single is not None:
        finish_info = single["finish"]["finish"]
        fx_visual = single["finish"]["visual"]
        fx_overlay = single["finish"]["overlay"]
        master = {"applied": True, "skipped": single["finish"].get("skipped", [])}
    else:
        master = _apply_master_finish(
            output, plan,
            width=width, height=height, duration=float(duration), fps=fps,
            preset=preset, crf=crf,
        )
        finish_info = master["finish"]
        fx_visual = master["visual"]
        fx_overlay = master["overlay"]
        if master.get("applied"):
            used = {"encoder": "libx264", "args": [], "hardware": False}

    info = probe(output)
    return {
        "path": str(output),
        "duration": float(info.get("duration") or duration),
        "width": width,
        "height": height,
        "fps": fps,
        "profile": profile.get("mode"),
        "encoder": used["encoder"],
        "hardware_accel": bool(used.get("hardware")),
        "encoder_fallback": bool(used.get("hardware") is False and hw.get("hardware")),
        "encoder_attempts": [a["encoder"] for a in attempts],
        "encoder_failures": failures,
        "proxy": bool(proxy),
        "quality": quality if quality else ("proxy" if proxy else None),
        "speed_ramp": speed_info,
        "camera_fx": camera_info,
        "finish": finish_info,
        "fx": {
            "visual": fx_visual,
            "overlay": fx_overlay,
            "skipped": master.get("skipped", []),
            "single_pass": bool(master.get("applied")),
            "error": master.get("error"),
        },
        "pipeline": "single" if single_applied else "staged",
        # The actual filtergraph used, so callers/tests can prove which
        # transitions and stages ran on the export.
        "filtergraph": (
            single["graph"] if (single_applied and single is not None) else filter_complex
        ),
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
