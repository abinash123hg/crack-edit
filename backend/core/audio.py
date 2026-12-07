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

LEAD_MS = -35.0          # cuts are placed slightly before the transient so the hit lands on the frame
N_FFT = 1024
HOP = 256
BASS_LOW_HZ = 20.0
BASS_HIGH_HZ = 150.0
ONSET_THRESHOLD_DEFAULT = 1.15
GRID_INLIER_TOLERANCE = 0.03   # 30 ms: frame-accurate at 30 fps


def clamp_threshold(value: Any) -> float:
    """Keep an onset threshold usable instead of silently overriding it."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ONSET_THRESHOLD_DEFAULT
    if not math.isfinite(number):
        return ONSET_THRESHOLD_DEFAULT
    return max(0.4, min(4.0, number))


# ---------------------------------------------------------------------------
# Drop detection + energy-delta onset picker
# ---------------------------------------------------------------------------

def _rms(values: list[float]) -> float:
    """Root-mean-square of a list of floats."""
    if not values:
        return 0.0
    return math.sqrt(sum(v * v for v in values) / len(values))


def detect_drops(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 22050,
    rms_gap: float = 0.15,
    rms_factor: float = 2.5,
    window_ms: int = 1000,
    min_gap_between: float = 3.0,
) -> list[float]:
    """Detect up to two 'drops': largest sustained RMS jumps.

    Returns a sorted list of up to 2 timestamps.  The second drop must be at
    least ``min_gap_between`` seconds after the first.
    """
    samples, sr = _decode_pcm_mono(path, sample_rate=sample_rate, max_seconds=duration)
    duration = min(float(duration), len(samples) / sr) if samples else float(duration)
    if duration < 1.0:
        return []
    win_size = max(1, int(sr * window_ms / 1000.0))
    step = max(1, int(sr * rms_gap))
    rms_vals: list[float] = []
    for i in range(0, len(samples) - win_size, step):
        chunk = samples[i : i + win_size]
        rms_vals.append(_rms([x for x in chunk]))
    if len(rms_vals) < 3:
        return []
    candidates: list[tuple[float, float]] = []
    for i in range(1, len(rms_vals)):
        earlier = rms_vals[:i]
        if not earlier:
            continue
        median_earlier = _rms(earlier)
        if median_earlier > 0 and rms_vals[i] >= rms_factor * median_earlier:
            strength = rms_vals[i] / median_earlier
            t = round((i * step + win_size / 2.0) / sr, 3)
            candidates.append((t, strength))
    if not candidates:
        return []
    candidates.sort(key=lambda item: -item[1])
    selected: list[float] = []
    for t, _strength in candidates:
        if all(abs(t - existing) >= min_gap_between for existing in selected):
            selected.append(t)
            if len(selected) >= 2:
                break
    return sorted(selected)


def detect_drop(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 22050,
    rms_gap: float = 0.15,
    rms_factor: float = 2.5,
    window_ms: int = 1000,
) -> float | None:
    """Backward-compatible single-drop detector."""
    drops = detect_drops(
        path, duration, sample_rate=sample_rate, rms_gap=rms_gap,
        rms_factor=rms_factor, window_ms=window_ms,
    )
    return drops[0] if drops else None


def detect_onsets_energy_delta(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 22050,
    gap: float = 0.15,
) -> list[float]:
    """Detect onsets using an energy-delta peak picker (min gap 0.15s)."""
    samples, sr = _decode_pcm_mono(path, sample_rate=sample_rate, max_seconds=duration)
    duration = min(float(duration), len(samples) / sr) if samples else float(duration)
    if duration < gap:
        return []
    frame = max(1, int(sr * 0.02))
    energies: list[float] = []
    for i in range(0, len(samples) - frame, frame):
        chunk = samples[i : i + frame]
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        energies.append(rms)
    if len(energies) < 3:
        return []
    out: list[float] = []
    last = -1e9
    for i in range(1, len(energies)):
        background = energies[:i]
        if not background:
            continue
        bg_mean = sum(background) / len(background)
        delta = energies[i] - bg_mean
        if delta > max(gap, 0.05) and energies[i] > energies[i - 1]:
            t = i * frame / sr
            if t - last >= gap:
                out.append(round(t, 3))
                last = t
    return out


# ---------------------------------------------------------------------------
# Decoding / analysis helpers
# ---------------------------------------------------------------------------

def _decode_pcm_mono(path: Path, sample_rate: int = 11025, max_seconds: int = 60) -> tuple[list[float], int]:
    """Decode audio to mono PCM samples using ffmpeg."""
    if max_seconds and max_seconds > 0:
        trim = ["-t", f"{float(max_seconds):.3f}"]
    else:
        trim = []
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        *trim, "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0:
            detail = (proc.stderr or b"").decode("utf-8", "replace").strip()[-400:]
            raise MediaError(f"ffmpeg audio decode failed: {detail}")
    except subprocess.TimeoutExpired as exc:
        raise MediaError("ffmpeg audio decode timed out") from exc
    raw = proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)]
    pcm = array("h", raw)
    return [x / 32768.0 for x in pcm], sample_rate


def _spectral_flux_onsets(pcm: Sequence[float], sample_rate: int, threshold: float = 0.05) -> list[float]:
    """Detect onsets using spectral flux with adaptive thresholding."""
    if not HAS_NUMPY:
        return _energy_onsets_fallback(pcm, sample_rate, threshold)
    arr = np.asarray(pcm, dtype=np.float32)
    n = len(arr)
    if n < 256:
        return []
    frame_size = max(64, int(sample_rate * 0.046))
    hop_size = max(32, int(sample_rate * 0.011))
    if n <= frame_size:
        return []
    window = np.hanning(frame_size).astype(np.float32)
    n_frames = 1 + (n - frame_size) // hop_size
    if n_frames < 3:
        return []
    # FFT magnitudes per frame
    frames = np.lib.stride_tricks.as_strided(
        arr, shape=(n_frames, frame_size),
        strides=(arr.strides[0] * hop_size, arr.strides[0]), writeable=False,
    )
    magnitudes = np.abs(np.fft.rfft(frames * window, axis=1))
    flux = np.zeros(n_frames, dtype=np.float32)
    diff = np.diff(magnitudes, axis=0)
    flux[1:] = np.maximum(diff, 0.0).sum(axis=1)
    if not np.any(flux):
        return []
    median = float(np.median(flux))
    spread = float(np.std(flux))
    # The caller's ``threshold`` is a real multiplier; the old ``max(threshold,
    # 1.15)`` floor silently ignored every value below 1.15.
    adaptive = median + clamp_threshold(threshold) * max(spread, 1e-6)
    times: list[float] = []
    last = -1e9
    min_gap = 0.12
    for i in range(1, len(flux) - 1):
        if flux[i] < adaptive:
            continue
        if not (flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]):
            continue
        t = (i * hop_size + frame_size * 0.5) / sample_rate
        if t - last < min_gap:
            continue
        times.append(round(t, 3))
        last = t
    return times


def _energy_onsets_fallback(pcm: Sequence[float], sample_rate: int, threshold: float = 0.05) -> list[float]:
    """Pure-python onset fallback used only when numpy is unavailable."""
    if not pcm:
        return []
    frame = max(1, int(sample_rate * 0.02))
    energies: list[float] = []
    for i in range(0, len(pcm) - frame, frame):
        chunk = pcm[i:i + frame]
        energies.append(sum(abs(x) for x in chunk) / len(chunk))
    if len(energies) < 3:
        return []
    mean = sum(energies) / len(energies)
    variance = sum((e - mean) ** 2 for e in energies) / len(energies)
    std = math.sqrt(variance)
    out: list[float] = []
    last = -1e9
    for i in range(1, len(energies) - 1):
        if energies[i] > mean + max(threshold, 1.0) * std and energies[i] > energies[i - 1]:
            t = i * frame / sample_rate
            if t - last >= 0.12:
                out.append(round(t, 3))
                last = t
    return out


def _bass_energy_timestamps(pcm: Sequence[float], sample_rate: int, threshold: float = 0.3) -> list[float]:
    """Detect bass-hit timestamps from below-150 Hz energy."""
    if not HAS_NUMPY:
        return _energy_onsets_fallback(pcm, sample_rate, max(threshold, 0.8))
    arr = np.asarray(pcm, dtype=np.float32)
    n = len(arr)
    if n < sample_rate // 2:
        return []
    spectrum = np.fft.rfft(arr)
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)
    spectrum[freqs > 150.0] = 0.0
    low = np.fft.irfft(spectrum, n=n)
    env = np.abs(low)
    win = max(3, int(sample_rate / 150.0))
    env = np.convolve(env, np.ones(win, dtype=np.float32) / win, mode="same")
    median = float(np.median(env))
    high = float(np.percentile(env, 95))
    if high <= median:
        return []
    cutoff = median + max(0.05, threshold) * (high - median)
    min_gap = int(0.18 * sample_rate)
    peaks: list[float] = []
    last = -min_gap
    for i in range(1, len(env) - 1):
        if env[i] < cutoff or i - last < min_gap:
            continue
        if env[i] >= env[i - 1] and env[i] > env[i + 1]:
            peaks.append(round(i / sample_rate, 3))
            last = i
    return peaks


def _tempo_from_beats(beats: Sequence[float]) -> float | None:
    intervals = [
        beats[i + 1] - beats[i]
        for i in range(len(beats) - 1)
        if 0.20 <= beats[i + 1] - beats[i] <= 2.0
    ]
    if len(intervals) < 2:
        return None
    median = statistics.median(intervals)
    if median <= 0:
        return None
    bpm = 60.0 / median
    while bpm < 60.0:
        bpm *= 2.0
    while bpm > 180.0:
        bpm /= 2.0
    return float(round(bpm))


def apply_lead(beats: Sequence[float], lead_ms: float = LEAD_MS) -> list[float]:
    """Shift beats so a cut lands on the frame where the transient is audible."""
    lead_s = float(lead_ms) / 1000.0
    return [round(max(0.0, float(beat) + lead_s), 3) for beat in beats]


def _grid_distance(value: float, phase: float, step: float) -> float:
    residual = (value - phase) % step
    return min(residual, step - residual)


def _lock_phase(points: Sequence[float], step: float, tolerance: float) -> float:
    """Pick the phase that puts the most anchors on the grid."""
    best_phase, best_score = 0.0, -1
    for candidate in list(points)[:16]:
        phase = float(candidate) % step
        score = sum(
            1 for point in points
            if _grid_distance(float(point), phase, step) <= tolerance
        )
        if score > best_score:
            best_phase, best_score = phase, score
    return round(best_phase, 3)


def _refine_grid(
    points: Sequence[float], step: float, phase: float, tolerance: float
) -> tuple[float, float]:
    """Least-squares fit of step/phase over the anchors that agree with it.

    A median interval is quantised to the detector's frame hop (11 ms here),
    which costs ~2 BPM on an 8 s clip and pushes the last cut most of a beat
    off.  Fitting over every inlier recovers the real tempo.
    """
    inliers = [
        float(point) for point in points
        if _grid_distance(float(point), phase, step) <= tolerance
    ]
    if len(inliers) < 3:
        return step, phase
    indices = [round((point - phase) / step) for point in inliers]
    count = len(inliers)
    mean_x = sum(indices) / count
    mean_y = sum(inliers) / count
    denominator = sum((index - mean_x) ** 2 for index in indices)
    if denominator <= 0:
        return step, phase
    slope = sum(
        (index - mean_x) * (point - mean_y)
        for index, point in zip(indices, inliers)
    ) / denominator
    if not (0.5 * step <= slope <= 1.5 * step):
        return step, phase
    intercept = mean_y - slope * mean_x
    return slope, max(0.0, intercept)


def build_beat_grid(
    beats: Sequence[float],
    duration: float,
    *,
    bpm: float | None = None,
    tolerance: float = GRID_INLIER_TOLERANCE,
    anchors: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Quantise detected beats into a uniform tempo grid (BPM + phase).

    Raw onsets drift with the arrangement, so a cut snapped to an onset can sit
    up to a 16th note away from the beat the viewer hears.  This grid keeps the
    measured tempo, anchors its phase on the first beat and reports how much of
    the track actually agrees with it.
    """
    duration = max(0.1, float(duration))
    points = sorted({
        round(float(beat), 3)
        for beat in beats
        if 0.0 <= float(beat) <= duration + 1e-6
    })
    intervals = [
        b - a for a, b in zip(points, points[1:]) if 0.2 <= b - a <= 2.0
    ]
    # Bass hits are the kick; on a four-on-the-floor track they are far more
    # reliable than a full-band onset list that also contains hats and fills.
    anchor_points = sorted({
        round(float(anchor), 3)
        for anchor in (anchors or [])
        if 0.0 <= float(anchor) <= duration + 1e-6
    })
    fit_points = anchor_points if len(anchor_points) >= 3 else points

    def _regular_step(values: Sequence[float]) -> float:
        gaps = [
            b - a for a, b in zip(values, values[1:]) if 0.2 <= b - a <= 2.0
        ]
        if not gaps:
            return 0.0
        median_gap = statistics.median(gaps)
        if len(values) >= 3 and median_gap > 0 and statistics.pstdev(gaps) <= 0.25 * median_gap:
            # Exact slope across all anchors: no hop quantisation error.
            return (float(values[-1]) - float(values[0])) / (len(values) - 1)
        return median_gap

    if bpm and float(bpm) > 0:
        step = 60.0 / float(bpm)
    else:
        candidates = [
            candidate for candidate in (
                _regular_step(anchor_points), _regular_step(points)
            ) if candidate > 0
        ]
        if not candidates:
            step = 0.0
        else:
            def _coverage(candidate: float) -> tuple[int, float]:
                phase = _lock_phase(fit_points or points, candidate, tolerance)
                hits = sum(
                    1 for point in fit_points or points
                    if _grid_distance(float(point), phase, candidate) <= tolerance
                )
                # More beats explained wins; on a tie the finer grid wins, so a
                # half-time kick pattern does not halve the edit's tempo.
                return (hits, -candidate)

            step = max(candidates, key=_coverage)
    empty = {
        "bpm": None, "phase": 0.0, "step": 0.0, "beats": [], "downbeats": [],
        "bars": 0, "confidence": 0.0, "variation": 0.0, "source": "none",
        "duration": round(duration, 3),
    }
    if step <= 0:
        return empty

    tempo = 60.0 / step
    while tempo < 60.0:
        tempo *= 2.0
    while tempo > 180.0:
        tempo /= 2.0
    step = 60.0 / tempo
    phase = _lock_phase(fit_points, step, tolerance) if fit_points else 0.0
    step, phase = _refine_grid(fit_points, step, phase, tolerance)
    bpm_value = int(round(60.0 / step))

    count = int(math.floor((duration - phase) / step + 1e-6)) + 1
    grid: list[float] = [
        round(phase + index * step, 3) for index in range(max(0, count))
    ]

    evidence = sorted(set(points) | set(anchor_points))
    if evidence and grid:
        inliers = sum(
            1 for beat in evidence
            if min(abs(beat - point) for point in grid) <= tolerance
        )
        inlier_ratio = inliers / len(evidence)
    else:
        inlier_ratio = 0.0
    if len(intervals) >= 2 and statistics.median(intervals) > 0:
        stability = max(
            0.0,
            min(1.0, 1.0 - statistics.pstdev(intervals) / statistics.median(intervals)),
        )
    else:
        stability = 1.0 if points else 0.0
    confidence = round(0.6 * inlier_ratio + 0.4 * stability, 2)
    variation = round(
        statistics.pstdev(intervals) / step, 3
    ) if len(intervals) >= 2 else 0.0
    downbeats = grid[::4]
    return {
        "bpm": bpm_value,
        "phase": phase,
        "step": round(step, 4),
        "beats": grid,
        "downbeats": downbeats,
        "bars": len(downbeats),
        "confidence": confidence,
        "variation": variation,
        "source": "detected",
        "duration": round(duration, 3),
    }


