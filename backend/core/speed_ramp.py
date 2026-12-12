from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, probe, require_binary, run
from .optical_flow import build_flow_speed_chain


def _smooth_speed(keyframes: list[dict[str, float]], position: float) -> float:
    """Interpolate speed with smoothstep easing between timeline keyframes.

    Preserved from original implementation – kept for backward compatibility.
    """
    if position <= keyframes[0]["time"]:
        return float(keyframes[0]["speed"])
    if position >= keyframes[-1]["time"]:
        return float(keyframes[-1]["speed"])
    for left, right in zip(keyframes, keyframes[1:]):
        if left["time"] <= position <= right["time"]:
            span = right["time"] - left["time"]
            t = (position - left["time"]) / span
            eased = t * t * (3.0 - 2.0 * t)
            return float(left["speed"]) + (float(right["speed"]) - float(left["speed"])) * eased
    return float(keyframes[-1]["speed"])


def cubic_bezier_curve(t: float, p1x: float = 0.16, p1y: float = 1.0, p2x: float = 0.3, p2y: float = 1.0) -> float:
    """Evaluate a cubic-bezier easing curve as y for a given x (time fraction).

    P0=(0,0) and P3=(1,1); (p1x,p1y) and (p2x,p2y) are the two control points.
    Uses a bisection solve for x(s)=t, then returns y(s).  This is a real
    cubic-bezier ease, unlike the simpler smoothstep ``cubic_bezier_ease``.
    """
    t = max(0.0, min(1.0, t))
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    def x_at(s: float) -> float:
        return 3.0 * (1.0 - s) ** 2 * s * p1x + 3.0 * (1.0 - s) * s ** 2 * p2x + s ** 3

    def y_at(s: float) -> float:
        return 3.0 * (1.0 - s) ** 2 * s * p1y + 3.0 * (1.0 - s) * s ** 2 * p2y + s ** 3

    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) * 0.5
        if x_at(mid) < t:
            lo = mid
        else:
            hi = mid
    return y_at((lo + hi) * 0.5)



def damped_harmonic_ease(t: float, omega: float = 3.0, zeta: float = 0.5) -> float:
    """Damped harmonic oscillator – overshoot and settle behavior.

    Simulates a physical spring‑mass system. Useful for velocity ramps that
    need to "bounce" slightly before settling (high‑energy reels, automotive).
    """
    if zeta >= 1.0:
        return 1.0 - math.exp(-omega * t)
    omega_d = omega * math.sqrt(1.0 - zeta * zeta)
    exp_term = math.exp(-zeta * omega * t)
    return 1.0 - exp_term * (math.cos(omega_d * t) + (zeta / math.sqrt(1.0 - zeta * zeta)) * math.sin(omega_d * t))


def _bezier_speed(keyframes: list[dict[str, float]], position: float, curve: tuple[float, float, float, float] = (0.16, 1.0, 0.3, 1.0)) -> float:
    """Interpolate speed using a cubic‑bezier curve per keyframe‑segment."""
    if position <= keyframes[0]["time"]:
        return float(keyframes[0]["speed"])
    if position >= keyframes[-1]["time"]:
        return float(keyframes[-1]["speed"])
    for left, right in zip(keyframes, keyframes[1:]):
        if left["time"] <= position <= right["time"]:
            span = right["time"] - left["time"]
            t = (position - left["time"]) / span
            eased = cubic_bezier_curve(t, curve[0], curve[1], curve[2], curve[3])
            return float(left["speed"]) + (float(right["speed"]) - float(left["speed"])) * eased
    return float(keyframes[-1]["speed"])


def _damped_speed(keyframes: list[dict[str, float]], position: float) -> float:
    """Interpolate speed using damped harmonic easing for overshoot/settle."""
    if position <= keyframes[0]["time"]:
        return float(keyframes[0]["speed"])
    if position >= keyframes[-1]["time"]:
        return float(keyframes[-1]["speed"])
    for left, right in zip(keyframes, keyframes[1:]):
        if left["time"] <= position <= right["time"]:
            span = right["time"] - left["time"]
            t = (position - left["time"]) / span
            eased = damped_harmonic_ease(t)
            return float(left["speed"]) + (float(right["speed"]) - float(left["speed"])) * eased
    return float(keyframes[-1]["speed"])


