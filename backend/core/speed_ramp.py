from __future__ import annotations

from pathlib import Path
from typing import Any

from .media import MediaError, probe, require_binary, run


def _smooth_speed(keyframes: list[dict[str, float]], position: float) -> float:
    """Interpolate speed with smoothstep easing between user-visible keyframes."""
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


def apply_speed_ramp(video_path: Path, ramp: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Apply an eased, keyframe-driven variable-speed curve while preserving total duration."""
    if not ramp or not ramp.get("enabled"):
        return {"enabled": False}
    keyframes = ramp["keyframes"]
    info = probe(video_path)
    duration = float(info["duration"])
    fps = int(profile["fps"])
    chunk_seconds = 0.5
    boundaries = [i * chunk_seconds for i in range(int(duration / chunk_seconds) + 1)]
    if not boundaries or boundaries[0] != 0.0:
        boundaries.insert(0, 0.0)
    if boundaries[-1] < duration:
        boundaries.append(duration)
    else:
        boundaries[-1] = duration

    chunks: list[tuple[float, float, float]] = []
    for start, end in zip(boundaries, boundaries[1:]):
        if end - start < 0.01:
            continue
        midpoint = ((start + end) / 2.0) / duration
        chunks.append((start, end, _smooth_speed(keyframes, midpoint)))

    if not chunks:
        raise MediaError("Speed ramp could not create any timeline sections.")
    unscaled_duration = sum((end - start) / speed for start, end, speed in chunks)
    normalization = unscaled_duration / duration
    filters: list[str] = []
    labels: list[str] = []
    source_labels = "".join(f"[src{index}]" for index in range(len(chunks)))
    filters.append(f"[0:v]split={len(chunks)}{source_labels}")
    for index, (start, end, speed) in enumerate(chunks):
        label = f"r{index}"
        effective_speed = max(0.25, min(4.0, speed * normalization))
        filters.append(
            f"[src{index}]trim=start={start:.5f}:end={end:.5f},"
            f"setpts=(PTS-STARTPTS)/{effective_speed:.6f},fps={fps}[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[vout]")

    require_binary("ffmpeg")
    temp = video_path.with_name(video_path.stem + ".speed-tmp.mp4")
    command = [
        "ffmpeg", "-y", "-v", "error", "-filter_complex_threads", "1",
        "-i", str(video_path), "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", "0:a?", "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", profile["preset"], "-crf", str(profile["crf"]),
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
        "keyframes": keyframes,
        "easing": "smoothstep",
        "sections": len(chunks),
        "duration_preserved": True,
    }
