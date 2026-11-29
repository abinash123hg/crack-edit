from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any

MAX_SECONDS = 72.0
MAX_UPLOAD_BYTES = 250 * 1024 * 1024
MAX_CLIPS = 12
MIN_CLIPS = 3
MAX_CLIP_SECONDS = 6.15
MAX_COMBINED_SECONDS = 72.0
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


class MediaError(RuntimeError):
    pass


def require_binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaError(f"{name} was not found on PATH. Install FFmpeg and restart the terminal.")
    return path


def run(command: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=True)
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"Command timed out: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "Unknown media-processing error")[-1800:]
        raise MediaError(detail) from exc


def probe(path: Path) -> dict[str, Any]:
    require_binary("ffprobe")
    result = run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height,codec_name",
        "-of", "json", str(path)
    ], timeout=30)
    try:
        data = json.loads(result.stdout)
        duration = float(data.get("format", {}).get("duration", 0))
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise MediaError("Could not read media metadata.") from exc
    if duration <= 0:
        raise MediaError("The uploaded file has no readable duration.")
    return {"duration": duration, "streams": data.get("streams", [])}


def validate_upload(filename: str, size: int, kind: str) -> None:
    ext = Path(filename or "").suffix.lower()
    allowed = VIDEO_EXTS if kind == "video" else AUDIO_EXTS
    if ext not in allowed:
        raise MediaError(f"Unsupported {kind} type: {ext or 'no extension'}.")
    if size <= 0 or size > MAX_UPLOAD_BYTES:
        raise MediaError("Each upload must be between 1 byte and 250 MB.")


def check_video(path: Path) -> dict[str, Any]:
    info = probe(path)
    if info["duration"] > MAX_SECONDS + 0.15:
        raise MediaError("Video must be 72 seconds or shorter. Trim it and upload again.")
    streams = info["streams"]
    if not any(s.get("codec_type") == "video" for s in streams):
        raise MediaError("The uploaded file does not contain a video stream.")
    return info


def snap_duration_to_beat(duration: float, beat_interval: float | None) -> float:
    """Trim a clip down to a whole number of beats without ever extending it."""
    if not beat_interval or beat_interval <= 0 or duration <= beat_interval:
        return duration
    snapped = math.floor((duration + 1e-6) / beat_interval) * beat_interval
    return round(snapped if snapped >= beat_interval else duration, 3)


def join_video_clips(
    clips: list[Path],
    output: Path,
    beat_interval: float | None = None,
    width: int = 480,
    height: int = 854,
    fps: int = 24,
) -> dict[str, Any]:
    """Join short clips into a normalized, silent, low-memory vertical source."""
    if not MIN_CLIPS <= len(clips) <= MAX_CLIPS:
        raise MediaError(f"Quick Edit needs between {MIN_CLIPS} and {MAX_CLIPS} raw clips.")
    require_binary("ffmpeg")
    infos = [check_video(path) for path in clips]
    durations = []
    for info in infos:
        duration = float(info["duration"])
        if duration > MAX_CLIP_SECONDS:
            raise MediaError("Each raw clip must be 6 seconds or shorter.")
        durations.append(snap_duration_to_beat(duration, beat_interval))
    total = sum(durations)
    if total > MAX_COMBINED_SECONDS:
        raise MediaError(f"The combined Quick Edit duration cannot exceed {int(MAX_COMBINED_SECONDS)} seconds.")

    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    for index, (path, duration) in enumerate(zip(clips, durations)):
        inputs.extend(["-i", str(path)])
        label = f"v{index}"
        filters.append(
            f"[{index}:v]trim=duration={duration:.3f},setpts=PTS-STARTPTS,"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},setsar=1,format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append(f"{''.join(labels)}concat=n={len(clips)}:v=1:a=0[outv]")
    command = [
        "ffmpeg", "-y", "-v", "error", "-threads", "1", *inputs,
        "-filter_complex", ";".join(filters), "-map", "[outv]", "-an",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-threads", "1", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output),
    ]
    run(command, timeout=900)
    if not output.exists() or output.stat().st_size == 0:
        raise MediaError("Quick Edit could not create the joined source video.")
    return {
        "clip_count": len(clips),
        "clip_durations": durations,
        "duration": round(total, 3),
        "beat_synced": bool(beat_interval),
        "beat_interval": round(beat_interval, 4) if beat_interval else None,
        "resolution": f"{width}x{height}",
        "fps": fps,
    }


def pick_sharpest_window(
    video: Path,
    window_s: float = 1.5,
    sample_every: float = 0.25,
) -> dict[str, Any]:
    """Pick the sharpest ~window_s span inside a short clip using Laplacian energy.
    Fast CPU path: samples a few frames via ffmpeg + pure Python variance proxy.
    Returns start/end offsets relative to the clip.
    """
    info = probe(video)
    duration = float(info["duration"])
    window_s = max(0.4, min(window_s, max(0.4, duration)))
    if duration <= window_s + 0.05:
        return {"start": 0.0, "end": round(duration, 3), "score": 0.0, "method": "full_clip"}

    require_binary("ffmpeg")
    # Sample grayscale frames as raw bytes and score simple energy (proxy for sharpness)
    step = max(0.15, sample_every)
    times = []
    t0 = 0.0
    while t0 + window_s <= duration + 1e-6:
        times.append(round(t0, 3))
        t0 += step
    if not times:
        times = [0.0]

    best_t, best_score = 0.0, -1.0
    for start in times:
        mid = start + window_s * 0.5
        cmd = [
            "ffmpeg", "-v", "error", "-ss", f"{mid:.3f}", "-i", str(video),
            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "160x90", "-",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=20, check=True)
            data = proc.stdout
            if len(data) < 100:
                continue
            # Mean absolute neighbor difference as sharpness proxy
            total = 0
            count = 0
            for i in range(1, len(data)):
                total += abs(data[i] - data[i - 1])
                count += 1
            score = total / max(1, count)
            if score > best_score:
                best_score = score
                best_t = start
        except Exception:
            continue
    end = min(duration, best_t + window_s)
    return {
        "start": round(best_t, 3),
        "end": round(end, 3),
        "score": round(float(best_score), 4),
        "method": "laplacian_proxy",
    }