def _speed_time_expression(
    keyframes: list[dict[str, float]], duration: float, style: str = "smoothstep"
) -> tuple[str, float]:
    """Build an integrated, piecewise-linear speed curve for FFmpeg setpts.

    Returns (expression, warped_duration) where *style* selects the easing:
      - "smoothstep" – original FFmpeg smoothstep (backward compatible)
      - "bezier"     – cubic‑bezier [0.16,1,0.3,1] cinematic easing
      - "damped"     – damped harmonic overshoot/settle
    """
    sampled: list[tuple[float, float]] = []
    subdivisions = 8
    for left, right in zip(keyframes, keyframes[1:]):
        for step in range(subdivisions):
            position = left["time"] + (right["time"] - left["time"]) * step / subdivisions
            if style == "bezier":
                sampled.append((position * duration, _bezier_speed(keyframes, position)))
            elif style == "damped":
                sampled.append((position * duration, _damped_speed(keyframes, position)))
            else:
                sampled.append((position * duration, _smooth_speed(keyframes, position)))
    sampled.append((duration, _smooth_speed(keyframes, 1.0) if style != "damped" else _damped_speed(keyframes, 1.0)))

    cumulative = 0.0
    intervals: list[tuple[float, float, float, float, float]] = []
    for (t0, v0), (t1, v1) in zip(sampled, sampled[1:]):
        if t1 <= t0:
            continue
        slope = (v1 - v0) / (t1 - t0)
        dt = t1 - t0
        area = dt / v0 if abs(slope) < 1e-9 else math.log(v1 / v0) / slope
        intervals.append((t0, t1, v0, slope, cumulative))
        cumulative += area

    if not intervals or cumulative <= 0:
        raise MediaError("Speed-ramp curve is invalid.")

    expression = f"{cumulative:.12f}"
    for t0, t1, v0, slope, base in reversed(intervals):
        if abs(slope) < 1e-9:
            local = f"((T-{t0:.9f})/{v0:.9f})"
        else:
            local = f"(log(({v0:.9f}+{slope:.12f}*(T-{t0:.9f}))/{v0:.9f})/{slope:.12f})"
        mapped = f"({base:.12f}+{local})"
        expression = f"if(lt(T,{t1:.9f}),{mapped},{expression})"
    return expression, cumulative


def _source_fps(info: dict[str, Any], fallback: int) -> int:
    """Best-effort source frame rate from a ``probe()`` result."""
    video = next(
        (s for s in (info.get("streams") or []) if s.get("codec_type") == "video"), {}
    )
    rate = str(video.get("avg_frame_rate") or "")
    numerator, _, denominator = rate.partition("/")
    try:
        value = float(numerator) / float(denominator or 1)
    except (TypeError, ValueError, ZeroDivisionError):
        return max(12, int(fallback))
    return max(12, min(120, int(round(value)) or int(fallback)))


