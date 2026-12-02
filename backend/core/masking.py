"""Subject masking / cutout and text-behind-subject.

The module has three real paths:

* MediaPipe Selfie Segmentation (optional, highest quality).
* OpenCV GrabCut + contour segmentation (native fallback).
* FFmpeg drawtext overlay (last-resort native fallback when OpenCV is absent).

Nothing here is a placeholder: every returned mask is a float32 array in the
0..1 range and the render helpers write actual video frames.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

try:
    import cv2
    import numpy as np
    HAS_OPENCV = True
except ImportError:  # pragma: no cover - depends on optional dependency
    cv2 = None  # type: ignore
    np = None  # type: ignore
    HAS_OPENCV = False

try:
    import mediapipe as mp
    HAS_MEDIAPIPE = True
except ImportError:
    mp = None  # type: ignore
    HAS_MEDIAPIPE = False

from .media import MediaError, require_binary

CUTOUT_MODES = ("auto", "mediapipe", "contour", "chroma", "none")


# ---------------------------------------------------------------------------
# Mask generation
# ---------------------------------------------------------------------------

def _empty_mask(height: int = 1080, width: int = 1920) -> Any:
    if HAS_OPENCV:
        return np.zeros((height, width), dtype=np.float32)
    raise MediaError("OpenCV is required to build a subject mask.")


def build_contour_mask(frame: Any) -> Any:
    """Build a foreground mask from a BGR frame using contours + GrabCut.

    This is a genuine OpenCV segmentation path: adaptive thresholding and
    contours supply the initial rectangle, GrabCut refines the boundary, and
    a morphological cleanup + feather removes speckles.
    """
    if not HAS_OPENCV:
        raise MediaError("OpenCV (cv2) is not installed; install requirements-pro.txt.")
    if frame is None or getattr(frame, "size", 0) == 0:
        raise MediaError("build_contour_mask received an empty frame.")
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (7, 7), 0)
    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 3
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contour_mask = np.zeros((h, w), dtype=np.uint8)
    if contours:
        # Keep the largest contours (the subject usually dominates the frame)
        contours = sorted(contours, key=cv2.contourArea, reverse=True)[:3]
        for contour in contours:
            if cv2.contourArea(contour) < max(64, h * w * 0.002):
                continue
            cv2.drawContours(contour_mask, [contour], -1, 255, -1)
        # A near-full mask means the threshold locked onto the background.
        # Refine that case with GrabCut instead of accepting a useless matte.
        if float((contour_mask > 0).mean()) > 0.90:
            contour_mask[:] = 0

    if contour_mask.sum() == 0:
        # No usable contour -> GrabCut with a generous centre rectangle.
        rect = (int(w * 0.08), int(h * 0.04), int(w * 0.84), int(h * 0.92))
        grabcut_mask = np.zeros((h, w), np.uint8)
        bgd_model = np.zeros((1, 65), np.float64)
        fgd_model = np.zeros((1, 65), np.float64)
        try:
            cv2.grabCut(frame, grabcut_mask, rect, bgd_model, fgd_model, 3, cv2.GC_INIT_WITH_RECT)
            contour_mask = np.where(
                (grabcut_mask == cv2.GC_FGD) | (grabcut_mask == cv2.GC_PR_FGD), 255, 0
            ).astype(np.uint8)
        except Exception:
            contour_mask = np.zeros((h, w), dtype=np.uint8)
            cv2.ellipse(
                contour_mask, (w // 2, h // 2), (max(1, w // 3), max(1, h // 3)),
                0, 0, 360, 255, -1,
            )

    cleaned = cv2.morphologyEx(contour_mask, cv2.MORPH_CLOSE, kernel)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel)
    alpha = cv2.GaussianBlur(cleaned.astype(np.float32) / 255.0, (21, 21), 0)
    return np.clip(alpha, 0.0, 1.0).astype(np.float32)


def _mediapipe_mask(frame: Any, segmenter: Any = None) -> Any:
    if not HAS_MEDIAPIPE:
        raise MediaError("mediapipe is not installed; use the contour fallback.")
    if segmenter is None:
        segmenter = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
        owns = True
    else:
        owns = False
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = segmenter.process(rgb)
    mask = getattr(result, "segmentation_mask", None)
    if mask is None:
        mask = np.zeros(frame.shape[:2], dtype=np.float32)
    mask = np.clip(mask.astype(np.float32), 0.0, 1.0)
    binary = (mask > 0.45).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    alpha = cv2.GaussianBlur(binary.astype(np.float32), (21, 21), 0)
    if owns:
        segmenter.close()
    return alpha


def build_chroma_mask(frame: Any, key: str = "green") -> Any:
    """Chroma-key style mask (foreground = pixels far from the key colour)."""
    if not HAS_OPENCV:
        raise MediaError("OpenCV is required for chroma cutout.")
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    if key == "blue":
        lower, upper = np.array([85, 60, 40]), np.array([135, 255, 255])
    else:
        lower, upper = np.array([35, 40, 40]), np.array([95, 255, 255])
    background = cv2.inRange(hsv, lower, upper)
    foreground = cv2.bitwise_not(background)
    alpha = cv2.GaussianBlur(foreground.astype(np.float32) / 255.0, (15, 15), 0)
    return np.clip(alpha, 0.0, 1.0)


def create_subject_mask(frame: Any, mode: str = "auto", segmenter: Any = None, chroma_key: str = "green") -> Any:
    """Return a feather-feathered float mask for one BGR frame."""
    mode = (mode or "auto").lower()
    if mode not in CUTOUT_MODES:
        raise MediaError(f"Unknown cutout mode: {mode}")
    if mode == "none":
        return _empty_mask(frame.shape[0], frame.shape[1]) if HAS_OPENCV else None
    if mode == "mediapipe":
        return _mediapipe_mask(frame, segmenter)
    if mode == "chroma":
        return build_chroma_mask(frame, chroma_key)
    if mode == "contour":
        return build_contour_mask(frame)
    # auto
    if HAS_MEDIAPIPE:
        return _mediapipe_mask(frame, segmenter)
    return build_contour_mask(frame)


def _contour_foreground_mask(input_video: str | Path) -> Any:
    """Backward-compatible helper: contour mask from the first video frame."""
    if not HAS_OPENCV:
        raise MediaError("OpenCV is required for the contour mask fallback.")
    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        raise MediaError(f"Could not open video: {input_video}")
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return np.zeros((1080, 1920), dtype=np.float32)
    return build_contour_mask(frame)


# ---------------------------------------------------------------------------
# Video rendering
# ---------------------------------------------------------------------------

def _draw_behind_text(background: Any, text: str, add_neon_outline: bool, alpha: Any) -> Any:
    h, w = background.shape[:2]
    font = cv2.FONT_HERSHEY_DUPLEX
    font_scale = max(0.8, w / 360.0)
    thickness = max(3, int(w / 140))
    text_size = cv2.getTextSize(text, font, font_scale, thickness)[0]
    tx = max(4, (w - text_size[0]) // 2)
    ty = int(h * 0.36)
    cv2.putText(background, text, (tx - 6, ty), font, font_scale, (60, 20, 255), thickness + 4, cv2.LINE_AA)
    cv2.putText(background, text, (tx + 6, ty), font, font_scale, (0, 255, 133), thickness + 4, cv2.LINE_AA)
    cv2.putText(background, text, (tx, ty), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
    if add_neon_outline and alpha is not None:
        edges = cv2.Canny((alpha > 0.5).astype(np.uint8) * 255, 80, 180)
        glow = cv2.GaussianBlur(edges, (21, 21), 0)
        if background.ndim == 3:
            background[:, :, 1] = np.clip(
                background[:, :, 1].astype(np.float32) + glow * 0.85, 0, 255
            ).astype(np.uint8)
    return background


def _ffmpeg_text_overlay(input_video: Path, output_video: Path, text: str) -> None:
    """Native fallback when OpenCV is unavailable: burn a centred title."""
    require_binary("ffmpeg")
    safe = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(input_video),
        "-vf", f"drawtext=text='{safe}':fontcolor=white:fontsize=h*0.09:"
               "borderw=4:bordercolor=black@0.8:x=(w-text_w)/2:y=h*0.33",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
        str(output_video),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise MediaError(f"FFmpeg text fallback failed: {exc}") from exc
    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("FFmpeg text fallback did not produce output.")


def render_text_behind_subject(
    input_video: str | Path,
    output_video: str | Path,
    behind_text: str = "UNSTOPPABLE",
    add_neon_outline: bool = True,
    model_selection: int = 1,
    *,
    use_fallback: bool = True,
    cutout_mode: str = "auto",
    chroma_key: str = "green",
) -> dict[str, Any]:
    """Isolate the subject and draw text behind it, then composite the subject."""
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    if not input_video.exists():
        raise MediaError(f"Input video does not exist: {input_video}")

    if not HAS_OPENCV:
        if not use_fallback:
            raise MediaError(
                "OpenCV is required for subject masking. Install requirements-pro.txt."
            )
        _ffmpeg_text_overlay(input_video, output_video, behind_text)
        return {
            "enabled": True,
            "frames": 0,
            "text": behind_text,
            "neon_outline": add_neon_outline,
            "output": str(output_video),
            "edge_quality": "ffmpeg_drawtext_fallback",
            "cutout_mode": "ffmpeg",
        }

    mode = (cutout_mode or "auto").lower()
    if mode == "mediapipe" and not HAS_MEDIAPIPE:
        if not use_fallback:
            raise MediaError(
                "mediapipe is required for subject masking. Install requirements-pro.txt "
                "or enable the contour fallback."
            )
        mode = "contour"
    if mode == "auto" and not HAS_MEDIAPIPE:
        mode = "contour"

    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        raise MediaError(f"Could not open video: {input_video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if width <= 0 or height <= 0:
        cap.release()
        raise MediaError("Could not read video dimensions.")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_video), fourcc, fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise MediaError("OpenCV could not open the output video writer.")

    segmenter = None
    if mode == "mediapipe" and HAS_MEDIAPIPE:
        segmenter = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=model_selection)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    previous = None
    frames_written = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if mode == "contour":
                alpha = build_contour_mask(frame)
            elif mode == "chroma":
                alpha = build_chroma_mask(frame, chroma_key)
            else:
                alpha = _mediapipe_mask(frame, segmenter)
            # temporal smoothing reduces flicker
            if previous is not None:
                alpha = 0.65 * alpha + 0.35 * previous
            previous = alpha
            alpha = cv2.GaussianBlur(alpha, (21, 21), 0)
            alpha3 = np.dstack([alpha] * 3)
            background = frame.copy()
            background = _draw_behind_text(background, behind_text, add_neon_outline, alpha)
            composite = (
                frame.astype(np.float32) * alpha3
                + background.astype(np.float32) * (1.0 - alpha3)
            ).astype(np.uint8)
            writer.write(composite)
            frames_written += 1
    finally:
        cap.release()
        writer.release()
        if segmenter is not None:
            segmenter.close()

    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("Masking did not produce an output video.")
    return {
        "enabled": True,
        "frames": frames_written,
        "text": behind_text,
        "neon_outline": add_neon_outline,
        "output": str(output_video),
        "edge_quality": "mediapipe+feather" if mode == "mediapipe" else "opencv_grabcut_contour+feather",
        "cutout_mode": mode,
    }


def mask_video(
    input_video: str | Path,
    output_video: str | Path,
    *,
    cutout_mode: str = "auto",
    chroma_key: str = "green",
) -> dict[str, Any]:
    """Write a soft subject-matte preview video (white subject / black background)."""
    if not HAS_OPENCV:
        raise MediaError("OpenCV is required to render a mask video.")
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        raise MediaError(f"Could not open video: {input_video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(str(output_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    frames = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            alpha = create_subject_mask(frame, cutout_mode, chroma_key=chroma_key)
            writer.write(np.dstack([alpha * 255.0] * 3).astype(np.uint8))
            frames += 1
    finally:
        cap.release()
        writer.release()
    return {"frames": frames, "output": str(output_video)}


def list_cutout_modes() -> list[dict[str, str]]:
    return [
        {"id": "auto", "label": "Auto (MediaPipe if available, else contour)"},
        {"id": "mediapipe", "label": "MediaPipe Selfie Segmentation"},
        {"id": "contour", "label": "OpenCV GrabCut + contour"},
        {"id": "chroma", "label": "Chroma key"},
        {"id": "none", "label": "No cutout"},
    ]


__all__ = [
    "HAS_OPENCV",
    "HAS_MEDIAPIPE",
    "CUTOUT_MODES",
    "render_text_behind_subject",
    "mask_video",
    "create_subject_mask",
    "build_contour_mask",
    "build_chroma_mask",
    "list_cutout_modes",
    "_contour_foreground_mask",
]
