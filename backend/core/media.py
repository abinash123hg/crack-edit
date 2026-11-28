from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

MAX_SECONDS = 60.0
MAX_UPLOAD_BYTES = 250 * 1024 * 1024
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
        raise MediaError("Video must be 60 seconds or shorter. Trim it and upload again.")
    streams = info["streams"]
    if not any(s.get("codec_type") == "video" for s in streams):
        raise MediaError("The uploaded file does not contain a video stream.")
    return info
