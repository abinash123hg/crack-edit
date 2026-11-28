from __future__ import annotations

import array
import math
import subprocess
from pathlib import Path

from .media import MediaError, require_binary


def detect_beats(path: Path, duration: float, sample_rate: int = 11025) -> list[float]:
    """Estimate beat candidates from short-window RMS energy and positive energy flux."""
    require_binary("ffmpeg")
    command = [
        "ffmpeg", "-v", "error", "-i", str(path), "-t", str(min(duration, 30.0)),
        "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(command, capture_output=True, timeout=90, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise MediaError("Could not decode audio for beat analysis.") from exc

    pcm = array.array("h")
    pcm.frombytes(proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
    if not pcm:
        return []
    window = max(1, int(sample_rate * 0.05))
    energies: list[float] = []
    for start in range(0, len(pcm), window):
        chunk = pcm[start:start + window]
        if not chunk:
            continue
        mean_square = sum(float(x) * float(x) for x in chunk) / len(chunk)
        energies.append(math.sqrt(mean_square) / 32768.0)

    if len(energies) < 5:
        return []
    flux = [max(0.0, energies[i] - energies[i - 1]) for i in range(1, len(energies))]
    ordered = sorted(flux)
    median = ordered[len(ordered) // 2]
    mean = sum(flux) / len(flux)
    variance = sum((x - mean) ** 2 for x in flux) / len(flux)
    threshold = max(median * 1.8, mean + math.sqrt(variance) * 0.8, 0.006)

    candidates: list[float] = []
    last = -1.0
    for i, value in enumerate(flux):
        timestamp = (i + 1) * 0.05
        if value >= threshold and timestamp - last >= 0.28 and timestamp < duration:
            candidates.append(round(timestamp, 3))
            last = timestamp
    return candidates[:120]
