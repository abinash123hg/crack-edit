"""Audio engine for CRACK EDIT.

* analyze_beats        - onsets, bass hits (<150 Hz), drop scores, tempo
                         (librosa when installed, numpy otherwise, pure Python as last resort)
* apply_sidechain_ducking - music ducks under voice / dialogue (real ffmpeg sidechain)
* add_micro_sfx        - synthesises whoosh / sub-drop impact / riser / shutter and mixes them in
* measure_loudness / normalize_loudness - two-pass -14 LUFS, -1 dBTP, LRA control
"""
from __future__ import annotations

import json
import math
import re
import statistics
import subprocess
import wave
from array import array
from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, require_binary

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:  # pragma: no cover - numpy is a base dependency
    np = None  # type: ignore
    HAS_NUMPY = False

# Optional: librosa for beat + bass detection.  The numpy implementation below
# is always available as a native fallback.
try:
    import librosa
    HAS_LIBROSA = True
except Exception:  # pragma: no cover
    librosa = None  # type: ignore[assignment]
    HAS_LIBROSA = False

# Optimized defaults (quality pass)
# Previous -35 ms was often too early and felt off-beat.
# Adaptive lead is applied later based on BPM when possible.
LEAD_MS = -22.0
N_FFT = 2048              # higher frequency resolution for cleaner onsets
HOP = 128                 # denser temporal sampling (was 256)
BASS_LOW_HZ = 20.0
BASS_HIGH_HZ = 150.0
ONSET_THRESHOLD_DEFAULT = 1.35   # stricter → fewer false positives
GRID_INLIER_TOLERANCE = 0.025    # tighter 25 ms grid tolerance