def select_cut_points(
    beats: Sequence[float],
    bass_hits: Sequence[float] | None = None,
    *,
    duration: float,
    target_seconds: float = 1.667,  # 15 s / 9 shots
    min_gap: float = 1.35,
    max_gap: float = 2.45,
    max_points: int = 9,
    drop_times: Sequence[float] | None = None,
) -> list[float]:
    """Pick the strongest beats to cut on for a tight ~15 s edit.

    A phonk/hard-beat track has a kick on almost every beat, so cutting on all
    of them produces a 0.4 s per-shot strobe instead of a controlled velocity
    edit.  This walks the timeline at roughly ``target_seconds`` and, for each
    slot, keeps the *strongest* nearby beat: bass hits (the kick) win, and a
    beat that sits on a drop gets a large bonus.  The returned points are the
    cuts for a ``max_points``-clip edit; the last point is the timeline end.

    With no beats at all it falls back to evenly spaced points so a music-less
    long video still gets a tight, cut-driven timeline.
    """
    duration = max(0.1, float(duration))
    hits = sorted({
        round(float(value), 3)
        for value in (bass_hits or [])
        if 0.0 < float(value) <= duration
    })
    grid_points = sorted({
        round(float(value), 3)
        for value in (beats or [])
        if 0.0 < float(value) <= duration
    })
    candidates = sorted(set(grid_points) | set(hits))
    drops = sorted(
        float(value) for value in (drop_times or []) if 0.0 < float(value) <= duration
    )

    def strength(point: float) -> float:
        value = 2.0 if any(abs(point - hit) <= 0.07 for hit in hits) else 0.0
        value += 3.0 if any(abs(point - drop) <= 0.10 for drop in drops) else 0.0
        return value

    if not candidates:
        points: list[float] = []
        cursor = 1.3
        while len(points) < max_points and cursor <= duration + 1e-6:
            points.append(round(cursor, 3))
            cursor += target_seconds
        return points

    points = []
    previous = 0.0
    first = True
    while len(points) < max_points:
        # The opening shot must break inside the 1.5 s retention deadline.
        low, high = (0.9, min(1.5, duration)) if first else (previous + min_gap, previous + max_gap)
        if first:
            want = 1.3
        else:
            # Track the absolute ideal so nine cuts land near 15 s instead of
            # drifting short on a dense grid.
            want = (len(points) + 1) * target_seconds
        if low > duration + 1e-6:
            break
        # A drop just below the minimum gap is still worth cutting on: it is
        # the most powerful moment in a phonk track, so let it into the window.
        for drop in drops:
            if previous + 0.8 < drop <= min(high, duration) + 1e-6:
                low = min(low, drop)
        window = [c for c in candidates if low - 1e-6 <= c <= min(high, duration) + 1e-6]
        if window:
            chosen = max(window, key=lambda p: (strength(p), -abs(p - want)))
        else:
            if want > duration + 1e-6:
                break
            nearest = min(candidates, key=lambda c: abs(c - want))
            chosen = nearest if abs(nearest - want) <= 0.6 and nearest > previous + 0.3 else round(want, 3)
        points.append(round(min(chosen, duration), 3))
        previous = points[-1]
        first = False
        if previous >= duration - 0.2:
            break
    return points