def apply_speed_ramp(
    video_path: Path,
    ramp: dict[str, Any],
    profile: dict[str, Any],
    *,
    easing: str = "smoothstep",
    enable_optical_flow: bool = True,
    motion_blur: bool = True,
    optical_flow_quality: str = "auto",
    shutter_angle: float = 180.0,
    directional_blur: bool = False,
    source_fps: int | None = None,
) -> dict[str, Any]:
    """Apply a smooth keyframe-driven variable-speed curve.

    The chain is built by :func:`backend.core.optical_flow.build_flow_speed_chain`,
    which interpolates **before** retiming (see that module's docstring) and uses
    a shutter-accurate blur instead of a fixed two-frame ghost mix.

    New parameters:

    ``optical_flow_quality``
        ``auto`` (profile-driven), ``off``, ``fast`` (blend), ``balanced``
        (motion compensated), ``best`` (bidirectional + variable block size) or
        ``rife`` (reserved; the inline ramp always stays in FFmpeg).
    ``shutter_angle``
        Exposure window in degrees; 180 is the film-standard half-frame.
    ``source_fps``
        Overrides the frame rate probed from the file (used by the single-pass
        renderer, which already knows it).
    """
    if not ramp or not ramp.get("enabled"):
        return {"enabled": False}
    info = probe(video_path)
    duration = float(info["duration"])
    fps = int(profile["fps"])
    fps_in = int(source_fps or _source_fps(info, fps))
    expression, warped_duration = _speed_time_expression(ramp["keyframes"], duration, style=easing)
    duration_scale = duration / warped_duration

    quality = optical_flow_quality
    if not enable_optical_flow:
        quality = "off"
    elif str(quality).lower() in {"auto", ""}:
        from .optical_flow import plan_optical_flow

        quality = plan_optical_flow(profile, "auto", keyframes=ramp["keyframes"])["quality"]

    filter_graph, flow_info = build_flow_speed_chain(
        expression=expression,
        duration_scale=duration_scale,
        source_fps=fps_in,
        output_fps=fps,
        quality=quality,
        keyframes=ramp["keyframes"],
        motion_blur=motion_blur,
        shutter_angle=shutter_angle,
        directional=directional_blur,
    )

    require_binary("ffmpeg")
    temp = video_path.with_name(video_path.stem + ".speed-tmp.mp4")
    command = [
        "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
        "-vf", filter_graph, "-map", "0:v:0", "-map", "0:a?",
        "-t", f"{duration:.3f}", "-c:v", "libx264",
        "-preset", str(profile.get("preset", "veryfast")), "-crf", str(profile.get("crf", 23)),
        "-threads", str(profile.get("threads", 0)), "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", str(temp),
    ]
    try:
        run(command, timeout=900)
        if not temp.exists() or temp.stat().st_size == 0:
            raise MediaError("Speed-ramp render did not produce an export.")
        temp.replace(video_path)
    finally:
        temp.unlink(missing_ok=True)
    return {
        "enabled": True,
        "keyframes": ramp["keyframes"],
        "easing": easing,
        "curve_samples_per_keyframe_interval": 8,
        "duration_preserved": True,
        "optical_flow": bool(flow_info.get("engine") not in (None, "none")),
        "optical_flow_quality": flow_info.get("quality"),
        "optical_flow_factor": flow_info.get("factor"),
        "optical_flow_order": flow_info.get("order"),
        "motion_blur": motion_blur,
        "motion_blur_info": flow_info.get("motion_blur"),
        "source_fps": fps_in,
        "filter": filter_graph,
    }


# ---------------------------------------------------------------------------
# NEW: BEAT‑SYNCED SPEED RAMP – auto‑generate keyframes from audio onsets
# ---------------------------------------------------------------------------

def generate_beat_synced_keyframes(
    beat_times: Sequence[float],
    duration: float,
    fast_speed: float = 2.4,
    slow_speed: float = 0.40,
    ramp_duration_ratio: float = 0.25,
) -> dict[str, Any]:
    """Generate speed-ramp keyframes that peak at each detected beat.

    For every beat, the speed ramps UP to `fast_speed` in a short window
    (≈ ramp_duration_ratio of the clip), then settles back toward 1.0x.
    This creates a "music-video" style where every beat has a velocity peak.

    Returns a keyframe dict compatible with apply_speed_ramp() and the
    planner's edit‑plan format.
    """
    beat_times = sorted(float(b) for b in beat_times if 0 <= float(b) < duration)
    if not beat_times:
        return {
            "enabled": True,
            "keyframes": [
                {"time": 0.0, "speed": 1.0},
                {"time": 0.28, "speed": fast_speed},
                {"time": 0.58, "speed": slow_speed},
                {"time": 0.74, "speed": 1.0},
                {"time": 1.0, "speed": 1.0},
            ],
        }

    # Planner keyframes are always normalised to 0..1 clip-local time.
    beats_norm = [min(1.0, max(0.0, b / duration)) for b in beat_times]
    keyframes: list[dict[str, float]] = [{"time": 0.0, "speed": 1.0}]
    for beat in beats_norm:
        ramp_start = max(0.0, beat - ramp_duration_ratio)
        keyframes.append({"time": round(ramp_start, 4), "speed": fast_speed})
        ramp_end = min(1.0, beat + ramp_duration_ratio)
        keyframes.append({"time": round(ramp_end, 4), "speed": 1.0})

    last_beat = beats_norm[-1]
    if last_beat < 1.0 - 1e-6:
        keyframes.append({"time": 1.0, "speed": 1.0})
    elif keyframes[-1]["time"] < 1.0:
        keyframes.append({"time": 1.0, "speed": 1.0})

    keyframes.sort(key=lambda k: k["time"])
    deduped: list[dict[str, float]] = []
    for kf in keyframes:
        if not deduped or deduped[-1]["time"] != kf["time"]:
            deduped.append(kf)
    if deduped[0]["time"] != 0.0:
        deduped.insert(0, {"time": 0.0, "speed": 1.0})
    if deduped[-1]["time"] != 1.0:
        deduped[-1]["time"] = 1.0

    return {"enabled": True, "keyframes": deduped}


