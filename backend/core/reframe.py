from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any

from .media import MediaError, require_binary


def _detect_face_center(video_path: Path) -> tuple[float, float]:
    try:
        import cv2
        import numpy as np
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return (0.5, 0.5)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return (0.5, 0.5)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
        if len(faces) > 0:
            x, y, w, h = faces[0]
            h_img, w_img = frame.shape[:2]
            cx = (x + w / 2) / w_img
            cy = (y + h / 2) / h_img
            return (cx, cy)
    except Exception:
        pass
    return (0.5, 0.5)


def reframe_to_portrait(
    input_video: Path,
    output_video: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 60,
    *,
    face_tracked: bool = True,
    blur_background: bool = True,
    enable_stabilization: bool = False,
) -> dict[str, Any]:
    require_binary("ffmpeg")
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    try:
        import json as _json
        probe_cmd = [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "json", str(input_video)
        ]
        result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=30)
        data = _json.loads(result.stdout)
        src_w = int(data["streams"][0]["width"])
        src_h = int(data["streams"][0]["height"])
    except Exception:
        src_w, src_h = width, height
    src_aspect = src_w / src_h
    dst_aspect = width / height
    cx, cy = _detect_face_center(input_video) if face_tracked else (0.5, 0.5)
    method = "center_crop"
    if src_aspect > dst_aspect:
        crop_w = int(src_h * dst_aspect)
        crop_h = src_h
        x = int((src_w - crop_w) * cx)
        x = max(0, min(x, src_w - crop_w))
        y = 0
        method = "face_tracked_crop" if face_tracked else "center_crop"
    elif src_aspect < dst_aspect:
        crop_w = src_w
        crop_h = int(src_w / dst_aspect)
        y = int((src_h - crop_h) * cy)
        y = max(0, min(y, src_h - crop_h))
        x = 0
        method = "face_tracked_crop" if face_tracked else "center_crop"
    else:
        crop_w = src_w
        crop_h = src_h
        x = 0
        y = 0
        method = "scale_only"
    if blur_background and src_aspect != dst_aspect:
        bg_filter = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=luma_radius=50:luma_power=1[bg];"
            f"[0:v]crop={crop_w}:{crop_h}:{x}:{y},scale={width}:{height}[fg];"
            f"[bg][fg]overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2[outv]"
        )
    else:
        bg_filter = (
            f"[0:v]crop={crop_w}:{crop_h}:{x}:{y},"
            f"scale={width}:{height}:flags=lanczos[outv]"
        )
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(input_video),
        "-filter_complex", bg_filter,
        "-map", "[outv]",
        "-map", "0:a?",
        "-r", str(fps),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "copy",
        str(output_video),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        raise MediaError("Reframe encode timed out")
    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("Reframe did not produce output")
    return {
        "method": method,
        "source_resolution": f"{src_w}x{src_h}",
        "output_resolution": f"{width}x{height}",
        "fps": fps,
        "face_tracked": face_tracked,
        "blur_background": blur_background,
        "output": str(output_video),
    }


def is_portrait(width: int, height: int) -> bool:
    return height > width


def needs_reframe(width: int, height: int, target_w: int = 1080, target_h: int = 1920) -> bool:
    return width != target_w or height != target_h or not is_portrait(width, height)


__all__ = [
    "reframe_to_portrait",
    "is_portrait",
    "needs_reframe",
    "_detect_face_center",
]