def analyze_beats(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 22050,
    use_librosa: bool | None = None,
) -> dict[str, Any]:
    """Detect onsets, BPM and bass-hit timestamps from a clip.

    librosa is used when installed; otherwise a numpy spectral-flux +
    low-band-energy detector produces the same result shape.
    """
    samples, sr = _decode_pcm_mono(path, sample_rate=sample_rate, max_seconds=duration)
    duration = min(float(duration), len(samples) / sr) if samples else float(duration)

    if (use_librosa if use_librosa is not None else HAS_LIBROSA):
        try:
            import librosa

            # Prefer librosa's decoder, but fall back to the already-decoded PCM
            # (soundfile cannot read some M4A/AAC files reliably).
            try:
                y, sr2 = librosa.load(str(path), sr=sample_rate, mono=True)
            except Exception:
                y = np.asarray(samples, dtype=np.float32) if HAS_NUMPY else samples
                sr2 = sample_rate
            if HAS_NUMPY:
                y = np.asarray(y, dtype=np.float32)
            if len(y) == 0:
                raise MediaError("Empty audio stream")

            tempo, beats_frames = librosa.beat.beat_track(y=y, sr=sr2)
            beats = librosa.frames_to_time(np.asarray(beats_frames), sr=sr2).tolist()
            beats = sorted({round(min(float(b), duration), 3) for b in beats})
            if len(beats) < 2:
                # A sustained tone or sparse track can defeat beat_track; use
                # the spectral-flux onset grid instead so the shape is stable.
                beats = _spectral_flux_onsets(
                    y.tolist() if HAS_NUMPY else list(y), sr2
                )
            bass_hits = _bass_energy_timestamps(
                y.tolist() if HAS_NUMPY else list(y), sr2
            )
            tempo_value = float(np.atleast_1d(tempo)[0]) if HAS_NUMPY else float(tempo)
            bpm = int(round(tempo_value)) if tempo_value > 0 else _tempo_from_beats(beats)
            if bpm is None:
                bpm = _tempo_from_beats(beats)
            beats = apply_lead(beats, LEAD_MS)
            bass_hits = apply_lead(
                [b for b in bass_hits if b <= duration], LEAD_MS
            )
            grid = build_beat_grid(
                beats, duration, bpm=bpm, anchors=bass_hits
            )
            if grid["bpm"] is not None:
                bpm = grid["bpm"]
            filtered_bass = [b for b in bass_hits if b <= duration]
            quantized = [round(float(v), 3) for v in grid.get("beats") or []]
            # Drops give phonk/hard-beat edits their punch; surface them here so
            # the planner and the UI can cut on them without a second decode.
            drops = detect_drops(path, duration)
            return {
                "beats": beats,
                "bpm": bpm,
                "confidence": grid["confidence"],
                "bass_hits": filtered_bass,
                "drops": drops,
                "quantized": quantized,
                "strong_beats": select_cut_points(
                    quantized or beats, filtered_bass,
                    duration=duration, drop_times=drops,
                ),
                "method": "librosa",
                "lead_ms": LEAD_MS,
                "duration": round(duration, 3),
                "grid": grid,
                "grid_bpm": grid["bpm"],
            }
        except Exception as exc:  # pragma: no cover - depends on optional lib
            print(f"Librosa analysis failed ({exc}), using numpy fallback")

    onset_times = _spectral_flux_onsets(samples, sr)
    bass_hit_times = apply_lead(_bass_energy_timestamps(samples, sr), LEAD_MS)
    shifted = apply_lead(onset_times, LEAD_MS)
    bpm = _tempo_from_beats(shifted)
    grid = build_beat_grid(shifted, duration, bpm=bpm, anchors=bass_hit_times)
    if grid["bpm"] is not None:
        bpm = grid["bpm"]
    quantized = [round(float(v), 3) for v in grid.get("beats") or []]
    drops = detect_drops(path, duration)
    return {
        "beats": shifted,
        "bpm": bpm,
        "confidence": grid["confidence"],
        "bass_hits": bass_hit_times,
        "drops": drops,
        "quantized": quantized,
        "strong_beats": select_cut_points(
            quantized or shifted, bass_hit_times,
            duration=duration, drop_times=drops,
        ),
        "method": "numpy-fallback",
        "lead_ms": LEAD_MS,
        "duration": round(duration, 3),
        "grid": grid,
        "grid_bpm": grid["bpm"],
    }