# ---------------------------------------------------------------------------
# NEW: PICK EASING STYLE FROM PROFILE / PROMPT
# ---------------------------------------------------------------------------

def picking_easing_from_profile(profile: dict[str, Any], prompt: str | None = None) -> str:
    """Select easing style based on the active performance profile and prompt keywords.

    - High‑Power (1080p 30fps) + words like "cinematic", "documentary" → "bezier"
    - Student / Low‑RAM + default → "smoothstep" (original behavior, fastest)
    - Fast / energetic prompts + "beat", "reel", "velocity" → "damped" (overshoot)
    - Explicit prompt override wins if recognized
    """
    if prompt and any(w in prompt.lower() for w in ("beat", "reel", "velocity", "high‑energy", "automotive", "speed ramping")):
        return "damped"
    if profile.get("mode") == "high" or (prompt and any(w in prompt.lower() for w in ("cinematic", "documentary", "film"))):
        return "bezier"
    return "smoothstep"


# ---------------------------------------------------------------------------
# ORIGINAL generate_bezier_speed_ramp_filter kept as thin wrapper
# ---------------------------------------------------------------------------

def cubic_bezier_ease(t: float) -> float:
    """After Effects Easy-Ease S-Curve (0.0 to 1.0)."""
    return t * t * (3.0 - 2.0 * t)


def generate_bezier_speed_ramp_filter(
    beat_times: Sequence[float] | None = None,
    fast_speed: float = 2.4,
    slow_speed: float = 0.40,
    enable_optical_flow: bool = True,
) -> str:
    """
    Builds an FFmpeg setpts + minterpolate filter string that ramps fast into
    bass drops and glides into smooth 60fps optical-flow slow motion.

    This is an additive helper – the classic keyframe system above remains the
    primary path used by the rest of the pipeline.
    """
    beat_times = list(beat_times or [])

    if not beat_times:
        pts_expr = "PTS-STARTPTS"
    else:
        # Nested if conditions: speed up just before each beat, slow-mo on impact
        multiplier = "1.0"
        for b in reversed(beat_times):
            pre_start = max(0.0, b - 0.35)
            post_end = b + 0.65
            multiplier = (
                f"if(between(T,{pre_start:.3f},{b:.3f}),{1.0 / fast_speed:.3f},"
                f"if(between(T,{b:.3f},{post_end:.3f}),{1.0 / slow_speed:.3f},{multiplier}))"
            )
        pts_expr = f"(PTS-STARTPTS)*({multiplier})"

    filters = [f"setpts='{pts_expr}'"]

    if enable_optical_flow:
        # Twixtor-like smooth frame interpolation for slow-motion ramps
        filters.append(
            "minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
        )

    # Subtle motion blur during fast speed spikes
    filters.append("tmix=frames=2:weights='1 0.35'")

    return ",".join(filters)


__all__ = [
    "_smooth_speed",
    "_speed_time_expression",
    "apply_speed_ramp",
    "generate_bezier_speed_ramp_filter",
    "generate_beat_synced_keyframes",
    "cubic_bezier_ease",
    "cubic_bezier_curve",
    "damped_harmonic_ease",
    "picking_easing_from_profile",
]
