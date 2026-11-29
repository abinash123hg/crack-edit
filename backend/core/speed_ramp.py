from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .media import MediaError, probe, require_binary, run


def _smooth_speed(keyframes: list[dict[str, float]], position: float) -> float:
    """Interpolate speed with smoothstep easing between timeline keyframes."""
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


def _speed_time_expression(keyframes: list[dict[str, float]], duration: float) -> tuple[str, float]:
    """Build an integrated, piecewise-linear speed curve for FFmpeg setpts."""
    sampled: list[tuple[float, float]] = []
    subdivisions = 8
    for left, right in zip(keyframes, keyframes[1:]):
        for step in range(subdivisions):
            position = left["time"] + (right["time"] - left["time"]) * step / subdivisions
            sampled.append((position * duration, _smooth_speed(keyframes, position)))
    sampled.append((duration, _smooth_speed(keyframes, 1.0)))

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


def apply_speed_ramp(video_path: Path, ramp: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Apply a smooth keyframe-driven variable-speed curve without buffering split clips."""
    if not ramp or not ramp.get("enabled"):
        return {"enabled": False}
    info = probe(video_path)
    duration = float(info["duration"])
    fps = int(profile["fps"])
    expression, warped_duration = _speed_time_expression(ramp["keyframes"], duration)
    duration_scale = duration / warped_duration
    filter_graph = f"setpts='{expression}*{duration_scale:.12f}/TB',fps={fps}"

    require_binary("ffmpeg")
    temp = video_path.with_name(video_path.stem + ".speed-tmp.mp4")
    command = [
        "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
        "-vf", filter_graph, "-map", "0:v:0", "-map", "0:a?",
        "-t", f"{duration:.3f}", "-c:v", "libx264",
        "-preset", profile["preset"], "-crf", str(profile["crf"]),
        "-threads", str(profile["threads"]), "-pix_fmt", "yuv420p",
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
        "easing": "smoothstep",
        "curve_samples_per_keyframe_interval": 8,
        "duration_preserved": True,
    }