# ---------------------------------------------------------------------------
# Sidechain ducking
# ---------------------------------------------------------------------------

def _duck_music_level(music_rms: float, speech_rms: float, floor: float = 0.1, ceiling: float = 0.5) -> float:
    """Compute a ducking reduction factor given RMS levels."""
    ratio = speech_rms / max(music_rms, 1e-6)
    if ratio > 2.0:
        return ceiling
    if ratio < 0.5:
        return floor
    t = (ratio - 0.5) / 1.5
    return floor + t * (ceiling - floor)


def _probe_duration(path: Path) -> float:
    try:
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=noprint_wrappers=1:nokey=1", str(path)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return float(result.stdout.strip() or 0.0)
    except Exception:
        return 0.0


def _has_audio_stream(path: Path) -> bool:
    try:
        cmd = ["ffprobe", "-v", "error", "-select_streams", "a",
               "-show_entries", "stream=index", "-of", "csv=p=0", str(path)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return bool(result.stdout.strip())
    except Exception:
        return False


def _track_rms(path: Path, duration: float) -> float:
    if not HAS_NUMPY:
        return 0.0
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(path),
        "-t", f"{max(duration, 0.1):.3f}",
        "-vn", "-ac", "1", "-ar", "44100", "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 0.0
    if proc.returncode != 0:
        return 0.0
    pcm = array("h", proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
    if not pcm:
        return 0.0
    samples = np.asarray(pcm, dtype=np.float32) / 32768.0
    return float(np.sqrt(np.mean(samples ** 2)))


def apply_sidechain_ducking(
    rendered_video: Path,
    source_video: Path,
    voiceover: Path | None,
    music: Path | None,
    *,
    duck_floor: float = 0.2,
    duck_ceiling: float = 0.5,
) -> dict[str, Any]:
    """Replace the render's audio with a voice/music mix; video is stream-copied."""
    require_binary("ffmpeg")
    rendered_video = Path(rendered_video)
    duration = max(_probe_duration(rendered_video), 0.1)
    music_rms = _track_rms(music, duration) if music else 0.0
    voice_rms = _track_rms(voiceover, duration) if voiceover else 0.0
    duck_factor = _duck_music_level(music_rms, voice_rms, floor=duck_floor, ceiling=duck_ceiling)

    inputs = ["-i", str(rendered_video)]
    filters: list[str] = []
    next_index = 1
    music_label = None
    voice_label = None
    if music:
        inputs += ["-i", str(music)]
        music_label = f"{next_index}:a"
        next_index += 1
    if voiceover:
        inputs += ["-i", str(voiceover)]
        voice_label = f"{next_index}:a"

    if music_label and voice_label:
        gain = max(0.02, duck_factor)
        filters.append(
            f"[{music_label}]volume={gain:.4f}[musicbed];"
            f"[musicbed][{voice_label}]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=320[ducked];"
            f"[ducked][{voice_label}]amix=inputs=2:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]"
        )
    elif music_label:
        filters.append(
            f"[{music_label}]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]"
        )
    elif voice_label:
        filters.append(
            f"[{voice_label}]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]"
        )
    else:
        filters.append(f"anullsrc=r=44100:cl=stereo:d={duration:.3f}[aout]")

    temp = rendered_video.with_name(rendered_video.stem + ".duck-tmp.mp4")
    cmd = [
        "ffmpeg", "-y", "-v", "error", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(temp),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        temp.unlink(missing_ok=True)
        raise MediaError(f"Sidechain ducking failed: {exc}") from exc
    if not temp.exists() or temp.stat().st_size == 0:
        raise MediaError("Sidechain ducking did not produce an export.")
    temp.replace(rendered_video)
    return {
        "ducking_applied": bool(music_label and voice_label),
        "duck_factor": round(duck_factor, 3),
        "music_rms": round(music_rms, 4) if music else 0.0,
        "voice_rms": round(voice_rms, 4) if voiceover else 0.0,
        "output": str(rendered_video),
    }


# ---------------------------------------------------------------------------
# Micro-SFX synthesis + mix
# ---------------------------------------------------------------------------

def synthesize_micro_sfx(
    duration: float,
    beat_times: Sequence[float] | None = None,
    bass_hit_times: Sequence[float] | None = None,
    cut_times: Sequence[float] | None = None,
    *,
    sample_rate: int = 44100,
    intensity: float = 1.0,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Synthesize real micro-SFX (whoosh, impact, riser) into a WAV file.

    Pure numpy synthesis means no external sample library is required.  The
    result is a mono 16-bit WAV that can be mixed into the render.
    """
    if not HAS_NUMPY:
        raise MediaError("Micro-SFX synthesis needs numpy.")
    duration = max(0.1, float(duration))
    total = int(duration * sample_rate)
    track = np.zeros(total, dtype=np.float32)
    rng = np.random.default_rng(1234)
    events: list[dict[str, Any]] = []
    intensity = max(0.0, min(2.0, float(intensity)))
    if intensity <= 0:
        track = np.zeros(total, dtype=np.float32)

    def add_at(start: float, wave_data: Any) -> None:
        start_i = max(0, int(start * sample_rate))
        end_i = min(total, start_i + len(wave_data))
        if end_i > start_i:
            track[start_i:end_i] += wave_data[: end_i - start_i]

    def envelope(length: int, decay: float) -> Any:
        t = np.arange(length, dtype=np.float32) / sample_rate
        return np.exp(-decay * t).astype(np.float32)

    def whoosh(length_s: float = 0.26) -> Any:
        length = max(16, int(length_s * sample_rate))
        noise = rng.standard_normal(length).astype(np.float32)
        # cheap one-pole band shaping
        shaped = np.zeros_like(noise)
        acc = 0.0
        for i, value in enumerate(noise):
            acc = 0.72 * acc + 0.28 * value
            shaped[i] = value - acc
        return shaped * envelope(length, 9.0) * 0.22

    def impact(length_s: float = 0.32) -> Any:
        length = max(32, int(length_s * sample_rate))
        t = np.arange(length, dtype=np.float32) / sample_rate
        body = np.sin(2 * np.pi * (58 + 42 * np.exp(-22 * t)) * t) * envelope(length, 7.0)
        click = rng.standard_normal(length).astype(np.float32) * envelope(length, 55.0)
        return (body * 0.55 + click * 0.16).astype(np.float32)

    def riser(length_s: float = 0.45) -> Any:
        length = max(32, int(length_s * sample_rate))
        t = np.arange(length, dtype=np.float32) / sample_rate
        freq = 220 + 900 * (t / max(length_s, 1e-6))
        tone = np.sin(2 * np.pi * freq * t)
        noise = rng.standard_normal(length).astype(np.float32) * 0.25
        env = np.linspace(0.0, 1.0, length, dtype=np.float32)
        return ((tone + noise) * env * 0.20).astype(np.float32)

    for cut in (cut_times or []):
        if 0.0 <= cut < duration:
            add_at(cut, whoosh() * intensity)
            events.append({"type": "whoosh", "time": round(float(cut), 3)})
    for hit in (bass_hit_times or []):
        if 0.0 <= hit < duration:
            add_at(hit, impact() * intensity)
            events.append({"type": "impact", "time": round(float(hit), 3)})
    beats = [float(b) for b in (beat_times or []) if 0.0 <= float(b) < duration]
    if beats:
        drop = beats[0]
        add_at(max(0.0, drop - 0.45), riser() * intensity)
        events.append({"type": "riser", "time": round(max(0.0, drop - 0.45), 3)})

    if np.max(np.abs(track)) > 0:
        track = np.clip(track, -1.0, 1.0)
    if output_path is None:
        output_path = Path(f"micro_sfx_{int(duration * 1000)}.wav")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (track * 32767.0).astype(np.int16)
    with wave.open(str(output_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return {
        "path": str(output_path),
        "events": events,
        "duration": round(duration, 3),
        "intensity": intensity,
    }


def add_micro_sfx(
    rendered_video: Path,
    beat_times: list[float],
    bass_hit_times: list[float],
    cut_times: list[float] | None = None,
    *,
    intensity: float = 1.0,
    mix: bool = True,
) -> dict[str, Any]:
    """Synthesize micro-SFX and mix them into the rendered video when possible."""
    rendered_video = Path(rendered_video)
    duration = max(_probe_duration(rendered_video), 0.1)
    sfx_descriptions: list[str] = []
    if cut_times:
        sfx_descriptions += [f"whoosh at {ct:.2f}s" for ct in cut_times]
    if bass_hit_times:
        sfx_descriptions += [f"impact at {bt:.2f}s (exposure flash, RGB split)" for bt in bass_hit_times]
    if beat_times:
        sfx_descriptions.append(f"riser/sub-drop marker at {beat_times[0]:.2f}s")

    sfx_path = rendered_video.with_name(rendered_video.stem + ".micro-sfx.wav")
    try:
        synthesis = synthesize_micro_sfx(
            duration, beat_times, bass_hit_times, cut_times,
            intensity=intensity, output_path=sfx_path,
        )
    except MediaError:
        return {"sfx_descriptions": sfx_descriptions, "method": "markers-only", "mix_applied": False}

    mix_applied = False
    if mix:
        require_binary("ffmpeg")
        has_audio = _has_audio_stream(rendered_video)
        temp = rendered_video.with_name(rendered_video.stem + ".sfx-tmp.mp4")
        if has_audio:
            filter_complex = (
                f"[1:a]volume={min(1.0, 0.35 + 0.3 * intensity):.3f}[sfx];"
                "[0:a][sfx]amix=inputs=2:duration=first:normalize=0[aout]"
            )
            maps = ["-map", "0:v:0", "-map", "[aout]"]
        else:
            filter_complex = "[1:a]volume=0.8[aout]"
            maps = ["-map", "0:v:0", "-map", "[aout]"]
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(rendered_video), "-i", str(sfx_path),
            "-filter_complex", filter_complex, *maps,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(temp),
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=600, check=True)
            if temp.exists() and temp.stat().st_size > 0:
                temp.replace(rendered_video)
                mix_applied = True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            mix_applied = False
        finally:
            temp.unlink(missing_ok=True)
            sfx_path.unlink(missing_ok=True)

    return {
        "sfx_descriptions": sfx_descriptions,
        "events": synthesis.get("events", []),
        "method": "synthesized+ffmpeg-mix" if mix_applied else "synthesized",
        "mix_applied": mix_applied,
        "intensity": intensity,
    }

# ---------------------------------------------------------------------------
# Loudness
# ---------------------------------------------------------------------------

def measure_loudness(input_path: Path, target_lufs: float = -14.0,
                     target_tp: float = -1.0, target_lra: float = 6.0) -> dict[str, float]:
    """Measure integrated loudness, true peak and LRA with ffmpeg loudnorm."""
    require_binary("ffmpeg")
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(input_path),
        "-af", f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        text = (proc.stderr or "") + (proc.stdout or "")
        start = text.rfind("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no loudnorm JSON")
        import json
        data = json.loads(text[start:end + 1])
        return {
            "measured_lufs": float(data.get("input_i", -23.0)),
            "measured_tp": float(data.get("input_tp", -3.0)),
            "measured_lra": float(data.get("input_lra", 6.0)),
            "measured_thresh": float(data.get("input_thresh", -33.0)),
            "target_offset": float(data.get("target_offset", 0.0)),
        }
    except Exception:
        return {
            "measured_lufs": -23.0,
            "measured_tp": -3.0,
            "measured_lra": 6.0,
            "measured_thresh": -33.0,
            "target_offset": 0.0,
        }


def normalize_loudness(
    input_path: Path,
    output_path: Path,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
    target_lra: float = 6.0,
) -> dict[str, Any]:
    """Two-pass loudness normalisation with peak limiting and a safe copy fallback."""
    require_binary("ffmpeg")
    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not input_path.exists():
        raise MediaError(f"Loudness input does not exist: {input_path}")
    measured = measure_loudness(input_path, target_lufs, target_tp, target_lra)
    applied = False
    try:
        safe_tp = min(float(target_tp), -1.5)
        af = (
            f"loudnorm=I={target_lufs}:TP={safe_tp}:LRA={min(float(target_lra), 11.0)}:"
            f"measured_I={measured['measured_lufs']}:measured_TP={measured['measured_tp']}:"
            f"measured_LRA={measured['measured_lra']}:measured_thresh={measured['measured_thresh']}:"
            f"offset={measured['target_offset']}:linear=true,"
            "alimiter=limit=0.75:level=false"
        )
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(input_path),
            "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(output_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=600)
        applied = proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0
    except Exception:
        applied = False
    if not applied:
        import shutil
        shutil.copy2(input_path, output_path)
    final = measured
    if applied:
        for _ in range(2):
            try:
                check = measure_loudness(output_path, target_lufs, target_tp, target_lra)
                final = check
                delta = float(target_lufs) - float(check["measured_lufs"])
                if float(check["measured_tp"]) > float(target_tp):
                    delta = min(delta, float(target_tp) - float(check["measured_tp"]))
                if abs(delta) <= 0.25:
                    break
                trim = output_path.with_name(output_path.stem + ".trim.mp4")
                trim_cmd = [
                    "ffmpeg", "-y", "-v", "error", "-i", str(output_path),
                    "-af", f"volume={delta:.2f}dB,alimiter=limit=0.75:level=false",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(trim),
                ]
                proc = subprocess.run(trim_cmd, capture_output=True, timeout=600)
                if proc.returncode != 0 or not trim.exists() or trim.stat().st_size == 0:
                    trim.unlink(missing_ok=True)
                    break
                trim.replace(output_path)
            except Exception:
                break
    return {
        "applied": applied,
        "target_lufs": target_lufs,
        "target_tp": target_tp,
        "target_lra": target_lra,
        "measured_lufs": final["measured_lufs"],
        "measured_tp": final["measured_tp"],
        "measured_lra": final["measured_lra"],
        "output": str(output_path),
    }


__all__ = [
    "HAS_LIBROSA",
    "HAS_NUMPY",
    "analyze_beats",
    "apply_lead",
    "build_beat_grid",
    "clamp_threshold",
    "apply_sidechain_ducking",
    "add_micro_sfx",
    "synthesize_micro_sfx",
    "measure_loudness",
    "normalize_loudness",
    "_duck_music_level",
    "_decode_pcm_mono",
    "_spectral_flux_onsets",
    "_bass_energy_timestamps",
    "detect_drop",
    "detect_drops",
    "detect_onsets_energy_delta",
    "select_cut_points",
]
