"""Per-clip visual analysis and smart shot-window selection.

The Quick Edit pipeline used to keep the first ``duration`` seconds of every
clip.  That throws away the best part of most footage: the action usually
starts a beat or two in, and the opening frame is often a hand or a blur.

This module samples a clip with OpenCV (CPU-only, no model download) and scores
candidate windows on:

* **motion energy** – mean absolute difference between sampled frames,
* **sharpness** – Laplacian variance (focus / detail),
* **face presence** – Haar cascade hit ratio,
* **subject centrality** – how close the dominant subject is to frame centre,
* **interestingness** – a style-weighted blend of the above.

``select_best_window`` then returns the best 1.2–2.8 s window instead of the
clip start, and ``plan_shot_selection`` applies that to a batch of clips while
respecting the combined-duration budget.

Everything degrades gracefully: without OpenCV, or when a file cannot be
decoded, the full clip is returned with ``method="fallback"`` so callers never
need a second code path.
"""
from __future__ import annotations

import math
import statistics
import subprocess
from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, probe

try:  # optional dependency, same policy as reframe.py
    import cv2
    HAS_OPENCV = True
except ImportError:  # pragma: no cover - depends on the install
    cv2 = None  # type: ignore
    HAS_OPENCV = False

MIN_WINDOW = 1.0
MAX_WINDOW = 2.8
DEFAULT_SAMPLES = 28          # denser sampling (was 14) → better action peaks
