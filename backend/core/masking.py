"""
AI Subject Masking / Cutout + Text Behind Subject
Improved edge quality: morphological cleanup + stronger feathering.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

try:
    import mediapipe as mp
    # Newer mediapipe wheels dropped the legacy `solutions` API; treat those as unavailable.
    HAS_MEDIAPIPE = hasattr(mp, "solutions")
except Exception:
    HAS_MEDIAPIPE = False


def render_text_behind_subject(
    input_video: str | Path,
    output_video: str | Path,
    behind_text: str = "UNSTOPPABLE",
    add_neon_outline: bool = True,
    model_selection: int = 1,
    use_fallback: bool = True,
) -> dict[str, Any]:
    """
    Isolates person with MediaPipe, draws chromatic text on background,
    composites subject on top with soft edges.
    """
    if not HAS_MEDIAPIPE:
        if use_fallback:
            # Use OpenCV contour-based fallback
            mask = _contour_foreground_mask(input_video)
            # Process video with the mask (simplified version)
            import cv2
            import numpy as np

            input_video = Path(input_video)
            output_video = Path(output_video)
            
            cap = cv2.VideoCapture(str(input_video))
            if not cap.isOpened():
                raise RuntimeError(f"Could not open video: {input_video}")
            
            # Get video dimensions
            ret, first_frame = cap.read()
            if ret:
                h, w = first_frame.shape[:2]
            else:
                h, w = 1080, 1920
            
            fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            out = cv2.VideoWriter(str(output_video), fourcc, fps, (w, h))
            
            # Read the mask dimensions
            mask_h, mask_w = mask.shape[:2]
            # Resize mask if needed
            if mask_h != h or mask_w != w:
                mask = cv2.resize(mask, (w, h))
            
            # Read font parameters from first frame
            font = cv2.FONT_HERSHEY_DUPLEX
            font_scale = max(0.8, w / 360.0)
            thickness = max(3, int(w / 140))
            text_size = cv2.getTextSize(behind_text, font, font_scale, thickness)[0]
            tx = (w - text_size[0]) // 2
            ty = int(h * 0.36)
            
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break
                
                alpha_3c = np.dstack([mask] * 3)
                bg_layer = frame.copy()
                
                cv2.putText(bg_layer, behind_text, (tx - 6, ty), font, font_scale, (60, 20, 255), thickness + 4, cv2.LINE_AA)
                cv2.putText(bg_layer, behind_text, (tx + 6, ty), font, font_scale, (0, 255, 133), thickness + 4, cv2.LINE_AA)
                cv2.putText(bg_layer, behind_text, (tx, ty), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
                
                if add_neon_outline:
                    edges = cv2.Canny((mask > 0.5).astype(np.uint8) * 255, 80, 180)
                    glow_edges = cv2.GaussianBlur(edges, (21, 21), 0)
                    bg_layer[:, :, 1] = np.clip(
                        bg_layer[:, :, 1].astype(np.float32) + glow_edges * 0.85, 0, 255
                    ).astype(np.uint8)
                
                composite = (
                    frame.astype(np.float32) * alpha_3c
                    + bg_layer.astype(np.float32) * (1.0 - alpha_3c)
                ).astype(np.uint8)
                out.write(composite)
            
            cap.release()
            out.release()
            
            return {
                "enabled": True,
                "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap.get(cv2.CAP_PROP_FRAME_COUNT) > 0 else 0,
                "text": behind_text,
                "neon_outline": add_neon_outline,
                "output": str(output_video),
                "edge_quality": "contour_based_opencv_fallback",
            }
        else:
            raise RuntimeError(
                "mediapipe is required for subject masking. "
                "Run: pip install mediapipe opencv-python-headless"
            )

    input_video = Path(input_video)
    output_video = Path(output_video)

    mp_selfie = mp.solutions.selfie_segmentation.SelfieSegmentation(
        model_selection=model_selection
    )
    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {input_video}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(str(output_video), fourcc, fps, (w, h))

    # Morphological kernel for edge cleanup (reduces speckles)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    frames_written = 0
    prev_alpha = None

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = mp_selfie.process(rgb)
        mask = result.segmentation_mask.astype(np.float32)

        # Binary-ish cleanup then soft feather
        binary = (mask > 0.45).astype(np.uint8)
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        alpha = cv2.GaussianBlur(binary.astype(np.float32), (21, 21), 0)

        # Light temporal blend with previous frame to reduce flicker
        if prev_alpha is not None:
            alpha = 0.65 * alpha + 0.35 * prev_alpha
        prev_alpha = alpha.copy()

        alpha_3c = np.dstack([alpha] * 3)

        bg_layer = frame.copy()
        font = cv2.FONT_HERSHEY_DUPLEX
        font_scale = max(0.8, w / 360.0)
        thickness = max(3, int(w / 140))
        text_size = cv2.getTextSize(behind_text, font, font_scale, thickness)[0]
        tx = (w - text_size[0]) // 2
        ty = int(h * 0.36)

        cv2.putText(bg_layer, behind_text, (tx - 6, ty), font, font_scale, (60, 20, 255), thickness + 4, cv2.LINE_AA)
        cv2.putText(bg_layer, behind_text, (tx + 6, ty), font, font_scale, (0, 255, 133), thickness + 4, cv2.LINE_AA)
        cv2.putText(bg_layer, behind_text, (tx, ty), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)

        if add_neon_outline:
            edges = cv2.Canny((alpha > 0.5).astype(np.uint8) * 255, 80, 180)
            glow_edges = cv2.GaussianBlur(edges, (21, 21), 0)
            bg_layer[:, :, 1] = np.clip(
                bg_layer[:, :, 1].astype(np.float32) + glow_edges * 0.85, 0, 255
            ).astype(np.uint8)

        composite = (
            frame.astype(np.float32) * alpha_3c
            + bg_layer.astype(np.float32) * (1.0 - alpha_3c)
        ).astype(np.uint8)
        out.write(composite)
        frames_written += 1

    cap.release()
    out.release()
    mp_selfie.close()

    return {
        "enabled": True,
        "frames": frames_written,
        "text": behind_text,
        "neon_outline": add_neon_outline,
        "output": str(output_video),
        "edge_quality": "morph_close_open + temporal_blend + large_feather",
    }
# --- Lightweight contour-based foreground mask fallback ---
def _contour_foreground_mask(input_video: str | Path) -> np.ndarray:
    """Generate a foreground mask using OpenCV contour detection.

    Uses the first frame's largest contour as the subject mask.
    Falls back to a black mask if no contours found.
    Returns a float32 array (0.0=background, 1.0=foreground).
    """
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        return np.zeros((1080, 1920), dtype=np.float32)
    ret, frame = cap.read()
    if not ret:
        cap.release()
        return np.zeros((1080, 1920), dtype=np.float32)
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY, 11, 2)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        cap.release()
        return np.zeros((h, w), dtype=np.float32)
    largest = max(contours, key=cv2.contourArea)
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(mask, [largest], -1, 255, -1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.GaussianBlur(mask, (21, 21), 0).astype(np.float32) / 255.0
    cap.release()
    return mask
