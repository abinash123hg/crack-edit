from __future__ import annotations

import array
import math
import statistics
import subprocess
from pathlib import Path

from .media import MediaError, require_binary


def analyze_beats(path: Path, duration: float, sample_rate: int = 11025) -> dict:
    """Estimate beat candidates, BPM and confidence from decoded audio energy."""
    require_binary("ffmpeg")
    command = [
        "ffmpeg", "-v", "error", "-i", str(path), "-t", str(min(duration, 60.0)),
        "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(command, capture_output=True, timeout=120, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise MediaError("Could not decode audio for beat analysis.") from exc

    pcm = array.array("h")
    pcm.frombytes(proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
    if not pcm:
        return {"beats": [], "bpm": None, "confidence": 0.0}
    window_seconds = 0.05
    window = max(1, int(sample_rate * window_seconds))
    energies = []
    for start in range(0, len(pcm), window):
        chunk = pcm[start:start + window]
        if chunk:
            energies.append(math.sqrt(sum(float(x) ** 2 for x in chunk) / len(chunk)) / 32768.0)
    if len(energies) < 5:
        return {"beats": [], "bpm": None, "confidence": 0.0}

    flux = [max(0.0, energies[i] - energies[i - 1]) for i in range(1, len(energies))]
    ordered = sorted(flux)
    median = ordered[len(ordered) // 2]
    mean = sum(flux) / len(flux)
    variance = sum((x - mean) ** 2 for x in flux) / len(flux)
    threshold = max(median * 1.8, mean + math.sqrt(variance) * 0.8, 0.006)

    candidates = []
    last = -1.0
    for i, value in enumerate(flux):
        timestamp = (i + 1) * window_seconds
        if value >= threshold and timestamp - last >= 0.28 and timestamp < duration:
            candidates.append(round(timestamp, 3))
            last = timestamp
    intervals = [
        b - a for a, b in zip(candidates, candidates[1:])
        if 0.30 <= b - a <= 1.50
    ]
    bpm = None
    confidence = 0.0
    if len(intervals) >= 3:
        interval = statistics.median(intervals)
        bpm = round(60.0 / interval)
        while bpm < 60:
            bpm *= 2
        while bpm > 180:
            bpm /= 2
        bpm = int(round(bpm))
        spread = statistics.pstdev(intervals) if len(intervals) > 1 else 0.0
        confidence = round(max(0.0, min(1.0, 1.0 - spread / max(interval, 0.01))), 2)
    # Late-feel correction: shift onset markers slightly earlier (default -35 ms)
    lead_ms = -35.0
    lead_s = lead_ms / 1000.0
    shifted = [round(max(0.0, b + lead_s), 3) for b in candidates[:240]]
    return {
        "beats": shifted,
        "bpm": bpm,
        "confidence": confidence,
        "lead_ms": lead_ms,
    }


def detect_beats(path: Path, duration: float, sample_rate: int = 11025) -> list[float]:
    """Backward-compatible beat-marker API."""
    return analyze_beats(path, duration, sample_rate)["beats"]
