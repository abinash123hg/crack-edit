"""
AI Subject Masking / Cutout + Text Behind Subject
Uses MediaPipe Selfie Segmentation (lightweight) to isolate the person
and place glowing Red & Green kinetic typography behind them.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

try:
    import mediapipe as mp
    HAS_MEDIAPIPE = True
except ImportError:
    HAS_MEDIAPIPE = False


def render_text_behind_subject(
    input_video: str | Path,
    output_video: str | Path,
    behind_text: str = "UNSTOPPABLE",
    add_neon_outline: bool = True,
    model_selection: int = 1,
) -> dict[str, Any]:
    """
    Separates foreground subject, renders Red & Green glowing text behind them,
    and composites the crisp subject cutout back on top.

    Requires: mediapipe, opencv-python, numpy
    Install with: pip install mediapipe opencv-python-headless
    """
    if not HAS_MEDIAPIPE:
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

    frames_written = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = mp_selfie.process(rgb)
        mask = result.segmentation_mask

        # Smooth feathering so cutout edges never look jagged
        alpha = cv2.GaussianBlur(mask, (9, 9), 0)
        alpha_3c = np.dstack([alpha] * 3)

        # 1. Background Layer + Glowing Red/Green Kinetic Text
        bg_layer = frame.copy()
        font = cv2.FONT_HERSHEY_DUPLEX
        font_scale = max(0.8, w / 360.0)
        thickness = max(3, int(w / 140))
        text_size = cv2.getTextSize(behind_text, font, font_scale, thickness)[0]
        tx = (w - text_size[0]) // 2
        ty = int(h * 0.36)

        # Red & Green Chromatic Offset Glow (BGR order)
        cv2.putText(
            bg_layer, behind_text, (tx - 6, ty), font, font_scale,
            (60, 20, 255), thickness + 4, cv2.LINE_AA
        )  # Red-ish
        cv2.putText(
            bg_layer, behind_text, (tx + 6, ty), font, font_scale,
            (0, 255, 133), thickness + 4, cv2.LINE_AA
        )  # Green-ish
        cv2.putText(
            bg_layer, behind_text, (tx, ty), font, font_scale,
            (255, 255, 255), thickness, cv2.LINE_AA
        )

        # 2. Optional Neon Cutout Rim Light around Subject
        if add_neon_outline:
            binary_mask = (alpha > 0.5).astype(np.uint8) * 255
            edges = cv2.Canny(binary_mask, 100, 200)
            glow_edges = cv2.GaussianBlur(edges, (15, 15), 0)
            # Emerald green rim glow
            bg_layer[:, :, 1] = np.clip(
                bg_layer[:, :, 1].astype(np.float32) + glow_edges * 0.9, 0, 255
            ).astype(np.uint8)

        # 3. Composite Foreground Subject over Text
        composite = (frame.astype(np.float32) * alpha_3c + bg_layer.astype(np.float32) * (1.0 - alpha_3c)).astype(np.uint8)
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
    }
