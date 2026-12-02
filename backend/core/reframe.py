from __future__ import annotations

import json
import statistics
import subprocess
from pathlib import Path
from typing import Any

from .media import MediaError, require_binary

try:
    import cv2
    HAS_OPENCV = True
except ImportError:  # pragma: no cover
    cv2 = None  # type: ignore
    HAS_OPENCV = False


def _face_cascade() -> Any:
    if not HAS_OPENCV:
        return None
    try:
        path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        cascade = cv2.CascadeClassifier(path)
        return None if cascade.empty() else cascade
    except Exception:
        return None


def _detect_faces(frame: Any) -> list[tuple[int, int, int, int]]:
    cascade = _face_cascade()
    if cascade is None:
        return []
    try:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
        )
        return [tuple(int(v) for v in face) for face in faces]
    except Exception:
        return []


def sample_face_centers(video_path: str | Path, samples: int = 9) -> dict[str, Any]:
    """Sample frames across a clip and return detected face centres.

    Returns normalized (cx, cy) in the 0..1 range plus detection metadata.
    When OpenCV or a face is unavailable the caller receives an empty list so
    it can fall back to a centre crop.
    """
    video_path = Path(video_path)
    if not HAS_OPENCV or not video_path.exists():
        return {"centers": [], "detected": 0, "sampled": 0, "method": "center_fallback"}
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return {"centers": [], "detected": 0, "sampled": 0, "method": "center_fallback"}
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        samples = max(1, min(int(samples), 30))
        if total <= 0:
            indices = list(range(samples))
        else:
            step = max(1, total // samples)
            indices = list(range(0, total, step))[:samples]
        centres: list[tuple[float, float]] = []
        sampled = 0
        for index in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = cap.read()
            if not ok:
                continue
            sampled += 1
            faces = _detect_faces(frame)
            if not faces:
                continue
            # use the largest detected face
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
            height, width = frame.shape[:2]
            centres.append(((x + w / 2.0) / width, (y + h / 2.0) / height))
        if centres:
            method = "face_tracked"
            cx = statistics.median(c[0] for c in centres)
            cy = statistics.median(c[1] for c in centres)
        else:
            method = "center_fallback"
            cx, cy = 0.5, 0.5
        return {
            "centers": [{"x": round(c[0], 4), "y": round(c[1], 4)} for c in centres],
            "detected": len(centres),
            "sampled": sampled,
            "center": (round(cx, 4), round(cy, 4)),
            "method": method,
        }
    finally:
        cap.release()


def _detect_face_center(video_path: Path) -> tuple[float, float]:
    """Backward-compatible face centre helper, now sampled over many frames."""
    result = sample_face_centers(video_path)
    center = result.get("center") or (0.5, 0.5)
    return (float(center[0]), float(center[1]))


def _source_size(input_video: Path, fallback: tuple[int, int]) -> tuple[int, int]:
    try:
        cmd = [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "json", str(input_video),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        data = json.loads(result.stdout)
        return int(data["streams"][0]["width"]), int(data["streams"][0]["height"])
    except Exception:
        return fallback


def compute_crop(
    src_w: int, src_h: int, target_w: int, target_h: int,
    center_x: float = 0.5, center_y: float = 0.5,
) -> dict[str, Any]:
    """Compute a target-aspect crop rectangle around a normalized centre."""
    src_aspect = src_w / max(1, src_h)
    dst_aspect = target_w / max(1, target_h)
    if src_aspect > dst_aspect:
        crop_w = max(1, int(src_h * dst_aspect))
        crop_h = src_h
        x = int((src_w - crop_w) * max(0.0, min(1.0, center_x)))
        y = 0
        method = "crop_landscape_to_portrait"
    elif src_aspect < dst_aspect:
        crop_w = src_w
        crop_h = max(1, int(src_w / dst_aspect))
        x = 0
        y = int((src_h - crop_h) * max(0.0, min(1.0, center_y)))
        method = "crop_portrait_to_taller"
    else:
        crop_w, crop_h, x, y = src_w, src_h, 0, 0
        method = "aspect_match"
    x = max(0, min(x, max(0, src_w - crop_w)))
    y = max(0, min(y, max(0, src_h - crop_h)))
    return {
        "x": x, "y": y, "width": crop_w, "height": crop_h,
        "method": method, "source_aspect": round(src_aspect, 4),
        "target_aspect": round(dst_aspect, 4),
    }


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
    face_samples: int = 9,
) -> dict[str, Any]:
    """Convert any source to a portrait clip, face-aware with a centre fallback."""
    require_binary("ffmpeg")
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    if not input_video.exists():
        raise MediaError(f"Input video does not exist: {input_video}")

    src_w, src_h = _source_size(input_video, (width, height))
    if face_tracked:
        track = sample_face_centers(input_video, samples=face_samples)
        cx, cy = track.get("center") or (0.5, 0.5)
    else:
        track = {"centers": [], "detected": 0, "sampled": 0, "method": "center_crop"}
        cx, cy = 0.5, 0.5
    crop = compute_crop(src_w, src_h, width, height, cx, cy)
    method = "face_tracked_crop" if track.get("detected") else "center_crop"
    if crop["method"] == "aspect_match":
        method = "scale_only"

    stabilization = ",deshake" if enable_stabilization else ""
    if blur_background and crop["method"] != "aspect_match":
        filter_graph = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=luma_radius=50:luma_power=1[bg];"
            f"[0:v]crop={crop['width']}:{crop['height']}:{crop['x']}:{crop['y']},"
            f"scale={width}:{height}:flags=lanczos{stabilization}[fg];"
            f"[bg][fg]overlay=(main_w-overlay_w)/2:(main_h-overlay_h)/2[outv]"
        )
    else:
        filter_graph = (
            f"[0:v]crop={crop['width']}:{crop['height']}:{crop['x']}:{crop['y']},"
            f"scale={width}:{height}:flags=lanczos{stabilization}[outv]"
        )

    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(input_video),
        "-filter_complex", filter_graph, "-map", "[outv]", "-map", "0:a?",
        "-r", str(fps), "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "copy",
        str(output_video),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Reframe encode timed out") from exc
    if proc.returncode != 0:
        raise MediaError((proc.stderr or "Reframe encode failed")[-800:])
    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("Reframe did not produce output")
    return {
        "method": method,
        "source_resolution": f"{src_w}x{src_h}",
        "output_resolution": f"{width}x{height}",
        "fps": fps,
        "face_tracked": bool(face_tracked),
        "faces_detected": track.get("detected", 0),
        "frames_sampled": track.get("sampled", 0),
        "center": [round(cx, 4), round(cy, 4)],
        "crop": crop,
        "blur_background": blur_background,
        "stabilization": enable_stabilization,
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
    "_detect_faces",
    "sample_face_centers",
    "compute_crop",
    "HAS_OPENCV",
]
